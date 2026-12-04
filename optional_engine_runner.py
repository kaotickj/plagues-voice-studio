"""Out-of-process optional TTS backends. Run with an isolated Python environment.

No optional packages are needed by Plague's Voice Studio itself. Only stdlib
imports take place until the user explicitly requests a probe or generation.
"""
from __future__ import annotations
import json
import hashlib
import os
import shutil
from pathlib import Path
import sys
import traceback
from contextlib import contextmanager, nullcontext
from uuid import uuid4


def stage(text: str) -> None:
    print('[PVS] ' + text, flush=True)

def kokoro_files(directory: str) -> tuple[Path, Path]:
    folder = Path(directory).expanduser()
    model, voices = folder / 'kokoro-v1.0.int8.onnx', folder / 'voices-v1.0.bin'
    if not model.is_file() or not voices.is_file():
        raise RuntimeError('Kokoro model folder must contain kokoro-v1.0.int8.onnx and voices-v1.0.bin.')
    return model, voices


def kokoro_directml_model(source: Path) -> Path:
    """Cache an equivalent padding expression supported by DirectML.

    ConvTranspose output_padding extends the right output boundary. When right
    padding covers that extension, reducing it is algebraically equivalent.
    DirectML rejects the grouped 1-D output_padding used by the official export.
    Learned tensors and the original ONNX file are never modified.
    """
    import onnx
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    cache = source.parent / 'directml'
    destination = cache / f'kokoro-padding-v1-{source_hash[:16]}.onnx'
    manifest = destination.with_suffix('.json')
    if destination.is_file() and manifest.is_file():
        try:
            info = json.loads(manifest.read_text(encoding='utf-8'))
            if (info.get('source_sha256') == source_hash and
                    info.get('graph_sha256') == hashlib.sha256(destination.read_bytes()).hexdigest()):
                return destination
        except (OSError, ValueError):
            pass
    stage('Preparing cached DirectML-compatible padding graph; original weights are preserved')
    model = onnx.load(str(source))
    converted = []
    for node in model.graph.node:
        if node.op_type != 'ConvTranspose':
            continue
        attrs = {a.name: onnx.helper.get_attribute_value(a) for a in node.attribute}
        extra = attrs.get('output_padding', [])
        if not any(extra):
            continue
        rank = len(extra)
        pads = list(attrs.get('pads', [0] * (rank * 2)))
        if attrs.get('auto_pad', b'NOTSET') != b'NOTSET' or 'output_shape' in attrs:
            raise RuntimeError('This Kokoro export has unsupported automatic ConvTranspose padding.')
        if len(pads) != 2 * rank or any(pads[rank+i] < value for i, value in enumerate(extra)):
            raise RuntimeError('This Kokoro export cannot express output_padding as nonnegative right padding.')
        for i, value in enumerate(extra):
            pads[rank+i] -= value
        for attr in list(node.attribute):
            if attr.name in ('pads', 'output_padding'):
                node.attribute.remove(attr)
        node.attribute.append(onnx.helper.make_attribute('pads', pads))
        converted.append(node.name)
    if not converted:
        raise RuntimeError('Kokoro export differs from the tested DirectML graph. Use CPU or the pinned model release.')
    graph = model.SerializeToString(deterministic=True)
    info = {'source_sha256': source_hash, 'graph_sha256': hashlib.sha256(graph).hexdigest(),
            'transform': 'ConvTranspose output_padding to right pads v1', 'converted_nodes': converted}
    cache.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + '.' + uuid4().hex + '.tmp')
    temp_manifest = temporary.with_suffix('.json')
    try:
        temporary.write_bytes(graph)
        temp_manifest.write_text(json.dumps(info, indent=2), encoding='utf-8')
        os.replace(temporary, destination)
        os.replace(temp_manifest, manifest)
    finally:
        temporary.unlink(missing_ok=True)
        temp_manifest.unlink(missing_ok=True)
    return destination


def probe(engine: str, model_dir: str = '') -> dict:
    try:
        stage(f'Checking optional engine {engine} imports')
        if engine == 'qwen3':
            from qwen_tts import Qwen3TTSModel  # noqa: F401
            import torch
            import soundfile  # noqa: F401
        elif engine == 'index25':
            from indextts.infer_v2_5 import IndexTTS2  # noqa: F401
            import torch
        elif engine == 'bark':
            import torch
            import numpy  # noqa: F401
            import soundfile  # noqa: F401
            if is_transformers_bark(model_dir):
                bark_transformers_snapshot(model_dir)
                from transformers import BarkModel, BarkProcessor  # noqa: F401
                if not torch.cuda.is_available():
                    raise RuntimeError('The configured PyTorch GPU is unavailable; no CPU fallback.')
            else:
                bark_offline_setup(model_dir)
                from bark import generate_audio, preload_models  # noqa: F401
        elif engine == 'kokoro':
            from kokoro_onnx import Kokoro  # noqa: F401
            import onnxruntime as ort
            import numpy as np
            import soundfile  # noqa: F401
            if 'DmlExecutionProvider' in ort.get_available_providers():
                import onnx  # noqa: F401; needed to prepare the compatible GPU graph
            _, voices = kokoro_files(model_dir)
            with np.load(str(voices), allow_pickle=False) as pack:
                available = sorted(pack.files)
            required = {'am_michael', 'am_fenrir', 'bm_george', 'af_heart', 'af_bella', 'bf_emma'}
            if not required.issubset(available):
                raise RuntimeError('Kokoro voice pack is missing required preset voices.')
            stage('Kokoro imports and model files checked; synthesis is tested by Generate')
            return {'ready': True, 'runtime': 'ONNX Runtime ' + ort.__version__,
                    'providers': ort.get_available_providers(), 'voices': available}
        else:
            raise RuntimeError('Unknown optional engine')
        stage('Import check finished')
        return {'ready': True, 'torch': torch.__version__,
                'cuda_available': bool(torch.cuda.is_available())}
    except Exception as exc:
        return {'ready': False, 'error': f'{type(exc).__name__}: {exc}'}


def _device(mode: str, torch):
    if mode == 'cuda' and not torch.cuda.is_available():
        raise RuntimeError('CUDA requested but unavailable in this isolated engine.')
    return 'cuda:0' if (mode == 'cuda' or (mode == 'auto' and torch.cuda.is_available())) else 'cpu'


def windows_cpu_tensor_reader() -> None:
    """Use bounded reads instead of Windows copy-on-write checkpoint mappings.

    This process is owned by one optional-engine job. No installed package or
    host process is patched. Install before importing the engine/Transformers so
    their imported safe_open aliases use the same reader.
    """
    if sys.platform != 'win32':
        return
    import inspect
    import safetensors
    import safetensors.torch
    original = safetensors.safe_open
    if getattr(original, '_pvs_pread', False):
        return
    if 'backend' not in inspect.signature(original).parameters:
        raise RuntimeError('Windows CPU loading requires safetensors 0.8.0 or newer in this '
                           'optional engine environment. Rerun the engine setup script; '
                           'the Studio/Chatterbox environment does not need changing.')
    def read_open(*args, **kwargs):
        kwargs['backend'] = 'pread'
        return original(*args, **kwargs)
    read_open._pvs_pread = True
    safetensors.safe_open = read_open
    safetensors.torch.safe_open = read_open
    # Some Torch distributions import Transformers helpers early.
    module = sys.modules.get('transformers.modeling_utils')
    if module is not None and getattr(module, 'safe_open', None) is original:
        module.safe_open = read_open
    stage('Windows CPU checkpoint reader: pread (no whole-file copy-on-write mapping)')


def qwen_model_source(model: str) -> str:
    """Prefer a complete cached snapshot, including processor/tokenizer assets.

    Qwen's processor loader does not forward local_files_only and its tokenizer
    fix otherwise looks up remote model metadata even for cached weights.
    Passing the snapshot directory keeps a complete installation offline.
    """
    if Path(model).is_dir():
        return model
    from huggingface_hub import snapshot_download
    try:
        folder = Path(snapshot_download(repo_id=model, local_files_only=True))
    except (OSError, ValueError):
        return model
    required = ('config.json', 'tokenizer_config.json', 'vocab.json', 'merges.txt',
                'generation_config.json', 'preprocessor_config.json',
                'speech_tokenizer/config.json', 'speech_tokenizer/model.safetensors',
                'speech_tokenizer/preprocessor_config.json')
    if (all((folder/name).is_file() and (folder/name).stat().st_size for name in required)
            and any(p.stat().st_size for p in folder.glob('*.safetensors'))):
        stage('Using cached Qwen model and tokenizer: ' + str(folder))
        return str(folder)
    return model


def qwen_run(req: dict) -> None:
    stage('Importing Qwen3-TTS and PyTorch; this may take some time on CPU')
    import torch
    import soundfile as sf
    device = _device(req.get('device', 'cpu'), torch)
    if device == 'cpu':
        windows_cpu_tensor_reader()
    from qwen_tts import Qwen3TTSModel
    stage(f'Compute device: {device}; PyTorch: {torch.__version__}')
    cache = Path(os.environ.get('HF_HOME', str(Path.home() / '.cache' / 'huggingface')))
    try:
        free_gb = shutil.disk_usage(cache if cache.exists() else Path.home()).free / (1024 ** 3)
        stage(f'Available disk space on model-cache volume: {free_gb:.1f} GiB')
        if free_gb < 2:
            stage('WARNING: Low disk space may prevent model downloads or caching.')
    except OSError:
        pass
    stage('Loading model. First use may download gigabytes of weights from Hugging Face.')
    # Avoid hard-depending on FlashAttention/CUDA in a Windows/AMD installation.
    # Eager attention and fp32 are deliberate compatibility-first defaults on CPU.
    model = Qwen3TTSModel.from_pretrained(
        qwen_model_source(req['model']), device_map=device,
        dtype=torch.bfloat16 if device.startswith('cuda') else torch.float32,
        attn_implementation='eager',
    )
    stage('Model loaded successfully; preparing speaker reference')
    ref_text = req.get('ref_text', '').strip()
    options = {
        'text': req['text'], 'language': req['language'],
        'ref_audio': req['voice_path'],
    }
    if ref_text:
        options['ref_text'] = ref_text
    else:
        # Supported upstream alternative when no exact reference transcript exists.
        options['x_vector_only_mode'] = True
    stage('Generating speech; CPU inference may take several minutes')
    waves, sr = model.generate_voice_clone(**options)
    stage('Generation finished; writing WAV file')
    sf.write(req['output_path'], waves[0], sr, subtype='PCM_16')
    stage('WAV saved successfully')


@contextmanager
def materialized_index_semantic_model(upstream, torch):
    """Worker-local mitigation for a mapped-storage ROCm transfer stall.

    Copy the semantic model's CPU tensors before upstream moves them to GPU.
    Never rewrite checkpoints or installed packages. Restore the upstream alias
    even if model loading fails; preserve weights, dtype and shape.
    """
    original = upstream.Wav2Vec2BertModel

    class MaterializedSemanticModel:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            model = original.from_pretrained(*args, **kwargs)
            stage('Materializing Index semantic weights in CPU memory before GPU transfer')

            def copy_cpu(tensor):
                if tensor.device.type != 'cpu':
                    raise RuntimeError('Semantic materialization expected CPU tensors.')
                return tensor.clone()

            with torch.no_grad():
                model._apply(copy_cpu)
            stage('Index semantic CPU materialization finished; transferring to GPU')
            return model

    upstream.Wav2Vec2BertModel = MaterializedSemanticModel
    try:
        yield
    finally:
        upstream.Wav2Vec2BertModel = original


@contextmanager
def index_reference_conditioning(synthesizer, seconds, torch):
    """Shorten only the diffusion prompt, preserving speaker/style embeddings.

    IndexTTS 2.5 builds its speaker and style embeddings from the original
    reference, then concatenates the diffusion prompt with the generated speech.
    Its caller later removes the *original* prompt length from the result. Pad
    the omitted prefix back onto the result so that removal remains correct.
    The padding is discarded before vocoding, never heard or saved. Keeping this
    adaptation at the diffusion boundary avoids editing upstream packages or
    mutating cached reference tensors; cold runs, new voices, and Fast/Full
    changes all follow exactly the same path.
    """
    synthesizer._pvs_reference_seconds = 0
    synthesizer._pvs_reference_note = ''
    if seconds == 0:
        yield
        return
    try:
        import inspect
        cfm = synthesizer.s2mel.models['cfm']
        original = cfm.inference
        params = tuple(inspect.signature(original).parameters)
        preprocess = synthesizer.cfg.s2mel['preprocess_params']
        sr = int(preprocess['sr'])
        hop = int(preprocess['spect_params']['hop_length'])
        if (params[:6] != ('mu', 'x_lens', 'prompt', 'style', 'f0', 'n_timesteps')
                or (sr, hop) != (22050, 256)):
            raise ValueError('unrecognized diffusion interface')
    except (AttributeError, KeyError, TypeError, ValueError):
        synthesizer._pvs_reference_note = 'Fast reference unavailable with this Index runtime; using full reference.'
        stage(synthesizer._pvs_reference_note)
        yield
        return
    max_frames = max(1, int(seconds * sr / hop))

    def inference(mu, x_lens, prompt, style, f0, n_timesteps, **kwargs):
        full_frames = prompt.shape[-1]
        # Fail back to upstream unchanged for layouts this adapter has not
        # qualified. This never changes device, precision or diffusion steps.
        if (mu.ndim != 3 or prompt.ndim != 3 or mu.shape[0] != 1
                or prompt.shape[0] != 1 or x_lens.numel() != 1
                or mu.shape[1] <= full_frames or f0 is not None):
            synthesizer._pvs_reference_seconds = 0
            synthesizer._pvs_reference_note = 'Fast reference unavailable for this input layout; using full reference.'
            stage(synthesizer._pvs_reference_note)
            return original(mu, x_lens, prompt, style, f0, n_timesteps, **kwargs)
        frames = min(full_frames, max_frames)
        synthesizer._pvs_reference_seconds = seconds
        if frames == full_frames:
            return original(mu, x_lens, prompt, style, f0, n_timesteps, **kwargs)
        shortened = torch.cat((mu[:, :frames, :], mu[:, full_frames:, :]), dim=1)
        result = original(shortened, x_lens - (full_frames - frames),
                          prompt[:, :, :frames], style, f0, n_timesteps, **kwargs)
        if result.ndim != 3 or result.shape[-1] != shortened.shape[1]:
            raise RuntimeError('IndexTTS returned an unsupported diffusion output shape. Choose Full reference.')
        prefix = result.new_zeros((*result.shape[:-1], full_frames - frames))
        return torch.cat((prefix, result), dim=-1)

    cfm.inference = inference
    try:
        stage(f'Using up to {seconds:g}s diffusion reference; original speaker identity preserved')
        yield
    finally:
        cfm.inference = original


def refresh_index_reference(synthesizer, path):
    """Invalidate filename-based upstream caches when a reference is replaced."""
    reference = Path(path).resolve()
    try:
        stat = reference.stat()
        identity = (str(reference), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    except OSError:
        identity = (str(reference), None)
    previous = getattr(synthesizer, '_pvs_reference_identity', None)
    if previous is not None and previous != identity:
        for name in ('cache_spk_cond', 'cache_s2mel_style', 'cache_s2mel_prompt',
                     'cache_spk_audio_prompt', 'cache_mel'):
            setattr(synthesizer, name, None)
    synthesizer._pvs_reference_identity = identity


def index_run(req: dict, synthesizer=None):
    reference_seconds = req.get('reference_seconds', 0)
    if type(reference_seconds) not in (int, float) or reference_seconds not in (0, 5):
        raise ValueError('Choose a 5-second fast reference or the full original reference.')
    stage('Importing IndexTTS and PyTorch')
    import torch
    device = _device(req.get('device', 'cpu'), torch)
    if device == 'cpu':
        windows_cpu_tensor_reader()
    from indextts.infer_v2_5 import IndexTTS2
    root = Path(req['repo']).resolve()
    checkpoints = root / 'checkpoints'
    if not (checkpoints/'config.yaml').is_file() and os.environ.get('PLAGUED_INDEX_CHECKPOINTS'):
        checkpoints = Path(os.environ['PLAGUED_INDEX_CHECKPOINTS'])
    # Keep diagnostic output ahead of the memory-intensive constructor: native
    # extensions can abort Python without raising a catchable exception.
    stage(f'IndexTTS runtime: Python {sys.version.split()[0]}, '
          f'PyTorch {torch.__version__}, device {device}, '
          f'CPU inference threads {torch.get_num_threads()}')
    if synthesizer is None:
        stage('Loading IndexTTS model and checkpoints (conservative backend)')
        mitigation = nullcontext()
        if (device.startswith('cuda')
                and getattr(getattr(torch, 'version', None), 'hip', None)):
            mitigation = materialized_index_semantic_model(sys.modules['indextts.infer_v2_5'], torch)
        with mitigation:
            synthesizer = IndexTTS2(
                cfg_path=str(checkpoints / 'config.yaml'),
                model_dir=str(checkpoints),
                device=device,
                use_bf16=device.startswith('cuda'),
                use_cuda_kernel=False,
                use_deepspeed=False,
                use_accel=False,
                use_torch_compile=False,
                use_qwen_emo=False,
            )
        stage('IndexTTS model initialization finished')
    options = {
        'spk_audio_prompt': req['voice_path'], 'text': req['text'],
        'lang': req['language'], 'output_path': req['output_path'],
        'duration_factor': float(req.get('speed', 1.0)), 'verbose': False,
    }
    emotion = req.get('emotion', 'neutral')
    emotions = ['happy', 'angry', 'sad', 'afraid', 'disgusted', 'melancholic', 'surprised', 'calm']
    emotion_audio = req.get('emotion_audio_path')
    if emotion_audio:
        if not Path(emotion_audio).is_file():
            raise ValueError('Emotion-reference recording is missing.')
        # The UI may overwrite the same recording path between requests.
        # Index caches by filename, so force fresh emotion conditioning.
        synthesizer.cache_emo_cond = None
        synthesizer.cache_emo_audio_prompt = None
        options['emo_audio_prompt'] = str(emotion_audio)
        options['emo_alpha'] = 1.0
    elif emotion in emotions:
        options['emo_vector'] = [0.8 if item == emotion else 0.0 for item in emotions]
    refresh_index_reference(synthesizer, req['voice_path'])
    stage('Generating IndexTTS speech')
    with index_reference_conditioning(synthesizer, reference_seconds, torch):
        synthesizer.infer(**options)
    stage('IndexTTS WAV saved successfully')
    return synthesizer


def kokoro_run(req: dict) -> dict:
    stage('Importing Kokoro and ONNX Runtime')
    import numpy as np
    import onnxruntime as ort
    import soundfile as sf
    from kokoro_onnx import Kokoro
    model, voices = kokoro_files(req['model_dir'])
    mode = req.get('device', 'auto')
    if mode not in ('cpu', 'auto', 'directml'):
        raise ValueError('Choose Kokoro CPU, Auto or DirectML.')
    available = ort.get_available_providers()
    use_gpu = mode == 'directml' or (mode == 'auto' and 'DmlExecutionProvider' in available)
    if use_gpu and 'DmlExecutionProvider' not in available:
        raise RuntimeError('DirectML is not installed in this Kokoro runtime. Run setup_kokoro_windows.ps1 -Backend DirectML or choose CPU.')
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(6, os.cpu_count() or 1)
    options.inter_op_num_threads = 1
    if req.get('profile'):
        options.enable_profiling = True
        options.profile_file_prefix = req['output_path'] + '.profile'
    providers = ['CPUExecutionProvider']
    if use_gpu:
        model = kokoro_directml_model(model)
        # Required by DirectML; graph optimizers also crash on this export.
        options.enable_mem_pattern = False
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        providers = [('DmlExecutionProvider', {'device_id': '0'}), 'CPUExecutionProvider']
    stage(f'Loading Kokoro INT8; ONNX Runtime {ort.__version__}; '
          f'backend {"DirectML GPU" if use_gpu else "CPU"}; CPU threads {options.intra_op_num_threads}')
    session = ort.InferenceSession(str(model), sess_options=options, providers=providers)
    active = session.get_providers()
    if use_gpu and 'DmlExecutionProvider' not in active:
        raise RuntimeError('DirectML session fell back to CPU. Choose CPU explicitly or inspect the runtime diagnostics.')
    stage('Active execution providers: ' + ', '.join(active))
    synthesizer = Kokoro.from_session(session, str(voices))
    preset = req['preset_voice']
    accents = {'am_michael': 'en-us', 'am_fenrir': 'en-us', 'bm_george': 'en-gb',
               'af_heart': 'en-us', 'af_bella': 'en-us', 'bf_emma': 'en-gb'}
    if preset not in accents:
        raise ValueError('Unsupported Kokoro preset voice.')
    stage(f'Generating speech with {preset}, speed {req.get("speed", 1.0):.2f}')
    samples, sample_rate = synthesizer.create(req['text'], voice=preset,
                                             speed=float(req.get('speed', 1.0)), lang=accents[preset])
    samples = np.asarray(samples).reshape(-1)
    if not samples.size or not np.isfinite(samples).all():
        raise RuntimeError('Kokoro returned empty or non-finite audio.')
    profile = {}
    if req.get('profile'):
        path = session.end_profiling()
        counts = {}
        for event in json.loads(Path(path).read_text(encoding='utf-8')):
            provider = event.get('args', {}).get('provider')
            if provider:
                counts[provider] = counts.get(provider, 0) + 1
        profile = {'path': path, 'provider_events': counts}
        if use_gpu and not counts.get('DmlExecutionProvider'):
            raise RuntimeError('Profiling detected no DirectML GPU operations.')
    # Exclusive creation also protects against a file appearing after validation.
    with open(req['output_path'], 'xb') as output:
        sf.write(output, samples, sample_rate, format='WAV', subtype='PCM_16')
    stage(f'Kokoro WAV saved: {len(samples) / sample_rate:.2f}s, {sample_rate} Hz')
    return {'backend': 'directml' if use_gpu else 'cpu', 'providers': active,
            'onnxruntime': ort.__version__, 'model_path': str(model), 'profile': profile}


def bark_offline_setup(directory: str):
    """Use the installed native Suno Bark runtime and existing Large weights.

    Offline flags and a torch-hub download guard are confined to this child.
    No dependency installation, cache copying, or implicit model acquisition.
    """
    if not directory.strip():
        raise RuntimeError('Select an existing Bark Large checkpoint folder.')
    folder = Path(directory).expanduser().resolve()
    if not all((folder / name).is_file() for name in
               ('text_2.pt', 'coarse_2.pt', 'fine_2.pt')):
        raise RuntimeError('Bark Large checkpoint files are missing.')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['SUNO_USE_SMALL_MODELS'] = 'False'
    import torch
    import bark.generation as generation
    generation.CACHE_DIR = str(folder)
    generation.USE_SMALL_MODELS = False

    def no_download(*args, **kwargs):
        raise RuntimeError('Missing cached Bark dependency (e.g. EnCodec or tokenizer). No automatic downloads.')

    generation._download = no_download
    torch.hub.download_url_to_file = no_download
    return generation


def bark_history_prompt(path: str):
    """Read bounded numeric NPZ arrays only; never deserialize a pickle."""
    import numpy as np
    import zipfile
    source = Path(path)
    keys = ('semantic_prompt', 'coarse_prompt', 'fine_prompt')
    if source.suffix.lower() != '.npz' or source.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('Choose a Bark NPZ history prompt below 4 MiB.')
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if (len(entries) != 3 or {entry.filename for entry in entries} !=
                {key + '.npy' for key in keys} or
                sum(entry.file_size for entry in entries) > 4 * 1024 * 1024):
            raise ValueError('Invalid or oversized Bark history prompt archive.')
    with np.load(source, allow_pickle=False) as pack:
        result = {key: pack[key] for key in keys}
    semantic, coarse, fine = (result[key] for key in keys)
    for array, rows, limit in ((semantic, None, 10000), (coarse, 2, 1024), (fine, 8, 1024)):
        if (array.dtype.kind not in 'iu' or not array.size or
                (array.ndim != 1 if rows is None else
                 array.ndim != 2 or array.shape[0] != rows) or
                array.min() < 0 or array.max() >= limit):
            raise ValueError('Bark history prompt contains invalid token shapes or ranges.')
    if coarse.shape[1] != fine.shape[1] or not np.array_equal(coarse, fine[:2]):
        raise ValueError('Bark coarse and fine history codebooks do not match.')
    if abs(coarse.shape[1] / semantic.size - 75 / 49.9) > 0.03:
        raise ValueError('Bark semantic and acoustic history lengths are inconsistent.')
    return result


BARK_SNAPSHOT_REV = '70a8a7d34168586dc5d028fa9666aceade177992'
BARK_MANIFEST_SHA = 'a04a28ec278c0ebaf6e7fe014b6843b00cc545e41b1dd8bc4c62e8d430e5512c'


def is_transformers_bark(directory):
    return bool(directory) and (Path(directory)/'pytorch_model.bin').is_file()


def bark_transformers_snapshot(directory):
    import hashlib
    p=Path(directory).resolve(strict=True)
    m=p/'source-manifest.json'
    raw=m.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BARK_MANIFEST_SHA:
        raise ValueError('Choose the qualified offline Bark Large snapshot and trusted manifest.')
    manifest=json.loads(raw)
    if manifest.get('revision')!=BARK_SNAPSHOT_REV:
        raise ValueError('Unexpected Bark model revision.')
    for name,content in manifest['files'].items():
        if Path(name).name!=name:
            raise ValueError('Invalid Bark snapshot manifest.')
        with (p/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=content['sha256']:
                raise ValueError('Bark snapshot does not match the pinned offline model.')
    return p


def bark_transformers_run(req, history, plan_narration, assemble, trim_edge_silence):
    import numpy as np
    import torch
    import transformers
    from transformers import BarkModel,BarkProcessor
    if req.get('device')!='cuda' or not torch.cuda.is_available():
        raise RuntimeError('This Bark snapshot requires explicit CUDA or ROCm GPU placement; no CPU fallback.')
    if not torch.__version__.startswith('2.10.0') or transformers.__version__!='4.57.3':
        raise RuntimeError('Select the qualified Torch 2.10.0 and Transformers 4.57.3 Bark runtime.')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TORCH_FORCE_WEIGHTS_ONLY_LOAD='1')
    if not Path(req['model_dir']).is_dir():
        raise ValueError('Bark snapshot folder missing.')
    stage('Verifying the pinned offline Bark Large files')
    snapshot=bark_transformers_snapshot(req['model_dir'])
    processor=BarkProcessor.from_pretrained(str(snapshot),local_files_only=True,speaker_embeddings_dict_path=None)
    steps=plan_narration(req['text'],processor.tokenizer)
    # Check all text spans before loading the model, not after partially publishing.
    planned=[]
    for step in steps:
        if step.kind!='speech':continue
        ids=processor.tokenizer.encode(step.text,add_special_tokens=False,truncation=False)
        encoded=processor(step.text,voice_preset=history,return_tensors='pt')
        speaker=encoded.pop('history_prompt')
        if not 0<len(ids)<=256 or encoded.input_ids.shape!=(1,256) or encoded.input_ids[0][encoded.attention_mask[0].bool()].tolist()!=ids:
            raise ValueError('Bark processor truncated or changed the planned text.')
        if set(speaker)!=set(history) or any(not np.array_equal(speaker[k].numpy(),v) for k,v in history.items()):
            raise ValueError('Bark processor changed the selected history.')
        planned.append((step.text,encoded,speaker))
    device=torch.device('cuda:0')
    stage('Loading Bark Large on the selected GPU')
    model=BarkModel.from_pretrained(str(snapshot),local_files_only=True,use_safetensors=False,
                                   weights_only=True,dtype=torch.float32).to(device).eval()
    params=list(model.parameters())
    if not params or not all(p.device==device for p in params) or model.generation_config.sample_rate!=24000:
        raise RuntimeError('Bark GPU placement or sample rate could not be verified.')
    source=iter(planned)
    trimmed_frames=0
    def generate(text):
        nonlocal trimmed_frames
        expected,encoded,speaker=next(source)
        if text!=expected:raise ValueError('Bark narration plan changed.')
        kwargs=dict(encoded.to(device))
        kwargs['history_prompt']={k:v.to(device=device,dtype=torch.long) for k,v in speaker.items()}
        with torch.inference_mode():
            audio=model.generate(**kwargs,semantic_temperature=.7,coarse_temperature=.7,fine_temperature=.5)
        if audio.device!=device or audio.ndim!=2 or audio.shape[0]!=1:
            raise RuntimeError('Bark audio placement or shape did not match the GPU request.')
        data=audio[0].detach().cpu().numpy()
        if not data.size or not np.isfinite(data).all():raise RuntimeError('Bark returned invalid audio.')
        trimmed = trim_edge_silence(data, 24000)
        trimmed_frames += data.size - trimmed.size
        return trimmed
    with open(req['output_path'],'xb') as output:
        assemble(output,steps,24000,generate,stage)
    return {'backend':'transformers.BarkModel','device':str(device),'model_revision':BARK_SNAPSHOT_REV,
            'sample_rate':24000,'speech_segments':len(planned),'edge_silence_removed_frames':trimmed_frames,'history_format':'npz','torch':torch.__version__}


def bark_run(req: dict) -> dict:
    # The optional interpreter runs with -I. Use the same owned sources
    # shipped for isolated children by ChatterboxStudio.spec.
    base = Path(__file__).resolve().parent
    sources = base / 'rocm_source'
    sys.path.insert(0, str(sources if sources.is_dir() else base / 'src'))
    from chatterbox_studio.bark_planning import plan_bark_narration
    from chatterbox_studio.audio_assembly import trim_generated_edge_silence, write_narration_wav
    history = bark_history_prompt(req['voice_path'])
    if is_transformers_bark(req['model_dir']):
        return bark_transformers_run(req,history,plan_bark_narration,write_narration_wav,trim_generated_edge_silence)
    generation = bark_offline_setup(req['model_dir'])
    import torch
    from bark import SAMPLE_RATE, generate_audio, preload_models
    device = _device(req.get('device', 'cpu'), torch)
    use_gpu = device.startswith('cuda')
    stage('Loading existing Bark Large checkpoints; offline only')
    preload_models(text_use_gpu=use_gpu, coarse_use_gpu=use_gpu,
                   fine_use_gpu=use_gpu, codec_use_gpu=use_gpu,
                   text_use_small=False, coarse_use_small=False, fine_use_small=False)
    tokenizer = generation.models['text']['tokenizer']
    steps = plan_bark_narration(req['text'], tokenizer)

    trimmed_frames = 0
    def generate(chunk):
        nonlocal trimmed_frames
        audio = generate_audio(chunk, history_prompt=history, silent=True)
        trimmed = trim_generated_edge_silence(audio, SAMPLE_RATE)
        trimmed_frames += audio.size - trimmed.size
        return trimmed

    with open(req['output_path'], 'xb') as output:
        write_narration_wav(output, steps, SAMPLE_RATE, generate, stage)
    stage('Bark WAV saved')
    return {'backend': 'native-suno-bark', 'device': device,
            'sample_rate': SAMPLE_RATE, 'checkpoint_dir': str(generation.CACHE_DIR),
            'speech_segments': sum(step.kind == 'speech' for step in steps),
            'edge_silence_removed_frames': trimmed_frames,
            'history_format': 'npz', 'torch': torch.__version__}


def main(argv: list[str]) -> int:
    if len(argv) in (3, 4) and argv[1] == '--probe':
        result = probe(argv[2], argv[3] if len(argv) == 4 else '')
        print(json.dumps(result))
        return 0 if result.get('ready') else 1
    if len(argv) != 4 or argv[1] != '--run':
        print('Usage: optional_engine_runner.py --probe <qwen3|index25|kokoro|bark> [model-folder] OR --run request.json result.json', file=sys.stderr)
        return 2
    request_path, response_path = Path(argv[2]), Path(argv[3])
    try:
        req = json.loads(request_path.read_text(encoding='utf-8'))
        runtime = {}
        if req['engine'] == 'qwen3':
            qwen_run(req)
        elif req['engine'] == 'index25':
            index_run(req)
        elif req['engine'] == 'kokoro':
            runtime = kokoro_run(req)
        elif req['engine'] == 'bark':
            runtime = bark_run(req)
        else:
            raise ValueError('Unknown engine')
        result = {'ok': True, 'runtime': runtime}
        code = 0
    except BaseException:
        result = {'ok': False, 'error': traceback.format_exc()}
        stage('Generation failed; traceback follows')
        print(result['error'], flush=True)
        code = 1
    response_path.write_text(json.dumps(result, indent=2), encoding='utf-8')
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv))
