import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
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

    def test_exact_script_preserves_cues_and_rejects_omitted_words(self):
        u=[core.Cue(80,880,'the bell rings'),core.Cue(1200,2000,'do not open it')]
        expected=[core.Cue(80,880,'The bell rings.'),core.Cue(1200,2000,'Do not open it!')]
        self.assertEqual(core.match_script(u,' The bell rings.\n Do not open it! '),expected)
        self.assertIsNone(core.match_script(u,'The bell rings. Do not open!'))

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
        return host,panel,recording,exe

    def test_plugin_import_match_edit_export_and_stale_switch(self):
        self.assertEqual(ERRORS,[])
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            host,panel,recording,exe=self.fixture(d)
            original=hashlib.sha256(recording.read_bytes()).digest()
            panel.script.setPlainText('The Blue Lantern!')
            panel.go.click();self.work(panel)
            self.assertIn('Script words matched',panel.status.text())
            self.assertIn('00:00:00,600 --> 00:00:01,400',panel.review.toPlainText())
            self.assertIn('The Blue Lantern!',panel.review.toPlainText())
            edited=panel.review.toPlainText().replace('The Blue Lantern!','The blue lantern.')
            panel.review.setPlainText(edited)
            exported=d/'review.srt'
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(exported),'')):
                panel.export.click()
            self.assertIn(b'The blue lantern.',exported.read_bytes())
            self.assertEqual(hashlib.sha256(recording.read_bytes()).digest(),original)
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
            panel.script.setPlainText('Entirely unrelated title')
            panel.go.click();self.work(panel)
            self.assertIn('did not match',panel.status.text())
            self.assertIn('the blue lantern',panel.review.toPlainText())
            exe.write_text('#!/bin/sh\nexec /usr/bin/sleep 40\n')
            panel.go.click()
            stop=time.monotonic()+4
            while panel.stage=='decode' and time.monotonic()<stop:
                self.app.processEvents();time.sleep(.015)
            self.assertEqual(panel.stage,'recognize')
            panel.stop.click();self.work(panel)
            self.assertIn('canceled',panel.status.text())
            self.assertIsNone(panel.work)
            self.assertIn('the blue lantern',panel.review.toPlainText())
            self.assertTrue(panel.export.isEnabled())
            host.close()

if __name__=='__main__':unittest.main()
