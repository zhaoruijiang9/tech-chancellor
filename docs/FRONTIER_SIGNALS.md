# Frontier signal coverage

The autonomous cycle reads GitHub and one non-repository source family:
official model/platform release announcements. Its first provider is the
[Claude Platform release feed](https://platform.claude.com/docs/en/release-notes/feed.xml).
The publisher's [overview](https://platform.claude.com/docs/en/release-notes/overview)
describes API, SDK and Console coverage; this is not all Claude products or all AI.

## Bounded incremental intake

`config/frontier_sources.json` enables the fixed public provider and a 7–60 day
lookback (45 by default). `collection_policy=DAILY_PUBLIC_READ` permits public
collection; set it to `OFF` to stop it. Init copies this generic
default only when absent; existing local settings are preserved. There is no
arbitrary URL setting, new scheduled task, authenticated crawler or dependency.

The provider is polled at most daily, independently of the GitHub query cadence.
The reader streams newest-first RSS entries until the recent window ends, with
a 128 KiB read budget and at most 50 recent entries. Each entry must have an
official URL, a dated publisher item and bounded text. HTML is reduced to text;
XML declarations/entities, non-RSS responses and unexpected redirects are
rejected. A redirect to the publisher's regional unavailability page is
reported as `FRONTIER_REGION_UNAVAILABLE`. The page is never followed and
the last successful collection time is preserved. Fetches use no cookies, credentials or environment proxy credentials.
Conditional headers are reused when supplied by the publisher. When no validators
are supplied, a later poll still reads the bounded recent window and compares
content fingerprints; it does not claim a server-side delta API.

Identity is provider plus canonical entry URL. Revision is the normalized
content fingerprint, independent of observation time. Published time comes from
RSS; updated time stays UNKNOWN when unavailable. Archived signals are immutable.
The mutable checkpoint records current revision, packet, reviewed revision,
reviewed profile and completion time. Unchanged reviewed content is not requeued;
unreviewed recent backlog or changed profile/content can request a later review.
Out-of-window historical corrections remain a coverage limitation.

One recent candidate per successful collection enters formal review. Small
mechanism hints (context, compaction, skills, memory, permissions and agent tools)
prioritize potential workflow effects; this is a prefilter, not a gain or safety
score. The existing shared Stage-B cap remains three. GitHub throughput is unchanged.
Fetch failures keep a visible failure during the four-hour retry backoff.

## Same pipeline, native identity

An external packet has a signal identity and immutable evidence digest, with no
`repository_identity`. Queue admission verifies the archived content and packet
binding. The existing ledger's repository column allows NULL; its migration
preserves every original row and value. No fake repository or parallel review
engine is introduced. Stage-B locks, retries, cache, schema, journal and attention
policy remain shared with the GitHub opportunity path.

Authority is explicit: an official announcement establishes publisher claims and
stated release availability. It does not establish personal access, adoption,
local gains, containment, independent benchmark quality or community maturity.
Independent benchmarks and community evidence are UNKNOWN unless separately
provided; an empty evidence slot is not negative proof. Community adoption remains
useful for priority when evidenced. Research-author claims remain distinct from
independent replication; autonomous research ingestion is not implemented here.

Native model/platform changes can compare a qualified current capability, an
actually ADOPTED method, or an explicitly configured reviewer workflow. Method
references are not treated as adopted. Official native context/skills features can
request MODEL_NATIVE_SUBSUMPTION review without a GitHub challenger; they cannot
retire or replace anything from publication alone.

## Evidence and limits

The first real cycle captured thirteen recent official release entries, selected
a managed-agent permission update and compared it with the current offline
execution sandbox through Stage-B. The result was quiet WATCH: runtime permission
governance may complement isolation, while equivalence, access and personal gains
remain unproven. No trial or personal ownership was created. Same-period replay
used no network, model or duplicate observation.

Signals live in `state/external-signals/`; intake state is nested in
`state/autonomous-intelligence.json`; existing cycle receipts include
`frontier_collection`, and health exposes it separately. An idle receipt is not
new discovery evidence. Local detailed reports remain ignored.

OpenAI official pages supplied useful bounded audit signals, but direct public
requests from the local runtime returned HTTP 403. They are not connected or
represented as autonomously collected data. Other model vendors, research,
independent benchmarks, engineering practices and community discussions remain
coverage gaps. Choose the next source from observed valuable omissions.

Automatic execution, upgrade and retirement remain disabled. A recommendation
is not a runnable trial. Non-repository candidates still need an explicitly
reviewed supported adapter and public inputs before using the existing trial path.
The current scheduler is unchanged; future natural launch validation remains a
separate evidence question.
