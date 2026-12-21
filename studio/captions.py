"""Builds timed captions from the plan's script words and the measured voice.

Every caption's words come from ``plan.yaml`` (the script the narrator
actually read) and their times come from the voice transcript, aligned
token-for-token with the same diff the clock uses so a misheard word still
gets its slot's time. Captions never cross a shot boundary
(one idea per shot) and are chunked to stay readable at phone size.
``plan.captions.size`` chooses the glyph scale: ``normal`` (1x, up to six
words per caption) or ``large`` (2x, up to three words).

Entry points:
- ``build_captions``: plan + heard word tokens -> ``list[Caption]`` in film time
  (``lead_in`` included, frame numbers on the plan's ``fps``).
- ``to_srt``: external subtitle file.
- ``to_ass``: styled subtitles for tools that burn ASS (ffmpeg with libass).
- ``load_captions``: plan + transcript file -> captions (empty when absent).
- ``caption_at``: the caption active at a frame.
- ``caption_layout``: line boxes for measurement, shared with the finish burn.
- ``burn_caption`` / ``with_caption``: draw a caption onto a logical frame.

Used by the finish stage and by ``studio.lookproof`` / ``studio.review``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from studio import pixelfont
from studio.clock import align_words
from studio.plan import Plan
from studio.providers.base import JSONValue
from studio.words import TimedToken, load_words, tokenize

# Shorts captions stay short: at most six words or 3 s on screen, split at
# sentence ends and (once a cue has two words) at clause punctuation.
MAX_WORDS_PER_CAPTION: int = 6
MAX_CAPTION_SECONDS: float = 3.0

# Caption hold time: 0.3 s per word plus a 0.5 s base,
# clamped to the next caption so two cues never overlap.
HOLD_PER_WORD_S: float = 0.3
HOLD_BASE_S: float = 0.5


@dataclass(frozen=True)
class Caption:
    """One timed on-screen caption, in film time.

    Attributes:
        text: caption text as written in the plan (case and punctuation kept).
        start: film time in seconds (``plan.lead_in`` included).
        end: film time in seconds.
        frame_in: first frame at the plan's fps.
        frame_out: one past the last frame at the plan's fps.
    """

    text: str
    start: float
    end: float
    frame_in: int
    frame_out: int

    def to_json(self) -> dict[str, JSONValue]:
        """Returns the caption as plain JSON-ready data."""
        return asdict(self)


@dataclass(frozen=True)
class _TimedWord:
    """A display word with the voice times of its tokens.

    Attributes:
        text: the word as written in the script, punctuation included.
        start: when the word starts, in voice-file seconds.
        end: when the word ends, in voice-file seconds.
    """

    text: str
    start: float
    end: float


def build_captions(plan: Plan, heard: list[TimedToken]) -> list[Caption]:
    """Chunks the plan's script into timed captions using the measured voice.

    Script words are tokenized and aligned to ``heard`` the same way
    ``studio.clock.build_clock`` aligns shots, so captions and pins agree on
    every word's time even when the ASR misheard one. Multi-token words
    ("well-known") span all their tokens; punctuation-only words are skipped.

    Args:
        plan: the episode plan; shots supply the script and ``lead_in``/``tail``/``fps``.
        heard: the voice transcript as timed tokens (``studio.words.load_words``).

    Returns:
        Captions in film order, never overlapping and never crossing a shot.

    Raises:
        ValueError: ``heard`` is empty.
    """
    if not heard:
        raise ValueError("no word timings to caption from")

    # Flatten the script exactly as the clock does so alignment matches pin times.
    script: list[str] = []
    shot_words: list[list[str]] = []
    for shot in plan.shots():
        words = shot.words.split()
        shot_words.append(words)
        for word in words:
            script.extend(tokenize(word))
    spans, _ = align_words(script, heard)

    # Resolve each display word to the span of its tokens, then chunk per shot.
    raw: list[tuple[str, float, float]] = []
    token_index = 0
    for words in shot_words:
        timed_words: list[_TimedWord] = []
        for word in words:
            tokens = tokenize(word)
            if not tokens:
                continue
            start_index = token_index
            token_index += len(tokens)
            timed_words.append(
                _TimedWord(word, spans[start_index][0], spans[token_index - 1][1])
            )
        max_words = MAX_WORDS_PER_CAPTION // plan.captions.scale
        for chunk in _chunk_words(timed_words, max_words=max_words):
            text = " ".join(word.text for word in chunk)
            start = plan.lead_in + chunk[0].start
            last_end = plan.lead_in + chunk[-1].end
            hold = HOLD_PER_WORD_S * len(chunk) + HOLD_BASE_S
            raw.append((text, start, max(last_end, start + hold)))

    # Clamp each caption's hold to the next caption's start (or the film's end).
    film_end = plan.lead_in + heard[-1].end + plan.tail
    captions: list[Caption] = []
    for index, (text, start, end) in enumerate(raw):
        limit = raw[index + 1][1] if index + 1 < len(raw) else film_end
        end = max(start, min(end, limit))
        captions.append(
            Caption(
                text=text,
                start=round(start, 6),
                end=round(end, 6),
                frame_in=round(start * plan.fps),
                frame_out=round(end * plan.fps),
            )
        )
    return captions


def load_captions(plan: Plan, words_path: Path) -> list[Caption]:
    """Loads a film's captions from its transcript, or an empty list without one.

    Args:
        plan: the episode plan (the words and caption size).
        words_path: ``build/voice/words.json``.

    Returns:
        Captions in film order, or empty when the transcript is absent or no
        longer matches the plan.
    """
    if not words_path.is_file():
        return []
    try:
        return build_captions(plan, load_words(words_path))
    except ValueError:
        return []


def caption_at(captions: list[Caption], frame: int) -> str | None:
    """Returns the caption text active at a film frame, if any."""
    for caption in captions:
        if caption.frame_in <= frame < caption.frame_out:
            return caption.text
    return None


def _chunk_words(
    words: list[_TimedWord], max_words: int = MAX_WORDS_PER_CAPTION
) -> list[list[_TimedWord]]:
    """Splits one shot's words into caption-sized chunks.

    Args:
        words: the shot's timed display words in order.
        max_words: words per chunk; large captions use fewer so their lines stay
            inside the frame.

    Returns:
        Chunks of one to ``max_words`` words; a chunk ends at a
        sentence end, a clause break once it has two words, or when adding the
        next word would pass the word or duration limit.
    """
    chunks: list[list[_TimedWord]] = []
    current: list[_TimedWord] = []
    for word in words:
        current.append(word)
        bare = word.text.rstrip("\"'”’)]}")
        sentence_end = bare.endswith((".", "?", "!"))
        clause_end = bare.endswith((",", ";", ":"))
        duration = current[-1].end - current[0].start
        if (
            len(current) >= max_words
            or sentence_end
            or (clause_end and len(current) >= 2)
            or duration >= MAX_CAPTION_SECONDS
        ):
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    return chunks


def srt_timestamp(seconds: float) -> str:
    """Formats seconds as an SRT timestamp with millisecond precision.

    Args:
        seconds: media time in seconds.

    Returns:
        Timestamp in ``HH:MM:SS,mmm`` form.
    """
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def to_srt(captions: list[Caption]) -> str:
    """Formats captions as an SRT document.

    Args:
        captions: timed captions in film order.

    Returns:
        Complete SRT text (numbered cues separated by blank lines), or ``""``
        when there are no captions.
    """
    blocks = [
        f"{index}\n{srt_timestamp(caption.start)} --> {srt_timestamp(caption.end)}\n"
        f"{caption.text}"
        for index, caption in enumerate(captions, start=1)
    ]
    return "\n\n".join(blocks) + "\n" if blocks else ""


def ass_timestamp(seconds: float) -> str:
    """Formats seconds as an ASS timestamp with centisecond precision.

    Args:
        seconds: media time in seconds.

    Returns:
        Timestamp in ``H:MM:SS.cc`` form.
    """
    centiseconds = round(seconds * 100)
    hours, remainder = divmod(centiseconds, 360_000)
    minutes, remainder = divmod(remainder, 6000)
    secs, centis = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def to_ass(
    captions: list[Caption],
    size: tuple[int, int] = (1080, 1920),
    font: str = "Arial",
    font_size: int = 72,
) -> str:
    """Formats captions as an ASS document for burning into the video.

    The default style is bold white text with a black outline, bottom-centre
    inside the vertical safe area. The pipeline itself burns captions in the
    pixel font (``burn_caption``); this is for players and tools that take ASS.

    Args:
        captions: timed captions in film order.
        size: output frame size ``(width, height)`` used as PlayResX/Y.
        font: font family name.
        font_size: font size in pixels at the output resolution.

    Returns:
        Complete ASS text.
    """
    width, height = size
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        # White fill, black 4 px outline, bottom-centre (2), 240 px from the bottom edge.
        f"Style: Default,{font},{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
        "-1,0,0,0,100,100,0,0,1,4,0,2,60,60,240,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for caption in captions:
        # Braces open ASS override tags; replace them so script text can't inject styling.
        text = caption.text.replace("{", "(").replace("}", ")")
        lines.append(
            f"Dialogue: 0,{ass_timestamp(caption.start)},{ass_timestamp(caption.end)},"
            f"Default,,0,0,0,,{text}"
        )
    return "\n".join(lines) + "\n"


# Burned caption style at the logical grid: warm white fill, ink outline, and a
# safe margin from the frame edges (the same bottom area the ASS style uses).
CAPTION_FILL: tuple[int, int, int] = (255, 246, 229)
CAPTION_OUTLINE: tuple[int, int, int] = (20, 18, 22)
CAPTION_MARGIN_X: int = 8
CAPTION_BOTTOM: int = 14
CAPTION_LINE_GAP: int = 3


def _wrap_caption(text: str, max_width: int, scale: int = 1) -> list[str]:
    """Splits a caption into lines no wider than ``max_width`` logical pixels."""
    lines: list[str] = []
    current = ""
    for word in text.upper().split():
        candidate = word if not current else f"{current} {word}"
        if not current or pixelfont.text_width(candidate, scale) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def caption_layout(
    text: str, logical: tuple[int, int], scale: int = 1
) -> tuple[list[str], list[tuple[int, int, int, int]]]:
    """Lays out one burned caption on the logical grid without drawing it.

    ``studio.review`` uses this to measure text size, overflow and the
    background behind each line; ``burn_caption`` uses the same layout so the
    measured boxes are exactly what the film shows.

    Args:
        text: caption text as written in the plan.
        logical: logical grid ``(width, height)``.
        scale: integer pixel scale (1 normal, 2 large).

    Returns:
        The wrapped lines and one ``(x, y, width, height)`` box per line, in
        logical pixels.
    """
    width, height = logical
    lines = _wrap_caption(text, width - 2 * CAPTION_MARGIN_X, scale)
    line_height = (pixelfont.GLYPH_H + CAPTION_LINE_GAP) * scale
    top = height - CAPTION_BOTTOM - line_height * len(lines) + CAPTION_LINE_GAP * scale
    boxes: list[tuple[int, int, int, int]] = []
    for index, line in enumerate(lines):
        line_width = pixelfont.text_width(line, scale)
        x = max(CAPTION_MARGIN_X, (width - line_width) // 2)
        boxes.append(
            (x, top + index * line_height, line_width, pixelfont.GLYPH_H * scale)
        )
    return lines, boxes


def with_caption(
    frame: np.ndarray, caption: str | None, scale: int = 1
) -> np.ndarray:
    """Returns a copy with the caption burned in, or the frame when there is none.

    Args:
        frame: RGB uint8 logical frame; never modified.
        caption: caption text, or None.
        scale: integer pixel scale (1 normal, 2 large).

    Returns:
        The frame, copied and captioned when ``caption`` is set.
    """
    if not caption:
        return frame
    out = frame.copy()
    burn_caption(out, caption, scale)
    return out


def burn_caption(frame: np.ndarray, text: str, scale: int = 1) -> None:
    """Draws one caption onto a logical-resolution RGB frame, in place.

    The caption is uppercased, wrapped to the frame width, centered
    horizontally and anchored above the bottom safe margin, using the 5x7
    pixel bitmap font so it lands on the same pixel grid as the art.

    Args:
        frame: RGB uint8 frame on the logical grid; modified in place.
        text: caption text as written in the plan.
        scale: integer pixel scale (1 normal, 2 large).
    """
    height, width = frame.shape[0], frame.shape[1]
    lines, boxes = caption_layout(text, (width, height), scale)
    for line, (x, y, _, _) in zip(lines, boxes, strict=True):
        pixelfont.draw_text(
            frame, line, x, y, CAPTION_FILL, outline=CAPTION_OUTLINE, scale=scale
        )
