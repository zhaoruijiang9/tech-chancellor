"""Proportionate one-shot trial admission and append-only observation, not activation."""

import hashlib
import json
from pathlib import Path
import re

from .risk_policy import evaluate_risk_policy
from .secure_execution import ExecutionContract


def assess_trial(contract, review, facts, controls):
    """Review the actual capability path; do not require whole-repository trust.

    Maturity affects review depth, never privileges. Unverified dependencies can
    need a different acquisition profile without implying T3 or a permanent ban.
    """
    spec = ExecutionContract.from_dict(contract)
    risk = evaluate_risk_policy(spec.to_dict(),
        {'source_reviewed': review.get('entrypoint_reviewed') is True,
         'lock_verified': review.get('lock_verified') is True}, controls)
    mature = bool(review.get('maturity_evidence'))
    missing = list(risk['missing_controls'])
    if review.get('fixed_provenance') is not True:
        missing.append('FIXED_PROVENANCE')
    if not mature and review.get('expanded_entrypoint_review') is not True:
        missing.append('EXPANDED_ENTRYPOINT_REVIEW')
    gate = bool(facts.get('human_gate')) or risk['risk_tier'] >= 3
    if gate:
        missing.append('INDEPENDENT_HIGH_RISK_HUMAN_GATE')
    return {'policy': 'PROPORTIONAL_ASSURANCE_V1', 'trial_eligible': not missing and not gate,
            'activation_eligible': False, 'risk_tier': risk['risk_tier'], 'human_gate': gate,
            'assurance_depth': 'FOCUSED_CAPABILITY_PATH' if mature else 'EXPANDED_ENTRYPOINT_REVIEW',
            'restrictions': ['ONE_SHOT_CONTAINMENT', 'NO_CREDENTIALS_OR_SENSITIVE_HOST',
                             'EXPLICIT_PUBLIC_INPUTS', 'NO_ACTIVATION_OR_USE_EFFECT'],
            'missing_controls': list(dict.fromkeys(missing)),
            'activation_qualification': review.get('qualification_state', 'INCOMPLETE'),
            'maturity_is_safety_proof': False}


def initialize_trial_schema(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS implementation_trials (
        id INTEGER PRIMARY KEY AUTOINCREMENT, repository_id INTEGER NOT NULL,
        gap_id TEXT NOT NULL, source_pin TEXT NOT NULL, review_history_id INTEGER NOT NULL,
        receipt_json TEXT NOT NULL, evidence_digest TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')


def _opportunity_context(root, db, repository_id, spec, review, *, execution=True):
    from .opportunity_intelligence import load_opportunity, personal_snapshot, _digest
    from urllib.parse import urlsplit
    observation = load_opportunity(root, review.get('opportunity_digest'))
    record = db.get_repository(repository_id)
    if (record is None or urlsplit(record.url)._replace(fragment='', query='').geturl().rstrip('/').lower()
            != observation['source']['url'].rstrip('/').lower()):
        raise ValueError('OPPORTUNITY_REPOSITORY_IDENTITY_REQUIRED')
    if spec.source_pin != observation['source']['revision']:
        raise ValueError('OPPORTUNITY_FIXED_SOURCE_MISMATCH')
    if review.get('execution_contract_digest') != _digest(spec.to_dict()):
        raise ValueError('REVIEWED_TRIAL_CONTRACT_MISMATCH')
    if execution:
        if observation['output_kind'] == 'METHOD':
            raise ValueError('METHOD_REVIEW_CANNOT_AUTHORIZE_CODE')
        if observation['profile_digest'] != _digest(personal_snapshot(root)):
            raise ValueError('OPPORTUNITY_COMPARISON_REASSESSMENT_REQUIRED')
        if observation['recommendation'] != 'TRIAL_RECOMMENDED' or observation['risk']['tier'] >= 3:
            raise ValueError('OPPORTUNITY_TRIAL_REVIEW_REQUIRED')
    return {'trial_origin':'OPPORTUNITY', 'opportunity_id':observation['opportunity_id'],
            'opportunity_digest':observation['evidence_digest'], 'source_pin':spec.source_pin,
            'comparison_profile_digest':observation['profile_digest'],
            'execution_contract':spec.to_dict(), 'execution_contract_digest':_digest(spec.to_dict())}


def trial_facts_from_connection(connection, repository_id):
    """Read independent permission evidence, including explicit risk reviews."""
    from .policy_facts import implementation_facts
    facts = implementation_facts(connection, repository_id)
    rows = connection.execute("""SELECT r.assessment_json FROM risk_assessments r
        JOIN capability_implementations i USING(implementation_id)
        JOIN capability_sources s USING(source_id) WHERE s.github_repository_id=?""", (repository_id,))
    facts['human_gate'] |= any(json.loads(r[0]).get('assessment_basis') == 'EXPLICIT_REVIEW'
                               and json.loads(r[0]).get('risk_tier', 0) >= 3 for r in rows)
    return facts


def trial_facts(db, repository_id):
    with db._connect() as connection:
        return trial_facts_from_connection(connection, repository_id)


def run_trial(root, db, repository_id, gap_id, spec, review, source, input_text, run_id):
    """Execute one reviewed candidate without activation or usage writes."""
    from .trial_control import trial_policy
    if trial_policy(root)["mode"] == "CHECK_ONLY":
        raise ValueError("TRIALS_PAUSED")
    from .protected_roots import check_writable
    from .secure_execution import DockerWSL2Backend, SandboxRejected
    from .tiered_execution import load_profile
    root = Path(root).resolve()
    if not Path(db.path).absolute().is_relative_to(root):
        raise ValueError('TRIAL_DATABASE_OUTSIDE_PROJECT')
    check_writable(root)
    if check_writable(db.path, root) != Path(db.path).absolute():
        raise ValueError('TRIAL_DATABASE_LINK_REJECTED')
    spec = ExecutionContract.from_dict(spec.to_dict())
    if gap_id is None:
        context = _opportunity_context(root, db, repository_id, spec, review)
        from .secure_execution import _tree_hashes
        from .opportunity_intelligence import _digest
        if (isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1
                or Path(source).absolute() != root/'state/activation_work'/str(run_id)/'source'):
            raise ValueError('OPPORTUNITY_TRIAL_SNAPSHOT_PATH_REQUIRED')
        if check_writable(source, root) != Path(source).absolute():
            raise ValueError('OPPORTUNITY_TRIAL_SNAPSHOT_LINK_REJECTED')
        if review.get('source_snapshot_digest') != _digest(_tree_hashes(Path(source))):
            raise ValueError('REVIEWED_TRIAL_SNAPSHOT_MISMATCH')
        context['source_snapshot_digest'] = review['source_snapshot_digest']
    else:
        if review.get('opportunity_digest'):
            raise ValueError('ONE_TRIAL_ORIGIN_REQUIRED')
        context = {'trial_origin':'GAP', 'gap_id':gap_id}
    with db._connect() as c:
        if gap_id is not None and not c.execute('''SELECT 1 FROM gap_candidate_assessments a JOIN capability_gaps g USING(gap_id)
                WHERE a.repository_id=? AND a.gap_id=? AND g.status NOT IN ('OBSERVED','DEFERRED','FILLED')''',
                (repository_id, gap_id)).fetchone():
            raise SandboxRejected('EXPLICIT_REVIEWED_OPEN_GAP_TRIAL_REQUIRED')
    facts = trial_facts(db, repository_id)
    backend = DockerWSL2Backend(root)
    backend.health()
    if spec.contract_version == 2:
        load_profile(root)
    admission = assess_trial(spec.to_dict(), review, facts,
                             {'backend': True, 'dependency_build': True, 'public_egress': True})
    if not admission['trial_eligible']:
        raise SandboxRejected('TRIAL_CONTROLS_REQUIRED:' + ';'.join(admission['missing_controls']))
    workspace = backend.prepare(spec, source, input_text, run_id)
    result = backend.run(spec, workspace)
    if spec.contract_version == 1:
        result['artifact_cleanup'] = 'NOT_CREATED'
    return admission, {**result, **context}


def latest_trial(connection, repository_id, gap_id=None):
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='implementation_trials'").fetchone():
        return None
    clause, args = 'repository_id=?', [repository_id]
    if gap_id is not None:
        clause += ' AND gap_id=?'
        args.append(gap_id)
    row = connection.execute('SELECT id,receipt_json FROM implementation_trials WHERE ' + clause +
                             ' ORDER BY id DESC LIMIT 1', args).fetchone()
    return {**json.loads(row[1]), 'record_id': row[0]} if row else None


def record_trial(root, db, repository_id, gap_id, source_pin, receipt_path):
    """Persist observed evidence. No queue, adoption, risk or workflow writes."""
    from .protected_roots import check_writable
    relative = Path(receipt_path)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('TRIAL_RECEIPT_PATH_REJECTED')
    root = Path(root).resolve()
    check_writable(root)
    if not Path(db.path).absolute().is_relative_to(root):
        raise ValueError('TRIAL_DATABASE_OUTSIDE_PROJECT')
    path = root / relative
    if path.resolve() != path.absolute() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError('TRIAL_RECEIPT_PATH_REJECTED')
    check_writable(path, root)
    if check_writable(db.path, root) != Path(db.path).absolute():
        raise ValueError('TRIAL_DATABASE_LINK_REJECTED')
    if not re.fullmatch('[0-9a-f]{40}', source_pin):
        raise ValueError('FIXED_TRIAL_SOURCE_REQUIRED')
    raw = path.read_bytes()
    receipt = json.loads(raw)
    if any(k in receipt for k in ('tested_capability','tested_path','capability_type','untested_paths')):
        if (receipt.get('capability_type') not in {'ADDITIVE','REPLACEMENT'}
                or not all(isinstance(receipt.get(k),str) and receipt[k].strip()
                           for k in ('tested_capability','tested_path'))
                or not isinstance(receipt.get('untested_paths'),list)
                or any(not isinstance(p,str) or not p.strip() for p in receipt['untested_paths'])):
            raise ValueError('EXPLICIT_TESTED_CAPABILITY_AND_PATH_REQUIRED')
    if (receipt.get('status') not in {'SANDBOX_EVALUATED', 'TRIAL_FAILED'}
            or receipt.get('outcome') not in {'SIGNIFICANT_DELTA', 'USEFUL_DELTA', 'MARGINAL', 'NO_DELTA', 'NEGATIVE', 'UNKNOWN'}):
        raise ValueError('OBSERVED_TRIAL_OUTCOME_REQUIRED')
    if receipt['status'] == 'SANDBOX_EVALUATED' and not (
            receipt.get('candidate_execution') is True and receipt.get('cleanup') == 'CONTAINER_DESTROYED'
            and receipt.get('filesystem_input_unchanged') is True
            and receipt.get('artifact_cleanup') in {'REMOVED', 'NOT_CREATED'}):
        raise ValueError('REAL_EXECUTION_AND_CLEANUP_RECEIPT_REQUIRED')
    if gap_id is None:
        return _record_opportunity_trial(root, db, repository_id, source_pin, relative, raw, receipt)
    with db._connect() as c:
        reviewed = c.execute('SELECT max(chancellor_history_id) FROM gap_candidate_assessments WHERE gap_id=? AND repository_id=?',
                             (gap_id, repository_id)).fetchone()[0]
        if reviewed is None:
            raise ValueError('FORMALLY_REVIEWED_GAP_CANDIDATE_REQUIRED')
        result = {**receipt, 'repository_id': repository_id, 'gap_id': gap_id, 'source_pin': source_pin,
                  'review_history_id': reviewed, 'receipt_path': relative.as_posix(),
                  'receipt_sha256': hashlib.sha256(raw).hexdigest(), 'adoption_effect': 'NONE', 'usage_effect': 'NONE'}
        payload = json.dumps(result, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        initialize_trial_schema(c)
        c.execute('''INSERT OR IGNORE INTO implementation_trials
            (repository_id,gap_id,source_pin,review_history_id,receipt_json,evidence_digest) VALUES (?,?,?,?,?,?)''',
            (repository_id, gap_id, source_pin, reviewed, payload, digest))
        record = c.execute('SELECT id FROM implementation_trials WHERE evidence_digest=?', (digest,)).fetchone()[0]
    return {**result, 'record_id': record}


def _record_opportunity_trial(root, db, repository_id, source_pin, relative, raw, receipt):
    from .protected_roots import check_writable
    from .opportunity_intelligence import _digest
    from .capability_renewal import validate_comparison
    spec = ExecutionContract.from_dict(receipt.get('execution_contract', {}))
    context = _opportunity_context(root, db, repository_id, spec, receipt, execution=False)
    if receipt.get('trial_origin') != 'OPPORTUNITY' or source_pin != spec.source_pin:
        raise ValueError('OPPORTUNITY_TRIAL_ORIGIN_MISMATCH')
    validate_comparison(receipt.get('comparison'), receipt['outcome'], receipt['status'])
    result = {**receipt, **context, 'repository_id':repository_id, 'gap_id':None,
              'receipt_path':relative.as_posix(), 'receipt_sha256':hashlib.sha256(raw).hexdigest(),
              'adoption_effect':'NONE', 'usage_effect':'NONE'}
    digest = _digest(result)
    result['evidence_digest'] = digest
    directory = root/'state/opportunity-trials'
    if check_writable(directory, root) != directory.absolute():
        raise ValueError('OPPORTUNITY_TRIAL_RECORD_LINK_REJECTED')
    directory.mkdir(parents=True, exist_ok=True)
    target = directory/(digest+'.json')
    if check_writable(target, root) != target.absolute():
        raise ValueError('OPPORTUNITY_TRIAL_RECORD_LINK_REJECTED')
    text = json.dumps(result, ensure_ascii=False, indent=2)+'\n'
    try:
        with target.open('x', encoding='utf-8') as handle:
            handle.write(text)
    except FileExistsError:
        if target.read_text(encoding='utf-8') != text:
            raise ValueError('OPPORTUNITY_TRIAL_RECORD_CONFLICT')
    return result


def opportunity_trial_history(root):
    """Read immutable opportunity receipts; malformed records cannot imply adoption."""
    from .protected_roots import check_target
    from .opportunity_intelligence import _digest
    from .capability_renewal import validate_comparison
    root = Path(root).absolute()
    directory = root/'state/opportunity-trials'
    if check_target(root, directory) != directory:
        raise ValueError('OPPORTUNITY_TRIAL_RECORD_LINK_REJECTED')
    rows, errors = [], []
    if not directory.exists():
        return {'items':rows, 'errors':errors}
    for path in sorted(directory.glob('*.json')):
        try:
            if check_target(root, path) != path or path.stat().st_size > 2_000_000:
                raise ValueError('OPPORTUNITY_TRIAL_RECORD_PATH_OR_SIZE')
            value = json.loads(path.read_text(encoding='utf-8'))
            if (not isinstance(value, dict) or value.get('trial_origin') != 'OPPORTUNITY'
                    or value.get('adoption_effect') != 'NONE' or value.get('usage_effect') != 'NONE'
                    or value.get('gap_id') is not None or value.get('evidence_digest') != path.stem
                    or _digest({k:v for k,v in value.items() if k != 'evidence_digest'}) != path.stem):
                raise ValueError('OPPORTUNITY_TRIAL_EVIDENCE_INTEGRITY_REQUIRED')
            validate_comparison(value.get('comparison'), value.get('outcome'), value.get('status'))
            if value.get('status') not in {'SANDBOX_EVALUATED', 'TRIAL_FAILED'}:
                raise ValueError('OBSERVED_TRIAL_STATUS_REQUIRED')
            if (not isinstance(value.get('opportunity_id'), str)
                    or not re.fullmatch(r'opportunity:[0-9a-f]{24}', value['opportunity_id'])
                    or not isinstance(value.get('observed_at', ''), str)):
                raise ValueError('OPPORTUNITY_TRIAL_ID_OR_TIME_REQUIRED')
            spec = ExecutionContract.from_dict(value.get('execution_contract', {}))
            if value.get('source_pin') != spec.source_pin or value.get('execution_contract_digest') != _digest(spec.to_dict()):
                raise ValueError('OPPORTUNITY_TRIAL_CONTRACT_MISMATCH')
            rows.append(value)
        except (OSError, ValueError, TypeError, KeyError) as error:
            errors.append({'file':path.name,'reason':str(error)})
    rows.sort(key=lambda r:(r.get('observed_at',''),bool(r.get('scope_annotation_of')),r['evidence_digest']), reverse=True)
    return {'items':rows,'errors':errors}
