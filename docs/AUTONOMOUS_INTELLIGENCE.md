# Autonomous opportunity and renewal loop

`python run.py autonomous-cycle --limit 3` performs bounded incremental discovery,
incumbent challenger search and formal opportunity review. The existing scheduled
Chancellor wrapper calls it before the existing activation worker. Stage-B retains
its original reactive and legacy packet contracts. No new service, scheduler,
event bus, database table or trial engine is introduced.

## Incremental work

The cycle rotates three configured Radar queries per day across mature/community
and frontier exploration. When both query pools exist, each cycle includes both;
the spare query alternates between them. A new query uses the
configured lookback (bounded to 7–90 days); later runs use its successful watermark
with one-day overlap. Each search reads at most ten hits, sorted by recent update
without a language restriction. The mature lane keeps `stars:>100`; the frontier
lane has no star floor or ceiling, using recent creation or update instead.
An absent lane consumes no capacity. A failed query does
not hold the rotation or other successful query watermarks hostage. Existing
Radar scoring is a prefilter. The controller enriches up to two unseen/changed
external candidates and queues fixed-source reviews. Description, topics, pushed timestamp
and personal profile digest suppress unchanged re-enrichment; stars alone do not
change that fingerprint. Completed packet identity also suppresses replay.

Each collection selects at most one due current capability or adopted method and
searches for alternative delivery using small capability query hints. This
challenges the workflow rather than only checking an installed package version.
An empty search records no challenger evidence and retains the incumbent. The
existing known-source monitor checks at most two due sources; one pending source
delta can enter the same queue. Completed delta review updates review freshness,
never implementation pins or ownership.

Fast AI/agent/context/skill/architecture delivery gets a seven-day default
comparison cadence; stable platform delivery gets thirty days. These are review
budgets, not age-based obsolescence. Changed personal profiles or new cited
model/platform/research/method signals can also request reassessment. The advisory
freshness helper's ninety-day default is separate from worker cadence. No age
rule replaces or retires anything.

Discovery, known-source monitoring and backlog enrichment share the GitHub
metadata budget (48 by default). The discovery client reserves a quarter of that
budget, capped at ten requests, for monitoring. Monitoring uses at most ten of
the remaining requests. Community pages and the official feed have separate
limits. If local observations are enabled, the release watcher also reads one
npm metadata response and optionally one matching GitHub release.

An autonomous cycle defaults to six Stage-B slots out of twelve model calls.
An explicit `--limit` can lower that cap. Ready host decisions go first and
unanswered requests leave the slots available. This also applies when selecting
previously observed sources for enrichment. The same repository stays excluded
while awaiting an answer, and the shared metadata budget still applies.
Up to two of the remaining slots
go to new entities. Collection runs once per local calendar day, with four hours
of backoff after a failed attempt. Packet retries use the existing three-attempt
ledger with delays of 60 and 120 seconds. Replaying a completed renewal leaves
its original review date intact.

The source-delta slot rotates across eligible repositories. A stale observation,
an exhausted request or an outstanding packet cannot monopolize it. Each target
commit and release pair has its own review ID. If the source changes during
review, the old row remains visible as `SUPERSEDED` and a late answer cannot
update the replacement. Minor follow-up commits retain the original baseline
and retry count. A completed review changes freshness only.

## Formal review and attention

An opt-in opportunity packet binds repository identity, head pin, bounded source
evidence, current profile, previous trial/cost evidence and an explicit incumbent
when applicable. Stage-B claims, retries and completes it. The configured Codex
reviewer uses an empty temporary directory and strict JSON schema. User config,
shell, browser, apps, memory, hooks and execution tools are disabled. External
text is evidence only; GitHub tokens are not passed to the reviewer. Detected
tool use invalidates output. Code binds source/pin/profile/workflow/citations.

Validated interpretations are cached by exact packet digest before projection.
A projection retry reuses them; invalid output creates no opportunity.
Independent policy facts can raise the human gate despite a low-tier proposal.
The immutable Opportunity journal remains separate from AVAILABLE, adopted
METHOD and USED.

Only a strong, concrete potential workflow improvement with TRIAL_RECOMMENDED or
WATCH enters the attention surface. POSSIBLE/LOW/UNKNOWN, reference and NO_ACTION
results stay in history with `attention=false`. Existing reviewed records remain
compatible. `opportunities` shows curated attention; internal
`list_opportunities(..., include_no_action=True)` reads quiet history. The loop
sends no external notifications and grants no installation or update permission.

## Trial and source limits

When a review proposes a method, `METHOD_TRIAL_RECOMMENDED` asks a person to
compare the procedure on public examples. A higher risk tier still requires
human review. Method advice never inherits a code trial outcome for the same
repository and pin. It cannot start download preparation or authorize execution.

The loop automatically produces trial advice or a human gate. It does not execute
arbitrary source-selected trial plans. Unattended execution still requires a
fixed reviewed adapter, reproducible source snapshot, explicit public inputs,
supported contract and meaningful evaluator through the existing contained path.
No credential, private host data, financial project or privileged service access
is granted. Automatic execution, upgrade and retirement remain disabled.

Automatic coverage is GitHub discovery/known sources, two fixed public community
surfaces, and one fixed official
model/platform release feed. [Frontier Signals](FRONTIER_SIGNALS.md) describes its
bounded incremental intake, native source identity and evidence boundaries.
Other cited MODEL/RESEARCH/PAPER/PRODUCT/METHOD journal signals can inform renewal;
their intake remains explicit. This is not a universal vendor/research monitor.

## New-entity exploration

GitHub's all-language weekly Trending board exposes emerging projects including
general technology. The Skills.sh directory supplies coding-agent projects. Old
`SKILLS_WEEKLY_TRENDING` configurations resolve to `SKILLS_DIRECTORY`.
The first listed skill for a repository retains its displayed position.
A listing can be an alias. A GitHub 404 for a single directory lead stays
visible in the metadata record and the system view, and grants no intake.
If the entire directory is unresolved, the failure is also reported at scan
level. Page errors, rate limits and network errors remain scan failures.
Directory positions carry no weekly growth claim. Each page is a credential-free public GET capped at 1 MiB,
20 seconds, and forty distinct repositories. Only fixed page URLs are fetched;
page scripts and linked artifacts are never executed. Source shape/access failure
is explicit, not a successful empty discovery result.

The existing GitHub client resolves at most twelve community links, alternating
between boards. Duplicate identities merge their provenance; the existing pinned
skill index also participates in autonomous intake. Pure nonmaterial Radar index
invocations remain in logs but do not redefine the review's incumbent snapshot;
actual material use still does. The packet uses the post-intake snapshot so a
genuine use change cannot immediately invalidate its own review. At most twelve candidates are
selected, with eight places reserved for new entities and room for a general
technology lead without displacing frontier representation. Candidate selection,
enrichment and discovery packet preparation mix frontier and mature samples when
both are present, then fill the remaining shared capacity. The two new-entity
Stage-B slots also retain that mix regardless of filename order. Frontier samples
retain recent-query order after relevance; they are not re-sorted by stars.
Mature samples can use attributed momentum/lifetime stars as soft tie breakers.
Low stars do not establish novelty; novelty remains UNKNOWN until the actual
capability mechanism is compared with the personal profile. Stars do not grant
review eligibility, adoption or use. Official repository evidence and community discovery claims remain
distinct in the existing review packet.

Paper implementation/research workflow repositories have the same star-free
frontier path, and formal review separates research claims from community
adoption. Independent papers and non-repository methods still enter through the
existing explicit cited signal intake; this change does not add a paper crawler
or pretend to provide autonomous research coverage beyond those boundaries.

`state/discovery-observations/<scan>.json` preserves raw community leads, metadata
budget deferrals, observed identities and provenance. Search observations still
use the existing database table, including unchanged archived hits. Unresolved or
unreviewed budget deferrals are not counted as noise or no-value decisions. The
Opportunity journal, adoption and real-use semantics are unchanged.

## Runtime and observed case

Atomic checkpoints live in `state/autonomous-intelligence.json`; validated packet
interpretations and redacted CLI failures in `state/opportunity-reviews/`;
immutable cycles and a latest pointer in `state/autonomous-loop/`.
`health.autonomous_intelligence` reports the last observed cycle separately from
scheduler, review failures and personal state. Old failures remain; an idle cycle
is not fresh discovery evidence.
The `frontier_collection` receipt and `health.autonomous_intelligence.frontier_source`
separate non-repository intake from GitHub work. The shared model cap remains three.

The first real cycle retrieved six bounded hits and automatically evaluated Ruflo
as a quiet WATCH. Architecture renewal compared current Archify with Diagrams;
two CLI failures backed off, then the same packet completed with KEEP_CURRENT /
NO_ACTION. Both were quiet, with no trial or adoption. An unchanged repeat through
the existing Windows task used zero network requests and model invocations, and
completed with exit zero. Its prior launch refusal's cause and future unattended
launches remain unproven. Detailed personal receipts stay local.
