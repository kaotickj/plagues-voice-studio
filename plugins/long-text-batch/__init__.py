"""Long text review panel; actual rendering stays in the host's queue."""
from pathlib import Path

from PyQt6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit,
                             QPushButton, QSpinBox, QVBoxLayout, QWidget)

_MAX_BYTES = 1_000_000


class BatchPanel(QWidget):
    is_busy = False  # The host owns and cancels rendering, not this panel.

    def __init__(self, context):
        super().__init__(context.parent)
        self.context = context
        self.review = None
        self.destination = None
        body = QVBoxLayout(self)
        intro = QLabel("Split a manuscript into numbered audio files using the current "
                       "Chatterbox voice, model and GPU settings in Narration Studio.")
        intro.setWordWrap(True)
        body.addWidget(intro)
        sources = QHBoxLayout()
        load = QPushButton("Open text file…")
        load.clicked.connect(self.load_file)
        copy = QPushButton("Use Narration Studio text")
        copy.clicked.connect(lambda: self.source.setPlainText(context.parent.editor.toPlainText()))
        sources.addWidget(load)
        sources.addWidget(copy)
        body.addLayout(sources)
        self.source = QPlainTextEdit()
        self.source.setAccessibleName("Manuscript to split")
        self.source.setPlaceholderText("Paste a manuscript here or open a UTF-8 text file.")
        self.source.textChanged.connect(self.invalidate)
        body.addWidget(self.source, 2)
        controls = QHBoxLayout()
        label = QLabel("Maximum characters per export part (not per model prompt)")
        self.limit = QSpinBox()
        self.limit.setRange(200, 5000)
        self.limit.setSingleStep(100)
        self.limit.setValue(1000)
        self.limit.valueChanged.connect(self.invalidate)
        label.setBuddy(self.limit)
        self.limit.setAccessibleName("Maximum characters per export part")
        controls.addWidget(label)
        controls.addWidget(self.limit)
        preview = QPushButton("Preview parts")
        preview.clicked.connect(self.preview)
        controls.addWidget(preview)
        body.addLayout(controls)
        self.parts = QPlainTextEdit()
        self.parts.setReadOnly(True)
        self.parts.setAccessibleName("Numbered parts preview")
        body.addWidget(self.parts, 1)
        self.single = QCheckBox("Single audio file")
        self.single.setToolTip("Join finished parts into one recording. If the batch is interrupted, finished WAV parts are kept.")
        self.single.toggled.connect(self.invalidate)
        body.addWidget(self.single)
        self.status = QLabel()
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        actions = QHBoxLayout()
        self.folder = QPushButton("Save to: Voice Studio exports")
        self.folder.clicked.connect(self.choose_folder)
        self.enqueue = QPushButton("Add to queue")
        self.enqueue.clicked.connect(lambda: self.submit(False))
        self.run = QPushButton("Generate this batch")
        self.run.clicked.connect(lambda: self.submit(True))
        for button in (self.folder, self.enqueue, self.run):
            actions.addWidget(button)
        body.addLayout(actions)
        self.invalidate()

    def cancel(self):
        pass  # The regular Queue tab provides Cancel after handoff.

    def invalidate(self, *_):
        self.review = None
        self.parts.clear()
        self.status.setText("Preview before generating. Results go to a new folder for each batch.")
        self.enqueue.setEnabled(False)
        self.run.setEnabled(False)

    def load_file(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Open manuscript", "", "Text files (*.txt *.md);;All files (*)")
        if filename:
            try:
                with Path(filename).open("rb") as script:
                    data = script.read(_MAX_BYTES + 1)
                if len(data) > _MAX_BYTES:
                    raise ValueError("The file is over 1 MB. Open a shorter manuscript.")
                self.source.setPlainText(data.decode("utf-8-sig"))
            except (ValueError, OSError) as exc:
                self.status.setText(str(exc))

    def choose_folder(self):
        filename = QFileDialog.getExistingDirectory(self, "Choose parent folder for batch exports",
                                                     str(self.destination or Path.home()))
        if filename:
            self.destination = Path(filename).resolve()
            self.folder.setText("Save to: " + (self.destination.name or str(self.destination)))
            self.folder.setToolTip(str(self.destination))

    def preview(self):
        self.invalidate()
        try:
            self.review = self.context.plan_narration_batch(self.source.toPlainText(), self.limit.value())
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        template, parts = self.review
        self.parts.setPlainText("\n\n".join(f"Part {i:03d} · {len(part):,} characters\n{part}"
                            for i, part in enumerate(parts, 1)))
        output = (f"1 {template.format.upper()} file from {len(parts)} parts" if self.single.isChecked()
                  else f"{len(parts)} {template.format.upper()} file(s)")
        self.status.setText(f"{output} · {template.model} · "
                            f"{template.voice_id or 'built-in voice'} · {template.device.upper()}. "
                            "Your source text is unchanged.")
        self.enqueue.setEnabled(True)
        self.run.setEnabled(True)

    def submit(self, run):
        if self.review is None:
            return
        try:
            current = self.context.plan_narration_batch(self.source.toPlainText(), self.limit.value())
            if current != self.review:
                self.invalidate()
                raise ValueError("Narration settings changed. Preview the parts again.")
            self.context.queue_narration_batch(current, self.destination, run,
                single=self.single.isChecked(), manuscript=self.source.toPlainText())
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self.invalidate()
        self.status.setText("Batch sent to the Queue tab.")
        self.window().close()


def create_plugin(context):
    if context.plan_narration_batch is None or context.queue_narration_batch is None:
        raise ValueError("This plugin needs a Voice Studio build with narration batch support.")
    return BatchPanel(context)
