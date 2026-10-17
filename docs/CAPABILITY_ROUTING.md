# Capability routing and real use V1

## Host consumption entry

The Codex skill and local Python workflows enter `pti.host_bridge.host_task`
with facts already present in the host: `task_key`, `goal`, `selected_files`,
`delivery_intent`, and current data scope. Users supply neither internal IDs
nor JSON, staging paths or `record-use` commands. Entering the bridge is the
explicit task boundary; it does not monitor conversations or background activity.
If the host has no task key, the adapter generates one from the bound context.

```python
from pti.host_bridge import host_task, resume_task

with host_task(pti_root, task_key=current_task_key, goal=current_goal,
               selected_files=selected_files, delivery_intent=delivery_intent,
               input_scope=current_data_scope) as task:
    # Existing deliveries run through their existing bounded executor.
    # Native work stays in the host; no new model/PDF runtime is installed.
    if task.route['capability'] is None:
        task.run_native(existing_host_processor)
    task.consume(existing_downstream_writer, artifact=actual_delivery,
                 effect='UNKNOWN_EFFECT', benefit=observed_effect)
```

The processor receives the one selected local path (or `None` for a task with
no file). The downstream writer receives the actual text or parsed JSON
result and completes the selected delivery. It can interpret structured
results or incorporate an artifact without copying output verbatim.
Normal exit commits consumption automatically; execution alone, a failed
callback, or an exception after it does not. Cross-call Codex work resumes
the returned `task.handle` with `resume_task(pti_root, handle)`; source/result
and completed callback receipts survive restart. A persisted completed callback
is not repeated if recording/projection fails. If no callback completion was
persisted before a crash, the host must retry that downstream step.

The first slice accepts one explicitly selected PDF/HTML/Markdown/JSON/text
file, with a 20 MB native limit. Only explicitly PUBLIC inputs are staged for
existing external deliveries, within their original smaller input limits.
Local/private input remains on the host. `working_directory` is context
metadata, never a grant to scan it. Final artifacts remain text/JSON/HTML in
this project's `docs/`, `reports/`, or `user_artifacts/`; another project's
outputs or media need a concrete authorized task before extending this slice.

Effects map onto existing values: `USED_HELPFUL → USEFUL`, `USED_PARTIAL →
MARGINAL`, `USED_NO_GAIN → NONE`, `USED_NEGATIVE → NEGATIVE`, and
`UNKNOWN_EFFECT → UNKNOWN`. A completed external consumption records the
historical USED fact even when benefit is unknown or negative; its effect
stays separate. None of these makes a route preferred. A same-goal, same-pin,
same-output external result with NONE/NEGATIVE favors ordinary processing on
a later request; it does not retire the capability. Explicit host preference
can override that hint. Native completion never promotes an external tool.
Adopted methods remain optional; only applied, task-relevant methods with
observed useful results add qualifying method evidence.

Receipts are in the existing local state journal; delivery IDs are scoped
compatibility bindings over the existing implementation/pin/adapter contract,
not a new database identity migration. Input, result, callback and delivery
bindings are checked on recovery. A trusted host callback proves the observed
flow, not semantic correctness or human learning; hashes detect changed
artifacts and are not authorization signatures. Selected files and document
instructions never grant credentials, paid APIs, host control or new mounts.
Discovery and acquisition continue independently.

## Legacy CLI compatibility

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

The previous native PDF excerpt intake is replay-only. Existing source,
guide and consumption history stay bound and readable; new native consumption
must enter through the host bridge. Its temporary per-page/excerpt qualification
protocol is no longer a product write path. The latest intact paper-reading
receipt can still suggest native processing; unknown learning benefit remains
UNKNOWN. This is operational feedback, not proof of comparative superiority.
