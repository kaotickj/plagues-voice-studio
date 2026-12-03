"""Offline adapter for an already installed Handy Cohere Q8 Vulkan runtime."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import captions_core as core


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--handy',type=Path,required=True)
    p.add_argument('--audio',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.handy.is_file() or not os.access(a.handy,os.X_OK):
        p.error('The local Handy executable is unavailable.')
    duration=core.audio_duration(a.audio)
    env=os.environ.copy()
    env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    proc=subprocess.run([str(a.handy),'--transcribe-file',str(a.audio),'--model',core.COHERE_MODEL_ID,
                         '--device-index','0','--json'],capture_output=True,text=True,env=env,timeout=3600)
    if proc.returncode:raise ValueError('The local Cohere runtime could not transcribe the recording.')
    try:result=json.loads(proc.stdout)
    except json.JSONDecodeError as exc:raise ValueError('The local Cohere runtime returned invalid output.') from exc
    if (result.get('model')!=core.COHERE_MODEL_ID or result.get('requested_device')!='index 0'
            or result.get('bound_backend')!='Vulkan0'):
        raise ValueError('Cohere GPU recognition was not verified; CPU fallback is not accepted.')
    text=result.get('text')
    if not isinstance(text,str) or not text.strip() or len(text)>core.MAX_TEXT:
        raise ValueError('The local Cohere runtime returned no usable caption text.')
    with a.output.open('x',encoding='utf-8') as file:
        json.dump({'recognition_backend':result['bound_backend'],'recognition_model':result['model'],
                   'transcription':[{'offsets':{'from':0,'to':duration},'text':text}]},file,ensure_ascii=False)
    return 0


if __name__=='__main__':raise SystemExit(main())
