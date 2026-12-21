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
threshold to make a check pass.

## The critic and the human watch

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
uv run studio qa episodes/<name>        # build/qa.json
uv run studio spend episodes/<name>     # ledger totals
```
