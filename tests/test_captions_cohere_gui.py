"""The optional Cohere choice does not replace the existing default."""
import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt6.QtWidgets import QApplication

PLUGIN=Path(__file__).resolve().parents[1]/'plugins/captions'
PACKAGE='captions_cohere_gui_test_package'
pkg=types.ModuleType(PACKAGE);pkg.__path__=[str(PLUGIN)];sys.modules[PACKAGE]=pkg
spec=importlib.util.spec_from_file_location(PACKAGE+'.entry',PLUGIN/'entry.py')
entry=importlib.util.module_from_spec(spec);sys.modules[spec.name]=entry;spec.loader.exec_module(entry)


class CohereGuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_optional_selection_overrides_fast_only_when_checked(self):
        context=types.SimpleNamespace(parent=None,can_generate=lambda:False)
        with patch.object(entry.core,'fast_runtime',return_value=(Path('/python'),Path('/site'),Path('/model'))),patch.object(entry.core,'cohere_runtime',return_value=(Path('/handy'),'cohere-model')),patch.object(entry.core,'ctc_runtime',return_value=None),patch.object(entry.core,'runtime_defaults',return_value=('whisper','whisper-model')):
            widget=entry.Captions(context)
            self.assertTrue(widget.uses_fast())
            self.assertFalse(widget.uses_cohere())
            widget.cohere.setChecked(True)
            self.assertTrue(widget.uses_cohere())
            self.assertFalse(widget.uses_fast())
            self.assertFalse(widget.fast.isEnabled())
            self.assertFalse(widget.engine.isEnabled())
            widget.cohere.setChecked(False)
            self.assertTrue(widget.uses_fast())
            widget.deleteLater()


if __name__=='__main__':unittest.main()
