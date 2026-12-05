import json
from pathlib import Path
import shutil
import struct
import subprocess
import wave

import pytest

from chatterbox_studio.audio_assembly import GenerationCancelled
from chatterbox_studio.batch_join import AssemblyPlan, assemble_batch
from chatterbox_studio.jobs import NarrationJob
from chatterbox_studio import worker


def write_wave(path, pattern, rate=16000):
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        stream.writeframes(struct.pack('<'+'h'*len(pattern), *pattern))
    return path


def test_wav_join_is_ordered_exact_and_collision_safe(tmp_path):
    parts = {'a': write_wave(tmp_path/'part-001.wav', [12, 1]),
             'b': write_wave(tmp_path/'part-002.wav', [7, 9, 8])}
    target = tmp_path/'narration.wav'; target.write_bytes(b'Existing export')
    manuscript = 'Author text.\n\n[pause:0.2s] Another section.'
    final = assemble_batch(AssemblyPlan(('a', 'b'), target, manuscript), dict(reversed(list(parts.items()))), lambda: False)
    assert target.read_bytes() == b'Existing export' and final != target
    with wave.open(str(final)) as source:
        assert source.getnframes() == 5 and source.getframerate() == 16000
        assert struct.unpack('<5h',source.readframes(5)) == (12, 1, 7, 9, 8)
    data = json.loads(final.with_suffix('.json').read_text())
    assert data['text'] == manuscript and data['joined_parts'] == 2


@pytest.mark.parametrize('reason', ['missing', 'bad_rate', 'cancel'])
def test_no_partial_join_preserves_finished_parts(tmp_path, reason):
    parts = {'a': write_wave(tmp_path/'part-001.wav', [8]*100)}
    if reason != 'missing':
        parts['b'] = write_wave(tmp_path/'part-002.wav', [9]*100, rate=8000)
    target = tmp_path/'narration.wav'
    cancel_checks = iter([False, False, True])
    cancelled = (lambda: next(cancel_checks)) if reason == 'cancel' else (lambda: False)
    with pytest.raises(GenerationCancelled if reason == 'cancel' else ValueError):
        assemble_batch(AssemblyPlan(('a','b'), target, 'Full manuscript.'), parts, cancelled)
    assert not target.exists() and not target.with_suffix('.json').exists()
    assert not list(tmp_path.glob('.pvs-join-*')) and all(p.is_file() for p in parts.values())


def test_mp3_encodes_only_joined_pcm(tmp_path, monkeypatch):
    binary = shutil.which('ffmpeg')
    if binary is None:
        pytest.skip('system FFmpeg unavailable')
    import imageio_ffmpeg
    monkeypatch.setattr(imageio_ffmpeg, 'get_ffmpeg_exe', lambda: binary)
    parts = {'a': write_wave(tmp_path/'part-001.wav', [500]*4000),
             'b': write_wave(tmp_path/'part-002.wav', [-500]*4000)}
    target = tmp_path/'narration.mp3'
    assert assemble_batch(AssemblyPlan(('a','b'), target, 'Two lines.'), parts, lambda: False) == target
    decoded = subprocess.check_output([binary, '-hide_banner','-loglevel','error','-i',str(target),
                                       '-f','s16le','pipe:1'])
    assert len(decoded) == 16000
    samples = struct.unpack('<8000h', decoded)
    assert sum(samples[500:3500]) > 0 and sum(samples[4500:7500]) < 0


def test_worker_joins_once_and_removes_only_successful_intermediates(tmp_path, monkeypatch):
    from PyQt6.QtCore import QCoreApplication
    app = QCoreApplication.instance()
    from PyQt6.QtWidgets import QApplication
    app = app or QApplication([])
    jobs = [NarrationJob.new(text=str(i), model='nano', device='cuda', language='en',
                            voice_path='', output_path=str(tmp_path/f'part-{i:03}.wav')) for i in range(3)]
    calls = []
    class FixtureEngine:
        def render(self, job, *_):
            calls.append(job.job_id)
            return write_wave(Path(job.output_path), [145] * 100)
    monkeypatch.setattr(worker, 'Engine', FixtureEngine)
    ids = tuple(job.job_id for job in jobs)
    plan = AssemblyPlan(ids, tmp_path/'narration.wav', 'Three lines.')
    keep = tmp_path/'keep.wav'; keep.write_bytes(b'Unrelated')
    run = worker.RenderWorker(jobs, assemblies={ids[-1]:plan})
    joined = []; run.batch_joined.connect(lambda *args: joined.append(args))
    run.run()
    assert calls == list(ids) and joined == [(ids, str(plan.target))]
    assert sorted(p.name for p in tmp_path.iterdir()) == ['keep.wav', 'narration.json', 'narration.wav']
