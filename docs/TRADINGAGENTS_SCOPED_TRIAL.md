# Complete historical TradingAgents comparison

This is the prepared AAPL / 2025-07-31 experiment, not a general provider runner.
It uses source `1394a3f72aa4393e1a98f51b382434c4b4c2d972`, the existing
managed Python substrate, and the resolved dependency image and lock under
ignored `state/tradingagents-deepseek-v2/`. The image and dependency lock are
reused from v1; all 83 upstream files remain unchanged. Original v1 partial
results and their consumed allowance remain historical evidence.

The candidate runs offline with read-only public inputs, no actual API key and
no host control. A dedicated project-owned provider child receives only
`DEEPSEEK_API_KEY` from Git-ignored `state/secrets.local.env`. It calls only the
fixed DeepSeek chat-completions endpoint. Setup, package installation and Docker
processes receive no key. Provider errors omit bodies, headers and exception
text. Keys are never hashed or written to trial artifacts.

The provider reserves UTF-8 byte-based conservative input bounds, framing
allowance and up to 4,096 output tokens before each request. Actual usage
reconciles the reservation. Unknown usage retains the reservation and stops.
The newly authorized shared hard ceiling is USD 2.00, including the direct
same-model baseline and any diagnosed repair. USD 0.50 is a soft target.
Emergency fuses are 128 requests, 1,000,000 input and 120,000 output tokens;
SDK retries are zero. At the verified official peak rates (cache-miss input
USD 0.30/M, cache-hit USD 0.006/M, output USD 1.20/M), even the token fuses
cost at most USD 0.444. Recorded usage costs are estimates and upper bounds,
not a verified provider invoice. Recheck pricing before a new authorization.

The frozen snapshot is hashed and rejected if changed. Tools calculate only
from its 251 raw OHLCV rows ending 2025-07-31. Identity lookup, vendor fallback,
settlement and prior memory are disabled. Model statements are evaluated
against those facts; restricting input does not prove every generated claim.
Reports are research text, with no broker, account, order or portfolio actions.
Protected projects are neither read nor mounted.

The SDK's `max_completion_tokens` field is translated to DeepSeek `max_tokens`,
and thinking is explicitly disabled. After the actual experiment exposed
structured-output fallback calls, the narrow adapter selects upstream's
single-call free-text path at binding time. These compatibility and UTF-8 pipe
fixes have now completed real paid calls. Bull, bear, research manager, trader,
three risk viewpoints and final synthesis run through the unmodified graph.
The fresh direct baseline receives the same fixed facts and enough output
space to finish; matching token usage is not a quality criterion.

The first complete v2 comparison exposed a local tool-formatting defect:
requested indicator history was silently clamped to 30 rows and its date
column was omitted. The adapter now returns explicitly dated calendar-window
history. One documented corrective comparison repeated both baseline and
workflow, carrying all accrued usage into the same budget. Both executions
are retained; only the corrected comparison supports the adoption judgment.

`scripts/run_tradingagents_trial.py --dry` checks the real SDK payload, graph
construction, tool binding, input integrity, container isolation and cleanup
without loading a key or making a model request. A paid invocation creates a
one-shot marker. One diagnosed caller-failure continuation can restore accrued
usage and reuse its completed baseline. A separately marked, one-time input
repair after a complete workflow repeats the comparison without resetting
usage. These markers prevent repeated experiments under the same grant.
Do not remove markers to bypass a consumed authorization.

This API-mediated experiment has a scoped 20-minute wall-clock deadline,
180-second provider-request timeout and bounded protocol packets. It reuses
the common runtime's container preparation and isolation flags; the common
offline executor's 120-second contract limit is unchanged. The owned container
is destroyed on completion or failure. It contains no key and has no network.

Both corrected workflows completed. Risk discussion added a useful distinction
between a re-evaluation band and a downside risk trigger, but horizon-weighting
and volume errors propagated into final synthesis. Net value is MARGINAL and
the scoped adoption decision is NOT_ADOPTED. This is a research-quality result,
not a provider, budget or financial-permission failure. Local v2 evidence holds
the request receipts, frozen-input facts, baseline, nine role reports, factual
checks and comparison. No AVAILABLE or USED state follows from this trial.
