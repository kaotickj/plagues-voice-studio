"""Voice Studio API-1 Captions plugin. Runs only explicitly chosen local files."""
from __future__ import annotations
import json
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
        self.cohere_runtime=core.cohere_runtime()
        self.ctc_runtime=core.ctc_runtime()
        self.explicit_sidecar=None
        self.use_sidecar=QCheckBox('Use matching WAV JSON')
        self.use_sidecar.setChecked(True)
        self.pick_sidecar=QPushButton('Choose WAV JSON…')
        self.pick_sidecar.clicked.connect(self.choose_sidecar)
        rows.addRow(self.use_sidecar,self.pick_sidecar)
        self.fast=QCheckBox('Use installed Fast English (CPU)')
        self.fast.setChecked(self.fast_runtime is not None)
        self.fast.setEnabled(self.fast_runtime is not None)
        self.fast.toggled.connect(self.refresh)
        self.cohere=QCheckBox('Use installed Cohere Transcribe (GPU)')
        self.cohere.setEnabled(self.cohere_runtime is not None)
        self.cohere.toggled.connect(self.refresh)
        self.language.currentIndexChanged.connect(self.refresh)
        self.language.setAccessibleName('Recording language')
        rows.addRow('Language',self.language)
        if self.fast_runtime is not None:rows.addRow('',self.fast)
        if self.cohere_runtime is not None:rows.addRow('',self.cohere)
        group.addLayout(rows)
        self.script=QPlainTextEdit()
        self.script.setAccessibleName('Optional supplied spoken script')
        self.script.setPlaceholderText('Optional: paste the exact spoken script in place of WAV JSON. Timings are measured against the recording.')
        self.script.setMaximumHeight(100)
        script_label=QLabel('Optional supplied script');script_label.setBuddy(self.script)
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
        for widget in [*self.inputs[:2],self.script,self.language,self.use_sidecar,self.pick_sidecar]:widget.setEnabled(not self.is_busy)
        self.fast.setEnabled(not self.is_busy and fast_available and not self.uses_cohere())
        self.cohere.setEnabled(not self.is_busy and self.cohere_runtime is not None and self.language.currentData()=='en')
        for widget in self.inputs[2:]:widget.setEnabled(not self.is_busy and not self.uses_fast() and not self.uses_cohere())

    def uses_fast(self):
        return self.fast_runtime is not None and self.fast.isChecked() and self.language.currentData()=='en' and not self.uses_cohere()

    def uses_cohere(self):
        return self.cohere_runtime is not None and self.cohere.isChecked() and self.language.currentData()=='en'

    def source_changed(self):
        self.duration=None
        self.explicit_sidecar=None
        self.script.clear()
        self.review.clear();self.refresh()

    def choose_sidecar(self):
        file,_=QFileDialog.getOpenFileName(self,'Choose matching WAV JSON',self.media.text(),'Voice Studio JSON (*.json)')
        if file:
            self.explicit_sidecar=Path(file)
            self.use_sidecar.setChecked(True)
            self.status.setText('WAV JSON selected. Its final WAV checksum will be verified.')

    def set_recording(self,media,sidecar=None):
        # Optional host handoff; never starts processing automatically.
        if self.is_busy:return False
        self.media.setText(str(media))
        self.explicit_sidecar=Path(sidecar) if sidecar else None
        self.use_sidecar.setChecked(True)
        self.script.clear()
        return True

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
        if self.context.can_generate():
            self.status.setText('Finish other Voice Studio operations before generating captions.');return
        try:
            self.ffmpeg=shutil.which('ffmpeg')
            self.final_media=core.media_ready(self.media.text().strip(),self.ffmpeg)
            self.final_id=core.file_identity(self.final_media)
            self.script_snapshot=self.script.toPlainText().strip()
            if len(self.script_snapshot)>core.MAX_TEXT:raise ValueError('The supplied script is too long.')
            self.kind='typed' if self.script_snapshot else 'none'
            self.origin='pasted script' if self.script_snapshot else ''
            self.source_audio=None
            self.final_guess=None
            self.fallback_reason=''
            self.lang=self.language.currentData()
            self.job_fast=self.uses_fast()
            self.job_cohere=self.uses_cohere()
            self.work=tempfile.TemporaryDirectory(prefix='pvs-captions-')
            self.root=Path(self.work.name)
            self.audio=self.root/'final.wav'
            self.cancelled=False
            sidecar=None
            if not self.script_snapshot and self.use_sidecar.isChecked():
                sidecar=self.explicit_sidecar or core.candidate_sidecar(self.final_media)
            if sidecar is not None:
                python=shutil.which('python3')
                if not python:raise ValueError('A local Python executable is required to verify WAV JSON.')
                self.stage='sidecar';self.refresh()
                self.status.setText('Verifying the JSON belongs to this WAV…')
                self.run_process(python,self.helper_args('sidecar','--media',self.final_media,
                                 '--sidecar',sidecar.resolve(),'--output',self.root/'verified.json'),90_000)
            else:
                self.decode_final()
        except (OSError,ValueError) as exc:self.done(str(exc))

    def helper_args(self,stage,*args):
        helper=Path(__file__).resolve().with_name('captions_alignment.py')
        return ['-I','-B',str(helper),stage,*map(str,args)]

    def decode_final(self):
        self.stage='decode';self.refresh()
        self.status.setText('Decoding the final recording…')
        self.run_process(self.ffmpeg,core.ffmpeg_args(self.final_media,self.audio),180_000)

    def recognize(self,source=False):
        self.stage='recognize_source' if source else 'recognize_final'
        location='original capture' if source else 'final recording'
        self.status.setText('Transcribing '+location+(' with Cohere on GPU…' if self.job_cohere else
                            ' with Fast English on CPU…' if self.job_fast else ' with local Whisper…'))
        audio=self.root/'capture.wav' if source else self.audio
        self.prefix=self.root/('source-asr' if source else 'final-asr')
        if self.job_cohere:
            python=shutil.which('python3')
            if not python:raise ValueError('A local Python executable is required for Cohere captions.')
            worker=Path(__file__).resolve().with_name('captions_cohere_worker.py')
            handy,_=self.cohere_runtime
            self.run_process(python,['-I','-B',str(worker),'--handy',str(handy),
                                     '--audio',str(audio),'--output',str(self.prefix.with_suffix('.json'))],3_600_000)
        elif self.job_fast:
            python,site,model=self.fast_runtime
            worker=Path(__file__).resolve().with_name('captions_worker.py')
            self.run_process(str(python),['-I','-B',str(worker),'--site',str(site),'--model',str(model),
                             '--audio',str(audio),'--output',str(self.prefix.with_suffix('.json'))],3_600_000)
        else:
            _,exe,weights=core.paths_ready(self.final_media,self.ffmpeg,self.engine.text().strip(),self.model.text().strip())
            self.run_process(str(exe),core.whisper_args(weights,audio,self.prefix,self.lang),3_600_000)

    def align(self,text,kind,origin):
        error=core.align_preflight(text,self.decoded_duration,self.lang)
        if not self.ctc_runtime and not error:error='The local Broadcast Station forced aligner is not available.'
        if error:
            self.align_failed(kind,error)
            return
        self.align_kind,self.align_origin=kind,origin
        self.align_output=self.root/(kind+'-ctc.json')
        script=self.root/(kind+'-reference.txt')
        with script.open('x',encoding='utf-8') as f:f.write(text)
        python,site,src,model=self.ctc_runtime
        self.stage='align'
        self.status.setText('Aligning '+origin+' to the final WAV on CPU…')
        self.run_process(str(python),self.helper_args('align','--audio',self.audio,'--script',script,
                         '--site',site,'--src',src,'--model',model,'--output',self.align_output),180_000)

    def align_failed(self,kind,message):
        if kind=='typed':
            self.done(message+' No supplied text was timed; existing review was kept.')
        elif kind in ('capture','sidecar_draft'):
            self.fallback_reason=message
            self.recognize()
        else:
            if self.job_cohere:
                self.done('Cohere recognized words, but local forced alignment failed; no timed captions were produced. '+message)
            else:
                self.publish(self.final_guess,'Editable draft from final-audio Whisper. Forced alignment was not used: '+message+(' '+self.fallback_reason if self.fallback_reason else ''))

    def publish(self,cues,message):
        formatted=core.srt_text(cues,self.decoded_duration)
        self.duration=self.decoded_duration
        self.review.setPlainText(formatted)
        self.done(message+' Review wording and timing before publishing.')

    def error(self,error):
        if error==QProcess.ProcessError.FailedToStart and self.is_busy:
            self.done('Could not start the locally installed caption tool. Verify its path.')

    def finish(self,code,exit_status):
        if not self.is_busy:return
        if self.cancelled:self.done(self.cancelled);return
        try:
            if code!=0 or exit_status!=QProcess.ExitStatus.NormalExit:
                if self.stage=='align':
                    self.align_failed(self.align_kind,'Local forced alignment failed.')
                elif self.stage in ('decode_source','recognize_source'):
                    self.fallback_reason='Original capture could not be transcribed.'
                    self.recognize()
                else:
                    self.done({'decode':'Audio could not be decoded.','sidecar':'Could not verify the matching WAV JSON.'}.get(
                                 self.stage,'Local Cohere could not transcribe this recording.' if self.job_cohere else 'Local Whisper could not transcribe this recording.'))
                return
            if self.stage=='sidecar':
                meta=json.loads((self.root/'verified.json').read_text(encoding='utf-8'))
                if meta.get('error'):raise ValueError(meta['error'])
                if tuple(meta['identity'])!=self.final_id:
                    raise ValueError('The final WAV changed after selection. Choose it again.')
                self.script_snapshot=meta['text']
                self.kind=meta['kind']
                self.origin='verified WAV JSON script'
                self.source_audio=meta['source']
                self.transcript_origin='original microphone transcript from verified WAV JSON' if meta['transcript_origin']=='source_microphone' else 'verified WAV JSON machine transcript'
                self.decode_final()
                return
            if self.stage=='decode':
                if core.file_identity(self.final_media)!=self.final_id:
                    raise ValueError('The final recording changed while it was being read. Choose it again.')
                self.decoded_duration=core.audio_duration(self.audio)
                if self.kind=='typed':
                    self.align(self.script_snapshot,'typed',self.origin)
                elif self.kind=='draft':
                    self.align(self.script_snapshot,'sidecar_draft',self.transcript_origin)
                elif self.source_audio:
                    capture=Path(self.source_audio['path'])
                    if core.file_identity(capture)!=tuple(self.source_audio['identity']):
                        raise ValueError('The original audio capture changed after verification.')
                    self.stage='decode_source'
                    self.status.setText('Decoding verified original speech…')
                    self.run_process(self.ffmpeg,core.ffmpeg_args(capture,self.root/'capture.wav'),180_000)
                else:self.recognize()
                return
            if self.stage=='decode_source':
                if core.file_identity(self.source_audio['path'])!=tuple(self.source_audio['identity']):
                    raise ValueError('The original audio capture changed while being read.')
                self.capture_duration=core.audio_duration(self.root/'capture.wav')
                self.recognize(True)
                return
            if self.stage=='align':
                report=json.loads(self.align_output.read_text(encoding='utf-8'))
                if report.get('error'):
                    self.align_failed(self.align_kind,report['error'])
                    return
                cues=core.decode_result(self.align_output,self.decoded_duration)
                draft='' if self.align_kind=='typed' else 'Editable transcription draft. '
                extra=(' '+self.fallback_reason) if self.fallback_reason else ''
                self.publish(cues,draft+'Aligned '+self.align_origin+' to the final WAV with local forced alignment.'+extra)
                return
            is_source=self.stage=='recognize_source'
            try:
                cues=core.decode_result(self.prefix.with_suffix('.json'),self.capture_duration if is_source else self.decoded_duration)
            except ValueError:
                if not is_source:raise
                self.fallback_reason='No usable speech was recognized in the original capture.'
                self.recognize()
                return
            if not is_source:self.final_guess=cues
            name='Cohere' if self.job_cohere else 'Whisper'
            self.align(' '.join(c.text for c in cues),'capture' if is_source else 'recognition',
                       'original-capture '+name+' draft' if is_source else 'final-audio '+name+' draft')
        except (OSError,ValueError,EOFError,KeyError) as exc:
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
