# Story

A true story from AI history, told in 20–100 seconds, vertical 9:16.

## Structure

1. **Cold-open hook** — the first line must make someone stop. No "welcome", no wind-up.
   Start on the strange fact, the absurd price, the impossible bet.
2. **But / therefore beats** — each beat turns because of the last one ("…but the oven
   disagreed", "…so she sold them anyway"). If two beats can be swapped without anyone
   noticing, the story isn't causal yet.
3. **The turn** — one concrete, visual twist.
4. **The payoff** — the last line answers the hook and lands the point.

**The retell test:** after reading the script, someone should be able to retell it in one
sentence with the twist intact. If they can't, cut until they can.

## Narration voice — the rule that matters most

**Write the voiceover the way you'd say it out loud to a friend.** Full, flowing,
conversational sentences with natural rhythm — contractions welcome, varied sentence length,
plain words, no filler, no hype. The voiceover is read aloud; it must sound *more natural*
than the captions on screen, never fragmentary, choppy, headline-style or keyword-list-like.

- Good: "So he ran a secret auction over Gmail. His back was so bad he couldn't sit, so he
  flipped a trash can upside down and worked standing up."
- Bad: "Secret auction. Gmail. Bad back. Trash can desk. Standing."

The captions burned on screen may be short and punchy (they're chunks of the script); the
spoken words are always a complete, speakable sentence. Never write two scripts.

## Dramatic economy

A short needs one hero moment, not a sequence of endings. If a result, quotation, or statistic
is repeated without changing what the viewer understands, cut the repetition.

- Give the film one numerical or visual comparison that proves the point. Other statistics
  must create a new turn, not decorate the background.
- Use a direct quotation only when the speaker's exact words add character or evidence that a
  paraphrase would lose. Do not interrupt the story to recite the research pack.
- Put the turn just before the payoff and let the viewer register it. A result that flashes
  past before its final value has settled is not a payoff.
- Let the final image answer the opening through a changed object, place, or relationship. Do
  not append a second moral after the closing line.

## Length

The series measures narration at **2.7 words per second**. For a 30 s short that's ~81 words
(±15%); for 100 s, ~270 words. Count the words; `studio check` and the clock enforce it.

## Sourcing

- **True story only.** Every factual claim (name, date, price, quote, outcome) needs a line
  in `sources.md` naming the source (URL, book, article).
- On screen, keep wording no stronger than the source says.
- `sources.md` is one line per claim: claim — source — quoted/paraphrased.
- If a detail can't be sourced, cut it. Don't soften a fact into something false.

## Files

- `episodes/<name>/script.md` — the narration (verbatim what is spoken), plus a short note
  of the hook, turn and payoff, and the sources pointer.
- `episodes/<name>/sources.md` — the claim table.

**Gate:** the human approves the script before any `plan.yaml` or scene code is written.
