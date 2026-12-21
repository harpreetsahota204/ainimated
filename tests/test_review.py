"""Tests the measured review stage: evidence, motion, cadence and captions.

Synthetic frames keep each check's failure mode visible: a large moving block
is coherent motion, speckle redraw is noise, a static film has no motion at
all, and a long word overflows the caption margin.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from studio import cli, review
from studio.clock import build_clock
from studio.episode import Episode
from studio.providers.base import JSONValue
from studio.review import Finding, ReviewReport, ReviewResult, review_episode
from studio.voice import mock_voice
from studio.words import load_words


def _prepare(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
    *,
    mode: str = "move",
    suffix: str = "",
    caption_size: str | None = None,
) -> tuple[Episode, object]:
    """Builds a 64x96 episode, mock voice, clock and synthetic frames.

    Args:
        plan_data: the mutable fixture plan.
        series_data: the mutable fixture series.
        make_episode: the conftest factory.
        mode: frame pattern: ``move``, ``speckle``, ``static`` or ``gray``.
        suffix: appended to the first shot's narration.
        caption_size: ``normal`` or ``large``; None leaves the default.

    Returns:
        The episode and its clock.
    """
    plan_data["size"] = [128, 192]
    series_data["grid"] = [64, 96]
    plan_data["takes"][0]["shots"][0]["words"] += suffix
    if caption_size:
        plan_data["captions"] = {"size": caption_size}
    episode = make_episode()
    voice_dir = episode.build / "voice"
    mock_voice(episode.plan, voice_dir / "voice.wav", voice_dir / "words.json")
    clock = build_clock(episode.plan, load_words(voice_dir / "words.json"))
    _write_frames(episode.root, clock.duration_frames, mode)
    return episode, clock


def _write_frames(root: Path, count: int, mode: str) -> None:
    """Writes logical frames whose pattern exercises one review check."""
    frames_dir = root / "build" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        frame = np.full((96, 64, 3), (24, 22, 30), dtype=np.uint8)
        block = index // 6
        if mode == "move":
            x = 4 + (block * 8) % 30
            frame[30:54, x : x + 24] = (226, 87, 31)
        elif mode == "speckle":
            rng = np.random.default_rng(block)
            mask = rng.random((96, 64)) < 0.12
            frame[mask] = (230, 220, 210)
        elif mode == "gray":
            frame[70:96, :, :] = 120
        elif mode != "static":
            raise AssertionError(mode)
        Image.fromarray(frame, mode="RGB").save(frames_dir / f"{index:05d}.png")


def _findings(episode: Episode, clock: object) -> dict[str, Finding]:
    """Runs review and returns findings keyed by check id."""
    result = review_episode(episode, clock)
    return {finding.check: finding for finding in result.report.findings}


def test_review_writes_evidence_and_reports(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
    tmp_path: Path,
) -> None:
    """A moving film gets the full evidence set and both report files."""
    episode, clock = _prepare(plan_data, series_data, make_episode)
    result = review_episode(episode, clock)

    assert result.report_path.is_file()
    assert result.json_path.is_file()
    data = json.loads(result.json_path.read_text())
    assert data["episode"] == episode.root.name
    assert data["delivery"] == [128, 192]
    assert "findings" in data and "passed" in data

    review_dir = episode.build / "review"
    for name in ("poster.png", "overview.png", "sheet_00.png", "manifest.txt"):
        assert (review_dir / name).is_file()
    pins = sorted((review_dir / "pins").glob("*.png"))
    assert pins, "one still per plan pin"
    assert all(Image.open(path).size == (128, 192) for path in pins)
    assert "frame" in (review_dir / "manifest.txt").read_text()
    assert "Review —" in result.report_path.read_text()


def test_speckle_redraw_is_flagged_as_noise(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """Changes spread thinly across the frame count as noise, not motion."""
    episode, clock = _prepare(plan_data, series_data, make_episode, mode="speckle")
    findings = _findings(episode, clock)

    assert findings["motion.noise"].status == "fail"
    assert findings["motion.noise_pairs"].status == "fail"


def test_coherent_block_motion_is_not_noise(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """One larger moving object keeps the high-frequency share low."""
    episode, clock = _prepare(plan_data, series_data, make_episode, mode="move")
    findings = _findings(episode, clock)

    assert findings["motion.noise"].status == "pass"
    assert findings["motion.structural"].status != "fail"


def test_static_film_has_absent_motion(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """A film where nothing changes fails the absence check, not just warns."""
    episode, clock = _prepare(plan_data, series_data, make_episode, mode="static")
    findings = _findings(episode, clock)

    assert findings["motion.absent"].status == "fail"
    assert findings["composition.duplicate"].status == "pass"
    assert "d=0/256" in findings["composition.duplicate"].detail


def test_caption_overflow_is_a_failure(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """A word wider than the safe margin cannot be burned without clipping."""
    episode, clock = _prepare(
        plan_data,
        series_data,
        make_episode,
        suffix=" pneumonoultramicroscopicsilicovolcanoconiosis",
    )
    findings = _findings(episode, clock)

    assert findings["captions.overflow"].status == "fail"
    assert "past the safe margin" in findings["captions.overflow"].detail


def test_review_measures_the_plan_s_caption_scale(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """Large captions are measured at twice the height, not the normal size."""
    episode, clock = _prepare(
        plan_data, series_data, make_episode, mode="move", caption_size="large"
    )
    findings = _findings(episode, clock)

    # 7 logical glyph pixels x scale 2 x on-screen upscale 2 = 28 px here.
    assert findings["captions.size"].value == 28.0
    assert "delivered cap height 28px" in findings["captions.size"].detail


def test_caption_contrast_on_a_mid_grey_band_is_flagged(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """Captions on a mid-grey background lose contrast against both fill and ink."""
    episode, clock = _prepare(plan_data, series_data, make_episode, mode="gray")
    findings = _findings(episode, clock)

    assert findings["captions.contrast"].status in ("warn", "fail")
    assert findings["captions.size"].status in ("pass", "warn")


def test_noise_ratio_separates_speckle_from_a_moving_block() -> None:
    """The coherence metric is high for spread noise and low for an object."""
    base = np.full((96, 64, 3), 20, dtype=np.uint8)
    moving = base.copy()
    moving[30:54, 4:28] = (226, 87, 31)
    moved = base.copy()
    moved[30:54, 20:44] = (226, 87, 31)
    noise = base.copy()
    rng = np.random.default_rng(0)
    noise[rng.random((96, 64)) < 0.3] = 230

    assert review._noise_ratio(moving, moved) < 0.5
    assert review._noise_ratio(base, noise) > 0.8


def test_cli_review_exits_on_failure_and_strict_warns(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Failures always exit 1; warnings only do under ``--strict``."""
    failing = ReviewReport(
        episode="ep",
        fps=24,
        duration_seconds=1.0,
        logical=(64, 96),
        delivery=(128, 192),
        evidence={},
        findings=[Finding("motion.noise", "fail", "bad")],
    )
    result = ReviewResult(failing, tmp_path / "report.md", tmp_path / "review.json")
    monkeypatch.setattr(cli, "_load_or_exit", lambda root: object())
    monkeypatch.setattr(cli, "_load_clock_or_exit", lambda episode: object())
    monkeypatch.setattr(cli, "review_episode", lambda episode, clock: result)

    with pytest.raises(SystemExit):
        cli.cmd_review(argparse.Namespace(episode=tmp_path, strict=False))

    warning = ReviewReport(
        episode="ep",
        fps=24,
        duration_seconds=1.0,
        logical=(64, 96),
        delivery=(128, 192),
        evidence={},
        findings=[Finding("motion.noise", "warn", "meh")],
    )
    result = ReviewResult(warning, tmp_path / "report.md", tmp_path / "review.json")
    monkeypatch.setattr(cli, "review_episode", lambda episode, clock: result)
    cli.cmd_review(argparse.Namespace(episode=tmp_path, strict=False))
    with pytest.raises(SystemExit):
        cli.cmd_review(argparse.Namespace(episode=tmp_path, strict=True))


def test_review_parser_defaults() -> None:
    """The review subcommand takes an episode and an optional strict flag."""
    parser = cli.build_parser()
    args = parser.parse_args(["review", "episodes/x"])
    assert (str(args.episode), args.strict) == ("episodes/x", False)
    assert parser.parse_args(["review", "episodes/x", "--strict"]).strict is True
