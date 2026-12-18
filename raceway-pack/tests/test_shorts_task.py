"""The shorts task pack, end to end: seed a workspace and pass its own gate.

This pack lives outside the raceway repo (in video_director), so its smoke
test does too. If the example episode, its scene code, the gate or the brief
drifts out of sync, this fails. It runs ``uv sync`` and the full pipeline in a
temporary workspace (ffmpeg required) and never calls a model.

Run it from the raceway repo so its venv supplies the engine:

    cd ../raceway && uv run pytest ../video_director/raceway-pack/tests
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from raceway import race
from raceway.task import load_task

PACK = Path(__file__).resolve().parents[1] / "shorts"


def _run(workspace: Path, *args: str) -> None:
    """Runs one pipeline command in the lane workspace, failing loudly on error."""
    subprocess.run(
        ["uv", "run", *args], cwd=workspace, check=True, capture_output=True, text=True
    )


def test_shorts_gate_passes_on_a_valid_episode(tmp_path: Path) -> None:
    """The example episode, rendered as a lane's answer, passes the gate."""
    workspace = tmp_path / "ws"
    pack = load_task(PACK)
    config = race.RaceConfig(idea="the clockmaker's race", task=pack, models=("a", "b"))
    race.seed_workspace(config, workspace)
    shutil.copytree(workspace / "episodes" / "example", workspace / "episodes" / "race")

    _run(workspace, "studio", "voice", "episodes/race", "--mock")
    _run(workspace, "studio", "clock", "episodes/race")
    _run(workspace, "python", "episodes/race/scenes/render.py")
    _run(workspace, "studio", "render", "episodes/race")
    _run(workspace, "studio", "finish", "episodes/race")

    result = race.gate(workspace, pack)
    assert result.passed, result.detail


def test_shorts_gate_requires_the_rendered_film(tmp_path: Path) -> None:
    """The example's text files alone fail: scene code and the QA-passing film are required."""
    workspace = tmp_path / "ws"
    pack = load_task(PACK)
    config = race.RaceConfig(idea="the clockmaker's race", task=pack, models=("a", "b"))
    race.seed_workspace(config, workspace)
    shutil.copytree(workspace / "episodes" / "example", workspace / "episodes" / "race")

    result = race.gate(workspace, pack)
    assert not result.passed
    assert "episode.mp4" in result.detail


def test_shorts_gate_fails_without_the_episode(tmp_path: Path) -> None:
    """An empty workspace fails every gate command with readable output."""
    pack = load_task(PACK)
    config = race.RaceConfig(idea="x", task=pack, models=("a", "b"))
    workspace = tmp_path / "ws"
    race.seed_workspace(config, workspace)

    result = race.gate(workspace, pack)
    assert not result.passed
    assert "missing or empty" in result.detail
