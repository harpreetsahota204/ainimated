# QA and review

`uv run studio qa episodes/<name>` runs the automated checks on `episode.mp4`, prints the
numbers, writes `build/qa.json`, and exits non-zero if any check fails.

## Automated checks (numbers, not opinions)

- **Format:** 1080x1920, 24.00 fps, duration within 1 frame of `duration_frames`, audio
  stream present.
- **Motion:** frame 0 is not black or flat; no frozen stretch of 0.5 s or longer; no
  single-frame flashes. (A film that sits still for too long fails here — give every shot
  ambient motion.)
- **Audio:** integrated loudness −14 LUFS ±1, true peak under −1 dBTP, no accidental
  silences.

Fix the cause and re-run `studio render` / `studio finish` / `studio qa`. Don't lower a
threshold to make a check pass. A passing report is the floor, not the verdict.

## Measured review

`uv run studio review episodes/<name>` asks whether the film reads, not just whether it is
valid. It is deterministic and offline: measurements plus retained stills, no model calls.
It writes `build/review/report.md` (human), `review.json` (agent) and the evidence set under
`build/review/` — poster, one still per pin, contact sheets with `manifest.txt`, an overview
rhythm sheet, and transition strips.

Before the full render, `studio lookproof` is the cheap visual gate: read its full and phone
sheets and fix the composition first. Review then measures the finished film. The checks:

- **Motion:** the high-frequency share of change (animated dither or redrawing counted as
  motion), the share of shots that redraw most of the frame every few frames, and a film
  with no motion at all. Held stills are reported, not failed: a deliberate hold is valid.
- **Cadence:** long pin gaps and overlong shots.
- **Composition:** near-duplicate pin stills by perceptual hash, reported rather than failed.
- **Captions:** overflow past the safe margin, contrast against the pixels behind the text,
  delivered cap height against the plan's `normal`/`large` choice, and whether the opening
  carries text.

Failures exit nonzero; `--strict` also fails warnings. Fix the failures and re-run. The
measured report is a floor for the critic and the human watch, not a substitute for either.

## Voice honesty

The voice route is a user choice made before the voice stage:

- **Narrated route:** the finished film uses the local Qwen3-TTS read and a measured word
  transcript. If the read is too slow, adjust the performance or apply a documented,
  pitch-preserving tempo change and re-transcribe; never reuse stale word timings.
- **Silent route:** `--silent` is a valid finished film when the user chooses it. The picture,
  captions, score, and sound effects carry the story.
- **Mock route:** `--mock` is for tests and races only. Label its report and review copy
  **MOCK VOICE — NOT NARRATED**. Never call a tone-per-word soundtrack a finished narrated
  film, and never use mock as a substitute for the user's no-model choice.

## Evidence before judgment

`studio review` generates the review evidence described in `references/render.md`; inspect
it rather than reconstructing the film from its MP4. At minimum:

- The frame-zero poster and a first-three-seconds hook sheet.
- Settled full-resolution stills for the wide, close-up, cutaway, hero, and final frames, plus
  `manifest.txt` mapping each contact-sheet tile to its shot and frame.
- Contact sheets and a 360 px-wide phone sheet for text and focal hierarchy.
- Frame strips across every take join and every fast action or numerical reveal.
- The SRT/ASS captions, checked for clipped lines, one-word orphan captions, and captions
  covering the subject.
- A deterministic render check and the final `build/qa.json`.

Look at the first and last half-second of every shot. A pin can be correct while the motion
between pins is broken. If a generic pop/cut detector is confused by dither, inspect the
implicated strips and report the limitation; do not silence the detector or call every spike
intentional without looking.

## Sound review is measured too

In addition to loudness:

- Measure the **non-voice** stem's loudest 100 ms. On a narrated film, the payoff should own
  the strongest non-voice hit, within one frame of its clock cue. A louder outro or unrelated
  music peak usually means the mix is upside down.
- If a dramatic pause keeps narration running, call it a **non-voice dropout**, not full-mix
  silence. Measure and report the stem separately. Do not claim a planned silence passed when
  the voice was still speaking.
- Check that the email, impact, or moving part and its cue share the same clock frame.

Audio that was measured but not auditioned must be reported that way.

## The independent critic

Use a fresh reviewer who did not build the film. Give them a compact evidence set rather than
hundreds of images: the hook sheet, overview, hero and ending, representative problem shots,
the plan/script, sources, and QA reports. More images are not automatically better; keep the
set small enough for the reviewer's context.

Ask the reviewer to default to reject and answer:

1. From the frames alone, what is the film's one-sentence message? Does the twist survive?
2. What is the focal order in the first frame and the hero frame?
3. Are any names swapped, props wrong for the beat, faces or glyphs occluded, or reads cut
   before they can register?
4. Which shots are static tableaux with ambient noise rather than acted scenes?
5. Do the recurring object, colour role, and transitions make the film feel continuous?
6. Do the sound measurements put the payoff in the right place?
7. What are the P0/P1 defects, with filenames or timestamps and measurable fixes? End with
   `ship` or `one more pass` and the single weakest shot.

Fix the must-fix findings, re-render, and get one re-check. Do not report the film as reviewed
if the critic was skipped or failed to return a verdict. Preserve the critic's findings and the
changes in a short delivery note.

In a race lane, spawn a fresh subagent as the critic. Subagents inherit the lane's pinned
model and count toward its spend, so the race stays a fair comparison. If subagents are
unavailable or the critic fails to return a verdict, work through the seven questions as a
self-check, state that an independent critic was unavailable, and leave the verdict to the
human comparing lanes.

## The human watch

QA only checks craft. A film can pass every number and still not be a story.

- **Retell test:** watch the finished film and retell it in one sentence — the twist must
  survive.
- **Hook:** does something happen in the first 2 seconds?
- **Pixels:** watch at phone size — are the pixels crisp, no blur or anti-aliasing, dither
  used with intent, any shot dead or muddy?
- **Sync:** do pins and cues land on their words? Does the narration sound like a person
  talking, and do the captions stay readable?
- **Gate:** the human watches the finished film before it is done.

## Useful commands

```bash
uv run studio check episodes/<name>     # plan + series schema
uv run studio voice episodes/<name>            # local model narration
uv run studio voice episodes/<name> --silent   # no narration: score + sfx only
uv run studio voice episodes/<name> --mock     # audible stand-in (tests, races)
uv run studio clock episodes/<name>     # build/clock.json
uv run studio render episodes/<name>    # build/picture.mp4
uv run studio finish episodes/<name>    # episode.mp4
uv run studio review episodes/<name>    # build/review/report.md + evidence
uv run studio qa episodes/<name>        # build/qa.json
uv run studio spend episodes/<name>     # ledger totals
```
