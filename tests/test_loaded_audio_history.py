import hashlib
import json
import shutil
import subprocess
import wave

import numpy as np
import pytest

from chatterbox_studio.voice_effects import EFFECTS, apply_voice_effect


def pcm(path, samples, rate=8000):
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        stream.writeframes(np.asarray(samples,dtype='<i2').tobytes())
    return path


@pytest.mark.parametrize('kind', tuple(EFFECTS))
def test_effect_stream_matches_non_streamed_samples(tmp_path, kind, monkeypatch):
    from chatterbox_studio import voice_effects as fx
    # Deliberately run several very small blocks, including transitions inside
    # the longest tap, and compare the whole result to unbounded DSP.
    monkeypatch.setattr(fx, 'BLOCK', 767)
    rng = np.random.default_rng(87)
    samples = rng.integers(-11000, 11000, 16000).astype('<i2')
    source = pcm(tmp_path/'dry.wav',samples)
    final = apply_voice_effect(source, kind)
    x = (samples.astype(np.float32) / 32768).reshape(-1,1)
    with wave.open(str(final), 'rb') as saved:
        assert saved.readframes(16000) == fx._processed(x,0,len(x),8000,kind,.65)


def test_effect_handles_audio_longer_than_two_minutes(tmp_path):
    source = pcm(tmp_path/'long.wav',np.zeros(8000*121,dtype='<i2'))
    result = apply_voice_effect(source, 'god')
    with wave.open(str(result), 'rb') as out:
        assert out.getnframes()==8000*121


@pytest.mark.parametrize('codec,ext',[('libmp3lame','mp3'),('flac','flac'),('libopus','ogg'),('aac','m4a')])
def test_compressed_source_decodes_to_separate_effect_wav(tmp_path, monkeypatch,codec,ext):
    import imageio_ffmpeg
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        pytest.skip('FFmpeg unavailable')
    monkeypatch.setattr(imageio_ffmpeg,'get_ffmpeg_exe',lambda:ffmpeg)
    dry = pcm(tmp_path/'fixture.wav',[5,100,-65,900]*2000)
    encoded = tmp_path/f'loaded.{ext}'
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-i',str(dry),
                    '-c:a',codec,str(encoded)],check=True)
    before=encoded.read_bytes()
    result=apply_voice_effect(encoded,'god',destination=tmp_path/'exports')
    assert result == tmp_path/'exports'/'loaded-god.wav'
    assert encoded.read_bytes()==before and not list(result.parent.glob('.pvs-effect-*'))
    info=json.loads(result.with_suffix('.json').read_text())
    assert info['input_decoded'] and info['source_sha256']==hashlib.sha256(before).hexdigest()
    with wave.open(str(result),'rb') as out:
        assert out.getframerate()==48000 and out.getnframes() > 40000


def test_desktop_load_effect_restart_and_old_export_recovery(tmp_path, monkeypatch):
    from time import monotonic, sleep
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit, QWidget
    from types import SimpleNamespace
    from chatterbox_studio.engine_lab import EngineLab
    from chatterbox_studio.export_browser import ExportBrowser
    from chatterbox_studio.recording_history import HISTORY_KEY

    app = QApplication.instance() or QApplication([])
    folder = tmp_path/'exports'; folder.mkdir()
    imported = pcm(tmp_path/'external.wav',[5,100,-65,900]*2500)
    prior = pcm(folder/'prior.wav',[1000]*2500)
    prior.with_suffix('.json').write_text(json.dumps({'engine':'chatterbox','model':'nano'}))
    orphan = pcm(folder/'no-sidecar.wav',[1000]*2500)
    monkeypatch.setattr('chatterbox_studio.engine_lab.new_export_directory',lambda _:folder)
    monkeypatch.setattr('chatterbox_studio.export_browser.new_export_directory',lambda _:folder)
    monkeypatch.setattr('chatterbox_studio.export_browser.old_export_directories',lambda:[])
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**k:(str(imported),'Audio'))

    def widgets():
        host=QWidget()
        host.storage=tmp_path/'data'
        host.editor=QPlainTextEdit(host)
        host.player=SimpleNamespace(stop=lambda:None)
        host.voices=SimpleNamespace(list_voices=lambda:[])
        host.settings=QSettings(str(tmp_path/'voice.ini'),QSettings.Format.IniFormat)
        host.export_browser=ExportBrowser(host)
        host.engine_lab=EngineLab(host)
        return host

    host=widgets()
    assert host.engine_lab.table.rowCount()==1 and host.engine_lab.table.item(0,3).text()==str(prior)
    host.engine_lab.load_audio()
    assert host.engine_lab.apply_effect.isEnabled() and host.engine_lab.selected_path()==imported
    browser=host.export_browser
    before=imported.read_bytes()
    browser.load.click()
    assert browser.selected_path()==imported and browser.effect_button.isEnabled()
    browser.effect_button.click()
    deadline=monotonic()+8
    while browser.is_busy and monotonic() < deadline:
        app.processEvents();sleep(.01)
    app.processEvents()
    assert not browser.is_busy
    final=folder/'external-robotic.wav'
    assert browser.selected_path()==final and final.is_file() and imported.read_bytes()==before
    prior.unlink()
    host.close()
    reopened=widgets()
    assert reopened.engine_lab.table.rowCount()==1
    assert reopened.engine_lab.table.item(0,3).text()==str(final)
    assert str(imported) not in reopened.settings.value(HISTORY_KEY,type=str)
    assert orphan.is_file()
    reopened.close()
