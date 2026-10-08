# Capability flow and proportionate verification

An approval permits the reviewed scope. It does not create an execution plan.
The library now shows a waiting item only when a live activation job or a concrete
plan exists. A stopped attempt shows its actual result. A human gate explains the
specific provider, cost, data or permission choice, rather than asking for the
same review approval again.

Financial subject matter alone is not financial-account access. A public or
synthetic offline computation can be low risk; credentials, protected data,
broker actions, persistent services, admin and host access retain their gates.
The actual entrypoint and execution contract decide the scope. A component trial
does not qualify an entire trading framework.

## Prepare an ordinary runtime, then execute

The user authorizes ordinary development runtimes and official base images.
This permits project/container preparation, not credentials, account access,
admin changes, protected roots or Docker socket mounts.

```powershell
python run.py prepare-runtime python
```

The small Python helper resolves the official `python:3.11-slim-bookworm` image
to a Linux/amd64 digest, pulls that digest and tests Python 3.11+ through the
existing offline, nonroot, read-only-input executor. It records the local pin in
`state/python-runtime.local.json`; use that exact image in a Python execution
contract. A verified cached image is reused. An evicted image is restored at the
same digest before candidate execution. No Python packages are installed by the
helper. Existing Node qualification remains unchanged.

Runtime download/probe failures are `RUNTIME_UNAVAILABLE`, with the existing
bounded retry behavior. They do not record candidate failure, revoke availability
or demand a new review approval. Invalid local receipts and mismatched image pins
remain execution rejections. Candidate exit/results retain their existing meaning.

## Watches have an end

The ignored `state/capability-flow.local.json` contains optional notes keyed by
repository or opportunity ID. A `watch` needs `missing_evidence`, a concrete
`reassessment_trigger`, and an ISO timestamp `review_after`. Before that deadline
the UI explains what it is waiting for. After the deadline, or without a concrete
condition, it projects searchable history. A date is a stop condition, not an
automatic recurring review or a reason to call the evaluator again.

An unrelated profile change does not turn a conditional WATCH into a demand for
another review. Original observations, feedback, failures and decisions remain
unchanged. Reference-only material is still available for task-directed lookup.
The library separates conditional watches from history.

## Use a method once, then keep or stop using it

Methods already support `WORKFLOW_MECHANISM` plus `VERIFIED_USE` as ADOPTED.
They do not need executable qualification or repeated benchmarks. The
`method-use` command records one explicit successful workflow use, with existing
mechanism and result files, benefit and rollback. The command binds the files by
hash and replays idempotently. It records the caller's observed use, not an
independent benchmark or evidence that an entire framework was installed.

A bounded JSON file in `state/method-use/` provides `method_id`, `workflow`,
`mechanism`, `result`, `benefit`, `rollback`, and `outcome=SUCCESS`.

```powershell
python run.py method-use --evidence-file state/method-use/current-task.json
```

The verification-loop procedure is lightweight: name the actual user outcomes,
run focused checks while changing their behavior, inspect the resulting workflow,
then use the full suite for an important integration commit. Keep the actual
output as evidence. On the next task, reuse only the relevant checks. Stop using
the procedure when its cost exceeds its benefit; it installs no services or hooks.

## Keep the useful part of a completed trial

Whole-tool adoption, scoped component adoption, method harvest and no action are
consumption choices, not additional lifecycle states. A completed trial can
justify one without the others. Retain the source's original outcome and history.
Do not return a rejected tool to WATCH just because a useful practice was found.

For a plausible practice, write a small mechanism, link it to the source through
the existing `methods.source_id` and nonqualifying reference evidence, and try it
once in the actual consumer workflow against a fair current approach. Record
concrete benefit and costs; use `method-use` only after successful observed use.
Otherwise take no action. No generic harvesting queue or new evaluator is needed.

The Personal Capability Profile includes verified methods separately from
executable capabilities. A method derived from a rejected tool neither makes
that tool AVAILABLE nor satisfies an executable Gap. For research with competing
interpretations, [evidence-conditioned synthesis](EVIDENCE_CONDITIONED_SYNTHESIS.md)
provides one optional direct-analysis prompt; it adds no roles or calls. Inspect
its use evidence and limits before reuse. Other tasks can simply omit it.

## A small callable tool

Codedown's mapped capability is Markdown code-block extraction. It is not agent
orchestration. A qualified fixed source uses the existing one-shot Node profile,
locked production dependencies, disabled lifecycle scripts and offline runtime.
The existing exact-text evaluator is reused. No evaluator family was added.

```powershell
python run.py extract-code powershell --evidence-file docs/USAGE.md
```

The command requires an already qualified installation. It reads one explicit
Markdown file inside the current project and returns a text artifact and receipt
in `reports/code-blocks/`. It never executes extracted code. Output generation
does not record USED. [Task routing and real use](CAPABILITY_ROUTING.md) binds
the output to a separate actual delivery before updating the existing usage
projection.

## Test diet

During development, select modules protecting the changed journey. Keep tests
for history integrity, observed regressions, public contracts, protected roots,
credentials, destructive operations, background idempotency and high-impact
transitions. The full suite belongs at integration, release, or an already
configured nightly check; this guide does not create a scheduler.

Static artwork, CSS-class, animation and copy assertions were removed. The
previous hash-routing and body-dataset regressions remain. Read-model/server
tests and rendered user journeys provide the behavioral evidence. Test count
and branch coverage are not adoption goals.
