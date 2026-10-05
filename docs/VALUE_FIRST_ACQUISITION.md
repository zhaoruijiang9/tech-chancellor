# Value-first capability acquisition

TechChancellor acquires useful capabilities with proportionate assurance and
contained execution. Review cost is a product cost. A candidate should reach a
small, informative experiment when its actual permission surface can be contained.

Acquisition includes [proactive opportunities](PROACTIVE_INTELLIGENCE.md) as well
as reactive needs. A confirmed Gap is not a product-wide entry or adoption gate.
Community use, releases and research evidence inform value and review depth;
they are neither zero information nor execution permission. Both sources share
the trial API below, with origin-specific review and the same permission limits.

## Trial and activation

Discovery and formal review identify a candidate. `assess_trial` checks a fixed
source/package identity, the actual entrypoint and a supported execution contract.
Maturity evidence (official distribution, transparent maintained code and real
community use) supports focused review; an unfamiliar source needs expanded
entrypoint review. Popularity never grants privileges or proves safety.

`run_trial` reuses the qualified Docker/WSL backend for an explicitly requested,
formally reviewed candidate of an open confirmed gap, or a reviewed opportunity
with `gap_id=None`. The latter binds the immutable opportunity digest, public
repository identity, fixed pin, profile, contract and source snapshot. A current activation
qualification of INCOMPLETE, LIMITED or REJECTED does not itself prohibit this
different, narrower execution path. Independent high-risk reviews still gate it.
The caller supplies reviewed public inputs and a bounded source package; this is
an internal one-shot API, not an unrestricted launcher or background service.

`implementation_trials` stores append-only observations bound to the formal review,
fixed revision and hashed receipt. An identical receipt replays to the same row.
Trial rows do not install, select, enqueue, promote, record use or close a gap.
Library projections show the observation without advertising a runnable capability.

Opportunity trials use an immutable local receipt journal rather than inserting a
fake Gap or changing the historical Gap table. The opportunity read model exposes
the newest receipt for the same source pin. Review and receipt APIs are internal,
explicit one-shot operations; opportunity intake alone cannot execute a candidate.
See [capability renewal](CAPABILITY_RENEWAL.md) for incumbent/challenger decisions.

Only a useful real paired evaluation justifies further integration. Activation
still needs a fixed reproducible implementation, acceptable provenance, a bounded
runtime, successful evaluator, clear scope and documented limitations. The existing
worker/promotion path remains authoritative. AVAILABLE requires a callable
integration. USED requires real material downstream effect. A benchmark provides
neither usage nor gap closure.

## Control placement

| Control or source fact | Concrete risk and containment | Placement |
| --- | --- | --- |
| Credentials, private/financial data, protected projects | Consequences include disclosure and unauthorized external actions; a container does not authorize these | Block automatic trial; retain T3/T4 human gate |
| Admin, privilege, Docker socket, unrestricted host mounts | Can defeat containment or modify the host | Block automatic trial; never supplied by this API |
| Persistent services | Lifetime and external effects outlive the experiment | Block one-shot trial path pending separate review |
| Entire source/transitive graph not exhaustively reviewed | Residual supply-chain risk remains; non-root, no credentials, read-only public inputs, resource bounds and teardown limit consequences | Review the actual capability path before trial; deeper assurance for activation |
| Archive symlink | Extraction/following can escape a destination; a lexical metadata relationship cannot access a host target | Permit root-confined parent segments in explicit metadata review; reject escapes/absolute/ambiguous/indirect links; retain host materialization prohibition |
| JS/TS config and shell file processors | Project files can execute code rather than supply data | Restrict entrypoint; a direct library adapter supplies explicit configuration and no processors |
| Missing lock or native/build/install scripts | Unfixed acquisition or execution needs another supported profile, rather than a permanent repository ban | Discovery/source understanding allowed; unsupported execution path deferred; current npm path still requires lock/SRI and disables lifecycle scripts |
| Optional dependencies/features | Unnecessary compiler, remote, watch, MCP or clipboard increases cost and execution surface | Explicitly omit or disable for a reviewed narrow trial; do not infer other features work |
| Artifact size limit | Bounds memory and packaging resources; ordinary monolithic native releases can exceed small generic file limits | 128 MiB total, 64 MiB per file, 12,000 entries; path/type/link checks remain enforced; no unbounded candidate exception |
| Acquisition networking | Downloads can reach external services | Existing bounded public build relay; max four npm sockets; offline runtime, no host credentials |
| Value gate | A technically functional tool can add cost without improving work | Equal inputs/budgets, representative cross-file code and document tasks, repeat outputs; reject marginal value without further certification |

The old strict ZIP policy remains the default for historical replay. Opting into
root-confined metadata inspection does not permit link extraction. The separate
official compiled release path avoids treating unrelated repository links as a
trial ban while keeping source and package identities distinct.

## Narrow Repomix path

The owned `repomix_trial.mjs` imports pack/config-merge/token-counter modules from a
fixed official compiled npm package. It never calls the CLI, file-config loader,
remote loader or MCP/watch entrypoints. Files are explicitly selected public text
snapshots. Processors, git integration, clipboard and ambient config are disabled.
Container-local Node workers and packaged WASM are allowed within resource bounds.

`dependency_scope=PRODUCTION_NO_OPTIONAL` is explicit and opt-in: npm omits dev and
optional packages while keeping locked resolutions/SRI checks and ignore-scripts.
This does not establish that arbitrary packages work without optional dependencies.
The build cache and artifact live in bounded container resources; there is no
candidate-write host mount. A failed acquisition or budget result is evidence,
not an activation. Human effort or downstream correctness remain UNKNOWN unless
measured; literal retention and deterministic output are narrower observations.

The [bounded interactive follow-up](BOUNDED_INTERACTIVE_FACT_CHAIN.md) evaluates
task completion through finite adaptive retrieval, records the Kit build failure
and prototype protocol limits, and preserves the existing non-adoption decisions.

The [minimal controller study](BOUNDED_FACT_CHAIN_CONTROLLER.md) then corrects
complete-response accounting and tests three new holdouts. Task completion
remains 0/3 for both arms; acquisition stays paused pending a specific demonstrated
tool requirement or a method that improves the actual maintenance workflow.

That pause applies to this retrieval backlog and its named tool candidates.
Independent proactive opportunity discovery continues; old benchmark outcomes
cannot freeze the entire product's acquisition channel.

The [evidence-directed method study](EVIDENCE_DIRECTED_RETRIEVAL_METHOD.md) next
tests a small generic source-action policy on new holdouts. Both arms remain
0/3 complete; no adoption, registry or runtime integration follows. Further
engineering of that method stops, while targeted tool acquisition remains paused
because the missed source relationships are accessible through existing tools.

The current mainline is proactive technology intelligence. The two code/document
gaps and these failed retrieval studies remain preserved reactive evidence;
they do not determine every future technology opportunity.
