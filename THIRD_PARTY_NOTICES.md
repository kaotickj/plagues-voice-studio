# Third-party notices

Plague's Voice Studio was created by Kaotick Jay. It is an independent graphical frontend, not an official Resemble AI product.

Windows and Linux GUI binary distribution terms and source directions are in
BINARY_LICENSE.md; the complete GPL v3 text is included in LICENSES/GPL-3.0.txt.
The original application source license remains MIT.

- **Chatterbox** by Resemble AI: MIT-licensed source, audio watermarking retained.
  https://github.com/resemble-ai/chatterbox
- **Chatterbox model weights** (Nano, Turbo, Original English, Multilingual V3): distributed separately by Resemble AI via Hugging Face.
  Review license/model cards and usage conditions before redistributing bundles.
- **spacy-pkuseg**, by ExplosionAI and the pkuseg authors: MIT source,
  https://github.com/explosion/spacy-pkuseg . Chatterbox Multilingual's Chinese
  segmenter model is installed separately from the upstream v0.0.26 release;
  its Cangjie mapping comes from the ResembleAI/chatterbox model repository.
  The standard slim package excludes these model/data assets. Full-offline
  redistribution requires reviewing their upstream model/data terms.
- **PyTorch**: BSD-style license, https://pytorch.org/
- **PyQt6**: GPL v3 or commercial licensing, https://www.riverbankcomputing.com/software/pyqt/
  IMPORTANT: This project is distributed as GPL-compatible source when using GPL PyQt6;
  distributing closed-source binaries requires appropriate PyQt6 commercial licensing.
- **FFmpeg binary via imageio-ffmpeg**: governed by the specific packaged FFmpeg build
  license (may be LGPL or GPL); review and supply notices/source offers as required.

Before distributing a binary, review licenses for all bundled libraries and model weights.
The example installer copies this notice; it is not a complete legal compliance audit.

### Optional Bethesda voice-export integration (v0.2.1)

- WMAEncodeRS: MIT license, https://github.com/MSIVST/WMAEncodeRS . NOT BUNDLED. Uses Windows Media runtime.
- Nukem9 FaceFXWrapper: https://github.com/Nukem9/FaceFXWrapper . NOT BUNDLED. Its license expressly acknowledges use of Bethesda Creation Kit code and subject matter; do not presume the entire compiled tool is freely redistributable.
- Bethesda `FonixData.cdf`, Creation Kit, `LipGenerator.exe` and `xwmaencode.exe`: Bethesda-controlled assets and tools; NOT BUNDLED. Installed locally by the end user. The official LipGenerator backend is limited to Fallout 4.
- Optional clean-room OpenFaceFX: https://github.com/OpenFaceFX/OpenFaceFX (MIT); its Bethesda LIP writer remains experimental, no in-game verification and no Fallout 4 support as of this review. Not used or bundled.
- `.fuz` packing implementation and test code are original Python source distributed with this project.
- Linux runs these separately installed Windows tools using the user's selected
  Wine executable and dedicated prefix. Wine/Proton and proprietary codec DLLs
  are not added to the application bundle. See [BETHESDA_LINUX.md](BETHESDA_LINUX.md)
  for setup, official acquisition links and compatibility limits.
- This list describes the standard package configuration, not every historical
  or customized portable bundle. The Windows host does include the previously
  documented imageio FFmpeg executable under its applicable GPL terms; Linux
  deliberately uses system FFmpeg. See `BINARY_LICENSE.md` and the November 2026
  bundle-evidence review in `BETHESDA_VOICE_EXPORT_RESEARCH.md`.


### Optional speech engines

- **Qwen3-TTS**, developed by Qwen/Alibaba, https://github.com/QwenLM/Qwen3-TTS . Separate terms apply to the runtime and [0.6B Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) and [1.7B Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) models; not included in the host package. Optional explicit installation by the user.
- **IndexTTS 2.5**, developed by IndexTTS upstream, https://github.com/index-tts/index-tts . Code/models are released under the Bilibili Model Use License Agreement; read the official LICENSE and DISCLAIMER. Not bundled. An optional setup script requires the user's license review acknowledgement.
- **Bark Large**, by Suno: [MIT source](https://github.com/suno-ai/bark) and
  [MIT checkpoint](https://huggingface.co/suno/bark). The separate runtime,
  model files and encoded history presets are not bundled.
- **MOSS VoiceGenerator**, by OpenMOSS Team: the [original model](https://huggingface.co/OpenMOSS-Team/MOSS-VoiceGenerator)
  declares Apache 2.0. Linux Vulkan integration uses a separately supplied
  [GGUF conversion](https://huggingface.co/audio-cpp/audio.cpp-gguf/tree/main/MOSS-VoiceGenerator-GGUF)
  and [audio.cpp runtime](https://github.com/0xShug0/audio.cpp). Consult the exact
  artifact terms separately. Neither is bundled.
- The optional-engine subprocess runners are original integration code; they do not confer any licensing or redistribution rights to the upstream packages, models or generated output.

### Optional Kokoro speech engine

- **Kokoro-82M**, by hexgrad and contributors: Apache License 2.0 weights,
  https://huggingface.co/hexgrad/Kokoro-82M . Model and prepared voice embeddings
  are installed separately, outside the application bundle.
- **kokoro-onnx**, by thewh1teagle and contributors: MIT,
  https://github.com/thewh1teagle/kokoro-onnx . Optional isolated runtime.
- **ONNX Runtime**: MIT, https://github.com/microsoft/onnxruntime .
- **eSpeak NG**: GPL v3 or later, https://github.com/espeak-ng/espeak-ng .
  Phonemization in the separate Kokoro runtime uses phonemizer and
  espeakng-loader; these packages are not bundled with Voice Studio.

### Promotional Writer plugin

- Local writing inference uses a separately downloaded **llama.cpp** runtime:
  https://github.com/ggml-org/llama.cpp . Runtime and model files are not bundled
  with the source plugin. The setup UI exposes the upstream project/model links.
- Optional text models are community GGUF releases of **Gemma The Writer Mighty
  Sword 9B** (https://huggingface.co/DavidAU/Gemma-The-Writer-Mighty-Sword-9B-GGUF)
  and **Qwen3 4B Instruct**
  (https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF).
  Review the respective upstream model terms; speech model downloads are separate.
- Plugin integration and copywriting recipes: Kaotick Jay / Plagued Mods.
  The themed DJ Writer standalone is not part of the generic host plugin bundle.

### DJ Writer optional wiki reference lookup

DJ Writer can fetch article introductions from the Independent Fallout Wiki
(https://fallout.wiki/). Wiki reference text is downloaded only on lookup and
cached in the user's DJ Writer data directory; it is not bundled in the host
or standalone package. Cached entries retain source URLs, revision IDs,
contributor attribution and the site's reported license metadata (currently
Creative Commons Attribution-ShareAlike 4.0). Review the linked source/history
and license when reusing reference prose. Original curated notes in the writer
are concise factual summaries with source links. Generated drafts are never
silently promoted to wiki facts or saved reference entries.

### Optional Seed-VC Speak As conversion

- **Seed-VC** by Plachta and contributors: the reviewed upstream source at
  `51383efd921027683c89e5348211d93ff12ac2a8` carries GNU GPL version 3,
  https://github.com/Plachtaa/seed-vc . The pinned **Plachta/Seed-VC** model card
  declares GPL-3.0. Runtime source, environments and weights are installed
  separately and are **not bundled** with Voice Studio.
- The selected **V1 F0-auto** profile also uses **openai/whisper-small** and
  **funasr/campplus** (pinned model cards declare Apache-2.0),
  **nvidia/bigvgan_v2_44khz_128band_512x** (MIT, full NVIDIA license supplied), and
  **rmvpe.pt** from **lj1995/VoiceConversionWebUI** (pinned card declares MIT).
  See [SEED_VC.md](SEED_VC.md) for exact revisions, source links, hashes and the
  limits of this metadata-based model-license review.
- The original subprocess adapter invokes the separately installed upstream
  inference API; no upstream inference implementation or model weights are
  copied into the application package. The original integration source remains
  MIT; the GUI binary's GPLv3 distribution terms in `BINARY_LICENSE.md` remain
  applicable. Neither license grants rights to the upstream models or recordings.
- This architecture and notice are not a full legal compliance audit or clearance
  to redistribute a combined runtime/model bundle. Review the exact dependencies,
  modifications, notices and corresponding-source obligations before doing so.
