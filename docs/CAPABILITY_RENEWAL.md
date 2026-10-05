# Capability renewal

The useful comparison is CURRENT BEST KNOWN WAY versus CHALLENGER, not just
HAVE versus DON'T HAVE. Functional overlap can still yield better quality,
reliability, speed, token/context cost, human effort, agent usability, automation,
setup, maintenance, permission scope, compatibility, workflow or experience.
Subtract migration, integration, maintenance and regression costs qualitatively.
There is no composite renewal score and newer does not mean better.

## Reuse current lineage

Existing capability/implementation mappings already support multiple implementations
and NEW_CAPABILITY, REPLACEMENT, COMPLEMENT and OVERLAP deltas. Methods and their
adoption evidence remain separate. There is no universal primary implementation
pointer: use the consumer-selected implementation when known, otherwise report
UNKNOWN. Never choose a primary merely because it was updated most recently.

An opportunity may add an optional `renewal` object with `incumbent`, free-text
`change`, qualitative `dimensions`, `migration_cost` and cited `signals`.
`incumbent` contains `kind`, `id`, `name` and `evidence`; CAPABILITY,
IMPLEMENTATION and METHOD IDs must resolve in the recorded personal snapshot.
A WORKFLOW has `id=null` and an explicit evidenced baseline; this describes an
external current workflow without registering it as an owned capability.
The challenger remains the opportunity's source and fixed trial pin. Existing
observations remain valid and immutable.

## Freshness and methods

Optional `pace=FAST` or `STABLE` is a reviewed domain choice. For FAST domains,
an unreviewed comparison or 90 days since review prompts challenger reassessment;
this is a triage default, never an obsolescence threshold. STABLE age alone does
not trigger reassessment. With no pace, use evidence alone. The opportunity read
model projects `renewal_reassessment` without rewriting observations.

The [autonomous worker](AUTONOMOUS_INTELLIGENCE.md) separately budgets challenger
search every seven days for fast delivery and thirty days for stable delivery,
or on changed profile/cited external signals. Its cadence requests evidence;
it does not mark capabilities or methods obsolete.

Signals can describe maintenance decline, deprecation, successor/fork, ecosystem
migration, stronger benchmark evidence, compatibility drift, integration cost,
lost actual use or MODEL_NATIVE_SUBSUMPTION. Evidence prompts review rather than
proving superiority. NEWER and POPULARITY alone do not trigger this signal rule.
Methods and skills can be superseded by native model/platform capabilities; cite
the changed capability and compare its actual workflow before advising retirement.
A [bounded official release intake](FRONTIER_SIGNALS.md) now supplies native
model/platform signals to the same review path. No universal multi-vendor monitor
or automatic proof of method obsolescence is implemented.

Known-source fingerprints and state-sensitive monitoring continue to use the
existing Keep Fresh queue. Changed commit/release evidence of deprecation,
end-of-life, successor, native capability or compatibility break now requests
delta review through that queue. It does not mutate adopted implementations.

## Trial and decisions

The reviewed opportunity enters the same `run_trial` policy and execution backend
as a reactive candidate. No Gap is needed for that origin. Reviews bind the exact
observation, current profile, source pin, execution contract and source snapshot;
independent high-risk facts still veto execution. Containers receive bounded
public inputs, fixed acquisition and offline runtime, and must be torn down.

The immutable opportunity trial receipt contains a comparison with incumbent,
challenger, decision, net value, migration cost, rollback and evidence. Supported
advice is KEEP_CURRENT, TRIAL_CHALLENGER, UPGRADE, REPLACE, COEXIST,
RETIRE_RECOMMENDED, WATCH or NO_ACTION. Upgrade/replacement/retirement advice
requires observed useful or significant gain and known rollback. A failed or
unknown trial cannot justify those decisions. These are advisory records, not
automatic state transitions or an uninstall system.

Actual activation still uses the existing evaluator/promotion path and callable
consumer contract. Preserve previous pin, implementation state, provenance and
history for coexistence or rollback. AVAILABLE and USED retain their existing
proof requirements. AUTO_UPGRADE=NO; automatic retirement is also disabled.

## First contained case

LiteParse was compared with the existing pdfplumber PDF workflow, whose ordinary
text and positional extraction already cover part of the proposed value. Three
small synthetic digital, two-column and image-only PDFs were prepared for equal
inputs. The fixed official 2.15.1 artifact failed native initialization because
the qualified runtime lacked GLIBCXX_3.4.31. Candidate parsing was not run;
quality, OCR, position, speed and downstream workflow gain remain UNKNOWN.

The decision is KEEP_CURRENT and WATCH a compatible contained path, with no
adoption, replacement, retirement or new AVAILABLE/USED state. This case proves
the proactive handoff and exposes real compatibility cost; it does not prove
that the challenger is better. Detailed personal evidence stays local.
