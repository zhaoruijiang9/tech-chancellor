# One historical TradingAgents trial

This is the prepared AAPL / 2025-07-31 experiment, not a general provider runner.
It uses source `1394a3f72aa4393e1a98f51b382434c4b4c2d972`, the existing
managed Python substrate, and the resolved dependency image and lock under
ignored `state/tradingagents-deepseek-v1/`. Original upstream source is unchanged.

The candidate runs offline with read-only public inputs, no actual API key and
no host control. A dedicated project-owned provider child receives only
`DEEPSEEK_API_KEY` from Git-ignored `state/secrets.local.env`. It calls only the
fixed DeepSeek chat-completions endpoint. Setup, package installation and Docker
processes receive no key. Provider errors omit bodies, headers and exception
text. Keys are never hashed or written to trial artifacts.

The provider reserves UTF-8 byte-based conservative input bounds, framing
allowance and all 768 possible output tokens before each request. Actual usage
reconciles the reservation. Unknown usage retains the reservation and stops.
The shared ceiling is 16 requests, 96,000 input tokens, 12,288 output tokens
and USD 0.25, including the direct same-model baseline. Recorded cost is an
official peak-price upper bound, not a provider invoice. Pricing must be checked
before any newly authorized paid experiment.

The frozen snapshot is hashed and rejected if changed. Tools calculate only
from its 251 raw OHLCV rows ending 2025-07-31. Identity lookup, vendor fallback,
settlement and prior memory are disabled. Model statements are evaluated
against those facts; restricting input does not prove every generated claim.
Reports are research text, with no broker, account, order or portfolio actions.
Protected projects are neither read nor mounted.

The SDK's `max_completion_tokens` field is translated to DeepSeek `max_tokens`,
and thinking is explicitly disabled. After the actual experiment exposed
structured-output fallback calls, the narrow adapter selects upstream's
single-call free-text path at binding time. This correction is checked offline;
it has not been paid-tested again. Python provider pipes explicitly use UTF-8.

`scripts/run_tradingagents_trial.py --dry` checks the real SDK payload, graph
construction, tool binding, input integrity, container isolation and cleanup
without loading a key or making a model request. A paid invocation creates a
one-shot marker. The only supported continuation was the confirmed Windows
encoding failure; it restored accrued usage and reused the completed baseline.
It cannot replenish the allowance, and a second continuation is refused.
Do not remove markers to bypass a consumed authorization.

The completed allowance stopped before final portfolio synthesis. Intermediate
model outputs and reconciled usage remain local evidence. The candidate's net
workflow value is UNKNOWN; a budget stop is not evidence of no value. No
availability or actual-use projection follows from an incomplete comparison.
