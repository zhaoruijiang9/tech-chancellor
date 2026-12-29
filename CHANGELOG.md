# Changelog

## Unreleased development beyond v0.2.0

- The development branch now uses [MITNC-1.0](LICENSE), based on the [frozen upstream v1.0 template](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE). Existing releases retain their original licenses.

- Leave backlog slots open while HOST answers are outstanding. Preserve the previous skill inventory and same-day retry if its report cannot be written.
- Separate evaluation suggestions from queued work. Show direct feedback and permission-only reviews separately, and retain historical restrictions without prompting on archived items.
- List current HOST requests with `host-review --pending`. Distinguish unanswered, answered and stale requests in health and the dashboard.
- Ship the disabled inventory example with `init`. Apply private configuration checks to packaged defaults as well as the public config directory.
- Search the last official skills observation and read matching previews offline with `--cached`. A failed refresh preserves the prior verified description.
- Preserve displayed skill positions and show unresolved community entries separately from source outages.
- Compare official curated skills with the HOME registry on an opt-in basis. Track package changes and preview pinned publisher descriptions without installation.
- Separate manual method comparisons from code trials. A code trial for the same revision cannot promote a method to activation.
- Keep upstream reviews tied to a single commit and release. HOST mode can inspect and complete these changes locally. Skip stale and exhausted requests without blocking the next repository.
- Respect PATH order on Windows with multiple Python installations. Stream Git objects in publication checks and keep detailed local observations out of scheduled logs.
- Restore the Skills.sh directory, report region-restricted release feeds without following redirects, and bound metadata requests across acquisition and monitoring.
- Prioritize ready host decisions and keep outstanding requests from consuming the next batch. Formal reviews and opportunity records now have independent handoffs.
- Add optional local inventory and a version-pinned Codex release reader. The system view shows host requests, inventory, update status and runtime diagnostics.
- Review handoff: an optional HOST reviewer writes request/decision files and Stage B imports them through the normal validation and projection path, with append-only attribution; Codex remains the default and can resume by switching the reviewer back.
- Phase 1 reliability: GitHub rate-limit classification and bounded per-run backoff, persisted `scan_runs.failure_class`, health probes for Codex egress/Docker/lock-owner CPU, append-only runner heartbeats, a read-only `prune` retention inventory, and a backup script.
- Hardened background execution: kill the whole Codex process tree on timeout, add explicit scheduler-wrapper timeouts, support opt-in GitHub CLI authentication for scheduled public reads, and restore the four broken CLI dispatch commands with regression tests.
- Approved the Product Reset and V1 architecture baseline: local-first personal capability evolution, with proactive discovery and task consumption in parallel.
- Added bounded discovery recall and frontier sampling, scoped low-risk acquisition, and reusable trial preparation for supported paths.
- Added scoped computational, speech and public-research delivery paths; actual installed/AVAILABLE state remains local and is not seeded into new installations.
- Connected the explicit Codex/local Host Consumption Bridge to existing routing, executors and downstream-use evidence, including native processing and adopted methods.
- **V1 Stage 1 remains PENDING_REAL_EXTERNAL_USE.** Bridge readiness and autonomous-growth implementation do not establish complete V1, stable unattended operation or widespread beneficial use.

This section describes development commits, not a new release or tag. The approved
[V1 design](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md) defines the remaining roadmap.

## v0.2.0

- Human Control Center: local desktop/browser views, capability details, meaningful review states and bounded human decisions.
- Capability model: separate sources, implementations, capabilities, adopted methods and personal evidence.
- Continuous intelligence: upstream fingerprints, freshness and delta-review infrastructure.
- Activation Execution Engine: resumable, pinned, bounded low-risk validation with rollback and human gates.
- Production reuse: supported consumers record real invocation and material-use evidence, distinguishing AVAILABLE from USED.
- Self-bootstrap loop: capability-discovered candidates use canonical admission, shared Stage B, persisted final decisions and appropriate downstream lifecycles.
- Publication safety: separate local installs, readiness, approvals and personal projections from portable product defaults; configurable Codex models and clean-install/migration checks.

Generic executable third-party tools remain blocked without a secure execution substrate. This release does not add an OS sandbox.

## v0.1.0

- Initial public technical radar, semantic review, local capability library and containment-focused adoption workflow.
- Python standard-library runtime, SQLite persistence and optional Windows scheduling.
