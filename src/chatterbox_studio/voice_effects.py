"""Non-destructive, offline effects for completed PCM voice recordings."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import tempfile
import wave

EFFECTS={"robotic":"Robotic Radio","demonic":"Demonic Double","god":"God",
         "ghost":"Ghost","telephone":"Telephone"}
MAX_SECONDS=120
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

def _downshift(x,n,rate,semitones):
    import numpy as np
    # Two overlapping, crossfaded variable-delay heads. The sawtooth reset
    # occurs at zero weight. This alters perceived pitch but not output length.
    ratio=2.0**(semitones/12.0)
    window=.064*rate
    a=np.remainder(n*((1-ratio)/window),1.0)
    b=np.remainder(a+.5,1.0)
    wa=np.sin(np.pi*a)[:,None]**2
    return wa*_sample(x,n-a*window)+(1-wa)*_sample(x,n-b*window)

def _processed(x,lo,hi,rate,effect,amount):
    import numpy as np
    n=np.arange(lo,hi,dtype=np.float64)
    dry=x[lo:hi]
    if effect=="robotic":
        t=n/rate
        carrier=(.76*np.sin(2*np.pi*72*t)+.24*np.sin(2*np.pi*144*t))[:,None]
        wet=.68*dry*carrier+.26*dry+.12*_sample(x,n-.009*rate)
    elif effect=="demonic":
        wet=.57*_downshift(x,n,rate,-5)+.27*_downshift(x,n,rate,-10)+.13*_sample(x,n-.079*rate)
    elif effect=="god":
        # Keep the direct word intelligible over a low double and a large,
        # decaying room. Delays are nonuniform to avoid a rhythmic repeat.
        wet=.62*dry+.25*_downshift(x,n,rate,-4)+.11*_downshift(x,n,rate,-8)
        for delay,gain in ((.045,.16),(.079,.11),(.123,.085),(.187,.065),
                           (.253,.048),(.345,.035),(.483,.022),(.621,.013)):
            wet+=gain*_sample(x,n-delay*rate)
    elif effect=="ghost":
        # Fade the floating echoes in and out without moving the dry voice.
        t=n/rate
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

def apply_voice_effect(source, effect, amount=.65, cancelled=None):
    """Publish a new WAV and a narrow provenance receipt, never overwrite either."""
    import numpy as np
    if effect not in EFFECTS or not isinstance(amount,(int,float)) or not 0.05<=amount<=1:
        raise VoiceEffectError("Choose a supported effect and a strength from 5% to 100%.")
    src=Path(source).resolve(strict=True)
    _cancel(cancelled)
    if src.suffix.lower()!=".wav" or not src.is_file():
        raise VoiceEffectError("Choose a completed PCM WAV recording.")
    with src.open("rb") as stream:
        before=_identity(os.fstat(stream.fileno()))
        try:
            with wave.open(stream,"rb") as wav:
                ch, width, rate, frames, comp=wav.getparams()[:5]
                if ch not in (1,2) or width!=2 or not 8000<=rate<=48000 or comp!="NONE":
                    raise VoiceEffectError("Effects support 16-bit uncompressed mono or stereo WAV, 8–48 kHz.")
                if not 0<frames<=rate*MAX_SECONDS:
                    raise VoiceEffectError("Choose a recording up to two minutes for this effect preview.")
                raw=wav.readframes(frames)
        except (wave.Error,EOFError) as exc:
            raise VoiceEffectError("This recording is not a readable PCM WAV.") from exc
        if len(raw)!=frames*ch*width:
            raise VoiceEffectError("The source WAV is incomplete.")
        identity_hash=_sha(stream)
        if _identity(os.fstat(stream.fileno()))!=before or _identity(src.stat())!=before:
            raise VoiceEffectError("The source recording changed while being read.")
    _cancel(cancelled)
    x=np.frombuffer(raw,dtype="<i2").reshape(-1,ch).astype(np.float32)
    del raw
    x*=1/32768
    with tempfile.TemporaryDirectory(prefix=".pvs-effect-",dir=src.parent) as tmp:
        folder=Path(tmp)
        audio=folder/"audio.wav"
        with wave.open(str(audio),"wb") as out:
            out.setparams((ch,2,rate,0,"NONE","not compressed"))
            for lo in range(0,frames,BLOCK):
                _cancel(cancelled)
                out.writeframesraw(_processed(x,lo,min(lo+BLOCK,frames),rate,effect,amount))
        _cancel(cancelled)
        audio.chmod(0o600)
        note=folder/"provenance.json"
        with audio.open("rb") as stream:
            output_hash=_sha(stream)
        note.write_text(json.dumps({"effect":effect,"effect_label":EFFECTS[effect],"effect_version":1,
                         "wet_strength":amount,"source_name":src.name,"source_sha256":identity_hash,
                         "output_sha256":output_hash,"sample_rate":rate,"channels":ch,"frames":frames},
                         ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        note.chmod(0o600)
        stem=src.stem
        for n in range(1,1001):
            _cancel(cancelled)
            suffix=("-"+str(n)) if n>1 else ""
            output=src.with_name(f"{stem}-{effect}{suffix}.wav")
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
