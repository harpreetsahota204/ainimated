# Look — hi-bit pixel-art story films

The series is **hi-bit pixel-art story films**: modern pixel art with readable faces,
richer colour, cel-shaded volume, and local pixel glow. "8-bit" is only a public
shorthand for crisp squares. The contract lives in `series/shorts/series.yaml`
(`look`, `lens`, `grid`). Read it before drawing.

## The direction contract

The grid and palette are necessary, but they do not make a shot directed. Before scene
code, write one visual rule for the episode and a short shot card for every pin. This makes
the aesthetic checkable instead of aspirational.

**The episode's visual rule names:**

- **Constant:** one object, silhouette, or shape that recurs across at least three story
  beats. Let it change role as the story changes: a fan can become a network node, then a
  chart mark. A recurring colour alone is not a motif.
- **Accent:** what the reserved colour means, and where it must not appear. If everything
  carries the accent, the viewer gets no hierarchy.
- **Depth:** the background, mid-ground, and subject values. Use hue-tinted darks rather than
  a flat black stage.
- **Native move:** the one transformation animation can express better than a caption: an
  object morph, a scale jump, a match through time, or a cause becoming visible.

**Each pin's `shot:` text must answer:**

1. **Focus:** what should the viewer notice first, and what may compete with it?
2. **Read:** what must be understood, in what order? Give each information-bearing reveal a
   settled hold after it stops moving. As a starting point, allow at least 1.25 s for a
   two-value comparison and 2 s for a document or message; longer text needs longer.
3. **Action:** what changes between this pin and the last? A new caption over the same tableau
   is not a new composition.
4. **Ambient source:** which in-world object or light moves during a hold—fan, snow, cursor,
   smoke, screen? Do not use global noise as a substitute for acting.
5. **Text protection:** where do labels sit, and what keeps their background quiet?
6. **Join:** what object, motion, or idea motivates the transition into the next composition?

A shot may be deliberately empty or still, but name the reason. Do not let the renderer invent
these decisions after the plan is approved.

## The pixel contract

- **Grid:** 180x320 logical pixels, upscaled 6x nearest-neighbour to 1080x1920. One logical
  pixel is one visible square; draw at logical resolution and let the pipeline upscale.
- **No anti-aliasing, no blur, no smooth resampling.** Every edge is a hard pixel edge.
- **Any colour is allowed.** The series palette (orange `#E2571F`, teal `#2EC4B6`, magenta
  `#D6286E`, charcoal `#252425`) is the house accent set, not a lock.
- **Hi-bit detail.** Faces, gears, and machines stay readable on a phone. Geometric bodies
  with no facial acting miss the look.
- **Characters read as people.** 1-pixel outlines, a readable face, and a silhouette that
  holds on a phone.
- **Cel-shaded volume.** Hard bands of light and shadow. Lighting may step through many
  colours so it feels smooth; every step stays a hard pixel. Glow is local bright pixels
  around a source. Dither is optional texture on a form, never a full-frame checkerboard.
- **Motion:** camera, machines, and lighting may move every frame. Character acting stays
  readable, with holds and snaps. Sound hits land with the moving part they belong to.
- **Cutaways:** when a story needs a machine, a pixelated cutaway may fill the frame. A 3D
  scene is allowed when it is rasterized onto this grid with hard pixel edges.
- **Type:** bitmap type only (the pipeline burns captions in a 5x7 pixel font). No text baked
  into the picture unless it is an in-world prop.

## Text, faces, and occlusion are measurable

"Readable" is a measurement, not a synonym for present. At the 1080 px delivery short side:

- The opening hook's cap height is at least **84 px**; key terms and numbers are at least
  **48 px**. Measure the rendered glyph bounds after every zoom, not a font-size variable.
- Important text has at least **7:1 contrast** against the pixels actually behind it. Use an
  opaque plate, a quiet patch, or move the text; a busy photograph or dither field is not a
  text background.
- No prop, gridline, network edge, medal, glow, or caption may cross a critical glyph or face.
  Add a knockout plate or change the draw order. Check both the entrance and the settled frame.
- A close-up is a new composition, not a large sprite pasted over the same wide shot. Keep the
  face and any hand/contact pose clear at **360 px** review width.
- Names must sit beneath the people they identify. Check identity against earlier shots; a
  correct script does not excuse swapped portrait labels.

## Motion with a source

The no-freeze check is a floor. If the easiest way to pass it is animated full-frame dither,
the shot is under-directed.

- Give every hold a named ambient source. Keep its motion local and bounded.
- Cache texture in object space. Do not regenerate random texture each frame; that reads as
  noise and makes cut/pop detection meaningless.
- Use pose-to-pose acting: anticipation, snap, overshoot, and holds. Camera and mechanical
  motion may run on ones while character poses hold on twos.
- Give each pin local elapsed time and progress so arrivals can ease out and settle. Do not
  merely replace one still with another on every pin.
- Do not move every object on the same curve, for the same duration, at the same time. Offset
  dependent parts by a few frames and let the hero land first.
- During text reads, settle the camera. Move the subject, not the words.

## What makes it look amateur (avoid)

- Subject tiny in a huge empty frame; text dumped in a corner; no focal hierarchy.
- Flat two-tone fills with no value structure; the accent colour used everywhere (if
  everything glows, nothing does).
- A checkerboard over the whole frame instead of deliberate shade on forms.
- Shapes drawn as plain rectangles/circles with no small detail, silhouette or outline.
- Faces too small or too crude to read: eyes, brows, and mouth missing.
- Linear interpolation between poses. Real pixel animation is pose-to-pose: anticipation,
  snap, overshoot, squash/stretch, holds, contrast between stillness and sudden action.
- A thin tiny font for the hook line; no hierarchy or weight.
- Dead air: a shot that sits still for more than half a second with nothing moving. Give
  every scene ambient life (drift, flicker, bob, smoke) even when the character holds.
- Reused props that contradict the current beat, labels that swap identities, or decorative
  overlays that obscure the face or number the shot exists to show.

## What makes it land (aim for)

- **Big readable silhouettes** and deliberate negative space; the idea reads in one glance
  on a phone.
- **Three values per scene:** background, mid-ground, accent. One reserved accent for the
  story beat.
- **Composition per pin:** each pin's `shot:` describes a specific frame — close-up, wide,
  reaction, reveal. Draw each as its own composition, not a zoom on the same layout.
- **Close-ups** (`close: true`) are their own composition: larger sprite, simpler background,
  local glow or shade so the face reads on a phone.
- **Pixel-level craft:** 1-pixel outlines, cel bands, small detail clusters, a sprite with
  personality.
- **Ambient motion** in every shot: smoke, glow flicker, clouds, sway, blink, bob.
- **Sound on the moving part:** a hit, tick, or whoosh lands on the frame the part moves.
- **Transitions** that fit the join type in `plan.yaml`: `whip` = fast horizontal shake,
  `zin`/`zout` = push/pull, `cut` = hard cut, `match` = shared shape across the cut.

## Look proof before the full render

Render a small set with the real scene code before rendering thousands of frames:

1. Frame zero, already finished and carrying the hook.
2. A settled pin from up to four shots spread across the film — one wide, one close-up and
   one machine/data cutaway where the story has them.
3. The hero/result after all motion has settled.
4. The final frame, which should work as a poster rather than a discarded end card.

Run `uv run studio lookproof episodes/<name> --list` for the proof frames; the scene code
must be able to render a single frame or a short frame list. Then run
`uv run studio lookproof episodes/<name>`; it tiles the default set into
`build/lookproof/sheet_full.png` and `sheet_phone.png`, with the frame manifest and checklist
in `lookproof.md`. Read both sheets, answer the seven questions, fix the scene code and re-run.
Only then render every frame. If the focal order, text, identity or silhouette is unclear, the
full render is wasted work. `references/qa.md` lists the review evidence required after it.
