# Evidence-conditioned synthesis

A small prompt practice for direct research or decision analysis. It distills
useful disagreement and risk handling from a completed candidate trial without
installing that candidate or recreating its agents. Use it when supplied evidence
supports competing interpretations and the decision has distinct downside and
reconsideration conditions. Skip it for a single factual lookup.

## Prompt addition

Use this with the ordinary analysis request and its original evidence:

> Before synthesizing, group evidence by underlying source or mechanism.
> Several transformations of the same observations are corroborating views,
> not independent confirmations. State the relevant time horizon and avoid
> deciding by the number of indicators or arguments.
>
> For the consequential disagreement, give the strongest supported alternative
> and what observation would weaken each interpretation. Resolve the disagreement
> by evidence quality and scope, or retain it explicitly when the evidence cannot
> resolve it. Do not invent a separate persona or repeat a debate transcript.
>
> Distinguish a downside risk/invalidation condition from a condition that calls
> for reassessing the current judgment. Explain the observation, horizon and
> reason for each. A reconsideration level is not automatically a stop, a
> guaranteed execution price, or a verified support level. If the inputs do not
> establish a threshold, leave it unknown rather than manufacture precision.
>
> Before the final judgment, reconcile contradictions across sections and check
> decisive arithmetic, dates, comparison windows and horizon claims against the
> supplied facts. Keep the final answer compact: supported view, strongest
> unresolved alternative, distinct risk/reassessment conditions and remaining
> unknowns. Describe plausible conditions, not guaranteed predictions.

## Use and limits

This is one direct model response, with no extra model calls, tools, roles,
services or persistent memory. It does not supply independent data or establish
predictive performance. The final consistency check can still miss errors;
important facts need independent verification. Do not use the policy to produce
account actions or to bypass the actual permissions of a task.

The source tool's adoption decision and this method's adoption evidence are
independent. Stop adding the policy when it produces longer checklists without
better decisions; revise or withdraw the method's qualifying evidence through
the existing method evidence mechanism. No installed tool needs rollback.
