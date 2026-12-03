"""Chatterbox adapter and streaming audio export.

Heavy ML dependencies are intentionally imported only inside a background worker.
"""
from __future__ import annotations
import os
import subprocess
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
import numpy as np

from .audio_assembly import GenerationCancelled, apply_local_effects, write_narration_wav

from .jobs import NarrationJob
from .paths import bundled_models_dir, user_data_dir
from .model_downloads import MODELS, has_required_files, installed_model_directory
from .export_metadata import write_export_metadata


def resolve_device(requested: str) -> str:
    import torch
    available = torch.cuda.is_available()
    if requested == "cuda" and not available:
        raise RuntimeError("CUDA selected, but the installed PyTorch build cannot access CUDA. Choose CPU or Auto.")
    return "cuda" if available and requested in ("auto", "cuda") else "cpu"


def unique_output_path(path: Path) -> Path:
    path = Path(path)
    if not path.exists() and not path.with_suffix(".json").exists():
        return path
    for n in range(2, 10001):
        candidate = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if not candidate.exists() and not candidate.with_suffix(".json").exists():
            return candidate
    raise RuntimeError("Too many exports use this filename")


def local_model_path(model_id: str) -> Path | None:
    """Discover complete existing weights without importing a model runtime."""
    spec = MODELS[model_id]
    user_path = installed_model_directory(user_data_dir(), spec)
    path = user_path if user_path is not None else bundled_models_dir() / model_id
    return path if has_required_files(path, spec) else None


def load_model(model_id: str, device: str, *, local_only=False, model_path=None):
    """Load included offline weights when present, otherwise Hugging Face cache/download."""
    if not local_only:
        from plagued_ai import huggingface_home
        cache = huggingface_home()/'hub'
        os.environ['HF_HOME'] = str(huggingface_home())
        os.environ['HF_HUB_CACHE'] = str(cache)
        import huggingface_hub.constants
        huggingface_hub.constants.HF_HUB_CACHE = str(cache)
        huggingface_hub.constants.HUGGINGFACE_HUB_CACHE = str(cache)
    path = Path(model_path) if model_path is not None else local_model_path(model_id)
    if path is not None and not has_required_files(path, MODELS[model_id]):
        path = None
    if local_only and path is None:
        raise RuntimeError('Complete local Chatterbox weights are required; external ROCm never downloads models')
    if model_id in ("nano", "turbo"):
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        if path is not None:
            return ChatterboxTurboTTS.from_local(path, device=device, nano=(model_id == "nano"))
        return ChatterboxTurboTTS.from_pretrained(device=device, nano=(model_id == "nano"))
    if model_id == "english":
        from chatterbox.tts import ChatterboxTTS
        if path is not None:
            return ChatterboxTTS.from_local(path, device=device)
        return ChatterboxTTS.from_pretrained(device=device)
    if model_id == "multilingual-v3":
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        from .tokenizer_assets import local_multilingual_tokenizer
        with local_multilingual_tokenizer(user_data_dir()):
            if path is not None:
                return ChatterboxMultilingualTTS.from_local(path, device=device, t3_model="v3")
            return ChatterboxMultilingualTTS.from_pretrained(device=device, t3_model="v3")
    raise ValueError(f"Unknown model: {model_id}")


class Engine:
    """Caches one model at a time to avoid accumulating VRAM use."""
    def __init__(self, model_loader=load_model, *, local_only=False, output_peak_limit=None):
        self.model_loader = model_loader
        self.local_only = local_only
        self.output_peak_limit = output_peak_limit
        self.model = None
        self.model_key: tuple[str, str] | None = None
        self.builtin_voice = None

    def _get_model(self, model_id: str, device: str, report: Callable[[str], None]):
        key = (model_id, device)
        if self.model_key != key:
            # A failed replacement must not leave the previous key cached.
            self.model_key = None
            self.model = None
            self.builtin_voice = None
            if device == "cuda":
                import torch
                torch.cuda.empty_cache()
            source_note = 'existing local weights only' if self.local_only else 'first use may download weights'
            report(f"Loading {model_id} on {device} ({source_note})...")
            self.model = self.model_loader(model_id, device)
            self.model_key = key
            self.builtin_voice = getattr(self.model, "conds", None)
        return self.model

    def render(self, job: NarrationJob, report: Callable[[str], None],
               progress: Callable[[int, int], None], cancelled: Callable[[], bool]) -> Path:
        job.validate()
        if job.device == 'rocm':
            from .rocm import render_external
            return render_external(job, report, progress, cancelled)
        settings = job.effective_settings()
        steps = job.render_steps()
        import torch
        device = resolve_device(job.device)
        if cancelled():
            raise GenerationCancelled()
        model = self._get_model(job.model, device, report)
        if cancelled():
            raise GenerationCancelled()
        # Prepare once, not per chunk. Do not let the previous job's voice leak into this one.
        if job.voice_path:
            report(f"Preparing voice: {Path(job.voice_path).name}")
            # Reset first so a failed preparation cannot leave another job's
            # reference active. Each job recomputes its own conditionals.
            model.conds = self.builtin_voice
            try:
                model.prepare_conditionals(job.voice_path, exaggeration=settings["conditioning_exaggeration"])
            except Exception:
                model.conds = self.builtin_voice
                raise
        else:
            model.conds = self.builtin_voice
            if model.conds is None:
                raise RuntimeError("This model has no built-in voice. Import a reference recording.")
        def generate(chunk):
            with torch.inference_mode():
                audio = model.generate(chunk, **job.generation_kwargs())
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            return np.asarray(audio).reshape(-1)

        target = unique_output_path(Path(job.output_path).expanduser())
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + '.partial.wav')
        mp3_temp = target.with_name(target.name + '.partial.mp3')
        temporary.unlink(missing_ok=True)
        mp3_temp.unlink(missing_ok=True)
        try:
            write_narration_wav(temporary, steps, int(model.sr), generate, report,
                                progress=progress, cancelled=cancelled,
                                peak_limit=self.output_peak_limit)
            if job.format == "mp3":
                report("Encoding MP3...")
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                proc = subprocess.run([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(temporary),
                    "-codec:a", "libmp3lame", "-b:a", "192k", str(mp3_temp)
                ], capture_output=True, text=True, check=False)
                if proc.returncode:
                    raise RuntimeError(f"MP3 conversion failed: {proc.stderr[-1200:]}")
                if cancelled():
                    raise GenerationCancelled()
                os.replace(mp3_temp, target)
            else:
                os.replace(temporary, target)
            # Preserve the immutable job snapshot used for this specific render.
            # Scripts include exactly the original tags, newlines, and punctuation.
            # Use target, not job.output_path, because target can be numbered.
            metadata = {
                **job.as_json(),
                "original_text": job.text,
                "prepared_text": job.render_text,
                "effective_settings": settings,
                "generation_kwargs": job.generation_kwargs(),
                "render_plan": [asdict(step) for step in steps],
                "engine": "chatterbox",
                "output_path": str(target),
                "device_used": device,
                "sample_rate": int(model.sr),
                "output_peak_limit": self.output_peak_limit,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            sidecar = write_export_metadata(target, metadata)
            report(f"Saved script metadata: {sidecar}")
            report(f"Saved: {target}")
            return target
        finally:
            temporary.unlink(missing_ok=True)
            mp3_temp.unlink(missing_ok=True)
