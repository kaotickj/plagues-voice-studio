"""Explicit local export entry point. Import or run only as a separate worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import captions_core as core


def child(args,timeout):
    # Direct executables only; each tool is killed if this worker is canceled.
    with subprocess.Popen(list(map(str,args)),stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
        try:
            if proc.wait(timeout):raise ValueError('A local caption step failed.')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def _decode(media,target,ffmpeg,identity):
    child([ffmpeg,*core.ffmpeg_args(media,target)],180)
    if core.file_identity(media)!=identity:raise ValueError('The recording changed while being read.')
    return core.audio_duration(target)


def _recognize(path,work,engine='native'):
    prefix=work/(path.stem+'-draft')
    fast=core.fast_runtime() if engine=='native' else None
    if engine=='cohere':
        runtime=core.cohere_runtime()
        if not runtime:raise ValueError('The local Cohere Q8 runtime is not installed.')
        handy,_=runtime
        child([sys.executable,'-I','-B',HERE/'captions_cohere_worker.py','--handy',handy,
               '--audio',path,'--output',prefix.with_suffix('.json')],3600)
    elif fast:
        python,site,model=fast
        child([python,'-I','-B',HERE/'captions_worker.py','--site',site,'--model',model,
               '--audio',path,'--output',prefix.with_suffix('.json')],3600)
    else:
        exe,model=core.runtime_defaults()
        if not exe or not model:raise ValueError('No supported local Whisper runtime is installed.')
        child([exe,*core.whisper_args(model,path,prefix,'en')],3600)
    return core.decode_result(prefix.with_suffix('.json'),core.audio_duration(path))


def _align(text,audio,work):
    duration=core.audio_duration(audio)
    error=core.align_preflight(text,duration,'en')
    if error:raise ValueError(error)
    runtime=core.ctc_runtime()
    if not runtime:raise ValueError('The local Broadcast Station forced aligner is not available.')
    python,site,src,model=runtime
    with tempfile.TemporaryDirectory(prefix='timing-',dir=work) as directory:
        script=Path(directory)/'script.txt'
        script.write_text(text,encoding='utf-8')
        result=script.with_suffix('.json')
        child([python,'-I','-B',HERE/'captions_alignment.py','align',
               '--audio',audio,'--script',script,'--site',site,'--src',src,'--model',model,'--output',result],180)
        report=json.loads(result.read_text(encoding='utf-8'))
        if report.get('error'):raise ValueError(report['error'])
        return core.decode_result(result,duration)


def build_captions(media, sidecar=None, script=None, ignore_sidecar=False, *, draft=None, engine='native'):
    """Return validated Cue objects and timing/transcript provenance; no final writes.

    Call from a worker, never on the Qt event thread. Text from a verified
    microphone transcript is a draft, not a claim of verbatim speech.
    """
    ffmpeg=shutil.which('ffmpeg')
    if engine not in ('native','cohere'):raise ValueError('Choose a supported local recognition engine.')
    final=core.media_ready(media,ffmpeg)
    identity=core.file_identity(final)
    with final.open('rb') as f:
        if identity[2]>2*1024**3:raise ValueError('The recording is too large to verify.')
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    if draft is not None and (script is not None or sidecar is not None or ignore_sidecar):
        raise ValueError('Choose only one source of caption text.')
    script=core.sidecar_text(script,'supplied script') if script is not None else ''
    draft=core.sidecar_text(draft,'microphone transcript') if draft is not None else ''
    metadata={'kind':'typed' if script else 'draft' if draft else 'none','text':script or draft,'source':None}
    origin='supplied_script' if script else 'host_microphone_whisper_draft'
    sidecar=sidecar or (core.candidate_sidecar(final) if not ignore_sidecar and not script and not draft else None)
    if sidecar and not script:
        metadata=core.inspect_sidecar(final,sidecar)
        if tuple(metadata['identity'])!=identity:raise ValueError('The final recording changed after selection.')
        if metadata['kind']=='typed':origin='verified_wav_json_script'
        else:origin='verified_microphone_transcript' if metadata['transcript_origin']=='source_microphone' else 'verified_wav_json_transcript'
    with tempfile.TemporaryDirectory(prefix='pvs-caption-export-') as tmp:
        directory=Path(tmp)
        audio=directory/'final.wav'
        duration=_decode(final,audio,ffmpeg,identity)
        cues=None; timing='wav2vec2_ctc'
        if metadata['kind']=='typed':
            cues=_align(metadata['text'],audio,directory)
        elif metadata['kind']=='draft' or metadata['source']:
            try:
                text=metadata['text']
                if metadata['source']:
                    capture=directory/'capture.wav'
                    _decode(Path(metadata['source']['path']),capture,ffmpeg,tuple(metadata['source']['identity']))
                    text=' '.join(x.text for x in _recognize(capture,directory,engine))
                    origin='original_capture_cohere' if engine=='cohere' else 'original_capture_whisper'
                cues=_align(text,audio,directory)
            except (ValueError,OSError,subprocess.TimeoutExpired):
                pass  # Safe alternative uses the final recording, not source timing.
        if cues is None:
            origin='final_audio_cohere' if engine=='cohere' else 'final_audio_whisper'
            recognized=_recognize(audio,directory,engine)
            try:cues=_align(' '.join(x.text for x in recognized),audio,directory)
            except (ValueError,OSError,subprocess.TimeoutExpired):
                if engine=='cohere':raise ValueError('Cohere text was recognized, but local forced alignment failed; no timed captions were produced.')
                cues=recognized;timing='whisper_estimate'
        core.srt_text(cues,duration)
        return {'cues':cues,'duration_ms':duration,'audio_sha256':digest,
                'text_origin':origin,'timing':timing,'review_required':True,'draft':metadata['kind']!='typed',
                'recognition_backend':'Vulkan0' if origin in ('final_audio_cohere','original_capture_cohere') else None}


def output_path(media,output=None):
    media=Path(media).resolve(strict=True)
    output=Path(output).absolute() if output else media.with_suffix('.srt')
    if output.suffix.lower()!='.srt' or output.parent.resolve()!=media.parent:
        raise ValueError('Choose a new SRT destination beside the saved recording.')
    if output.exists() or output.is_symlink():
        raise ValueError('That SRT already exists. It was not replaced.')
    return output


def save_new_srt(result,media,output=None):
    """Publish a new SRT beside its WAV, without replacing an existing review."""
    media=Path(media).resolve(strict=True)
    output=output_path(media,output)
    with media.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=result['audio_sha256']:
            raise ValueError('The final recording changed. No SRT was saved.')
    with tempfile.TemporaryDirectory(prefix='.pvs-srt-',dir=media.parent) as tmp:
        part=Path(tmp)/'captions.srt'
        with part.open('x',encoding='utf-8') as f:
            f.write(core.srt_text(result['cues'],result['duration_ms']))
        part.chmod(0o600)
        try:
            os.link(part,output)  # Refuses an existing name, including symlinks.
        except FileExistsError:
            raise ValueError('That SRT already exists. It was not replaced.') from None
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audio',required=True,type=Path)
    p.add_argument('--output',type=Path)
    p.add_argument('--engine',choices=('native','cohere'),default='native')
    m=p.add_mutually_exclusive_group()
    m.add_argument('--sidecar',type=Path);m.add_argument('--ignore-sidecar',action='store_true')
    m.add_argument('--script-file',type=Path);m.add_argument('--draft-file',type=Path)
    arg=p.parse_args()
    def interrupt(*args):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        output=output_path(arg.audio,arg.output)
        script=draft=None
        if arg.script_file:
            with arg.script_file.open('rb') as f:script=f.read(core.MAX_TEXT+1).decode('utf-8')
        if arg.draft_file:
            with arg.draft_file.open('rb') as f:draft=f.read(core.MAX_TEXT+1).decode('utf-8')
            if not draft.strip():raise ValueError('The supplied microphone draft is empty.')
        result=build_captions(arg.audio,arg.sidecar,script,arg.ignore_sidecar,draft=draft,engine=arg.engine)
        output=save_new_srt(result,arg.audio,output)
        print(json.dumps({'ok':True,'output':str(output),**{k:v for k,v in result.items() if k!='cues'}}))
    except (OSError,ValueError,EOFError,KeyboardInterrupt,subprocess.TimeoutExpired) as exc:
        message=str(exc) if isinstance(exc,ValueError) else 'The local caption draft was not saved.'
        print(json.dumps({'ok':False,'error':message}))
        return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
