from dataclasses import dataclass, field
import json
import re
from typing import Any

from .github_api import ApiResult
from .models import RepositoryRecord
from .policy import Candidate, Evaluation, decide_candidate, score_candidate
from .chancellor import LocalSemanticChancellor, build_review_packet
from .storage import Database
from .review_queue import (fingerprint, material_evidence_projection, review_eligibility,
                          discovery_rank, select_discovery_samples)
from .capability_invocation import active_bindings, invoke_index, relevant_to_intent


@dataclass
class DiscoveryRun:
    decisions: list[Evaluation] = field(default_factory=list)
    failures: list[dict[str, str]] = field(default_factory=list)
    request_count: int = 0
    capability_invocations: list[dict[str, Any]] = field(default_factory=list)
    exploration: dict[str, Any] = field(default_factory=dict)
    search_counts: dict[str, int] = field(default_factory=dict)


def _discovery_intent(config: dict) -> dict:
    intent = config.get('discovery_intent', {})
    if intent == {}:
        return {}
    fields = {'target_capability', 'execution_constraints', 'desired_delta'}
    gap_fields = {'gap_id', 'desired_inputs', 'desired_outputs', 'consumer', 'required_delta',
                  'must_have', 'nice_to_have', 'discovery_risk_ceiling', 'auto_activation_ceiling',
                  'baseline', 'evidence_refs'}
    if (not isinstance(intent, dict) or not fields <= set(intent)
            or set(intent) - fields - {'candidate_form'} - gap_fields):
        raise ValueError('INVALID_DISCOVERY_INTENT_FIELDS')
    candidate_form = intent.get('candidate_form', 'ANY')
    if not isinstance(candidate_form, str) or candidate_form not in {'ANY', 'EXECUTABLE_TOOL'}:
        raise ValueError('INVALID_DISCOVERY_CANDIDATE_FORM')
    if any(not isinstance(intent[key], str) or not intent[key].strip() or len(intent[key]) > 1000
           for key in ('target_capability', 'desired_delta')):
        raise ValueError('BOUNDED_DISCOVERY_INTENT_TEXT_REQUIRED')
    if set(intent) & gap_fields:
        from .gap_engine import validate_gap_details, COVERAGES
        if not gap_fields <= set(intent) or not isinstance(intent['baseline'], dict) or set(intent['baseline']) != {'workaround', 'coverage'}:
            raise ValueError('COMPLETE_GAP_DISCOVERY_INTENT_REQUIRED')
        if intent['baseline']['coverage'] not in COVERAGES or intent['required_delta'] != intent['desired_delta']:
            raise ValueError('INVALID_GAP_BASELINE_OR_DELTA')
        validate_gap_details({key: intent[key] for key in ('desired_inputs', 'desired_outputs', 'required_delta',
            'must_have', 'nice_to_have', 'discovery_risk_ceiling', 'auto_activation_ceiling')} |
            {'current_workaround': intent['baseline']['workaround'], 'impact': 'Confirmed gap'})
        if (any(not isinstance(intent[k], str) or not intent[k].strip() or len(intent[k]) > 200 for k in ('gap_id', 'consumer'))
                or not isinstance(intent['evidence_refs'], list) or not 1 <= len(intent['evidence_refs']) <= 30
                or any(not isinstance(v, str) or not v.strip() or len(v) > 300 for v in intent['evidence_refs'])):
            raise ValueError('INVALID_GAP_DISCOVERY_IDENTITY')
    constraints = intent['execution_constraints']
    if (not isinstance(constraints, list) or not 1 <= len(constraints) <= 12
            or any(not isinstance(value, str) or not value.strip() or len(value) > 300
                   for value in constraints)):
        raise ValueError('BOUNDED_DISCOVERY_CONSTRAINTS_REQUIRED')
    return {**intent, 'execution_constraints': list(constraints)}


def _matches_candidate_form(record: RepositoryRecord, intent: dict) -> bool:
    if intent.get('candidate_form') != 'EXECUTABLE_TOOL':
        return True
    name = record.canonical_owner_repo.rsplit('/', 1)[-1].lower()
    description = record.description.lower()
    catalog = (name.startswith('awesome-') or name.endswith('-awesome')
               or bool(re.search(
                   r'\b(curated (list|collection)|(list|collection) of (links|resources)|learning resources)\b',
                   description)))
    return not catalog


def _candidate(record: RepositoryRecord, domain: str, historical: RepositoryRecord | None) -> Candidate:
    duplication = 5 if historical and historical.previous_decision in {"IGNORE", "ARCHIVE"} else 0
    return Candidate(
        name=record.canonical_owner_repo,
        description=record.description,
        domains=[domain],
        stars=record.stars,
        duplication=duplication,
        current_need=4 if domain in {"AI_AGENT", "AI_EXPERIENCE", "QUANT_DATA"} else 3,
        expected_value=4,
        security_risk=1,
        url=record.url,
        github_repository_id=record.github_repository_id,
    )


def run_discovery(config: dict[str, Any], client: Any, db: Database, capability_profile: dict[str, Any],
                  run_id: str | None = None, *, capability_root=None,
                  consumer_bindings: list[dict] | None = None) -> DiscoveryRun:
    result = DiscoveryRun()
    discovery_intent = _discovery_intent(config)
    if discovery_intent.get('gap_id'):
        from .gap_engine import GapStore
        if GapStore(db).discovery_intent(discovery_intent['gap_id']) != discovery_intent:
            raise ValueError('GAP_INTENT_DOES_NOT_MATCH_CONFIRMED_EVIDENCE')
    query_groups = config.get("query_groups", [])
    per_query_cap = int(config.get("per_query_cap", 5))
    total_cap = int(config.get("total_candidate_cap", 20))
    enrichment_level = str(config.get("enrichment_level", "STANDARD")).upper()
    enrichment_cap = int(config.get("enrichment_candidate_cap", 3))

    # Complete the configured search first. Candidate caps apply after the
    # first-pass observations have been merged and ranked.
    hits: dict[int, dict[str, Any]] = {}
    for group in query_groups:
        domain = group.get("domain", "GENERAL")
        for query in group.get("queries", []):
            sort = group.get('sort', 'stars')
            options = {'sort':sort} if sort != 'stars' else {}
            api_result: ApiResult = client.search_repositories(query, page=1, per_page=per_query_cap, **options)
            result.request_count += 1
            if api_result.failure:
                result.failures.append({"code": "DISCOVERY_NOT_EVALUATED",
                                        "cause": api_result.failure.code,
                                        "message": api_result.failure.message, "query": query})
                continue
            result.search_counts[query] = len({r.github_repository_id for r in api_result.items})
            if isinstance(api_result.raw, dict) and api_result.raw.get("incomplete_results") is True:
                # Keep real hits but do not advance this search's incremental watermark.
                result.failures.append({"code": "DISCOVERY_NOT_EVALUATED", "cause": "INCOMPLETE_SEARCH",
                                        "message": "Search returned partial results", "query": query})
            for source_rank, record in enumerate(api_result.items, 1):
                hit = hits.setdefault(record.github_repository_id, {"record": record, "hits": [], "provenance": []})
                hit["hits"].append((domain, query))
                hit["provenance"].append({"source_type": "GITHUB_RADAR", "source_id": "GITHUB_RADAR",
                                          "scan_id": run_id, "source_query": query,
                                          "discovery_lane":group.get('lane','UNSPECIFIED'),
                                          "source_rank":source_rank, "search_sort":sort})

    exploration = config.get('exploration', {})
    if capability_root and exploration.get('community_sources'):
        from .discovery_surfaces import resolve_surfaces
        rows, failures, lookups = resolve_surfaces(exploration, client, db, hits, run_id)
        result.exploration['community_signals'] = rows
        result.exploration['community_requests'] = len(exploration['community_sources'])
        result.request_count += lookups
        result.failures.extend(failures)

    invoked: list[dict[str, Any]] = []
    if run_id and capability_root is not None and consumer_bindings:
        radar_queries = [query for group in query_groups for query in group.get("queries", [])]
        known_names = {hit["record"].canonical_owner_repo.lower() for hit in hits.values()}
        for binding in active_bindings(db, capability_root, consumer_bindings, "RADAR_DISCOVERY"):
            summary = {"raw_count": 0, "normalized_count": 0, "new_count": 0,
                       "rejected_irrelevant_count": 0,
                       "semantic_reviewed_count": 0}
            new_ids: set[int] = set()
            metadata_lookups = 0
            failure_code = None
            intent = []
            try:
                output = invoke_index(capability_root, binding, radar_queries)
                intent = output["intents"]
                summary["raw_count"] = output["raw_count"]
                summary["normalized_count"] = len(output["normalized"])
                for item in output["normalized"]:
                    if metadata_lookups >= min(max(int(binding.get("max_metadata_lookups", 3)), 1), 3):
                        break
                    name = item["owner_repo"]
                    provenance = {"source_type": "CAPABILITY", "source_id": binding["implementation_id"],
                                  "capability_id": binding["capability_id"], "implementation_id": binding["implementation_id"],
                                  "consumer": "RADAR_DISCOVERY", "scan_id": run_id,
                                  "index_source": "https://github.com/" + binding["implementation_id"].removeprefix("impl:"),
                                  "source_query": f"capability:{binding['capability_id']}:{item['intent']}"}
                    if name.lower() in known_names:
                        existing_hit = next((hit for hit in hits.values() if hit["record"].canonical_owner_repo.lower() == name.lower()), None)
                        if existing_hit and relevant_to_intent(binding, item["intent"], item["name"], existing_hit["record"]):
                            existing_hit["provenance"].append(provenance)
                        continue
                    owner, repository = name.split("/", 1)
                    if db.get_repository_by_name(name) is not None:
                        continue
                    response = client.get_repository(owner, repository)
                    metadata_lookups += 1
                    result.request_count += 1
                    if response.failure or not response.items:
                        failure_code = "GITHUB_LINK_LOOKUP_FAILED"
                        continue
                    record = response.items[0]
                    if not relevant_to_intent(binding, item["intent"], item["name"], record):
                        summary["rejected_irrelevant_count"] += 1
                        continue
                    if record.github_repository_id in hits or db.get_repository(record.github_repository_id):
                        continue
                    known_names.add(name.lower())
                    hit = hits.setdefault(record.github_repository_id, {"record": record, "hits": [], "provenance": []})
                    hit["provenance"].append(provenance)
                    intent_rule = (binding.get("intent_rules") or {}).get(item["intent"], {})
                    hit["hits"].append((intent_rule.get("domain", binding.get("discovery_domain", "AI_AGENT")),
                                        f"capability:{binding['capability_id']}:{item['intent']}"))
                    new_ids.add(record.github_repository_id)
                    if len(new_ids) >= min(max(int(binding["max_new_candidates"]), 1), 3):
                        break
                summary["new_count"] = len(new_ids)
                summary["metadata_lookups"] = metadata_lookups
            except Exception:
                failure_code = "CAPABILITY_INVOCATION_FAILED"
            invoked.append({"binding": binding, "summary": summary, "new_ids": new_ids,
                            "failure_code": failure_code, "intent": intent})

    result.exploration['observed_entities'] = [
        {'repository_id':key, 'name':hit['record'].canonical_owner_repo,
         'new_entity':db.get_repository(key) is None, 'provenance':hit['provenance']} for key,hit in hits.items()]
    raw_names = {hit['record'].canonical_owner_repo.lower() for hit in hits.values()}
    raw_names.update(row.get('canonical_owner_repo', row['owner_repo']).lower()
                     for row in result.exploration.get('community_signals', []))
    result.exploration['raw_unique_entities'] = len(raw_names)
    result.exploration['raw_new_entities'] = sum(db.get_repository_by_name(name) is None for name in raw_names)
    prepared: list[dict[str, Any]] = []
    for hit in hits.values():
        record = hit["record"]
        domain, query = hit["hits"][0]
        historical = db.get_repository(record.github_repository_id)
        if historical and not discovery_intent.get('gap_id') and historical.previous_decision in {"IGNORE", "ARCHIVE"} and historical.pushed_at == record.pushed_at and historical.release_state == record.release_state:
            if run_id:
                for hit_domain, hit_query in hit['hits']:
                    db.record_candidate_observation(run_id, record, hit_domain, hit_query,
                        historical.previous_score or 0, historical.previous_decision, 'ARCHIVE', None, [])
            continue
        evaluation = decide_candidate(score_candidate(_candidate(record, domain, historical), capability_profile))
        projection = material_evidence_projection(record)
        record.observation_fingerprint = fingerprint({"description": record.description, "topics": sorted(record.topics),
                                                       "stars": record.stars, "pushed_at": record.pushed_at,
                                                       "release_state": record.release_state})
        record.material_evidence_projection = projection
        record.material_evidence_fingerprint = fingerprint(projection)
        semantic_baseline = historical if historical and db.has_current_semantic_decision(record.github_repository_id) else None
        eligibility = review_eligibility(record, semantic_baseline)
        evaluation.review_reason = eligibility.reason if eligibility.reason else "OBSERVATION_CHANGED" if eligibility.observation_changed else "UNCHANGED"
        if discovery_intent.get('gap_id'):
            with db._connect() as connection:
                old = connection.execute('SELECT evaluation_json FROM canonical_candidates WHERE github_repository_id=?', (record.github_repository_id,)).fetchone()
            old_intent = json.loads(old[0]).get('discovery_intent', {}) if old else {}
            if old_intent.get('gap_id') != discovery_intent['gap_id']:
                evaluation.review_reason = 'USER_REQUESTED' if historical else 'FIRST_REVIEW'
        evaluation.source_query = query
        evaluation.source_group = domain
        evaluation.source_provenance = hit["provenance"]
        evaluation.discovery_intent = discovery_intent
        evaluation.intent_relevant = _matches_candidate_form(record, discovery_intent)
        prepared.append({"record": record, "evaluation": evaluation, "historical": historical,
                         "eligibility": eligibility, "hits": hit["hits"],
                         "enrichment_level": None, "enrichment_failures": []})

    rank = discovery_rank
    if capability_root and not config.get("discovery_intent"):
        from .recent_needs import need_rank, needs_summary
        active = needs_summary(capability_root)["active"]
        if active:
            tags = {x["record"].github_repository_id: x["record"].topics for x in prepared}
            rank = need_rank(active, tags)
    reserve = max(0, min(int(exploration.get('new_entity_reserve', 0)), total_cap))
    fresh = [item['evaluation'] for item in prepared if item['historical'] is None and item['evaluation'].intent_relevant]
    selected_evaluations = select_discovery_samples(fresh, reserve, rank_key=rank)
    broad = sorted([item for item in fresh if item.primary_route == 'GENERAL'], key=rank)
    if broad and selected_evaluations and broad[0] not in selected_evaluations:
        # Preserve frontier representation when making room for general tech.
        from .review_queue import discovery_lane
        replace = next((i for i in range(len(selected_evaluations)-1,-1,-1)
                        if discovery_lane(selected_evaluations[i]) != 'FRONTIER'), None)
        if replace is not None:
            selected_evaluations[replace] = broad[0]
    selected_evaluations += select_discovery_samples([item['evaluation'] for item in prepared
        if item['evaluation'] not in selected_evaluations], total_cap-len(selected_evaluations), rank_key=rank)
    selected = [item for evaluation in selected_evaluations for item in prepared if item["evaluation"] is evaluation]
    selected_ids = {item["record"].github_repository_id for item in selected}
    result.exploration['new_entities_selected'] = sum(item['historical'] is None for item in selected)
    enrich_eligible = [item for item in selected if item['evaluation'].intent_relevant
                       and item["evaluation"].priority in {"HIGH_PRIORITY", "SECONDARY"}]
    enrich_ids = {item.candidate.github_repository_id for item in
                  select_discovery_samples([item["evaluation"] for item in enrich_eligible], enrichment_cap, rank_key=rank)}
    for item in selected:
        record = item["record"]
        evaluation = item["evaluation"]
        historical = item["historical"]
        eligibility = item["eligibility"]
        if record.github_repository_id in enrich_ids and hasattr(client, "enrich_repository"):
            owner, repo = record.canonical_owner_repo.split("/", 1)
            evidence = client.enrich_repository(owner, repo, level=enrichment_level)
            item["enrichment_level"] = evidence.level
            item["enrichment_failures"] = evidence.failures
            evaluation.repository_evidence = evidence.to_dict()
            evaluation.evidence.append(f"enrichment_level={evidence.level}")
            evaluation.evidence.extend(f"enrichment_failure={entry['source']}:{entry['code']}" for entry in evidence.failures)
            if evidence.readme:
                evaluation.candidate.readme = evidence.readme
            if eligibility.reason or evaluation.review_reason in {'USER_REQUESTED', 'FIRST_REVIEW'}:
                evaluation.semantic_review = LocalSemanticChancellor().review(build_review_packet(
                    evaluation.candidate.__dict__, {"score_total": evaluation.total, "priority": evaluation.priority},
                    capability_profile, [], evidence.to_dict()))
        if historical:
            evaluation.evidence.append("historical_identity_match=true")
        if any(record.github_repository_id in invocation["new_ids"] for invocation in invoked):
            evaluation.evidence.append("untrusted_capability_index_link=true")
        db.upsert_repository(record)
        db.record_evaluation(
            record.github_repository_id,
            evaluation.total,
            evaluation.decision,
            [evaluation.primary_route, *evaluation.secondary_routes],
            evaluation.reason_code if evaluation.decision in {"IGNORE", "ARCHIVE", "REFERENCE_ONLY"} else None,
            evaluation.review_after,
        )
        if evaluation.semantic_review:
            from .candidate_pipeline import persist_candidate
            persist_candidate(db, evaluation, run_id)
        result.decisions.append(evaluation)

    if run_id:
        # Remember newly observed identities even when review capacity is full.
        # Observation does not create a decision, ownership, or adoption.
        for item in prepared:
            if item['historical'] is None and item['record'].github_repository_id not in selected_ids:
                db.upsert_repository(item['record'])
        # Keep every source-query hit as auditable observation evidence, while
        # the scan's candidate_count remains bounded by the selected result set.
        for item in prepared:
            evaluation = item["evaluation"]
            for domain, query in item["hits"]:
                db.record_candidate_observation(
                    run_id=run_id, record=item["record"], discovery_domain=domain, source_query=query,
                    score=evaluation.total, decision=evaluation.decision, priority=evaluation.priority,
                    enrichment_level=item["enrichment_level"] if item["record"].github_repository_id in selected_ids else None,
                    enrichment_failures=item["enrichment_failures"] if item["record"].github_repository_id in selected_ids else [],
                )
        for invocation in invoked:
            binding = invocation["binding"]
            invocation["summary"]["selected_new_count"] = len(invocation["new_ids"] & selected_ids)
            reviewed = [item for item in selected if item["record"].github_repository_id in invocation["new_ids"]
                        and item["evaluation"].semantic_review]
            invocation["summary"]["semantic_reviewed_count"] = len(reviewed)
            material_reviewed = [item for item in reviewed if item["evaluation"].candidate.readme.strip()
                                 and item["evaluation"].semantic_review.get("ACTION") == "USER_REVIEW_RECOMMENDED"]
            material = bool(material_reviewed)
            downstream = {"new_candidate_ids": sorted(invocation["new_ids"]),
                          "semantic_reviewed_ids": sorted(item["record"].github_repository_id for item in reviewed),
                          "material_reviewed_ids": sorted(item["record"].github_repository_id for item in material_reviewed)}
            db.record_capability_invocation(
                capability_id=binding["capability_id"], implementation_id=binding["implementation_id"],
                adapter_type=binding["adapter_type"], consumer="RADAR_DISCOVERY", task_run_id=run_id,
                input_intent=invocation["intent"], output_summary=invocation["summary"],
                downstream_effect=downstream, success=invocation["failure_code"] is None,
                material_use=material, failure_code=invocation["failure_code"])
            if material:
                db.record_real_use(binding["repository_id"], "TechChancellor Radar", "capability-source-discovery",
                                   f"{len(material_reviewed)} new candidate(s) semantically reviewed with source evidence",
                                   f"scan:{run_id};repo_ids:{','.join(str(item['record'].github_repository_id) for item in material_reviewed)}",
                                   real_task_evidence=True)
            result.capability_invocations.append({"capability_id": binding["capability_id"],
                "implementation_id": binding["implementation_id"], "consumer": "RADAR_DISCOVERY",
                "material_use": material, "failure_code": invocation["failure_code"], **invocation["summary"]})
    if hasattr(client, "budget") and hasattr(client.budget, "used"):
        result.request_count = client.budget.used + result.exploration.get('community_requests',0)
    if run_id and capability_root and exploration:
        from pathlib import Path
        from .autonomous_intelligence import _save
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', run_id):
            raise ValueError('BOUNDED_DISCOVERY_RUN_ID_REQUIRED')
        root = Path(capability_root).absolute()
        _save(root, root/'state/discovery-observations'/(run_id+'.json'), result.exploration)
    return result
