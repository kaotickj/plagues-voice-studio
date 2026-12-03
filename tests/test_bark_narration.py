"""Exercise the isolated Bark request path with deterministic tokens and PCM."""
import json
from pathlib import Path
import sys

import numpy as np
import pytest
import soundfile as sf

from chatterbox_studio import optional_engines as engines
from chatterbox_studio.bark_planning import plan_bark_narration


class ByteTokenizer:
    def encode(self, text, *, add_special_tokens):
        assert add_special_tokens is False
        return text.encode('utf-8')


def test_exact_token_boundary_and_overflow():
    full = 'é' * 128
    assert [s.text for s in plan_bark_narration(full, ByteTokenizer())] == [full]
    steps = plan_bark_narration(full + 'a', ByteTokenizer())
    assert [s.text for s in steps if s.kind == 'speech'] == [full, 'a']
    assert steps[1].pause_ms == 180


def test_cue_crossing_character_boundary():
    cue = '[clears throat]'
    steps = plan_bark_narration('x' * 235 + ' ' + cue + ' Hello.', ByteTokenizer())
    assert [s.text for s in steps if s.kind == 'speech'] == ['x' * 235, cue + ' Hello.']


@pytest.fixture
def bark_request(tmp_path, monkeypatch):
    # The same -I child and runner as Engine Lab. Replace only Bark and its assets.
    real_runner = engines.runtime_script_path()
    shim = tmp_path / 'mock_runtime.py'
    shim.write_text(f"""import runpy, sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
runner = runpy.run_path({str(real_runner)!r})
def generate(text, history_prompt, silent):
    assert silent and history_prompt['semantic_prompt'].size == 2
    assert len(text.encode()) <= 256 and len(text) <= 240
    with Path({str(tmp_path / 'calls.txt')!r}).open('a') as log:
        print(text, file=log)
    if text == 'fail':
        raise ValueError('synthetic late failure')
    return np.full(8, 0.5, dtype=np.float32)
tokenizer = SimpleNamespace(encode=lambda t, *, add_special_tokens: t.encode())
generation = SimpleNamespace(models={{'text': {{'tokenizer': tokenizer}}}}, CACHE_DIR='mock')
runner['bark_run'].__globals__['bark_offline_setup'] = lambda _: generation
sys.modules['torch'] = SimpleNamespace(__version__='mock')
sys.modules['bark'] = SimpleNamespace(SAMPLE_RATE=1000, generate_audio=generate,
                                      preload_models=lambda **kwargs: None)
sys.exit(runner['main'](sys.argv))
""")
    monkeypatch.setattr(engines, 'runtime_script_path', lambda: shim)
    for name in ('text_2.pt', 'coarse_2.pt', 'fine_2.pt'):
        (tmp_path / name).touch()
    prompt = tmp_path / 'preset.npz'
    np.savez(prompt, semantic_prompt=np.zeros(2, dtype=int), coarse_prompt=np.zeros((2, 3), dtype=int),
             fine_prompt=np.zeros((8, 3), dtype=int))
    return dict(engine='bark', language='English', model='suno/bark-large', device='cpu',
                model_dir=str(tmp_path), voice_path=str(prompt), output_path=str(tmp_path / 'render.wav'))


def test_engine_lab_to_assembled_wav(bark_request, tmp_path):
    script = 'é' * 128 + 'a[pause:30ms][volume:0.5][laughs] Again.[/volume]'
    path = engines.execute_generation(dict(bark_request, text=script), sys.executable)
    assert (tmp_path / 'calls.txt').read_text().splitlines() == ['é' * 128, 'a', '[laughs] Again.']
    samples, rate = sf.read(path)
    assert rate == 1000
    expected = np.repeat([0.5, 0, 0.5, 0, 0.25], [8, 180, 8, 30, 8])
    np.testing.assert_array_equal(samples, expected)
    metadata = json.loads(path.with_suffix('.json').read_text())
    assert metadata['original_text'] == script
    assert metadata['runtime']['speech_segments'] == 3


@pytest.mark.parametrize('script, expected_calls', [
    ('Ready.[pause:10ms][' + 'é' * 130 + ']', []),
    ('Ready.[pause:10ms]fail', ['Ready.', 'fail']),
])
def test_failed_plan_or_render_preserves_export_directory(bark_request, tmp_path, script, expected_calls):
    with pytest.raises(engines.EngineError, match='cannot fit|synthetic late failure'):
        engines.execute_generation(dict(bark_request, text=script), sys.executable)
    calls = tmp_path / 'calls.txt'
    assert (calls.read_text().splitlines() if calls.exists() else []) == expected_calls
    assert not list(tmp_path.glob('*.wav'))
    assert not list(tmp_path.glob('pvs-engine-*'))
    assert not (tmp_path / 'render.json').exists()
