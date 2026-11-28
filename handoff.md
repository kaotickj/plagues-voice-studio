# Application continuity handoff

## Reporting onboarding checkpoint (2026-11-27)

Added mandatory incremental reporting instructions in AGENTS.md at commit ebbf941b921467274f68437693cef61670e29b23. This is documentation-only maintenance. No application code, runtime, research results or deployment changed. Prior application state is not certified by this checkpoint. Consult existing project records before substantive work; maintain this handoff after each meaningful increment. Keep restricted research evidence in authorized private records. Academic policy integration remains separately coordinated; no publication or deployment authorization is implied.

## GPU policy clarification (2026-11-28)

Owner-authorized GPU policy checkpoint (2026-11-28): AGENTS.md at bcb79e5475bb1fa13be8be0bed5a8e5a9371546b adopts tested 98°C junction pause / 85°C resume, independent adaptive monitoring, sensor-specific emergency hard kill and uninterrupted shared GPU lease. The earlier 95°C policy is superseded for this scope. Preserve historical records. Reuse the tested dedicated process-group suspension/resumption mechanism and qualify each runtime path, cancellation, cleanup and lock release before guarded inference. Runtime implementation, engine-specific qualification and local deployment remain pending; no application code, inference, production deployment or benchmark publication changed.
