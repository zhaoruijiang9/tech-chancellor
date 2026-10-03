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


def run_trial(root, db, repository_id, gap_id, spec, review, source, input_text, run_id):
    """Execute only the explicitly requested reviewed candidate, without a queue."""
    from .policy_facts import implementation_facts
    from .protected_roots import check_writable
    from .secure_execution import DockerWSL2Backend, SandboxRejected
    from .tiered_execution import load_profile
    root = Path(root).resolve()
    if not Path(db.path).absolute().is_relative_to(root):
        raise ValueError('TRIAL_DATABASE_OUTSIDE_PROJECT')
    check_writable(root)
    if check_writable(db.path, root) != Path(db.path).absolute():
        raise ValueError('TRIAL_DATABASE_LINK_REJECTED')
    with db._connect() as c:
        if not c.execute('''SELECT 1 FROM gap_candidate_assessments a JOIN capability_gaps g USING(gap_id)
                WHERE a.repository_id=? AND a.gap_id=? AND g.status NOT IN ('OBSERVED','DEFERRED','FILLED')''',
                (repository_id, gap_id)).fetchone():
            raise SandboxRejected('EXPLICIT_REVIEWED_OPEN_GAP_TRIAL_REQUIRED')
        facts = implementation_facts(c, repository_id)
        rows = c.execute('''SELECT r.assessment_json FROM risk_assessments r
            JOIN capability_implementations i USING(implementation_id)
            JOIN capability_sources s USING(source_id) WHERE s.github_repository_id=?''', (repository_id,))
        facts['human_gate'] |= any(json.loads(r[0]).get('assessment_basis') == 'EXPLICIT_REVIEW'
                                  and json.loads(r[0]).get('risk_tier', 0) >= 3 for r in rows)
    backend = DockerWSL2Backend(root)
    backend.health()
    load_profile(root)
    admission = assess_trial(spec.to_dict(), review, facts,
                             {'backend': True, 'dependency_build': True, 'public_egress': True})
    if not admission['trial_eligible']:
        raise SandboxRejected('TRIAL_CONTROLS_REQUIRED:' + ';'.join(admission['missing_controls']))
    workspace = backend.prepare(spec, source, input_text, run_id)
    return admission, backend.run(spec, workspace)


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
    if (receipt.get('status') not in {'SANDBOX_EVALUATED', 'TRIAL_FAILED'}
            or receipt.get('outcome') not in {'SIGNIFICANT_DELTA', 'USEFUL_DELTA', 'MARGINAL', 'NO_DELTA', 'NEGATIVE', 'UNKNOWN'}):
        raise ValueError('OBSERVED_TRIAL_OUTCOME_REQUIRED')
    if receipt['status'] == 'SANDBOX_EVALUATED' and not (
            receipt.get('candidate_execution') is True and receipt.get('cleanup') == 'CONTAINER_DESTROYED'
            and receipt.get('filesystem_input_unchanged') is True
            and receipt.get('artifact_cleanup') in {'REMOVED', 'NOT_CREATED'}):
        raise ValueError('REAL_EXECUTION_AND_CLEANUP_RECEIPT_REQUIRED')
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
