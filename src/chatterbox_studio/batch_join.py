"""Join completed batch PCM without inference; publish only a complete export."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile
import wave

from .audio_assembly import GenerationCancelled
from .export_metadata import write_export_metadata


@dataclass(frozen=True)
class AssemblyPlan:
    job_ids: tuple[str, ...]
    target: Path
    manuscript: str
    engine: str = 'chatterbox'
    model: str = ''
    ref_text: str = ''


def stream_wave(parts, destination, cancelled):
    expected = None
    total = 0
    with wave.open(str(destination), 'wb') as output:
        for part in parts:
            if cancelled():
                raise GenerationCancelled()
            with wave.open(str(part), 'rb') as source:
                params = source.getnchannels(), source.getsampwidth(), source.getframerate()
                if expected is None:
                    expected = params
                    output.setnchannels(params[0])
                    output.setsampwidth(params[1])
                    output.setframerate(params[2])
                width = params[0] * params[1]
                frames = source.getnframes()
                if params != expected or frames <= 0:
                    raise ValueError('Batch WAV parts are empty or have incompatible audio formats')
                if (frames + total) * width > 0xFFFFFFFF - 44:
                    raise ValueError('This recording is too large for one standard WAV')
                left = frames
                while left:
                    if cancelled():
                        raise GenerationCancelled()
                    data = source.readframes(min(left, 65536))
                    if not data or len(data) % width:
                        raise ValueError('A batch WAV part is truncated')
                    output.writeframesraw(data)
                    left -= len(data) // width
                total += frames
    return total, expected[2]


def encode_mp3(source, destination, cancelled):
    import imageio_ffmpeg
    with subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel',
            'error', '-nostdin', '-i', str(source), '-codec:a', 'libmp3lame',
            '-b:a', '192k', str(destination)], stderr=subprocess.PIPE) as proc:
        try:
            while True:
                if cancelled():
                    raise GenerationCancelled()
                try:
                    _, error = proc.communicate(timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode or not destination.is_file() or not destination.stat().st_size:
                raise RuntimeError('Could not encode joined MP3: ' + error.decode(errors='replace')[-600:])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def assemble_batch(plan, available, cancelled):
    from .engine import unique_output_path
    from .rocm import publish
    parts = [Path(available[job_id]) for job_id in plan.job_ids if job_id in available]
    if len(parts) != len(plan.job_ids) or not parts:
        raise ValueError('Not all batch parts finished; no combined recording was published')
    target = unique_output_path(plan.target)
    if len(set(parts)) != len(parts) or any(p.parent != target.parent or
                                          p.suffix.lower() != '.wav' for p in parts):
        raise ValueError('Batch parts do not match their export folder or WAV format')
    with tempfile.TemporaryDirectory(prefix='.pvs-join-', dir=target.parent) as directory:
        staging = Path(directory)
        wave_path = staging / 'joined.wav'
        frames, rate = stream_wave(parts, wave_path, cancelled)
        audio = wave_path
        if target.suffix == '.mp3':
            audio = staging / 'joined.mp3'
            encode_mp3(wave_path, audio, cancelled)
        elif target.suffix != '.wav':
            raise ValueError('The combined recording must be WAV or MP3')
        metadata = write_export_metadata(audio, {
            'text': plan.manuscript, 'original_text': plan.manuscript,
            'engine': plan.engine, 'render_scope': 'full_document',
            **({'backend': 'native_vulkan', 'model': plan.model, 'ref_text': plan.ref_text}
               if plan.engine == 'qwen3' else {}),
            'output_path': str(target), 'format': target.suffix[1:],
            'sample_rate': rate, 'frames': frames, 'joined_parts': len(parts),
            'source_job_ids': list(plan.job_ids),
        })
        if cancelled():
            raise GenerationCancelled()
        publish(audio, metadata, target)
    return target
