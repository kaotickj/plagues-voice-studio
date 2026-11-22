"""Isolated adapter for an existing local faster-whisper English installation."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('site','model','audio','output'):p.add_argument('--'+field,type=Path,required=True)
    a=p.parse_args()
    if not (a.site/'faster_whisper').is_dir() or not all((a.model/n).is_file() for n in ('model.bin','tokenizer.json')):
        p.error('Local CPU transcription runtime or small.en files not available.')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='',
                      HIP_VISIBLE_DEVICES='',ROCR_VISIBLE_DEVICES='')
    def local_only(*args,**kwargs):
        raise OSError('Network is disabled for the captions worker.')
    socket.socket.connect=local_only
    socket.socket.connect_ex=local_only
    sys.path.insert(0,str(a.site))
    from faster_whisper import WhisperModel
    model=WhisperModel(str(a.model),device='cpu',compute_type='int8',cpu_threads=4,num_workers=1,local_files_only=True)
    parts,_=model.transcribe(str(a.audio),language='en',beam_size=5,vad_filter=True,
                             temperature=0.0,condition_on_previous_text=False,word_timestamps=True)
    rows=[]
    def emit(words):
        if words:
            rows.append({'offsets':{'from':round(words[0].start*1000),'to':round(words[-1].end*1000)},
                         'text':''.join(w.word for w in words)})
    for seg in parts:
        words=list(seg.words or [])
        if not words:
            rows.append({'offsets':{'from':round(seg.start*1000),'to':round(seg.end*1000)},'text':seg.text})
            continue
        cue=[]
        for w in words:
            if cue and (sum(len(x.word) for x in cue)+len(w.word)>82 or w.start-cue[-1].end>=.65):
                emit(cue);cue=[]
            cue.append(w)
        emit(cue)
        if len(rows)>15000:raise ValueError('Too many captions to review.')
    with a.output.open('x',encoding='utf-8') as file:
        json.dump({'transcription':rows},file,ensure_ascii=False)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
