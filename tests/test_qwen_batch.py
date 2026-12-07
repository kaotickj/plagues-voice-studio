import json
from pathlib import Path
from threading import Event
import wave

import pytest
from PyQt6.QtCore import QSettings

from chatterbox_studio import qwen_batch as batch
from chatterbox_studio.reference_transcripts import read_transcript, save_transcript


def ref_wav(path, sample=0):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        out.writeframes(sample.to_bytes(2, "little", signed=True) * 2400)


def settings(tmp_path, transcript="Some exact words."):
    path = tmp_path/"ref.wav"
    ref_wav(path)
    return dict(model="Qwen/Qwen3-TTS-12Hz-0.6B-Base", language="English",
                voice_path=str(path), ref_text=transcript)


def test_qwen_plan_preserves_order_and_optional_reference_text(tmp_path):
    text = ("One paragraph ends here. " * 6).strip() + "\n\n" + ("The second paragraph follows. " * 6).strip()
    template, parts = batch.plan_qwen_batch(text, 200, settings(tmp_path, ""))
    assert len(parts) == 2 and all(len(p) <= 200 for p in parts)
    assert " ".join(" ".join(parts).split()) == " ".join(text.split())
    jobs = batch.make_qwen_jobs(template, parts, tmp_path)
    assert all(j.request()["device"] == "vulkan" and j.request()["ref_text"] == "" for j in jobs)
    assert all(j.request()["voice_path"] == str(tmp_path/"ref.wav") for j in jobs)
    with pytest.raises(RuntimeError, match="4,000"):
        batch.plan_qwen_batch(text, 200, settings(tmp_path, "a"*4001))


def test_reference_transcript_tracks_audio_not_filename(tmp_path, monkeypatch):
    from chatterbox_studio import reference_transcripts as notes
    monkeypatch.setattr(notes, "_settings", lambda: QSettings(
        str(tmp_path/"transcripts.ini"), QSettings.Format.IniFormat))
    a, b = tmp_path/"a.wav", tmp_path/"b.wav"
    ref_wav(a)
    ref_wav(b)
    assert read_transcript(a) == ""
    save_transcript(a, "These are the words.\nSecond line.")
    assert read_transcript(b) == "These are the words.\nSecond line."
    save_transcript(b, "Corrected words.")
    assert read_transcript(a) == "Corrected words."
    ref_wav(b, 4)
    assert read_transcript(b) == ""
    save_transcript(a, "")
    assert read_transcript(a) == ""


@pytest.mark.parametrize("failure", [False, True])
def test_native_session_uses_one_launch_and_exact_reference(tmp_path, monkeypatch, failure):
    template, _ = batch.plan_qwen_batch("Good evening.", 200, settings(tmp_path))
    jobs = batch.make_qwen_jobs(template, ("Good evening.", "This is part two."), tmp_path)
    (tmp_path/"runtime").touch()
    config = dict(executable=str(tmp_path/"runtime"), family="qwen3_tts", model_dir=str(tmp_path))
    monkeypatch.setattr(batch.n, "validate_native_configuration", lambda *a: config)
    monkeypatch.setattr(batch.n, "_placement", lambda *a: {"actual_device": "Vulkan0"})
    commands = []
    def launch(command, *args):
        commands.append(command)
        value = lambda flag: command[command.index(flag)+1]
        assert value("--reference-text") == "Some exact words." and value("--backend") == "vulkan"
        assert "x_vector_only_mode=false" in command
        assert "--out" not in command
        directory = Path(value("--batch-text-dir"))
        output = Path(value("--out-dir"))
        assert [(p.name, p.read_text()) for p in sorted(directory.iterdir())] == [
            ("part-001.txt", "Good evening."), ("part-002.txt", "This is part two.")]
        ref_wav(output/"part-001_audio.wav")
        if not failure:
            ref_wav(output/"part-002_audio.wav", 5)
    monkeypatch.setattr(batch.n, "_run_owned", launch)
    results = batch.render_qwen_batch(jobs, Event(), lambda text: None)
    if failure:
        with pytest.raises(ValueError, match="part-002"):
            list(results)
        assert not (tmp_path/"part-001.wav").exists()
    else:
        assert [path.name for _, path in results] == ["part-001.wav", "part-002.wav"]
        record = json.loads((tmp_path/"part-002.json").read_text())
        assert record["text"] == "This is part two."
        assert record["runtime"]["actual_device"] == "Vulkan0"
        assert record["runtime"]["conditioning"]["exact_transcript_used"]
    assert len(commands) == 1

def test_batch_window_reference_controls(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from PyQt6.QtWidgets import QApplication
    from chatterbox_studio.app import MainWindow
    from chatterbox_studio import reference_transcripts as notes
    monkeypatch.setattr(notes, "_settings", lambda: QSettings(
        str(tmp_path/"transcripts.ini"), QSettings.Format.IniFormat))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path/"config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path/"data"))
    app = QApplication.instance() or QApplication([])
    host = MainWindow()
    monkeypatch.setattr(batch.n, "validate_native_configuration", lambda *a: {})
    spec = next(x for x in host.plugins.specs if x.plugin_id == "long-text-batch")
    dialog = host.plugins.open(spec)
    panel = dialog.panel
    panel.engine.setCurrentIndex(panel.engine.findData("qwen3"))
    path = tmp_path/"ref.wav"
    ref_wav(path)
    monkeypatch.setattr(host.voices, "list_voices", lambda: [{"name": "Sample voice", "id": "sample"}])
    monkeypatch.setattr(host.voices, "resolve", lambda key: str(path) if key == "sample" else "")
    panel.refresh_saved_references()
    index = panel.saved_reference.findData("sample")
    panel.saved_reference.setCurrentIndex(index)
    panel.saved_reference.activated.emit(index)
    assert panel.reference.text() == str(path)
    assert panel.reference_text.toPlainText() == "" and panel.play_reference.isEnabled()
    play = Mock()
    monkeypatch.setattr(panel.reference_player, "play", play)
    panel.play_reference.click()
    play.assert_called_once_with()
    assert panel.reference_player.source().toLocalFile() == str(path)
    panel.reference_text.setPlainText("The words in the clip.")
    panel.save_reference_text()
    panel.reference_text.setPlainText("The corrected words.")
    panel.save_reference_text()
    panel.reference.clear()
    from PyQt6.QtWidgets import QFileDialog, QPushButton
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), "Audio"))
    next(b for b in panel.findChildren(QPushButton) if b.text() == "Browse…").click()
    assert panel.reference.text() == str(path)
    assert panel.saved_reference.currentData() == "sample"
    assert panel.reference_text.toPlainText() == "The corrected words."
    panel.destination = tmp_path
    manuscript = "Qwen Three TTS. " + "The separate manuscript. " * 30
    panel.source.setPlainText(manuscript)
    panel.limit.setValue(200)
    assert not panel.spell_tts.isChecked()
    panel.preview()
    assert panel.run.isEnabled(), panel.status.text()
    panel.spell_tts.setChecked(True)
    assert not panel.run.isEnabled()
    panel.preview()
    assert "Qwen Three T-T-S." in panel.parts.toPlainText()
    assert panel.source.toPlainText() == manuscript
    assert panel.reference_text.toPlainText() == "The corrected words."
    panel.enqueue.click()
    assert len(host.queue) > 1 and host.thread is None
    assert {j.request()["ref_text"] for j in host.queue} == {"The corrected words."}
    assert all("corrected" not in j.text and j.device == "vulkan" for j in host.queue)
    dialog.close()
    host.close()


@pytest.mark.parametrize("enabled,language,expected", [
    (False, "English", "Index TTS."),
    (True, "Spanish", "Index TTS."),
    (True, "English", "Index T-T-S."),
])
def test_qwen_batch_pronunciation_is_opt_in_and_never_edits_reference(
        tmp_path, enabled, language, expected):
    opts = settings(tmp_path, "Exact words: TTS.")
    opts.update(spell_tts=enabled, language=language)
    template, parts = batch.plan_qwen_batch("Index TTS.", 200, opts)
    assert parts == (expected,)
    request = batch.make_qwen_jobs(template, parts, tmp_path)[0].request()
    assert request["text"] == expected and request["ref_text"] == "Exact words: TTS."
    assert "spell_tts" not in request
    assert opts["spell_tts"] is enabled


def test_qwen_batch_pronunciation_expands_before_part_limit(tmp_path):
    opts = settings(tmp_path)
    manuscript = "We test " + "TTS " * 45 + "today."
    _, plain = batch.plan_qwen_batch(manuscript, 200, opts)
    opts["spell_tts"] = True
    _, spelled = batch.plan_qwen_batch(manuscript, 200, opts)
    assert len(plain) == 1 and len(spelled) > 1
    assert all(len(part) <= 200 for part in spelled)
    assert " ".join(spelled) == manuscript.replace("TTS", "T-T-S")


def test_qwen_pronunciation_preserves_nonprose_and_other_tokens():
    from chatterbox_studio.text_preparation import prepare_qwen_batch_pronunciation as prepare
    untouched = "TTS.json /TTS TTS/path x-TTS TTS-XL TTS2 tts `TTS` [TTS] <TTS> https://example.com/TTS tts@TTS.dev"
    assert prepare("Say (TTS), and TTS. " + untouched, "English", spell_tts=True) == (
        "Say (T-T-S), and T-T-S. " + untouched)
