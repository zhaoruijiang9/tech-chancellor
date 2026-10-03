# Probe paired AI workflow trial

The bounded local experiment on 2026-10-03 found **MARGINAL net value** for the
current code/document processing gap. Stop this path without activation. This is
a three-task first-pass result, not a general assessment of every Probe feature.

Probe was selected from the existing formal shortlist ahead of kit, Octocode and
Lumen because its direct native BM25 search needs no embedding model, persistent
index, language server, agent or MCP service. The experiment used official
`v0.6.0-rc341` Linux musl release bytes, whose downloaded SHA-256 matched the
GitHub asset digest. Its annotated tag resolves to reviewed source revision
`10d4a76db1833f41f0129cd4739e744df14c74e6`. Binary-to-source reproducible build
attestation was not independently verified; long-term license qualification
remains unresolved. These limits did not prevent a contained public-input trial.

The 62,440,928-byte executable exposed one actual execution blocker: the previous
8 MiB per-file artifact ceiling. The ceiling is now 64 MiB, retaining the 128 MiB
total, entry count, path/type/link validation and all execution controls. The
existing profile was requalified, a real native artifact passed validation, and
an oversized-header regression proves files above the new bound are rejected.
No new substrate, database schema or activation path was added.

The fixed public source snapshot was
`b970462295c4d92e9a0b57b5094f908334a86776`. Both arms searched the same 29 explicitly
listed code/document/test files using identical broad terms derived from each
maintenance question, with 12,000-byte / 3,000-token context ceilings. The baseline
used existing Git and Python AST blocks plus merged grep windows; Probe used one
offline BM25 search. No preselected correct symbols or files were supplied. The
baseline is a bounded workaround, not an optimal retrieval system. Probe used
default result ranking with explicit resource/output limits, not a tuned query
pipeline.

Six tool-free, ephemeral calls to the same existing `gpt-5.6-sol` model at low
reasoning effort completed the downstream tasks. Arm names and grading oracles
were withheld. Source-based semantic grading checked executable API reproduction,
an in-memory repair oracle and existing recovery/trial/gap regressions. The model
did not judge itself. Source input was public and explicit; the candidate runtime
had no credentials or network and received only read-only mounts. The existing
trusted AI facility received the same public context and no candidate code access.

| Maintenance task | Baseline / Probe context tokens | Downstream result |
| --- | --- | --- |
| Listed repository detail returns 404 | 2,190 / 1,327 | Neither locates the complete card/route mismatch. Baseline falsely asserts a namespaced-ID cause; Probe states uncertainty and proposes a conditional ID repair. |
| Recover after persisted review and processing crash | 2,103 / 2,556 | Baseline explains saved-decision identity, history deduplication and projection guards but lacks numeric retry/stale recovery details. Probe supplies retry constants, but lacks storage deduplication and the projection-complete guard. |
| Offline trial through AVAILABLE / USED / FILLED | 2,343 / 2,688 | Probe supplies exact closure matching that baseline lacks. Neither supplies the narrow trial admission API and complete promotion plan; Probe blurs trial evidence with qualification evidence. |

Both arms fully completed **0/3** predeclared tasks. This is no demonstrated
task-completion improvement, rather than evidence that all their statements are
wrong. Probe exchanged some useful facts for omissions elsewhere. Combined context
estimates were 6,636 versus 6,571 tokens; actual model input was 37,711 versus
37,625 tokens. The tiny aggregate reduction is not a capability win. One cached
baseline call and normal service variation also prevent a latency/cost advantage
claim. Human effort, monetary cost and interactive retry savings remain UNKNOWN.

No candidate query refinement, second candidate trial, persistent integration or
further certification followed this marginal result. Further retrieval would be
needed in all three tasks; none was performed in the controlled first-pass test.
The native candidate, tokenizer measurement dependency, container build and small
owned adapter add setup complexity versus the baseline. The model's shared
code-mode-disabled diagnostic did not trigger a tool call or prevent JSON answers.

Trial evidence is append-only and observation-only. A benchmark is neither a
real-use invocation nor a reason to select or close the gap. Earlier Repomix
failures and MARGINAL observation remain preserved. Detailed prompts, outputs,
oracles, resource/cleanup receipts and grading reside in the ignored local
`state/shortlist-value-v1/` evidence directory and its final report.
