# Scoped implementation qualification

Risk tier describes observed execution requirements. Qualification describes whether
the source, dependencies, license and execution path have sufficient evidence.
Unknown execution or access does not prove credential/service risk. The policy now
reports `qualification_state=INCOMPLETE` and `risk_tier_is_lower_bound=true`; missing
reviews still prevent automatic execution. Actual credentials/services remain T3,
and sensitive host access/privilege/data remain T4.

Activation qualification and contained trial admission are separate. A reviewed,
explicitly requested low-permission candidate can be tried through `capability_trial`
without declaring it QUALIFIED or changing its historical qualification. Only the
actual narrow path needs trial review; whole-repository certification is unnecessary.
See [Value-first acquisition](VALUE_FIRST_ACQUISITION.md) for control placement,
append-only observations, maturity evidence and the unchanged human gates.

`implementation_qualifications` is an additive, append-only evidence table. Each
receipt binds a known, formally reviewed gap candidate to a source revision, scope,
hashed local evidence, source archive identity and qualification outcome. Identical
receipts replay to the same record. A later formal review requires requalification.
Existing Chancellor history and risk assessment rows are preserved.

`QUALIFIED` means that the scoped source/license/dependency review is complete. It
does not install anything, create an invocation, set AVAILABLE/USED or close a gap.
The existing execution plan, worker, value evaluator and human gates still apply.
`REJECTED` and `LIMITED` block activation of that reviewed implementation before
postprocessing or worker execution. They do not ban a newly reviewed contained
trial path. Reconciliation withdraws an unavailable rejected selection and
keeps the gap open. Past selections remain as comparison evidence. A new formal
review can reconsider the repository; this is not a search ban.

Current source acquisition limitations remain fail-closed: full reviewed archives
must satisfy the existing size, symlink, opaque-file and static-analysis rules. A
qualification receipt does not add Rust/native build support, enable installation
scripts, permit arbitrary archive rewriting or expand execution mounts.

`source_archive_review.inspect_source_archive` is a separate metadata-only ZIP
inspection. It reads only symlink payload bytes, preserves their hashes and
archive-name relationships, and never extracts links, reads target contents or
resolves host paths. Absolute targets, any parent (`..`) segment (even one that
normalizes inside the archive), root escapes, ambiguous names, missing targets,
indirect links and archive name collisions fail this policy. Relationships are
lexical diagnostic data, not permission to follow a link.

The strict policy remains the historical/default policy. Explicit
`allow_root_confined_parents=True` uses METADATA_ONLY_ROOT_CONFINED_V2: parent
segments that normalize inside the archive can pass metadata review; root escapes,
absolute, ambiguous, missing or indirect targets remain rejected. Neither policy
materializes or follows links.

Metadata PASS does not authorize executable materialization: all archive links
still cause `ARCHIVE_SYMLINK` in the existing source reader before any write.
Qualification receipts now carry the archive inspection, and cannot declare a
symlink archive `QUALIFIED` through that executor. Rejected inspections remain
append-only evidence. No risk tier, execution control or activation state machine
is changed by metadata representation.

Human-facing library/API projections distinguish review-only gap candidates from
active activation requests. Legacy boundary rows are exposed as historical state,
without being deleted or overwritten. Independent policy facts, explicit risk
reviews, owner approval, attempted/active activation jobs and earlier independent
human reviews retain their authority. Existing AVAILABLE/USED state is preserved.
