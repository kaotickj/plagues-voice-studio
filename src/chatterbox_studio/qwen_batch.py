"""Offline, single-session Qwen batch adapter for the existing Vulkan runtime."""
from dataclasses import dataclass, replace
from pathlib import Path
import json
import re
import tempfile
from uuid import uuid4

from . import native_vulkan as n
from .batch_narration import MAX_MANUSCRIPT, MAX_PARTS
from .optional_engines import clean_request
from .text_preparation import prepare_qwen_batch_pronunciation, prepare_render_text


@dataclass(frozen=True)
class QwenBatchJob:
    settings: tuple
    text: str = ""
    output_path: str = "preview.wav"
    format: str = "wav"
    job_id: str = ""
    device: str = "vulkan"

    @property
    def model(self):
        return dict(self.settings)["model"]

    @property
    def voice_path(self):
        return dict(self.settings)["voice_path"]

    @property
    def voice_id(self):
        return Path(self.voice_path).name

    def request(self, path=None):
        return clean_request({**dict(self.settings), "text": self.text,
                              "output_path": str(path or self.output_path)})


def plan_qwen_batch(manuscript, limit, settings):
    if not 200 <= limit <= 1000:
        raise ValueError("Choose 200–1,000 characters per Qwen export part.")
    if not manuscript.strip() or len(manuscript) > MAX_MANUSCRIPT:
        raise ValueError(f"Enter a manuscript of up to {MAX_MANUSCRIPT:,} characters.")
    if not settings["voice_path"]:
        raise ValueError("Choose a reference audio file.")
    settings = dict(settings)
    spell_tts = settings.pop("spell_tts", False)
    source = prepare_qwen_batch_pronunciation(
        manuscript.strip(), settings["language"], spell_tts=spell_tts)
    if len(source) > MAX_MANUSCRIPT:
        raise ValueError(f"Prepared narration exceeds {MAX_MANUSCRIPT:,} characters. Divide the manuscript.")
    settings.update(engine="qwen3", backend="native_vulkan", device="vulkan")
    template = QwenBatchJob(tuple(settings.items()))
    parts = []
    while source:
        if len(source) <= limit and len(prepare_render_text(source, settings["language"])) <= limit:
            part = source
        else:
            boundaries = list(re.finditer(r"\s+", source[:limit+1]))
            chosen = None
            for match in sorted(boundaries, key=lambda m: (
                    (3 if m[0].count("\n") >= 2 else 2 if "\n" in m[0] or
                     re.search(r"[.!?。！？][\"'”’]?$", source[max(0,m.start()-3):m.start()]) else 1)
                    if m.start() >= limit * .55 else 0, m.start()), reverse=True):
                candidate = source[:match.start()].rstrip()
                if candidate and len(prepare_render_text(candidate, settings["language"])) <= limit:
                    chosen = candidate
                    break
            if chosen is None:
                raise ValueError("Qwen cannot split a long token within the part limit.")
            part = chosen
        parts.append(part)
        if len(parts) > MAX_PARTS:
            raise ValueError(f"Divide the manuscript into batches of at most {MAX_PARTS} parts.")
        source = source[len(part):].lstrip()
    # Validate all passages before queueing.
    make_qwen_jobs(template, parts, Path("."))
    return template, tuple(parts)


def make_qwen_jobs(template, parts, directory):
    jobs = [replace(template, job_id=uuid4().hex, text=text,
                    output_path=str(directory / f"part-{i:03d}.wav"))
            for i, text in enumerate(parts, 1)]
    for job in jobs:
        job.request(Path(directory) / f".qwen-validation-{job.job_id}.wav")
    return jobs


def render_qwen_batch(jobs, cancelled, log):
    """Return validated staging files from one native session via a generator."""
    from .rocm import publish
    if not jobs:
        return
    first = jobs[0]
    folder = Path(first.output_path).parent
    if any(job.settings != first.settings or Path(job.output_path).parent != folder or
           job.format != "wav" for job in jobs):
        raise ValueError("Qwen batch jobs must share one reference, model, and export folder.")
    n._cancelled(cancelled)
    requests = [job.request() for job in jobs]
    req = requests[0]
    config = n.validate_native_configuration("qwen3", req["model"], req)
    reference = Path(req["voice_path"])
    if reference.stat().st_size > 128 * 1024 ** 2:
        raise ValueError("Choose a reference excerpt of at most 128 MiB and 30 seconds.")
    with tempfile.TemporaryDirectory(prefix=".qwen-batch-", dir=folder) as temporary:
        root = Path(temporary)
        scripts, rendered = root/"text", root/"rendered"
        scripts.mkdir()
        rendered.mkdir()
        logfile = root/"native.log"
        reference_sha = n.digest(reference)
        prepared, conditioning = n._prepare_reference(reference, root, logfile, cancelled)
        if n.digest(reference) != reference_sha:
            raise ValueError("The reference changed while being read. Select a stable clip.")
        for i, request in enumerate(requests, 1):
            (scripts/f"part-{i:03d}.txt").write_text(request["text"], encoding="utf-8")
        command = n.build_native_command(req, config, prepared, root/"unused.wav")
        for flag in ("--text", "--out"):
            index = command.index(flag)
            del command[index:index+2]
        command += ["--batch-text-dir", str(scripts), "--out-dir", str(rendered),
                    "--batch-merge-audio", "none"]
        log(f"Qwen3-TTS: rendering {len(jobs)} part(s) in one Vulkan session.")
        if n.validate_native_configuration("qwen3", req["model"], req) != config:
            raise ValueError("The reviewed Qwen runtime or model changed before launch.")
        try:
            n._run_owned(command, logfile, cancelled, 300 * len(jobs))
            placement = n._placement(logfile, "qwen3")
            # Match the native writer's exact request ID (file stem), with an
            # optional audio output suffix. Do not guess from output ordering.
            files = list(rendered.glob("*.wav"))
            matched = []
            for i in range(1, len(jobs)+1):
                key = f"part-{i:03d}"
                options = [p for p in files if re.fullmatch(re.escape(key)+r"(?:[_-](?:audio|output|0|000|speech|primary))*", p.stem)]
                if len(options) != 1 or options[0].is_symlink():
                    raise ValueError(f"Qwen did not return exactly one WAV for {key}.")
                path = options[0]
                info = n._wav_info(path)
                if info[0] > 300 or path.stat().st_size > 64 * 1024**2:
                    raise ValueError(f"Qwen output {key} exceeds the bounded size.")
                matched.append((path, info))
            if len(files) != len(matched):
                raise ValueError("Qwen returned unexpected extra WAV files.")
        except n.NativeVulkanCancelled:
            raise
        except (OSError, ValueError, n.NativeVulkanError) as exc:
            raise ValueError(f"Qwen Vulkan batch failed; no CPU fallback. {exc}") from exc
        for job, request, (raw, info) in zip(jobs, requests, matched):
            n._cancelled(cancelled)
            sidecar = raw.with_suffix(".json")
            metadata = {**request, "text": request["original_text"],
                        "runtime": {**placement, "conditioning": {**conditioning,
                            "source_sha256": reference_sha,
                            "exact_transcript_used": bool(request["ref_text"].strip())},
                            "sample_rate": info[1], "audio_seconds": info[0],
                            "batch_session_parts": len(jobs)}}
            sidecar.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            target = Path(job.output_path)
            publish(raw, sidecar, target)
            yield job, target
