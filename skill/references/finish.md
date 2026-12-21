# Finish — captions and sound

`uv run studio finish episodes/<name>` does both, in one pass, from the episode's logical
frames and the voice:

## Captions

- Built automatically from the plan's narration words and the measured word transcript
  (`studio.captions.build_captions`): at most 6 words or 3 s per caption (`large` captions
  use half that), split at sentence ends and clause punctuation, never crossing a shot
  boundary.
- Burned into the logical frames in the 5x7 pixel bitmap font (`studio.pixelfont`):
  uppercase, warm-white fill with an ink outline, centered above the bottom safe margin.
  Because they are drawn at 180x320, the letters sit on the same pixel grid as the art.
  `plan.yaml`'s `captions.size` is `normal` (42 px cap at 1080) or `large` (84 px, fewer
  words per caption).
- Also written as `build/captions/captions.srt` (for uploads) and `captions.ass` (for tools
  with libass).
- **Captions are the terse on-screen text; the voiceover is the natural spoken script.**
  Don't write a separate caption script — captions are chunks of the narration.

## Sound

- **Plan cues:** `sfx[].cue` names a sound from the library (`studio.sound.make_sfx`):
  `sting`, `whoosh`, `gavel`, `paper_tick`, `paper_land`, `paper_land_alt`, `lens_click`,
  `paper_return`, `brush_accent`, `path_tick`, `payoff_stab`, `resolve_chord`,
  `final_resolve`. Each cue's peak is placed on its clock frame.
- **Score:** a synthesized music bed, used when the plan has no `music:` block; it is ducked
  ~12 dB under active narration and carved around each cue.
- **Music:** with a `music:` block, `studio finish` uses that episode-relative track instead
  of the synthesized bed: trimmed to the clock or looped with a short crossfade, faded,
  ducked under narration and carved around each cue. Find a CC0 track once with
  `studio music search "<query>"`, then `studio music fetch <id> --out <episode>/assets/music`;
  the fetch writes `CREDITS.md` beside it. Only this step (and the one-time voice-model
  download) uses the network — `finish` reads the local file.
- **Voice:** `studio voice` synthesizes each shot with its `speaker:` from the plan's
  `voices:` block (any of the nine Qwen3-TTS CustomVoice preset speakers, per narrator or
  character), then faster-whisper measures word timings; the joined WAV is placed at
  `plan.lead_in` seconds so it lines up with the clock's frames. On the no-narration route
  (`studio voice --silent`) that WAV is silent, the score plays without ducking, and the
  captions still burn from the same words.
- **Mastering:** two-pass loudness normalisation to **−14 LUFS** integrated, true peak under
  −2 dBTP (`build/audio/mix.wav`; stems `score.wav`, `nonvoice.wav`, `mix_raw.wav` beside it).

## Output

`episodes/<name>/episode.mp4` — 1080x1920 H.264 + AAC, 24 fps, with captions burned in.
`build/picture.mp4` (from `studio render`) is the caption-free picture for review.

Then run QA: `uv run studio qa episodes/<name>` (see `references/qa.md`).
