"""Long text review panel; actual rendering stays in the host's queue."""
from pathlib import Path
from chatterbox_studio.reference_transcripts import read_transcript, save_transcript
from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QComboBox, QFormLayout, QLineEdit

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
        intro = QLabel("Choose an engine and split a manuscript into reviewed narration parts.")
        intro.setWordWrap(True)
        body.addWidget(intro)
        self.engine = QComboBox()
        self.engine.setAccessibleName("Batch engine")
        self.engine.addItem("Chatterbox (Narration Studio settings)", "chatterbox")
        self.engine.addItem("Qwen3-TTS (Vulkan GPU)", "qwen3")
        body.addWidget(self.engine)
        self.qwen = QWidget(self)
        form = QFormLayout(self.qwen)
        self.qwen_model = QComboBox()
        for size in ("0.6B", "1.7B"):
            model = f"Qwen3-TTS-12Hz-{size}-Base"
            self.qwen_model.addItem(model, "Qwen/" + model)
        form.addRow("&Qwen model", self.qwen_model)
        self.qwen_language = QComboBox()
        self.qwen_language.addItems(("English", "Spanish", "French", "German", "Italian",
                                     "Chinese", "Japanese", "Korean", "Russian", "Portuguese"))
        form.addRow("&Language", self.qwen_language)
        self.spell_tts = QCheckBox("Spell out TTS as T-T-S in narration")
        self.spell_tts.setToolTip("English Qwen batches only. The manuscript and reference transcript stay unchanged.")
        self.spell_tts.toggled.connect(self.invalidate)
        self.qwen_language.currentTextChanged.connect(
            lambda language: self.spell_tts.setEnabled(language == "English"))
        form.addRow(self.spell_tts)
        self.saved_reference = QComboBox()
        self.saved_reference.setAccessibleName("Saved voice reference")
        self.saved_reference.addItem("Choose a saved voice…", "")
        self.saved_reference.activated.connect(self.choose_saved_reference)
        form.addRow("&Saved voice", self.saved_reference)
        self.reference = QLineEdit()
        self.reference.setPlaceholderText("Choose a saved voice above or browse for an audio file.")
        self.reference.setAccessibleName("Reference audio file")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.choose_reference)
        self.play_reference = QPushButton("Play Reference")
        self.play_reference.setEnabled(False)
        self.play_reference.clicked.connect(self.toggle_reference)
        audio_row = QHBoxLayout()
        for item in (self.reference, browse, self.play_reference):
            audio_row.addWidget(item)
        form.addRow("Reference audio", audio_row)
        self.reference_text = QPlainTextEdit()
        self.reference_text.setMaximumHeight(78)
        self.reference_text.setPlaceholderText("Type or paste the exact words heard in the reference clip.")
        ref_label = QLabel("Reference &transcript")
        ref_label.setBuddy(self.reference_text)
        form.addRow(ref_label, self.reference_text)
        save = QPushButton("Save Reference Transcript")
        save.setToolTip("Save or update the transcript for this exact audio. Saving a blank transcript removes it.")
        save.clicked.connect(self.save_reference_text)
        form.addRow(save)
        help_text = QLabel("Use a reference of at most 30 seconds. Qwen exports WAV using the configured Native Vulkan runtime.")
        help_text.setWordWrap(True)
        form.addRow(help_text)
        self.reference_player = QMediaPlayer(self)
        self.reference_output = QAudioOutput(self)
        self.reference_player.setAudioOutput(self.reference_output)
        self.reference_player.playbackStateChanged.connect(
            lambda state: self.play_reference.setText(
                "Stop Reference" if state == QMediaPlayer.PlaybackState.PlayingState else "Play Reference"))
        self.reference_player.errorOccurred.connect(
            lambda error, detail: self.status.setText("Reference playback failed: " + detail))
        self._reference_loaded = None
        self.reference.textChanged.connect(self.reference_changed)
        self.reference.editingFinished.connect(self.load_reference_text)
        for signal in (self.qwen_model.currentIndexChanged, self.qwen_language.currentIndexChanged,
                       self.reference_text.textChanged):
            signal.connect(self.invalidate)
        self.qwen.hide()
        body.addWidget(self.qwen)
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
        self.engine.currentIndexChanged.connect(self.engine_changed)
        self.invalidate()

    def engine_changed(self):
        enabled = self.engine.currentData() == "qwen3"
        self.qwen.setVisible(enabled)
        if enabled:
            self.refresh_saved_references()
        self.limit.setMaximum(1000 if enabled else 5000)
        if not enabled:
            self.reference_player.stop()
        self.invalidate()

    def refresh_saved_references(self):
        library = self.context.parent.voices
        self.saved_reference.clear()
        self.saved_reference.addItem("Choose a saved voice…", "")
        current = Path(self.reference.text().strip()).expanduser()
        match = 0
        for voice in library.list_voices():
            self.saved_reference.addItem(voice["name"], voice["id"])
            path = library.resolve(voice["id"])
            if path and current.is_file() and Path(path).resolve() == current.resolve():
                match = self.saved_reference.count() - 1
        self.saved_reference.setCurrentIndex(match)

    def choose_saved_reference(self, index):
        voice_id = self.saved_reference.itemData(index)
        if not voice_id:
            return
        path = self.context.parent.voices.resolve(voice_id)
        if not path or not Path(path).is_file():
            self.saved_reference.setCurrentIndex(0)
            self.status.setText("That saved voice is not available. Choose another voice or browse for a clip.")
            return
        if self.set_reference(path):
            self.saved_reference.setCurrentIndex(index)

    def set_reference(self, filename):
        path = Path(filename).expanduser()
        if not path.is_file() or path.suffix.lower() not in (".wav", ".mp3", ".flac", ".ogg"):
            self.status.setText("Choose an available WAV, MP3, FLAC, or OGG reference.")
            return False
        self.reference.setText(str(path.resolve()))
        self.reference.setCursorPosition(0)
        self.load_reference_text()
        return True

    def choose_reference(self):
        current = Path(self.reference.text().strip()).expanduser()
        start = str(current.parent) if current.is_file() else str(Path.home())
        filename, _ = QFileDialog.getOpenFileName(self, "Choose voice reference", start,
                                                  "Audio (*.wav *.mp3 *.flac *.ogg);;All files (*)")
        if filename and self.set_reference(filename):
            self.refresh_saved_references()

    def reference_changed(self):
        self.reference_player.stop()
        path = Path(self.reference.text().strip()).expanduser()
        valid = path.is_file()
        if not valid or path.resolve() != self._reference_loaded:
            self._reference_loaded = None
            self.reference_text.clear()
        self.saved_reference.setCurrentIndex(0)
        self.play_reference.setEnabled(valid)
        self.invalidate()

    def load_reference_text(self):
        path = Path(self.reference.text().strip()).expanduser()
        if not path.is_file():
            return
        path = path.resolve()
        if path == self._reference_loaded:
            return
        try:
            transcript = read_transcript(path)
        except (OSError, ValueError) as exc:
            self.reference_text.clear()
            self.status.setText(str(exc))
            return
        self._reference_loaded = path
        self.reference_text.setPlainText(transcript)

    def save_reference_text(self):
        try:
            value = self.reference_text.toPlainText()
            save_transcript(self.reference.text().strip(), value)
            self.status.setText("Reference transcript saved." if value.strip() else "Saved transcript cleared.")
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))

    def toggle_reference(self):
        if self.reference_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.reference_player.stop()
        else:
            path = Path(self.reference.text().strip()).expanduser()
            if not path.is_file():
                self.status.setText("Choose an existing reference audio file.")
                return
            self.reference_player.setSource(QUrl.fromLocalFile(str(path.resolve())))
            self.reference_player.setPosition(0)
            self.reference_player.play()

    def hideEvent(self, event):
        self.reference_player.stop()
        super().hideEvent(event)

    def make_plan(self):
        if self.engine.currentData() == "chatterbox":
            return self.context.plan_narration_batch(self.source.toPlainText(), self.limit.value())
        self.load_reference_text()
        return self.context.plan_narration_batch(self.source.toPlainText(), self.limit.value(),
            qwen={"model": self.qwen_model.currentData(), "language": self.qwen_language.currentText(),
                  "voice_path": self.reference.text().strip(), "ref_text": self.reference_text.toPlainText(),
                  "spell_tts": self.spell_tts.isEnabled() and self.spell_tts.isChecked()})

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
            self.review = self.make_plan()
        except (ValueError, OSError, RuntimeError) as exc:
            self.status.setText(str(exc))
            return
        template, parts = self.review
        self.parts.setPlainText("\n\n".join(f"Part {i:03d} · {len(part):,} characters\n{part}"
                            for i, part in enumerate(parts, 1)))
        output = (f"1 {template.format.upper()} file from {len(parts)} parts" if self.single.isChecked()
                  else f"{len(parts)} {template.format.upper()} file(s)")
        conditioning = ""
        if self.engine.currentData() == "qwen3":
            conditioning = (" Exact reference transcript supplied." if self.reference_text.toPlainText().strip()
                            else " No transcript supplied: using voice-only conditioning.")
        self.status.setText(f"{output} · {template.model} · "
                            f"{template.voice_id or 'built-in voice'} · {template.device.upper()}. "
                            "Your source text is unchanged." + conditioning)
        self.enqueue.setEnabled(True)
        self.run.setEnabled(True)

    def submit(self, run):
        if self.review is None:
            return
        try:
            current = self.make_plan()
            if current != self.review:
                self.invalidate()
                raise ValueError("Narration settings changed. Preview the parts again.")
            self.context.queue_narration_batch(current, self.destination, run,
                single=self.single.isChecked(), manuscript=self.source.toPlainText())
        except (ValueError, OSError, RuntimeError) as exc:
            self.status.setText(str(exc))
            return
        self.invalidate()
        self.status.setText("Batch sent to the Queue tab.")
        self.window().close()


def create_plugin(context):
    if context.plan_narration_batch is None or context.queue_narration_batch is None:
        raise ValueError("This plugin needs a Voice Studio build with narration batch support.")
    return BatchPanel(context)
