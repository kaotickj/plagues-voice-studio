# Application continuity handoff

## Reporting onboarding checkpoint (2026-11-27)

Added mandatory incremental reporting instructions in AGENTS.md at commit ebbf941b921467274f68437693cef61670e29b23. This is documentation-only maintenance. No application code, runtime, research results or deployment changed. Prior application state is not certified by this checkpoint. Consult existing project records before substantive work; maintain this handoff after each meaningful increment. Keep restricted research evidence in authorized private records. Academic policy integration remains separately coordinated; no publication or deployment authorization is implied.

## GPU policy clarification (2026-11-28)

Owner-authorized GPU policy checkpoint (2026-11-28): AGENTS.md at bcb79e5475bb1fa13be8be0bed5a8e5a9371546b adopts tested 98°C junction pause / 85°C resume, independent adaptive monitoring, sensor-specific emergency hard kill and uninterrupted shared GPU lease. The earlier 95°C policy is superseded for this scope. Preserve historical records. Reuse the tested dedicated process-group suspension/resumption mechanism and qualify each runtime path, cancellation, cleanup and lock release before guarded inference. Runtime implementation, engine-specific qualification and local deployment remain pending; no application code, inference, production deployment or benchmark publication changed.

## Stability-first scope correction (2026-11-28, superseded by owner clarification below)

The owner suspended the proposed shared GPU controller integration for Voice Studio indefinitely to preserve the functioning application. The previous GPU integration milestone is closed as suspended, not pending implementation. No application code, inference path, installed runtime, native protection, deployment or release was changed by this decision. Existing working trees and branch histories must be preserved; no branch reconciliation is authorized by this policy task. Separately authorized isolated research may continue within its approved scope. Resume application integration only on explicit owner authorization. See the current stability-first policy in AGENTS.md.

## Owner clarification: active development, unchanged GPU policy (2026-11-28)

Voice Studio remains active research and development within the audio research program. Only the proposed GPU usage policy change and shared controller retrofit are canceled. Existing GPU policy remains unchanged; voice generation, runtime, model support, performance and other improvements remain valid development objectives. Broadcast Station Handy is the present priority because it is not functioning as expected, whereas Voice Studio is functioning as intended. The preceding stability-first note must not be interpreted as a development freeze or defect-only maintenance rule. No application source, installed runtime or deployment changed in this documentation increment.

## Bark expressive speech development checkpoint (2026-12-03)

Owner authorized GitHub-only development while compute unavailable. Branch `feature/bark-expressive-voice-engine` based on main `c238833a0421b0318bf53420f613d231bd8ad2e5` (repository ID 1421759542); develop at `42394a53d518beddf183413317f9e909dac58c04` diverges and is not modified. Experimental native Bark Large adapter reuses explicitly selected native checkpoint directory and isolated interpreter, accepts existing numeric NPZ history prompts in per-character profiles, preserves expressive text, exports WAV using existing worker path, and blocks implicit model downloads via offline flags and child-only guards. No WAV encoding, batching, inference, deployment, release or GPU-policy change. Added request/registry tests; not executed in this session. Verify model format, native runtime/cache and branch reconciliation before use. Review upstream codec and model rights; direct reference encoding is a distinct remaining task. Academic coordination #42; local continuity and installed qualification pending. AI assistance: ChatGPT.

## Issue 42 | Local Bark narration integration | 2026-12-03

Based on feature/bark-expressive-voice-engine at 67cc364b807fd718ce09c8f9f3f137e7bdc19620. Engine Lab now submits the manuscript to the isolated Bark interpreter. It plans all spans against the loaded tokenizer (256 tokens, no special tokens) before the first synthesis call, reuses the selected history, and writes through the shared mono PCM assembly path. The parent publishes the completed WAV exclusively. Coverage includes exact token capacity, overflow, indivisible native cues, pause/gain assembly, and failure cleanup using a simulated Bark runtime.

Verification: QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_bark_narration.py tests/test_optional_engines.py tests/test_narration_markup.py tests/test_narration_profiles.py tests/test_clear_narration_acceptance.py tests/test_natural_narration_acceptance.py tests/test_engine.py tests/test_engine_model_cache.py — 118 passed on Python 3.12.16. This was a local application change with software regressions. No scientific run or academic receipt applies. Remote integration, installation and real Bark speech qualification remain pending. AI assistance: Codex.

## Optional Bark and MOSS VoiceGenerator candidate (2026-12-04)

The engine candidate is based on the Linux development line at d26a36ab14c2b8a4de2137162b9487cc6caa01b7 and carries forward the Bark integration and narration commits from issue-42-bark-narration. Existing runtime settings, Speak As and the main Chatterbox workflow remain independent. No installed package, default engine or release is changed.

- **Bark Large** supports its existing native checkpoint route or the reviewed local Transformers snapshot; format selection is explicit by the selected folder and never retries on another backend. The Transformers route is offline, verifies the pinned manifest, requires GPU inference, keeps the selected encoded NPZ history for every speech span, and uses the shared narration planner and PCM assembly. Review expressive tags and joins by ear. It is not raw-WAV cloning.
- **MOSS VoiceGenerator** is a separate offline voice-design engine, using a description and optional seed rather than a voice-reference WAV. The candidate accepts only the reviewed local audio.cpp Vulkan CLI and pinned GGUF, uses the existing shared GPU lease, and refuses explicit CPU fallback, malformed/silent output and overwrites. It supports bounded English and Chinese passages. Advertised availability and a seed are not proof of speaker consistency. The prior standalone listening evaluation observed speaker drift and awkward pauses. Do not use it as a default for long-form continuity.

The optional-engine, Bark narration, native-Vulkan, UI and supporting regression suite passed 219 tests in the reconciled source tree. This is engineering acceptance only. New application-mediated GPU synthesis, installed-package acceptance and release review remain separate. Model weights, private recordings and local paths are not bundled. Upstream: [Suno Bark](https://github.com/suno-ai/bark), [MOSS VoiceGenerator](https://huggingface.co/OpenMOSS-Team/MOSS-VoiceGenerator), [audio.cpp MOSS notes](https://github.com/0xShug0/audio.cpp/blob/main/docs/models/moss_voicegen.md). AI assistance: ChatGPT.

## MOSS design presets and voice-effect copies (2026-12-04)

Eight editable MOSS presets, four Male and four Female, populate the prompt and deterministic seed without changing the engine default or promising speaker identity. Added opt-in Robotic Radio and Demonic Double effects to the Voice Engines results table. These are bounded deterministic DSP operations, not model inference. The separate effect WAV preserves source duration and channel layout, keeps the dry WAV unchanged, and records source/output hashes. Source-only feature branch; no application deployment, pretrained model changes, model downloads, or new scientific run. AI assistance: ChatGPT.
Verification: 252 engine, audio-effect and UI regression tests passed using offline fixtures. No model inference in this increment.
