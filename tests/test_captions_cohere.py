"""Cohere captions use an installed model and reject CPU recognition fallback."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

PLUGIN=Path(__file__).resolve().parents[1]/'plugins/captions'
sys.path.insert(0,str(PLUGIN))
import captions_core as core
import captions_cohere_worker as worker
import captions_export as export


class CohereCaptionsTest(unittest.TestCase):
    def test_installed_runtime_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            executable=home/'.local/bin/handy';executable.parent.mkdir(parents=True)
            executable.write_text('#!/bin/sh\n');executable.chmod(0o700)
            with patch.object(Path,'home',return_value=home),patch('shutil.which',return_value=None):
                self.assertIsNone(core.cohere_runtime())
                model=home/'.cache/huggingface/hub/models--handy-computer--cohere-transcribe-03-2026-gguf/snapshots/test/cohere-transcribe-03-2026-Q8_0.gguf'
                model.parent.mkdir(parents=True);model.write_bytes(b'fixture')
                self.assertEqual(core.cohere_runtime(),(executable,core.COHERE_MODEL_ID))

    def call_worker(self,backend='Vulkan0',text='a spoken test'):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/'handy';exe.write_text('#!/bin/sh\n');exe.chmod(0o700)
            audio=root/'audio.wav';out=root/'draft.json'
            with wave.open(str(audio),'wb') as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(b'\0\0'*16000)
            result={'model':core.COHERE_MODEL_ID,'requested_device':'index 0','bound_backend':backend,'text':text}
            completed=type('Result',(),{'returncode':0,'stdout':json.dumps(result)})()
            with patch.object(sys,'argv',['worker','--handy',str(exe),'--audio',str(audio),'--output',str(out)]),patch.object(worker.subprocess,'run',return_value=completed) as run:
                if backend!='Vulkan0' or not text:
                    with self.assertRaises(ValueError):worker.main()
                    self.assertFalse(out.exists())
                else:
                    self.assertEqual(worker.main(),0)
                    data=json.loads(out.read_text())
                    self.assertEqual(data['transcription'][0]['text'],text)
                    self.assertEqual(data['transcription'][0]['offsets'],{'from':0,'to':1000})
                    self.assertEqual(data['recognition_backend'],'Vulkan0')
                args=run.call_args.args[0]
                self.assertEqual(args[0],str(exe))
                self.assertEqual(args[args.index('--device-index')+1],'0')
                self.assertEqual(args[args.index('--model')+1],core.COHERE_MODEL_ID)
                self.assertEqual(run.call_args.kwargs['env']['HF_HUB_OFFLINE'],'1')

    def test_gpu_binding_is_required(self):self.call_worker()
    def test_cpu_binding_is_rejected(self):self.call_worker('CPU')
    def test_empty_text_is_rejected(self):self.call_worker(text='')

    def test_cohere_requires_timing_before_srt(self):
        with tempfile.TemporaryDirectory() as tmp:
            media=Path(tmp)/'recording.wav';media.write_bytes(b'audio')
            cue=core.Cue(0,1000,'spoken words')
            with patch.object(export.core,'media_ready',return_value=media),patch.object(export.core,'file_identity',return_value=('fixture','fixture',5)),patch.object(export.core,'candidate_sidecar',return_value=None),patch.object(export,'_decode',return_value=1000),patch.object(export,'_recognize',return_value=[cue]),patch.object(export,'_align',side_effect=ValueError('alignment failed')):
                with self.assertRaisesRegex(ValueError,'no timed captions were produced'):
                    export.build_captions(media,engine='cohere')

    def test_invalid_engine_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'supported local recognition engine'):
            export.build_captions(Path('unused.wav'),engine='unknown')


if __name__=='__main__':unittest.main()
