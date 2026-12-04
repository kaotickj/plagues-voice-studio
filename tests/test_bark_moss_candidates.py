import json, os, wave
from pathlib import Path
from types import SimpleNamespace

import pytest
from chatterbox_studio import optional_engines as oe, moss_voicegen as moss

def req(tmp_path):
    return dict(engine="moss",model=oe.ENGINES["moss"]["models"][0],language="English",text="The lantern is lit.",
        voice_design="Warm fictional alto.",moss_seed="1234",moss_executable="/not/executed",
        output_path=str(tmp_path/"result.wav"),model_dir="/not/read",backend="moss_vulkan",device="vulkan",speed=1.0)

def test_moss_optional_request_and_fixed_gpu_command(tmp_path,monkeypatch):
    monkeypatch.setattr(moss,"config",lambda *args,**kw:(Path("/fake/bin"),Path("/fake/model")))
    r=oe.clean_request(req(tmp_path))
    assert oe.clean_request(r)==r
    assert r["voice_path"]=="" and r["voice_design"]=="Warm fictional alto."
    args=moss.argv(r,Path("/fake/bin"),Path("/fake/model"),Path("/fake/out"))
    assert args[args.index("--backend")+1]=="vulkan"
    assert args[args.index("--task")+1]=="vdes"
    assert args[args.index("--device")+1]=="0"
    assert "--ref-audio" not in args

@pytest.mark.parametrize("bad",[
    dict(device="cpu"),dict(backend="python"),dict(speed=1.2),dict(voice_design=""),
    dict(voice_design="one\ntwo"),dict(moss_seed="2147483648"),dict(moss_seed="-1"),
    dict(moss_seed="١٢"),dict(text="--help"),
])
def test_moss_rejects_fallback_or_invalid_fields(tmp_path,monkeypatch,bad):
    monkeypatch.setattr(moss,"config",lambda *args,**kw:(Path("/fake/bin"),Path("/fake/model")))
    with pytest.raises(oe.EngineError):oe.clean_request(req(tmp_path)|bad)

GOOD="ggml_vulkan: 0 = AMD Radeon RX 7600 XT (RADV NAVI33)\nfamily=moss_voicegen\ntask=vdes\nmode=offline\n"

def test_moss_rejects_missing_or_software_placement():
    assert "RX 7600 XT" in moss.require_placement(GOOD)
    for x in (GOOD.replace("AMD Radeon RX 7600 XT","llvmpipe"),GOOD+"backend=CPU\n",
              GOOD+"Falling back to CPU\n",GOOD.replace("task=vdes","task=tts")):
        with pytest.raises(ValueError):moss.require_placement(x)

def test_moss_publishes_only_verified_pcm(tmp_path,monkeypatch):
    from chatterbox_studio import native_vulkan as native
    exe=tmp_path/"cli";exe.write_bytes(b"cli")
    model=tmp_path/"model";model.write_bytes(b"GGUF")
    lock=tmp_path/"lock";lock.touch()
    monkeypatch.setattr(moss,"config",lambda *a,**kw:(exe,model))
    monkeypatch.setattr(moss,"CLI_SHA",moss.digest(exe))
    monkeypatch.setattr(moss,"LOCK",str(lock))
    def render(args,log,event,timeout,output_path):
        log.write_text(GOOD)
        with wave.open(str(output_path),"wb") as f:
            f.setparams((1,2,24000,0,"NONE","not compressed"))
            f.writeframes(b"\x01\x00"*240)
    monkeypatch.setattr(native,"_run_owned",render)
    a=oe.execute_generation(req(tmp_path), "")
    assert a.is_file()
    record=json.loads(a.with_suffix(".json").read_text())
    assert record["runtime"]["backend"]=="audio.cpp Vulkan0"
    with pytest.raises(oe.EngineError,match="overwrite"):oe.execute_generation(req(tmp_path),"")

def test_bark_registry_recognizes_existing_transformers_snapshot(tmp_path):
    for f in ("source-manifest.json","config.json","generation_config.json","tokenizer.json","pytorch_model.bin"):
        (tmp_path/f).touch()
    assert any(p.name=="pytorch_model.bin" for p in oe.bark_model_files(str(tmp_path)))

def test_new_engines_appear_but_do_not_change_other_defaults(tmp_path,monkeypatch):
    from PyQt6.QtWidgets import QApplication,QPlainTextEdit,QWidget
    from chatterbox_studio.engine_lab import EngineLab
    from chatterbox_studio import pvs_library
    app=QApplication.instance() or QApplication([])
    host=QWidget()
    host.storage=tmp_path
    host.editor=QPlainTextEdit()
    host.player=SimpleNamespace(stop=lambda:None)
    host.voices=SimpleNamespace(list_voices=lambda:[],resolve=lambda _:None)
    monkeypatch.setattr(moss,"config",lambda *a,**kw:(Path("/fake/bin"),Path("/fake/model")))
    monkeypatch.setattr(pvs_library,"new_export_directory",lambda _:tmp_path/"exports")
    lab=EngineLab(host)
    assert lab.engine.currentData() not in ("moss","bark")
    lab.engine.setCurrentIndex(lab.engine.findData("bark"))
    assert lab.device.currentData()=="cuda"
    lab.engine.setCurrentIndex(lab.engine.findData("moss"))
    assert lab.device.currentData()=="vulkan" and lab.backend.currentData()=="moss_vulkan"
    assert not lab.moss_design.isHidden() and lab.voice.isHidden()
    lab.moss_design.setText("Fictional alto.")
    lab.text.setPlainText("Read this.")
    req=lab._make_request("moss")
    assert req["voice_design"]=="Fictional alto." and not req["voice_path"]
    lab.engine.setCurrentIndex(lab.engine.findData("qwen3"))
    assert lab.backend.currentData()=="python" and lab.device.findData("cpu")>=0
    lab.close()
    host.close()
