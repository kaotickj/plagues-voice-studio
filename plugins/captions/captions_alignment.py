"""Run the trusted local Broadcast Station CTC aligner, or verify a WAV pair."""
import argparse
import json
import os
from pathlib import Path
import socket
import statistics
import sys

# An isolated external interpreter does not include this trusted script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import captions_core as core


def offline():
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      CUDA_VISIBLE_DEVICES='', HIP_VISIBLE_DEVICES='', ROCR_VISIBLE_DEVICES='',
                      OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', OPENBLAS_NUM_THREADS='4')
    os.environ.pop('GNB_GPU_HELPER_ACTIVE',None)
    def deny(*args,**kwargs):
        raise OSError('Network is disabled for the captions worker.')
    socket.socket.connect=socket.socket.connect_ex=socket.create_connection=deny


def align(args):
    script=Path(args.script).read_text(encoding='utf-8')
    duration=core.audio_duration(args.audio)
    error=core.align_preflight(script,duration,'en')
    if error:raise ValueError(error)
    py,site,src,checkpoint=(Path(x).resolve(strict=True) for x in (sys.executable,args.site,args.src,args.model))
    backend=src/'gnb_player'/'extraction_backend'
    if not (backend/'lyrics_model_io.py').is_file():
        raise ValueError('The offline Broadcast Station helper is not installed.')
    os.environ['GNB_LYRICS_ALIGNMENT_MODEL']=str(checkpoint)
    sys.path[:0]=[str(src),str(site)]
    import torch
    import soundfile
    from gnb_player.extraction_backend.lyrics_pipeline import align_reference, make_cues
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    audio,sr=soundfile.read(args.audio,dtype='float32')
    # Split on whitespace exactly as the Broadcast implementation does.
    lines=script.splitlines()
    expected=script.split()
    words=align_reference(audio,sr,lines,lambda *_:None)
    if [w['text'] for w in words] != expected:
        raise ValueError('The aligner did not cover the complete supplied wording.')
    scores=[w['score'] for w in words]
    if statistics.median(scores) < .45 or sum(x<.25 for x in scores)*5 > len(scores):
        raise ValueError('The script did not have enough acoustic support to align reliably.')
    cues,_=make_cues(words,len(audio)/sr)
    rows=[{'offsets':{'from':round(c['start']*1000),'to':round(c['end']*1000)},'text':c['text']} for c in cues]
    core._checked([core.Cue(r['offsets']['from'],r['offsets']['to'],r['text']) for r in rows],duration)
    return {'transcription':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='stage',required=True)
    verify=sub.add_parser('sidecar')
    for field in ('media','sidecar','output'):verify.add_argument('--'+field,type=Path,required=True)
    timing=sub.add_parser('align')
    for field in ('audio','script','site','src','model','output'):timing.add_argument('--'+field,type=Path,required=True)
    args=parser.parse_args()
    try:
        offline()
        result=core.inspect_sidecar(args.media,args.sidecar) if args.stage=='sidecar' else align(args)
    except ValueError as exc:
        result={'error':str(exc) if args.stage=='sidecar' or type(exc) is ValueError and str(exc).startswith(('The ','Caption','Each ','No timed')) else 'Local forced alignment could not be completed.'}
    except (OSError,RuntimeError,EOFError,KeyError):
        result={'error':'Could not verify the matching WAV JSON.' if args.stage=='sidecar' else 'Local forced alignment could not be completed.'}
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False)


if __name__=='__main__':
    main()
