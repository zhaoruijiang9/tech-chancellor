# Evidence-directed retrieval method

Experimental consumer strategy for a maintenance question on unfamiliar source.
The first metric is completing the diagnosis and repair/validation plan within
the existing finite budget. More context, a longer checklist or an asserted
COMPLETE is not success. This method adds no tool, persistent ledger, stop guard,
service, schema or project-specific rule.

## Method text

Use the following short policy when selecting retrieval actions:

> Choose the next action to resolve one consequential unknown, not to collect
> more mentions. Briefly name the missing claim, a source anchor already delivered
> (or why initial discovery is necessary), and what the action will discriminate.
>
> Prefer the smallest source body/window that can close that claim. Once a useful
> file, call, import, identifier or source cursor is known, follow it before another
> broad keyword search. Use symbols to locate an enclosing implementation, literal
> references to find its callers, and read/inspect to establish actual branches.
> A second action in the same batch should address an independent unknown; do not
> guess the unseen result of the first action.
>
> At a boundary, follow the concrete value and its owner: API/producer to writer
> and SQL; reader to consumer/projection; config to runtime use. Compare identities
> and scopes at each boundary instead of assuming similarly named receipts or
> states are interchangeable. For failure, follow the throw/return through the
> enclosing caller and complete handlers, including tuple catches, then the
> persisted outcome and its reader. Do not infer the outer outcome from an inner
> branch alone.
>
> A literal miss means that query did not locate evidence. Change route using
> actual filenames, syntax, imports/calls, surrounding source or narrower symbols;
> do not repeat display-language guesses. Negative evidence needs an inspected
> authoritative path. Continue a truncated relevant branch from its cursor instead
> of rereading the prefix. Reuse delivered facts, obey the read-window limit, and
> reserve remaining actions for the highest-impact unresolved relationship.
>
> Stop once the requested diagnosis, necessary causal links, small actionable
> plan and meaningful regressions are supported. Otherwise state precisely what
> remains unknown. A citation location or symbol list does not prove behavior.

## Applicability and limits

This policy leaves the model responsible for identifying consequential unknowns,
ranking actions and judging source meaning. It does not resolve references or
guarantee semantic completeness. The few general boundary examples above are
software-understanding heuristics, not a mandatory traversal order or repository
business ontology. The same source tools and budget must be used in a comparison.

The policy above was frozen before model output. Three new maintenance holdouts
used source revision `bc9a3e729c7a06bbb703241e66dc64700c0a0ac0`, identical tools,
model and hard budgets in both arms. No oracle locations were supplied to the AI.

## Evaluation and decision

| New maintenance task | Baseline completion | Method completion | Fully met critical groups A / B |
| --- | --- | --- | --- |
| Archive metadata acceptance versus executable refusal and persistence | PARTIAL | PARTIAL | 3/5 / 4/5 |
| Corrected method receipt through current and generated projections | PARTIAL | PARTIAL | 2/5 / 1/5 |
| Capped scan observations, partial failure, counts and review handoff | PARTIAL | PARTIAL | 0/5 / 1/5 |

Task completion is **0/3 in both arms**. PARTIAL is not PASS; group coverage is
secondary description, not a composite score. Both arms used 30 retrieval calls
and 18 model turns. Method output tokens rose from 9,094 to 11,564 and measured
latency from 309.020 to 343.607 seconds, despite lower delivered-source bytes.

The configured `gpt-6.1-sol/high` was rejected by the trusted CLI ChatGPT channel
before retrieval or task answers. All six failures remain NOT_EVALUABLE. One
configuration-only repair retained the same questions, source, oracle, policy,
schema and budgets and used the locally supported `gpt-5.6-sol/high`, also the
existing Stage-B model. Results apply to that configuration only. They do not
measure the unavailable model or a causal improvement over earlier medium-effort
experiments with different questions and source scope.

The method still confused method receipts with capability real-use fields,
requested a forbidden 180-line window, and located authoritative functions too
late to inspect them. It improved selected facts without closing the required
materializer, transaction, projection and handoff chains. Naming an unknown and
explaining an action did not ensure the action actually resolved it. Six method
turns also exceeded the requested 60-word explanation target; all actual token
costs were counted, and no retrieval quota was increased.

An explicitly post-hoc oracle-assisted check delivered selected required source
windows with the same broker in 5/9/8 calls and 19,155/24,587/31,526 bytes. It proves
source accessibility only: it excludes the cost of finding locations, is not AI
task completion, and does not establish autonomous tool sufficiency. These
specific omissions do not prove a need for a new retrieval backend or graph.

Decision: **EXPERIMENT_ONLY / NOT_ADOPTED; stop engineering this method**. Keep
third-party acquisition paused. The next question is whether a supported stronger
model or a different finite task strategy closes these chains on fresh holdouts.
No product code, registry, scheduling, activation or capability state is changed;
no AVAILABLE, USED or FILLED receipt is created. Existing parent/child gaps and
all historical evidence remain intact.

Full local evidence is retained in `state/evidence-directed-method-v1/` (original
freeze, prior-trace analysis and provider failures) and
`state/evidence-directed-method-v1-repair1/` (repaired freeze, all six complete
traces, exact protocol replay, source-based grading and state checks). The ignored
report is `TECHCHANCELLOR_EVIDENCE_DIRECTED_RETRIEVAL_METHOD_V1_REPORT.md`.
