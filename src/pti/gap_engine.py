"""Evidence-backed needs, separate from repositories, risk and activation state."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from .models import utc_now

STATUSES = {'OBSERVED', 'CONFIRMED', 'SEARCHING', 'CANDIDATES_FOUND',
            'SOLUTION_REQUIRES_APPROVAL', 'SOLUTION_AVAILABLE', 'FILLED', 'DEFERRED'}
COVERAGES = {'EXACT_COVERAGE', 'PARTIAL_COVERAGE', 'WORKAROUND', 'NO_COVERAGE'}
FIT = {'DIRECT', 'PARTIAL', 'ADJACENT', 'NO_FIT'}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _hash(value):
    return hashlib.sha256(_json(value).encode('utf-8')).hexdigest()


def initialize_gap_schema(connection):
    # Additive only; no reseeding or modifications to existing personal history.
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS capability_gaps (
            gap_id TEXT PRIMARY KEY, desired_capability TEXT NOT NULL,
            gap_kind TEXT NOT NULL CHECK(gap_kind IN ('WORKFLOW','PLATFORM')),
            consumer TEXT NOT NULL, details_json TEXT NOT NULL,
            coverage TEXT NOT NULL CHECK(coverage IN ('EXACT_COVERAGE','PARTIAL_COVERAGE','WORKAROUND','NO_COVERAGE')),
            status TEXT NOT NULL CHECK(status IN ('OBSERVED','CONFIRMED','SEARCHING','CANDIDATES_FOUND',
                'SOLUTION_REQUIRES_APPROVAL','SOLUTION_AVAILABLE','FILLED','DEFERRED')),
            selected_repository_id INTEGER, closure_invocation_id INTEGER,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gap_evidence (
            gap_id TEXT NOT NULL, evidence_ref TEXT NOT NULL, evidence_kind TEXT NOT NULL,
            summary TEXT NOT NULL, snapshot_json TEXT NOT NULL, evidence_hash TEXT NOT NULL,
            observed_at TEXT NOT NULL, PRIMARY KEY(gap_id,evidence_ref,evidence_hash)
        );
        CREATE TABLE IF NOT EXISTS gap_requests (
            request_id TEXT PRIMARY KEY, request_json TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gap_candidate_assessments (
            gap_id TEXT NOT NULL, repository_id INTEGER NOT NULL, chancellor_history_id INTEGER NOT NULL,
            assessment_json TEXT NOT NULL, reviewed_at TEXT NOT NULL,
            PRIMARY KEY(gap_id,repository_id,chancellor_history_id)
        );
        CREATE TABLE IF NOT EXISTS gap_review_outputs (
            packet_name TEXT PRIMARY KEY, gap_id TEXT NOT NULL, repository_id INTEGER NOT NULL,
            assessment_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gap_selections (
            id INTEGER PRIMARY KEY AUTOINCREMENT, gap_id TEXT NOT NULL, repository_id INTEGER NOT NULL,
            rationale TEXT NOT NULL, review_set_hash TEXT NOT NULL, selected_at TEXT NOT NULL,
            UNIQUE(gap_id,repository_id,review_set_hash)
        );
    """)


def _rows(connection, table, query, parameters=()):
    if not connection.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
        return []
    return [dict(row) for row in connection.execute(query, parameters)]


def load_consumer_bindings(root):
    from .protected_roots import check_target
    root = Path(root).resolve()
    path = check_target(root, root / 'config/capability_consumers.json')
    if not path.is_relative_to(root) or path != root / 'config/capability_consumers.json':
        raise ValueError('CONSUMER_CONFIG_OUTSIDE_ROOT')
    return json.loads(path.read_text(encoding='utf-8')).get('bindings', []) if path.is_file() else []


def gap_projection(root, db_path=None):
    """Dashboard/API read path: never initializes or mutates a database."""
    path = Path(db_path or Path(root) / 'state/intelligence.db')
    from .protected_roots import check_target
    path = check_target(root, path)
    if not path.is_file():
        return {'profile': {'capabilities': [], 'methods': [], 'available': 0, 'used': 0}, 'gaps': []}
    connection = sqlite3.connect(f'file:{path.as_posix()}?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    try:
        profile = personal_capability_profile(connection, load_consumer_bindings(root))
        rows = _rows(connection, 'capability_gaps', 'SELECT * FROM capability_gaps ORDER BY gap_kind,gap_id')
        return {'profile': profile, 'gaps': [GapStore._project(connection, row) for row in rows]}
    finally:
        connection.close()


def personal_capability_profile(connection, bindings=()):
    """Owned tools and verified methods; source review alone confers neither."""
    capabilities = _rows(connection, 'capabilities', 'SELECT * FROM capabilities ORDER BY capability_id')
    states = _rows(connection, 'personal_states', "SELECT * FROM personal_states WHERE state IN ('AVAILABLE','USED')")
    mappings = _rows(connection, 'implementation_capabilities', 'SELECT * FROM implementation_capabilities')
    implementations = _rows(connection, 'capability_implementations', 'SELECT * FROM capability_implementations')
    sources = {r['source_id']: r for r in _rows(connection, 'capability_sources', 'SELECT * FROM capability_sources')}
    activations = {r['github_repository_id']: r for r in _rows(connection, 'activation_records', 'SELECT * FROM activation_records')}
    invocations = _rows(connection, 'capability_invocations', 'SELECT * FROM capability_invocations ORDER BY id DESC')
    readiness = {r['implementation_id']: r for r in _rows(connection, 'activation_readiness', 'SELECT * FROM activation_readiness')}
    result = []
    for capability in capabilities:
        owned = [s for s in states if s['subject_type'] == 'CAPABILITY' and s['subject_id'] == capability['capability_id']]
        if not owned:
            continue
        tools = []
        linked = [m for m in mappings if m['capability_id'] == capability['capability_id']]
        for mapping in linked:
            if 'UNVERIFIED_CAPABILITY_HYPOTHESIS' in mapping['evidence_ref']:
                continue
            implementation = next((i for i in implementations if i['implementation_id'] == mapping['implementation_id']), None)
            if not implementation:
                continue
            own_tool = [s for s in states if s['subject_type'] == 'IMPLEMENTATION' and s['subject_id'] == implementation['implementation_id']]
            source = sources.get(implementation['source_id'], {})
            activation = activations.get(source.get('github_repository_id'), {})
            if (not own_tool or activation.get('activation_state') not in {'TRIAL_ENABLED', 'USED'}
                    or activation.get('isolated_test_status') != 'PASS' or activation.get('rollback_status') != 'READY'):
                continue
            contracts = [b for b in bindings if b.get('implementation_id') == implementation['implementation_id']
                         and b.get('capability_id') == capability['capability_id']]
            scoped=None
            pointer=Path(connection.execute('PRAGMA database_list').fetchone()[2]).parent.parent/'managed_capabilities'/f"repo-{source.get('github_repository_id')}"/'active.json'
            from .protected_roots import check_target
            try:
                project=pointer.parents[2]
                if check_target(project,pointer)==pointer.absolute() and pointer.is_file() and pointer.stat().st_size<=20000:
                    active=json.loads(pointer.read_text(encoding='utf-8'))
                    jobs=_rows(connection,'activation_queue','SELECT contract_json FROM activation_queue WHERE id=? AND status=?',
                               (active['activation_job_id'],'SUCCEEDED'))
                    contract=json.loads(jobs[0]['contract_json']) if jobs else {}
                    if (contract.get('adapter')=='DOCKER_BOUNDED_SCOPED'
                            and contract.get('implementation_id')==implementation['implementation_id']
                            and active.get('sha')==activation.get('pinned_version')
                            and contract.get('execution',{}).get('source_pin')==active.get('sha')):
                        scoped=contract['scope']
            except (OSError,ValueError,KeyError,TypeError):
                scoped=None
            if scoped and not contracts:
                # A retained verified scope already is an operational contract.
                # Autonomous adoption must not require editing product config.
                contracts=[{**scoped,'implementation_id':implementation['implementation_id'],
                    'consumer':'PROJECT_WORKFLOW','adapter_type':'BOUNDED_SCOPED',
                    'invoke_entrypoint':'pti.capability_invocation.invoke_scoped',
                    'when_not_to_use':'Private/credentialled or untested paths; model-native sufficient.',
                    'usage_evidence_policy':'Separate real downstream consumption required.'}]
            uses = [v for v in invocations if v['implementation_id'] == implementation['implementation_id']]
            tools.append({'implementation_id': implementation['implementation_id'], 'source': source,
                          'personal_states': sorted({s['state'] for s in own_tool}),
                          'consumer': sorted({b['consumer'] for b in contracts} | {v['consumer'] for v in uses}),
                          'task_scope': contracts or ([{'task_type': activation['real_use_task_type']}]
                                                     if activation.get('real_use_task_type') else []),
                          'verified_scope':scoped,
                          'limitations': [activation.get('notes', ''), readiness.get(implementation['implementation_id'], {}).get('blocker', '')],
                          'evidence': [s['evidence_ref'] for s in own_tool] + [mapping['evidence_ref']],
                          'usage_evidence': [{'id': v['id'], 'consumer': v['consumer'], 'success': v['success'],
                                             'material_use': v['material_use'], 'task_run_id': v['task_run_id']} for v in uses]})
        # A capability-only platform qualification has no third-party implementation.
        # A stale tool-level capability state must not masquerade as a platform.
        if linked and not tools:
            continue
        result.append({**capability, 'personal_states': sorted({s['state'] for s in owned}),
                       'implementations': tools, 'kind': 'IMPLEMENTED' if tools else 'PLATFORM',
                       'evidence': [s['evidence_ref'] for s in owned]})
    method_evidence = _rows(connection, 'method_evidence',
                            'SELECT * FROM method_evidence WHERE qualifies=1 ORDER BY id')
    methods = []
    for method in _rows(connection, 'methods', 'SELECT * FROM methods ORDER BY method_id'):
        evidence = [e for e in method_evidence if e['method_id'] == method['method_id']]
        if {'WORKFLOW_MECHANISM', 'VERIFIED_USE'}.issubset({e['evidence_type'] for e in evidence}):
            methods.append({**method, 'adoption_state': 'ADOPTED', 'evidence': evidence})
    return {'capabilities': result, 'methods': methods, 'available': len(result),
            'used': sum('USED' in c['personal_states'] for c in result),
            'basis': 'qualified personal state, activation facts and actual consumer contracts; not reviewed repositories'}


def capability_coverage(profile, desired_capability, consumer, inputs=(), outputs=(), workaround=''):
    matches = [c for c in profile['capabilities'] if c['capability_id'] == desired_capability]
    for capability in matches:
        if capability['kind'] == 'PLATFORM' and not inputs and not outputs:
            return 'EXACT_COVERAGE'
        for tool in capability['implementations']:
            for scope in tool['task_scope']:
                if (scope.get('consumer') == consumer and set(inputs) <= set(scope.get('accepted_inputs', []))
                        and set(outputs) <= set(scope.get('structured_outputs', []))):
                    return 'EXACT_COVERAGE'
    if matches:
        return 'PARTIAL_COVERAGE'
    return 'WORKAROUND' if workaround else 'NO_COVERAGE'


def validate_gap_details(details):
    fields = {'desired_inputs', 'desired_outputs', 'required_delta', 'must_have', 'nice_to_have',
              'current_workaround', 'impact', 'discovery_risk_ceiling', 'auto_activation_ceiling'}
    if not isinstance(details, dict) or set(details) != fields:
        raise ValueError('INVALID_GAP_SCHEMA')
    for key in ('desired_inputs', 'desired_outputs', 'must_have', 'nice_to_have'):
        if (not isinstance(details[key], list) or len(details[key]) > 12
                or any(not isinstance(v, str) or not v.strip() or len(v) > 500 for v in details[key])):
            raise ValueError('INVALID_GAP_REQUIREMENTS')
    if not details['must_have']:
        raise ValueError('GAP_MUST_HAVE_REQUIRED')
    for key in ('required_delta', 'current_workaround', 'impact'):
        if not isinstance(details[key], str) or not details[key].strip() or len(details[key]) > 2000:
            raise ValueError('REAL_BASELINE_AND_IMPACT_REQUIRED')
    for key in ('discovery_risk_ceiling', 'auto_activation_ceiling'):
        if type(details[key]) is not int or not 0 <= details[key] <= 4:
            raise ValueError('INVALID_RISK_CEILING')
    if details['auto_activation_ceiling'] > 2:
        raise ValueError('EXISTING_AUTO_ACTIVATION_CEILING_EXCEEDED')
    return details


class GapStore:
    def __init__(self, db, bindings=None):
        self.db = db
        self.bindings = load_consumer_bindings(db.path.parent.parent) if bindings is None else bindings

    def profile(self):
        with self.db._connect() as connection:
            return personal_capability_profile(connection, self.bindings)

    def register_request(self, request_id, request):
        """Explicit local intake, never generated from external README or model guesses."""
        if (not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 200
                or not isinstance(request, dict) or set(request) != {'desired_capability', 'consumer', 'gap_kind', 'quote', 'details'}
                or request.get('gap_kind') not in {'WORKFLOW', 'PLATFORM'}):
            raise ValueError('INVALID_EXPLICIT_REQUEST')
        for key in ('quote', 'consumer', 'desired_capability'):
            if not isinstance(request[key], str) or not request[key].strip() or len(request[key]) > 4000:
                raise ValueError('EXPLICIT_REQUEST_REQUIRED')
        validate_gap_details(request['details'])
        with self.db._connect() as connection:
            old = connection.execute('SELECT request_json FROM gap_requests WHERE request_id=?', (request_id,)).fetchone()
            if old and old[0] != _json(request):
                raise ValueError('REQUEST_IDENTITY_CONFLICT')
            connection.execute('INSERT OR IGNORE INTO gap_requests VALUES (?,?,?)', (request_id, _json(request), utc_now()))

    @staticmethod
    def resolve_evidence(connection, evidence_ref):
        if not isinstance(evidence_ref, str) or ':' not in evidence_ref:
            raise ValueError('EVIDENCE_REFERENCE_REQUIRED')
        kind, identity = evidence_ref.split(':', 1)
        tables = {'canonical': ('canonical_candidates', 'github_repository_id'),
                  'chancellor': ('chancellor_decision_history', 'id'),
                  'invocation': ('capability_invocations', 'id'),
                  'readiness': ('activation_readiness', 'implementation_id'),
                  'request': ('gap_requests', 'request_id')}
        if kind not in tables or not identity:
            raise ValueError('UNSUPPORTED_GAP_EVIDENCE')
        table, key = tables[kind]
        rows = _rows(connection, table, f'SELECT * FROM {table} WHERE {key}=?', (identity,))
        if not rows:
            raise ValueError('GAP_EVIDENCE_NOT_FOUND')
        value = rows[0]
        if kind == 'canonical':
            evaluation = json.loads(value['evaluation_json'])
            intent = evaluation.get('discovery_intent', {})
            if not intent.get('target_capability') or not intent.get('desired_delta'):
                raise ValueError('NO_PRIOR_DISCOVERY_NEED')
            value = {'repository_id': value['github_repository_id'], 'scan_run_id': value['scan_run_id'], 'intent': intent}
        elif kind == 'invocation':
            if value['success']:
                raise ValueError('SUCCESS_IS_NOT_FAILURE_EVIDENCE')
        elif kind == 'request':
            value = json.loads(value['request_json'])
        elif kind == 'readiness' and not value['category'].startswith(('NEEDS_', 'REQUIRES_')):
            raise ValueError('APPROVAL_OR_VALUE_DECISION_IS_NOT_PLATFORM_GAP')
        return kind, value

    def observe(self, desired_capability, consumer, gap_kind, details, evidence_refs):
        validate_gap_details(details)
        if (gap_kind not in {'WORKFLOW', 'PLATFORM'} or not isinstance(desired_capability, str)
                or not desired_capability.strip() or not isinstance(consumer, str) or not consumer.strip()
                or not isinstance(evidence_refs, list) or not 1 <= len(evidence_refs) <= 30):
            raise ValueError('GAP_IDENTITY_AND_EVIDENCE_REQUIRED')
        gap_id = 'gap:' + _hash([desired_capability, consumer, gap_kind, details['required_delta']])[:20]
        with self.db._connect() as connection:
            resolved = [(ref, *self.resolve_evidence(connection, ref)) for ref in sorted(set(evidence_refs))]
            # Evidence must actually describe this capability and workflow; existence alone is insufficient.
            for ref, kind, snapshot in resolved:
                if kind == 'canonical' and (snapshot['intent']['target_capability'] != desired_capability
                        or snapshot['intent']['desired_delta'] != details['required_delta']):
                    raise ValueError('GAP_EVIDENCE_TARGET_MISMATCH')
                if kind == 'invocation' and (snapshot['capability_id'] != desired_capability or snapshot['consumer'] != consumer):
                    raise ValueError('GAP_EVIDENCE_WORKFLOW_MISMATCH')
                if kind == 'request' and (snapshot['desired_capability'] != desired_capability
                        or snapshot['consumer'] != consumer or snapshot['details'] != details or snapshot['gap_kind'] != gap_kind):
                    raise ValueError('GAP_REQUEST_MISMATCH')
                if kind == 'readiness' and (gap_kind != 'PLATFORM' or desired_capability != snapshot['category']):
                    raise ValueError('PLATFORM_EVIDENCE_IS_NOT_WORKFLOW_NEED')
                if kind == 'chancellor':
                    candidate = connection.execute('SELECT evaluation_json FROM canonical_candidates WHERE github_repository_id=?',
                                                   (snapshot['github_repository_id'],)).fetchone()
                    intent = json.loads(candidate[0]).get('discovery_intent', {}) if candidate else {}
                    if intent.get('target_capability') != desired_capability or intent.get('desired_delta') != details['required_delta']:
                        raise ValueError('CHANCELLOR_EVIDENCE_TARGET_MISMATCH')
            coverage = capability_coverage(personal_capability_profile(connection, self.bindings), desired_capability,
                                           consumer, details['desired_inputs'], details['desired_outputs'], details['current_workaround'])
            now = utc_now()
            old = connection.execute('SELECT details_json FROM capability_gaps WHERE gap_id=?', (gap_id,)).fetchone()
            if old and old[0] != _json(details):
                old_details = json.loads(old[0])
                if any(old_details[k] != details[k] for k in details if k != 'impact'):
                    raise ValueError('GAP_DETAILS_CONFLICT_CREATE_NEW_REQUIREMENT')
                connection.execute('UPDATE capability_gaps SET details_json=?,updated_at=? WHERE gap_id=?', (_json(details), now, gap_id))
            connection.execute('''INSERT OR IGNORE INTO capability_gaps
                (gap_id,desired_capability,gap_kind,consumer,details_json,coverage,status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,'OBSERVED',?,?)''', (gap_id, desired_capability, gap_kind, consumer, _json(details), coverage, now, now))
            for ref, kind, snapshot in resolved:
                summary = (snapshot['intent']['desired_delta'] if kind == 'canonical' else snapshot['quote'] if kind == 'request'
                           else snapshot.get('failure_code') or snapshot.get('blocker') or json.loads(snapshot.get('decision_json', '{}')).get('CAPABILITY_DELTA', ''))
                connection.execute('INSERT OR IGNORE INTO gap_evidence VALUES (?,?,?,?,?,?,?)',
                                   (gap_id, ref, kind, summary, _json(snapshot), _hash(snapshot), now))
        return self.get(gap_id)

    def get(self, gap_id):
        with self.db._connect() as connection:
            row = connection.execute('SELECT * FROM capability_gaps WHERE gap_id=?', (gap_id,)).fetchone()
            if not row:
                raise ValueError('GAP_NOT_FOUND')
            return self._project(connection, row)

    @staticmethod
    def _project(connection, row):
        gap = dict(row)
        gap['details'] = json.loads(gap.pop('details_json'))
        gap['evidence'] = [dict(e) for e in connection.execute('SELECT evidence_ref,evidence_kind,summary,evidence_hash,observed_at FROM gap_evidence WHERE gap_id=? ORDER BY evidence_ref', (gap['gap_id'],))]
        gap['candidates'] = [dict(r) | {'assessment': json.loads(r['assessment_json'])} for r in connection.execute('SELECT * FROM gap_candidate_assessments WHERE gap_id=? ORDER BY reviewed_at,repository_id', (gap['gap_id'],))]
        for candidate in gap['candidates']:
            candidate.pop('assessment_json')
        return gap

    def list(self):
        with self.db._connect() as connection:
            return [self._project(connection, row) for row in connection.execute('SELECT * FROM capability_gaps ORDER BY gap_kind,gap_id')]

    def confirm(self, gap_id):
        gap = self.get(gap_id)
        if gap['status'] not in {'OBSERVED', 'CONFIRMED'}:
            # Original need snapshots remain valid after canonical candidates are re-reviewed.
            # Searching/selected/filled gaps must not be reset by another detector run.
            return gap
        with self.db._connect() as connection:
            evidence = [dict(r) for r in connection.execute('SELECT * FROM gap_evidence WHERE gap_id=?', (gap_id,))]
            if not evidence:
                raise ValueError('GAP_CONFIRMATION_REQUIRES_EVIDENCE')
            for e in evidence:
                # Validate immutable saved need and current identity; mutable failure/readiness changes require re-observation.
                kind, current = self.resolve_evidence(connection, e['evidence_ref'])
                if kind in {'request', 'invocation', 'readiness'} and _hash(current) != e['evidence_hash']:
                    raise ValueError('GAP_EVIDENCE_CHANGED_REOBSERVE')
            independent_failures = {json.loads(e['snapshot_json'])['task_run_id'] for e in evidence if e['evidence_kind'] == 'invocation'}
            prior_needs = {json.loads(e['snapshot_json']).get('scan_run_id') for e in evidence if e['evidence_kind'] == 'canonical'} - {None, ''}
            explicit = any(e['evidence_kind'] == 'request' for e in evidence)
            supported = explicit or len(independent_failures) >= 2 or len(prior_needs) >= 2
            if gap['gap_kind'] == 'PLATFORM' and not explicit:
                supported = False  # blockers are observations, not user priorities
            coverage = capability_coverage(personal_capability_profile(connection, self.bindings), gap['desired_capability'],
                                           gap['consumer'], gap['details']['desired_inputs'], gap['details']['desired_outputs'], gap['details']['current_workaround'])
            if not supported or coverage == 'EXACT_COVERAGE':
                raise ValueError('GAP_NOT_CONFIRMED_OR_ALREADY_COVERED')
            connection.execute("UPDATE capability_gaps SET status='CONFIRMED',coverage=?,updated_at=? WHERE gap_id=? AND status='OBSERVED'", (coverage, utc_now(), gap_id))
        return self.get(gap_id)

    def discovery_intent(self, gap_id):
        gap = self.get(gap_id)
        if gap['status'] in {'OBSERVED', 'DEFERRED', 'FILLED'}:
            raise ValueError('CONFIRMED_OPEN_GAP_REQUIRED')
        d = gap['details']
        return {'gap_id': gap_id, 'target_capability': gap['desired_capability'], 'consumer': gap['consumer'],
                'desired_delta': d['required_delta'], 'required_delta': d['required_delta'],
                'desired_inputs': d['desired_inputs'], 'desired_outputs': d['desired_outputs'],
                'must_have': d['must_have'], 'nice_to_have': d['nice_to_have'],
                'discovery_risk_ceiling': d['discovery_risk_ceiling'], 'auto_activation_ceiling': d['auto_activation_ceiling'],
                'candidate_form': 'ANY', 'execution_constraints': ['Protected roots unavailable; no credentials or sensitive host access without Human Gate',
                    'Risk is reviewed separately from value; T3/T4 discovery is permitted; existing execution controls remain mandatory'],
                'baseline': {'workaround': d['current_workaround'], 'coverage': gap['coverage']},
                'evidence_refs': sorted({e['evidence_ref'] for e in gap['evidence']})}

    def mark_searching(self, gap_id):
        self.discovery_intent(gap_id)
        with self.db._connect() as connection:
            connection.execute("UPDATE capability_gaps SET status='SEARCHING',updated_at=? WHERE gap_id=? AND status IN ('CONFIRMED','SEARCHING','CANDIDATES_FOUND')", (utc_now(), gap_id))

    def record_review(self, gap_id, repository_id, history_id, assessment):
        gap = self.get(gap_id)
        validate_gap_assessment(assessment, gap['details']['must_have'])
        with self.db._connect() as connection:
            history = connection.execute('SELECT * FROM chancellor_decision_history WHERE id=? AND github_repository_id=?', (history_id, repository_id)).fetchone()
            canonical = connection.execute('SELECT evaluation_json FROM canonical_candidates WHERE github_repository_id=?', (repository_id,)).fetchone()
            if not history or not canonical or json.loads(canonical[0]).get('discovery_intent', {}).get('gap_id') != gap_id:
                raise ValueError('FORMAL_GAP_REVIEW_IDENTITY_REQUIRED')
            from .chancellor_contract import validate_decision
            decision = json.loads(history['decision_json'])
            if not validate_decision(decision).valid:
                raise ValueError('VALID_FORMAL_DECISION_REQUIRED')
            assessment = dict(assessment)
            assessment['formal_action'] = decision['ACTION']
            risk_rows = _rows(connection, 'risk_assessments', 'SELECT assessment_json FROM risk_assessments WHERE implementation_id=?',
                              ('impl:' + self.db.get_repository(repository_id).canonical_owner_repo,))
            risk = json.loads(risk_rows[0]['assessment_json']) if risk_rows else {}
            assessment['risk_tier'] = max(assessment['risk_tier'], risk.get('risk_tier', 0))
            assessment['required_controls'] = sorted(set(assessment['required_controls']) | set(risk.get('required_controls', [])))
            assessment['human_gate'] = assessment['risk_tier'] >= 3 or decision['ACTION'] == 'USER_REVIEW_RECOMMENDED' or bool(risk.get('human_approval_required'))
            # Model-only review never authorizes execution. Existing plan and worker remain authoritative.
            assessment['auto_validation'] = 'REQUIRES_EXISTING_PLAN_AND_WORKER' if not assessment['human_gate'] and assessment['risk_tier'] <= gap['details']['auto_activation_ceiling'] else 'HUMAN_GATE'
            assessment['baseline'] = {'workaround': gap['details']['current_workaround'], 'coverage': gap['coverage']}
            connection.execute('INSERT OR IGNORE INTO gap_candidate_assessments VALUES (?,?,?,?,?)', (gap_id, repository_id, history_id, _json(assessment), utc_now()))
            connection.execute("UPDATE capability_gaps SET status='CANDIDATES_FOUND',updated_at=? WHERE gap_id=? AND status IN ('CONFIRMED','SEARCHING')", (utc_now(), gap_id))
        return self.get(gap_id)

    def select_best(self, gap_id, repository_id=None, rationale=None):
        gap = self.get(gap_id)
        # Most recent review for each repository; rejected candidates never close a gap.
        latest = {}
        for row in gap['candidates']:
            if row['repository_id'] not in latest or row['chancellor_history_id'] > latest[row['repository_id']]['chancellor_history_id']:
                latest[row['repository_id']] = row
        from .solution_qualification import latest_qualification
        with self.db._connect() as connection:
            qualifications = {key: latest_qualification(connection, key, gap_id) for key in latest}
        rejected = {key for key, q in qualifications.items() if q and q['qualification_state'] in {'REJECTED', 'LIMITED'}
                    and q['review_history_id'] == latest[key]['chancellor_history_id']}
        candidates = [r for r in latest.values() if r['assessment']['fit'] in {'DIRECT', 'PARTIAL'}
                      and r['assessment']['value'] == 'SIGNIFICANT'
                      and r['repository_id'] not in rejected
                      and r['assessment']['formal_action'] not in {'IGNORE', 'ARCHIVE', 'REFERENCE_ONLY'}]
        # Lexicographic evidence categories, not a pseudo-precise weighted score; risk is not a value penalty.
        candidates.sort(key=lambda r: (r['assessment']['fit'] != 'DIRECT',
                        -len(r['assessment']['must_have_coverage']), r['repository_id']))
        review_set_hash = _hash(list(latest.values()) + ([qualifications] if any(qualifications.values()) else []))
        if repository_id is None:
            with self.db._connect() as connection:
                previous = connection.execute('SELECT repository_id,rationale FROM gap_selections WHERE gap_id=? AND review_set_hash=? ORDER BY id DESC LIMIT 1',
                                              (gap_id, review_set_hash)).fetchone()
            if previous and any(r['repository_id'] == previous[0] for r in candidates):
                repository_id, rationale = previous
        best = candidates[0] if candidates else None
        if repository_id is not None:
            best = next((r for r in candidates if r['repository_id'] == repository_id), None)
            if not best or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 6000:
                raise ValueError('ELIGIBLE_CANDIDATE_AND_COMPARATIVE_RATIONALE_REQUIRED')
        elif len(candidates) > 1:
            a, b = candidates[:2]
            if (a['assessment']['fit'] == b['assessment']['fit'] and
                    len(a['assessment']['must_have_coverage']) == len(b['assessment']['must_have_coverage'])):
                raise ValueError('GAP_VALUE_TIE_REQUIRES_COMPARISON')
        if best:
            state = 'SOLUTION_REQUIRES_APPROVAL' if best['assessment']['human_gate'] else 'CANDIDATES_FOUND'
            with self.db._connect() as connection:
                if gap['selected_repository_id'] != best['repository_id'] or gap['status'] not in {state, 'SOLUTION_AVAILABLE'}:
                    connection.execute('UPDATE capability_gaps SET selected_repository_id=?,status=?,updated_at=? WHERE gap_id=? AND status NOT IN (\'FILLED\',\'DEFERRED\')',
                                       (best['repository_id'], state, utc_now(), gap_id))
                connection.execute('INSERT OR IGNORE INTO gap_selections(gap_id,repository_id,rationale,review_set_hash,selected_at) VALUES (?,?,?,?,?)',
                    (gap_id, best['repository_id'], rationale or 'Unique strongest fit and supported must-have coverage among significant candidates; risk is separate', review_set_hash, utc_now()))
        self.reconcile_solution(gap_id)
        return best

    def reconcile_solution(self, gap_id):
        gap = self.get(gap_id)
        if gap['selected_repository_id'] is None or gap['status'] in {'FILLED', 'DEFERRED'}:
            return gap
        name = self.db.get_repository(gap['selected_repository_id']).canonical_owner_repo
        available = any(t['implementation_id'] == 'impl:' + name for c in self.profile()['capabilities']
                        if c['capability_id'] == gap['desired_capability'] for t in c['implementations'])
        with self.db._connect() as connection:
            from .solution_qualification import latest_qualification
            qualification = latest_qualification(connection, gap['selected_repository_id'], gap_id)
            history = max((r['chancellor_history_id'] for r in gap['candidates']
                           if r['repository_id'] == gap['selected_repository_id']), default=None)
            if (not available and qualification and qualification['qualification_state'] in {'REJECTED', 'LIMITED'}
                    and qualification['review_history_id'] == history):
                connection.execute("UPDATE capability_gaps SET selected_repository_id=NULL,status='CANDIDATES_FOUND',updated_at=? WHERE gap_id=?",
                                   (utc_now(), gap_id))
            elif available and gap['status'] != 'SOLUTION_AVAILABLE':
                connection.execute("UPDATE capability_gaps SET status='SOLUTION_AVAILABLE',updated_at=? WHERE gap_id=?", (utc_now(), gap_id))
            elif not available and gap['status'] == 'SOLUTION_AVAILABLE':
                connection.execute("UPDATE capability_gaps SET status='CANDIDATES_FOUND',updated_at=? WHERE gap_id=?", (utc_now(), gap_id))
        return self.get(gap_id)

    def close_from_workflow(self, gap_id, invocation_id):
        gap = self.reconcile_solution(gap_id)
        if gap['status'] not in {'SOLUTION_AVAILABLE', 'FILLED'}:
            raise ValueError('AVAILABLE_SOLUTION_REQUIRED')
        name = self.db.get_repository(gap['selected_repository_id']).canonical_owner_repo
        with self.db._connect() as connection:
            receipt = connection.execute('SELECT * FROM capability_invocations WHERE id=?', (invocation_id,)).fetchone()
            effect = json.loads(receipt['downstream_effect_json']) if receipt else {}
            if (not receipt or not receipt['success'] or not receipt['material_use']
                    or receipt['capability_id'] != gap['desired_capability']
                    or receipt['consumer'] != gap['consumer'] or receipt['implementation_id'] != 'impl:' + name
                    or effect.get('gap_id') != gap_id
                    or not set(gap['details']['must_have']) <= set(effect.get('satisfied_must_have', []))
                    or not effect.get('workflow_evidence_ref')):
                raise ValueError('REAL_MATCHING_WORKFLOW_EFFECT_REQUIRED')
            connection.execute("UPDATE capability_gaps SET status='FILLED',closure_invocation_id=?,updated_at=? WHERE gap_id=?", (invocation_id, utc_now(), gap_id))
        return self.get(gap_id)

    def detect(self):
        """Bounded deterministic adapters. No LLM-generated needs or directory scanning."""
        with self.db._connect() as connection:
            canonical = _rows(connection, 'canonical_candidates', 'SELECT * FROM canonical_candidates')
            readiness = _rows(connection, 'activation_readiness', 'SELECT * FROM activation_readiness')
            requests = _rows(connection, 'gap_requests', 'SELECT * FROM gap_requests')
            failures = _rows(connection, 'capability_invocations', 'SELECT * FROM capability_invocations WHERE success=0')
            histories = _rows(connection, 'chancellor_decision_history', 'SELECT * FROM chancellor_decision_history')
        grouped = {}
        for row in canonical:
            intent = json.loads(row['evaluation_json']).get('discovery_intent', {})
            if not intent or intent.get('gap_id'):
                continue  # gap-directed discovery cannot manufacture another need
            key = (intent.get('target_capability'), intent.get('desired_delta'))
            if all(isinstance(v, str) and v.strip() for v in key):
                grouped.setdefault(key, []).append(row)
        for (target, delta), rows in grouped.items():
            # A prior search alone has no trustworthy empty baseline. Only explicitly stated baseline is accepted.
            marker = 'beyond existing '
            if marker not in delta:
                continue
            baseline = delta.split(marker, 1)[1].split(';', 1)[0]
            details = {'desired_inputs': ['bounded repository or document input'],
                       'desired_outputs': ['repository analysis, documentation extraction or context transformation'],
                       'required_delta': delta, 'must_have': ['Meaningful task delta beyond ' + baseline],
                       'nice_to_have': ['offline one-shot operation'], 'current_workaround': baseline,
                       'impact': 'Prior canonical discovery repeatedly sought this capability; final reviews have not supplied a qualified solution.',
                       'discovery_risk_ceiling': 4, 'auto_activation_ceiling': 2}
            ids = {r['github_repository_id'] for r in rows}
            refs = ['canonical:' + str(r['github_repository_id']) for r in rows]
            refs += ['chancellor:' + str(r['id']) for r in histories if r['github_repository_id'] in ids][-15:]
            gap = self.observe(target, 'TECHCHANCELLOR_SELF_DEVELOPMENT', 'WORKFLOW', details, refs[:30])
            try:
                self.confirm(gap['gap_id'])
            except ValueError as error:
                if str(error) != 'GAP_NOT_CONFIRMED_OR_ALREADY_COVERED':
                    raise
        for row in readiness:
            if not row['category'].startswith(('NEEDS_', 'REQUIRES_')):
                continue
            details = {'desired_inputs': [], 'desired_outputs': [], 'required_delta': row['category'],
                       'must_have': [row['category']], 'nice_to_have': [],
                       'current_workaround': 'Leave unqualified implementation unavailable; preserve prior state and evidence',
                       'impact': 'Activation readiness reports missing platform controls; affected workflow demand remains unconfirmed',
                       'discovery_risk_ceiling': 4, 'auto_activation_ceiling': 2}
            self.observe(row['category'], 'ACTIVATION_WORKER', 'PLATFORM', details, ['readiness:' + row['implementation_id']])
        for row in requests:
            request = json.loads(row['request_json'])
            gap = self.observe(request['desired_capability'], request['consumer'], request['gap_kind'], request['details'], ['request:' + row['request_id']])
            try:
                self.confirm(gap['gap_id'])
            except ValueError as error:
                if str(error) != 'GAP_NOT_CONFIRMED_OR_ALREADY_COVERED':
                    raise
        groups = {}
        for row in failures:
            groups.setdefault((row['capability_id'], row['consumer']), []).append(row)
        for (target, consumer), rows in groups.items():
            details = {'desired_inputs': [], 'desired_outputs': [], 'required_delta': 'Recover failed consumer capability: ' + target,
                       'must_have': ['Successful material downstream effect in ' + consumer], 'nice_to_have': [],
                       'current_workaround': 'Consumer failure path: ' + (rows[-1]['failure_code'] or 'UNKNOWN'),
                       'impact': 'Persisted failed task invocations; root cause still requires diagnosis',
                       'discovery_risk_ceiling': 4, 'auto_activation_ceiling': 2}
            gap = self.observe(target, consumer, 'WORKFLOW', details, ['invocation:' + str(r['id']) for r in rows[-30:]])
            try:
                self.confirm(gap['gap_id'])
            except ValueError as error:
                if str(error) != 'GAP_NOT_CONFIRMED_OR_ALREADY_COVERED':
                    raise
        return {'profile': self.profile(), 'gaps': self.list()}


def validate_gap_assessment(value, must_have):
    fields = {'fit', 'value', 'capability_delta', 'baseline_comparison', 'must_have_coverage',
              'risk_tier', 'risk_rationale', 'required_controls', 'license', 'maintenance', 'implementation_cost'}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError('INVALID_GAP_ASSESSMENT_SCHEMA')
    if value['fit'] not in FIT or value['value'] not in {'SIGNIFICANT', 'SMALL', 'NONE', 'UNKNOWN'}:
        raise ValueError('INVALID_GAP_FIT_OR_VALUE')
    if type(value['risk_tier']) is not int or not 0 <= value['risk_tier'] <= 4:
        raise ValueError('INVALID_GAP_RISK_TIER')
    for key in ('must_have_coverage', 'required_controls'):
        if (not isinstance(value[key], list) or len(value[key]) > 30
                or any(not isinstance(v, str) or not v.strip() or len(v) > 500 for v in value[key])):
            raise ValueError('INVALID_GAP_ASSESSMENT_LIST')
    if not set(value['must_have_coverage']) <= set(must_have):
        raise ValueError('UNRECOGNIZED_GAP_REQUIREMENT')
    for key in fields - {'fit', 'value', 'risk_tier', 'must_have_coverage', 'required_controls'}:
        if not isinstance(value[key], str) or not value[key].strip() or len(value[key]) > 4000:
            raise ValueError('GAP_ASSESSMENT_EVIDENCE_REQUIRED')
    return value
