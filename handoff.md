# Application continuity handoff

## Reporting onboarding checkpoint (2026-11-27)

Added mandatory incremental reporting instructions in AGENTS.md at commit ebbf941b921467274f68437693cef61670e29b23. This is documentation-only maintenance. No application code, runtime, research results or deployment changed. Prior application state is not certified by this checkpoint. Consult existing project records before substantive work; maintain this handoff after each meaningful increment. Keep restricted research evidence in authorized private records. Academic policy integration remains separately coordinated; no publication or deployment authorization is implied.

## GPU policy clarification (2026-11-28)

Owner-authorized GPU policy checkpoint (2026-11-28): AGENTS.md at bcb79e5475bb1fa13be8be0bed5a8e5a9371546b adopts tested 98°C junction pause / 85°C resume, independent adaptive monitoring, sensor-specific emergency hard kill and uninterrupted shared GPU lease. The earlier 95°C policy is superseded for this scope. Preserve historical records. Reuse the tested dedicated process-group suspension/resumption mechanism and qualify each runtime path, cancellation, cleanup and lock release before guarded inference. Runtime implementation, engine-specific qualification and local deployment remain pending; no application code, inference, production deployment or benchmark publication changed.

## Stability-first scope correction (2026-11-28, superseded by owner clarification below)

The owner suspended the proposed shared GPU controller integration for Voice Studio indefinitely to preserve the functioning application. The previous GPU integration milestone is closed as suspended, not pending implementation. No application code, inference path, installed runtime, native protection, deployment or release was changed by this decision. Existing working trees and branch histories must be preserved; no branch reconciliation is authorized by this policy task. Separately authorized isolated research may continue within its approved scope. Resume application integration only on explicit owner authorization. See the current stability-first policy in AGENTS.md.

## Owner clarification: active development, unchanged GPU policy (2026-11-28)

Voice Studio remains active research and development within the audio research program. Only the proposed GPU usage policy change and shared controller retrofit are canceled. Existing GPU policy remains unchanged; voice generation, runtime, model support, performance and other improvements remain valid development objectives. Broadcast Station Handy is the present priority because it is not functioning as expected, whereas Voice Studio is functioning as intended. The preceding stability-first note must not be interpreted as a development freeze or defect-only maintenance rule. No application source, installed runtime or deployment changed in this documentation increment.

## Linux engine integration (2026-12-04)

Preserve the installed Linux lineage, including Speak As and the countdown. Bark Large, MOSS VoiceGenerator, presets and non-destructive effects are additive. Existing model and plugin settings remain available; model browsing does not start a second background job. Packaging and installed acceptance remain separate from source integration. AI assistance: ChatGPT.

## Effects for Chatterbox exports

Export Library can apply an effect to a supported WAV without any association
with an engine-history row. Narration Studio can select its last WAV in that
library. The same offline effect and worker preserve the original recording;
output is saved as a new WAV beside the source, with a provenance receipt.

## Effects and credits update

Added God, Ghost and Telephone to the shared offline effects used by Voice
Engines and Export Library. Finished effect copies retain the source frame
count and never replace dry recordings. About now exposes a formatted,
accessible Credits & Licenses tab and a registry-backed diagnostic list;
packaged notices distinguish optional runtime, checkpoint and application terms.

## Long Text Batch plugin (2026-12-04)

Added a reviewable Chatterbox batch planner and Plugins → Long Text Batch.
The host reuses its sequential queue and normal generation metadata. Batch jobs
snapshot the active model, voice, narration profile, output format and explicit
GPU processor. No automatic CPU fallback is allowed for this plugin. Part budgets
are applied after text preparation; source order, app directives and native cues
are retained. External ROCm's 1,000-character ceiling remains in force. Jobs write
separate numbered files in a new directory; the current editor and any existing
exports stay untouched. No research execution or policy change. See README for use
and tests/test_batch_narration.py for deterministic qualification. AI assistance:
ChatGPT.

## Joined narration and warm ROCm batch execution (2026-12-04)

Long Text Batch optionally streams completed PCM parts into one WAV or encodes
the complete recording once for MP3. The original manuscript is saved in the
combined sidecar. Interim WAVs remain when the batch or join is interrupted;
they are discarded only after the complete audio and sidecar are published.
External ROCm keeps one isolated child/model warm across compatible consecutive
parts in the same output folder. Every completed part still requires fresh
HIP/Torch forward and vocoder evidence, a matching manuscript snapshot and an
exclusive output publish. The parent retains the per-part time bound and owns
cleanup on error or cancellation. No CPU fallback or GPU scheduling change.
Software qualification covers exact PCM ordering, one MP3 encode, incomplete
parts, cancellation, and the warm-process protocol with simulated inference.
The queue is still session-only. No new research results or benchmarks.
AI assistance: ChatGPT.

## Loaded audio effects and persistent Recent Generations (2026-12-04)

Voice Engines and Export Library now accept existing local audio files for
effects without importing or changing them. The Narration Studio reference
selector can send its sample directly to effects. Non-PCM inputs use local
FFmpeg with a fixed audio demuxer; the DSP streams bounded PCM blocks and keeps
cross-block tails, so the former 120-second cap is removed (standard WAV size
still applies). Effects publish a separate WAV and provenance only. Recent
Generations remembers up to 100 output paths and display fields in the existing
local settings, filters unavailable files at startup, and recovers qualifying
older entries in the default export directory on first upgrade. No model runs,
source recordings copied into history, model settings changed, or research
results advanced. AI assistance: ChatGPT.

The r7 build includes searchable Help topics on reference selection, supplying
the Qwen Base transcript, applying effects to loaded audio, handling long WAVs,
and how Recent Generations retains path references across restarts. The initial
archive without the Help update was superseded before delivery.

## Qwen Long Text Batch and reference transcripts (2026-12-04)

Added Qwen Base 0.6B/1.7B through the reviewed Native Vulkan runtime, leaving
the Chatterbox path intact. Runtime reference selection, playback and exact
transcript editing are separate from the manuscript. Optional local reference
transcripts follow the audio content, including byte-identical library imports.
A synthetic two-part protocol smoke verified native exports and physical GPU
placement, not speech quality. Python Qwen batch is out of scope. AI assistance:
ChatGPT.

### Qwen reference selection follow-up

The initial batch dialog only accepted a typed path or file picker. Add a
saved-voice choice backed by the existing local voice library and use the same
population and transcript reload path for both saved voices and Browse.
AI assistance: ChatGPT.

## User documentation checkpoint (2026-12-04)

README leads with the creator’s showcase and distinguishes publicly downloadable RC1 from the RC4 development source reviewed at 907acdf. It links installation, engine setup, and release qualification. The wiki refresh is a separate Git repository and requires separate publication verification. Documentation only; no application, packaging, release, license, or research changes. AI assistance: ChatGPT.

## Opt-in Chatterbox ROCm cooldown (2026-12-07, source only)

In the Voice Studio RC4-9 source lineage (base 8cd727d), Narration Studio can
save an app-local opt-in for the external Chatterbox ROCm path. The immutable
job setting follows both single renders and the warm Chatterbox batch. Its
controller monitors the supported Radeon junction profile and pauses/resumes
the owned process group at 98°C / 85°C. A 30-second failed cooldown rejects an
incomplete part; native GPU safeguards are unchanged. The active guarded
session holds an existing coordination lease when present and can otherwise
use an app-owned fallback; it does not take either lease twice. Do not infer
coverage for Qwen, host PyTorch, separate Vulkan plug-ins, or other apps.

Focused offscreen Qt, synthetic telemetry, and real CPU subprocess tests:
43 passed across test_rocm_cooldown, test_chatterbox_rocm,
test_chatterbox_rocm_ui and test_batch_narration. The tested timeout and
warm-session checks do not qualify live GPU performance or shipping builds.
This source checkpoint does not verify an installer, release, or deployment. AI assistance: ChatGPT.

Full CPU-only regression with HIP/CUDA and Vulkan devices disabled: 988
passed, 3 skipped, 17 subtests passed, and one existing Bethesda operation
guard failure. The same failure was reproduced on an isolated archive of
base 8cd727d. Static packaging review: the frozen host imports the new
module and the spec also stages it in its source tree for the isolated
worker; the Debian script consumes a fresh onedir. No installer was built.

Live staged Chatterbox ROCm smoke, parent-coordinated after the owner made
the GPU available: two WAVs (1.52 and 1.44 seconds), one model load in the
same warm worker, 277 hardware telemetry samples, peak junction 64°C. The
worker never reached the pause threshold; actual hot-card pause/resume was
not forced. CPU fixtures cover those transitions and timeout cleanup.

Device selection hardening: cooldown defers when more than one DRM GPU is
present or any HIP, ROCr, CUDA, or GPU ordinal selection override is set.
A second NVIDIA fixture and each selector were checked in the focused CPU
suite (43 passed). The single-card host still passed read-only Radeon
telemetry preflight. No second live GPU run was performed.

The cooldown source was replayed on main at 7945dce, preserving the site's
documentation checkpoint above. On that integration base, the focused
cooldown and installer-fixture checks passed (54 tests, 17 subtests).
The existing Bethesda operation-guard failure also reproduces independently
on unmodified main.

## Optional English Qwen batch pronunciation

In Long Text Batch, **Spell out TTS as T-T-S in narration** is off by default.
It substitutes uppercase standalone occurrences in the spoken-input preview
before applying the export part limit. It does not edit the manuscript,
reference transcript, other languages, or other engines. Use the preview
before generation; the resulting delivery still depends on the model and voice.
Software qualification covers text and UI behavior only, not synthesis quality.
AI assistance: ChatGPT.
