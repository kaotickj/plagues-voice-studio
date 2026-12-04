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

## Bark narration pause candidate

Candidate preserves the selected history, native cue text, explicit pauses,
and the waveform between the first and last audible portions of each generated
chunk. It removes only excessive near-silent padding at generated chunk
edges and records the number of removed frames in each Bark export receipt.
The shared narration assembler and all other engine behaviors remain
unchanged. Automated checks do not judge inflection, naturalness, or whether
the model follows expressive tags. Do not promote the candidate based on WAV
validation or waveform metrics alone; compare against unprocessed takes and
the preferred established engine before release.

The broad regression sweep surfaced a stale Engine Lab copy assertion that
expected only three engine names. The updated test checks the established
engines plus the explicitly experimental Bark and MOSS description.
