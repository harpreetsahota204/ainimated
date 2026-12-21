---
name: shorts-studio
description: Make a vertical pixel-art short film from a true story, drawn entirely by code. Use when writing, planning, drawing or finishing an episode in the ainimated repo — script, sources, plan.yaml, per-episode scene code, render, captions, sound and QA.
---

# Shorts studio

Turn one true story into a vertical (1080x1920) pixel-art short film. The picture is drawn
by code the episode carries; the pipeline (`studio` CLI) owns the voice, the clock, the
frame contract, captions, sound and QA.

Read the reference for the stage you are on — each one is short:

| Reference | Read it for |
|---|---|
| `references/story.md` | script, narration voice, sourcing, the retell test |
| `references/look.md` | the hi-bit pixel-art aesthetic: grid, cel-shaded volume, colour, motion, what reads amateur |
| `references/render.md` | writing the episode's scene code (any language) and its frame contract |
| `references/finish.md` | captions, sound cues, the sound mix |
| `references/qa.md` | the automated checks, the critic, the human watch |

## The stages, in order

1. **Story** — write `episodes/<name>/script.md` and `sources.md`. True story only; every
   factual claim gets a source line. **Human gate: the script must be approved before you
   draw anything.**
2. **Plan** — write `plan.yaml` (takes → shots → pins anchored to narration words, `sfx`
   cues). **Ask the user's caption size**: `normal` (42 px cap at 1080, up to six words) or
   `large` (84 px, up to three words, more of the frame covered), and record it as
   `captions: {size: ...}`. Optionally add a `music:` block for an external CC0 bed (see
   `references/finish.md`); with no block the film uses the synthesized score. Validate with
   `uv run studio check episodes/<name>`.
3. **Voice** — **Human gate: ask whether to narrate with the local voice model or to make
   the film without narration.** The model is Qwen3-TTS CustomVoice: free and on-device,
   but it needs `uv sync --extra voice` and a one-time ~4.5 GB `uv run studio setup`. Never
   install it without a yes.
   - **Model route:** `uv run studio voice episodes/<name>` synthesizes every shot ($0;
     `--dry-run` only prices, `--device cpu` runs off Apple Silicon). Each shot is spoken by
     its `speaker:` from the plan's `voices:` block: any of the nine preset speakers
     (`vivian`, `serena`, `uncle_fu`, `dylan`, `eric`, `ryan`, `aiden`, `ono_anna`,
     `sohee`) for the narrator or any character, with an optional `instruct:` direction.
   - **No-narration route:** `uv run studio voice episodes/<name> --silent` writes a silent
     narration track, so the film is its score and sound effects; it needs no extra and no
     download. Keep the plan's `voices:` block (the schema requires a speaker per shot) —
     the silent route ignores the speakers, and each shot's words still time the clock and
     burn as captions.
   - `--mock` is neither route: an audible per-word tone for tests and races, never the
     answer to "don't use the model".

   Then `uv run studio clock episodes/<name>` writes `build/clock.json` — the single time
   source.
4. **Scene code and look proof** — write the episode's scene code in `episodes/<name>/scenes/`
   in whatever language or stack you choose. It reads `build/clock.json` and draws logical
   180x320 frames into `build/frames/*.png` (or `build/logical.mp4`), one per film frame, and
   it must be able to render a single frame or a short frame list. Run `uv run studio lookproof episodes/<name> --list` for the proof frames (frame 0,
   a pin from up to four spread shots and the last frame), render them, then run
   `uv run studio lookproof episodes/<name>`, and read both the full-scale and 360 px sheets
   plus its checklist. Fix the scene code and re-run until focus, read, action, ambient
   motion, text protection and character identity hold. **Only then render every frame** — a
   full render before the look proof is inspected wastes the expensive step.
5. **Render** — `uv run studio render episodes/<name>` checks the grid and frame count,
   upscales nearest 6x and encodes `build/picture.mp4`.
6. **Finish** — `uv run studio finish episodes/<name>` burns captions in the pixel font and
   muxes the sound mix into `episodes/<name>/episode.mp4`. With a `music:` block it uses
   that track as the bed (ducked under the voice, carved around cues); otherwise the
   synthesized score.
7. **Review** — `uv run studio review episodes/<name>` writes evidence and a measured craft
   report to `build/review/` (motion coherence, redraw share, cadence, composition
   repetition, caption overflow/contrast/size). Read `report.md` and the sheets, fix every
   failure, then get the independent critic from `references/qa.md`. Re-run once after
   fixes; `--strict` also fails warnings.
8. **QA** — `uv run studio qa episodes/<name>` writes `build/qa.json` and exits non-zero on a
   failed check. Fix and re-run until it passes, then **human gate: the film is watched.**

## Hard rules

- **The voiceover is natural speech.** Write the narration as full, flowing, conversational
  sentences — the way someone actually talks. It must sound *more* natural than the captions
  on screen, never choppier, never a headline or keyword list. See `references/story.md`.
- **Pixels are visible squares.** Draw at the series' logical grid (180x320), never at output
  resolution. The pipeline upscales nearest; never draw anti-aliased, blurred or smoothly
  resampled shapes. Shade and blend with checkerboard/patterned dither, not smooth gradients.
- **Any colour is allowed.** The series palette is the house accent set, not a lock.
- **The clock is the only time source.** Every shot, pin and cue time comes from
  `build/clock.json`; never type a time in seconds into scene code.
- **Stay inside `episodes/<name>/`.** Do not edit `studio/`, `series/`, or other episodes.
- **Ask before using the voice model.** The local Qwen3-TTS model is a ~4.5 GB download;
  get a yes for it, or the user's choice of `--silent` (score and sound effects only),
  before the voice stage. `--mock` is a test stand-in, never the answer to "no model".
- **The pipeline calls no hosted model API.** The picture is code and costs $0; the voice is
  a local model and costs $0. Model calls go through the gateway (dry-run by default).
  `studio voice` synthesizes by default; `--dry-run` prices only, `--mock` is the audible
  stand-in, and `--silent` writes no narration.

## What exists today

- `studio setup | check | voice [--dry-run|--mock|--silent] | clock | lookproof | render | finish | review | qa | spend`
- `studio music search|fetch` — CC0 track fetch (network, one-time, like `studio setup`):
  an episode-relative `music:` block; the synth bed remains the offline default
- `series/shorts/series.yaml` — the look contract (`look`, `lens`, `grid`, palette, cast)
- `episodes/000-smoke/` — the working reference: `plan.yaml` and `scenes/render.py`. Read it
  before writing your own scene code.

## Voices in plan.yaml

```yaml
voices:
  narrator:
    speaker: ryan                 # one of the nine preset speakers
    instruct: "Talk naturally, like telling a friend a story."   # optional
  daughter:
    speaker: vivian               # a character can have her own voice
```

Each shot names its `speaker:` (default `narrator`). A shot's `speaker` must be a key in
`voices:`.
