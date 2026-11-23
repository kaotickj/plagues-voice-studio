import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt6.QtWidgets import QApplication, QFileDialog, QWidget
from chatterbox_studio.plugin_manager import discover_plugins, load_factory

SOURCE=Path(__file__).resolve().parents[1]
SPECS,ERRORS=discover_plugins([SOURCE/'plugins'])
SPEC=next(x for x in SPECS if x.plugin_id=='captions')
FACTORY=load_factory(SPEC)
core=__import__(FACTORY.__module__+'.captions_core',fromlist=['Cue'])


class CoreTest(unittest.TestCase):
    def test_srt_uses_real_offsets_preserves_gap(self):
        u=[core.Cue(850,1850,'Café.'),core.Cue(2510,3400,'Proceed.')]
        text=core.srt_text(u,3500)
        self.assertIn('00:00:00,850 --> 00:00:01,850',text)
        self.assertIn('Café.'.encode(),text.encode('utf-8'))
        self.assertEqual(core.parse_review(text,3500),u)

    def test_verify_sidecar_exact_text_and_spontaneous_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); media=d/'final.wav'; sidecar=media.with_suffix('.json')
            media.write_bytes(b'final bytes'); digest=hashlib.sha256(media.read_bytes()).hexdigest()
            def write(**data):sidecar.write_text(json.dumps(data))
            write(output_sha256=digest,script='Original',spoken_text='What was actually spoken.')
            self.assertEqual(core.candidate_sidecar(media),sidecar)
            meta=core.inspect_sidecar(media,sidecar)
            self.assertEqual((meta['kind'],meta['text']),('typed','What was actually spoken.'))
            write(output_sha256=digest,transcript={'text':'Machine draft','origin':'source_microphone'})
            meta=core.inspect_sidecar(media,sidecar)
            self.assertEqual((meta['kind'],meta['transcript_origin']),('draft','source_microphone'))
            write(output_sha256=digest,source_audio={'file':'../private.wav','sha256':digest})
            with self.assertRaisesRegex(ValueError,'beside'):core.inspect_sidecar(media,sidecar)
            source=d/'source.wav';source.write_bytes(b'microphone recording')
            write(output_sha256=digest,source_audio={'file':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()})
            self.assertEqual(core.inspect_sidecar(media,sidecar)['source']['path'],str(source))
            write(spoken_text='Unverified script')
            with self.assertRaisesRegex(ValueError,'missing'):core.inspect_sidecar(media,sidecar)
            write(output_sha256=digest,spoken_text='Stale script')
            media.write_bytes(b'altered final bytes')
            with self.assertRaisesRegex(ValueError,'did not match'):core.inspect_sidecar(media,sidecar)

    def test_ctc_limits_are_not_timing_guesses(self):
        self.assertIn('two minutes',core.align_preflight('valid',122000,'en'))
        self.assertIn('English',core.align_preflight('valid',1000,'auto'))
        self.assertIn('spoken words',core.align_preflight('...',1000,'en'))

    def test_reject_invalid_srt_and_unsupported_media(self):
        u=[core.Cue(100,200,'One'),core.Cue(199,300,'Two')]
        with self.assertRaisesRegex(ValueError,'non-overlapping'):core.srt_text(u,400)
        with self.assertRaisesRegex(ValueError,'timestamp format'):core.parse_review('1\n00:00:001\nTest',400)
        with self.assertRaisesRegex(ValueError,'No timed speech'):core.srt_text([],400)
        with self.assertRaisesRegex(ValueError,'Choose a local'):core.paths_ready('https://example.com/y.m3u8',None,'x','y')

    def test_decode_refuses_timing_overlaps_and_past_end(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'whisper.json'
            f.write_text('{"transcription":[{"offsets":{"from":20,"to":100},"text":"First"},{"offsets":{"from":90,"to":130},"text":"Second"}]}')
            with self.assertRaisesRegex(ValueError,'non-overlapping'):core.decode_result(f,150)
            f.write_text('{"transcription":[{"offsets":{"from":20,"to":100},"text":"First"}]}')
            with self.assertRaisesRegex(ValueError,'within'):core.decode_result(f,50)


@unittest.skipUnless(os.name == 'posix', 'This GUI fixture uses POSIX executable shims.')
@unittest.skipUnless(shutil.which('ffmpeg'),'local FFmpeg required')
class NativeQtGuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def work(self,panel,budget=9):
        deadline=time.monotonic()+budget
        while panel.is_busy and time.monotonic()<deadline:
            self.app.processEvents();time.sleep(.015)
        if panel.is_busy:panel.cancel();raise AssertionError('caption job did not finish')
        self.app.processEvents()
    def fixture(self,d):
        recording=d/'speech.wav'
        with wave.open(str(recording),'wb') as f:
            f.setparams((1,2,16000,0,'NONE','not compressed'));f.writeframes(bytes(64000))
        exe=d/'whisper-fixture'
        model=d/'fixture.bin';model.write_bytes(b'not a real model')
        exe.write_text("""#!/usr/bin/python3
import json,re,sys
from pathlib import Path
prefix=sys.argv[sys.argv.index('-of')+1]
Path(prefix+'.json').write_text(json.dumps({'transcription':[{'offsets':{'from':600,'to':1400},'text':'the blue lantern'}]}))
""")
        exe.chmod(0o700)
        host=QWidget()
        panel=FACTORY(SimpleNamespace(parent=host,can_generate=lambda:'',data_dir=d,handoff=lambda _:False))
        panel.fast.setChecked(False)
        panel.engine.setText(str(exe));panel.model.setText(str(model));panel.media.setText(str(recording))
        align_fixture=d/'align-fake.py'
        align_fixture.write_text("""
import json,sys
from pathlib import Path
arg=lambda name:Path(sys.argv[sys.argv.index(name)+1])
script=arg('--script').read_text()
rows=[{'offsets':{'from':580,'to':1440},'text':script}]
result={'error':'Fixture found weak acoustic evidence.'} if script.startswith('Reject') else {'transcription':rows}
arg('--output').write_text(json.dumps(result))
""")
        helper_args=panel.helper_args
        panel.ctc_runtime=(Path(sys.executable),d,d,model)
        panel.helper_args=lambda stage,*args: ['-I','-B',str(align_fixture),*map(str,args)] if stage=='align' else helper_args(stage,*args)
        return host,panel,recording,exe

    def test_verified_typed_json_align_edit_export_and_stale_switch(self):
        self.assertEqual(ERRORS,[])
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            host,panel,recording,exe=self.fixture(d)
            original=hashlib.sha256(recording.read_bytes()).digest()
            sidecar=recording.with_suffix('.json')
            sidecar.write_text(json.dumps({'spoken_text':'The Ocean Lantern!','output_sha256':original.hex()}))
            # Typed input bypasses recognition entirely; fixture Whisper says a different word.
            panel.engine.setText(str(d/'missing-whisper'))
            self.assertTrue(panel.set_recording(recording,sidecar))
            panel.go.click();self.work(panel)
            self.assertIn('verified WAV JSON script',panel.status.text())
            self.assertIn('00:00:00,580 --> 00:00:01,440',panel.review.toPlainText())
            self.assertIn('The Ocean Lantern!',panel.review.toPlainText())
            edited=panel.review.toPlainText().replace('The Ocean Lantern!','The blue lantern.')
            panel.review.setPlainText(edited)
            exported=d/'review.srt'
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(exported),'')):
                panel.export.click()
            self.assertIn(b'The blue lantern.',exported.read_bytes())
            self.assertEqual(hashlib.sha256(recording.read_bytes()).digest(),original)
            sidecar.write_text(json.dumps({'spoken_text':'Stale','output_sha256':'0'*64}))
            panel.go.click();self.work(panel)
            self.assertIn('did not match',panel.status.text())
            self.assertIn('The blue lantern.',panel.review.toPlainText())
            panel.media.setText(str(d/'other.wav'))
            self.assertFalse(panel.export.isEnabled())
            self.assertFalse(panel.review.toPlainText())
            host.close()

    def test_video_decode_cancel_and_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            host,panel,recording,exe=self.fixture(d)
            video=d/'video.mp4'
            # An MP4 just carrying the same two-second recording, no video tools required.
            subprocess.run([shutil.which('ffmpeg'),'-nostdin','-v','error','-i',str(recording),str(video)],check=True)
            panel.media.setText(str(video))
            panel.go.click();self.work(panel)
            self.assertIn('Editable transcription draft',panel.status.text())
            self.assertIn('local forced alignment',panel.status.text())
            self.assertIn('the blue lantern',panel.review.toPlainText())
            panel.script.setPlainText('Reject unrelated title')
            panel.go.click();self.work(panel)
            self.assertIn('No supplied text was timed',panel.status.text())
            self.assertIn('the blue lantern',panel.review.toPlainText())
            panel.script.clear()
            exe.write_text('#!/bin/sh\nexec /usr/bin/sleep 40\n')
            panel.go.click()
            stop=time.monotonic()+4
            while panel.stage=='decode' and time.monotonic()<stop:
                self.app.processEvents();time.sleep(.015)
            self.assertEqual(panel.stage,'recognize_final')
            panel.stop.click();self.work(panel)
            self.assertIn('canceled',panel.status.text())
            self.assertIsNone(panel.work)
            self.assertIn('the blue lantern',panel.review.toPlainText())
            self.assertTrue(panel.export.isEnabled())
            host.close()

    def test_verified_spontaneous_source_transcript_stays_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            host,panel,recording,exe=self.fixture(d)
            sidecar=recording.with_suffix('.json')
            sidecar.write_text(json.dumps({'transcript':{'text':'Original microphone inferred words','origin':'source_microphone','inferred':True},
                                           'output_sha256':hashlib.sha256(recording.read_bytes()).hexdigest()}))
            panel.go.click();self.work(panel)
            self.assertIn('Editable transcription draft',panel.status.text())
            self.assertIn('original microphone transcript',panel.status.text())
            self.assertIn('inferred words',panel.review.toPlainText())
            host.close()

class ExplicitExportTest(unittest.TestCase):
    def helper(self):
        p=SOURCE/'plugins/captions/captions_export.py'
        spec=importlib.util.spec_from_file_location('voice_test_captions_export',p)
        helper=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        return helper

    def test_host_mic_draft_realigns_instead_of_becoming_authoritative(self):
        e=self.helper()
        with tempfile.TemporaryDirectory() as d:
            media=Path(d)/'fake.wav';media.write_bytes(b'fake media')
            cue=e.core.Cue(100,900,'Microphone draft.')
            with patch.object(e,'_decode',return_value=1000), patch.object(e,'_recognize',side_effect=AssertionError('must use supplied draft')), patch.object(e,'_align',return_value=[cue]) as align:
                result=e.build_captions(media,draft='Microphone draft.')
            self.assertTrue(result['draft'])
            self.assertEqual(result['text_origin'],'host_microphone_whisper_draft')
            self.assertEqual(result['timing'],'wav2vec2_ctc')
            self.assertEqual(align.call_args.args[1].name,'final.wav')
            target=e.save_new_srt(result,media)
            self.assertIn(b'Microphone draft.',target.read_bytes())
            with self.assertRaisesRegex(ValueError,'already exists'):
                e.save_new_srt(result,media)
            media.write_bytes(b'changed source')
            with self.assertRaisesRegex(ValueError,'changed'):
                e.save_new_srt(result,media,media.with_name('fresh.srt'))
            self.assertFalse(media.with_name('fresh.srt').exists())

    def test_weak_mic_draft_falls_back_to_final_audio_not_source_timing(self):
        e=self.helper()
        with tempfile.TemporaryDirectory() as d:
            media=Path(d)/'fake.wav';media.write_bytes(b'fake media')
            cue=e.core.Cue(120,800,'Recognized final audio.')
            with patch.object(e,'_decode',return_value=1000), patch.object(e,'_recognize',return_value=[cue]) as recognize, patch.object(e,'_align',side_effect=ValueError('weak fit')):
                result=e.build_captions(media,draft='Weak source draft.')
            self.assertEqual(recognize.call_args.args[0].name,'final.wav')
            self.assertEqual((result['text_origin'],result['timing'],result['draft']),('final_audio_whisper','whisper_estimate',True))
            self.assertEqual(result['cues'],[cue])

if __name__=='__main__':unittest.main()
