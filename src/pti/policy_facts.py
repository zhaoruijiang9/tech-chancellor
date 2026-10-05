"""Evidence-backed implementation facts, independent of repository names."""
import json
from .registry import load_registry

FIELDS = {'domain_sensitivity', 'execution_requirements', 'credential_requirements',
          'service_persistence', 'host_access', 'protected_data', 'human_authorization',
          'activation_restriction'}


def validate_facts(facts: dict):
    if not isinstance(facts, dict) or set(facts) - FIELDS:
        raise ValueError('policy facts require known fields and an evidence reference')
    enums = {'domain_sensitivity': {'PUBLIC', 'FINANCIAL', 'PRIVATE_CONTEXT', 'UNKNOWN'},
             'service_persistence': {'NONE', 'PERSISTENT', 'UNKNOWN'},
             'host_access': {'NONE', 'SENSITIVE', 'UNKNOWN'},
             'protected_data': {'NONE', 'SENSITIVE', 'UNKNOWN'},
             'human_authorization': {'NOT_REQUIRED', 'REQUIRED', 'UNKNOWN'},
             'activation_restriction': {'NONE', 'HUMAN_GATE', 'UNKNOWN'}}
    for key, value in facts.items():
        if key in enums and value not in enums[key]:
            raise ValueError('invalid policy fact value')
        if key not in enums and (not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value)):
            raise ValueError('requirements must be string lists')
    return facts


def set_policy_facts(db, repository_id: int, facts: dict, evidence_ref: str):
    validate_facts(facts)
    if not isinstance(evidence_ref, str) or not evidence_ref.strip() or db.get_repository(repository_id) is None:
        raise ValueError('policy facts require a known repository and evidence')
    with db._connect() as connection:
        connection.execute('''INSERT INTO implementation_policy_facts(repository_id,facts_json,evidence_ref)
            VALUES (?,?,?) ON CONFLICT(repository_id) DO UPDATE SET facts_json=excluded.facts_json,
            evidence_ref=excluded.evidence_ref''', (repository_id, json.dumps(facts), evidence_ref))


def implementation_facts(connection, repository_id: int):
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    facts = {}
    if 'implementation_policy_facts' in tables:
        row = connection.execute('SELECT facts_json FROM implementation_policy_facts WHERE repository_id=?', (repository_id,)).fetchone()
        if row:
            facts = validate_facts(json.loads(row[0]))
    sensitivities = set()
    if {'capability_sources', 'implementation_capabilities', 'capability_implementations'} <= tables:
        definitions = {c['id']: c['sensitivity'] for c in load_registry()['capabilities']}
        for row in connection.execute('''SELECT m.capability_id FROM implementation_capabilities m
                JOIN capability_implementations i USING(implementation_id)
                JOIN capability_sources s USING(source_id) WHERE s.github_repository_id=?''', (repository_id,)):
            sensitivity = definitions.get(row[0], 'UNKNOWN')
            if sensitivity not in {'PUBLIC', 'UNKNOWN'}:
                sensitivities.add(sensitivity)
    # Topic/domain knowledge is not a permission or evidence of private data access.
    # Explicit execution requirements, credentials and protected access still veto.
    sensitive = bool(facts.get('domain_sensitivity') == 'PRIVATE_CONTEXT'
                     or facts.get('host_access') == 'SENSITIVE' or facts.get('protected_data') == 'SENSITIVE')
    gate = (sensitive or facts.get('human_authorization') == 'REQUIRED'
            or facts.get('activation_restriction') == 'HUMAN_GATE'
            or bool(facts.get('credential_requirements')) or facts.get('service_persistence') == 'PERSISTENT'
            or bool(facts.get('execution_requirements')))
    return {**facts, 'linked_sensitivities': sorted(sensitivities), 'sensitive': sensitive, 'human_gate': gate}
