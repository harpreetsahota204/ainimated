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
- **The voice route is the user's decision, not an assumption.** Before the voice stage, ask
  whether to narrate with the local Qwen3-TTS model (~4.5 GB, free, on-device) or to make
  the film without narration (`studio voice --silent`: score and sound effects only). Do
  not install the model without a yes, and do not treat `--mock` as the no-model answer —
  it is an audible test/race stand-in.
- **The pipeline calls no hosted model API.** Model calls go through `studio.gateway`
  (dry-run by default, cache, ledger); the only model is the local, free voice.
  `studio voice` synthesizes by default; `--dry-run` prices only, `--mock` is the free
  audible stand-in, and `--silent` writes no narration at all.
- **The film pipeline stays offline.** `render`, `finish` and `qa` read local files and
  never call the network. The only network steps are `studio music search|fetch` (a
  one-time CC0 asset download) and the one-time voice model fetch (`studio setup` or the
  first real `studio voice`). Never make a stage depend on a network call.
- **No fixed default voice.** Voices are chosen per episode/character in `plan.yaml`.
- **Caption size is the user's choice.** Ask for `normal` (42 px cap, up to six words) or
  `large` (84 px, up to three words) and record `captions: {size: ...}` in `plan.yaml`; the
  finish and review stages both honor it.
- **Look proof before the full render.** Render frame 0, a pin from up to four spread shots
  and the last frame, run `studio lookproof`, and inspect both sheets before rendering every
  frame. It is the cheapest place to catch an aesthetic problem.
- **Review before the human gate.** `studio review EPISODE` writes measured craft checks and
  retained evidence to `build/review/`; fix its failures, then get the independent critic,
  then the human watch. The report is measurements, not a verdict.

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
- `studio/lookproof.py`, `studio/review.py` — the pre-render look proof and the measured craft review.
- `studio/gateway.py` — the single door to paid providers; `studio/providers/` holds them.
- `tests/test_pipeline.py` — end-to-end tests on a tiny episode fixture; copy its pattern.
- `episodes/000-smoke/` — working reference episode (`plan.yaml`, `scenes/render.py`).
- `skill/` — symlinked to `~/.claude/skills/shorts-studio`; keep it describing what exists.
