"""Browse and play ANY audio export, including files made by older versions."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import Qt, QThread, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QComboBox, QTreeWidget, QTreeWidgetItem, QFileDialog, QMessageBox,
    QPlainTextEdit, QSplitter, QTabWidget, QSpinBox)
from .pvs_library import old_export_directories, new_export_directory
from .export_metadata import read_export_script
from .voice_effects import AUDIO_FILTER, AUDIO_SUFFIXES, EFFECTS

SUPPORTED = AUDIO_SUFFIXES


class ExportBrowser(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.roots: list[Path] = []
        self.effect_thread = None
        self.effect_worker = None
        self.loaded_audio = None
        self._build()
        saved = host.settings.value('export_browser/roots', [])
        if isinstance(saved, str):
            saved = [saved]
        for folder in [new_export_directory(host.storage), *old_export_directories(), *saved]:
            self.add_root(Path(folder), refresh=False)
        self.refresh()

    def _build(self):
        layout = QVBoxLayout(self)
        description = QLabel("Play any narration in your exports, including recordings from older Plague's Voice Studio and Plagued Voice Studio versions. Older files are never moved or modified.")
        description.setWordWrap(True)
        layout.addWidget(description)
        tools = QHBoxLayout()
        self.folders = QComboBox()
        self.folders.currentIndexChanged.connect(self.refresh)
        tools.addWidget(self.folders, 1)
        add = QPushButton('Add folder...')
        add.clicked.connect(self._browse)
        tools.addWidget(add)
        self.load = QPushButton("Load audio…")
        self.load.clicked.connect(self._load_audio)
        tools.addWidget(self.load)
        refresh = QPushButton('Refresh')
        refresh.clicked.connect(self.refresh)
        tools.addWidget(refresh)
        layout.addLayout(tools)
        self.list = QTreeWidget()
        self.list.setHeaderLabels(['File', 'Modified', 'Location'])
        self.list.setRootIsDecorated(False)
        self.list.setAlternatingRowColors(True)
        self.list.setSortingEnabled(True)
        self.list.itemDoubleClicked.connect(lambda *_: self.play_selected())
        self.list.currentItemChanged.connect(lambda *_: self.preview_selected())
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.list)
        preview_panel = QWidget()
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(0, 4, 0, 0)
        preview_layout.addWidget(QLabel('Saved text (read-only, including speech tags)'))
        self.text_views = QTabWidget()
        self.script_preview = QPlainTextEdit()
        self.script_preview.setReadOnly(True)
        self.script_preview.setAccessibleName('Saved render input')
        self.script_preview.setPlaceholderText('Select an audio export to see its render input.')
        self.script_preview.setMinimumHeight(110)
        self.text_views.addTab(self.script_preview, 'Render input')
        self.original_preview = QPlainTextEdit()
        self.original_preview.setReadOnly(True)
        self.original_preview.setAccessibleName('Saved original manuscript')
        self.text_views.addTab(self.original_preview, 'Original manuscript')
        preview_layout.addWidget(self.text_views, 1)
        preview_footer = QHBoxLayout()
        self.preview_status = QLabel('Select a recording to view its saved text.')
        self.preview_status.setWordWrap(True)
        preview_footer.addWidget(self.preview_status, 1)
        self.copy_script = QPushButton('Copy render input')
        self.copy_script.setEnabled(False)
        self.copy_script.clicked.connect(self._copy_script)
        preview_footer.addWidget(self.copy_script)
        preview_layout.addLayout(preview_footer)
        split.addWidget(preview_panel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        layout.addWidget(split, 1)
        action = QHBoxLayout()
        self.play = QPushButton('Play selected')
        self.play.clicked.connect(self.play_selected)
        action.addWidget(self.play)
        stop = QPushButton('Stop')
        stop.clicked.connect(self.host.player.stop)
        action.addWidget(stop)
        if getattr(self.host, 'bethesda_tab', None) is not None:
            send = QPushButton('Use selected for Bethesda export')
            send.setObjectName('bethesda_export_handoff')
            send.clicked.connect(self.send_selected)
            action.addWidget(send)
        show = QPushButton('Open containing folder')
        show.clicked.connect(self.open_selected)
        action.addWidget(show)
        layout.addLayout(action)
        effects = QHBoxLayout()
        effects.addWidget(QLabel('Voice effect'))
        self.effect_choice = QComboBox()
        self.effect_choice.setAccessibleName('Voice effect')
        for key, label in EFFECTS.items():
            self.effect_choice.addItem(label, key)
        effects.addWidget(self.effect_choice)
        self.effect_strength = QSpinBox()
        self.effect_strength.setAccessibleName('Voice effect strength')
        self.effect_strength.setRange(5, 100)
        self.effect_strength.setValue(65)
        self.effect_strength.setSuffix('%')
        effects.addWidget(self.effect_strength)
        self.effect_button = QPushButton('Save effect copy')
        self.effect_button.setToolTip('Save a separate effect WAV. The original is unchanged.')
        self.effect_button.setEnabled(False)
        self.effect_button.clicked.connect(self._apply_effect)
        effects.addWidget(self.effect_button)
        self.effect_cancel = QPushButton('Cancel effect')
        self.effect_cancel.setEnabled(False)
        self.effect_cancel.clicked.connect(self._cancel_effect)
        effects.addWidget(self.effect_cancel)
        effects.addStretch()
        layout.addLayout(effects)
        self.effect_status = QLabel('Select or load audio to apply an effect.')
        self.effect_status.setWordWrap(True)
        layout.addWidget(self.effect_status)
        self.list.currentItemChanged.connect(self._refresh_effect_action)
        self.info = QLabel('')
        layout.addWidget(self.info)

    def add_root(self, path: Path, *, refresh=True):
        path = path.expanduser()
        if path not in self.roots:
            self.roots.append(path)
            self.folders.addItem(str(path), str(path))
        if refresh:
            self.folders.setCurrentIndex(self.roots.index(path))
            self.host.settings.setValue('export_browser/roots', [str(x) for x in self.roots])
            self.refresh()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, 'Choose a folder containing narration exports')
        if path:
            self.add_root(Path(path))

    def _load_audio(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Load audio for effects', '', AUDIO_FILTER)
        if filename and self.load_audio_path(filename):
            self.effect_choice.setFocus()

    def load_audio_path(self, path):
        path = Path(path).expanduser().absolute()
        if not path.is_file() or path.suffix.lower() not in SUPPORTED:
            return False
        self.loaded_audio = path
        if not self._select_list_path(path):
            try:
                self._append_audio(path)
            except OSError as exc:
                self.effect_status.setText(f'Could not load audio: {exc}')
                return False
            self._select_list_path(path)
        return True

    def _append_audio(self, path):
        modified = datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
        item = QTreeWidgetItem([path.name, modified, str(path.parent)])
        item.setData(0, Qt.ItemDataRole.UserRole, str(path))
        self.list.addTopLevelItem(item)

    def refresh(self):
        if not hasattr(self, 'list'):
            return
        self.list.clear()
        self._clear_preview()
        if self.loaded_audio and self.loaded_audio.is_file():
            try:
                self._append_audio(self.loaded_audio)
            except OSError:
                self.loaded_audio = None
        root_str = self.folders.currentData()
        if not root_str:
            return
        root = Path(root_str)
        if not root.is_dir():
            self.info.setText('This folder does not exist yet. Generate audio there or choose another directory.')
            return
        count = 0
        # Capped to avoid freezing Qt when a user chooses an entire drive.
        try:
            for path in root.rglob('*'):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED:
                    continue
                if path == self.loaded_audio:
                    continue
                self._append_audio(path)
                count += 1
                if count >= 3000:
                    break
        except OSError as exc:
            self.info.setText(f'Unable to scan export folder: {exc}')
            return
        self.info.setText(f'{count} playable files' + (' (first 3000 shown)' if count >= 3000 else ''))

    def _clear_preview(self):
        self.script_preview.clear()
        self.original_preview.clear()
        self.preview_status.setText('Select a recording to view its saved text.')
        self.copy_script.setEnabled(False)

    def preview_selected(self):
        audio = self.selected_path()
        if audio is None or not audio.is_file():
            self._clear_preview()
            return
        script, status = read_export_script(audio)
        original, _ = read_export_script(audio, original=True)
        self.script_preview.setPlainText(script if script is not None else '')
        self.original_preview.setPlainText(original if original is not None else '')
        self.preview_status.setText(status)
        self.copy_script.setEnabled(script is not None)

    def _copy_script(self):
        if self.copy_script.isEnabled():
            QApplication.clipboard().setText(self.script_preview.toPlainText())

    def selected_path(self) -> Path | None:
        item = self.list.currentItem()
        return Path(item.data(0, Qt.ItemDataRole.UserRole)) if item else None

    @property
    def is_busy(self):
        return self.effect_thread is not None

    def select_export(self, path):
        path = Path(path).expanduser()
        self.add_root(path.parent)
        return self._select_list_path(path)

    def _select_list_path(self, path):
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            if item.data(0, Qt.ItemDataRole.UserRole) == str(path):
                self.list.setCurrentItem(item)
                self.list.scrollToItem(item)
                return True
        return False

    def _refresh_effect_action(self, *_):
        path = self.selected_path()
        self.effect_button.setEnabled(not self.is_busy and path is not None
                                      and path.suffix.lower() in SUPPORTED and path.is_file())

    def _apply_effect(self):
        if not self.effect_button.isEnabled():
            return
        from .engine_lab import OptionalEngineWorker
        source = self.selected_path()
        request = (source, self.effect_choice.currentData(), self.effect_strength.value() / 100)
        if source == self.loaded_audio:
            request += (new_export_directory(self.host.storage),)
        self.effect_thread = QThread(self)
        self.effect_worker = OptionalEngineWorker(effect=request)
        self.effect_worker.moveToThread(self.effect_thread)
        self.effect_worker.effect_result.connect(self._effect_saved)
        self.effect_worker.failure.connect(self._effect_failed)
        self.effect_worker.message.connect(self.effect_status.setText)
        self.effect_thread.started.connect(self.effect_worker.run)
        self.effect_worker.finished.connect(self.effect_thread.quit)
        self.effect_worker.finished.connect(self.effect_worker.deleteLater)
        self.effect_thread.finished.connect(self._effect_finished)
        self.effect_thread.finished.connect(self.effect_thread.deleteLater)
        self.effect_status.setText('Rendering a separate WAV copy…')
        self.effect_cancel.setEnabled(True)
        self._refresh_effect_action()
        self.effect_thread.start()

    def _cancel_effect(self):
        if self.effect_worker is not None:
            self.effect_worker.cancel()
            self.effect_cancel.setEnabled(False)

    def _effect_saved(self, _effect, output, _elapsed):
        self.select_export(output)
        lab = getattr(self.host, 'engine_lab', None)
        if lab is not None:
            lab.remember_recording(output, 'Voice effect', EFFECTS[_effect], f'{_elapsed:.1f}s')
        self.effect_status.setText(f'Saved {Path(output).name}. The original is unchanged.')

    def _effect_failed(self, reason):
        self.effect_status.setText(f'Could not save an effect copy: {reason}')

    def _effect_finished(self):
        self.effect_worker = None
        self.effect_thread = None
        self.effect_cancel.setEnabled(False)
        self._refresh_effect_action()

    def play_selected(self):
        file = self.selected_path()
        if file and file.is_file():
            self.host._play_file(str(file))
        else:
            QMessageBox.information(self, 'Select an export', 'Choose a recording from the list first.')

    def send_selected(self):
        tab = getattr(self.host, 'bethesda_tab', None)
        if tab is None:
            return
        file = self.selected_path()
        if file and file.is_file():
            tab.audio.setText(str(file))
            self.host.tabs.setCurrentWidget(tab)
        else:
            QMessageBox.information(self, 'Select an export', 'Choose a recording first.')

    def open_selected(self):
        file = self.selected_path()
        if file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(file.parent)))
