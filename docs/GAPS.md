# Reactive, evidence-backed gap acquisition

This is one acquisition channel. [Proactive opportunity intelligence](PROACTIVE_INTELLIGENCE.md)
starts from external developments and does not require a failed task, workaround,
explicit request or confirmed Gap. Both channels compare personal value, cost
and actual risk before trial/adoption. A Gap closure is an optional outcome, not
an activation requirement. Existing gaps remain reactive backlog and retain their
original history.

The gap engine is a small need model over the current SQLite capability and
task evidence. A reviewed repository is not an owned capability. Sources,
implementations, capabilities, methods, evidence and personal state remain
separate. No database reseeding, automatic credential access, service manager,
or new discovery source is introduced.

## Inspect and detect

```powershell
python run.py personal-profile
python run.py gap-detect
python run.py gap-list
python run.py gap-intent --gap-id gap:EXAMPLE
python run.py gap-discover --gap-id gap:EXAMPLE
python run.py gap-discover --gap-id gap:EXAMPLE --query 'repository analysis in:description'
python run.py stage-b --limit 5
python run.py gap-select --gap-id gap:EXAMPLE
python run.py gap-activate --gap-id gap:EXAMPLE
```

`personal-profile` and `gap-list` are read-only. Detection and reviews persist
only local evidence and decisions. Gap discovery uses existing GitHub Radar,
canonical admission, packet builder and formal Chancellor. Its defaults are
at most 30 raw results, five enriched/reviewed candidates, two activation
attempts and one promotion. Candidate code does not execute during discovery
or review. Suggested queries derive from the confirmed desired outputs;
explicit bounded queries can refine them. Source/enrichment failures stay
visible, and a failed README cannot pass admission.

## Evidence and confirmation

Adapters currently understand prior canonical Discovery Intents, formal
Chancellor history, actual failed consumer invocations, activation readiness
blockers and explicit local user requests. They do not scan arbitrary
directories or interpret README marketing as a personal need.

Each gap stores a capability, WORKFLOW/PLATFORM kind, affected consumer,
desired inputs/outputs, required delta, must-have/nice-to-have requirements,
real workaround, impact, coverage, status and validated evidence snapshots.
Snapshots are hashed and retained idempotently. Unknown references, unrelated
targets, empty baselines and made-up requirements are rejected. Prior intents
must explicitly state an existing-tool baseline; ambiguous historic intents
remain unsupported rather than producing speculative gaps.

An explicit request can confirm a need. Repeated independent task failures or
two prior discovery runs can also support confirmation. One failure is only
OBSERVED. Activation blockers are PLATFORM observations and are never promoted
to workflow priorities without explicit demand. Human permission pending and
low-value decisions are not missing platform capabilities. No successful but
empty search invocation is relabeled as a failure.

For explicit user intake, place a JSON object with `request_id` and `request`
in the local `state/gap-evidence/` directory, then run:

```powershell
python run.py gap-observe --evidence-file state/gap-evidence/request.json
```

`request` requires `desired_capability`, `consumer`, `gap_kind`, the original
user `quote`, and `details`. Details require `desired_inputs`, `desired_outputs`,
`required_delta`, `must_have`, `nice_to_have`, `current_workaround`, `impact`,
`discovery_risk_ceiling` and `auto_activation_ceiling`. This intake is for
explicit human requests, not model-generated possible preferences. Request
identity is immutable. Unsupported need shapes require explicit evidence
intake, not a guessed interpretation.

## Personal profile and value

The profile derives AVAILABLE/USED capability state, qualified implementation
activation, verified mappings, consumer contracts, task scope, limitations
and usage evidence. Rolled-back and unverified hypothesis mappings cannot
provide coverage. Platform-only qualifications remain distinct from tools.
Coverage is EXACT_COVERAGE, PARTIAL_COVERAGE, WORKAROUND or NO_COVERAGE; an
unknown consumer/task contract cannot establish exact workflow coverage.

Formal gap review provides DIRECT, PARTIAL, ADJACENT or NO_FIT, a qualitative
capability delta and comparison against the real baseline, supported must-have
coverage, separate risk tier/controls, license, maintenance and implementation
cost. There is no weighted value/risk score. Tied value evidence requires a
recorded comparative Chancellor selection rather than repository-ID ordering.
The historical candidate ranking remains a prefilter, not proof of Gap Fit.

## Risk and closure

Discovery defaults to T4 visibility; auto activation is capped at T2. Risk is
not a search ban, and a model-only review does not authorize execution. An
existing independent risk assessment cannot be lowered by a new gap review.
Selected T3/T4 solutions stay SOLUTION_REQUIRES_APPROVAL. Gap packet reviews
defer activation postprocessing until selection; the chosen low-risk solution
still requires the existing explicit plan, evaluator, pin and worker checks.
`gap-activate` applies only to the chosen implementation, invokes at most one
existing-worker job and refuses further attempts after the two-attempt gap
budget. Human-gated results do not invoke activation or source providers.
Unimplemented adapters or controls remain blockers, never implicit approval.

Lifecycle: OBSERVED -> CONFIRMED -> SEARCHING -> CANDIDATES_FOUND, then
SOLUTION_REQUIRES_APPROVAL or SOLUTION_AVAILABLE. Rejected candidates leave
the gap open. DEFERRED and FILLED are separate. Mere AVAILABLE or unrelated
USED status cannot close a gap. FILLED requires a successful material consumer
invocation by the selected qualified implementation, matching capability and
consumer, with `gap_id`, `satisfied_must_have` and `workflow_evidence_ref` in the
actual downstream receipt. This closure hook does not itself mark USED or
manufacture a task effect; the existing real-use contract is unchanged.

Read APIs: `/api/gaps`, `/api/personal-capability-profile`, and the additive
`capability_gaps` / `personal_capability_profile` fields in `/api/summary`.
They never initialize or mutate SQLite. Existing dashboard visuals are retained.
