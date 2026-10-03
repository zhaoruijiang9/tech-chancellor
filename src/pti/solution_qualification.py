"""Append-only, scoped qualification evidence; never an adoption or use receipt."""

import hashlib
import json
from pathlib import Path
import re
import zipfile

from .risk_policy import evaluate_risk_policy


def initialize_qualification_schema(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS implementation_qualifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, repository_id INTEGER NOT NULL,
        gap_id TEXT NOT NULL, scope TEXT NOT NULL, source_pin TEXT NOT NULL,
        review_json TEXT NOT NULL, evidence_digest TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')


def latest_qualification(connection, repository_id, gap_id=None):
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='implementation_qualifications'").fetchone():
        return None
    where, args = 'repository_id=?', [repository_id]
    if gap_id is not None:
        where += ' AND gap_id=?'
        args.append(gap_id)
    row = connection.execute('SELECT id,review_json FROM implementation_qualifications WHERE ' +
                             where + ' ORDER BY id DESC LIMIT 1', args).fetchone()
    return {**json.loads(row[1]), 'record_id': row[0]} if row else None


def record_qualification(root, db, repository_id, review):
    """Record bounded source inspection. Review evidence cannot grant AVAILABLE/USED."""
    from .protected_roots import check_writable
    root = Path(root).resolve()
    check_writable(root)
    check_writable(db.path, root)
    repository = db.get_repository(repository_id)
    if not repository or not re.fullmatch(r'[0-9a-f]{40}', review.get('source_pin', '')):
        raise ValueError('KNOWN_REPOSITORY_AND_FIXED_SOURCE_REQUIRED')
    if (review.get('qualification_state') not in {'QUALIFIED', 'LIMITED', 'REJECTED'}
            or not isinstance(review.get('scope'), str) or not 1 <= len(review['scope']) <= 500
            or not isinstance(review.get('findings'), list) or not review['findings']
            or any(not isinstance(x, str) or not x.strip() or len(x) > 2000 for x in review['findings'])):
        raise ValueError('SCOPED_QUALIFICATION_RESULT_REQUIRED')
    files = review.get('evidence_files', [])
    if not isinstance(files, list) or not 1 <= len(files) <= 30:
        raise ValueError('BOUNDED_LOCAL_EVIDENCE_REQUIRED')
    for item in files:
        relative = Path(item['path'])
        path = root / relative
        if (relative.is_absolute() or '..' in relative.parts or path.resolve() != path.absolute()
                or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024):
            raise ValueError('QUALIFICATION_EVIDENCE_PATH_REJECTED')
        check_writable(path, root)
        if hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('QUALIFICATION_EVIDENCE_INTEGRITY_FAILURE')
    provenance = review.get('source_provenance', {})
    expected_url = 'https://codeload.github.com/' + repository.canonical_owner_repo + '/zip/' + review['source_pin']
    if (provenance.get('url') != expected_url or provenance.get('repository') != repository.canonical_owner_repo
            or not any(x['path'] == provenance.get('archive_path') and
                       x['sha256'] == provenance.get('archive_sha256') for x in files)):
        raise ValueError('FIXED_SOURCE_PROVENANCE_REQUIRED')
    archive_path = root / provenance['archive_path']
    prefix = repository.canonical_owner_repo.split('/')[1] + '-' + review['source_pin']
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()
            if not members or any(x.filename.split('/')[0] != prefix for x in members):
                raise ValueError('SOURCE_REVISION_ARCHIVE_IDENTITY_MISMATCH')
    except zipfile.BadZipFile as error:
        raise ValueError('SOURCE_ARCHIVE_PROVENANCE_INVALID') from error
    from .source_archive_review import inspect_source_archive
    archive_inspection = inspect_source_archive(archive_path.read_bytes())
    # Metadata representation is not an exemption from the existing executable
    # source materializer, which rejects all archive symlinks before any write.
    if review['qualification_state'] == 'QUALIFIED' and archive_inspection['symlinks']:
        raise ValueError('EXECUTABLE_SOURCE_SYMLINK_REJECTED')
    with db._connect() as connection:
        gap = connection.execute('SELECT gap_id FROM capability_gaps WHERE gap_id=?', (review.get('gap_id'),)).fetchone()
        reviewed = connection.execute('SELECT 1 FROM gap_candidate_assessments WHERE gap_id=? AND repository_id=?',
                                      (review.get('gap_id'), repository_id)).fetchone()
        if not gap or not reviewed:
            raise ValueError('FORMALLY_REVIEWED_GAP_CANDIDATE_REQUIRED')
        history_id = connection.execute('SELECT MAX(chancellor_history_id) FROM gap_candidate_assessments WHERE gap_id=? AND repository_id=?',
                                        (review['gap_id'], repository_id)).fetchone()[0]
        from .policy_facts import implementation_facts
        facts = implementation_facts(connection, repository_id)
    evidence = dict(review.get('risk_evidence', {}))
    contract = dict(review['contract'])
    if facts['sensitive']:
        evidence['sensitive_behavior'] = True
    if facts.get('credential_requirements'):
        contract['credential_requirements'] = facts['credential_requirements']
    if facts.get('service_persistence') == 'PERSISTENT':
        contract['execution_mode'] = 'PERSISTENT_SERVICE'
    risk = evaluate_risk_policy(contract, evidence, review.get('controls', {}))
    if review['qualification_state'] == 'QUALIFIED' and (
            review.get('license_result') != 'VERIFIED' or review.get('dependency_result') != 'VERIFIED'
            or review.get('source_review_result') != 'PASS' or risk['risk_tier_is_lower_bound']
            or evidence.get('source_reviewed') is not True
            or (contract.get('dependency_mode') != 'NONE' and evidence.get('lock_verified') is not True)):
        raise ValueError('COMPLETE_SOURCE_LICENSE_DEPENDENCY_REVIEW_REQUIRED')
    result = {**review, 'source_archive_inspection': archive_inspection,
              'repository_id': repository_id, 'review_history_id': history_id, 'risk_policy': risk,
              'human_gate': risk['risk_tier'] >= 3 or facts['human_gate'],
              'auto_validation_eligible': review['qualification_state'] == 'QUALIFIED'
                  and risk['auto_validation_eligible'] and not facts['human_gate'],
              'adoption_effect': 'NONE', 'usage_effect': 'NONE'}
    payload = json.dumps(result, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with db._connect() as connection:
        initialize_qualification_schema(connection)
        connection.execute('''INSERT OR IGNORE INTO implementation_qualifications
            (repository_id,gap_id,scope,source_pin,review_json,evidence_digest) VALUES (?,?,?,?,?,?)''',
            (repository_id, review['gap_id'], review['scope'], review['source_pin'], payload, digest))
        row = connection.execute('SELECT id FROM implementation_qualifications WHERE evidence_digest=?', (digest,)).fetchone()
    return {**result, 'record_id': row[0]}


def gap_review_context(connection, repository_id):
    """Identify review-only side effects without removing independent activation authority."""
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'gap_candidate_assessments', 'capability_gaps', 'chancellor_decision_history'} <= tables:
        return {}
    latest = connection.execute('SELECT MAX(id) FROM chancellor_decision_history WHERE github_repository_id=?',
                                (repository_id,)).fetchone()[0]
    row = connection.execute('''SELECT a.gap_id,a.assessment_json,g.selected_repository_id,g.status
        FROM gap_candidate_assessments a JOIN capability_gaps g USING(gap_id)
        WHERE a.repository_id=? AND a.chancellor_history_id=? ORDER BY a.reviewed_at DESC LIMIT 1''',
        (repository_id, latest)).fetchone()
    if not row:
        return {}
    from .policy_facts import implementation_facts
    independent = implementation_facts(connection, repository_id)['human_gate']
    if 'risk_assessments' in tables and 'capability_implementations' in tables:
        risks = connection.execute('''SELECT r.assessment_json FROM risk_assessments r
            JOIN capability_implementations i USING(implementation_id)
            JOIN capability_sources s USING(source_id) WHERE s.github_repository_id=?''', (repository_id,)).fetchall()
        independent |= any(json.loads(r[0]).get('assessment_basis') == 'EXPLICIT_REVIEW'
                           and json.loads(r[0]).get('risk_tier', 0) >= 3 for r in risks)
    if 'user_feedback' in tables:
        feedback = connection.execute('SELECT label FROM user_feedback WHERE github_repository_id=? ORDER BY id DESC LIMIT 1',
                                      (repository_id,)).fetchone()
        independent |= bool(feedback and feedback[0] == 'APPROVE_FOR_REVIEW')
    if 'activation_queue' in tables:
        independent |= bool(connection.execute('''SELECT 1 FROM activation_queue WHERE repository_id=? AND
            (attempt_count>0 OR status IN ('PENDING','PROCESSING','RETRYABLE','BLOCKED_HUMAN')) LIMIT 1''',
            (repository_id,)).fetchone())
    prior = connection.execute('''SELECT h.decision_json FROM chancellor_decision_history h
        WHERE h.github_repository_id=? AND h.id<? AND NOT EXISTS
        (SELECT 1 FROM gap_candidate_assessments a WHERE a.chancellor_history_id=h.id)''',
        (repository_id, latest)).fetchall()
    independent |= any(json.loads(r[0]).get('ACTION') == 'USER_REVIEW_RECOMMENDED' for r in prior)
    qualification = latest_qualification(connection, repository_id, row[0])
    if qualification and qualification['review_history_id'] != latest:
        qualification = None  # A new formal review requires requalification, never a stale override.
    from .capability_trial import latest_trial
    trial = latest_trial(connection, repository_id, row[0])
    if trial and trial['review_history_id'] != latest:
        trial = None
    if trial:
        # Public card observations need identity/outcome, not the full experiment payload.
        trial = {key: trial[key] for key in ('record_id', 'status', 'outcome', 'source_pin',
            'review_history_id', 'receipt_path', 'receipt_sha256', 'adoption_effect', 'usage_effect',
            'value_reason', 'paired_evaluation') if key in trial}
    return {'gap_id': row[0], 'selected': row[2] == repository_id, 'gap_state': row[3],
            'review_only': not independent,
            'model_review_risk': json.loads(row[1]).get('risk_tier'),
            'qualification': qualification, 'trial_observation': trial}
