# Application continuity handoff

## Optional Cohere Captions development checkpoint (2026-12-03)

An isolated development branch adds an opt-in installed Cohere Transcribe Q8 GPU recognition route to the Captions plugin. The existing Fast English CPU and Whisper choices remain the defaults. The new route requests Vulkan device 0 through the local Handy batch CLI, verifies the returned GPU backend, and uses the existing CPU forced aligner for timed captions. Cohere does not provide word timings through this runtime; if alignment fails, no timed SRT is offered. The route never downloads a model. No application installation or production activation is claimed by this development checkpoint.

The separately registered ACAR-ASR-01 local Cohere Q8 Vulkan run completed on the frozen 200 selected LibriSpeech items: clean S/D/I/N 20/2/3/2349 (98.9357% 1−WER), other 29/3/4/1744 (97.9358% 1−WER), pooled 49/5/7/4093 (98.5097% 1−WER), 200/200 coverage. Recognition wall time 526.223 seconds. Frozen Voice Studio Whisper GPU pooled 1−WER was 97.9233%; paired Cohere-minus-Whisper WER difference was −0.5864 percentage points, with a 2000-draw split-stratified speaker-cluster 95% interval −0.9964 to −0.2258. Exact academic execution and scoring receipts: `eb5f7e32b8a2b09f7090ca5b48ad1a1420e35ebc` and `935ccd65b294d02067a0e530bcc2ed0205cdba15`. These are recognition results from the external Handy CLI, not proof of the new plugin path or physical timing accuracy. The selected subset was previously exposed, so it is not an independent holdout. Private logs and text remain outside this repository.

Focused offline tests pass. A separately registered one-clip CPU integration check injected an already frozen Cohere GPU prediction into the candidate Captions path, used the installed wav2vec2 CTC aligner, and produced a valid timed SRT with one cue. Its verified academic reporting integration is `b15b2a173866159e2ae81fcf1870f98d7ee52bf4`. Two prior setup attempts were preserved as failures at `30904fb4d9d3ea8d35a73da7182a3d8ff8fc8ac7` and `16cd4cfd33b4fee45414d1aed77d8dea4eaad3ff`; neither reached alignment. This check used no new recognition inference or reference transcript and does not establish physical timing accuracy. The shared GPU lease was occupied during the next live plugin path check. Next: qualify live plugin GPU recognition plus CPU alignment on a bounded sample, verify no CPU fallback and valid reviewed SRT, then consider merge and isolated plugin installation under the canonical development workflow. No GPU policy or default engine change.

## Runtime reporting reconciliation (2026-11-29)

Documentation-only onboarding checkpoint. Academic policy integration `a20f970c8fa078c56664c10b46cafe4a20667f72`. Local finalizer and scheduled recovery qualified. All new authorized experiments require runtime reporting. Voice Studio remains active R&D; its GPU policy is unchanged. No application code, deployment, release or scientific execution changed. Local onboarding and individual runner adoption remain pending verification.


## Reporting onboarding checkpoint (2026-11-27)

Added mandatory incremental reporting instructions in AGENTS.md at commit 33797871c7ce57cb3e035fede77ca9dad3abd4c6. This is documentation-only maintenance. No application code, runtime, research results or deployment changed. Prior application state is not certified by this checkpoint. Consult existing project records before substantive work; maintain this handoff after each meaningful increment. Keep restricted research evidence in authorized private records. Academic policy integration remains separately coordinated; no publication or deployment authorization is implied.

## GPU policy clarification (2026-11-28)

Owner-authorized GPU policy checkpoint (2026-11-28): AGENTS.md at 33d4dcdb37028d8d231488213ca581690b010002 adopts tested 98°C junction pause / 85°C resume, independent adaptive monitoring, sensor-specific emergency hard kill and uninterrupted shared GPU lease. The earlier 95°C policy is superseded for this scope. Preserve historical records. Reuse the tested dedicated process-group suspension/resumption mechanism and qualify each runtime path, cancellation, cleanup and lock release before guarded inference. Runtime implementation, engine-specific qualification and local deployment remain pending; no application code, inference, production deployment or benchmark publication changed.

## Stability-first scope correction (2026-11-28, superseded by owner clarification below)

The owner suspended the proposed shared GPU controller integration for Voice Studio indefinitely to preserve the functioning application. The previous GPU integration milestone is closed as suspended, not pending implementation. No application code, inference path, installed runtime, native protection, deployment or release was changed by this decision. Existing working trees and branch histories must be preserved; no branch reconciliation is authorized by this policy task. Separately authorized isolated research may continue within its approved scope. Resume application integration only on explicit owner authorization. See the current stability-first policy in AGENTS.md.

## Owner clarification: active development, unchanged GPU policy (2026-11-28)

Voice Studio remains active research and development within the audio research program. Only the proposed GPU usage policy change and shared controller retrofit are canceled. Existing GPU policy remains unchanged; voice generation, runtime, model support, performance and other improvements remain valid development objectives. Broadcast Station Handy is the present priority because it is not functioning as expected, whereas Voice Studio is functioning as intended. The preceding stability-first note must not be interpreted as a development freeze or defect-only maintenance rule. No application source, installed runtime or deployment changed in this documentation increment.
