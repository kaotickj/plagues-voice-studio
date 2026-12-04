"""Apply the Bark runtime's tokenizer budget to speech spans from the narration planner."""
import re

from .narration_markup import plan_script
from .text_split import split_script


def plan_bark_narration(text, tokenizer):
    def fits(text):
        # Suno normalizes whitespace and encodes without special tokens.
        encoded = tokenizer.encode(" ".join(text.split()), add_special_tokens=False)
        return 0 < len(encoded) <= 256

    def fit_tokens(span, max_chars):
        if len(span) <= max_chars and fits(span):
            yield span
            return
        # Keep complete native cues, including cues with spaces, in a single call.
        protected = set()
        for tag in re.finditer(r"\[[^\[\]\r\n]*\]", span):
            if len(tag.group()) > max_chars:
                raise ValueError("Bark cannot fit a native cue longer than 240 characters.")
            protected.update(range(tag.start() + 1, tag.end()))
        start = 0
        while start < len(span):
            limit = min(len(span), start + max_chars)
            # Preserve the single-call path first. At overflow, prefer natural
            # boundaries and use character cuts only for an oversized word.
            boundaries = [[], [], [], []]
            for end in range(limit, start, -1):
                if end in protected or span[end - 1].isspace():
                    continue
                if end == len(span):
                    priority = 0
                elif span[end].isspace():
                    priority = 1 if span[end - 1] in '.!?。！？' or span[end] == '\n' else 2
                else:
                    priority = 3
                boundaries[priority].append(end)
            for end in (end for group in boundaries for end in group):
                chunk = span[start:end]
                if fits(chunk):
                    yield chunk
                    start = end
                    while start < len(span) and span[start].isspace():
                        start += 1
                    break
            else:
                raise ValueError(f"Bark cannot fit the speech or cue at character {start + 1} "
                                 "within 240 characters and 256 encoded tokens.")

    def split_speech(span, max_chars):
        # Reuse narration's paragraph/sentence/word splitter for long plain text.
        # Native cues need their original whitespace and atomic boundaries.
        if len(span) > max_chars and '[' not in span:
            for candidate in split_script(span, max_chars):
                yield from fit_tokens(candidate, max_chars)
        else:
            yield from fit_tokens(span, max_chars)

    return plan_script(text, 240, 180, split_speech=split_speech)
