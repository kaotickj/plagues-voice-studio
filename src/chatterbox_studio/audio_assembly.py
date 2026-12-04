"""Stream ordered narration segments and explicit pauses into a mono PCM WAV."""
import subprocess
import numpy as np


class GenerationCancelled(Exception):
    pass


def apply_local_effects(audio: np.ndarray, sample_rate: int, rate: float = 1.0,
                        volume: float = 1.0, emphasis: bool = False, peak_limit: float | None = None) -> np.ndarray:
    """Apply post-synthesis effects. Rate uses FFmpeg atempo to preserve pitch.

    Emphasis is a modest gain lift, not a promise of natural TTS prosody.
    """
    result = np.asarray(audio, dtype=np.float32).reshape(-1)
    if abs(rate - 1.0) > 1e-6:
        import imageio_ffmpeg
        executable = imageio_ffmpeg.get_ffmpeg_exe()
        proc = subprocess.run([
            executable, '-hide_banner', '-loglevel', 'error', '-nostdin',
            '-f', 'f32le', '-ar', str(sample_rate), '-ac', '1', '-i', 'pipe:0',
            '-af', f'atempo={rate:.6f}', '-f', 'f32le', 'pipe:1'
        ], input=result.astype('<f4').tobytes(), capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError('Could not apply speaking rate: ' + proc.stderr.decode(errors='replace')[-600:])
        result = np.frombuffer(proc.stdout, dtype='<f4').copy()
        if not result.size:
            raise RuntimeError('Speaking-rate processor produced empty audio')
    gain = volume * (1.15 if emphasis else 1.0)
    if gain != 1.0:
        result = result * gain
    if peak_limit is not None:
        if not 0 < peak_limit < 1:
            raise ValueError("Output peak limit must be between zero and one")
        peak = float(np.max(np.abs(result))) if result.size else 0.0
        if peak > peak_limit:
            result = result * (peak_limit / peak)
    return np.clip(result, -1.0, 1.0)


def write_narration_wav(destination, steps, sample_rate, generate, report, *,
                        progress=None, cancelled=None, peak_limit=None):
    import soundfile as sf
    total = sum(step.kind == "speech" for step in steps)
    index = 0
    with sf.SoundFile(destination, mode="w", samplerate=sample_rate, channels=1,
                      subtype="PCM_16", format="WAV") as output:
        for step in steps:
            if cancelled and cancelled():
                raise GenerationCancelled()
            if step.kind == "pause":
                frames = round(sample_rate * step.pause_ms / 1000)
                if frames:
                    output.write(np.zeros(frames, dtype=np.float32))
                continue
            index += 1
            report(f"Generating segment {index}/{total} ({len(step.text)} characters)")
            audio = np.asarray(generate(step.text), dtype=np.float32)
            if audio.ndim != 1 or not audio.size or not np.isfinite(audio).all():
                raise RuntimeError(f"Model returned invalid audio for segment {index}")
            output.write(apply_local_effects(audio, sample_rate, step.rate, step.volume,
                                             step.emphasis, peak_limit=peak_limit))
            if progress:
                progress(index, total)
            if cancelled and cancelled():
                raise GenerationCancelled()


def trim_generated_edge_silence(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Cap excessive near-silent edge padding; never edit an interior pause.

    Only contiguous full 10 ms windows entirely at or below -48 dBFS count.
    Trim an edge only after 500 ms of such padding, retaining 160 ms. An
    entirely quiet take is left intact for diagnosis rather than discarded.
    Run on raw engine audio, not the assembled script with authored pauses.
    """
    if audio.ndim != 1 or not np.isfinite(audio).all():
        return audio  # Let the normal engine validation reject malformed output.
    width = max(1, round(sample_rate * .01))
    count = len(audio) // width
    if count < 50:
        return audio
    threshold = 10 ** (-48 / 20)

    def quiet_blocks(samples):
        peaks = np.max(np.abs(samples[:count * width].reshape(count, width)), axis=1)
        energetic = np.flatnonzero(peaks > threshold)
        return int(energetic[0]) if energetic.size else count

    front = quiet_blocks(audio)
    back = quiet_blocks(audio[::-1])
    if front == count or back == count:
        return audio
    threshold_frames = round(sample_rate * .5)
    retained = round(sample_rate * .16)
    left = front * width - retained if front * width >= threshold_frames else 0
    right = back * width - retained if back * width >= threshold_frames else 0
    return audio[left:len(audio) - right]
