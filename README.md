# TechChancellor

**A local-first personal technical capability evolution system.**

TechChancellor turns changes in the technology ecosystem into callable capabilities
and better ways of working, then uses real task results to maintain your personal
capability portfolio. It aims to reduce the work of finding, preparing and keeping
useful options current, including possibilities you have not yet thought to ask for.

[中文](README.zh-CN.md) · [Quick Start](#quick-start-windows) · [User Guide](docs/USAGE.md) · [Product Design](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md)

## Current Development State

The development branch contains work **beyond the published v0.2.0 release**.
The existing release and tag remain unchanged; this is not a V1 release.

- Implemented: bounded discovery and review, supported low-risk preparation and
  trials, scoped activation, portfolio/usage evidence, and advisory renewal.
- **Host Bridge ready:** an explicit Codex/local-workflow entry can select native
  processing, an existing delivery, an adopted method, or a combination, and bind
  completed downstream work to a usage result. See the [host contract](docs/CAPABILITY_ROUTING.md).
- **V1 Stage 1: PENDING_REAL_EXTERNAL_USE.** Native task delivery and bridge
  contracts have been checked; a naturally appropriate real task still needs to
  consume an external delivery through the bridge. Execution alone is not use;
  consumption does not imply benefit or preferred status.
- Autonomous growth is implemented for supported paths. Reliable unattended
  operation across machine conditions, broad automatic acquisition, and frequent
  beneficial use of all available capabilities are not established claims.

The approved design baseline is the [Product Reset / Architecture Review](TECHCHANCELLOR_PRODUCT_RESET_AND_V1_ARCHITECTURE_REVIEW.md)
and [TechChancellor V1 Product Architecture](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md).
Their original design-time status and code references are preserved as historical
context. They define direction and acceptance criteria, not completed V1 behavior.

![TechChancellor Control Center, clean installation](docs/images/control-center.jpg)

## Reading the dashboard

Press `Ctrl + K` to find a task, or `/` to search the current list. The Chinese
dashboard shows a short task description first. Expand a project to read the
original review, trial evidence and source. Recording a preference never installs
software or grants permission.

Select a review count to inspect the corresponding projects. The recent view
separates first reviews from repeat reviews. The trial filter covers all available
trial history for those projects. An interrupted trial and a project without a
trial record are displayed separately. The toolbox counts verified tasks and
can include tools tested separately from the formal review process.

## The Loop

**Observe → Understand → Compare → Acquire & Verify → Activate → Use → Renew**

Two paths run in parallel: proactive discovery of new capabilities and versions,
and consumption in real user tasks. Neither an existing Gap, a current task nor
GitHub popularity is a prerequisite for exploration. Sources include repository
signals and bounded skills, research, method and official release observations;
coverage depends on the configured adapters.

The [opportunity workflow](docs/PROACTIVE_INTELLIGENCE.md) compares what a change
enables with existing routes, costs and actual permissions. A useful new option
can qualify through a representative bounded trial; replacing a route needs a
scoped improvement case. AVAILABLE records readiness, not proven daily benefit.

At task time, the host supplies the goal, selected inputs and current authorization.
The bridge uses existing bounded executors when a delivery fits, or keeps work on
the native route. Results must enter a real downstream delivery before usage is
recorded. [Renewal](docs/CAPABILITY_RENEWAL.md) compares current implementations
with challengers; automatic replacement and retirement remain disabled.

The [background loop](docs/AUTONOMOUS_INTELLIGENCE.md) reuses existing discovery,
review and supported acquisition paths. Its work is bounded; low-value observations
can stay quiet. The [V1 roadmap](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md#j-实施阶段迁移优先级与停止条件)
keeps discovery independent of the first real-use validation.

A **source** is where evidence comes from; an **implementation** is one way to deliver it; a **capability** is what you can do. One repository may provide several capabilities, and several repositories may implement the same capability. A bookmark is not proof of ownership or usefulness.

## Recent needs

Opt in locally to [prioritize recent tasks](docs/RECENT_NEEDS.md) from your own Codex messages. This changes discovery and review order within existing limits. Only fixed public search templates are eligible for external queries. The local dashboard lets you inspect, dismiss, restore or pause these priorities. They cannot authorize software execution.

Use `python run.py trial-check` to check the local isolation receipts and installed images without starting a trial. The [local pause switch](docs/SECURE_EXECUTION.md#trial-controls) also stops scheduled installation.

## Maintenance

The System view shows scheduler results, review backlog and runtime health.
[Local inventory, Codex releases and official skills](docs/USAGE.md#local-capability-maintenance)
are opt-in. After the first successful catalogue check, search offline with
`python run.py official-skill-catalog --cached --query cli`. No skill is installed.
[Host review](docs/REVIEW_HANDOFF.md) imports available decisions
first and leaves unanswered requests in the queue.

## Quick Start (Windows)

Requires Python 3.11+ and Git. Python runtime dependencies are standard-library only. Codex CLI, authenticated GitHub reads, and scheduled tasks are optional.

```powershell
git clone https://github.com/zhaoruijiang9/tech-chancellor.git
cd tech-chancellor
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py init
.venv\Scripts\python.exe run.py health
.venv\Scripts\python.exe run.py dashboard --browser
```

The default launcher is `打开技术丞相.cmd`; it opens a desktop-style local browser window. `init` is repeatable, preserves existing local choices, and does not install capabilities or scheduled tasks. A fresh installation starts with zero reviewed sources and zero personal capabilities.

For the first bounded, public-read-only discovery, in a second terminal:

```powershell
.venv\Scripts\python.exe run.py scan --config config/discovery.quickstart.json
.venv\Scripts\python.exe run.py build-library
.venv\Scripts\python.exe run.py my-capabilities
```

Anonymous GitHub API limits may produce an explicit degraded result; the base dashboard remains usable. This scan does not invoke Codex, install a project, or execute third-party code.

## A Real Workflow

The read-only index from [awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills) was pinned, quarantined, statically reviewed, rollback-tested and functionally evaluated. Its Skill Ecosystem Discovery capability became AVAILABLE, then a real Radar consumer invocation supplied the evidence for USED.

It discovered [context-engineering-kit](https://github.com/NeoLabHQ/context-engineering-kit). Bounded README evidence passed canonical admission and reached the formal Chancellor. The actual final decision was **REFERENCE_ONLY**: substantial overlap, no demonstrated incremental benefit. The candidate was not installed or executed.

The outcome illustrates the product: useful discovery does not have to end in unnecessary installation. This example describes a verified workflow; it is not seeded into new installations.

## Safety and Limits

**SAFE_BY_CONTAINMENT:** automatic paths must be low-risk, bounded, reversible and supported by an existing adapter. Local preliminary screening and final Chancellor review are separate stages.

The published v0.2.0 does **not** automatically execute arbitrary third-party Python, Node, CLI or MCP services. Post-release development adds an optional, machine-qualified [bounded Docker/WSL2 backend](docs/SECURE_EXECUTION.md), not blanket execution permission. Credentials, privileged operations, services, financial accounts and protected projects retain human boundaries.

Runtime SQLite, approvals, installed versions, pointers, usage receipts, caches and personal reports stay local and are not release defaults. Generic guidance is public; `CONFIG != STATE`.

## Optional Components

- Secure execution: optional Docker Desktop/WSL2 Linux backend for explicitly reviewed, pinned, bounded offline plans. Real local containment qualification is required; clean installations remain UNCONFIGURED. No Docker is needed for the base product. See [scope and limitations](docs/SECURE_EXECUTION.md).
- Codex CLI: required for formal Stage B and semantic delta review, not for initialization or the dashboard. Model priority: `PTI_STAGE_B_MODEL` → ignored `config/stage_b.local.json` → legacy ignored `config/stage_b.json` → Codex CLI default. See [configuration](docs/USAGE.md#codex-and-models). The optional [host skill template](integrations/codex/personal-tech-intelligence/SKILL.md) needs its local PTI path adapted before use; initialization does not install it globally.
- GitHub authentication: optional higher public API limits through process environment `GH_TOKEN` or `GITHUB_TOKEN`; never commit a credential.
- Windows Scheduler: explicit opt-in deployment, not an installation requirement. See [scheduling](docs/USAGE.md#scheduling).
- Obsidian: optional Markdown reader; the Control Center includes its own document view.

## Upgrade from v0.1.0

Stop your local background runs, back up `state/` and any local config/install directories outside the checkout, then update and run `python run.py init`. Schema initialization is idempotent and preserves valid historical records. Do not delete the database. See [upgrade precautions](docs/USAGE.md#upgrade).

## Feedback

Bugs, useful/noisy discoveries, capability recommendations, installation problems and safety-boundary feedback are welcome.

- [GitHub Issues](https://github.com/zhaoruijiang9/tech-chancellor/issues)
- [GitHub Discussions](https://github.com/zhaoruijiang9/tech-chancellor/discussions)
- Private contact: **2565455406@qq.com**

## License

The development branch uses [MIT + NO CLAUDE (MITNC-1.0)](LICENSE),
a source-available license. Section 2 excludes Anthropic, PBC and the parties
defined there. Independent users should see Section 2(c) for tool use.
The [v0.2.0 release](https://github.com/zhaoruijiang9/tech-chancellor/blob/v0.2.0/LICENSE)
and earlier releases keep their original licenses.

v0.2.0 is an early developer tool, not an enterprise-readiness or profitability claim. [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Documentation](docs/README.md)
