# Bounded fact-chain controller experiment

This forward-only study corrects the response-budget protocol and tests a small
stop controller on three new maintenance questions. It follows the
[earlier interactive pilot](BOUNDED_INTERACTIVE_FACT_CHAIN.md); that pilot, its
failed Kit attempt, and all prior trial decisions remain historical evidence.
No third-party discovery or candidate execution was performed in this study.

## Minimal mechanism

`pti.bounded_retrieval` operates on an explicitly supplied frozen public corpus.
It has no filesystem, provider, database, activation or network operations.
Both comparison paths receive the same list, literal search/references, Python
AST symbols, source read and function-inspection operations. References are
literal occurrences, not resolved relationships. Existing stdlib AST and text
inspection are reused; no graph, embedding index, daemon or framework is added.

The broker serializes the complete UTF-8 reply before charging it, including
status, truncation, continuation cursor and refusal reason. It removes whole
source rows until the response fits both the per-response and remaining total
limits. A partial source window points to its first omitted line. If even the
first row cannot fit, the reply reports insufficient budget without skipping
that row. If metadata cannot fit, a minimal response is delivered; below two
remaining bytes, nothing is delivered or charged. The local audit event records
that delivery failure. It does not promise impossible error metadata within a
smaller remaining budget.

The model defines a small ledger of task-specific information needs. Previously
declared critical needs survive omission and cannot be downgraded. A need cannot
close on source ranges that were not delivered. A complete proposal with known
critical unknowns and safe budget remaining is deferred. A supported complete
ledger may stop with unused budget; exhaustion permits insufficient evidence.
Two distinct empty literal searches plus an explicit reason and no pending
source continuation permit an early insufficient-evidence proposal. This is a
narrow heuristic, not proof that repository-wide information gain is impossible.
Exact duplicate requests are refused and charged, encouraging transcript reuse.

The ledger checks evidence delivery and declared unknowns. It does not establish
that a citation proves a claim, detect every omitted dependency, choose queries,
or adjudicate correctness. External source-based grading remains necessary.

## Frozen comparison

Source revision: `fd8c16f8b4aadeccd2f202eec2ef6dab8bc9eac2`. Before any model output,
65 public source/docs/test files, questions, five critical oracle groups per
question, completion criteria, method/runner hashes and budgets were frozen.
The questions concerned rejection versus a new formal review, dashboard feedback
versus the activation queue/projection, and build-timeout receipts versus layered
cleanup, functional rejection and platform qualification. They require unknown
structure discovery and cross-file reasoning; old F1/F2/F3 were excluded.

Both arms used the existing trusted `gpt-5.6-sol` CLI at medium effort with native
tools disabled, ephemeral sessions and no direct repository access. The baseline
chose its own retrievals without a ledger. The controller added the ledger and
stop assessment. Task order was A/B, B/A, A/B. Each episode allowed six model
turns, ten retrieval calls, 40,000 complete new-response UTF-8 bytes, 7,000 bytes
per reply, 150,000 reported input tokens and 600 seconds. Controller feedback
was charged to the same response budget. Prompt/history/ledger retransmission
was measured separately through model input tokens, not counted as a new tool
reply. No second tuning run was performed.

| Observation across three tasks | Baseline | Controller |
| --- | ---: | ---: |
| Fully complete tasks against all critical oracle groups | 0/3 | 0/3 |
| Fully met critical oracle groups, with remaining groups partial | 3/15 | 3/15 |
| Retrieval calls | 30 | 30 |
| Model turns | 18 | 18 |
| Complete new-response bytes, including control feedback | 86,662 | 76,938 |
| Reported model input tokens | 266,076 | 322,564 |
| Reported model output tokens | 7,401 | 20,071 |
| Total observed episode time, seconds | 314.840 | 622.690 |
| Stops with critical unknowns and all relevant budgets remaining | 0 | 0 |

All six episodes were valid and replayed exactly, with no native tool calls and
no budget violations. Both arms exhausted retrieval calls and model turns.
The baseline self-labelled every final answer COMPLETE, despite critical missing
evidence. The controller returned INSUFFICIENT_EVIDENCE for all three; it rejected
one final COMPLETE proposal with an open critical need. No earlier stop proposal
was deferred, so these episodes do not measure a natural premature-stop rescue.
Ten regression tests establish that policy separately. PARTIAL is not PASS.

The controller did not establish task-completion improvement. It added input,
output and latency cost while leaving query selection to the model. H1 confused
formal decision packet identity with qualification digest identity. H2 consumed
calls on English display phrases and metadata while missing persistence and
projection bodies. H3 reached the timeout/consumer relationship but omitted
platform qualification and the outer worker catch. These are concrete retrieval
and semantic reasoning failures; a stop guard alone does not resolve them.

A separate, explicitly post-hoc oracle-assisted diagnostic delivered selected
missed causal source windows in 6/10/7 calls and 25,561/20,658/26,261 bytes.
It tests source accessibility only. It is not blind AI task completion, does not
cover every oracle/test/doc requirement, and is not a controller result. It gives
no evidence that a resolved graph or another tool is necessary for these misses.

## Product decision and evidence

Observed primary blocker: METHOD, particularly information-need/query allocation
and identity/exception/projection reasoning. Sufficiency of an inexpensive method
for autonomous completion remains UNKNOWN. Three one-shot pairs cannot establish
general tool sufficiency or intrinsic tool inferiority. A stable absent-tool
capability pattern was not demonstrated, so no new Discovery Intent is justified.
Keep third-party acquisition paused and the controller experimental; no registry,
scheduled workflow, activation or adoption integration is added.

Full local evidence is retained in `state/fact-chain-controller-v1/`, including
the pre-output freeze, every model prompt/event/action/result, exact protocol
replay, semantic grading, explicitly labelled reachability diagnostic, tests and
before/after business rows. The ignored local report is
`TECHCHANCELLOR_BOUNDED_FACT_CHAIN_RETRIEVAL_CONTROLLER_V1_REPORT.md`.
All 391 product tests passed. All 38 business tables and the complete Gap/profile
projection were unchanged: five AVAILABLE, two USED; parent and confirmed child
remain open and unselected. NEW_AVAILABLE and NEW_USED are zero. D1, historical
trials, UNKNOWN evidence and independent human gates are preserved. Protected
trading paths were not accessed, scanned or mounted. No push, release or tag move.

The [evidence-directed method follow-up](EVIDENCE_DIRECTED_RETRIEVAL_METHOD.md)
tests next-action selection without another ledger or stop guard. Three new
holdouts still yield 0/3 completion in both arms. The method stays experimental,
is not adopted, and receives no further engineering; these accessible omissions
do not establish a new tool capability requirement.
