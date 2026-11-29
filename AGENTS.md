# Agent instructions

## Mandatory incremental reporting and continuity

Reporting is part of execution, not an optional end-of-session activity. Never wait for an owner reminder. These instructions apply to local, remote, delegated and owner-executed-script work.

Before substantive work, verify repository identity, authorized branch, current revision, scope, applicable reporting destinations and outstanding obligations. Read the root handoff.md and applicable project procedures.

After each meaningful increment, including failed tests, interrupted experiments, technical discoveries, decisions and blockers:

1. Verify the actual outcome and preserve primary evidence.
2. Record exact commands, revisions, configurations, hashes, results, limitations and next actions as applicable.
3. Update the root handoff.md with publication-safe continuity information and update AGENTS.md for durable technical discoveries.
4. Maintain applicable private continuity records and research dossier; submit research evidence through the authorized Research Sync process.
5. Record application and academic synchronization dispositions and publication disposition. Verify receipts before claiming integration.
6. Establish the next actionable checkpoint before advancing dependent work.

The directing agent remains responsible when the owner executes commands. Scripts should produce durable evidence and failure receipts where practical. Conversation summaries, proposed updates and unverified submissions do not constitute completed reporting.

If blocked, preserve evidence immediately, identify the outstanding requirement, reason, responsible party and next corrective action. Do not claim full synchronization or advance dependent work with undocumented results.

This is a public application repository. Keep unpublished research findings, private paths, credentials, recordings, protected validation data and other restricted material outside public Git history. Record only publication-safe engineering information here. Routine rights-cleared academic reporting is authorized; formal publication, deployment and visibility changes remain separate. Respect existing repository and release boundaries; never force-push or discard unrelated work.

Execute. Verify. Preserve. Document. Synchronize. Continue.

## Mandatory end-of-run report attachment (2026-11-27)

Every experimental, qualification or meaningful research execution must include its reporting stage in the same runner or invocation, including failed or interrupted runs wherever technically possible. Register the assignment and execution ID before execution; capture exact commands, source revision, model/runtime configuration, input/output hashes, result and diagnostics incrementally. At finalization, preserve a durable receipt and a concise, disclosure-reviewed report, update applicable handoff/dossier/continuity records, and submit through the authorized research coordinator. Use the existing local submission mechanism when available, run the coordinator, and recover the exact job's verified receipt (including when a timer already processed it). Do not print an unrelated latest commit or a preceding experiment's commit as the current report.

Attach the report summary automatically at the end of the terminal run and save the same summary beside the execution evidence. Include execution ID, result, evidence location, research job key, source/application commit IDs, immutable submission commit if applicable, academic integration commit, verification status and any outstanding reporting leg. Print actual verified identifiers; if synchronization is blocked, explicitly print the error/pending status and recovery action. A local execution receipt alone is insufficient. For direct local intake there is no separate remote submission-branch commit. The goal is that an authorized remote agent can retrieve the current report from its exact academic commit without requiring the owner to locate or paste raw logs. A compact report must contain sufficient approved evidence to review the actual run; preserve restricted primary artifacts privately and identify any access limitation. Never expose private repository identifiers, unpublished results, credentials, private paths, or restricted material in public Git history or public output. Failed reporting must not trigger repeated inference when saved evidence suffices. Recover existing evidence first; repeat only unverifiable work under a new execution ID with reporting enforced. The shared local finalizer and registered recovery timer are qualified; verify each runner adopts the required path.

## Current research and development priorities and GPU scope (2026-11-28, owner clarification)

Voice Studio remains an active application research and development project and part of the ongoing audio research program. Development is not suspended, frozen, or restricted to defect correction. Improvements to voice generation, quality, runtime, inference performance, model support and other functionality remain in scope under normal assignment, qualification and release procedures. Current research and development priority is Broadcast Station Handy because it is not yet functioning as expected; Voice Studio is functioning as intended. Prioritization is not a prohibition on continued Voice Studio research or development.

Only the proposed change to Voice Studio's GPU usage policy is canceled. Preserve its existing GPU usage, scheduling and coordination policy and native protections. Do not retrofit the shared GPU thermal controller or impose new GPU policy controls or performance restrictions as part of the current initiative. This exclusion does not prohibit improvements to the application's implementation, including its inference and runtime architecture, under its unchanged GPU usage policy. A future GPU policy change requires explicit owner direction.

The earlier Voice Studio-specific controller mandate and the overbroad stability-first development restrictions are superseded. Do not infer a development freeze or a requirement that an application be broken before it can be improved. Preserve historical evidence and existing work; normal branch, security, reporting, qualification and release boundaries remain in force.

## Mandatory runtime reporting (2026-11-29)

Read the sole local master `$HOME/AgentShared/AGENTS.md`, application instructions and handoff, and canonical public academic [AGENTS.md](https://github.com/kaotickj/applied-computational-audio-research/blob/main/AGENTS.md) and [RESEARCH_WORKFLOW.md](https://github.com/kaotickj/applied-computational-audio-research/blob/main/RESEARCH_WORKFLOW.md). The program includes Voice Studio, Broadcast Station Handy and Music Studio; Local Chat supports them. Handy remains the immediate priority. Voice Studio remains active R&D with unchanged GPU policy.

Every authorized experiment must register before launch and finalize through the qualified shared local finalizer, regardless of success, failure, interruption, negative or inconclusive outcome. Use `research-experiment` where installed or `experiment_finalize.py run` with `$HOME/AgentShared/research/experiment-journals`; see the [technical interface](https://github.com/kaotickj/applied-computational-audio-research/blob/main/tools/research-sync/EXPERIMENT_FINALIZE.md). Use a fresh evidence directory, unique job, verified source revision, explicit rights-cleared evidence and eligible reproduction scripts. Keep restricted originals local. Record commands, model/runtime, hashes, results, deviations and AI assistance. The coordinator stores scripts without executing them. Runtime finalization invokes Research Sync, returns the exact verified academic receipt or durable pending status; scheduled recovery handles abandoned registered runs without repeating inference. Remote workers without local intake preserve runtime evidence and use the approved immutable distributed route. Migrate legacy self-reporting runners before reuse; avoid duplicate submissions. Historical evidence, normal application use, third-party code and routine non-research unit tests are not retrofitted. Verify adoption before execution. Maintain handoff, dossier and all synchronization legs. Do not claim universal enforcement.

Authorized agents open PRs only when ready to merge and merge their own ready PRs with expected-head checks and verified integration. Preserve active branch and release boundaries, no force pushes, no direct writes to coordinator-owned records or merges of immutable research-submit branches. No GPU-policy or production change is authorized.
