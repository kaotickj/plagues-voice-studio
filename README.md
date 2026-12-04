# Plague’s Voice Studio

**Local AI voice production for narration, character dialogue, game modding, and audio research.** Created by **Kaotick Jay**.

## Watch the showcase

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
