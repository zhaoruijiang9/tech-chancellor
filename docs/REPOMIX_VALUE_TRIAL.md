# Repomix bounded value trial

Local evidence from 2026-10-03 changes the decision from a source-policy blocker
to a measured value decision: **MARGINAL for the current bounded context gap**.
Do not integrate this path as AVAILABLE solely because it runs successfully.

The official compiled `repomix@1.18.1` artifact was acquired with verified downloaded
registry SRI. Registry provenance claims source revision
`80b4280a9196feace092fc672dfe2b5fac62ef08`; this differs from the earlier source-only
review at `0b3f82b401bbc520fd1aca67c06d24e40a868d3e`. The provenance statement was
inspected, not independently cryptographically verified. Both ZIP source archives
contain 11 links whose lexical relationships pass the explicit root-confined
metadata policy; no links were materialized on the host.

An owned direct-library adapter ran twice in the existing non-root Docker/WSL
profile, with offline runtime, no credentials, read-only explicit inputs,
ignore-scripts installation, dev/optional dependency omission and full cleanup.
Malicious config/processor marker fixtures did not fire. Both valid runs produced
identical contexts and budget outcomes. Trial success does not prove every optional
Repomix feature, universal safety or downstream task correctness.

Both arms used the same 15-file public source snapshot at
`05175179022e97dcf1ab3cc74707e2c420963561`, deterministic term-based file retrieval
and 12,000-byte/3,000-token budgets per task. The code+documentation task reserved
one document identically for both arms. The baseline used Git plus Python AST
blocks and merged grep windows. Its equal per-file allocation can omit large
functions; this known limitation is part of the comparison, not an optimal baseline.

| Representative self-development task | Baseline bytes / tokens | Repomix bytes / tokens | Bounded result |
| --- | --- | --- | --- |
| Retry/replay persistence across files | 1,761 / 400 | 9,343 / 2,322 | Fits; retains all six declared literal/path checks versus five for baseline |
| Python/browser review-only and human-action projection | 3,777 / 962 | 17,738 / 4,245 | Exceeds both budgets; withheld by adapter |
| Code/docs qualification, availability, use and closure | 4,954 / 1,005 | 22,748 / 5,160 | Exceeds both budgets; withheld by adapter |

The first task gains a broad navigational outline and the retry-limit constant,
at almost six times the baseline token count. Its compression omits branch bodies
and truncates multiline SQL into a structural line; literal retention does not
establish a complete explanation of replay behavior. It also includes unrelated
scheduler/health details. The other two tasks cannot deliver context under the
declared limits. The library's tokenBudget setting is enforced by the CLI after
packing, not an automatic reducer in pack(); the owned adapter enforces rejection.
Adding repeated scope selection would increase workflow work and has no measured
benefit here.

Shared retrieval means no discovery improvement can be attributed to Repomix.
Some declared relevant files/facts were absent from the shared retrieval or
baseline: neither arm establishes complete unknown-codebase discovery. Human/agent
effort reduction and downstream model correctness were not measured and remain
UNKNOWN. These limits prohibit a broad claim that Repomix is useless; they support
stopping this narrow integration for this gap rather than extending certification.

Preserved failed attempts include an npm 403 download failure (not repeated after
bounding acquisition concurrency), two artifact
limit failures caused by an unnecessary optional compiler, and two runs with an
owned-adapter path mistake that returned no files. Those empty runs are invalid
comparisons. The valid experiment used absolute explicit paths and a nonempty-file
assertion. No failed/invalid receipt was reset or counted as value success.

Personal Capability Profile remains 5 AVAILABLE / 2 USED. This experiment adds
zero AVAILABLE, zero USED and no gap closure. The next useful step is a candidate
from the existing shortlist that improves relevant context selection and packing
under the actual budget, rather than another exhaustive source audit of Repomix.
Detailed local receipts live in ignored `state/value-first-v1/` and the local report.
