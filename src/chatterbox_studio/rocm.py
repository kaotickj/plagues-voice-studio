"""Bounded external Chatterbox ROCm transport; no host Torch imports."""
from __future__ import annotations

import json
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from uuid import uuid4

from .rocm_cooldown import Cooldown, CooldownUnavailable, cooldown_lease, junction_reader

RAM_LIMIT = None  # No artificial process-group RAM quota.
TIME_LIMIT = 300


def known_runtime_defaults():
    python = Path('/opt/gnb-reading-voice/bin/python')
    overlay = Path('/home/kaotickj/Documents/Codex/2026-10-25/task/voice-studio-rocm-probe/overlay')
    if sys.platform == 'linux' and python.is_file() and (overlay / 'chatterbox').is_dir():
        return {'python': str(python), 'overlay': str(overlay)}
    return {'python': '', 'overlay': ''}


def runtime_paths(job):
    if sys.platform != 'linux':
        raise RuntimeError('External AMD ROCm is supported on Linux only. Choose CPU explicitly on this platform.')
    python = Path(job.rocm_python).expanduser().absolute()  # Preserve venv symlink invocation.
    overlay = Path(job.rocm_overlay).expanduser().resolve()
    if not python.is_file() or not os.access(python, os.X_OK) or not python.name.startswith('python'):
        raise RuntimeError('External ROCm Python is unavailable; choose an existing approved Python runtime')
    if not (overlay / 'chatterbox' / '__init__.py').is_file():
        raise RuntimeError('The approved Chatterbox overlay is unavailable; no runtime installation was attempted')
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
    runner = base / 'chatterbox_rocm_runner.py'
    source = base / 'rocm_source' if getattr(sys, 'frozen', False) else base / 'src'
    if not runner.is_file() or not (source / 'chatterbox_studio' / 'engine.py').is_file():
        raise RuntimeError('External Chatterbox runner/plain Python sources are missing from this build')
    return python, overlay, runner, source


def group_rss(group, active=None):
    total = 0
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / 'stat').read_text().rsplit(') ', 1)[1].split()
            if int(fields[2]) == group:
                total += int(fields[21]) * os.sysconf('SC_PAGE_SIZE')
                if active is not None and fields[0] != 'Z':
                    active.append(int(entry.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return total


def stop_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Owned ROCm child did not exit after signals; its inherited shared GPU lock remains held. '
                               'Inspect the recorded process group before starting another GPU job.') from exc
        return
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Owned ROCm child did not exit after signals; its inherited shared GPU lock remains held. '
                               'Inspect the recorded process group before starting another GPU job.') from exc
        end = time.monotonic() + 1
        while True:
            active = []
            group_rss(proc.pid, active)
            if not active:
                break
            if time.monotonic() >= end:
                raise RuntimeError('Owned ROCm process group still has active PIDs ' + str(active)
                                   + '; inspect cleanup before starting another GPU job')
            time.sleep(.02)


@contextmanager
def gpu_lock(path, cancelled, report, deadline):
    if cancelled():
        from .engine import GenerationCancelled
        raise GenerationCancelled()
    yield None



def validate_proof(runtime):
    if (runtime.get('actual_backend') != 'rocm' or not runtime.get('hip_version')
        or runtime.get('actual_device') != 'cuda:0' or runtime.get('cpu_fallback') is not False):
        raise RuntimeError('Child did not prove AMD ROCm execution; no CPU fallback/output was accepted')
    modules = runtime.get('module_parameters', {})
    forwards = runtime.get('forward_evidence', {})
    for name in ('t3', 's3gen', 've'):
        data = modules.get(name, {})
        if not data.get('gpu_parameters') or data.get('non_gpu_parameters'):
            raise RuntimeError('Chatterbox GPU parameter placement was not proved for ' + name)
    for name in ('t3', 's3gen'):
        if not forwards.get(name, {}).get('gpu_tensor_seen'):
            raise RuntimeError('Actual GPU forward tensor evidence was not proved for ' + name)
    for name in ('_stft', '_istft'):
        data = runtime.get('dsp_evidence', {}).get(name, {})
        if data.get('device') != 'cuda:0' or not data.get('gpu_outputs'):
            raise RuntimeError('Actual GPU vocoder DSP evidence was not proved for ' + name)


def publish(audio, metadata, target):
    """Promote both new files exclusively, preserving competing exports."""
    os.link(audio, target)
    try:
        os.link(metadata, target.with_suffix('.json'))
    except OSError:
        if target.lstat().st_ino == audio.stat().st_ino:
            target.unlink()
        raise


def session_key(job):
    return (job.model, job.rocm_python, job.rocm_overlay, job.rocm_gpu_lock, job.rocm_cooldown,
            Path(job.output_path).expanduser().absolute().parent)


class ExternalSession:
    """One isolated child and model for compatible parts of a queue run."""
    def __init__(self, report, cancelled, *, keep_alive=True):
        self.report, self.cancelled, self.keep_alive = report, cancelled, keep_alive
        self.stack = ExitStack()
        self.proc = None
        self.part = 0
        self.peak = self.log_offset = 0
        self.cooldown = None
        self.lease = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return self.stack.__exit__(*exc)

    def _prepare(self, job, target, deadline):
        from .engine import local_model_path
        self.python, self.overlay, self.runner, self.source = runtime_paths(job)
        self.model = local_model_path(job.model)
        if self.model is None:
            raise RuntimeError('Complete existing local weights are required; external ROCm never downloads models')
        self.key = session_key(job)
        self.diagnostics = target.parent / '.pvs-rocm-diagnostics' / uuid4().hex
        self.diagnostics.mkdir(mode=0o700, parents=True)
        self.report('Private ROCm diagnostics: ' + str(self.diagnostics))
        work = Path(self.stack.enter_context(tempfile.TemporaryDirectory(
            prefix='.pvs-rocm-', dir=target.parent)))
        self.root = work
        self.log = self.diagnostics / 'process.log'
        self.stack.enter_context(gpu_lock(job.rocm_gpu_lock, self.cancelled, self.report, deadline))
        if job.rocm_cooldown:
            try:
                read = junction_reader()
            except CooldownUnavailable as exc:
                self.report('GPU cooldown unavailable: ' + str(exc))
            else:
                self.lease = self.stack.enter_context(cooldown_lease(job.rocm_gpu_lock))
                self.cooldown = Cooldown(read, self.report)
                self.report('GPU cooldown active: pause at 98°C junction, resume at 85°C.')
        env = os.environ.copy()
        for key in tuple(env):
            if key.startswith('_PYI_') or key in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONEXECUTABLE',
                'LD_LIBRARY_PATH', 'HSA_OVERRIDE_GFX_VERSION'):
                env.pop(key, None)
        env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
            HF_HOME=str(work / 'hf'), XDG_CACHE_HOME=str(work / 'cache'),
            NUMBA_CACHE_DIR=str(work / 'numba'),
            MIOPEN_USER_DB_PATH=str(work / 'miopen-db'), MIOPEN_CUSTOM_CACHE_DIR=str(work / 'miopen-cache'),
            PYTORCH_KERNEL_CACHE_PATH=str(work / 'kernels'), TRITON_CACHE_DIR=str(work / 'triton'),
            TORCHINDUCTOR_CACHE_DIR=str(work / 'inductor'), TORCH_HOME=str(work / 'torch'))
        self.env = env

    def _start(self, request, response):
        report = self.report
        report('External Chatterbox ROCm: existing local weights; no silent CPU fallback. GPU scheduling is manual.')
        sink = self.stack.enter_context(self.log.open('wb'))
        self.proc = subprocess.Popen([str(self.python), '-I', '-B', '-u', '-X', 'faulthandler', str(self.runner),
            str(request), str(response)], stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
            env=self.env, start_new_session=True,
            **({'pass_fds': (self.lease,)} if self.lease is not None else {}))
        self.stack.callback(stop_group, self.proc)
        (self.diagnostics / 'process.json').write_text(json.dumps(dict(pid=self.proc.pid,
            process_group=self.proc.pid, requested_backend='rocm', timeout_seconds=TIME_LIMIT,
            ram_budget_bytes=RAM_LIMIT, model_retained_between_parts=self.keep_alive,
            gpu_cooldown_active=self.cooldown is not None)), encoding='utf-8')

    def _result(self, response, deadline):
        from .engine import GenerationCancelled
        paused_at_start = self.cooldown.total_paused if self.cooldown else 0
        while True:
            if self.cancelled():
                raise GenerationCancelled()
            now = time.monotonic()
            paused = self.cooldown and self.cooldown.elapsed_paused(now) - paused_at_start
            if now - (paused or 0) >= deadline - 5:
                raise RuntimeError('External ROCm reached its per-part time bound; no output was accepted')
            status = self.proc.poll()
            if status is not None:
                break
            if self.cooldown:
                try:
                    self.cooldown.step(now, lambda sig: os.killpg(self.proc.pid, sig))
                except ProcessLookupError:
                    status = self.proc.poll()
                    if status is None:
                        raise
                    break
            if self.keep_alive and response.is_file() and not (self.cooldown and self.cooldown.paused):
                break
            self.peak = max(self.peak, group_rss(self.proc.pid))
            if self.log.stat().st_size > 8 * 1024**2:
                raise RuntimeError('External ROCm diagnostics exceeded the bounded log size')
            with self.log.open(encoding='utf-8', errors='replace') as stream:
                stream.seek(self.log_offset)
                for line in stream.read(8192).splitlines():
                    if line.strip():
                        self.report(line[-500:])
                self.log_offset = stream.tell()
            time.sleep(.05 if self.cooldown else .1)
        if status or not response.is_file():
            detail = self.log.read_text(encoding='utf-8', errors='replace')[-3000:]
            (self.diagnostics / 'failure.json').write_text(json.dumps(dict(returncode=status,
                sampled_group_peak_rss_bytes=self.peak, audio_accepted=False)), encoding='utf-8')
            raise RuntimeError('External Chatterbox ROCm failed. Diagnostics: ' + str(self.diagnostics) + '\\n' + detail)
        result = json.loads(response.read_text(encoding='utf-8'))
        if not result.get('ok'):
            raise RuntimeError('External Chatterbox ROCm failed: ' + str(result.get('error')))
        return result

    def render(self, job, progress):
        from .engine import GenerationCancelled, unique_output_path
        cancelled, report = self.cancelled, self.report
        if cancelled():
            raise GenerationCancelled()
        job.validate()
        deadline = time.monotonic() + TIME_LIMIT
        target = unique_output_path(Path(job.output_path).expanduser())
        target.parent.mkdir(parents=True, exist_ok=True)
        if self.proc is None:
            self._prepare(job, target, deadline)
        elif self.key != session_key(job) or not self.keep_alive or self.proc.poll() is not None:
            raise RuntimeError('The warm ROCm worker cannot accept this narration part')
        self.part += 1
        with tempfile.TemporaryDirectory(prefix='part-', dir=self.root) as directory:
            work = Path(directory)
            return self._render_part(job, target, work, deadline, progress, cancelled, report)

    def _render_part(self, job, target, work, deadline, progress, cancelled, report):
        from .engine import GenerationCancelled
        child_job = job.as_json()
        reference_sha = None
        if job.voice_path:
            reference = Path(job.voice_path)
            if reference.stat().st_size > 128 * 1024**2:
                raise RuntimeError('Choose a reference file smaller than 128 MiB for the bounded ROCm job')
            snapshot = work / ('reference' + reference.suffix)
            with reference.open('rb') as source_file:
                reference_sha = hashlib.file_digest(source_file, 'sha256').hexdigest()
            shutil.copyfile(reference, snapshot)
            with reference.open('rb') as source_file, snapshot.open('rb') as copied:
                if (hashlib.file_digest(source_file, 'sha256').hexdigest() != reference_sha
                    or hashlib.file_digest(copied, 'sha256').hexdigest() != reference_sha):
                    raise RuntimeError('Voice reference changed during snapshot; no render was started')
            child_job['voice_path'] = str(snapshot)

        request = dict(job=job.as_json(), overlay=str(self.overlay), source_root=str(self.source),
            model_dir=str(self.model), work=str(work), parent_pid=os.getpid(),
            child_voice_path=child_job['voice_path'], ffmpeg='/usr/bin/ffmpeg',
            proof_path=str(self.diagnostics / 'gpu-evidence.json'),
            session_root=str(self.root) if self.keep_alive else '',
            cooldown_guard_active=self.cooldown is not None)
        response = work / 'response.json'
        request_file = work / 'request.json'
        request_file.write_text(json.dumps(request, ensure_ascii=False), encoding='utf-8')
        if self.proc is None:
            self._start(request_file, response)
        else:
            report('Reusing the loaded Chatterbox ROCm model.')
            command = work / 'command.json'
            command.write_text(json.dumps(dict(request=str(request_file), response=str(response))), encoding='utf-8')
            os.replace(command, self.root / 'next.json')
        result = self._result(response, deadline)
        if not self.keep_alive:
            self.proc.wait()
        runtime = result['runtime']; validate_proof(runtime)
        if self.keep_alive and (runtime.get('session_pid') != self.proc.pid or
                                runtime.get('model_load_count') != 1):
            raise RuntimeError('The warm ROCm worker did not prove one model load in the batch session')
        expected_engine = hashlib.sha256((self.source / 'chatterbox_studio' / 'engine.py').read_bytes()).hexdigest()
        if runtime.get('engine_source_sha256') != expected_engine:
            raise RuntimeError('External child did not use this build\'s exact shared Chatterbox engine source')
        audio = work / ('render.' + job.format)
        metadata = audio.with_suffix('.json')
        if not audio.is_file() or audio.stat().st_size < 44 or not metadata.is_file():
            raise RuntimeError('External ROCm produced no valid-sized recording and matching metadata')
        if job.format == 'wav':
            with wave.open(str(audio), 'rb') as recording:
                if recording.getnframes() <= 0:
                    raise RuntimeError('External ROCm produced empty audio')
        saved = json.loads(metadata.read_text(encoding='utf-8'))
        if (saved.get('text') != job.text or saved.get('prepared_text') != job.render_text
            or saved.get('generation_kwargs') != job.generation_kwargs()
            or saved.get('effective_settings') != job.effective_settings()
            or saved.get('render_plan') != [asdict(step) for step in job.render_steps()]):
            raise RuntimeError('Child render settings/text differ from the original narration snapshot')
        saved.update(job.as_json(), original_text=job.text, prepared_text=job.render_text,
            output_path=str(target), device_used='rocm', runtime={**runtime,
                'sampled_group_peak_rss_bytes': self.peak, 'ram_budget_bytes': RAM_LIMIT,
                'timeout_seconds': TIME_LIMIT, 'cpu_fallback': False, 'diagnostics': str(self.diagnostics),
                'gpu_cooldown': {'requested': job.rocm_cooldown, 'active': self.cooldown is not None,
                    'session_pauses': self.cooldown.pause_count if self.cooldown else 0,
                    'session_paused_seconds': self.cooldown.total_paused if self.cooldown else 0.0},
                'reference_sha256': reference_sha})
        metadata.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding='utf-8')
        if cancelled():
            raise GenerationCancelled()
        publish(audio, metadata, target)
        steps = sum(s.kind == 'speech' for s in job.render_steps())
        progress(steps, steps)
        report('Saved external Chatterbox ROCm recording: ' + str(target))
        return target


def render_external(job, report, progress, cancelled):
    with ExternalSession(report, cancelled, keep_alive=False) as session:
        return session.render(job, progress)
