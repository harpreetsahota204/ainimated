"""Early visual checkpoint: tile a few first-pass frames into one sheet.

The full render is the expensive part of an episode. Before it, the scene code
can draw a handful of frames — frame zero, a spread of pins and the last frame —
and this command tiles them into one delivery-scale sheet and one phone-width
sheet, with a short checklist. The agent reads two images instead of opening
many stills, judges focus, depth, text and character consistency, and fixes the
composition before rendering every frame.

The judgment stays visual: this command packages evidence, it does not score
aesthetics. Entry point: ``lookproof_episode``, called by ``studio lookproof``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from studio.captions import Caption, build_captions, burn_caption
from studio.clock import Clock
from studio.episode import Episode
from studio.render import upscale_nearest
from studio.words import load_words

# Default proof: frame zero, a pin from four spread shots, and the last frame.
MAX_FRAMES: int = 6
SHEET_COLUMNS: int = 3
PHONE_WIDTH: int = 360


class LookProofError(ValueError):
    """Raised when a requested frame is missing or the size cannot be upscaled."""


@dataclass(frozen=True)
class LookProofResult:
    """The files a look proof wrote.

    Attributes:
        frames: frame numbers in the sheet, in order.
        full_path: delivery-scale sheet.
        phone_path: 360 px-wide sheet for phone reading.
        readme_path: frame manifest and the inspection checklist.
    """

    frames: list[int]
    full_path: Path
    phone_path: Path
    readme_path: Path

    def to_json(self) -> dict[str, object]:
        """Returns the result as plain JSON-ready data with string paths."""
        data = asdict(self)
        data["full_path"] = str(self.full_path)
        data["phone_path"] = str(self.phone_path)
        data["readme_path"] = str(self.readme_path)
        return data


def default_frames(clock: Clock) -> list[int]:
    """Returns frame zero, a settled pin from four spread shots, and the last frame.

    Sampling across shots rather than across pins keeps the proof from showing
    the same composition twice when one shot holds several pins.

    Args:
        clock: the timed film.

    Returns:
        Up to ``MAX_FRAMES`` frame numbers, deduplicated and in film order.
    """
    last = max(0, clock.duration_frames - 1)
    shots = [shot for take in clock.takes for shot in take.shots]
    picks = [0]
    if shots:
        count = min(4, len(shots))
        indices = (
            [0]
            if count == 1
            else [round(index * (len(shots) - 1) / (count - 1)) for index in range(count)]
        )
        for index in indices:
            pins = shots[index].pins
            if pins:
                picks.append(pins[len(pins) // 2].frame)
    picks.append(last)
    return _unique(picks)[:MAX_FRAMES]


def _unique(frames: Sequence[int]) -> list[int]:
    """Returns frames deduplicated in first-seen order, clamped to the film."""
    seen: list[int] = []
    for frame in frames:
        if frame not in seen:
            seen.append(frame)
    return seen


def lookproof_episode(
    episode: Episode, clock: Clock, frames: Sequence[int] | None = None
) -> LookProofResult:
    """Builds the two look-proof sheets and their checklist.

    Args:
        episode: the validated episode.
        clock: the timed film; pins and frame range come from it.
        frames: explicit frame numbers, or None for the default spread.

    Returns:
        The frame list and the files written.

    Raises:
        LookProofError: a requested frame has not been rendered, is outside the
            film, or the delivery size is not an integer upscale of the grid.
        OSError: an artifact cannot be written.
    """
    width, height = episode.plan.size
    grid_w, grid_h = episode.series.grid
    if width % grid_w or height % grid_h or width // grid_w != height // grid_h:
        raise LookProofError(
            f"plan size {width}x{height} is not an integer upscale of {grid_w}x{grid_h}"
        )
    scale = width // grid_w
    chosen = _unique(list(frames) if frames is not None else default_frames(clock))
    if not chosen:
        raise LookProofError("no frames requested")
    for frame in chosen:
        if not 0 <= frame < clock.duration_frames:
            raise LookProofError(
                f"frame {frame} is outside 0..{clock.duration_frames - 1}"
            )

    paths = {frame: _frame_path(episode, frame) for frame in chosen}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise LookProofError(
            "these frames are not rendered yet: " + ", ".join(missing)
            + " — render the look-proof frames first (scene code should accept a frame list)"
        )

    captions = _load_captions(episode)
    frames_dir = episode.build / "lookproof"
    frames_dir.mkdir(parents=True, exist_ok=True)
    captions_scale = episode.plan.captions.scale
    tiles_full: list[Image.Image] = []
    tiles_phone: list[Image.Image] = []
    rows: list[str] = []
    for frame in chosen:
        logical = np.asarray(Image.open(paths[frame]).convert("RGB"))
        if logical.shape != (grid_h, grid_w, 3):
            raise LookProofError(
                f"frame {frame} is {logical.shape[1]}x{logical.shape[0]}, "
                f"want logical {grid_w}x{grid_h}"
            )
        caption = _caption_at(captions, frame)
        if caption:
            logical = logical.copy()
            burn_caption(logical, caption, captions_scale)
        delivered = Image.fromarray(upscale_nearest(logical, scale))
        tiles_full.append(delivered.resize((width // 2, height // 2), Image.Resampling.LANCZOS))
        tiles_phone.append(
            delivered.resize(
                (PHONE_WIDTH, round(PHONE_WIDTH * height / width)),
                Image.Resampling.LANCZOS,
            )
        )
        caption_note = caption or "(no caption)"
        rows.append(f"| {frame} | {_shot_at(clock, frame)} | {caption_note} |")

    full_path = frames_dir / "sheet_full.png"
    phone_path = frames_dir / "sheet_phone.png"
    readme_path = frames_dir / "lookproof.md"
    _sheet(tiles_full).save(full_path)
    _sheet(tiles_phone).save(phone_path)
    readme_path.write_text(_checklist(episode, chosen, rows, full_path, phone_path))
    return LookProofResult(chosen, full_path, phone_path, readme_path)


def _frame_path(episode: Episode, frame: int) -> Path:
    """Returns the logical PNG path for a frame."""
    return episode.build / "frames" / f"{frame:05d}.png"


def _sheet(tiles: list[Image.Image]) -> Image.Image:
    """Tiles images three per row, padding the last row with empty cells."""
    rows = math.ceil(len(tiles) / SHEET_COLUMNS)
    width = tiles[0].width * SHEET_COLUMNS
    height = tiles[0].height * rows
    sheet = Image.new("RGB", (width, height), (12, 11, 14))
    for slot, tile in enumerate(tiles):
        position = (
            (slot % SHEET_COLUMNS) * tile.width,
            (slot // SHEET_COLUMNS) * tile.height,
        )
        sheet.paste(tile, position)
    return sheet


def _load_captions(episode: Episode) -> list[Caption]:
    """Loads the film's captions, or an empty list without a matching transcript."""
    words_path = episode.build / "voice" / "words.json"
    if not words_path.is_file():
        return []
    try:
        return build_captions(episode.plan, load_words(words_path))
    except ValueError:
        return []


def _caption_at(captions: list[Caption], frame: int) -> str | None:
    """Returns the caption text active at a frame, if any."""
    for caption in captions:
        if caption.frame_in <= frame < caption.frame_out:
            return caption.text
    return None


def _shot_at(clock: Clock, frame: int) -> str:
    """Returns the shot id containing a frame."""
    for take in clock.takes:
        for shot in take.shots:
            if shot.start <= frame < shot.end:
                return shot.id
    return "?"


def _checklist(
    episode: Episode,
    frames: Sequence[int],
    rows: list[str],
    full_path: Path,
    phone_path: Path,
) -> str:
    """Returns the frame manifest and the visual inspection checklist."""
    return "\n".join(
        [
            f"# Look proof — {episode.root.name}",
            "",
            f"Frames: {', '.join(str(frame) for frame in frames)}",
            "",
            "| frame | shot | caption |",
            "|---|---|---|",
            *rows,
            "",
            "## Inspect these two sheets",
            "",
            f"- Full scale: `{full_path}`",
            f"- Phone size (360 px): `{phone_path}`",
            "",
            "Answer these before rendering every frame. A no is a fix, not a note:",
            "",
            "1. **Focus:** what is noticed first in the hook and hero frames, and what competes?",
            "2. **Read:** is every label, number and face legible at 360 px, with a settled hold?",
            "3. **Action:** does each frame differ from the last, or is it the same tableau "
            "relabelled?",
            "4. **Ambient:** which in-world object moves during a hold? Never full-frame dither.",
            "5. **Text:** does any prop, edge or caption cross a face or critical glyph?",
            "6. **Identity:** do recurring characters keep the same face, clothes and proportions?",
            "7. **Join:** does each frame motivate the transition into the next composition?",
            "",
            "Fix the scene code and re-run `studio lookproof`; only then render every frame.",
            "",
        ]
    )
