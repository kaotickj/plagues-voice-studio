"""Non-destructive, offline effects for completed PCM voice recordings."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import tempfile
import subprocess
import wave

EFFECTS={"robotic":"Robotic Radio","demonic":"Demonic Double","god":"God",
         "ghost":"Ghost","telephone":"Telephone"}
# Use a known audio demuxer rather than letting a local file be
# interpreted as a playlist or a reference to another track.
_AUDIO_FORMATS = {'.wav':'wav', '.wave':'wav', '.mp3':'mp3', '.flac':'flac',
                  '.ogg':'ogg', '.opus':'ogg', '.m4a':'mov', '.mp4':'mov',
                  '.aac':'aac', '.aif':'aiff', '.aiff':'aiff', '.wma':'asf'}
AUDIO_SUFFIXES = frozenset(_AUDIO_FORMATS)
AUDIO_FILTER = 'Audio files (' + ' '.join('*' + ext for ext in sorted(AUDIO_SUFFIXES)) + ')'
RIFF_LIMIT = 0xFFFFFFFF - 44
BLOCK=16_384

class VoiceEffectError(ValueError):
    pass

class VoiceEffectCancelled(VoiceEffectError):
    pass

def _cancel(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise VoiceEffectCancelled("Voice effect cancelled; no copy was published.")

def _sha(stream):
    stream.seek(0)
    result=hashlib.file_digest(stream,"sha256").hexdigest()
    stream.seek(0)
    return result

def _identity(value):
    return (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,value.st_ctime_ns)

def _sample(x,position):
    import numpy as np
    i=np.floor(position).astype(np.int64)
    mix=(position-i)[:,None]
    a=x[np.clip(i,0,len(x)-1)]*(i>=0)[:,None]
    b=x[np.clip(i+1,0,len(x)-1)]*(i+1>=0)[:,None]
    return a+(b-a)*mix

def _downshift(x,n,rate,semitones,offset=0):
    import numpy as np
    # Two overlapping, crossfaded variable-delay heads. The sawtooth reset
    # occurs at zero weight. This alters perceived pitch but not output length.
    ratio=2.0**(semitones/12.0)
    window=.064*rate
    a=np.remainder((n+offset)*((1-ratio)/window),1.0)
    b=np.remainder(a+.5,1.0)
    wa=np.sin(np.pi*a)[:,None]**2
    return wa*_sample(x,n-a*window)+(1-wa)*_sample(x,n-b*window)

def _processed(x,lo,hi,rate,effect,amount,*,offset=0):
    import numpy as np
    n=np.arange(lo,hi,dtype=np.float64)
    dry=x[lo:hi]
    if effect=="robotic":
        t=(n+offset)/rate
        carrier=(.76*np.sin(2*np.pi*72*t)+.24*np.sin(2*np.pi*144*t))[:,None]
        wet=.68*dry*carrier+.26*dry+.12*_sample(x,n-.009*rate)
    elif effect=="demonic":
        wet=.57*_downshift(x,n,rate,-5,offset)+.27*_downshift(x,n,rate,-10,offset)+.13*_sample(x,n-.079*rate)
    elif effect=="god":
        # Keep the direct word intelligible over a low double and a large,
        # decaying room. Delays are nonuniform to avoid a rhythmic repeat.
        wet=.62*dry+.25*_downshift(x,n,rate,-4,offset)+.11*_downshift(x,n,rate,-8,offset)
        for delay,gain in ((.045,.16),(.079,.11),(.123,.085),(.187,.065),
                           (.253,.048),(.345,.035),(.483,.022),(.621,.013)):
            wet+=gain*_sample(x,n-delay*rate)
    elif effect=="ghost":
        # Fade the floating echoes in and out without moving the dry voice.
        t=(n+offset)/rate
        sway=(.8+.2*np.sin(2*np.pi*1.7*t))[:,None]
        wet=.45*dry+(.32*_sample(x,n-(.038+.003*np.sin(2*np.pi*1.3*t))*rate)
                     +.26*_sample(x,n-.13*rate)+.17*_sample(x,n-.29*rate))*sway
    else:  # telephone
        # Short smoothing taps roll off treble; a wider average removes bass.
        bright=sum(_sample(x,n-k*.000075*rate) for k in range(4))*.25
        bass=sum(_sample(x,n-k*.00035*rate) for k in range(7))/7
        wet=np.tanh(2.6*(bright-bass))*.75
    mixed=dry+(wet-dry)*amount
    if not np.isfinite(mixed).all():
        raise VoiceEffectError("The effect produced invalid samples.")
    return (np.rint(np.clip(mixed,-.98,.98)*32767)).astype("<i2").tobytes()

def _decode_audio(source, demuxer, output, cancelled):
    import imageio_ffmpeg
    try:
        executable = imageio_ffmpeg.get_ffmpeg_exe()
    except (OSError, RuntimeError) as exc:
        raise VoiceEffectError("FFmpeg is needed to load this audio format.") from exc
    options = ['-enable_drefs', '0'] if demuxer == 'mov' else []
    with subprocess.Popen([executable, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror',
            '-protocol_whitelist', 'file,pipe', '-f', demuxer, *options,
            '-i', str(source), '-map', '0:a:0', '-vn', '-sn', '-dn',
            '-af', "aformat=channel_layouts=mono|stereo:sample_rates=48000", '-map_metadata', '-1',
            '-c:a', 'pcm_s16le', '-fs', str(RIFF_LIMIT), str(output)],
            stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
        try:
            while True:
                _cancel(cancelled)
                try:
                    _, error = process.communicate(timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if process.returncode or not output.is_file():
                raise VoiceEffectError("Could not decode this audio: " + error.decode(errors='replace')[-320:])
            if output.stat().st_size >= RIFF_LIMIT:
                raise VoiceEffectError("The decoded audio is too large for one standard WAV.")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def _source_wav(stream):
    try:
        wav = wave.open(stream, "rb")
    except (wave.Error, EOFError, RuntimeError):
        return None
    ch, width, rate, frames, comp = wav.getparams()[:5]
    if ch not in (1,2) or width!=2 or not 8000<=rate<=48000 or comp!="NONE":
        wav.close()
        return None
    return wav


def _stream_effect(wav, audio, effect, amount, cancelled):
    import numpy as np
    ch, _, rate, frames, _ = wav.getparams()[:5]
    if not 0 < frames * ch * 2 <= RIFF_LIMIT:
        raise VoiceEffectError("The recording is empty or too large for one standard WAV.")
    # The longest existing tap reads 621 ms of past audio. Keep a little
    # more than that, and carry the true sample offset into phase formulas.
    history = int(.65 * rate) + 2
    tail = np.empty((0,ch), dtype=np.float32)
    offset = 0
    with wave.open(str(audio),"wb") as out:
        out.setparams((ch,2,rate,0,"NONE","not compressed"))
        while offset < frames:
            _cancel(cancelled)
            count = min(BLOCK,frames-offset)
            raw = wav.readframes(count)
            if len(raw)!=count*ch*2:
                raise VoiceEffectError("The source audio is incomplete.")
            current = np.frombuffer(raw,dtype="<i2").reshape(-1,ch).astype(np.float32)
            current *= 1/32768
            x = np.concatenate((tail,current))
            lo = len(tail)
            out.writeframesraw(_processed(x,lo,len(x),rate,effect,amount,offset=offset-lo))
            tail = x[-history:].copy()
            offset += count
    return ch, rate, frames


def apply_voice_effect(source, effect, amount=.65, cancelled=None, destination=None):
    """Apply an offline effect to existing audio; publish only a separate WAV."""
    if effect not in EFFECTS or not isinstance(amount,(int,float)) or not 0.05<=amount<=1:
        raise VoiceEffectError("Choose a supported effect and a strength from 5% to 100%.")
    supplied=Path(source)
    demuxer=_AUDIO_FORMATS.get(supplied.suffix.lower())
    src=supplied.resolve(strict=True)
    _cancel(cancelled)
    if not demuxer or not src.is_file():
        raise VoiceEffectError("Choose a supported local audio recording.")
    destination=Path(destination).resolve() if destination else src.parent
    destination.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pvs-effect-",dir=destination) as tmp:
        folder=Path(tmp)
        audio=folder/"audio.wav"
        with src.open("rb") as stream:
            before=_identity(os.fstat(stream.fileno()))
            identity_hash=_sha(stream)
            _cancel(cancelled)
            wav=_source_wav(stream) if demuxer=='wav' else None
            decoded=wav is None
            if decoded:
                prepared=folder/"decoded.wav"
                _decode_audio(src,demuxer,prepared,cancelled)
                with wave.open(str(prepared),"rb") as inp:
                    ch,rate,frames=_stream_effect(inp,audio,effect,amount,cancelled)
                prepared.unlink()
            else:
                with wav:
                    ch,rate,frames=_stream_effect(wav,audio,effect,amount,cancelled)
            if _identity(os.fstat(stream.fileno()))!=before or _identity(src.stat())!=before:
                raise VoiceEffectError("The source recording changed while being read.")
        _cancel(cancelled)
        audio.chmod(0o600)
        note=folder/"provenance.json"
        with audio.open("rb") as stream:
            output_hash=_sha(stream)
        note.write_text(json.dumps({"effect":effect,"effect_label":EFFECTS[effect],"effect_version":2,
                         "wet_strength":amount,"source_name":src.name,"source_sha256":identity_hash,
                         "output_sha256":output_hash,"sample_rate":rate,"channels":ch,"frames":frames,"input_decoded":decoded},
                         ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        note.chmod(0o600)
        stem=src.stem
        for n in range(1,1001):
            _cancel(cancelled)
            suffix=("-"+str(n)) if n>1 else ""
            output=destination / f"{stem}-{effect}{suffix}.wav"
            side=output.with_suffix(".json")
            if side.exists() or side.is_symlink():continue
            try:
                os.link(audio,output)
            except FileExistsError:
                continue
            try:
                os.link(note,side)
            except OSError as exc:
                if os.path.samestat(output.lstat(),audio.stat()):
                    output.unlink()
                if isinstance(exc,FileExistsError):continue
                raise
            return output
    raise VoiceEffectError("No unused export name was available.")
