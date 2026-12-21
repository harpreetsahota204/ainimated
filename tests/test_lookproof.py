"""Tests the pre-render look proof: frame choice, sheets and the checklist."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from studio import cli
from studio.clock import build_clock
from studio.episode import Episode
from studio.lookproof import (
    LookProofError,
    LookProofResult,
    default_frames,
    lookproof_episode,
)
from studio.providers.base import JSONValue
from studio.voice import mock_voice
from studio.words import load_words


def _episode(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> tuple[Episode, object]:
    """Builds a small episode, mock voice and clock; no frames yet."""
    plan_data["size"] = [128, 192]
    series_data["grid"] = [64, 96]
    episode = make_episode()
    voice_dir = episode.build / "voice"
    mock_voice(episode.plan, voice_dir / "voice.wav", voice_dir / "words.json")
    clock = build_clock(episode.plan, load_words(voice_dir / "words.json"))
    return episode, clock


def _write_frames(root: Path, frames: list[int], total: int) -> None:
    """Writes only the requested logical frames, with a moving block."""
    frames_dir = root / "build" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for index in frames:
        frame = np.full((96, 64, 3), (24, 22, 30), dtype=np.uint8)
        x = 4 + (index * 7) % 30
        frame[30:54, x : x + 24] = (226, 87, 31)
        Image.fromarray(frame, mode="RGB").save(frames_dir / f"{index:05d}.png")
    assert total > 0


def test_default_frames_spread_across_shots_and_include_the_ends(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """The default proves frame zero, up to four shots and the last frame."""
    episode, clock = _episode(plan_data, series_data, make_episode)
    frames = default_frames(clock)

    assert frames[0] == 0
    assert clock.duration_frames - 1 in frames
    assert len(frames) == len(set(frames)) <= 6
    for frame in frames:
        assert 0 <= frame < clock.duration_frames
    assert episode.root.is_dir()


def test_lookproof_writes_two_sheets_and_a_checklist(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """Selected frames are tiled at half delivery and at 360 px phone width."""
    episode, clock = _episode(plan_data, series_data, make_episode)
    frames = default_frames(clock)
    _write_frames(episode.root, frames, clock.duration_frames)

    result = lookproof_episode(episode, clock)

    assert result.frames == frames
    for path in (result.full_path, result.phone_path, result.readme_path):
        assert path.is_file()
    full = Image.open(result.full_path)
    phone = Image.open(result.phone_path)
    assert full.width == (128 // 2) * 3
    assert phone.width == 360 * 3
    checklist = result.readme_path.read_text()
    assert "Look proof" in checklist
    assert "Focus" in checklist and "Identity" in checklist
    assert "render every frame" in checklist


def test_lookproof_accepts_explicit_frames(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """A caller can ask for a specific proof set."""
    episode, clock = _episode(plan_data, series_data, make_episode)
    wanted = [0, clock.duration_frames - 1]
    _write_frames(episode.root, wanted, clock.duration_frames)

    result = lookproof_episode(episode, clock, wanted)

    assert result.frames == wanted


def test_lookproof_reports_missing_frames(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """A frame that was never rendered is named in the error."""
    episode, clock = _episode(plan_data, series_data, make_episode)
    _write_frames(episode.root, [0], clock.duration_frames)

    with pytest.raises(LookProofError, match="00001.png"):
        lookproof_episode(episode, clock, [0, 1])


def test_lookproof_rejects_a_frame_outside_the_film(
    plan_data: dict[str, JSONValue],
    series_data: dict[str, JSONValue],
    make_episode,
) -> None:
    """A frame past the clock is refused before reading files."""
    episode, clock = _episode(plan_data, series_data, make_episode)

    with pytest.raises(LookProofError, match="outside"):
        lookproof_episode(episode, clock, [0, clock.duration_frames])


def test_cli_lookproof_prints_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The handler prints the frame list and the three files."""
    result = LookProofResult(
        frames=[0, 2],
        full_path=tmp_path / "sheet_full.png",
        phone_path=tmp_path / "sheet_phone.png",
        readme_path=tmp_path / "lookproof.md",
    )
    monkeypatch.setattr(cli, "_load_or_exit", lambda root: object())
    monkeypatch.setattr(cli, "_load_clock_or_exit", lambda episode: object())
    seen: dict[str, object] = {}

    def fake(episode: object, clock: object, frames: object) -> LookProofResult:
        """Records the requested frames and returns the result."""
        seen["frames"] = frames
        return result

    monkeypatch.setattr(cli, "lookproof_episode", fake)

    cli.cmd_lookproof(argparse.Namespace(episode=tmp_path, frames="0,2", list=False))

    assert seen["frames"] == [0, 2]


def test_cli_lookproof_lists_the_default_frames(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--list`` prints the proof frames without rendering or reading files."""
    monkeypatch.setattr(cli, "_load_or_exit", lambda root: object())
    monkeypatch.setattr(cli, "_load_clock_or_exit", lambda episode: object())
    monkeypatch.setattr(cli, "default_frames", lambda clock: [0, 5, 9])

    cli.cmd_lookproof(argparse.Namespace(episode=tmp_path, frames=None, list=True))

    assert capsys.readouterr().out.strip() == "0 5 9"


def test_cli_lookproof_rejects_bad_frames(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A non-numeric frame list exits with a clear message."""
    monkeypatch.setattr(cli, "_load_or_exit", lambda root: object())
    monkeypatch.setattr(cli, "_load_clock_or_exit", lambda episode: object())

    with pytest.raises(SystemExit, match="comma-separated frame numbers"):
        cli.cmd_lookproof(argparse.Namespace(episode=tmp_path, frames="zero,one", list=False))


def test_lookproof_parser_defaults() -> None:
    """The lookproof subcommand takes an episode and optional frames."""
    parser = cli.build_parser()
    args = parser.parse_args(["lookproof", "episodes/x"])
    assert args.frames is None and args.list is False
    assert parser.parse_args(["lookproof", "episodes/x", "--list"]).list is True
    assert parser.parse_args(["lookproof", "episodes/x", "--frames", "0,5"]).frames == "0,5"
