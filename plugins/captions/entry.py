"""Voice Studio API-1 Captions plugin. Runs only explicitly chosen local files."""
from __future__ import annotations
from pathlib import Path
import shutil
import sys
import tempfile
from PyQt6.QtCore import QIODevice, QProcess, QProcessEnvironment, QSaveFile, QTimer
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)
from . import captions_core as core


class Captions(QWidget):
    def __init__(self, context):
        super().__init__(context.parent)
        self.context=context
        self.duration=None
        self.work=None
        self.stage=''
        self.cancelled=False
        self.process=QProcess(self)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.error)
        self.process.readyReadStandardOutput.connect(lambda:self.process.readAllStandardOutput())
        self.process.readyReadStandardError.connect(lambda:self.process.readAllStandardError())
        self.timeout=QTimer(self);self.timeout.setSingleShot(True);self.timeout.timeout.connect(self.expire)
        exe,model=core.runtime_defaults()
        group=QVBoxLayout(self)
        heading=QLabel('Create timed captions from a local recording. Nothing is uploaded.')
        heading.setWordWrap(True);group.addWidget(heading)
        rows=QFormLayout()
        self.media=self.row(rows,'Recording','Choose media','Recordings (*.wav *.mp3 *.flac *.m4a *.aac *.ogg *.opus *.mp4 *.mov *.mkv *.webm)')
        self.engine=self.row(rows,'Local Whisper executable','Browse','All files (*)',exe)
        self.model=self.row(rows,'Local Whisper model','Browse','Whisper models (*.bin *.gguf)',model)
        self.language=QComboBox()
        self.language.addItem('English','en');self.language.addItem('Auto-detect (multilingual model)','auto')
        self.fast_runtime=core.fast_runtime()
        self.fast=QCheckBox('Use installed Fast English (CPU)')
        self.fast.setChecked(self.fast_runtime is not None)
        self.fast.setEnabled(self.fast_runtime is not None)
        self.fast.toggled.connect(self.refresh)
        self.language.currentIndexChanged.connect(self.refresh)
        self.language.setAccessibleName('Recording language')
        rows.addRow('Language',self.language)
        if self.fast_runtime is not None:rows.addRow('',self.fast)
        group.addLayout(rows)
        self.script=QPlainTextEdit()
        self.script.setAccessibleName('Optional exact-match script')
        self.script.setPlaceholderText('Optional: paste the spoken script; wording is used only if every recognized word matches in order.')
        self.script.setMaximumHeight(100)
        script_label=QLabel('Optional matching script');script_label.setBuddy(self.script)
        group.addWidget(script_label);group.addWidget(self.script)
        buttons=QHBoxLayout()
        self.go=QPushButton('Generate captions');self.go.clicked.connect(self.start);buttons.addWidget(self.go)
        self.stop=QPushButton('Cancel');self.stop.setEnabled(False);self.stop.clicked.connect(self.cancel);buttons.addWidget(self.stop)
        self.export=QPushButton('Export SRT');self.export.setEnabled(False);self.export.clicked.connect(self.save);buttons.addWidget(self.export)
        buttons.addStretch();group.addLayout(buttons)
        self.status=QLabel('Choose a recording. The reviewed SRT is editable before export.')
        self.status.setAccessibleName('Captions status')
        self.status.setWordWrap(True);group.addWidget(self.status)
        self.review=QPlainTextEdit()
        self.review.setAccessibleName('Caption text and timestamps, editable SRT')
        self.review.setPlaceholderText('Numbered cues with start/end timestamps and caption text appear here.')
        label=QLabel('Review and edit captions');label.setBuddy(self.review)
        group.addWidget(label);group.addWidget(self.review,1)
        self.media.textChanged.connect(self.source_changed)
        self.review.textChanged.connect(self.refresh)
        self.refresh()

    def row(self,layout,label,action,file_filter,initial=''):
        container=QWidget()
        r=QHBoxLayout(container);r.setContentsMargins(0,0,0,0)
        entry=QLineEdit(initial);entry.setAccessibleName(label)
        btn=QPushButton(action);btn.setAccessibleName(label+': '+action)
        def pick():
            path,_=QFileDialog.getOpenFileName(self,label,entry.text(),file_filter)
            if path:entry.setText(path)
        btn.clicked.connect(pick);r.addWidget(entry,1);r.addWidget(btn)
        lab=QLabel(label);lab.setBuddy(entry);layout.addRow(lab,container)
        if not hasattr(self,'inputs'):self.inputs=[]
        self.inputs.extend((entry,btn))
        return entry

    @property
    def is_busy(self):return bool(self.stage)

    def refresh(self):
        self.go.setEnabled(not self.is_busy)
        self.stop.setEnabled(self.is_busy)
        self.review.setReadOnly(self.is_busy)
        self.export.setEnabled(not self.is_busy and self.duration is not None and bool(self.review.document().characterCount()>1))
        fast_available=self.fast_runtime is not None and self.language.currentData()=='en'
        for widget in [*self.inputs[:2],self.script,self.language]:widget.setEnabled(not self.is_busy)
        self.fast.setEnabled(not self.is_busy and fast_available)
        for widget in self.inputs[2:]:widget.setEnabled(not self.is_busy and not self.uses_fast())

    def uses_fast(self):
        return self.fast_runtime is not None and self.fast.isChecked() and self.language.currentData()=='en'

    def source_changed(self):
        self.duration=None
        self.review.clear();self.refresh()

    def run_process(self,program,args,budget):
        env=QProcessEnvironment.systemEnvironment()
        # The frozen host prepends its own .so directory; external binaries use
        # their normal environment and any installed Whisper launcher's own libs.
        for name in ('LD_LIBRARY_PATH','DYLD_LIBRARY_PATH'):
            saved=env.value(name+'_ORIG')
            if saved:env.insert(name,saved)
            elif getattr(sys,'frozen',False):env.remove(name)
        env.insert('HF_HUB_OFFLINE','1');env.insert('TRANSFORMERS_OFFLINE','1')
        self.process.setProcessEnvironment(env)
        self.process.setWorkingDirectory(self.work.name)
        self.timeout.start(budget)
        self.process.start(program,args)

    def start(self):
        if self.is_busy:return
        unavailable=self.context.can_generate()
        if unavailable:
            self.status.setText('Finish other Voice Studio operations before generating captions.');return
        try:
            ffmpeg=shutil.which('ffmpeg')
            self.job_fast=self.uses_fast()
            media,self.whisper,self.weights=core.paths_ready(self.media.text().strip(),ffmpeg,self.engine.text().strip(),self.model.text().strip(),self.job_fast)
            self.script_snapshot=self.script.toPlainText()
            if len(self.script_snapshot)>core.MAX_TEXT:raise ValueError('The matching script is too long.')
            self.lang=self.language.currentData()
            self.work=tempfile.TemporaryDirectory(prefix='pvs-captions-')
            root=Path(self.work.name)
            self.audio=root/'staged.wav';self.prefix=root/'whisper'
            # Keep an existing reviewed draft intact if re-generation fails.
            self.cancelled=False;self.stage='decode';self.refresh()
            self.status.setText('Decoding the first audio track…')
            self.run_process(ffmpeg,core.ffmpeg_args(media,self.audio),180_000)
        except (OSError,ValueError) as exc:self.done(str(exc))

    def error(self,error):
        if error==QProcess.ProcessError.FailedToStart and self.is_busy:
            self.done('Could not start the locally installed caption tool. Verify its path.')

    def finish(self,code,exit_status):
        if not self.is_busy:return
        if self.cancelled:self.done(self.cancelled);return
        if code!=0 or exit_status!=QProcess.ExitStatus.NormalExit:
            self.done('Audio could not be decoded.' if self.stage=='decode' else 'Local Whisper could not transcribe this recording. Check the selected model and executable.')
            return
        try:
            if self.stage=='decode':
                self.decoded_duration=core.audio_duration(self.audio)
                self.stage='recognize'
                self.status.setText('Transcribing locally on CPU. You can cancel while it runs.')
                if self.job_fast:
                    python,site,model=self.fast_runtime
                    worker=Path(__file__).resolve().with_name('captions_worker.py')
                    self.run_process(str(python),['-I','-B',str(worker),'--site',str(site),'--model',str(model),
                                     '--audio',str(self.audio),'--output',str(self.prefix.with_suffix('.json'))],3_600_000)
                else:self.run_process(str(self.whisper),core.whisper_args(self.weights,self.audio,self.prefix,self.lang),3_600_000)
                return
            cues=core.decode_result(self.prefix.with_suffix('.json'),self.decoded_duration)
            note='Whisper timing estimates. Review the wording and playback before you publish.'
            if self.script_snapshot.strip():
                matched=core.match_script(cues,self.script_snapshot)
                if matched is None:
                    note='The script did not match every recognized word. Kept the editable transcript and its Whisper timings; no script timings were invented.'
                else:
                    cues=matched
                    note='Script words matched in order. Used script wording at the original Whisper cue times. Review before publishing.'
            formatted=core.srt_text(cues,self.decoded_duration)
            self.duration=self.decoded_duration;self.review.setPlainText(formatted)
            self.done(note)
        except (OSError,ValueError,EOFError) as exc:
            self.done(str(exc) if isinstance(exc,ValueError) else 'Could not read the temporary audio or timing results. Nothing was exported.')

    def done(self,message):
        self.timeout.stop();self.stage=''
        if self.work is not None:
            work,self.work=self.work,None
            try:work.cleanup()
            except OSError:message+=' A locked temporary file could not be removed.'
        self.status.setText(message);self.refresh()

    def cancel(self):
        if self.is_busy:
            self.cancelled='Caption generation canceled. The original was not changed.'
            self.status.setText('Canceling caption generation…')
            self.process.kill()

    def expire(self):
        if self.is_busy:
            self.cancelled='The local process exceeded its time limit. No new file was exported.'
            self.process.kill()

    def save(self):
        if self.is_busy or self.duration is None:return
        try:
            output=core.srt_text(core.parse_review(self.review.toPlainText(),self.duration),self.duration)
        except ValueError as exc:self.status.setText(str(exc));return
        suggestion=str(Path(self.media.text()).with_suffix('.srt'))
        path,_=QFileDialog.getSaveFileName(self,'Export reviewed SRT',suggestion,'SubRip captions (*.srt)')
        if not path:return
        if Path(path).suffix.lower()!='.srt':
            self.status.setText('Use a .srt extension when saving captions.');return
        out=QSaveFile(path)
        out.setDirectWriteFallback(False)
        if not out.open(QIODevice.OpenModeFlag.WriteOnly):
            self.status.setText('Could not open the selected export destination.');return
        raw=output.encode('utf-8')
        if out.write(raw)!=len(raw):
            out.cancelWriting();self.status.setText('Could not write the caption file.');return
        if out.commit():self.status.setText('Saved the reviewed UTF-8 SRT. Nothing was uploaded.')
        else:self.status.setText('Could not finish saving the caption file.')


def create_plugin(context):
    return Captions(context)
