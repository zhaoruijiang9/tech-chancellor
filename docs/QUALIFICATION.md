# Scoped implementation qualification

Risk tier describes observed execution requirements. Qualification describes whether
the source, dependencies, license and execution path have sufficient evidence.
Unknown execution or access does not prove credential/service risk. The policy now
reports `qualification_state=INCOMPLETE` and `risk_tier_is_lower_bound=true`; missing
reviews still prevent automatic execution. Actual credentials/services remain T3,
and sensitive host access/privilege/data remain T4.

`implementation_qualifications` is an additive, append-only evidence table. Each
receipt binds a known, formally reviewed gap candidate to a source revision, scope,
hashed local evidence, source archive identity and qualification outcome. Identical
receipts replay to the same record. A later formal review requires requalification.
Existing Chancellor history and risk assessment rows are preserved.

`QUALIFIED` means that the scoped source/license/dependency review is complete. It
does not install anything, create an invocation, set AVAILABLE/USED or close a gap.
The existing execution plan, worker, value evaluator and human gates still apply.
`REJECTED` and `LIMITED` block that reviewed implementation before postprocessing or
worker execution. Reconciliation withdraws an unavailable rejected selection and
keeps the gap open. Past selections remain as comparison evidence. A new formal
review can reconsider the repository; this is not a search ban.

Current source acquisition limitations remain fail-closed: full reviewed archives
must satisfy the existing size, symlink, opaque-file and static-analysis rules. A
qualification receipt does not add Rust/native build support, enable installation
scripts, permit arbitrary archive rewriting or expand execution mounts.

Human-facing library/API projections distinguish review-only gap candidates from
active activation requests. Legacy boundary rows are exposed as historical state,
without being deleted or overwritten. Independent policy facts, explicit risk
reviews, owner approval, attempted/active activation jobs and earlier independent
human reviews retain their authority. Existing AVAILABLE/USED state is preserved.
