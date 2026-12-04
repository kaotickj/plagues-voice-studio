from pathlib import Path
from unittest.mock import Mock

import pytest

from chatterbox_studio.batch_narration import make_batch_jobs, plan_batch
from chatterbox_studio.jobs import NarrationJob
from chatterbox_studio.narration_markup import parse_script


def template(text, **overrides):
    settings = dict(text=text, model="nano", device="rocm", language="en",
                    voice_path="", output_path="preview.wav",
                    rocm_python="/example/python", rocm_overlay="/example/overlay")
    return NarrationJob(**(settings | overrides))


def speech(parts):
    return " ".join(" ".join(step.text.split()) for part in parts
                    for step in parse_script(part) if step.kind == "speech")


def test_preserves_order_clock_native_cue_and_long_scope(tmp_path):
    text = "[rate:0.9][emphasis]" + " ".join(f"Line {i} begins at 3:25 PM." for i in range(48))
    text += " [sigh] Now relax.[pause:750ms] Ending here.[/emphasis][/rate]"
    job = template(text)
    parts = plan_batch(job, 400)
    assert len(parts) > 2 and all(len(part) <= 400 for part in parts)
    assert speech(parts) == speech([job.render_text])
    assert sum(p.count("[pause:750ms]") for p in parts) == 1
    assert all(step.rate == .9 and step.emphasis for part in parts
               for step in parse_script(part) if step.kind == "speech")
    jobs = make_batch_jobs(job, parts, tmp_path)
    assert len({j.job_id for j in jobs}) == len(parts)
    assert jobs[-1].output_path == str(tmp_path / f"part-{len(parts):03d}.wav")
    assert all(j.device == "rocm" and j.rocm_python == job.rocm_python for j in jobs)
    assert not list(tmp_path.iterdir())


def test_uses_paragraph_boundaries_and_keeps_short_input():
    paragraph = "This sentence is an ordinary narrated line. " * 4
    job = template(paragraph.rstrip() + "\n\n" + paragraph.rstrip())
    assert plan_batch(job, 230) == (paragraph.rstrip(), paragraph.rstrip())
    assert plan_batch(template("Short text."), 500) == ("Short text.",)


@pytest.mark.parametrize("device", ["cpu", "auto"])
def test_refuses_processors_that_could_use_cpu(device):
    with pytest.raises(ValueError, match="explicit GPU"):
        plan_batch(template("Test", device=device), 500)


def test_limits_and_invalid_input():
    with pytest.raises(ValueError, match="1,000"):
        plan_batch(template("Test"), 1001)
    with pytest.raises(ValueError, match="no safe split"):
        plan_batch(template("A " + "x" * 300 + " end."), 200)
    with pytest.raises(ValueError, match="Unclosed"):
        plan_batch(template("[emphasis] Test"), 500)
    with pytest.raises(ValueError, match="spoken text"):
        plan_batch(template("[pause:1s]"), 500)
    with pytest.raises(ValueError, match="manuscript characters"):
        plan_batch(template("x" * 250_001), 500)


def test_actual_menu_queues_only_the_reviewed_batch(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication
    from chatterbox_studio.app import MainWindow

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    host = MainWindow()
    host.device.setCurrentIndex(host.device.findData("cuda"))
    host.model.setCurrentIndex(host.model.findData("nano"))
    host.editor.setPlainText("Existing script stays here.")
    starter = Mock()
    monkeypatch.setattr(host, "_start_jobs", starter)
    spec = next(s for s in host.plugins.specs if s.plugin_id == "long-text-batch")
    dialog = host.plugins.open(spec)
    assert dialog is not None
    panel = dialog.panel
    panel.limit.setValue(220)
    panel.destination = tmp_path
    panel.source.setPlainText("Here's a line with words. " * 30)
    assert not panel.run.isEnabled()
    panel.preview()
    assert len(panel.review[1]) > 1 and panel.run.isEnabled()
    host.format.setCurrentIndex(host.format.findData("mp3"))
    panel.run.click()
    assert not host.queue and "changed" in panel.status.text()
    host.format.setCurrentIndex(host.format.findData("wav"))
    panel.preview()
    count = len(panel.review[1])
    panel.enqueue.click()
    assert len(host.queue) == count
    still_queued = list(host.queue)
    starter.assert_not_called()
    host.plugins.open(spec)
    panel.preview()
    panel.run.click()
    launched = starter.call_args.args[0]
    assert len(launched) == count and len(host.queue) == count * 2
    assert all(job not in still_queued for job in launched)
    assert all(Path(job.output_path).parent != Path(still_queued[0].output_path).parent for job in launched)
    assert host.editor.toPlainText() == "Existing script stays here."
    assert host.tabs.currentIndex() == 1
    host.close()
    app.processEvents()
