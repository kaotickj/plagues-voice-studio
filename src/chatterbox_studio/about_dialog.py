"""Branded, non-modal About / Credits dialog.

A persistent child of MainWindow, intentionally no nested exec() and no
heavy model imports. All art is scaled once for cheap repeated opens.
"""
from __future__ import annotations
import platform
import sys
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)
from . import __version__
from .paths import bundled_models_dir, canonical_data_dir


def _assets(name: str) -> Path:
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
    return root / 'assets' / name


def diagnostics_text() -> str:
    """Unprivileged local diagnostic info, nothing identifying or secret."""
    from .model_downloads import MODELS, has_required_files, installed_model_directory
    from .optional_engines import ENGINES
    installed = bundled_models_dir()
    models = ('nano', 'turbo', 'english', 'multilingual-v3')
    state = []
    for model in models:
        folder = installed_model_directory(canonical_data_dir(), MODELS[model])
        if folder is None and has_required_files(installed / model, MODELS[model]):
            folder = installed / model
        state.append(f'  {model}: {"installed local weights at " + str(folder) if folder else "complete local weights not found"}')
    return '\n'.join([
        "Plague's Voice Studio", f'Version: {__version__}',
        f'Platform: {platform.system()} {platform.release()}',
        f'Python: {platform.python_version()}',
        f'Frozen executable: {bool(getattr(sys, "frozen", False))}',
        'Chatterbox choices: ' + ', '.join(MODELS[k].label for k in models) + '.',
        'Supported optional choices (not an installation check):',
        *(f'  {engine["label"]}: {", ".join(engine["models"])}' for engine in ENGINES.values()),
        'Existing shared/legacy/bundled Chatterbox model checks:', *state,
        'Core Chatterbox supports Torch CPU/GPU and explicit external AMD ROCm; core Vulkan is unsupported.',
        'External ROCm uses its own approved Python/overlay and must prove HIP GPU execution for each recording.',
        'Note: arbitrary Hub caches are not enumerated. Do not include personal voice files in bug reports.',
    ])


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('plagues_about_dialog')
        self.setWindowTitle("About Plague's Voice Studio")
        self.setWindowIcon(QIcon(str(_assets('plagues-voice-studio-icon.png'))))
        self.setModal(False)
        self.setMinimumSize(500, 540)
        self.resize(620, 690)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(12)

        card = QFrame()
        card.setObjectName('heroCard')
        hero = QHBoxLayout(card)
        hero.setContentsMargins(16, 14, 16, 14)
        logo = QLabel()
        logo.setObjectName('about_logo')
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image = QPixmap(str(_assets('plagues-voice-studio-logo.png')))
        if not image.isNull():
            logo.setPixmap(image.scaled(170, 170, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
        logo.setFixedSize(180, 180)
        hero.addWidget(logo)
        heading = QVBoxLayout()
        heading.addStretch()
        title = QLabel("PLAGUE'S\nVOICE STUDIO")
        title.setObjectName('sectionTitle')
        title.setWordWrap(True)
        heading.addWidget(title)
        subtitle = QLabel('LOCAL VOICE PRODUCTION\nNarration  •  Games  •  Radio')
        subtitle.setObjectName('mutedText')
        subtitle.setWordWrap(True)
        heading.addWidget(subtitle)
        heading.addStretch()
        hero.addLayout(heading, 1)
        outer.addWidget(card)

        info = QHBoxLayout()
        byline = QLabel(f'<b>Created by Kaotick Jay</b>  |  Version {__version__}')
        byline.setTextFormat(Qt.TextFormat.RichText)
        info.addWidget(byline)
        info.addStretch()
        outer.addLayout(info)

        tabs = QTabWidget()
        tabs.setObjectName('about_tabs')
        self.overview = QTextBrowser()
        self.overview.setOpenExternalLinks(True)
        self.overview.setHtml('''<h3>What it does</h3>
<p><b>Narration Studio</b> offers Chatterbox speech, script markup, batch jobs and
WAV/MP3 export. <b>Voice Engines</b> offers Qwen3-TTS, IndexTTS 2.5, Kokoro,
experimental Bark Large and experimental MOSS VoiceGenerator. Optional models
and runtimes are installed separately.</p>
<p><b>Export Library</b> plays recordings and saves separate WAV copies with effects.
<b>Speak As</b> also supports optional Seed-VC conversion. Bethesda export uses
separately supplied external utilities on Windows or through Wine on Linux,
where qualified. It does not edit game dialogue plugins.</p>
<h3>Updates</h3><p>Select <b>Check for updates</b> in the main window to compare your version with the official GitHub stable releases. Update checks are optional. Voice Studio does not download or install updates itself and does not upload scripts, recordings or voice profiles.</p><h3>Our approach</h3><p>Local-first voice production, clear engine choices,
reusable creative workflows, previewable exports and respect for speaker permission.
An initial model download may require an internet connection.</p>
<p>© 2026 Kaotick Jay. Original application.</p>''')
        tabs.addTab(self.overview, 'Overview')

        self.credits = QTextBrowser()
        self.credits.setObjectName('about_credits')
        self.credits.setAccessibleName('Credits and Licenses')
        self.credits.setOpenExternalLinks(True)
        self.credits.document().setDocumentMargin(14)
        self.credits.document().setDefaultStyleSheet(
            'h2 { margin-top: 0px; } h3 { margin-top: 14px; } p { margin-bottom: 9px; }')
        self.credits.setHtml("""<h2>Credits &amp; Licenses</h2>
<p><b>Created by Kaotick Jay.</b> The original application source is MIT.
The distributed GUI binary is GPL v3; PyQt6 and third-party terms still apply.
<a href="https://github.com/kaotickj/plagues-voice-studio/blob/main/BINARY_LICENSE.md">Application licensing</a> ·
<a href="https://github.com/kaotickj/plagues-voice-studio/blob/main/THIRD_PARTY_NOTICES.md">Full third-party notices</a></p>
<h3>Narration Studio</h3>
<p><b>Resemble AI Chatterbox:</b> Nano, Turbo, Original English and Multilingual V3.
MIT source; see the separately distributed model cards. Upstream watermarking is retained.
<a href="https://github.com/resemble-ai/chatterbox">Chatterbox upstream</a></p>
<h3>Voice Engines</h3>
<p><b>Qwen3-TTS:</b> Qwen team, 12 Hz Base 0.6B and Base 1.7B.
See the <a href="https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base">0.6B</a> and
<a href="https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base">1.7B model cards</a>
and <a href="https://github.com/QwenLM/Qwen3-TTS">runtime source</a>.</p>
<p><b>IndexTTS 2.5:</b> IndexTeam and Bilibili. Check the
<a href="https://huggingface.co/IndexTeam/IndexTTS-2.5/blob/main/LICENSE">Bilibili Model Use License</a>.</p>
<p><b>Kokoro-82M:</b> hexgrad and contributors; the
<a href="https://huggingface.co/hexgrad/Kokoro-82M">upstream weights</a> declare Apache 2.0.
<a href="https://github.com/thewh1teagle/kokoro-onnx">kokoro-onnx</a> is MIT.
ONNX Runtime and eSpeak NG retain their own terms.</p>
<p><b>Bark Large:</b> Suno, experimental. MIT
<a href="https://github.com/suno-ai/bark">source</a> and
<a href="https://huggingface.co/suno/bark">checkpoint</a>. Bark uses encoded history presets,
not raw reference WAVs.</p>
<p><b>MOSS VoiceGenerator:</b> OpenMOSS Team, experimental. Its
<a href="https://huggingface.co/OpenMOSS-Team/MOSS-VoiceGenerator">original model</a> declares Apache 2.0.
The Linux Vulkan integration uses a separately supplied
<a href="https://huggingface.co/audio-cpp/audio.cpp-gguf/tree/main/MOSS-VoiceGenerator-GGUF">GGUF conversion</a>
and <a href="https://github.com/0xShug0/audio.cpp">audio.cpp</a> runtime.
Check their exact terms separately; neither is bundled.</p>
<h3>Other tools and permissions</h3>
<p><b>Speak As:</b> Optional <a href="https://github.com/Plachtaa/seed-vc">Seed-VC</a> is installed separately.
<b>Bethesda export:</b> Creation Kit, FaceFX and xWMA tools are user-supplied, not redistributed.</p>
<p>Voice Studio is an independent application. Model and runtime terms are separate.
Only use voices and recordings you have permission to use.</p>""")
        tabs.addTab(self.credits, 'Credits && Licenses')

        diagnostics = QWidget()
        diagnostics_layout = QVBoxLayout(diagnostics)
        diagnostics_layout.setContentsMargins(10, 12, 10, 8)
        note = QLabel('Copy a short environment summary when reporting a bug. No voice recordings are included.')
        note.setWordWrap(True)
        diagnostics_layout.addWidget(note)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setObjectName('about_diagnostics')
        self.diagnostics.setPlainText(diagnostics_text())
        diagnostics_layout.addWidget(self.diagnostics, 1)
        copy = QPushButton('Copy diagnostics')
        copy.clicked.connect(self._copy_diagnostics)
        diagnostics_layout.addWidget(copy)
        tabs.addTab(diagnostics, 'Diagnostics')
        outer.addWidget(tabs, 1)

        footer = QHBoxLayout()
        footer.addWidget(QLabel('Plague’s Voice Studio  •  Independent local production'))
        footer.addStretch()
        close = QPushButton('Close')
        close.setObjectName('primary')
        close.setDefault(True)
        close.clicked.connect(self.close)
        footer.addWidget(close)
        outer.addLayout(footer)

    def _copy_diagnostics(self):
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.diagnostics.toPlainText())
