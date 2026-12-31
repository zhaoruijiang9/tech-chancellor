# User Guide

## Basic Commands

Run from the checkout root with Python 3.11+. A virtual environment is recommended; no third-party Python dependencies are required.

```powershell
python run.py init
python run.py health
python run.py build-library
python run.py my-capabilities
python run.py activation-status
python run.py migrate-capabilities
python run.py check-upstream
python run.py dashboard --browser
```

The first scan can use `python run.py scan --config config/discovery.quickstart.json`. Public reads are request-bounded, subject to GitHub rate limits and recorded separately from final review. Scan always performs discovery only: it may persist local evidence and pending packets but never installs or executes third-party projects. There is no live-execution scan option. The former always-true `--dry-run` option has been removed.

An editable installation is supported with `python -m pip install -e .`. The public command is `techchancellor`; its runtime directory defaults to the current directory, or can be selected with `--root PATH`. Start with `techchancellor init`, then `techchancellor health` or `techchancellor dashboard`. The source-checkout `python run.py` and Windows launchers retain their existing project-root behavior.

Machine-local protection is configured in ignored `state/protected_roots.local.json`: `{"version":1,"protected_roots":["C:/PrivateProject"]}`. Use absolute paths. Output and sandbox targets overlapping a protected root are rejected, including ancestor mounts. This configuration never authorizes access to protected data.

Capability knowledge is in `src/pti/data/capability_registry.v1.json`. Definitions and references are strictly validated before migration; personal use, approval, receipts and machine paths remain in local state. Scoring output includes `score_provenance`: fixed maintenance/integration defaults are heuristics, and star-derived maturity is only a proxy, not a measured quality claim.

For a bounded task-directed scan, an ignored local discovery config may include
`discovery_intent` with `target_capability`, `execution_constraints` (1-12 short
strings), and `desired_delta`. These are carried into the existing formal
Chancellor packet, not execution authorization. Optional `candidate_form` is
`ANY` (default) or `EXECUTABLE_TOOL`; the latter keeps obvious resource catalogs
in observations but does not spend enrichment slots on them. This is a metadata
prefilter, not proof that a repository is executable, safe or dependency-free.
Existing query, request, candidate and enrichment budgets still apply. No intent
changes the safety gates or installs a runtime.

The dashboard binds only to `127.0.0.1`. For scripted checks use `python run.py dashboard --no-browser --port 8766`. The desktop launcher starts the same local server in an app-style browser window. `python run.py install-shortcut` explicitly creates a desktop shortcut; initialization does not.

## Codex and Models

Install and authenticate Codex CLI separately. Set `PTI_CODEX_EXE` to an executable path if it is not on PATH. Formal Stage B uses the existing read-only, ephemeral, schema-constrained CLI invocation.

Model precedence:

1. `PTI_STAGE_B_MODEL` environment variable.
2. Ignored `config/stage_b.local.json`.
3. Legacy ignored `config/stage_b.json` (existing users keep their choice).
4. Codex CLI's own configured default; no model name is shipped as a required default.

Copy `config/stage_b.example.json` to `config/stage_b.local.json` and set `model` only if an override is necessary. Missing CLI is reported as `CODEX_NOT_CONFIGURED`. Authentication, model and service failures preserve the pending packet and expose the actual error; no fallback fabricates a final decision.

Scheduled public reads can opt into GitHub CLI credentials with `PTI_USE_GH_AUTH=1`. Without that opt-in the wrappers do not request a token from `gh`. Explicit environment tokens take precedence. `GH_TOKEN` or `GITHUB_TOKEN` may be supplied through the environment. Health distinguishes anonymous reads and configured authentication without disclosing credentials.

## Local State

`init` creates runtime folders, the SQLite database and an UNKNOWN capability profile, preserving an existing profile. `config/capability_usage_defaults.json` contains generic guidance, not ownership or approval. Optional ignored `config/human_capability_usage.json` overrides guidance for the current user.

Readiness is read from the current SQLite `activation_readiness` state. `python run.py activation-readiness` never seeds author decisions from a shipped audit result. With no reviewed sources it returns an empty inventory. Installation manifests, pointers, receipts and personal reports are ignored. `templates/managed-capability.example.json` is disabled and not an installation.

## Scheduling

Windows Scheduler is optional. The scheduled scripts do not register tasks themselves. To opt in, create a Windows Task Scheduler task explicitly and set its working directory to your checkout. For a windowless action use `%SystemRoot%\System32\wscript.exe` with arguments `//B //NoLogo "<checkout>\scripts\run_hidden.vbs" run_scheduled_scan.ps1` (or `run_scheduled_chancellor.ps1`, `run_scheduled_activation.ps1`, `run_scheduled_upstream.ps1`). This tracked launcher derives the checkout root, permits only those four entrypoints and preserves their exit codes. The wrappers prefer the windowless base Python recorded by the checkout's virtual environment, with its site-packages and source paths, and otherwise use the local `.venv\Scripts\pythonw.exe` or `pythonw` from PATH. They redirect UTF-8 logs and keep child processes hidden. Choose your own schedule and account. Disable or delete that task to revoke scheduling.

Keep exported task definitions as local configuration outside Git. The versioned launcher/wrappers plus those definitions and the configured Python runtime reproduce the installed action; no author machine path or schedule is a product default. Neither restoring a definition nor checking health runs a task.

To check only the launcher, run `cscript.exe //NoLogo scripts/run_hidden.vbs run_scheduled_chancellor.ps1 --probe` (also accepts the other three named wrappers). This uses the same hidden child-process path to execute `run.py --version`; it does not run discovery, semantic review, activation or any candidate code. It writes a receipt to `state/scheduler-probe.log`. Startup errors are logged separately in `state/scheduler-startup.error.log`. A successful probe is not a successful scheduled cycle or natural validation.

Review script side effects first: a scheduled scan may trigger the separately installed Chancellor task, and Chancellor may invoke the bounded activation worker. Do not create tasks on first install merely to make health appear green. Missing tasks are `NOT_INSTALLED`, not a base-product failure.

Chancellor also picks up already-admitted local backlog through the existing packet builder. `run_scheduled_chancellor.ps1 -Limit 1` bounds a manual recovery to one packet; the scheduled default follows the configured review budget. No-work, concurrent-runner and completed human/terminal business outcomes exit successfully. Review, output-contract, persistence and projection failures return nonzero, including partial failures.

Review retries are persisted in `stage_b_packet_state`: at most three attempts per packet, with 60/120-second backoff before another attempt. Exhausted packets and evidence are retained for diagnosis, not deleted or silently completed. A replay reuses the authoritative decision for the same packet and scan, then reconciles projections without adding a second decision. Runner summaries are written to ignored `state/background-runner.jsonl`.

In the capability library, **Pending** separates feedback choices, specific
requirements, permission reviews and real validation work. Permission reviews
have no approval button. **Evaluation suggestions** lists unqueued ideas
including manual comparisons, unavailable prerequisites and stale comparisons.
A recommendation does not schedule work or authorize execution.

`health` and the dashboard share the resulting decision count. `human_waiting`
is the sum of `feedback_waiting`, `specific_requirements` and `permission_review`.
`blocked_activation_records` preserves the raw database count. A retained
restriction can outlive a dismissed or archived suggestion.

Health separates `background_processing_health`, automatable pending/stalled work, human waiting and explained terminal business outcomes. Normal backlog or an existing human gate is not a process failure. Historical duplicate decisions remain visible as history-only warnings; they are not removed to improve health.

Scheduled program success and natural validation are separate. Health reads the
Windows TaskScheduler Operational log: a timer event 107 or OS catch-up event 114 must link to the same
instance's ordered start/action/completion events 100/200/201/102, with action
result 0. Manual/API launch event 110 cannot pass natural validation. A missed
schedule or logged-out refusal remains `NATURAL_VALIDATION_FAILED`, even after a
successful manual run. An applied, verified local repair can show
`NATURAL_REVALIDATION_PENDING` while keeping the historical failure visible;
only a later complete natural chain passes. An unreadable log is not a pass.

For a laptop's overnight task, `StartWhenAvailable` permits a missed scheduled
run to catch up when conditions permit. It does not power on a shut-down machine
or remove the task's account and battery conditions. The current Chancellor
repair retains InteractiveToken (a logged-in session; locking is allowed) and
AC power requirements. It changes neither global power policy nor credentials.

The Radar laptop repair likewise enables `StartWhenAvailable`, retaining its
existing trigger, account and power conditions. Per-task repair receipts live
in ignored `state/scheduler-repairs/`; the older Chancellor receipt is retained.
Radar remains pending until its own complete natural chain occurs.

Upstream freshness separates `last_upstream_attempt` from `last_upstream_check`
(the last successful evidence). Failed sources retry after six hours, ahead of
normal 3/7-day checks within the existing request/slot limits. Legacy failed
timestamps migrate to attempts; their previous success time is unknown, not
invented. Fingerprints and run history are retained. With zero checks the result
is `NOT_DUE`, or `NOT_EVALUATED` while failures remain, never `NO_CHANGE`.
Health includes unresolved source failures even if a later run does no work.

When GitHub limits requests, the source that received the response records
one failure. Other due sources are deferred without changing their previous
attempt or version. Exhausting the local request budget also defers unfinished
checks. Health separates outstanding deferred work from failures, including
older records marked `RATE_LIMIT_DEFERRED` or `REQUEST_BUDGET_EXCEEDED`.
A later check of the same project clears its deferral. The dashboard lists
the affected projects separately from the latest batch counts.

## Upgrade

Before updating from v0.1.0, stop your own background runs and copy `state/`, `managed_capabilities/`, `user_artifacts/` and ignored/local config to a backup directory **outside the checkout**. Some old releases tracked installation manifests; Git may remove them when advancing to v0.2.0. Restore those specific local files from your backup after updating. Do not overwrite newer user data or delete the database.

Then run `python run.py init` and `python run.py migrate-capabilities`. Initialization updates schema idempotently and retains valid history; capability migration projects reviewed sources in the current user's database, never author defaults. Verify `health`, `activation-status` and the dashboard before re-enabling schedules. SQLite integrity and a published v0.1-compatible schema are covered by release tests.

## Advanced and Maintenance

`python run.py autonomous-cycle --limit 3` runs the bounded daily opportunity and
renewal collection and processes eligible Stage-B work. Existing scheduled
Chancellor runs use this entrypoint. Discovery uses public GitHub access.
The default reviewer needs Codex authentication. HOST can review stored packets
offline. Failed calls retain their bounded retry state.
See [Autonomous Intelligence](AUTONOMOUS_INTELLIGENCE.md) for budgets, cadence,
quiet attention and coverage limits. `health` includes the last observed loop;
no-work success does not prove new signals were reviewed.

`config/frontier_sources.json` controls the fixed official model/platform release
feed. It runs through the same command and Stage-B budget, with no new scheduler.
Set `collection_policy` to `OFF` to stop this provider. See [Frontier Signals](FRONTIER_SIGNALS.md)
for source identity, streaming lookback, authority boundaries and remaining gaps.

`python run.py stage-b OWNER/REPO --limit 1` reviews an existing packet with the configured reviewer.

### Host review takeover

When Codex egress is unavailable, a host agent can review packets without
changing the product default. Set `reviewer: "HOST"` in ignored
`config/stage_b.local.json` (or `PTI_REVIEWER=HOST`), run
`python run.py stage-b --limit N`, and inspect the request queue with
`python run.py host-review --pending`. Use `python run.py host-review KEY` to
open a current request. The unfiltered command lists the full history.
Write the decision JSON to the path named in the request and run Stage B again.
The normal validation, projection and activation paths apply, and
`state/host-review/ledger.jsonl` records host attribution.
Switch back with `reviewer: "CODEX"` or by unsetting `PTI_REVIEWER`.
The full contract, decision formats and retroactive-review boundary are in
[Review Handoff](REVIEW_HANDOFF.md).

In HOST mode `python run.py review-upstream --limit 3` lists ready upstream
changes and blocked IDs without starting a model. For one change, run
`python run.py review-upstream --review-id ID` to read the evidence and digest.
Submit a supported outcome with `python run.py review-delta --review-id ID --review-digest DIGEST --review-outcome OUTCOME --review-evidence "specific evidence"`.
Leave inconclusive changes pending. See [Review Handoff](REVIEW_HANDOFF.md#upstream-changes).

For a known historical handoff problem, first run `python run.py repair-stranded-candidates OWNER/REPO`. Inspect the dry-run result; only then add `--apply` to resume that one identity. This is a maintenance tool, not a first-install step or a bulk rediscovery command.

`python run.py activation-run --limit 1` uses the current worker and existing safety adapters, not arbitrary executable third-party packages. `python run.py activation-search QUERY` reads only an already validated local index. An empty installation has no active index.

`python run.py prune` prints a read-only retention inventory for
`state/activation_work`, `state/secure_execution/runs`, `quarantine` and
`reports`. It reports sizes and candidates only and deletes nothing; `apply` is
deliberately unsupported in this version. Health also reports bounded runtime
probes for Codex egress and the Docker daemon, plus the last runner heartbeat.

`scripts/backup_state.ps1 -Destination D:\pti-backup` copies `state/`, `chancellor_pending/`, local
config, installed capabilities, user artifacts and local reports to a new directory
outside the checkout, exports both scheduled-task definitions, and writes the
source commit plus the copied database SHA256 to `MANIFEST.txt`. Stop writers first for a consistent snapshot. It never deletes the
source or an existing backup.

## Evidence-backed capability gaps

`python run.py personal-profile` queries actually qualified AVAILABLE/USED
capabilities. `python run.py gap-detect` identifies supported needs from current
history; platform activation blockers remain observations rather than workflow
priorities. `gap-intent`, `gap-discover`, `stage-b` and `gap-select` continue the
bounded existing Radar/Chancellor pipeline. Discovery includes T3/T4 solutions,
while activation retains the existing ceilings and human gates.

See [Gap model, evidence intake, lifecycle and APIs](GAPS.md) for contracts and
examples. Availability alone cannot mark a gap FILLED.

## Task routing and real use

For existing-capability task routing, bounded calls and honest downstream-use
recording, see [Capability routing and real use](CAPABILITY_ROUTING.md).
`search-capabilities` includes a read-only `task_route`; it never invokes tools.
`transform-text` and `extract-code` produce outputs only. Supply real downstream
consumption through `record-use` to update USED, rather than treating an output
or a project label as use.

## Development Checks

During ordinary edits, run the focused modules for the affected user journey.
For example, a library projection change can use
`python -m unittest discover -s tests -p test_human_library.py`.
Use the full checks below for important integration commits and pre-release,
not after each small edit. See [Capability flow](CAPABILITY_FLOW.md) for the
adoption paths and test diet.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m unittest discover -s tests
python -m compileall -q src tests run.py scripts
node --check src/pti/dashboard_assets/app.js
python scripts/release_audit.py
git diff --check
```

Node is optional for JS syntax checks, not the Python dashboard runtime. Publication audit checks the indexed or specified committed tree and all blobs introduced since v0.1.0; findings contain locations, never secret values.

## Local capability maintenance

These optional observers are off by default. Run `techchancellor init --root DIR`
to create missing templates in an installed project without overwriting local
settings. From that directory or a source checkout, copy
[the example](../config/local_inventory.example.json) to
`config/local_inventory.json` and set `enabled` to the JSON boolean `true`.
Set `official_skill_catalog` to `true` for the catalogue and preview commands
and `release_notes` to `true` to include release notes. Keep that file private.
It is ignored by Git and rejected by the publication
audit. Set `enabled` to `false` to stop all observers.

```powershell
python run.py local-inventory
python run.py official-release-watch
python run.py official-skill-catalog
python run.py official-skill-preview cli-creator
python run.py personal-profile
```

The first command queries the native Windows npm Codex CLI with `initialize`
and `skills/list` for the HOME scope. It compares registered skills with local
entries, aliases and plugin caches. It does not run skill scripts, install
packages, enable plugins or change the registry. A listed skill can still fail
at runtime. Host-managed entries missing from the HOME listing are counted
separately. A partial observation leaves the last complete baseline intact.
When exactly one complete prior and current registration share the same managed
plugin identity, skill name and scope, a change of cache path is reported as a
managed version or entry relocation, with old/new version, path, SHA-256 and
enablement facts, rather than a misleading new-and-removed skill pair. Ambiguous
duplicates or changed providers are not merged. This remains advisory, not an
upgrade, compatibility test, or request to change the host-managed package.
`protected_skills` and `retired_intentionally` are optional lists of names.
Each `official_pins` entry maps a skill to a pinned GitHub tree `url` and
a `files` map of relative filenames to Git blob IDs. Pins are compared locally.

The second command makes one anonymous request to the npm registry, bounded
to 128 KiB, and compares the published stable version with the last local
observation. Set `release_notes` to `true` to also request the corresponding
`openai/codex` GitHub release by its exact stable tag (512 KiB limit).
The reader rejects redirects, draft releases and mismatched tags. Release
notes are untrusted publisher claims. A notes failure is recorded separately
and leaves the version comparison available. No binaries are downloaded.

Set `official_skill_catalog` to `true` for the optional official
`openai/skills` curated catalogue observer. It resolves the main branch commit,
reads its exact complete Git tree (two anonymous, bounded requests), records
each package tree and SKILL.md blob hash, and compares with the latest HOME
registry observation. A missing, partial or errored registry leaves the local
match unknown. The first successful observation establishes the baseline. An unchanged
SKILL.md blob does not establish identical packages; platform-managed same-name
skills are not automatically duplicated or replaced. HOME-unregistered is
not a claim that a skill is absent from the entire platform. A failed source
check preserves the last good catalogue. Prior observed additions, removals and
package-tree changes remain in `official-skills-events/`. `official-skill-preview NAME`
fetches a single pinned official entry by Git blob and verifies bytes before
extracting its bounded publisher description. This does not review or execute
the entire package or approve adoption.

To inspect a prior observation offline, use these commands from the checkout.
For an installed CLI, replace `python run.py` with `techchancellor` and pass
`--root DIR` if the project is elsewhere.

```powershell
python run.py official-skill-catalog --cached --query cli --limit 5
python run.py official-skill-preview cli-creator --cached
```

Both cached reads leave files untouched and never fall back to the network.
Repeated `--query` terms match any case-insensitive name substring. The limit
can be 1–200 and defaults to the whole observed catalogue. Check `matched`
before truncation, `observed_at` for age and `catalog_stale` for a failed or
inconsistent refresh. A failed preview preserves the last verified description.
A cached preview requires the same name, source, commit and entry blob and
reports `last_attempt_status` separately. A successful read exits 0. Disabled
observers, missing or mismatched observations and failed checks return JSON
and exit 1. Invalid arguments exit 2 with a usage message on stderr.

A `METHOD_TRIAL_RECOMMENDED` item in `opportunities` asks for a manual
comparison on public examples. It grants no repository execution permission,
even when a code trial has already succeeded for the same revision.

The catalogue and preview commands contact GitHub unless `--cached` is set.
The existing `autonomous-cycle`
checks once per local calendar day before discovery. No new task is installed.
Inspect `state/local-inventory/maintenance.md` and `latest.json`, or
`official-release-latest.json` for release highlights. The official catalogue
comparison is `official-skills-maintenance.md`; verified entry descriptions
are under `official-skill-previews/`. The system view and
`personal-profile` expose summaries. Observations never count as adoption,
end-to-end use or a measured benefit.

### Inspecting official skill packages

Use `python run.py official-skill-package NAME` to fetch the file list and
metadata for one package from the last complete official catalogue. The command
checks the expected tree and entry IDs, rejects links and special files, and
flags files that may be executable. It never downloads the program files,
executes them, installs a package or changes the local skill.

Add `--cached` to use saved metadata for the same commit and tree offline.
A local content comparison requires a current matching official pin, a unique
enabled user registration and an exact entry in the catalogue. Managed,
protected and intentionally retired entries are skipped. A manual comparison
can show extra filenames without reading their contents.

The background cycle rotates through up to two eligible pins per pass, using
the cache first. For missing metadata it records the attempt before fetching,
up to once per name per UTC day. Scheduled comparison summaries only contain
status and counts. `VERIFIED_PACKAGE_METADATA` describes the remote file list.
Read the local comparison separately. Neither result certifies safety or use.
