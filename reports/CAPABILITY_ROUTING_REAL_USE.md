# Capability routing & real use V1

START_HEAD = 6fd0d47cdf4fdd3f19629a0fe5f62ed31027d57f

The profile initially contains 7 AVAILABLE, 3 USED and 2 ADOPTED METHOD.
Availability and operational routing are distinct:

| Available capability | Actual applicability/entrypoint/contract | V1 routing |
| --- | --- | --- |
| DOCUMENT_TEXT_PROCESSING / Turndown 7.2.4 | Selected public HTML ≤60 KB → Markdown; verified pinned `transform_text` | Task route + bounded call now connected; not USED |
| CODE_BLOCK_EXTRACTION / Codedown | Selected project Markdown + language → code text, never executed; pinned `extract_code` | Task route + bounded call now connected; already USED |
| SKILL_ECOSYSTEM_DISCOVERY / skill index | Radar query intents → candidate links/counts; existing `invoke_index` and reviewed-candidate consumer | Already routed inside Radar; no new discovery run |
| PROJECT_ARCHITECTURE_VISUALIZATION / Archify | Pinned scoped wrapper exists; explicit sanitized input, project boundary and output required | Explicit delivery remains available; no generic automatic task dispatch in V1 |
| SECURE_THIRD_PARTY_EXECUTION_SANDBOX | Qualified execution substrate | Not a task-level tool route |
| BOUNDED_DEPENDENCY_EXECUTION | Qualified build substrate | Not a task-level tool route |
| CONTROLLED_NETWORK_EXECUTION | Qualified limited-egress substrate | Not a task-level tool route |

At start, Turndown's profile had no task scope/consumer/input-output semantics;
Codedown had only its historical task label. Both wrappers could record USED
from output generation (Turndown with supplied project/workflow labels;
Codedown whenever extracted output was nonempty), without downstream evidence.
These shortcuts were removed without revoking prior genuine use/history.

The existing consumer metadata now supplies two narrow text contracts. The
small task router reads current ownership and matches output semantics; an
explicit model-native preference skips the tool. Missing/unsupported task
inputs cannot be executed. Lookup includes method recommendations and never
calls a tool. No new table, ontology, planner, model call, scheduler or runtime.

Execution and consumption are separate. A real delivered text artifact must
contain the bound output, retain input/output/source identity, and have an
observed positive result before the existing usage/state APIs record USED.
Nonmaterial findings enter existing invocation evidence for later gap/renewal
assessment. Trial/smoke/demo receipts cannot pass this consumption gate.
Windows CRLF is normalized consistently with the existing wrapper hashes.
An actual lookup also exposed negative-scope keyword matching ("无需变更实现，
无冲突证据"); those clauses no longer attach a tool or method. The interrupted
integration check was replaced by the final completed check after that fix.

## Actual task and method use

The actual task is this product change: route owned capabilities and close the
false-use boundary. Its persisted task request is
`state/task-inputs/capability-routing-real-use-v1.json`. The running router chose
**USE_ADOPTED_METHOD / BMAD_VERIFICATION_LOOP**, with ordinary processing and
no executable capability. The selected verification policy was consumed in
the remaining integration work: focused acceptance checks, binding review,
the Windows text-hash correction, then one final full-suite check and a bounded
completion claim. This report is the actual downstream delivery; simply
obtaining the method instruction did not create usage evidence.

EVIDENCE_CONDITIONED_SYNTHESIS was not selected for this implementation task.
No real HTML→Markdown delivery is currently needed. **Turndown was not run**;
it stays AVAILABLE / NOT_USED. The routing tests use temporary databases and
synthetic adapters; those results create no production usage. No new USED tool
is claimed and no trial/fixture/demo is relabelled as real work.

Current profile remains **7 AVAILABLE / 3 USED / 2 ADOPTED METHOD**.
The concrete gain is task-based recall of existing methods/text contracts and
enforced separation of wrapper output from real usage; tool effectiveness on
a new real consumer task remains unmeasured.

Focused checks cover task fit/model preference/method applicability, execution
replay, real consumption, smoke refusal, changed binding refusal and usage
idempotency. Three new behavior tests; no intent-permutation benchmark.
Final full suite: **PASS, 441 tests in 201.954 seconds**, completed once after
the negative-scope fix (the earlier integration run was interrupted). Focused
routing checks: 3 PASS; existing execution adapter checks: 16 PASS. Python
compilation, dashboard JavaScript syntax and whitespace checks also passed.
Method consumption and its idempotent replay are saved in local verification
evidence; they add no new tool invocation or adopted method.

Natural Chancellor state is still **NATURAL_REVALIDATION_PENDING** from the
applied scheduler repair. Health reads new OS evidence; no manual task trigger,
wrapper run, trigger-time change or scheduler configuration change in this round.
Historical failures remain. If the next genuine natural chain completes,
health can report PASS independently of these development checks.

Remaining boundaries: no current real HTML conversion task; Archify requires
its explicit scoped delivery path; V1 proves text-delivery consumption rather
than arbitrary workflow consumers. Platform qualification is not a reason to
invoke tools, and no method is attached to ordinary facts by default.

Local ignored evidence: `state/capability-routing-v1/` profile snapshots,
before database backup, lookup/route receipts and verification; existing
`state/capability-use/` and `state/method-use/` for consumption. No secret files
read; D:\money NOT ACCESSED / NOT SCANNED / NOT MOUNTED.
LOCAL COMMIT = YES; PUSH = NO; AUTO_PUSH = NO; NO RELEASE; v0.2.0 unchanged.
