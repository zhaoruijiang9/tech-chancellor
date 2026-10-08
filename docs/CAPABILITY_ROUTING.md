# Capability routing and real use V1

Ask about the task, not a tool name. The existing `search-capabilities` entry
now returns `task_route` alongside its reference cards. The route reads the
qualified Personal Capability Profile and existing consumer contracts; it
neither discovers nor installs anything. Methods participate only when the
task calls for verification or conflicting-evidence synthesis.

## Narrow execution contract

V1 connects the existing Turndown HTML→Markdown and Codedown Markdown→code
wrappers. The original Radar index consumer continues independently. Archify
retains its explicit scoped snapshot/delivery wrapper; the task router does not
automatically invoke it. Sandbox, dependency build and controlled network are
platform substrate capabilities, not generic user-task tools.

`route-task --problem` provides a read-only recommendation. For execution, put
an explicit task JSON under `state/task-inputs/`. A selected capability needs a
bound input; a method-only route returns its instruction and existing policy
reference for the caller's ordinary processing. A recommendation is not use.

```json
{
  "task_id": "the-actual-project-task",
  "task_class": "documentation",
  "purpose": "PROJECT_WORK",
  "problem": "Convert the selected public HTML into reusable Markdown for delivery",
  "input_path": "state/public-inputs/selected-public-document.html",
  "desired_output": "MARKDOWN_DOCUMENT",
  "model_native_sufficient": false
}
```

Do not turn this example into a use record. Supply an actual task and input.
For Codedown, use a selected project `.md`, `desired_output=CODE_TEXT`, and
`language`. Its output remains text and is never executed. HTML remains one
≤60 KB staged public file; existing fixed source, runtime and isolation checks
remain authoritative. V1 adds no recipe shape or runtime support.

```powershell
python run.py route-task --evidence-file state/task-inputs/task.json
python run.py use-task --evidence-file state/task-inputs/task.json
```

Set `model_native_sufficient=true` when direct processing is simpler and good
enough. The route declines an external wrapper; an applicable adopted method
may still help the ordinary workflow. Short text, simple copying and one-off
facts usually do not justify container startup. Availability is not a mandate.
The caller should describe the desired output; ambiguous needs fall back to
ordinary processing rather than a speculative invocation.

BMAD uses `needs_verification=true`, or an explicit implementation/refactor
need. Evidence-conditioned synthesis uses `conflicting_evidence=true`, or an
explicit conflict/competing-interpretation need. Either flag can be false to
override the small keyword hints. A plain factual lookup gets neither method.

## Output generation versus downstream use

`use-task` returns an execution receipt under `state/capability-use/` with
task identity/class/purpose, selection reason, source pin, input/output
bindings and policy instructions. Replaying the same bound task reuses the
receipt/output. Text wrappers always return `usage_recorded=false`; even
project/workflow labels cannot promote them. Existing historical use is kept.

After a real project delivery has consumed the output, supply a consumption
JSON under `state/capability-use/`:

```json
{
  "execution_receipt": "state/capability-use/RETURNED_RECEIPT.json",
  "artifact": "reports/actual-delivery.md",
  "benefit": "Describe the concrete improvement observed in this task",
  "outcome": "USEFUL",
  "methods_applied": []
}
```

```powershell
python run.py record-use --evidence-file state/capability-use/consumption.json
```

V1 supports a separate delivered text artifact in `docs/`, `reports/` or
`user_artifacts/`. It must actually contain the bound output; an output path,
hash reference, wrapper receipt or copied task label alone does not qualify.
The input/output must remain unchanged and the current implementation must
still be available at the bound source pin. Trial, smoke, fixture, test,
benchmark and demo purposes cannot become USED. The caller must honestly
identify real project work and describe observed benefit; file containment
cannot independently establish a human's intent or editorial quality.

Only USEFUL/SIGNIFICANT consumption promotes through existing
`record_real_use` and `capability_invocations`. Replays do not create another
invocation or update usage timestamps. MARGINAL/NONE/NEGATIVE are retained as
nonmaterial real-use observations, with `REAL_USE_*` reasons, for the existing
failed-consumer gap/renewal path; they do not protect AVAILABLE status from
later reassessment. A runtime failure is not a value finding.

For method-only tasks, the delivered artifact records the actual result.
`methods_applied` must be a subset of the currently adopted, task-applicable
selection. The existing `method-use` evidence API binds policy/result artifacts
and records the concrete benefit; simply receiving instructions records no use.

V1 does not certify arbitrary subprocess consumers, fetch public pages,
inspect other projects, run paid APIs, or change scheduling. Other downstream
consumer shapes should be added only when a real task requires them.
