# Autonomous low-risk trial

The existing `autonomous-cycle` now consumes at most one prepared trial after
Stage-B review. The Windows Chancellor task already calls this entrypoint;
there is no new scheduler. A development-triggered cycle is not evidence of a
natural scheduled run.

Admission uses the current Opportunity comparison, independent policy facts,
existing proportional assurance, and the qualified common runtime. This first
route runs offline on public/synthetic input: no credentials, paid APIs, private
data, privileged host access, services, runtime egress or lifecycle scripts.
Locked npm acquisition uses the existing controlled build network. Limits are
1 CPU, 512 MB, 64 processes, at most 120 seconds per executor phase, existing
bounded tmpfs/artifact limits, and one candidate per cycle. Containers, networks
and derived images are removed by the existing executor.

A public review cannot supply executable commands. Execution authority is an
existing `state/secure_execution/plans/repo-ID.json` plus a local
`repo-ID.trial.json` review. The review binds the plan digest, source snapshot
digest, contract digest, source run ID, public input scope, maturity/entrypoint
review, and an Opportunity identity. Set `automatic_trial: true` only after
reviewing that capability path. The same fixed prepared path can consume a new
current review of the same Opportunity without another manual execution step.
Unprepared or changed sources remain explicitly `PREPARED_PLAN_REQUIRED`;
arbitrary discovered repositories are not installed from README instructions.

Claims in `state/automatic-trials/` are keyed by repository, complete plan
(including input/evaluation), and source snapshot. Replays, profile changes and
fresh observations do not rerun the same experiment. Runtime preparation can
retry after four hours without a failed candidate receipt. Once execution has
started, a crash or incomplete receipt needs reconciliation; it is not silently
rerun. Missing runtime does not mean negative candidate value.

The shared trial recorder appends evidence with **no adoption or usage writes**.
A bounded evaluator's positive result recommends activation; it does not prove
general quality. Existing AVAILABLE and usage semantics are sufficient, and
existing activation qualification remains separate. A critical omission or weak
net gain can instead end in NO_ACTION history. Incomplete trials need a concrete
review; WATCH still requires the existing observation conditions. No METHOD is
automatically harvested from every rejected tool.

The first case is the maintained Defuddle package, found from the deprecated
Defuddle CLI already in the reference library. See
[the real trial report](../reports/AUTONOMOUS_LOW_RISK_TRIAL.md). Preparation was
manual development work; execution came from the ordinary cycle, and replay
must not execute again. This proves the prepared-path handoff, not general
automatic adapter authoring or a natural Chancellor schedule.
