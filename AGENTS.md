# For AI agents working in this repo

This repo is the shorts studio: a code-drawn pixel-art short film pipeline. Read `README.md`
for what `studio` is and what each module does. If you are making an episode, use the
`shorts-studio` skill (`skill/SKILL.md`) instead of guessing.

## Rules

- **Stay in your episode.** When making an episode, edit only `episodes/<name>/`. Do not edit
  `studio/`, `series/`, or other episodes.
- **The clock is the only time source.** Scene code reads `build/clock.json`; never hard-code
  seconds.
- **Draw at the logical grid** (180x320), one frame per film frame, into `build/frames/*.png`
  or `build/logical.mp4`. Never draw at 1080x1920; `studio render` upscales nearest.
- **The voiceover is natural speech** — full conversational sentences, not caption-style
  fragments.
- **The pipeline calls no hosted model API.** Model calls go through `studio.gateway`
  (dry-run by default, cache, ledger); the only model is the local, free voice.
  `studio voice` synthesizes by default; `--dry-run` prices only and `--mock` is the
  free stand-in.
- **No fixed default voice.** Voices are chosen per episode/character in `plan.yaml`.

## Before finishing any change

```sh
uv run pytest
uv run ruff check studio tests
```

Both must pass.

## Layout pointers

- `studio/cli.py` — every pipeline command and its arguments.
- `studio/plan.py`, `studio/series.py` — the two schemas everything validates against.
- `studio/render.py`, `studio/finish.py`, `studio/qa.py` — the frame contract and film checks.
- `studio/gateway.py` — the single door to paid providers; `studio/providers/` holds them.
- `tests/test_pipeline.py` — end-to-end tests on a tiny episode fixture; copy its pattern.
- `episodes/000-smoke/` — working reference episode (`plan.yaml`, `scenes/render.py`).
- `skill/` — symlinked to `~/.claude/skills/shorts-studio`; keep it describing what exists.
