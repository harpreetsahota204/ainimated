"""Measured quality review: evidence generation and craft checks for a film.

``studio qa`` proves a film is technically valid; this module asks whether it is
*readable*: does anything move locally, does the picture change composition, is
the text legible, and does the film hold attention. Everything here is
deterministic and offline — numbers and retained stills, not opinions.

The command writes review evidence under ``build/review/`` (poster, one still
per pin, contact sheets with a manifest, an overview rhythm sheet and transition
strips) and two reports: ``review.json`` for the agent and ``report.md`` for the
human. The ``shorts-studio`` skill sends the agent back to this report before
the independent critic and the human watch.

Checks, and the failure each catches:

- ``motion.noise``: high-frequency churn (animated dither/noise) counted as
  motion. The change mask is box-filtered: cells that are mostly changed are
  coherent motion, cells that are barely changed in every direction are noise.
- ``motion.structural``: the share of shots whose blurred frame-to-frame change
  is large — the strongest signal of pictures redrawn every few frames.
- ``composition.duplicate``: pin stills whose perceptual hashes are close, so a
  film cannot hide one composition behind new captions. Reported, not gated:
  deliberate callbacks are legitimate.
- ``cadence.*``: long pin gaps and overlong shots.
- ``captions.*``: overflow past the safe margin, low contrast against the art,
  and the delivered cap height; also whether the opening has any text.

Metrics that reward stillness (dead-shot share, pin gaps) are reported with
their numbers rather than failed: a held composition is a legitimate choice.

Entry points: ``review_episode`` (the stage) and ``render_report`` (Markdown).
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from studio import pixelfont
from studio.captions import (
    CAPTION_FILL,
    CAPTION_MARGIN_X,
    CAPTION_OUTLINE,
    Caption,
    build_captions,
    burn_caption,
    caption_layout,
)
from studio.clock import Clock
from studio.episode import Episode
from studio.render import RenderError, load_frames, upscale_nearest
from studio.words import load_words

Status = Literal["pass", "warn", "fail"]

# Frame pairs are six frames apart (a quarter second at 24 fps): long enough for
# a pose to change, short enough to stay inside one shot's motion.
MOTION_STEP: int = 6
MOTION_MAX_PAIRS_PER_SHOT: int = 60
# A pixel "changed" when any channel moved by more than this (0-255).
PIXEL_DIFF: int = 12
# Structural frames are box-filtered to this size; dither vanishes, motion stays.
STRUCTURAL_SIZE: tuple[int, int] = (80, 45)
STRUCTURAL_DIFF: int = 8
# The high-frequency share of a change above these levels reads as noise.
# Calibrated on three race films: the hand cut scored 0.035, the model lanes
# 0.963-0.966; the pair-level signal is even sharper (0.000 vs 0.71).
NOISE_WARN: float = 0.40
NOISE_FAIL: float = 0.55
NOISE_PAIR_LEVEL: float = 0.80
NOISE_PAIR_WARN: float = 0.15
NOISE_PAIR_FAIL: float = 0.30
# A pair needs this much raw change before its noise ratio means anything.
NOISE_MIN_RAW: float = 0.02
# A pair below this raw change is effectively still (reported, not failed).
DEAD_PAIR: float = 0.002
# A film whose median pair moves less than this is static, not just held.
ABSENT_MOTION: float = 0.002
# Structural motion ceiling: share of shots whose blurred change is large.
STRUCT_WARN: float = 0.15
STRUCT_FAIL: float = 0.20
STRUCT_WARN_SHARE: float = 0.10
STRUCT_FAIL_SHARE: float = 0.30
# Perceptual-hash distance (of 256 bits) reported for pin stills. Reported,
# never failed: the hand cut has more near-identical pins than either model.
DUP_HAMMING: tuple[int, ...] = (8, 16, 24)
# Pin gaps and shot lengths, in seconds. The hand cut's 6.7 s pin gap is the
# worst of the three, so only the outer boundary fails.
PIN_GAP_WARN_S: float = 6.0
PIN_GAP_FAIL_S: float = 8.0
SHOT_WARN_S: float = 10.0
SHOT_FAIL_S: float = 12.0
# Caption checks: contrast ratio against the pixels behind the text, the
# delivered cap height, and whether the opening carries any caption.
CAPTION_CONTRAST_WARN: float = 4.5
CAPTION_CONTRAST_FAIL: float = 3.0
CAPTION_HEIGHT_WARN_PX: int = 48
HOOK_CAPTION_S: float = 2.0
# Contact sheet/overview geometry (tiles are delivery frames).
SHEET_COLUMNS: int = 5
SHEET_ROWS: int = 4
SHEET_TILE: int = 216
OVERVIEW_COLUMNS: int = 10
OVERVIEW_TILE_W: int = 108
TRANSITION_FRAMES_EACH_SIDE: int = 4


class ReviewError(ValueError):
    """Raised when an episode has no frames or no usable clock to review."""


@dataclass(frozen=True)
class Finding:
    """One measured check, with enough detail to act on it.

    Attributes:
        check: stable id, e.g. ``motion.noise``.
        status: ``pass``, ``warn`` or ``fail``.
        detail: the human-readable result, naming shots/frames where useful.
        value: the measured value the status was chosen from, if any.
        frames: film frames the finding points at.
    """

    check: str
    status: Status
    detail: str
    value: float | None = None
    frames: tuple[int, ...] = ()

    def to_json(self) -> dict[str, object]:
        """Returns the finding as plain JSON-ready data."""
        data = asdict(self)
        data["frames"] = list(self.frames)
        return data


@dataclass(frozen=True)
class ReviewReport:
    """Everything ``studio review`` measured for one film.

    Attributes:
        episode: episode folder name.
        fps: film frame rate.
        duration_seconds: film length.
        logical: logical grid.
        delivery: output size.
        evidence: written artifact name -> path string.
        findings: every check, in a stable order.
    """

    episode: str
    fps: int
    duration_seconds: float
    logical: tuple[int, int]
    delivery: tuple[int, int]
    evidence: dict[str, str]
    findings: list[Finding] = field(default_factory=list)

    @property
    def failures(self) -> list[Finding]:
        """Returns the findings that failed."""
        return [item for item in self.findings if item.status == "fail"]

    @property
    def warnings(self) -> list[Finding]:
        """Returns the findings that warned."""
        return [item for item in self.findings if item.status == "warn"]

    @property
    def passed(self) -> bool:
        """True when no check failed."""
        return not self.failures

    def to_json(self) -> dict[str, object]:
        """Returns the report as plain JSON-ready data."""
        data = asdict(self)
        data["logical"] = list(self.logical)
        data["delivery"] = list(self.delivery)
        data["findings"] = [item.to_json() for item in self.findings]
        data["passed"] = self.passed
        data["failures"] = len(self.failures)
        data["warnings"] = len(self.warnings)
        return data


@dataclass(frozen=True)
class ReviewResult:
    """The report and the files it was written to.

    Attributes:
        report: the measured report.
        report_path: ``build/review/report.md``.
        json_path: ``build/review/review.json``.
    """

    report: ReviewReport
    report_path: Path
    json_path: Path

    def to_json(self) -> dict[str, object]:
        """Returns the result as plain JSON-ready data with string paths."""
        data = self.report.to_json()
        data["report_path"] = str(self.report_path)
        data["json_path"] = str(self.json_path)
        return data


class _Frames:
    """Lazy access to an episode's logical frames, from PNGs or ``logical.mp4``."""

    def __init__(self, episode: Episode, clock: Clock) -> None:
        """Finds the frame source and checks it against the clock.

        Args:
            episode: the validated episode.
            clock: the timed film.

        Raises:
            ReviewError: no frames exist or their count disagrees with the clock.
        """
        self.logical = (episode.series.grid[0], episode.series.grid[1])
        frames_dir = episode.build / "frames"
        self._paths = (
            sorted(path for path in frames_dir.iterdir() if path.suffix.lower() == ".png")
            if frames_dir.is_dir()
            else []
        )
        self._loaded: list[np.ndarray] | None = None
        self._cache: dict[int, np.ndarray] = {}
        if self._paths:
            if len(self._paths) != clock.duration_frames:
                raise ReviewError(
                    f"build/frames holds {len(self._paths)} PNGs; the clock needs "
                    f"{clock.duration_frames} — re-run the scene code or the clock"
                )
            self.count = len(self._paths)
        else:
            try:
                self._loaded, _ = load_frames(episode.root, clock, self.logical)
            except RenderError as error:
                raise ReviewError(str(error)) from error
            self.count = len(self._loaded)

    def get(self, index: int) -> np.ndarray:
        """Returns one logical frame as an ``(H, W, 3)`` uint8 array.

        Args:
            index: film frame, from zero.

        Returns:
            The frame.

        Raises:
            IndexError: the frame is outside the film.
            ReviewError: the PNG is not RGB at the logical grid.
        """
        if not 0 <= index < self.count:
            raise IndexError(f"frame {index} outside 0..{self.count - 1}")
        if self._loaded is not None:
            return self._loaded[index]
        if index in self._cache:
            return self._cache[index]
        frame = np.asarray(Image.open(self._paths[index]).convert("RGB"))
        width, height = self.logical
        if frame.shape != (height, width, 3):
            raise ReviewError(
                f"frame {index} is {frame.shape[1]}x{frame.shape[0]}, "
                f"want logical {width}x{height}"
            )
        if len(self._cache) >= 256:
            self._cache.clear()
        self._cache[index] = frame
        return frame


def review_episode(episode: Episode, clock: Clock) -> ReviewResult:
    """Measures an episode, writes evidence and reports, and returns the result.

    Args:
        episode: the validated episode.
        clock: the timed film (the only time source).

    Returns:
        The report and the paths it was written to.

    Raises:
        ReviewError: the frames are missing, off-grid or the wrong count.
        OSError: an artifact cannot be written.
    """
    frames = _Frames(episode, clock)
    captions = _load_captions(episode, clock)
    review_dir = episode.build / "review"
    review_dir.mkdir(parents=True, exist_ok=True)

    evidence = _write_evidence(episode, clock, frames, captions, review_dir)
    findings = []
    findings.extend(_motion_findings(clock, frames))
    findings.extend(_composition_findings(clock, frames))
    findings.extend(_cadence_findings(clock))
    findings.extend(_caption_findings(episode, clock, frames, captions))

    report = ReviewReport(
        episode=episode.root.name,
        fps=clock.fps,
        duration_seconds=round(clock.duration_frames / clock.fps, 3),
        logical=frames.logical,
        delivery=(episode.plan.size[0], episode.plan.size[1]),
        evidence=evidence,
        findings=findings,
    )
    json_path = review_dir / "review.json"
    report_path = review_dir / "report.md"
    json_path.write_text(json.dumps(report.to_json(), indent=2))
    report_path.write_text(render_report(report))
    return ReviewResult(report, report_path, json_path)


# --------------------------------------------------------------------------- #
# Evidence
# --------------------------------------------------------------------------- #


def _load_captions(episode: Episode, clock: Clock) -> list[Caption]:
    """Loads the finished film's captions, or an empty list without a transcript.

    Args:
        episode: the validated episode.
        clock: the timed film.

    Returns:
        The captions in film order; empty when ``build/voice/words.json`` is
        absent or the transcript no longer matches the plan.
    """
    words_path = episode.build / "voice" / "words.json"
    if not words_path.is_file():
        return []
    try:
        return build_captions(episode.plan, load_words(words_path))
    except ValueError:
        return []


def _caption_at(captions: list[Caption], frame: int) -> str | None:
    """Returns the caption text active at a film frame, if any."""
    for caption in captions:
        if caption.frame_in <= frame < caption.frame_out:
            return caption.text
    return None


def _delivered(
    frame: np.ndarray, caption: str | None, scale: int, caption_scale: int
) -> Image.Image:
    """Burns an active caption, upscales nearest, and returns a delivery image."""
    frame = frame.copy()
    if caption:
        burn_caption(frame, caption, caption_scale)
    return Image.fromarray(upscale_nearest(frame, scale))


def _shot_at(clock: Clock, frame: int) -> str:
    """Returns the shot id containing a film frame."""
    for take in clock.takes:
        for shot in take.shots:
            if shot.start <= frame < shot.end:
                return shot.id
    return "?"


def _write_evidence(
    episode: Episode,
    clock: Clock,
    frames: _Frames,
    captions: list[Caption],
    review_dir: Path,
) -> dict[str, str]:
    """Writes the poster, pin stills, sheets, overview and transitions.

    Args:
        episode: the validated episode (delivery size and series grid).
        clock: the timed film (pin and join frames).
        frames: the logical frame source.
        captions: the film's captions, burned into stills.
        review_dir: destination folder.

    Returns:
        Artifact name -> path string, for the report.
    """
    width, height = episode.plan.size
    grid_w, grid_h = episode.series.grid
    if width % grid_w or height % grid_h or width // grid_w != height // grid_h:
        raise ReviewError(
            f"plan size {width}x{height} is not an integer upscale of the "
            f"{grid_w}x{grid_h} logical grid"
        )
    scale = width // grid_w
    caption_scale = episode.plan.captions.scale
    pins_dir = review_dir / "pins"
    transitions_dir = review_dir / "transitions"
    for folder in (pins_dir, transitions_dir):
        for stale in folder.glob("*.png"):
            stale.unlink()
        folder.mkdir(parents=True, exist_ok=True)

    evidence: dict[str, str] = {}
    manifest: list[str] = []

    def save(number: int, path: Path) -> None:
        """Saves one delivered still at a film frame."""
        still = _delivered(
            frames.get(number), _caption_at(captions, number), scale, caption_scale
        )
        still.save(path)

    poster = review_dir / "poster.png"
    save(0, poster)
    evidence["poster"] = str(poster)

    for take in clock.takes:
        for shot in take.shots:
            for index, pin in enumerate(shot.pins, start=1):
                path = pins_dir / f"{shot.id}-{index}.png"
                save(pin.frame, path)
                manifest.append(f"{shot.id}.{index} frame {pin.frame}")
    evidence["pins"] = str(pins_dir)

    sheet_frames = _even_samples(clock.duration_frames, SHEET_COLUMNS * SHEET_ROWS)
    tile_h = SHEET_TILE * height // width
    sheet = Image.new("RGB", (SHEET_TILE * SHEET_COLUMNS, tile_h * SHEET_ROWS))
    for slot, number in enumerate(sheet_frames):
        tile = _delivered(frames.get(number), _caption_at(captions, number), scale, caption_scale)
        tile = tile.resize((SHEET_TILE, tile_h), Image.Resampling.LANCZOS)
        x = (slot % SHEET_COLUMNS) * SHEET_TILE
        y = (slot // SHEET_COLUMNS) * tile.height
        sheet.paste(tile, (x, y))
        manifest.append(f"sheet_00 tile {slot + 1} frame {number} ({_shot_at(clock, number)})")
    sheet_path = review_dir / "sheet_00.png"
    sheet.save(sheet_path)
    evidence["sheet"] = str(sheet_path)

    per_second = list(range(0, clock.duration_frames, clock.fps)) or [0]
    tile_h = OVERVIEW_TILE_W * height // width
    rows = math.ceil(len(per_second) / OVERVIEW_COLUMNS)
    overview = Image.new("RGB", (OVERVIEW_TILE_W * OVERVIEW_COLUMNS, tile_h * rows))
    for slot, number in enumerate(per_second):
        tile = _delivered(frames.get(number), _caption_at(captions, number), scale, caption_scale)
        tile = tile.resize((OVERVIEW_TILE_W, tile_h), Image.Resampling.LANCZOS)
        position = (
            (slot % OVERVIEW_COLUMNS) * OVERVIEW_TILE_W,
            (slot // OVERVIEW_COLUMNS) * tile_h,
        )
        overview.paste(tile, position)
    overview_path = review_dir / "overview.png"
    overview.save(overview_path)
    evidence["overview"] = str(overview_path)

    for take, following in zip(clock.takes, clock.takes[1:], strict=False):
        boundary = take.end
        start = max(0, boundary - TRANSITION_FRAMES_EACH_SIDE)
        end = min(clock.duration_frames, boundary + TRANSITION_FRAMES_EACH_SIDE + 1)
        strips = [
            _delivered(
                frames.get(number), _caption_at(captions, number), scale, caption_scale
            ).resize((OVERVIEW_TILE_W, tile_h), Image.Resampling.LANCZOS)
            for number in range(start, end)
        ]
        strip = Image.new("RGB", (OVERVIEW_TILE_W * len(strips), tile_h))
        for slot, tile in enumerate(strips):
            strip.paste(tile, (slot * OVERVIEW_TILE_W, 0))
        path = transitions_dir / f"{take.id}-{following.id}.png"
        strip.save(path)
        manifest.append(f"transition {take.id}-{following.id} frames {start}-{end - 1}")
    evidence["transitions"] = str(transitions_dir)

    manifest_path = review_dir / "manifest.txt"
    manifest_path.write_text("\n".join(manifest) + "\n")
    evidence["manifest"] = str(manifest_path)
    return evidence


def _even_samples(total: int, count: int) -> list[int]:
    """Returns up to ``count`` frame numbers spread evenly across the film."""
    if total <= 0:
        return [0]
    count = max(1, min(count, total))
    return [round(index * (total - 1) / max(1, count - 1)) for index in range(count)]


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _MotionPair:
    """One sampled frame pair and its motion measurements."""

    shot: str
    first: int
    second: int
    raw: float
    structural: float
    noise: float | None


def _motion_pairs(clock: Clock, frames: _Frames) -> list[_MotionPair]:
    """Measures frame-to-frame change per shot and splits it into noise vs motion.

    Args:
        clock: the timed film.
        frames: the logical frame source.

    Returns:
        One pair per sample; ``noise`` is None when the pair moved too little
        for a noise ratio to mean anything.
    """
    pairs: list[_MotionPair] = []
    for take in clock.takes:
        for shot in take.shots:
            starts = list(range(shot.start, max(shot.start, shot.end - MOTION_STEP), MOTION_STEP))
            stride = max(1, math.ceil(len(starts) / MOTION_MAX_PAIRS_PER_SHOT))
            for first in starts[::stride]:
                second = first + MOTION_STEP
                if second >= shot.end:
                    continue
                a, b = frames.get(first), frames.get(second)
                raw = _changed_fraction(a, b, PIXEL_DIFF)
                structural = _changed_fraction(a, b, STRUCTURAL_DIFF, structural=True)
                noise = _noise_ratio(a, b) if raw >= NOISE_MIN_RAW else None
                pairs.append(_MotionPair(shot.id, first, second, raw, structural, noise))
    return pairs


def _changed_fraction(
    a: np.ndarray, b: np.ndarray, threshold: int, *, structural: bool = False
) -> float:
    """Returns the share of pixels whose channels moved by more than a threshold.

    Args:
        a: first RGB frame.
        b: second RGB frame.
        threshold: per-channel absolute difference that counts as changed.
        structural: box-filter both frames first, so dither differences vanish
            while real motion survives.

    Returns:
        Fraction in ``[0, 1]``.
    """
    if structural:
        a = _structural(a)
        b = _structural(b)
    return float(
        (np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > threshold).mean()
    )


def _structural(frame: np.ndarray) -> np.ndarray:
    """Box-filters a frame to the structural review size."""
    width, height = STRUCTURAL_SIZE
    return np.asarray(Image.fromarray(frame).resize((width, height), Image.Resampling.BOX))


def _noise_ratio(a: np.ndarray, b: np.ndarray) -> float:
    """Returns how much of a pair's change is spatially incoherent noise.

    The change mask is box-filtered into small cells. A cell that is mostly
    changed is coherent motion (a moving object, a camera shift); pixels spread
    thin across every cell are dither or redrawing noise. The result is 1 minus
    the share of changed pixels that sit in coherent cells.

    Args:
        a: first RGB frame.
        b: second RGB frame.

    Returns:
        Noise share in ``[0, 1]``; high means the picture churned without a
        coherent object or camera move.
    """
    mask = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > PIXEL_DIFF
    if not mask.any():
        return 0.0
    # Four-logical-pixel cells: on a 180x320 grid this is the 45x80 review
    # grid, and it scales to the episode's own grid for tests and odd sizes.
    height, width = mask.shape
    cells = (max(1, width // 4), max(1, height // 4))
    coverage = (
        np.asarray(
            Image.fromarray((mask * 255).astype(np.uint8)).resize(
                cells, Image.Resampling.BOX
            ),
            dtype=np.float64,
        )
        / 255.0
    )
    total = float(coverage.sum())
    if total <= 0:
        return 0.0
    coherent = float((coverage * (coverage > 0.5)).sum())
    return float(np.clip(1.0 - coherent / total, 0.0, 1.0))


def _motion_findings(clock: Clock, frames: _Frames) -> list[Finding]:
    """Builds the motion.noise, structural, stillness and absence findings.

    Args:
        clock: the timed film.
        frames: the logical frame source.

    Returns:
        Motion findings, in a stable order.
    """
    pairs = _motion_pairs(clock, frames)
    if not pairs:
        return [Finding("motion.noise", "warn", "no frame pairs sampled; film too short to judge")]

    raw_values = [pair.raw for pair in pairs]
    median_raw = float(np.median(raw_values))
    findings: list[Finding] = [
        Finding(
            "motion.absent",
            "fail" if median_raw < ABSENT_MOTION else "pass",
            f"median frame-to-frame change {median_raw:.3f} of pixels"
            + (" — the film is effectively static" if median_raw < ABSENT_MOTION else ""),
            round(median_raw, 4),
        )
    ]

    scored = [pair for pair in pairs if pair.noise is not None]
    if scored:
        noise_values = [float(pair.noise) for pair in scored]
        median_noise = float(np.median(noise_values))
        status: Status = "pass"
        if median_noise >= NOISE_FAIL:
            status = "fail"
        elif median_noise >= NOISE_WARN:
            status = "warn"
        worst = sorted(scored, key=lambda pair: float(pair.noise), reverse=True)[:3]
        findings.append(
            Finding(
                "motion.noise",
                status,
                f"median high-frequency share of motion {median_noise:.2f} "
                f"(warn {NOISE_WARN:.2f}, fail {NOISE_FAIL:.2f}); animated dither "
                "or redrawing reads as motion. Worst: "
                + ", ".join(
                    f"{pair.shot} frames {pair.first}-{pair.second} ({pair.noise:.2f})"
                    for pair in worst
                ),
                round(median_noise, 4),
                (worst[0].first, worst[0].second),
            )
        )
        noisy = sum(1 for pair in scored if float(pair.noise) > NOISE_PAIR_LEVEL) / len(scored)
        pair_status: Status = "pass"
        if noisy >= NOISE_PAIR_FAIL:
            pair_status = "fail"
        elif noisy >= NOISE_PAIR_WARN:
            pair_status = "warn"
        findings.append(
            Finding(
                "motion.noise_pairs",
                pair_status,
                f"{noisy:.0%} of moving pairs are over {NOISE_PAIR_LEVEL:.0%} noise "
                f"(warn {NOISE_PAIR_WARN:.0%}, fail {NOISE_PAIR_FAIL:.0%})",
                round(noisy, 4),
            )
        )
    else:
        findings.append(
            Finding(
                "motion.noise",
                "warn",
                "no pair moved enough to judge high-frequency motion",
            )
        )

    shots = [shot for take in clock.takes for shot in take.shots]
    by_shot: dict[str, list[_MotionPair]] = {}
    for pair in pairs:
        by_shot.setdefault(pair.shot, []).append(pair)
    medians = {
        shot.id: float(np.median([pair.structural for pair in by_shot.get(shot.id, [])]))
        for shot in shots
        if by_shot.get(shot.id)
    }
    over_fail = [shot for shot, value in medians.items() if value > STRUCT_FAIL]
    over_warn = [shot for shot, value in medians.items() if value > STRUCT_WARN]
    fail_share = len(over_fail) / max(1, len(medians))
    warn_share = len(over_warn) / max(1, len(medians))
    status = "pass"
    if fail_share > STRUCT_FAIL_SHARE:
        status = "fail"
    elif warn_share > STRUCT_WARN_SHARE:
        status = "warn"
    findings.append(
        Finding(
            "motion.structural",
            status,
            f"{len(over_fail)}/{len(medians)} shots redraw more than {STRUCT_FAIL:.0%} "
            f"of the frame every {MOTION_STEP} frames ({fail_share:.0%}; fail above "
            f"{STRUCT_FAIL_SHARE:.0%})"
            + (f"; over {STRUCT_WARN:.0%}: {', '.join(over_warn[:8])}" if over_warn else ""),
            round(fail_share, 4),
        )
    )

    dead_shots = [
        shot.id for shot in shots
        if by_shot.get(shot.id)
        and float(np.median([pair.raw for pair in by_shot[shot.id]])) < DEAD_PAIR
    ]
    longest = _longest_still_run(pairs, clock.fps)
    findings.append(
        Finding(
            "motion.stillness",
            "pass",
            f"{len(dead_shots)}/{len(shots)} shots are held still (report-only; a held "
            f"composition is valid). Longest still stretch {longest[1]:.2f} s"
            + (f" ({longest[0]} frames {longest[2]}-{longest[3]})" if longest[0] else ""),
            round(len(dead_shots) / max(1, len(shots)), 4),
        )
    )
    return findings


def _longest_still_run(pairs: list[_MotionPair], fps: int) -> tuple[str, float, int, int]:
    """Returns the longest run of effectively still sampled pairs.

    Args:
        pairs: sampled motion pairs.
        fps: film frame rate.

    Returns:
        ``(shot, seconds, first_frame, last_frame)``; empty shot when none.
    """
    best = ("", 0.0, 0, 0)
    run_shot, run_start, run_end = "", 0, 0
    for pair in pairs:
        if pair.raw <= DEAD_PAIR and (
            run_shot == pair.shot and pair.first - run_end <= MOTION_STEP * 2
        ):
            run_end = pair.second
        elif pair.raw <= DEAD_PAIR:
            run_shot, run_start, run_end = pair.shot, pair.first, pair.second
        else:
            run_shot = ""
            continue
        seconds = (run_end - run_start) / fps
        if seconds > best[1]:
            best = (run_shot, seconds, run_start, run_end)
    return best


def _composition_findings(clock: Clock, frames: _Frames) -> list[Finding]:
    """Reports pin stills that share a perceptual composition.

    This is report-only: deliberate callbacks are legitimate, and the hand-made
    reference has more near-identical pins than either model lane. The numbers
    tell the critic where to look.

    Args:
        clock: the timed film (pins are its settled frames).
        frames: the logical frame source.

    Returns:
        One composition finding.
    """
    pins = [
        (shot.id, index, pin.frame)
        for take in clock.takes
        for shot in take.shots
        for index, pin in enumerate(shot.pins, start=1)
    ]
    if len(pins) < 2:
        return [Finding("composition.duplicate", "pass", "fewer than two pins to compare")]

    hashes = {key: _dhash(frames.get(key[2])) for key in pins}
    distances: list[tuple[int, tuple[str, int, int], tuple[str, int, int]]] = []
    for left in range(len(pins)):
        for right in range(left + 1, len(pins)):
            distance = (hashes[pins[left]] ^ hashes[pins[right]]).bit_count()
            distances.append((distance, pins[left], pins[right]))
    distances.sort(key=lambda item: item[0])
    counts = ", ".join(
        f"<={limit}: {sum(1 for item in distances if item[0] <= limit)}"
        for limit in DUP_HAMMING
    )
    closest = distances[0] if distances else None
    detail = (
        f"{len(pins)} pin stills; near-identical pairs of {len(distances)} ({counts}) "
        "on a 256-bit perceptual hash. Report-only: a repeated composition can be a "
        "deliberate callback."
    )
    if closest is not None:
        detail += (
            f" Closest: {closest[1][0]}.{closest[1][1]} (f{closest[1][2]}) vs "
            f"{closest[2][0]}.{closest[2][1]} (f{closest[2][2]}) d={closest[0]}/256."
        )
    return [
        Finding(
            "composition.duplicate",
            "pass",
            detail,
            float(closest[0]) if closest else None,
            (closest[1][2], closest[2][2]) if closest else (),
        )
    ]


def _dhash(frame: np.ndarray) -> int:
    """Returns a 16x16 difference hash of a logical frame."""
    gray = Image.fromarray(frame).convert("L").resize((17, 16), Image.Resampling.BOX)
    values = np.asarray(gray, dtype=np.int16)
    bits = (values[:, 1:] > values[:, :-1]).flatten()
    result = 0
    for bit in bits:
        result = (result << 1) | int(bit)
    return result


def _cadence_findings(clock: Clock) -> list[Finding]:
    """Flags long pin gaps and overlong shots.

    Args:
        clock: the timed film.

    Returns:
        Cadence findings.
    """
    findings: list[Finding] = []
    max_gap = 0.0
    max_gap_at = ""
    durations: list[float] = []
    over_gap: list[str] = []
    for take in clock.takes:
        for shot in take.shots:
            frames = [shot.start, *[pin.frame for pin in shot.pins], shot.end]
            for first, second in zip(frames, frames[1:], strict=False):
                gap = (second - first) / clock.fps
                if gap > max_gap:
                    max_gap, max_gap_at = gap, shot.id
                if gap > PIN_GAP_WARN_S:
                    over_gap.append(f"{shot.id} {gap:.1f}s")
            durations.append((shot.end - shot.start) / clock.fps)
    status: Status = "pass"
    if max_gap > PIN_GAP_FAIL_S:
        status = "fail"
    elif max_gap > PIN_GAP_WARN_S:
        status = "warn"
    findings.append(
        Finding(
            "cadence.pin_gap",
            status,
            f"longest pin gap {max_gap:.2f} s ({max_gap_at})"
            + (f"; over {PIN_GAP_WARN_S:.0f} s: {', '.join(over_gap[:6])}" if over_gap else ""),
            round(max_gap, 3),
        )
    )

    median = float(np.median(durations)) if durations else 0.0
    longest = max(durations) if durations else 0.0
    status = "pass"
    if longest > SHOT_FAIL_S:
        status = "fail"
    elif median > SHOT_WARN_S or longest > SHOT_WARN_S:
        status = "warn"
    findings.append(
        Finding(
            "cadence.shot_length",
            status,
            f"{len(durations)} shots; median {median:.1f} s, longest {longest:.1f} s",
            round(longest, 3),
        )
    )
    return findings


def _caption_findings(
    episode: Episode, clock: Clock, frames: _Frames, captions: list[Caption]
) -> list[Finding]:
    """Measures caption overflow, contrast, size and the opening.

    Args:
        episode: the validated episode (logical grid and delivery size).
        clock: the timed film.
        frames: the logical frame source.
        captions: the film's captions (empty without a transcript).

    Returns:
        Caption findings.
    """
    if not captions:
        return [
            Finding(
                "captions.present",
                "warn",
                "no transcript found; run studio voice first to review the burned captions",
            )
        ]
    logical = frames.logical
    caption_scale = episode.plan.captions.scale
    cap_height = pixelfont.GLYPH_H * caption_scale * (episode.plan.size[0] // logical[0])
    findings: list[Finding] = []

    overflow: list[str] = []
    for index, caption in enumerate(captions, start=1):
        lines, boxes = caption_layout(caption.text, logical, caption_scale)
        for line, (x, _y, width, _height) in zip(lines, boxes, strict=True):
            if (
                x < CAPTION_MARGIN_X
                or x + width > logical[0] - CAPTION_MARGIN_X
                or width > logical[0] - 2 * CAPTION_MARGIN_X
            ):
                overflow.append(f"caption {index} line {line!r} at x={x}..{x + width}")
    findings.append(
        Finding(
            "captions.overflow",
            "fail" if overflow else "pass",
            "text past the safe margin: " + "; ".join(overflow[:4])
            if overflow
            else f"all {len(captions)} captions fit inside the {CAPTION_MARGIN_X}px margin",
            float(len(overflow)),
        )
    )

    contrasts: list[tuple[float, int, str]] = []
    for caption in captions:
        number = min(max(caption.frame_in, 0), clock.duration_frames - 1)
        line_boxes = caption_layout(caption.text, logical, caption_scale)[1]
        contrast = _caption_contrast(frames.get(number), line_boxes, logical)
        if contrast is not None:
            contrasts.append((contrast, number, caption.text))
    if contrasts:
        worst = min(contrasts, key=lambda item: item[0])
        status: Status = "pass"
        if worst[0] < CAPTION_CONTRAST_FAIL:
            status = "fail"
        elif worst[0] < CAPTION_CONTRAST_WARN:
            status = "warn"
        findings.append(
            Finding(
                "captions.contrast",
                status,
                f"lowest background contrast {worst[0]:.2f}:1 at frame {worst[1]} "
                f"({worst[2]!r}); warn below {CAPTION_CONTRAST_WARN}:1",
                round(worst[0], 3),
                (worst[1],),
            )
        )
    else:
        findings.append(
            Finding(
                "captions.contrast",
                "pass",
                "no caption region had enough background to measure",
            )
        )

    findings.append(
        Finding(
            "captions.size",
            "warn" if cap_height < CAPTION_HEIGHT_WARN_PX else "pass",
            f"delivered cap height {cap_height:.0f}px at {episode.plan.size[0]}px wide "
            f"(warn under {CAPTION_HEIGHT_WARN_PX:.0f}px)",
            float(cap_height),
        )
    )

    hook = [
        caption
        for caption in captions
        if caption.start <= HOOK_CAPTION_S and caption.text.strip()
    ]
    findings.append(
        Finding(
            "captions.hook",
            "pass" if hook else "warn",
            f"first caption starts at {captions[0].start:.2f} s"
            if hook
            else f"no caption in the first {HOOK_CAPTION_S:.0f} s",
            round(captions[0].start, 3),
        )
    )
    return findings


def _caption_contrast(
    frame: np.ndarray,
    boxes: list[tuple[int, int, int, int]],
    logical: tuple[int, int],
) -> float | None:
    """Measures fill-vs-background contrast in the band behind a caption.

    Args:
        frame: the caption-free logical frame the caption sits on.
        boxes: the caption's line boxes in logical pixels.
        logical: logical grid.

    Returns:
        Contrast ratio, or None when too little background is visible.
    """
    if not boxes:
        return None
    top = max(0, min(box[1] for box in boxes) - 2)
    bottom = min(logical[1], max(box[1] + box[3] for box in boxes) + 2)
    band = frame[top:bottom, :, :]
    width = logical[0]
    text = np.zeros(band.shape[:2], dtype=bool)
    for x, y, line_width, line_height in boxes:
        left = max(0, x - 2)
        right = min(width, x + line_width + 2)
        upper = max(0, y - top - 2)
        lower = min(band.shape[0], y - top + line_height + 2)
        text[upper:lower, left:right] = True
    background = band[~text].reshape(-1, 3)
    if len(background) < 20:
        return None
    background_luma = float(np.median(_luminance(background.astype(np.float64) / 255.0)))
    fill_luma = float(_luminance(np.array(CAPTION_FILL, dtype=np.float64) / 255.0))
    outline_luma = float(_luminance(np.array(CAPTION_OUTLINE, dtype=np.float64) / 255.0))

    def ratio(other: float) -> float:
        """Returns the WCAG-style contrast ratio against the background."""
        high, low = max(background_luma, other), min(background_luma, other)
        return (high + 0.05) / (low + 0.05)

    # Every glyph pixel is fill or ink outline, so the caption is legible if
    # either one clears the background; the outline is what saves light-on-light
    # captions with a dark ink border.
    return max(ratio(fill_luma), ratio(outline_luma))


def _luminance(rgb: np.ndarray) -> np.ndarray:
    """Returns sRGB relative luminance for ``(..., 3)`` colours in ``[0, 1]``."""
    channel = np.where(
        rgb <= 0.04045, rgb / 12.92, np.power((rgb + 0.055) / 1.055, 2.4)
    )
    return (
        0.2126 * channel[..., 0]
        + 0.7152 * channel[..., 1]
        + 0.0722 * channel[..., 2]
    )


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #


def render_report(report: ReviewReport) -> str:
    """Renders the human-readable Markdown report.

    Args:
        report: the measured report.

    Returns:
        Markdown ending in a newline.
    """
    fails, warns = report.failures, report.warnings
    verdict = "FAIL" if fails else ("WARN" if warns else "PASS")
    lines = [
        f"# Review — {report.episode}",
        "",
        f"**{verdict}** · {report.duration_seconds:.2f} s · {report.fps} fps · "
        f"logical {report.logical[0]}x{report.logical[1]} → "
        f"{report.delivery[0]}x{report.delivery[1]}",
        "",
    ]
    for title, items in (("Failures", fails), ("Warnings", warns)):
        if items:
            lines.append(f"## {title}")
            lines.append("")
            for finding in items:
                lines.append(f"- **{finding.check}** — {finding.detail}")
            lines.append("")
    lines.append("## Measurements")
    lines.append("")
    lines.append("| check | status | value | detail |")
    lines.append("|---|---|---|---|")
    for finding in report.findings:
        value = "" if finding.value is None else f"{finding.value:g}"
        lines.append(f"| {finding.check} | {finding.status} | {value} | {finding.detail} |")
    lines.append("")
    lines.append("## Evidence")
    lines.append("")
    for name, path in report.evidence.items():
        lines.append(f"- {name}: `{path}`")
    lines.append("")
    return "\n".join(lines)
