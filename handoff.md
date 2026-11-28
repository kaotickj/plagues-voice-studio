# Application continuity handoff

## Reporting onboarding checkpoint (2026-11-27)

Added mandatory incremental reporting instructions in AGENTS.md at commit 33797871c7ce57cb3e035fede77ca9dad3abd4c6. This is documentation-only maintenance. No application code, runtime, research results or deployment changed. Prior application state is not certified by this checkpoint. Consult existing project records before substantive work; maintain this handoff after each meaningful increment. Keep restricted research evidence in authorized private records. Academic policy integration remains separately coordinated; no publication or deployment authorization is implied.

## GPU policy clarification (2026-11-28)

Owner-authorized GPU policy checkpoint (2026-11-28): AGENTS.md at 33d4dcdb37028d8d231488213ca581690b010002 adopts tested 98°C junction pause / 85°C resume, independent adaptive monitoring, sensor-specific emergency hard kill and uninterrupted shared GPU lease. The earlier 95°C policy is superseded for this scope. Preserve historical records. Reuse the tested dedicated process-group suspension/resumption mechanism and qualify each runtime path, cancellation, cleanup and lock release before guarded inference. Runtime implementation, engine-specific qualification and local deployment remain pending; no application code, inference, production deployment or benchmark publication changed.
