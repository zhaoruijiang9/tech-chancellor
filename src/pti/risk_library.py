"""Persist evidence-bounded risk explanations without changing adoption or approvals."""

from collections import Counter
import json
from pathlib import Path

from .capability_intelligence import CapabilityStore
from .risk_policy import evaluate_risk_policy
from .secure_execution import DockerWSL2Backend, secure_execution_status
from .tiered_execution import load_profile, profile_status


def audit_library_risk(root: Path, db, reviews: dict | None = None) -> dict:
    """Reviews contain explicit contracts/evidence; absent facts remain UNKNOWN."""
    reviews = reviews or {}
    profiles = profile_status(root)
    controls = {'backend': secure_execution_status(root).get('status') == 'VERIFIED_RECEIPT',
                'dependency_build': profiles['dependency_build'] == 'AVAILABLE',
                'public_egress': profiles['controlled_network'] == 'AVAILABLE'}
    with db._connect() as connection:
        rows = connection.execute('''SELECT i.*,s.canonical_name,s.github_repository_id,
            a.activation_state,r.category,r.blocker,d.decision_json,
            (SELECT q.contract_json FROM activation_queue q WHERE q.repository_id=s.github_repository_id
                ORDER BY q.id DESC LIMIT 1) contract_json
            FROM capability_implementations i LEFT JOIN capability_sources s USING(source_id)
            LEFT JOIN activation_records a ON a.github_repository_id=s.github_repository_id
            LEFT JOIN activation_readiness r USING(implementation_id)
            LEFT JOIN chancellor_decisions d ON d.github_repository_id=s.github_repository_id
            WHERE NOT EXISTS (SELECT 1 FROM personal_states p WHERE p.subject_type='IMPLEMENTATION'
                AND p.subject_id=i.implementation_id AND p.state='USED') ORDER BY i.implementation_id''').fetchall()
        current_ids = {row['implementation_id'] for row in rows}
        for old in connection.execute('SELECT implementation_id FROM risk_assessments').fetchall():
            if old[0] not in current_ids:
                connection.execute('DELETE FROM risk_assessments WHERE implementation_id=?', (old[0],))
        counts, assessments = Counter(), []
        for row in rows:
            key = row['implementation_id']
            review = reviews.get(key, {})
            decision = json.loads(row['decision_json'] or '{}')
            evidence = {'value_decision': decision.get('ACTION', 'NOT_EVALUATED'), **review.get('evidence', {})}
            contract = review.get('contract', {})
            confidence = 'EXPLICIT_REVIEW' if review else 'UNKNOWN_REQUIRES_REVIEW'
            registered_contract = json.loads(row['contract_json'] or '{}')
            if not review and (registered_contract.get('adapter') == 'READ_ONLY_MARKDOWN_INDEX'
                               or row['implementation_type'] in {'KNOWLEDGE_PATTERN', 'METHOD', 'DECLARATIVE_SKILL'}):
                contract = {'runtime_type': 'REFERENCE', 'dependency_mode': 'NONE', 'network_policy': 'NONE',
                            'credential_requirements': [], 'execution_mode': 'ONE_SHOT',
                            'host_access': 'NO_HOST_ACCESS', 'privilege': 'UNPRIVILEGED', 'data_sensitivity': 'PUBLIC'}
                confidence = 'REGISTERED_NON_EXECUTABLE_FORM'
            # Existing high-sensitivity gates survive even a supplied low-risk proposal.
            from .policy_facts import implementation_facts
            facts = implementation_facts(connection, row['github_repository_id'])
            if facts['sensitive']:
                evidence['sensitive_behavior'] = True
                contract = {**contract, 'data_sensitivity': 'SENSITIVE'}
                confidence = 'EXISTING_PROTECTED_BOUNDARY'
            if facts.get('credential_requirements'):
                contract = {**contract, 'credential_requirements': facts['credential_requirements']}
            if facts.get('service_persistence') == 'PERSISTENT':
                contract = {**contract, 'execution_mode': 'SERVICE'}
            if facts.get('host_access') == 'SENSITIVE':
                contract = {**contract, 'host_access': 'SENSITIVE'}
            if facts.get('execution_requirements'):
                evidence['unknown_behaviors'] = facts['execution_requirements']
            result = evaluate_risk_policy(contract, evidence, controls)
            if facts['human_gate']:
                result['human_approval_required'] = True
                result['auto_validation_eligible'] = result['auto_promotion_eligible'] = False
                result['missing_controls'].append('IMPLEMENTATION_FACTS_HUMAN_GATE')
            if row['activation_state'] in {'BLOCKED_HUMAN', 'FAILED_WITH_EXPLAINED_REASON'}:
                result['human_approval_required'] = True
                result['auto_validation_eligible'] = result['auto_promotion_eligible'] = False
                result['missing_controls'].append('EXISTING_ACTIVATION_GATE_REVIEW')
            if result['risk_tier'] > 0 and not result['auto_promotion_eligible']:
                result['missing_controls'].append('TASK_ADAPTER_AND_VALUE_EVALUATION')
            result.update(implementation_id=key, repository=row['canonical_name'],
                          assessment_basis=confidence, source_pin=review.get('source_pin'),
                          existing_readiness=row['category'], existing_blocker=row['blocker'],
                          why_blocked='; '.join(result['missing_controls']))
            ref = str(review.get('evidence_ref', 'library-registration-and-existing-gates'))
            if review.get('readiness_category'):
                from .activation_readiness import READINESS_CATEGORIES
                category = review['readiness_category']
                blocker = str(review.get('readiness_explanation', '')).strip()
                if category not in READINESS_CATEGORIES or not blocker:
                    raise ValueError('Explicit readiness reclassification needs a category and explanation')
                connection.execute('''INSERT INTO activation_readiness(implementation_id,category,blocker)
                    VALUES (?,?,?) ON CONFLICT(implementation_id) DO UPDATE SET category=excluded.category,
                    blocker=excluded.blocker,audited_at=CURRENT_TIMESTAMP''', (key, category, blocker[:1000]))
                result['existing_readiness'], result['existing_blocker'] = category, blocker
            connection.execute('''INSERT INTO risk_assessments(implementation_id,assessment_json,evidence_ref)
                VALUES (?,?,?) ON CONFLICT(implementation_id) DO UPDATE SET
                assessment_json=excluded.assessment_json,evidence_ref=excluded.evidence_ref,
                assessed_at=CURRENT_TIMESTAMP''', (key, json.dumps(result, ensure_ascii=False), ref))
            counts[result['risk_tier']] += 1
            assessments.append(result)
    return {'scope': 'non-USED implementations only; no activation or state promotion',
            'counts': {str(tier): counts[tier] for tier in range(5)}, 'assessments': assessments}


def register_verified_profiles(root: Path, db) -> dict:
    """Only real qualification plus a live backend check grants platform availability."""
    _, proof = load_profile(root)
    DockerWSL2Backend(root).health()
    store = CapabilityStore(db.path)
    for key, name, description in (
            ('BOUNDED_DEPENDENCY_EXECUTION', '受限依赖构建执行', 'Locked npm, disabled lifecycle, container build and offline runtime'),
            ('CONTROLLED_NETWORK_EXECUTION', '受控公共联网执行', 'One-shot proxy-only public IPv4 port 443; no credentials or host secrets')):
        store.upsert_capability(key, name, description)
        with db._connect() as connection:
            connection.execute("DELETE FROM personal_states WHERE subject_type='CAPABILITY' AND subject_id=? AND state='MISSING_CAPABILITY'", (key,))
        for state in ('VERIFIED', 'AVAILABLE'):
            store.set_personal_state('CAPABILITY', key, state, 'risk-profile-qualification:' + proof['run_id'])
    return {'status': 'VERIFIED_AVAILABLE', 'used': False, 'run_id': proof['run_id']}
