"""No live GPU coverage: fake sensors, real Linux CPU processes."""

import fcntl
import json
import os
import signal
from dataclasses import replace

import pytest

from chatterbox_studio import rocm, rocm_cooldown
from chatterbox_studio.engine import Engine
from test_chatterbox_rocm import job, protocol


def test_one_supported_amdgpu_profile_and_junction_sensor(tmp_path, monkeypatch):
    for name in ('HIP_VISIBLE_DEVICES', 'ROCR_VISIBLE_DEVICES',
                 'CUDA_VISIBLE_DEVICES', 'GPU_DEVICE_ORDINAL'):
        monkeypatch.delenv(name, raising=False)
    device = tmp_path / 'card2' / 'device'
    chip = device / 'hwmon' / 'hwmon28'
    chip.mkdir(parents=True)
    (device / 'driver').symlink_to(tmp_path / 'drivers' / 'amdgpu')
    for name, value in dict(vendor='0x1002', device='0x7480', subsystem_vendor='0x1458',
                            subsystem_device='0x2418').items():
        (device / name).write_text(value)
    for name, value in dict(name='amdgpu', temp3_label='junction', temp3_crit='110000',
                            temp3_input='97750').items():
        (chip / name).write_text(value)
    assert rocm_cooldown.junction_reader(tmp_path)() == 97.75
    for selector in ('HIP_VISIBLE_DEVICES', 'ROCR_VISIBLE_DEVICES',
                     'CUDA_VISIBLE_DEVICES', 'GPU_DEVICE_ORDINAL'):
        # Empty selectors can explicitly hide every device.
        for value in ('', '0'):
            with monkeypatch.context() as env:
                env.setenv(selector, value)
                with pytest.raises(rocm_cooldown.CooldownUnavailable, match='selection override'):
                    rocm_cooldown.junction_reader(tmp_path)
    (chip / 'temp3_input').write_text('invalid')
    with pytest.raises(rocm_cooldown.CooldownUnavailable, match='telemetry'):
        rocm_cooldown.junction_reader(tmp_path)
    other = tmp_path / 'card3' / 'device'
    other.mkdir(parents=True)
    (other / 'driver').symlink_to(tmp_path / 'drivers' / 'nvidia')
    with pytest.raises(rocm_cooldown.CooldownUnavailable, match='one identifiable'):
        rocm_cooldown.junction_reader(tmp_path)


def test_recovery_at_deadline_resumes_and_failure_does_not():
    junction = 98
    signals = []
    controller = rocm_cooldown.Cooldown(lambda: junction, lambda _: None)
    controller.step(1, signals.append)
    assert controller.paused
    junction = 85.01
    controller.step(30.99, signals.append)
    with pytest.raises(RuntimeError, match='30 seconds'):
        controller.step(31, signals.append)
    assert signals == [signal.SIGSTOP]
    junction = 85
    controller.step(31, signals.append)
    assert signals == [signal.SIGSTOP, signal.SIGCONT]
    assert not controller.paused and controller.total_paused == 30


@pytest.mark.parametrize('warm', [False, True])
def test_actual_worker_pauses_resumes_and_keeps_lease(tmp_path, protocol, monkeypatch, warm):
    _, lock = protocol
    lock.touch()
    candidate = job(tmp_path, rocm_cooldown=True, rocm_gpu_lock=str(lock))
    readings = iter([98, 85])
    monkeypatch.setattr(rocm, 'junction_reader', lambda: lambda: next(readings, 84))
    notices = []
    def report(text):
        notices.append(text)
        if text.startswith(('Paused', 'GPU cooled')):
            with lock.open('r+') as fd, pytest.raises(BlockingIOError):
                fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    with rocm.ExternalSession(report, lambda: False, keep_alive=warm) as running:
        output = running.render(candidate, lambda *_: None)
        first = running.proc.pid
        if warm:
            output = running.render(replace(candidate, output_path=str(tmp_path / 'part2.wav')), lambda *_: None)
            assert running.proc.pid == first
        sidecar = json.loads(output.with_suffix('.json').read_text())
        assert sidecar['runtime']['gpu_cooldown']['active'] is True
        assert sidecar['runtime']['gpu_cooldown']['session_pauses'] == 1
    assert any(text.startswith('Paused') for text in notices)
    assert any('resumed' in text for text in notices)
    with lock.open('r+') as fd:
        fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_timeout_cleans_stopped_worker_before_releasing_the_lease(tmp_path, protocol, monkeypatch):
    configure, lock = protocol
    configure('hang')
    lock.touch()
    monkeypatch.setattr(rocm, 'junction_reader', lambda: lambda: 99)
    monkeypatch.setattr(rocm_cooldown, 'MAX_PAUSE_SECONDS', .1)
    candidate = job(tmp_path, rocm_cooldown=True, rocm_gpu_lock=str(lock))
    with pytest.raises(RuntimeError, match='did not cool'):
        Engine().render(candidate, lambda _: None, lambda *_: None, lambda: False)
    receipt = json.loads(next(tmp_path.glob('.pvs-rocm-diagnostics/*/process.json')).read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(receipt['pid'], 0)
    assert not rocm.group_rss(receipt['process_group'])
    assert not (tmp_path / 'output.wav').exists()
    with lock.open('r+') as fd:
        fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_no_hardware_profile_reports_unavailable_and_runs_unmodified(tmp_path, protocol, monkeypatch):
    _, lock = protocol
    def unavailable():
        raise rocm_cooldown.CooldownUnavailable('no supported profile')
    monkeypatch.setattr(rocm, 'junction_reader', unavailable)
    candidate = job(tmp_path, rocm_cooldown=True, rocm_gpu_lock=str(lock))
    notices = []
    output = Engine().render(candidate, notices.append, lambda *_: None, lambda: False)
    assert any('GPU cooldown unavailable' in line for line in notices)
    assert output.is_file() and not lock.exists()


def test_standalone_fallback_but_never_bypass_shared_contention(tmp_path, monkeypatch):
    monkeypatch.setenv('PLAGUES_VOICE_STUDIO_HOME', str(tmp_path))
    shared = tmp_path / 'fake-shared.lock'
    fallback = tmp_path / 'rocm-cooldown.lock'
    with rocm_cooldown.cooldown_lease(shared):
        assert fallback.is_file()
        with pytest.raises(RuntimeError, match='GPU lease'):
            with rocm_cooldown.cooldown_lease(shared):
                pytest.fail('bypassed held fallback')
    fallback.unlink()
    shared.touch()
    with rocm_cooldown.cooldown_lease(shared) as fd:
        assert os.fstat(fd).st_ino == shared.stat().st_ino
        with pytest.raises(RuntimeError, match='GPU lease'):
            with rocm_cooldown.cooldown_lease(shared):
                pytest.fail('bypassed held shared lock')
    assert not fallback.exists()
