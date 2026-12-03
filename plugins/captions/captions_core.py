"""Pure caption structures and offline Whisper/FFmpeg command construction."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
import re
import wave

MAX_SECONDS=7200
MAX_TEXT=1_000_000
COHERE_MODEL_ID='handy-computer/cohere-transcribe-03-2026-gguf/cohere-transcribe-03-2026-Q8_0.gguf'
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


def cohere_runtime():
    """Find an already installed Handy Q8 model; never trigger a download."""
    from shutil import which
    import os
    local=Path.home()/'.local/bin/handy'
    executable=str(local) if local.is_file() else which('handy') or ''
    if not Path(executable).is_file() or not os.access(executable,os.X_OK):return None
    cache=Path.home()/'.cache/huggingface/hub/models--handy-computer--cohere-transcribe-03-2026-gguf'
    files=list(cache.glob('snapshots/*/cohere-transcribe-03-2026-Q8_0.gguf'))
    if not any(p.is_file() and p.resolve().is_relative_to(cache.resolve()) for p in files):return None
    return Path(executable),COHERE_MODEL_ID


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
    return ['-m',str(model),'-f',str(wav),'-of',str(prefix),'-oj','-l',lang,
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


MAX_ALIGN_SECONDS = 120
MAX_ALIGN_CHARS = 1800
SIDECAR_BYTES = 256 * 1024
_SHA256 = re.compile(r'[a-fA-F0-9]{64}\Z')


def media_ready(media, ffmpeg):
    media = Path(media)
    import os
    if not media.is_file() or media.suffix.lower() not in FORMATS:
        raise ValueError('Choose a supported local recording.')
    if not ffmpeg or not Path(ffmpeg).is_file() or not os.access(ffmpeg,os.X_OK):
        raise ValueError('FFmpeg is not available on this workstation.')
    return media.resolve()


def file_identity(path):
    s = Path(path).stat()
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def candidate_sidecar(media):
    """The Voice Studio exporter normally uses <stem>.json."""
    media = Path(media)
    if media.suffix.lower() != '.wav':
        return None
    paths = [p for p in (media.with_suffix('.json'), media.with_suffix('.wav.json')) if p.is_file()]
    if len(paths) > 1:
        raise ValueError('Two matching JSON files found. Choose one explicitly or turn off WAV JSON.')
    return paths[0] if paths else None


def sidecar_text(val, field):
    if val is None or val == '':
        return ''
    if not isinstance(val, str) or len(val) > MAX_TEXT or any((ord(c)<32 and c not in '\r\n\t') or 0xd800<=ord(c)<=0xdfff for c in val):
        raise ValueError('The WAV JSON has invalid ' + field + '.')
    return val.strip()


def verify_file(path, digest, label):
    import hashlib
    if not isinstance(digest,str) or not _SHA256.fullmatch(digest):
        raise ValueError(label + ' SHA-256 is missing or invalid.')
    path = Path(path)
    before = file_identity(path)
    if before[2] > 2 * 1024 ** 3:
        raise ValueError(label + ' file is too large to verify.')
    with path.open('rb') as f:
        actual = hashlib.file_digest(f,'sha256').hexdigest()
    if before != file_identity(path) or digest.lower() != actual:
        raise ValueError(label + ' SHA-256 did not match. No sidecar text was used.')
    return before


def inspect_sidecar(media, sidecar):
    media, sidecar = Path(media), Path(sidecar)
    if media.suffix.lower() != '.wav' or sidecar.suffix.lower() != '.json':
        raise ValueError('Choose a WAV and its matching Voice Studio JSON.')
    with sidecar.open('rb') as f:
        raw = f.read(SIDECAR_BYTES + 1)
    if len(raw) > SIDECAR_BYTES:
        raise ValueError('The WAV JSON is too large.')
    try:
        value = json.loads(raw)
    except (UnicodeError,ValueError):
        raise ValueError('The WAV JSON could not be read.') from None
    if type(value) is not dict:
        raise ValueError('Expected a Voice Studio JSON object.')
    identity = verify_file(media,value.get('output_sha256'),'Final WAV')
    scene_script = sidecar_text(value.get('spoken_text'), 'spoken_text') or sidecar_text(value.get('script'), 'script')
    source = value.get('source_audio')
    transcript = value.get('transcript')
    # A machine transcript is explicitly different from an exact typed script.
    draft = sidecar_text(transcript.get('text') if isinstance(transcript,dict) else transcript,'transcript')
    kind = 'typed' if scene_script else 'draft' if draft else 'none'
    result = {'kind':kind,'text':scene_script or draft,'identity':identity,'source':None,
              'transcript_origin':'source_microphone' if isinstance(transcript,dict) and transcript.get('origin')=='source_microphone' else 'machine'}
    if not scene_script and not draft and source is not None:
        if type(source) is not dict:
            raise ValueError('The source-audio record is invalid.')
        name = source.get('file')
        if not isinstance(name,str) or not name or any(k in name for k in ('/', '\\', '\x00')) or Path(name).suffix.lower() != '.wav':
            raise ValueError('The source-audio record must name a WAV beside the final WAV.')
        path = media.parent/name
        if path.is_symlink() or path == media or not path.is_file():
            raise ValueError('The source-audio WAV is missing, linked, or aliases the final WAV.')
        result['source'] = {'path':str(path),'identity':verify_file(path,source.get('sha256'),'Source WAV')}
    return result


def ctc_runtime():
    """Discover an existing Broadcast Station source+CPU runtime, never download."""
    import os
    home = Path.home()
    values = (
        Path(os.environ.get('PVS_CAPTIONS_CTC_PYTHON') or '/usr/bin/python3.13'),
        Path(os.environ.get('PVS_CAPTIONS_CTC_SITE') or home/'Recovery-Batch-3/opt/gnb-lyrics-quality/lib/python3.13/site-packages'),
        Path(os.environ.get('PVS_CAPTIONS_CTC_SRC') or home/'.local/share/recovery-working-01/broadcast-source/src'),
        Path(os.environ.get('PVS_CAPTIONS_CTC_MODEL') or '/srv/ai/models/alignment/wav2vec2_fairseq_base_ls960_asr_ls960.pth'),
    )
    py,site,src,model=values
    backend=src/'gnb_player'/'extraction_backend'
    if py.is_file() and os.access(py,os.X_OK) and all((site/k).is_dir() for k in ('torch','torchaudio')) and all((backend/k).is_file() for k in ('lyrics_pipeline.py','lyrics_model_io.py')) and model.is_file():
        return tuple(p.resolve() for p in values)
    return None


def align_preflight(script, duration, lang):
    if lang != 'en':
        return 'The installed forced aligner is for English.'
    if duration > MAX_ALIGN_SECONDS * 1000 or len(script) > MAX_ALIGN_CHARS:
        return 'The forced-alignment pass supports up to two minutes and 1,800 script characters.'
    if not WORD.search(script):
        return 'The script does not contain spoken words.'
    return ''
