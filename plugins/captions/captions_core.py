"""Pure caption structures and offline Whisper/FFmpeg command construction."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
import re
import wave

MAX_SECONDS=7200
MAX_TEXT=1_000_000
FORMATS={'.wav':'wav','.mp3':'mp3','.flac':'flac','.m4a':'mov','.mp4':'mov','.mov':'mov',
         '.mkv':'matroska','.webm':'matroska','.ogg':'ogg','.opus':'ogg','.aac':'aac'}
WORD=re.compile(r"[^\W_]+(?:['’][^\W_]+)*",re.UNICODE)
MIN_CLOCK=r'[0-9]{2,4}:[0-9]{2}:[0-9]{2},[0-9]{3}'
TIMING=re.compile(rf'^({MIN_CLOCK}) --> ({MIN_CLOCK})$')


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    text: str


def runtime_defaults():
    from shutil import which
    # Use the user's already installed Broadcast runtime if it exists. No download.
    existing=Path.home()/'.local/opt/plague-radio/bin/whisper-vulkan-recovered'
    executable=which('whisper-cli') or (str(existing) if existing.is_file() else '')
    shared=Path('/srv/ai/models/transcription/whisper-vulkan/ggml-large-v3-q5_0.bin')
    return executable,str(shared) if shared.is_file() else ''


def fast_runtime():
    # Reuse the optional ASR runtime installed for Broadcast/Speak As.
    site=Path.home()/'Recovery-Batch-3/opt/gnb-lyrics/lib/python3.13/site-packages'
    model=Path('/srv/ai/models/transcription/small.en')
    python=Path('/usr/bin/python3.13')
    if python.is_file() and (site/'faster_whisper').is_dir() and all((model/name).is_file() for name in ('model.bin','tokenizer.json')):
        return python,site,model
    return None


def paths_ready(media, ffmpeg, engine, model, fast=False):
    media,engine,model=map(Path,(media,engine,model))
    if not media.is_file() or media.suffix.lower() not in FORMATS:
        raise ValueError('Choose a local WAV, MP3, FLAC, M4A, AAC, Ogg/Opus, MP4, MOV, MKV or WebM file.')
    import os
    if not ffmpeg or not Path(ffmpeg).is_file() or not os.access(ffmpeg,os.X_OK):
        raise ValueError('FFmpeg is not available on this workstation.')
    if fast:return media.resolve(),None,None
    if not engine.is_file() or not os.access(engine,os.X_OK):
        raise ValueError('Choose an already installed, trusted whisper-cli executable.')
    if not model.is_file() or model.suffix.lower() not in ('.bin','.gguf'):
        raise ValueError('Choose an already installed Whisper model file (not a model directory).')
    return media.resolve(),engine.resolve(),model.resolve()


def ffmpeg_args(media, wav):
    return ['-nostdin','-hide_banner','-loglevel','error','-protocol_whitelist','file,pipe',
            '-format_whitelist',FORMATS[media.suffix.lower()],'-i',str(media),'-map','0:a:0',
            '-vn','-sn','-dn','-ac','1','-ar','16000','-c:a','pcm_s16le','-t',str(MAX_SECONDS+1),
            '-n',str(wav)]


def whisper_args(model,wav,prefix,lang):
    if lang not in ('en','auto'):
        raise ValueError('Choose English or Auto-detect.')
    return ['-m',str(model),'-f',str(wav),'-of',str(prefix),'-oj','-ng','-l',lang,
            '-t','4','-ml','82','-sow','-nf']


def audio_duration(wav):
    with wave.open(str(wav),'rb') as f:
        if f.getframerate()!=16000 or f.getnchannels()!=1 or f.getsampwidth()!=2:
            raise ValueError('Could not decode mono 16 kHz audio.')
        n=f.getnframes()
    if n<=0:raise ValueError('The selected file has no audio.')
    if n>MAX_SECONDS*16000:raise ValueError('Choose audio or video no longer than two hours. No captions were generated.')
    return (n+15)//16


def _checked(cues, duration):
    prior=0
    for c in cues:
        if type(c.start) is not int or type(c.end) is not int or not 0<=prior<=c.start<c.end<=duration:
            raise ValueError('Caption timestamps must be ordered, non-overlapping, and within the audio.')
        if not c.text.strip() or any(ord(k)<32 and k not in '\n\t' for k in c.text):
            raise ValueError('Each cue must contain readable caption text.')
        prior=c.end
    if not cues:raise ValueError('No timed speech was found. Nothing was exported.')
    return cues


def decode_result(path, duration):
    with Path(path).open('rb') as f: raw=f.read(8*MAX_TEXT+1)
    if len(raw)>8*MAX_TEXT:raise ValueError('The timestamp output exceeded the review limit.')
    d=json.loads(raw)
    rows=d.get('transcription') if isinstance(d,dict) else None
    if not isinstance(rows,list):raise ValueError('Whisper did not return timed segments.')
    cues=[]
    for r in rows:
        off=r.get('offsets') if isinstance(r,dict) else None
        if not isinstance(off,dict) or not isinstance(r.get('text'),str):
            raise ValueError('Whisper returned an invalid timestamp record.')
        txt=' '.join(r['text'].split())
        if not txt:continue
        if not WORD.search(txt):continue
        start,end=off.get('from'),off.get('to')
        # Some models round the last endpoint a few milliseconds beyond EOF.
        # Bound only this representational rounding; missing or contradictory timing fails closed.
        if type(end) is int and duration<end<=duration+30:end=duration
        cues.append(Cue(start,end,txt))
    return _checked(cues,duration)


def _token(s):return s.replace('’', "'").casefold()


def match_script(cues, script):
    """Transfer exact script wording only if every spoken word matches in order."""
    if len(script)>MAX_TEXT:raise ValueError('The matching script is too long.')
    script=' '.join(script.split())
    source=list(WORD.finditer(script))
    sizes=[]; recognized=[]
    for c in cues:
        part=WORD.findall(c.text)
        sizes.append(len(part));recognized.extend(_token(x) for x in part)
    if not source or recognized!=[_token(x.group()) for x in source] or any(n==0 for n in sizes):
        return None
    kept=[]; idx=0; start=0
    for n,c in zip(sizes,cues):
        idx+=n
        end=source[idx].start() if idx<len(source) else len(script)
        kept.append(Cue(c.start,c.end,script[start:end].strip()))
        start=end
    return kept


def clock(ms):
    total,ms=divmod(ms,1000);minutes,seconds=divmod(total,60);hours,minutes=divmod(minutes,60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}'


def _parse_clock(value):
    h,m,s,ms=map(int,re.split('[:,]',value))
    if not (0<=m<60 and 0<=s<60):raise ValueError('Invalid minutes or seconds in a caption timestamp.')
    return ((h*60+m)*60+s)*1000+ms


def srt_text(cues,duration):
    data='\n\n'.join(f'{i}\n{clock(c.start)} --> {clock(c.end)}\n{c.text}' for i,c in enumerate(_checked(cues,duration),1))+'\n'
    if len(data.encode('utf-8'))>MAX_TEXT:raise ValueError('The export is too large to review.')
    return data


def parse_review(data,duration):
    if len(data.encode('utf-8'))>MAX_TEXT:raise ValueError('The export is too large to review.')
    blocks=re.split(r'\n[ \t]*\n',data.strip())
    cues=[]
    for i,part in enumerate(blocks,1):
        rows=part.splitlines()
        if len(rows)<3 or rows[0].strip()!=str(i):
            raise ValueError(f'Check the numbering and text for cue {i}.')
        match=TIMING.fullmatch(rows[1].strip())
        if not match:raise ValueError(f'Check the timestamp format in cue {i}.')
        cues.append(Cue(*(_parse_clock(k) for k in match.groups()),'\n'.join(rows[2:]).strip()))
    return _checked(cues,duration)
