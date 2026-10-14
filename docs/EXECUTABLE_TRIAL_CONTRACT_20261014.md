# Executable trial contract: Athena local retrieval

START_HEAD = `4e37b12004f45e0d6c78287229c2ccec2df09bda`

One real candidate preparation, one completed candidate execution. No new
discovery, scheduler trigger, recipe family, runtime platform or production
integration. The candidate's code was executed only inside the existing
offline Docker/managed Python boundary.

## Selection

| Candidate | Potential personal delta | Testability / decision this round |
| --- | --- | --- |
| Athena-Public | Portable Markdown memory retrieval across sessions | Selected: explicit local FTS API; isolated synthetic corpus, no third-party dependencies on this path |
| TraceDecay | Typed code relationships and impact context | Valuable; normal indexing requires a daemon, Rust/binary artifact and storage setup. Tree metadata request timed out. Not prepared or value-rejected |
| OpenSpec | Traceable change artifacts and resumable workflow | Valuable; requires fixed npm dependency build and a writable scratch workflow. Existing review predates current profile. Not prepared or value-rejected |
| agentic-awesome-skills | Stack validation and install-plan preview | Possible increment beyond the existing skill index; smaller gap than persistent retrieval; not prepared |
| nanobot | Shared, resumable agent sessions | Broader gateway and provider/mock-server setup; not prepared |
| VecMem | Local memory retrieval and deletion | Source/API shape still unresolved; not prepared |
| Kition | Unified desktop knowledge workspace | Desktop/provider integration enlarges this trial; not prepared |
| RayCodes | Local synthetic FinOps audit | Requires headroom/Ollama model preparation; narrower personal fit; not prepared |
| diagram-design | Branded, portable diagrams beyond architecture | Overlap with used Archify; agent-host artifact comparison needed; not prepared |

These are selection tradeoffs, not nine new preparation failures. Athena had
not reached the prior generic preparer. That preparer handles three transforms
and cannot express corpus → index → query → source excerpts; no new generic
shape was added.

## Contract and reproducibility

- Fixed Athena 10.0.5 source: `4d384bd95a32a06aa11157670b78d5971dfb2411`.
- Unmodified five-file stdlib FTS import closure (`ExocortexFTS` included) and license.
  Each downloaded file matched its Git blob identity. Full Athena SDK,
  lifecycle, IDE hooks, MCP, vectors, cloud and package installation were excluded.
- Candidate-specific runner stages the corpus in ephemeral `/tmp`, builds an
  index, searches, reopens it, then deletes one document and rebuilds.
- Existing admission, independent risk facts, common Python authority,
  reviewed snapshot, Docker execution, output bounds, cleanup and immutable
  Opportunity trial journal were reused. Review/source/profile/input bindings
  are retained in the local evidence. A one-shot claim prevents replay.
- Python 3.11.17 image:
  `python@sha256:31feac62e3aa66d2cdddb4e1f80f839d8f14ad02b98b77e7eee90df6dc65f0c5`.
  Offline; non-root; read-only source/input; zero writable host mounts;
  60 seconds, 256 MiB, 1 CPU, 32 PIDs; bounded ephemeral scratch/output.
- First preparation found the existing Docker engine stopped. The existing
  Docker Desktop start command restored it; no candidate code ran in that
  failed preparation. No new environment was built.
- Reproduction entry: `scripts/trials/athena_fts_trial.py --root <project>` with
  the project's existing Python and `PYTHONPATH=src`. It needs the fixed
  observation and pinned tree metadata retained in local evidence, and refuses
  an existing claim. It is an evidence-specific trial, not an installed capability.

Input and criteria are committed under `scripts/trials/`. Local immutable
source/contract/raw output/receipt are under
`state/contract-coverage-20261014/`; execution run `1791977347615819400`.

## Observed result

18 synthetic Markdown records; eight declared retrieval tasks, including
current/superseded decisions, conditions/negations, identifiers, an exact
phrase, prefix lookup, Chinese and duplicate evidence.

Baseline: case-insensitive literal term/phrase search with two lines of
context and competent manual selection. It retains every matching document;
no first-N truncation. The same keyword reformulation is available to Athena.
Baseline text is preloaded; per-query timing is diagnostic, **not a fair disk
I/O or scaling benchmark**. No time advantage claim rests on those numbers.

| Observation | Athena | Baseline |
| --- | --- | --- |
| Relevant record found | 6/8 first query; 7/8 after keyword retry | 8/8 |
| Required conditions retained in supplied excerpts | 7/8 | 8/8 |
| Delivered excerpt bytes, including match/line markers | 2,445 | 2,180 |
| Duplicate retry evidence | Both copies returned | Both copies returned |
| Current vs old decision | Current ranked first in two tasks; human interpretation still needed | Both records shown with status and line numbers |

Special identifiers, phrase and prefix lookup worked. Natural question
`DOC-123: what was decided?` returned no hits until shortened to `DOC-123`.
Chinese `缓存 失效` returned no hits although its decision exists. Index
reopening retained recall; deletion plus explicit rebuild removed the record
(18 → 17). Container exit 0, 1.513 seconds including container work, destroyed;
input unchanged; dependency artifact not created. No paid API calls.

TRIAL_RESULT = **MARGINAL**; ADOPTION_DECISION = **NOT_ADOPTED** for the
reviewed offline FTS capability. Ranking and a callable persistent index are
convenient, but this representative workflow gained no coverage, retained
conditions, reduced reading, deduplication or fewer interpretation steps over
the competent baseline. This is not a claim that untested Athena lifecycle,
hybrid/vector retrieval or IDE integration has no value. No further tuning or
benchmark was done to make the candidate win.

## Product consequence

The raw TRIAL_RECOMMENDED observation is preserved; its verified real receipt
now projects **NO_ACTION / NOT_ADOPTED**, not WATCH or another pending trial.
The read model previously applied outcomes only to `automatic_trial=true`;
that incorrectly ignored candidate-specific/manual execution. A scoped fix
consumes verified completed trials regardless of origin. It grants no new
execution, adoption or usage permission. One existing regression test now
protects positive and marginal manual outcomes, immutable replay, unchanged
profile and revision-specific evidence. No test-count increase.

Receipt digest:
`0bcc858cae3098b2bedfbdcc90b03786cc882a2dcb68b5a1ae608fb5e53f8a85`.
Journal validation has no errors; re-recording the receipt is idempotent.
Profile unchanged: **4 user capabilities / 3 infrastructure / 3 used user
capabilities / 2 adopted methods**. New capability and new use: **0**.
Nothing was inferred USED from this representative trial.

Scheduler read-only check: no newer natural run. Chancellor remains latest
natural FAIL (2026-10-14 10:44:23 CST, result 1); Radar latest natural FAIL
(2026-10-13 20:30 CST, result 1). Next existing triggers: October 15 03:30
and October 16 20:30 CST. No task definition or trigger was changed.

Focused regression: **36 PASS**. The one final complete suite after all
implementation changes: **451 PASS, 107.283 seconds, exit 0**. Test count
unchanged. Local evidence: `full-suite.err` and `full-suite-status.json`.

PUSH = NO; NO RELEASE; `v0.2.0` unchanged.
`D:\money`: NOT ACCESSED / NOT SCANNED / NOT MOUNTED. Secrets not read.
