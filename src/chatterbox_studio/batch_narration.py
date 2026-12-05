"""Plan ordered, independently valid Chatterbox export jobs for a manuscript."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace
from pathlib import Path
import re
from uuid import uuid4

from .jobs import NarrationJob
from .narration_markup import _END, _NUMERIC, _PAUSE, parse_script

MAX_MANUSCRIPT = 250_000
MAX_PARTS = 500
ROCM_LIMIT = 1000
_TOKEN = re.compile(r"\[([^\[\]\n\r]+)\]|\s+|[^\s\[]+|\[")
_BLANK = re.compile(r"\n[^\S\n]*\n")
_SENTENCE = re.compile(r"""[.!?。！？]["'”’»)）]?$""")


@dataclass(frozen=True)
class Boundary:
    end: int
    resume: int
    priority: int
    scopes: tuple[tuple[str, str], ...]

    @property
    def openings(self):
        return "".join(opening for _, opening in self.scopes)

    @property
    def closings(self):
        return "".join(f"[/{key}]" for key, _ in reversed(self.scopes))


def plan_batch(job: NarrationJob, limit: int) -> tuple[str, ...]:
    """Measure normalized text, split at safe boundaries, and carry style scopes.

    Refuse rather than silently split a long word, URL, or bracketed cue.
    New batch parts are separate files, not soundlessly concatenated.
    """
    if job.device not in ("rocm", "cuda"):
        raise ValueError("Select an explicit GPU processor in Narration Studio. Batches don't fall back to CPU.")
    ceiling = ROCM_LIMIT if job.device == "rocm" else 5000
    if not 200 <= limit <= ceiling:
        raise ValueError(f"Choose a part length between 200 and {ceiling:,} characters for this processor.")
    if len(job.text) > MAX_MANUSCRIPT:
        raise ValueError(f"Use at most {MAX_MANUSCRIPT:,} manuscript characters per batch.")
    source = job.render_text.strip()
    if len(source) > MAX_MANUSCRIPT:
        raise ValueError(f"Prepared text exceeds {MAX_MANUSCRIPT:,} characters. Divide it into separate batches.")
    parse_script(source)
    scopes: list[tuple[str, str]] = []
    speech = []
    boundaries = []
    for m in _TOKEN.finditer(source):
        tag, whole = m[1], m[0]
        if tag is not None:
            tag = tag.strip()
            numeric, end = _NUMERIC.fullmatch(tag), _END.fullmatch(tag)
            if numeric or tag.lower() == "emphasis":
                scopes.append((numeric[1].lower() if numeric else "emphasis", whole))
            elif end:
                scopes.pop()  # Already checked nesting with the shared parser.
            elif not _PAUSE.fullmatch(tag):
                speech.append(m.start())  # A native engine cue is render text.
        elif whole.isspace():
            priority = (3 if _BLANK.search(whole) else 2 if "\n" in whole
                        or _SENTENCE.search(source[max(0, m.start()-3):m.start()]) else 1)
            boundaries.append(Boundary(m.start(), m.end(), priority, tuple(scopes)))
        else:
            speech.append(m.start())
    final = Boundary(len(source), len(source), 4, ())
    boundaries.append(final)
    ends = [b.end for b in boundaries]
    start = Boundary(0, 0, 0, ())
    result = []
    while start.resume < len(source):
        choices = []
        index = bisect_left(ends, start.resume + 1)
        for end in boundaries[index:bisect_left(ends, start.resume + limit + 1)]:
            spoken = bisect_left(speech, start.resume) < bisect_left(speech, end.end)
            more_speech = bisect_left(speech, end.resume) < len(speech)
            used = len(start.openings) + end.end - start.resume + len(end.closings)
            if spoken and (end == final or more_speech) and used <= limit:
                choices.append((end, used))
        if not choices:
            raise ValueError(f"Part {len(result)+1} has no safe split within {limit:,} characters. "
                             "Shorten the long token or add a space outside a cue or directive.")
        end, _ = max(choices, key=lambda item: (
            item[0].priority if item[1] >= limit * .55 or item[0] == final else 0, item[0].end))
        part = start.openings + source[start.resume:end.end] + end.closings
        result.append(part)
        if len(result) > MAX_PARTS:
            raise ValueError(f"More than {MAX_PARTS} parts. Split the manuscript into smaller batches.")
        start = end
    return tuple(result)


def make_batch_jobs(template: NarrationJob, parts: tuple[str, ...], directory: Path):
    """Freeze the selected model, voice, format and GPU settings across the batch."""
    jobs = []
    for number, part in enumerate(parts, 1):
        job = replace(template, job_id=uuid4().hex, text=part, prepared_text=None,
                      render_scope="full_document",
                      output_path=str(directory / f"part-{number:03d}.{template.format}"))
        job.validate()
        jobs.append(job)
    return jobs
