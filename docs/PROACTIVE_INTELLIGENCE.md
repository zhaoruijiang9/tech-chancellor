# Proactive personal technology intelligence

TechChancellor is a local-first technology intelligence and capability activation
system. Its main question is what external development could materially improve
this user's AI, quality, efficiency or experience, including opportunities the
user did not know to request. Evidence-backed gaps are a reactive channel.

```mermaid
flowchart LR
    Signal[External technology signals] --> Opportunity[Proactive opportunity]
    Need[Failure / request / workaround] --> Gap[Reactive evidenced need]
    Opportunity --> Compare[Personal capability and method delta]
    Gap --> Compare
    Compare --> Value[Value / effort / actual risk]
    Value --> Trial[Bounded informative trial]
    Trial --> Adopt[Supported activation or method adoption]
    Adopt --> Fresh[Observe change / delta review / canary]
    Fresh --> Compare
```

This is the product loop. Reviewed opportunities now share the existing one-shot
trial backend with Gap candidates. [Autonomous discovery and renewal](AUTONOMOUS_INTELLIGENCE.md)
now connects bounded Radar searches to packet-only Stage-B interpretation and
journal projection. Automated canary and unattended updates remain future work.

## Opportunity, without a fake gap

An opportunity observation is a source-cited, personalized hypothesis. It answers
what is new, why people care, what it enables, how it differs from existing
capabilities/methods, how it may improve a concrete workflow, trial/adoption cost
and actual permission risk. Novelty can mean new to the user's capability stack;
release evidence must distinguish a new patch from older features in current docs.

Sources can be repositories, research, models, tools, methods or releases.
`source.type` describes provenance, not an implementation or ownership state.
Output can be IMPLEMENTATION, METHOD, CAPABILITY, WORKFLOW_IMPROVEMENT or NO_ACTION.
A source or opportunity is not an adopted method, available capability or real use.

The small journal in local `state/opportunities/` stores immutable observations
by content digest. Source URL plus workflow identifies an opportunity across
revisions; repeated observations replay, old observations remain, and the latest
is projected once. It adds no table, graph, service or new source crawler.
Malformed records are reported separately instead of manufacturing success.

Each record snapshots the current qualified Personal Capability Profile and
reference/adopted methods using read-only queries. Implementations, consumer
contracts, scope and usage remain those in the current profile. Unknown or
unrecorded tools are not presumed absent. A changed profile marks the comparison
stale and asks for reassessment; it does not rewrite the original observation.

## Existing entrypoints

Radar and formal Chancellor already support non-Gap discovery. Formal review now
also receives current capabilities and methods, alongside its original evidence.
`CURRENT_NEED_MATCH=UNKNOWN` is not itself a reason to reject a proactive opportunity.
Existing deterministic scores are prefilters, not proof of personalized benefit.

For a source-backed observation, put a JSON intake in `state/opportunity-intake/`:

```powershell
python run.py opportunity-record --evidence-file state/opportunity-intake/review.json
python run.py opportunities --limit 3
```

The intake needs `source` (type/name/url/revision), timezone-qualified
`observed_at`, `workflow`, `what_is_new`, `why_people_care`, `what_it_enables`,
`personal_delta` (baseline/expected_improvement/overlap/uncertainties), `try_cost`,
`risk` (tier/permissions/containment), `recommendation`, `output_kind`, `trial_plan`,
and cited `evidence` (url/kind/claim). Revision may remain UNKNOWN during discovery;
fixed reproducible identity is required separately before execution.

Recommendations are TRIAL_RECOMMENDED, WATCH, REFERENCE_ONLY or NO_ACTION.
High-risk trial suggestions route to HUMAN_REVIEW; nothing is made runnable.
The home page shows at most three curated opportunities; NO_ACTION remains in
history but is hidden from this attention surface. No new notification is sent.
Explicit intake remains available alongside the autonomous background reviewer.
Automatically reviewed low-delta results have `attention=false` and stay in quiet
history. The reviewer cannot authorize candidate execution or personal state changes.

## Value, trial and adoption

Community adoption, maintenance, releases, vendor use, citations and benchmarks
are useful trust/maturity/value evidence. They are not absolute safety proof or
measured local benefit. Separate published claims, independent observations and
local trial results; do not transfer managed-service results to an OSS SDK.

Mature public low-permission paths deserve focused entrypoint/provenance review
and a cheap experiment. Review depth and trial cost should scale with real
permissions, data and reversibility. Do not attempt to prove all mature software
perfectly safe. Low incremental value, duplication or high adoption effort can
justify NO_ACTION regardless of stars. A meaningful trial measures actual
quality, time, steps, reliability or experience, not qualification counts.

Credentials, private/sensitive data, financial systems, admin/host control,
unrestricted mounts and unreviewed persistent privileged services retain hard
boundaries. Popularity cannot grant those permissions. Reuse the existing
risk-tiered policy and contained execution substrate, not a new certification
platform. Benchmark/trial success does not produce USED.

Gap closure is not an adoption prerequisite. Existing non-Gap activation already
supports reviewed fixed implementations with an explicit adapter and evaluator.
Methods need actual workflow mechanism and verified use; do not register every
prompt as AVAILABLE. The one-shot `capability_trial.run_trial` accepts either an
open reviewed Gap candidate or `gap_id=None` with an exact reviewed opportunity
digest. Both paths use the same admission policy, independent risk facts and
Docker/WSL execution backend. Opportunity execution binds the public repository,
fixed source revision, current profile, execution contract and owned source
snapshot to the review. A changed profile or snapshot requires another review.

Opportunity receipts are immutable, replayable observations in
`state/opportunity-trials/`; existing Gap trial rows remain unchanged. Receipts
attach to the same opportunity and source pin in the CLI and dashboard. A failed
initialization is TRIAL_FAILED with benefit UNKNOWN, even when diagnostic capture
and cleanup succeeded. No receipt makes a capability AVAILABLE or USED.

[Capability renewal](CAPABILITY_RENEWAL.md) compares the current best known way
with a challenger. Overlap does not imply zero value; migration, integration,
maintenance and regression costs must enter the decision.

## Keep fresh and current limits

Reuse source freshness fingerprints, state-sensitive cadence, delta review
queue, pinned versions, evaluation and atomic promotion/rollback. Today the
GitHub monitor detects known-source changes and queues review; AUTO_UPGRADE is
still NO. General research/model monitoring and automatic regression/canary are
not implemented; one [bounded official release feed](FRONTIER_SIGNALS.md) now
supplies model/platform signals through the shared reviewer. The desired low-risk
update path is new fixed release ->
capability/risk delta -> bounded regression/canary -> promote or retain old pin.
New permissions or high-risk changes require human review. Minor low-risk updates
should not be permanently frozen merely because they are updates.

The 2026-10-04 live proactive pass used existing GitHub reads, not Gap queries:
15 source-query records, 3 focused source/release reads, and 3 personalized
observations. One document-processing opportunity merits a narrow trial; an
agent-harness bundle has insufficient incremental value and a memory system is
watch-only given overlap/cost. No installation, trial, adoption or use is claimed.
Personal details and raw observations remain local; clean installs are empty.

The existing two code/document gaps, failed trials and retrieval studies remain
reactive history. Their candidate-specific acquisition pauses do not freeze
unrelated proactive technology discovery. The 2026-10-05 LiteParse attempt
exercised this handoff without a Gap, using three synthetic PDF inputs prepared
for comparison with the existing PDF workflow. The fixed candidate failed native
initialization on the qualified runtime; parsing and workflow benefit remain
unmeasured. The decision is KEEP_CURRENT and WATCH, with no adoption. Personal
receipts and detailed evidence remain local. The next candidate-specific blocker
is a compatible contained runtime path worth its integration cost; more source
connectors are justified only when observed source coverage misses matter.
