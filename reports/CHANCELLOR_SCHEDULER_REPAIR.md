# Chancellor natural scheduler repair — 2026-10-08

START_HEAD = d6d5734cc502f8ef8369f4c436be90a3ea6f6e5b

## Confirmed cause and differential evidence

Radar naturally passed on 2026-10-06 20:30 CST: timer 107, task start 100,
action start 200, action completion 201/result 0, task completion 102.
Records 64441–64446 share instance
`{476af735-f745-4448-ab51-71278fa53956}`.

Chancellor's 2026-10-07 03:30 schedule fell inside a battery sleep interval.
System Kernel-Power 42, record 195398 at 00:16:01, explicitly says `Battery`.
Power-Troubleshooter 1, record 195422, gives sleep 00:16:00 and wake 11:52:23.
TaskScheduler 153, record 65161 at **11:58:22 CST**, explicitly says the
schedule was missed and recommends starting when available. Last result is
**0x800710E0**. No Chancellor action began for this failed natural attempt.
This is **NATURAL_VALIDATION_FAILED**, not ordinary validation pending.

Both tasks have the same InteractiveToken principal, battery restrictions,
IgnoreNew policy, no idle/network requirement, WakeToRun=false and
StartWhenAvailable=false. Radar runs Tuesday/Friday at 20:30, when the machine
was available; Chancellor runs daily at 03:30, when it was sleeping. Both
wrappers explicitly set their child process working directory to the checkout.
There is no event evidence of overlap, wrapper failure or path failure for the
missed attempt: the scheduler did not launch the wrapper.

Additional current evidence: event 332, records 67451 and 68987 on October 8
at 09:40 and 15:28, explicitly refuses Chancellor because the user is not logged
on. This existing session requirement is a separate constraint; it is not
inferred from 0x800710E0. No password, credential or system policy was read or
changed. S4U is not a substitute for this network-dependent workflow.

## Applied fix and remaining validation

At **2026-10-08 19:00:20 CST**, updated the existing task, without triggering
it: **StartWhenAvailable false → true**. Exported before/after XMLs were parsed
and compared: removing that single new element makes Chancellor's definitions
identical. Radar's definition is identical to its saved before export.
The scheduler records update event 140, record 70071; this is not a run.

Current state: **FIX_APPLIED / NATURAL_REVALIDATION_PENDING**.
Next fixed natural trigger: **2026-10-09 03:30 CST** (live Task Scheduler data).
An OS-initiated catch-up may occur when its conditions permit; no catch-up
completion has yet been observed. Catch-up does not enable wake timers, permit
battery execution, or run without an interactive session. The laptop must
eventually be awake, plugged in, and have this user logged in. No Human Gate
requiring credentials was opened for this ordinary setting repair.

Health/UI now distinguish natural failure, repair pending revalidation, and a
complete timer-originated success. Historical failure remains visible after a
later success. An unrelated/manual successful instance cannot clear it. The
previous trial-preparation report's incorrect pending label is explicitly
corrected without deleting its original event evidence.

Manual program checks: read-only health CLI and current wrapper regression
checks; no live autonomous cycle, scan, candidate trial or scheduled-task run.
Two added behavior tests protect the natural evidence/repair transitions; the
final full suite ran once: **438 tests passed in 213.750 seconds**. Focused
health/wrapper checks passed (23 tests); JavaScript and PowerShell syntax checks
and Git whitespace checks passed. The health CLI correctly retains its
non-healthy result for the historical scheduler failure; this is not a new
program failure or evidence of a successful natural run.

Product state remains **7 AVAILABLE / 3 USED / 2 ADOPTED METHOD**. No new
capability, source, evaluator, trial recipe, runtime support or METHOD change.

Local evidence (Git ignored): `state/chancellor-scheduler-repair-20261008/`
contains both task exports, exact task events, system sleep/resume evidence,
the verified one-setting repair receipt, health/profile snapshots and checks.
`state/scheduler-repair.json` identifies this applied repair for the read model;
it cannot certify a natural success. Windows event history remains authoritative.

[Microsoft: StartWhenAvailable](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-startwhenavailable)
describes missed-run catch-up (normally queued with a delay).
[Microsoft: task logon types](https://learn.microsoft.com/en-us/windows/win32/api/taskschd/ne-taskschd-task_logon_type)
documents InteractiveToken's logged-in-session requirement and S4U's lack of
network/encrypted-file access.

D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED. Secret files not read.
LOCAL COMMIT = YES; PUSH = NO; AUTO_PUSH = NO; NO RELEASE; v0.2.0 unchanged.
