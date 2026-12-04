"""Optional offline audio.cpp MOSS-VoiceGenerator transport."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
import wave

# Existing locally qualified artifact identities; no downloadable payloads here.
CLI_SHA="c529ce5630740fe31e4e50942870d54dc6bca8d8769842e40d897b2b293b00c4"
MODEL_SHA="6c69ba22816917ed16ef6991a7c0c848d86cde7071e9f6554ad867b47b268769"
MODEL_SIZE=6022982624
LOCK="/run/lock/gnb-ai-gpu.lock"

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def config(exe,model,deep=False):
    if sys.platform!="linux":raise ValueError("MOSS VoiceGenerator currently requires Linux Vulkan.")
    if not exe or not model:raise ValueError("Choose the reviewed MOSS CLI and existing GGUF file.")
    exe,model=(Path(p).expanduser().resolve() for p in (exe,model))
    if not exe.is_file() or not os.access(exe,os.X_OK) or digest(exe)!=CLI_SHA:
        raise ValueError("The CLI is not the reviewed MOSS Vulkan build.")
    if not model.is_file() or model.stat().st_size!=MODEL_SIZE:
        raise ValueError("Choose the existing MOSS-VoiceGenerator GGUF checkpoint, not another MOSS model.")
    with model.open("rb") as f:
        if f.read(4)!=b"GGUF":raise ValueError("The selected model is not GGUF.")
    if deep and digest(model)!=MODEL_SHA:raise ValueError("The MOSS checkpoint differs from the reviewed artifact.")
    return exe,model

def argv(request,exe,model,output):
    return [str(exe),"--family","moss_voicegen","--model",str(model),"--task","vdes",
            "--backend","vulkan","--device","0","--request-option","instruct="+request["voice_design"],
            "--text",request["text"],"--language",request["language"],"--seed",request["moss_seed"],
            "--metrics","--out",str(output)]

def require_placement(log):
    # Device enumeration does not establish every tensor's placement.
    # The exact reviewed runner is selected explicitly; reject software renderers and reported fallback.
    lines=log.splitlines()
    physical=[s for s in lines if re.search(r"ggml_vulkan:\s*0\s*=\s*AMD Radeon RX 7600 XT\b",s,re.I)
              and not re.search(r"llvmpipe|lavapipe|software",s,re.I)]
    if (len(physical)!=1 or not all(part in lines for part in ("family=moss_voicegen","task=vdes","mode=offline"))
        or re.search(r"fall(?:ing)?\s*back\s+to\s+CPU|(?:backend|weights\.buffer_name)\s*[:=]?\s*CPU\b",log,re.I)):
        raise ValueError("MOSS did not provide the expected physical Vulkan0 evidence.")
    return physical[0]

def execute(request,cancelled,log,timeout,diagnostic_dir):
    import fcntl
    from .native_vulkan import _run_owned, _cancelled
    from .optional_engines import _diagnostic_path
    exe,model=config(request["moss_executable"],request["model_dir"],deep=True)
    before=model.stat()
    out=Path(request["output_path"])
    side=out.with_suffix(".json")
    if side.exists() or side.is_symlink():raise ValueError("Refusing to overwrite an existing voice export receipt.")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pvs-moss-",dir=out.parent) as tmp:
        folder=Path(tmp)
        target=folder/"audio.wav"
        diag=_diagnostic_path("moss-generate",diagnostic_dir) if diagnostic_dir is not None else folder/"moss.log"
        token=os.open(LOCK,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            if not stat.S_ISREG(os.fstat(token).st_mode):raise ValueError("Invalid shared GPU lease file.")
            try:fcntl.flock(token,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as e:raise ValueError("The shared GPU is busy. No CPU fallback.") from e
            now=model.stat()
            if (before.st_size,before.st_mtime_ns,before.st_ino)!=(now.st_size,now.st_mtime_ns,now.st_ino) or digest(exe)!=CLI_SHA:
                raise ValueError("MOSS artifacts changed before launch.")
            _cancelled(cancelled)
            start=time.monotonic()
            if log:log("Generating with the reviewed MOSS Vulkan runner; no CPU fallback.")
            _run_owned(argv(request,exe,model,target),diag,cancelled,min(300,timeout),output_path=target)
        finally:os.close(token)
        placement=require_placement(diag.read_text(encoding="utf8",errors="replace"))
        with wave.open(str(target)) as w:
            if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(24000,1,2) or not 0<w.getnframes()<=24000*300:
                raise ValueError("Expected bounded 24 kHz mono PCM16 output.")
            frames=w.getnframes()
            signal=w.readframes(frames)
            if len(signal)!=frames*2 or not any(signal):
                raise ValueError("MOSS returned missing or silent PCM samples.")
        metadata=folder/"provenance.json"
        metadata.write_text(json.dumps({**request,"text":request["original_text"],
            "duration_seconds":round(time.monotonic()-start,3),
            "runtime":{"backend":"audio.cpp Vulkan0","device_declaration":placement,"model_sha256":MODEL_SHA,
            "cli_sha256":CLI_SHA,"sample_rate":24000,"audio_seconds":frames/24000,
            "placement_limit":"Runtime device evidence, not per-tensor instrumentation.",
            "audio_acceptance":"Review speaker consistency, pauses, and spoken-word completeness by ear."}},
            ensure_ascii=False,indent=2),encoding="utf8")
        _cancelled(cancelled)
        os.link(target,out)
        try: os.link(metadata,side)
        except OSError:
            if out.lstat().st_ino==target.stat().st_ino:out.unlink()
            raise
        return out
