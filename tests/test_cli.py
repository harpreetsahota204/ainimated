"""Tests the CLI's voice routes and the one-time model download.

The voice command changed from opt-in (``--spend``) to real-by-default, so these
tests pin the routing: no flag synthesizes, ``--dry-run`` prices only, ``--mock``
writes the audible stand-in, ``--silent`` writes no narration, and ``studio
setup`` fetches the weights without loading the model.
"""

from __future__ import annotations

import argparse
import sys
import types
from pathlib import Path

import pytest

from studio import cli
from studio.providers.base import ProviderError
from studio.providers.qwen_tts import MODEL_ID, QwenTTSProvider
from studio.voice import RealVoiceResult, StandInVoiceResult


class FakeEpisode:
    """The pieces of an episode the voice command reads."""

    def __init__(self, root: Path) -> None:
        """Points the fake episode at ``root`` and gives it a disposable build folder."""
        self.root = root
        self.build = root / "build"
        self.plan = object()


def _voice_args(root: Path, **overrides: object) -> argparse.Namespace:
    """Builds the namespace the voice handler receives from the parser.

    Args:
        root: the episode folder.
        **overrides: flag values to replace, e.g. ``dry_run=True``.

    Returns:
        A namespace with the parser's defaults and the requested overrides.
    """
    values: dict[str, object] = {
        "episode": root,
        "mock": False,
        "silent": False,
        "dry_run": False,
        "spend": False,
        "device": "cpu",
        "revision": None,
        "asr_model": "small",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_voice_synthesizes_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """With no flag, the command asks the real voice stage to spend.

    The provider is local and free, so this is the ordinary route now; ``spend``
    is still the gateway's explicit opt-in, chosen by the command.
    """
    episode = FakeEpisode(tmp_path)
    seen: dict[str, object] = {}

    def fake_real(
        plan: object,
        cache: object,
        ledger: object,
        provider: QwenTTSProvider,
        *,
        spend: bool,
        **kwargs: object,
    ) -> RealVoiceResult:
        """Records the route and returns a successful result."""
        seen["spend"] = spend
        seen["device"] = provider.device
        return RealVoiceResult(
            tmp_path / "voice.wav", tmp_path / "words.json", 3, ["ryan"], 2.0, not spend
        )

    monkeypatch.setattr(cli, "_load_or_exit", lambda root: episode)
    monkeypatch.setattr(cli, "real_voice", fake_real)

    cli.cmd_voice(_voice_args(tmp_path))

    assert seen == {"spend": True, "device": "cpu"}


def test_voice_dry_run_prices_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``--dry-run`` passes ``spend=False`` so the gateway only prices the clips."""
    episode = FakeEpisode(tmp_path)
    seen: dict[str, bool] = {}

    def fake_real(
        plan: object,
        cache: object,
        ledger: object,
        provider: object,
        *,
        spend: bool,
        **kwargs: object,
    ) -> RealVoiceResult:
        """Records the spend flag and returns a dry-run result."""
        seen["spend"] = spend
        return RealVoiceResult(
            tmp_path / "voice.wav", tmp_path / "words.json", 3, ["ryan"], 0.0, True
        )

    monkeypatch.setattr(cli, "_load_or_exit", lambda root: episode)
    monkeypatch.setattr(cli, "real_voice", fake_real)

    cli.cmd_voice(_voice_args(tmp_path, dry_run=True))

    assert seen["spend"] is False


def test_voice_mock_route_skips_the_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--mock`` writes the stand-in and never calls the real voice stage."""
    episode = FakeEpisode(tmp_path)
    called: dict[str, bool] = {}

    def fake_mock(plan: object, voice_path: Path, words_path: Path) -> StandInVoiceResult:
        """Records the route and returns a stand-in result."""
        called["mock"] = True
        return StandInVoiceResult(voice_path, words_path, 2, 1.0)

    def fail_real(*args: object, **kwargs: object) -> RealVoiceResult:
        """Fails if the mock route accidentally reaches the real stage."""
        raise AssertionError("real voice should not run for --mock")

    monkeypatch.setattr(cli, "_load_or_exit", lambda root: episode)
    monkeypatch.setattr(cli, "mock_voice", fake_mock)
    monkeypatch.setattr(cli, "real_voice", fail_real)

    cli.cmd_voice(_voice_args(tmp_path, mock=True))

    assert called == {"mock": True}


def test_voice_silent_route_skips_the_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--silent`` writes no narration and never calls the real voice stage.

    This is the route for an author who declined the local model: the film keeps
    its score and sound effects, and nothing is spoken.
    """
    episode = FakeEpisode(tmp_path)
    called: dict[str, bool] = {}

    def fake_silent(plan: object, voice_path: Path, words_path: Path) -> StandInVoiceResult:
        """Records the route and returns a silent-track result."""
        called["silent"] = True
        return StandInVoiceResult(voice_path, words_path, 2, 1.0)

    def fail_real(*args: object, **kwargs: object) -> RealVoiceResult:
        """Fails if the silent route accidentally reaches the real stage."""
        raise AssertionError("real voice should not run for --silent")

    monkeypatch.setattr(cli, "_load_or_exit", lambda root: episode)
    monkeypatch.setattr(cli, "silent_voice", fake_silent)
    monkeypatch.setattr(cli, "real_voice", fail_real)

    cli.cmd_voice(_voice_args(tmp_path, silent=True))

    assert called == {"silent": True}


def test_mock_and_dry_run_are_rejected_together(tmp_path: Path) -> None:
    """The two routes contradict each other, so the command refuses both."""
    with pytest.raises(SystemExit, match="choose one route"):
        cli.cmd_voice(_voice_args(tmp_path, mock=True, dry_run=True))


def test_mock_and_silent_are_rejected_together(tmp_path: Path) -> None:
    """A film cannot both speak with the stand-in and have no narration."""
    with pytest.raises(SystemExit, match="choose one route"):
        cli.cmd_voice(_voice_args(tmp_path, mock=True, silent=True))


def test_silent_and_dry_run_are_rejected_together(tmp_path: Path) -> None:
    """``--silent`` writes files, so pricing them makes no sense."""
    with pytest.raises(SystemExit, match="choose one route"):
        cli.cmd_voice(_voice_args(tmp_path, silent=True, dry_run=True))


class FakeProvider:
    """A stand-in provider that reports a fixed snapshot path."""

    def __init__(self, snapshot: Path, revision: str | None = None) -> None:
        """Stores the path ``download`` should return and the revision it was given."""
        self.snapshot = snapshot
        self.revision = revision

    def download(self, revision: str | None = None) -> Path:
        """Returns the stored snapshot path, ignoring the revision."""
        return self.snapshot


def test_setup_downloads_weights(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``studio setup`` reports the model and snapshot without loading the model."""
    monkeypatch.setattr(
        cli, "QwenTTSProvider", lambda revision=None: FakeProvider(tmp_path, revision)
    )

    cli.cmd_setup(argparse.Namespace(revision="abc123"))

    output = capsys.readouterr().out
    assert MODEL_ID in output and "abc123" in output and str(tmp_path) in output


def test_provider_download_uses_the_hub_snapshot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The provider delegates to ``huggingface_hub.snapshot_download``."""
    module = types.ModuleType("huggingface_hub")
    seen: dict[str, str | None] = {}

    def snapshot_download(repo_id: str, revision: str | None = None) -> str:
        """Records the request and returns the fake snapshot folder."""
        seen["repo_id"] = repo_id
        seen["revision"] = revision
        return str(tmp_path)

    module.snapshot_download = snapshot_download  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)

    assert QwenTTSProvider(revision="abc123").download() == tmp_path
    assert seen == {"repo_id": MODEL_ID, "revision": "abc123"}


def test_download_explains_a_missing_voice_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the extra, the error names the install command."""
    monkeypatch.setitem(sys.modules, "huggingface_hub", None)

    with pytest.raises(ProviderError, match="voice extra"):
        QwenTTSProvider().download()
