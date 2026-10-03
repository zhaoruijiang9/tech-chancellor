# Risk-Tiered Activation V1

TechChancellor seeks useful capabilities subject to explicit controls, not a
permanent ban on complex software. Risk and capability value are separate.
This is post-v0.2.0 local development, not a new published release.

## Risk Model

| Tier | Meaning | Current boundary |
| --- | --- | --- |
| T0 | Reference/data, no third-party execution | Existing declarative/index adapters |
| T1 | Bounded executable | Locked npm dependency build and offline one-shot runtime |
| T2 | Networked executable | Same bounds plus public IPv4 CONNECT egress on port 443 |
| T3 | Actual credentials or services | Model/interface only; human approval |
| T4 | Sensitive host/data/financial/admin access | Strong human gate; never auto-promoted |

EXECUTION, DEPENDENCIES, NETWORK, CREDENTIALS, PERSISTENCE, HOST_ACCESS,
PRIVILEGE and DATA_SENSITIVITY are independent dimensions. Dependencies alone
do not turn a T1 tool into T3/T4. Unknown facts require review, not permanent
rejection. Unknown facts are not automatically T3. Existing financial/privacy
gates and failed activation states remain. A separately admitted one-shot trial
can precede activation qualification; see
[Value-first acquisition](VALUE_FIRST_ACQUISITION.md).

The numeric `risk_tier` is separate from historical `activation_tier` lifecycle
enums. Persisted legacy tiers are not renamed or reinterpreted.

## Existing Contract, Extended

`ExecutionContract` V2 adds `runtime_ecosystem`, `dependency_mode`, `dependency_scope`,
`build_command`, `build_network_policy`, `lifecycle_policy`,
`credential_requirements`, `execution_mode`, `host_access`, `privilege`,
`data_sensitivity`, `environment_policy`, `cleanup`, `rollback` and
`network_purpose`. Existing `command`, `network_policy`, pin, image, resource
bounds, expected outputs and fixed mount/working-directory policy remain.

Implemented network policies: NONE runtime, BUILD_ONLY acquisition, and
PUBLIC_EGRESS runtime. ALLOWLIST and credentialled networking are not implemented
or accepted. Credentials are names only, never values; any declaration gates
execution. EPHEMERAL_SERVICE/PERSISTENT_SERVICE are modeled, not started.
Only NO_HOST_ACCESS/EXPLICIT_READ_ONLY_INPUT/EXPLICIT_OUTPUT are automatic;
the actual two mounts are always reviewed per-job source and synthetic input,
read-only. SELECTED_USER_FILES and sensitive access need human authority.

Execution uses the existing Worker, queue, quarantine, static review, evaluation,
promotion and rollback. A trusted local plan and reviewed capability mapping
remain mandatory. The implemented evaluators are bounded text compression and
V2 exact golden-text transformation for CONTEXT_COMPRESSION,
DOCUMENT_TEXT_PROCESSING, CODE_BLOCK_EXTRACTION or WEB_TEXT_EXTRACTION.
Golden expectations and baseline outputs are trusted task declarations, not
candidate-supplied claims. No meaningful baseline improvement means no promotion.
Other tool domains still need their own task adapter/evaluator.

## Build/Runtime Separation

V1 supports npm, not pip. Official Node images must be digest-pinned and locally
qualified. `npm ci --ignore-scripts --no-audit --no-fund` runs inside a non-root,
read-only container, with a bounded writable build tmpfs and stripped environment.
Lock v2/v3, manifest agreement, exact resolved versions and SHA-512 SRI are
recorded; only HTTPS registry.npmjs.org package resolutions are accepted.
No-lock/local/git resolutions require supply-chain review, not permanent rejection.
Lifecycle scripts are inspected/classified DISABLED_PENDING_REVIEW. The model
supports reviewed-build-only intent, but V1 does not execute lifecycle scripts.
Explicit reviewed build commands may run; automatic pre/post hooks remain off.

A bounded archive is validated in memory, not extracted onto host filesystems.
A trusted COPY-only Dockerfile assembles the artifact with network NONE and no
candidate Dockerfile commands. Source hashes, manifest/lock hashes, versions,
SRI, base image, build network and immutable runtime image ID are recorded.
The build container/network is destroyed before runtime. Runtime uses that
read-only artifact; dependency network is not inherited. Artifact images are
removed and absence checked after execution. Build cache is local ignored state.
The current runtime base still contains Node/npm, so this is not a distroless
image or proof that all build tools have been removed. T1 has no network;
T2 tools must honor the explicit proxy, never direct package-manager egress.

## Real Public Egress Boundary

Candidates join only an internal Docker bridge with IPv4 isolated gateway mode,
blocked candidate DNS and no published ports. A trusted, ephemeral relay alone
has outbound bridge connectivity. It resolves names using a fixed public HTTPS
resolver, rejects non-public IPv4 answers and pins the checked address for the
connection. Loopback, RFC1918, link-local/metadata, shared address space,
benchmark/documentation/reserved/multicast ranges and IPv6 are denied.
The relay has connection, byte and time bounds and is removed with its network.
Its process also has a five-minute hard lifetime if the controller crashes;
orphan Docker network metadata still requires operator cleanup after such a crash.

This is **not a domain allowlist**. CONNECT permits public IPv4 port 443;
the relay cannot inspect encrypted payloads and does not enforce TLS application
semantics. Proxy-unaware clients, plain HTTP and IPv6 are not supported. Public
internet traffic remains potentially harmful, so only reviewed synthetic/public
inputs, no credentials, and an explicit task/network purpose are eligible.

## Local Qualification And Library

The original backend's real containment receipt remains prerequisite. After
pulling a chosen official pinned Node image explicitly, store `node_image` in
ignored `state/risk_execution.local.json`. Run:

```powershell
$env:PYTHONPATH='src'
python scripts/verify_risk_execution.py --root . --qualify
```

This performs real dependency/offline/network/denial/timeout/cleanup tests, not
third-party adoption. The receipt is bound to the image, proxy and profile code
hash. Changed code or a failed qualification invalidates availability. No tool
installs Docker, starts services or fabricates receipts during dashboard reads.
Explicit `register_verified_profiles(root, db)` also checks the live backend
before recording VERIFIED/AVAILABLE. Synthetic qualification is never USED.

`python run.py risk-readiness` persists explanations for non-USED implementations
only. Optional ignored `state/risk-reviews.local.json` maps implementation IDs to
explicit reviewed contract/evidence/source pin/evidence reference. Missing facts
remain UNKNOWN with review required. Risk records do not replace value judgments,
approve installation, or change activation states. Dashboard details show tier,
profile, required/missing controls; dependency and network health are separate.
Dashboard AVAILABLE means a current receipt, not a live daemon probe.

## Limits

Containers do not guarantee protection against kernel exploits, container escapes,
Docker/WSL2/hypervisor vulnerabilities or malicious supply-chain packages. SRI
proves byte integrity against the reviewed lock, not trustworthiness. This model
does not authorize host credentials, browser profiles, protected projects,
financial accounts, privileged installation or automatic trading. Production
consumption, not tests or benchmarks, is required for USED.
