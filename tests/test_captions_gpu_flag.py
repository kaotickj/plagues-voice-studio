import importlib.util
from pathlib import Path
import unittest
p = Path(__file__).resolve().parents[1] / 'plugins/captions/captions_core.py'
s = importlib.util.spec_from_file_location('captions_core_gpu_test', p)
m = importlib.util.module_from_spec(s)
import sys
sys.modules[s.name] = m
s.loader.exec_module(m)
class GpuFlagTest(unittest.TestCase):
    def test_vulkan_recognition_does_not_disable_gpu(self):
        args = m.whisper_args(Path('model.bin'), Path('input.wav'), Path('draft'), 'en')
        self.assertNotIn('-ng', args)
        self.assertNotIn('--no-gpu', args)
        self.assertEqual(args[:4], ['-m', 'model.bin', '-f', 'input.wav'])
        self.assertIn('-nf', args)
if __name__ == '__main__': unittest.main()
