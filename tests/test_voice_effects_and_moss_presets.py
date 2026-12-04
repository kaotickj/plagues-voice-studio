import hashlib
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
import wave

import numpy as np
import pytest

from chatterbox_studio.moss_presets import MOSS_PRESETS, matching_moss_preset
from chatterbox_studio.voice_effects import EFFECTS, apply_voice_effect, VoiceEffectCancelled, VoiceEffectError

def make_pcm(path, channels=1, width=2, rate=24000):
    t=np.arange(rate)/rate
    x=np.rint(17000*np.sin(2*np.pi*220*t)).astype("<i2")
    data=np.column_stack((x,-x)).astype("<i2").tobytes() if channels==2 else x.tobytes()
    with wave.open(str(path),"wb") as w:
        w.setparams((channels,width,rate,0,"NONE","not compressed"))
        w.writeframes(data if width==2 else b"\x60"*rate)
    return path

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

@pytest.mark.parametrize("effect",tuple(EFFECTS))
@pytest.mark.parametrize("channels",[1,2])
def test_fx_preserves_dry_duration_channels_and_hashes(tmp_path,effect,channels):
    dry=make_pcm(tmp_path/"voice.wav",channels)
    before=sha(dry)
    wet=apply_voice_effect(dry,effect,.8)
    with wave.open(str(wet),"rb") as w:
        assert (w.getnframes(),w.getnchannels(),w.getframerate(),w.getsampwidth())==(24000,channels,24000,2)
        samples=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").reshape(-1,channels)
        assert np.any(samples) and int(np.max(np.abs(samples.astype(int)))) < 32767
        if channels==2:
            assert np.array_equal(samples[:,0],-samples[:,1])
    assert sha(dry)==before and sha(wet)!=before
    receipt=json.loads(wet.with_suffix(".json").read_text())
    assert receipt["source_sha256"]==before and receipt["output_sha256"]==sha(wet)
    assert receipt["effect"]==effect and receipt["wet_strength"]==.8

def test_fx_strength_and_sound_choices_differ(tmp_path):
    dry=make_pcm(tmp_path/"voice.wav")
    a=apply_voice_effect(dry,"robotic",.3)
    b=apply_voice_effect(dry,"robotic",.8)
    c=apply_voice_effect(dry,"demonic",.8)
    assert len({sha(p) for p in (a,b,c)})==3

def test_fx_never_replaces_wav_or_sidecar(tmp_path):
    dry=make_pcm(tmp_path/"voice.wav")
    occupied=tmp_path/"voice-robotic.wav"
    occupied.write_bytes(b"existing wav")
    side=tmp_path/"voice-robotic-2.json"
    side.write_text("existing receipt")
    result=apply_voice_effect(dry,"robotic")
    assert result.name=="voice-robotic-3.wav"
    assert occupied.read_bytes()==b"existing wav" and side.read_text()=="existing receipt"

def test_cancel_or_bad_format_leaves_no_files(tmp_path):
    wav=make_pcm(tmp_path/"ok.wav")
    before=sha(wav)
    cancelled=Event();cancelled.set()
    with pytest.raises(VoiceEffectCancelled):
        apply_voice_effect(wav,"demonic",cancelled=cancelled)
    bad=tmp_path/"bad.wav"; bad.write_bytes(b"Broken WAV")
    with pytest.raises(VoiceEffectError,match="decode"):
        apply_voice_effect(bad,"robotic")
    with pytest.raises(VoiceEffectError):
        apply_voice_effect(wav,"robotic",float("nan"))
    assert sha(wav)==before and {x.name for x in tmp_path.iterdir()}=={"ok.wav","bad.wav"}

def test_moss_presets_are_intuitive_and_custom_edits_are_not_overwritten():
    assert len(MOSS_PRESETS)==8
    assert sum(x.label.startswith("Male:") for x in MOSS_PRESETS.values())==4
    assert sum(x.label.startswith("Female:") for x in MOSS_PRESETS.values())==4
    assert len({x.seed for x in MOSS_PRESETS.values()})==8
    for key,row in MOSS_PRESETS.items():
        assert row.label.split(":")[0].lower() in row.description
        assert matching_moss_preset(row.description,row.seed)==key
        assert matching_moss_preset(row.description+" Personal edit.",row.seed)==""

def test_engine_desktop_presets_and_effect_worker(tmp_path,monkeypatch):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication,QPlainTextEdit,QWidget,QTableWidgetItem
    from chatterbox_studio.engine_lab import EngineLab, OptionalEngineWorker
    app=QApplication.instance() or QApplication([])
    host=QWidget()
    host.storage=tmp_path
    host.editor=QPlainTextEdit(host)
    host.player=SimpleNamespace(stop=lambda:None)
    host.voices=SimpleNamespace(list_voices=lambda:[])
    host.export_browser=SimpleNamespace(add_root=lambda p:None)
    ui=EngineLab(host)
    try:
        assert ui.moss_preset.isHidden()
        ui.engine.setCurrentIndex(ui.engine.findData("moss"))
        assert not ui.moss_preset.isHidden()
        idx=ui.moss_preset.findData("female_radio_host")
        ui._moss_preset_selected(idx)
        assert ui.moss_preset.currentData()=="female_radio_host"
        assert ui.moss_seed.text()==MOSS_PRESETS["female_radio_host"].seed
        ui.moss_design.setText("Custom fictional alto")
        assert ui.moss_preset.currentData()==""
        assert ui.moss_design.text()=="Custom fictional alto"
        source=make_pcm(tmp_path/"dry.wav")
        ui.table.insertRow(0)
        item=QTableWidgetItem(str(source));item.setData(Qt.ItemDataRole.UserRole,str(source))
        ui.table.setItem(0,3,item);ui.table.selectRow(0)
        assert ui.apply_effect.isEnabled()
        got={}
        monkeypatch.setattr(ui,"_start",lambda **kw:got.update(kw))
        ui.apply_selected_effect()
        assert got["effect"]==(source,"robotic",.65)
        worker=OptionalEngineWorker(effect=got["effect"])
        worker.effect_result.connect(ui._effect_saved)
        errors=[]
        worker.failure.connect(errors.append)
        worker.run()
        assert not errors and ui.table.rowCount()==2
        assert ui.table.item(1,1).text()=="Robotic Radio"
        assert ui.selected_path().name=="dry-robotic.wav"
    finally:
        ui.close();host.close()


def test_chatterbox_export_effect_saves_and_selects_separate_wav(tmp_path, monkeypatch):
    from time import monotonic, sleep
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication, QWidget
    from chatterbox_studio.app import MainWindow
    from chatterbox_studio.export_browser import ExportBrowser

    qt = QApplication.instance() or QApplication([])
    host = QWidget()
    host.storage = tmp_path / "storage"
    host.settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    host.player = SimpleNamespace(stop=lambda: None)
    monkeypatch.setattr("chatterbox_studio.export_browser.old_export_directories", lambda: [])
    library = ExportBrowser(host)
    host.export_browser = library
    host.tabs = SimpleNamespace(setCurrentWidget=lambda tab: selected_tabs.append(tab))
    selected_tabs = []
    source = make_pcm(tmp_path / "chatterbox-test.wav")
    original = source.read_bytes()
    host.last_output = str(source)

    MainWindow._effect_last_export(host)
    assert selected_tabs == [library]
    assert library.selected_path() == source and library.effect_button.isEnabled()
    library.effect_choice.setCurrentIndex(library.effect_choice.findData("demonic"))
    library.effect_button.click()
    deadline = monotonic() + 5
    while library.is_busy and monotonic() < deadline:
        qt.processEvents()
        sleep(.01)
    qt.processEvents()
    assert not library.is_busy
    result = source.with_name("chatterbox-test-demonic.wav")
    assert library.selected_path() == result
    assert source.read_bytes() == original and result.read_bytes() != original
    assert result.with_suffix(".json").exists()
    host.close()


def test_new_voice_effects_distinct_and_available_for_chatterbox(tmp_path):
    import wave
    from chatterbox_studio.voice_effects import EFFECTS
    dry = make_pcm(tmp_path / "narration.wav")
    assert EFFECTS["god"] == "God"
    hashes = [sha(apply_voice_effect(dry, effect, .75)) for effect in EFFECTS]
    assert len(set(hashes)) == len(hashes)

    # A single short impulse should produce a decaying chamber around 483ms.
    impulse = tmp_path / "impulse.wav"
    with wave.open(str(impulse), "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        samples = np.zeros(24000, dtype="<i2")
        samples[0] = 20000
        out.writeframes(samples.tobytes())
    with wave.open(str(apply_voice_effect(impulse, "god", 1.0)), "rb") as inp:
        wet = np.frombuffer(inp.readframes(inp.getnframes()), dtype="<i2")
    assert 0 < abs(int(wet[11592])) < abs(int(wet[1080])) < abs(int(wet[0]))
    assert wet.size == samples.size


def test_about_credits_readout_and_model_choices():
    from PyQt6.QtWidgets import QApplication, QTabWidget
    from chatterbox_studio.about_dialog import AboutDialog
    qt = QApplication.instance() or QApplication([])
    dialog = AboutDialog()
    tabs = dialog.findChild(QTabWidget, "about_tabs")
    tabs.setCurrentWidget(dialog.credits)
    assert tabs.tabText(tabs.currentIndex()) == "Credits && Licenses"
    assert dialog.credits.accessibleName() == "Credits and Licenses"
    readout = dialog.credits.toPlainText()
    assert readout.startswith("Credits & Licenses")
    for name in ("Nano", "Turbo", "Original English", "Multilingual V3", "0.6B",
                 "1.7B", "IndexTTS 2.5", "Kokoro-82M", "Bark Large", "MOSS VoiceGenerator", "Seed-VC"):
        assert name in readout
    assert "Bilibili Model Use License" in readout
    assert "Kokoro-82M/v1.0-INT8" in dialog.diagnostics.toPlainText()
    assert 'href="https://huggingface.co/suno/bark"' in dialog.credits.toHtml()
    dialog.close()
