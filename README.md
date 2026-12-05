# Plague’s Voice Studio

**Local AI voice production for narration, character dialogue, game modding, and audio research.** Created by **Kaotick Jay**.

## Watch the showcase

| Available public package | Status and source boundary |
| --- | --- |
| [Windows RC1 setup EXE](https://github.com/kaotickj/plagues-voice-studio/releases/download/v1.0.0rc1/PlaguesVoiceStudio-Setup-1.0.0rc1.exe) | Existing Windows installer from the RC1 source; does not contain the newer RC4/Speak As work. |
| Windows slim portable ZIP | Available on the [RC1 release page](https://github.com/kaotickj/plagues-voice-studio/releases/tag/v1.0.0rc1); keep its full extracted directory intact. |
| Linux RC1 portable and Debian amd64 package | Listed on that release page with their own Linux checksums/build information; added after the original Windows tag and qualified separately. |
| Current RC4 development installers | Matching final Windows/Linux build and acceptance are still pending; source publication does not create installer assets. |

Verify each download against its release's checksum manifest. Installers omit
model weights and optional engine runtimes. Use [Linux instructions](LINUX.md),
[detailed IndexTTS setup](INDEXTTS_INSTALLATION.md), and the
[wiki capability matrix](https://github.com/kaotickj/plagues-voice-studio/wiki/Supported-Versions)
for platform-specific requirements. The
[separate DJ Writer Windows release](https://github.com/kaotickj/plagues-voice-studio/releases/tag/dj-writer-v0.9.3)
is a companion application, not a Voice Studio installer.

**Release readiness:** Debian evidence includes real Original English
Chatterbox/IndexTTS GPU speech, Linux Bethesda real-tool exports, and bounded
Seed-VC trials. Those results do not establish all engines, hardware, native
Windows/in-game acceptance, or live-microphone quality. The separate RC4
variants, final platform packages and supported runtime/microphone checks still
need reconciliation and qualification. See [current release gates](RELEASE_READINESS.md),
[Speak As](SPEAK_AS.md), [Seed-VC evidence](SEED_VC.md), and
[Bethesda qualification](BETHESDA_RELEASE_CHECK.md). Historical
[RC2](RELEASE_NOTES_1.0.0rc2.md) and [RC1 notes](RELEASE_NOTES_1.0.0rc1.md)
retain their version-specific evidence.

**Long Text Batch:** open **Plugins → Long Text Batch** and paste a manuscript, open
a UTF-8 text file, or copy the Narration Studio editor. In Narration Studio choose
a Chatterbox model, voice, output format and explicit GPU processor first. Preview
the numbered parts, then choose **Add to queue** or **Generate this batch**. The
latter runs only those parts. Outputs are ordered `part-001`, `part-002`, etc. in
one new folder. Select **Single audio file** before preview to save
one joined WAV or MP3 instead. The join uses the finished audio and does not run
the model again. It removes intermediate WAVs only after the joined recording
is saved. Compatible external ROCm parts share one loaded model. It keeps the
original manuscript untouched and carries narration
directives across part boundaries. Cancel from the Queue tab; finished audio stays
on disk and unstarted parts stay queued. External ROCm limits each prepared part to
1,000 characters.

For **Qwen3-TTS**, select the Native Vulkan GPU option in Long Text Batch,
then choose the model, language, and reference audio there. Pick an imported
clip under **Saved voice**, or use **Browse…** for another audio file. **Play Reference**
lets you listen while editing the separate transcript field. The transcript
is optional and should match the clip, not the manuscript. **Save Reference
Transcript** saves or updates it locally for those exact audio bytes; saving
it blank clears it. Existing clips can be edited in Voice Engines too. The
app does not change the source audio. Qwen exports individual or joined WAVs
from one Vulkan session and never falls back to CPU. The runtime and model
paths are configured under Voice Engines. Other optional engines do not batch.

**Audio effects and Recent Generations:** Use **Load audio…** in Voice
Engines or Export Library to apply effects to an existing audio file. In
Narration Studio, **Add effect to reference** uses the selected voice-library
sample. The effect saves a new WAV, not a replacement. Common formats like
MP3, FLAC, Ogg/Opus and M4A decode locally; effects do not run speech models.
Recent Generations restores completed outputs across restarts without copying
their files.

**Writer plugin:** source builds now include **Plugins → Promotional Writer** for
generic ad copy, promotions, announcements and custom writing. It uses a separate
local writing model and sends reviewed text to Narration Studio. The Goodneighbor
DJ standalone is not bundled. See [plugin setup and source testing](plugins/promotional-writer/README.md).

**Created by Kaotick Jay.** Local AI voice production for video narration, communication, storytelling and character dialogue. Optional plugins add specialized workflows.

## Project roadmap and audio showcase

- [Future live website demo](ROADMAP.md): authenticated/rate-limited access to real speech generation is planned, not yet deployed.
- [Voice sample scripts and publication guidance](samples/README.md): three creator-supplied WAV examples have been prepared as MP3 previews for the Plagued Mods website package. Their original audio files are not yet in this application repository.

## Application Preview

![Plague's Voice Studio desktop interface showing the Help Center, voice production and Model Manager tabs](assets/product-screenshot.png)

**Speech-engine status:** **Chatterbox, Qwen3-TTS and IndexTTS 2.5 are supported.** The creator has confirmed real speech generation with all three on the Windows setup used for development. Qwen3-TTS Base 0.6B and IndexTTS 2.5 have produced working audio. This describes verified use on that machine; it does not guarantee compatibility with every GPU, every model size or future upstream release.

**Kokoro preset speech:** Voice Engines also offers Michael, Fenrir, George,
Heart, Bella and Emma with speaking-speed controls and local ONNX inference.
Windows DirectML GPU acceleration is available for Radeon, Intel and NVIDIA;
CPU remains selectable. Auto prefers DirectML when its runtime is installed.
Kokoro cannot clone reference recordings; saved reference voices continue to use
Chatterbox, Qwen3 or IndexTTS. Run `scripts/setup_kokoro_windows.ps1` once; existing
shared weights are reused. Add `-DownloadModels` on a fresh machine to explicitly
download the checksum-verified model/voice pack. See [Kokoro setup](OPTIONAL_ENGINES.md#kokoro-preset-voices).

**Linux acceleration:** RC4 offers an explicit external **AMD ROCm** Chatterbox
runtime with separate Python and overlay paths; the frozen bundle's Torch is
still CPU-only. Original English GPU speech was measured through its vocoder.
This is not Chatterbox Vulkan. Optional native Vulkan menus are separate routes:
Qwen Base has software checks but no qualified real synthesis here, and Index
native generation remains disabled. The isolated Index 2.5 Linux runtime and
verified weights are installed; imports and the offline text frontend passed,
and one short reference-conditioned GPU render passed through the vocoder;
the short sample was accepted by the creator. See [Index setup](INDEXTTS_INSTALLATION.md) and
the [capability limits](OPTIONAL_ENGINES.md#native-vulkan-linux-source-candidate).

This **1.0.0rc4 candidate** retains the experimental 0.3 installation's
existing installer identity and directory. It stores shared AI assets under
`%LOCALAPPDATA%\PlaguedAI` and preserves discovery of existing engine runtimes.
The separate v0.2.4 installation remains independent.

### What you can do

- Generate Chatterbox speech with Nano, Turbo, Original English, or Multilingual V3, including model-appropriate controls, narration markup, batch jobs, and WAV/MP3 output.
- Choose optional **Natural Narration (Original English)** for CFG 0.3 with neutral delivery settings. It works with the built-in voice or imported references, preserves custom settings and adds no vocal effects. Two short blind comparisons favored this setting; listen to your own passage before choosing it. Other models and Voice Engines do not use this profile.
- Generate multilingual reference-voice speech with Qwen3-TTS Base models in a separate Python environment, with WAV output, diagnostic logs, cancellation, and reusable character profiles.
- Generate preset-voice speech with Kokoro, including US/UK pronunciation,
  speaking speed, character presets and WAV/script metadata.
- Browse and audition existing recordings, preview/copy the exact saved input script (including vocal tags) from its same-name JSON sidecar, compare Qwen and IndexTTS when both are configured, and prepare Fallout 4 / Skyrim voice assets with user-supplied conversion tools.

**Memory note:** IndexTTS/Qwen3 and a local LLM writer can both demand substantial system RAM and paging capacity. On the creator's Windows machine, closing DJ Writer before rendering IndexTTS resolved an access-violation crash. Run heavy generators sequentially if resources are tight.


## Checking for future updates

Voice Studio includes a **Check for updates** action in the top bar. It queries only the official [GitHub Releases](https://github.com/kaotickj/plagues-voice-studio/releases) API for newer stable releases. This check is manual by default; you can enable a single, non-blocking check on startup from the Updates dialog.

When a newer stable version is available, **View official release** opens the validated GitHub release page so you can review its notes and download the appropriate installer. The application does **not** download, execute, or replace software automatically; model runtimes, scripts, profiles, audio files, and installed voices remain unchanged. The update lookup sends no audio or script data. GitHub receives an ordinary request to its release metadata endpoint. Prereleases (including release candidates) are intentionally not promoted as stable updates.

The local Debian RC2 upgrade passed checksum, launcher and user-data preservation checks with a retained rollback package. The creator reports more natural generation and verified restart persistence; this is subjective use feedback, not a measured speed comparison or an all-engine quality guarantee. Windows installer acceptance and the Linux clean install/reinstall/removal jobs separately gate their release artifacts; see [release readiness](RELEASE_READINESS.md). Installers are currently unsigned.

### Narration profiles and passage review

**Current settings** remains the default and preserves your chosen controls. **Clear Narration** is an optional fixed starting point. **Natural Narration (Original English)** uses CFG **0.3**, temperature **0.8**, expressiveness/reference conditioning **0.5**, up to **220 characters** per segment and **180 ms** segment gaps. It applies to built-in and imported Original English voices, adds no vocal effects, and does not change other engines. Select Current settings again to restore custom values. Unsupported models visibly disable Natural Narration.

Use **Preview render plan** (**Ctrl+Shift+P**) to review exact render input, segments and effective settings without generating audio. Full document or Selected passage determines the scope of Generate and Batch Queue. A selected passage produces a separate export; it does not splice existing audio. Export Library keeps **Render input** separate from **Original manuscript**, with effective settings and voice identity in the matching JSON sidecar.

**Existing voice libraries:** references belong to the configured local shared library, which may differ between computers or operating systems. An RC2 investigation found the same five Debian reference records before and after upgrade; older eleven-reference documentation described the Windows setup. No RC2 deletion was established. Missing originals can be re-imported through Add when convenient, without deleting existing records. Kokoro's six presets are a separate list.

## Live engine diagnostics and isolated runtimes

- No pop-up command prompt when launching optional Qwen / Index Python on Windows.
- On-screen engine stages, elapsed clock, persistent diagnostic logs, and Cancel.
- Logs saved under the existing v0.3 AppData folder in `engine_logs`.
- Model-download and CPU loading can still be slow. The new generation limit is 45 minutes.
- Existing engine environments and model weights are not changed.

**Rebuilding an existing v0.3 checkout:** Use the normal Windows build commands below, or the retained `REBUILD_ALPHA4_EXISTING.ps1` helper to reuse an already installed `.venv-build` without reinstalling packages or redownloading weights. Qwen3-TTS Base 0.6B and IndexTTS 2.5 have both generated working audio on the creator's Windows machine. GPU-specific acceleration and clean-machine packaging still need testing in each target environment.

## Alpha 3: External Python import-path isolation

**Fix for** `ImportError: Module use of python311.dll conflicts with this version of Python`.

Resetting the Windows DLL search path alone is insufficient because running
`<external-python> <bundled>/_internal/optional_engine_runner.py` prepends the
script directory to the external interpreter's `sys.path`. That directory
contains PyInstaller's Python 3.11 native extension modules. Alpha 3 adds
`-I` to the Python command for **both** engine probing and WAV generation;
this enables isolated mode and prevents automatic insertion of the script
directory while still allowing imports from the optional engine's venv.

First validate an installed Qwen3 runtime **outside** Voice Studio:

```powershell
$qwen = Join-Path $env:LOCALAPPDATA 'PlaguesVoiceStudio-v030-Experimental\engines\qwen3\Scripts\python.exe'
& $qwen -I .\optional_engine_runner.py --probe qwen3
```

Expected result is a final JSON object with `"ready": true`; warnings about
FlashAttention or SoX are separate issues. You must rebuild the EXE after
updating the launcher. This change does not reinstall models or dependencies.

## Alpha 2 Windows compatibility fix

Qwen3-TTS and IndexTTS run in external Python environments. Alpha 2 prevents the bundled Python 3.11 app from leaking its DLL search path into Python 3.12 optional-engine subprocesses. Rebuild the Windows EXE after updating the source. No optional-engine reinstall or model re-download is needed.

## Multi-engine features in v0.3.0

- **Qwen3-TTS** and **IndexTTS 2.5**, supported engines integrated through the **Voice Engines** tab. Qwen3 offers Base 0.6B/1.7B choices; IndexTTS supports configurable emotion and duration settings.
- Independent per-engine Python interpreters. Neither optional engine is installed or loaded by the Chatterbox host at startup.
- **Named character profiles** with per-engine model/language/device settings and shared reference voice. Saved to the independent v0.3 JSON storage.
- **A/B comparison**, rendering the same passage with both configured optional engines sequentially; measured rendering time, WAV outputs, playback and integration with the existing Bethesda exporter.
- **Separate app identity**, settings, installation, user data and export folder. Existing v0.2.x and v0.1.x voice references can be selected read-only.
- Process cancellation, JSON sidecar metadata and built-in configuration/probe validation.
[![Watch the Plague’s Voice Studio showcase on YouTube](https://i.ytimg.com/vi/gLOMB5sPNbQ/hqdefault.jpg)](https://www.youtube.com/watch?v=gLOMB5sPNbQ)

[**Watch: Local AI Voice Cloning, Game Modding & Audio Research**](https://www.youtube.com/watch?v=gLOMB5sPNbQ) · [**Download**](https://github.com/kaotickj/plagues-voice-studio/releases/tag/v1.0.0rc1) · [**Quickstart**](https://github.com/kaotickj/plagues-voice-studio/wiki/Quickstart) · [**User guide**](https://github.com/kaotickj/plagues-voice-studio/wiki)

## Choose the right version

| What you want | Where to start |
| --- | --- |
| An installer | [v1.0.0rc1 public prerelease](https://github.com/kaotickj/plagues-voice-studio/releases/tag/v1.0.0rc1): Windows x64 setup/portable and separately qualified x86-64 Linux portable/Debian packages. Use the checksums for your asset. |
| Newer features | The default branch is **1.0.0rc4 development source**. It is not the RC1 download. No public RC4 installer or stable 1.0 release was verified in this repository as of December 4, 2026. |
| A specific model or platform | Read [supported versions](https://github.com/kaotickj/plagues-voice-studio/wiki/Supported-Versions), [engine setup](OPTIONAL_ENGINES.md), and [Linux setup](LINUX.md). |

The standard packages omit model weights and optional runtimes. Set up one model and generate a short test before starting a long project. The showcase demonstrates the project, not every feature in RC1.

## Workflows

- **Narration Studio:** Chatterbox Nano, Turbo, Original English, and Multilingual V3. Review the render plan, audition a passage, and queue jobs with their own voice and export settings.
- **Voice Engines:** use a configured Qwen3-TTS or IndexTTS runtime with reference audio, or use Kokoro’s built-in presets. The current source adds **experimental Bark Large** with compatible history prompts, and **experimental MOSS VoiceGenerator** for text-described voices on Linux Vulkan.
- **Voice performance:** [Speak As](SPEAK_AS.md) converts short microphone takes using a configured runtime. Development builds also provide [non-destructive effect copies](OPTIONAL_ENGINES.md#voice-design-presets-and-effect-copies).
- **Game dialogue:** prepare Fallout 4 and Skyrim assets using separately installed Bethesda tools. See [Linux/Wine setup](BETHESDA_LINUX.md) and [export qualification](BETHESDA_RELEASE_CHECK.md).
- **Script tools:** [Promotional Writer](plugins/promotional-writer/README.md) and [Script Prep](plugins/script-prep/). DJ Writer is a separate companion.

Use references you own or have permission to use. Models and optional runtimes have their own terms. See the [license](LICENSE), [third-party notices](THIRD_PARTY_NOTICES.md), and [binary distribution notes](BINARY_LICENSE.md).

## Setup and support

- [Installation and platforms](https://github.com/kaotickj/plagues-voice-studio/wiki/Installation-and-Platforms) · [Shared model and voice storage](SHARED_AI_STORAGE.md) · [IndexTTS setup](INDEXTTS_INSTALLATION.md)
- [Assistive speech](ASSISTIVE_SPEECH.md) · [Seed-VC setup and limits](SEED_VC.md) · [Plugin architecture](plugins/PLUGIN_ARCHITECTURE.md)
- [Release readiness](RELEASE_READINESS.md) · [Build validation](BUILD_VALIDATION.md) · [Roadmap](ROADMAP.md)
- [Report an issue](https://github.com/kaotickj/plagues-voice-studio/issues) · [Support the project](https://github.com/sponsors/kaotickj)

See the [previous detailed README](https://github.com/kaotickj/plagues-voice-studio/blob/907acdfe2b9cd487983144167d701cea792bdfa8/README.md) for historical build recipes. The in-app updater checks for newer stable releases. It does not install them or promote release candidates as stable updates.
