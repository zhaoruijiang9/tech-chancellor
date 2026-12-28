import tempfile
import json
import sqlite3
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

from pti.discovery import _discovery_intent
from pti.storage import Database
from pti.gap_engine import GapStore, capability_coverage, gap_projection, validate_gap_details
from pti.capability_intelligence import CapabilityStore, project_activation_state
from pti.chancellor_contract import REQUIRED_FIELDS
from pti.dashboard_read_model import DashboardReadModel
from pti.dashboard_server import DashboardServer
from pti.gap_discovery import discover_for_gap, suggested_queries, select_for_gap, activate_selected_for_gap
from pti.github_api import ApiResult
from pti.models import RepositoryRecord, EnrichmentEvidence
from pti.policy import Candidate, decide_candidate, score_candidate
from pti.candidate_pipeline import persist_candidate
from pti.stage_b import run_stage_b


class GapContractTests(unittest.TestCase):
    def test_additive_gap_schema_on_fresh_and_existing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state/intelligence.db')
            db.initialize()
            db.initialize()
            with db._connect() as connection:
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({'capability_gaps', 'gap_evidence', 'gap_candidate_assessments'} <= tables)

    def test_gap_intent_separates_discovery_and_activation_ceiling(self):
        intent = {'target_capability': 'REPOSITORY_ANALYSIS', 'desired_delta': 'Symbol context beyond manual grep',
                  'execution_constraints': ['Protected projects unavailable'], 'candidate_form': 'ANY',
                  'gap_id': 'gap:example', 'desired_inputs': ['repository source'],
                  'desired_outputs': ['symbol context'], 'consumer': 'DEVELOPMENT',
                  'required_delta': 'Symbol context beyond manual grep', 'must_have': ['source references'],
                  'nice_to_have': ['offline'], 'discovery_risk_ceiling': 4, 'auto_activation_ceiling': 2,
                  'baseline': {'workaround': 'manual grep', 'coverage': 'WORKAROUND'},
                  'evidence_refs': ['canonical:7']}
        result = _discovery_intent({'discovery_intent': intent})
        self.assertEqual(result['discovery_risk_ceiling'], 4)
        self.assertEqual(result['auto_activation_ceiling'], 2)

    def test_formal_gap_schema_bounds_routes_and_matches_packaged_schema(self):
        root = Path(__file__).parents[1]
        source = json.loads((root / 'config/gap_chancellor_review.schema.json').read_text(encoding='utf-8'))
        packaged = json.loads((root / 'src/pti/data/defaults/gap_chancellor_review.schema.json').read_text(encoding='utf-8'))
        self.assertEqual(source, packaged)
        from pti.chancellor_contract import ALLOWED_ROUTES
        self.assertEqual(set(source['properties']['decision']['properties']['BEST_ROUTE']['enum']), ALLOWED_ROUTES)

    def test_pre_gap_existing_database_migration_retains_used_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'existing.db'
            with sqlite3.connect(path) as connection:
                connection.execute('''CREATE TABLE personal_states (subject_type TEXT NOT NULL,
                    subject_id TEXT NOT NULL,state TEXT NOT NULL,evidence_ref TEXT NOT NULL,
                    updated_at TEXT NOT NULL,PRIMARY KEY(subject_type,subject_id,state))''')
                connection.execute("INSERT INTO personal_states VALUES ('CAPABILITY','EXISTING','USED','legacy-real-use','before-gap')")
                connection.execute('CREATE TABLE previous_custom_evidence (id INTEGER PRIMARY KEY, payload TEXT)')
                connection.execute("INSERT INTO previous_custom_evidence VALUES (1,'keep this unchanged')")
            connection.close()
            db = Database(path)
            db.initialize()
            with db._connect() as connection:
                self.assertEqual(tuple(connection.execute('SELECT * FROM personal_states').fetchone()),
                                 ('CAPABILITY','EXISTING','USED','legacy-real-use','before-gap'))
                self.assertEqual(connection.execute('SELECT payload FROM previous_custom_evidence').fetchone()[0], 'keep this unchanged')
                self.assertEqual(connection.execute('SELECT count(*) FROM capability_gaps').fetchone()[0], 0)


def details():
    return {'desired_inputs': ['source'], 'desired_outputs': ['symbol context'],
            'required_delta': 'Symbol context beyond manual grep', 'must_have': ['source references'],
            'nice_to_have': ['offline'], 'current_workaround': 'manual grep',
            'impact': 'Repeated manual source exploration in development',
            'discovery_risk_ceiling': 4, 'auto_activation_ceiling': 2}


def assessment(fit='DIRECT', risk=3, value='SIGNIFICANT'):
    return {'fit': fit, 'value': value, 'capability_delta': 'Symbol context with references',
            'baseline_comparison': 'Adds a symbol index beyond manual grep; runtime value unverified',
            'must_have_coverage': ['source references'], 'risk_tier': risk,
            'risk_rationale': 'Persistent indexing' if risk == 3 else 'Offline bounded CLI',
            'required_controls': ['SERVICE_LIFECYCLE'] if risk == 3 else ['PINNED_REVIEWED_SOURCE'],
            'license': 'MIT from repository metadata', 'maintenance': 'UNKNOWN', 'implementation_cost': 'Task adapter required'}


class GapEngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.db = Database(self.root / 'state/intelligence.db')
        self.db.initialize()
        self.store = GapStore(self.db)
        self.request = {'desired_capability': 'SYMBOL_CONTEXT', 'consumer': 'DEVELOPMENT',
                        'gap_kind': 'WORKFLOW', 'quote': 'I need symbol context for this task', 'details': details()}
        self.store.register_request('human-task-1', self.request)

    def gap(self):
        return self.store.observe('SYMBOL_CONTEXT', 'DEVELOPMENT', 'WORKFLOW', details(), ['request:human-task-1'])

    def confirmed(self):
        return self.store.confirm(self.gap()['gap_id'])

    def review(self, gap_id, repository_id, report, action='USER_REVIEW_RECOMMENDED'):
        name = 'example/tool' + str(repository_id)
        self.db.upsert_repository(RepositoryRecord(repository_id, name, 'https://github.com/' + name))
        item = decide_candidate(score_candidate(Candidate(name, 'Codebase agent context', ['AI_AGENT'], 100, 0, 4, 4, 1,
                                                          'Codebase symbol context workflow', 'https://github.com/' + name, repository_id), {}))
        item.semantic_review = {'ACTION': 'USER_REVIEW_RECOMMENDED'}
        item.review_reason = 'FIRST_REVIEW'
        item.discovery_intent = self.store.discovery_intent(gap_id)
        persist_candidate(self.db, item, 'gap-scan')
        decision = {key: 'Reviewed evidence' for key in REQUIRED_FIELDS}
        decision.update(ACTION=action, BEST_ROUTE='AI_AGENT')
        self.db.record_chancellor_decision(repository_id, decision, name.replace('/', '--') + '.json', 'gap-scan')
        with self.db._connect() as connection:
            history = connection.execute('SELECT max(id) FROM chancellor_decision_history').fetchone()[0]
        self.store.record_review(gap_id, repository_id, history, report)
        return name

    def activate(self, repository_id, name):
        store = CapabilityStore(self.db.path)
        store.upsert_source('github:' + str(repository_id), 'GITHUB_REPOSITORY', name, 'https://github.com/' + name, repository_id)
        store.upsert_implementation('impl:' + name, 'github:' + str(repository_id), name, 'TOOL', 'TRIAL_ENABLED')
        store.upsert_capability('SYMBOL_CONTEXT', 'Symbols', 'References')
        store.link_implementation_capability('impl:' + name, 'SYMBOL_CONTEXT', 'NEW_CAPABILITY', 'verified-task-adapter')
        self.db.upsert_activation({'github_repository_id': repository_id, 'activation_tier': 'TIER_2_EXECUTABLE_CODE',
                                  'activation_state': 'TRIAL_ENABLED', 'isolated_test_status': 'PASS', 'rollback_status': 'READY'})
        project_activation_state(self.db.path, repository_id, 'AVAILABLE', 'activation-evaluation')

    def test_schema_requires_nonempty_real_baseline(self):
        for key in ('current_workaround', 'impact', 'required_delta'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_gap_details(details() | {key: ''})

    def test_auto_ceiling_cannot_exceed_existing_policy(self):
        with self.assertRaisesRegex(ValueError, 'EXISTING_AUTO'):
            validate_gap_details(details() | {'auto_activation_ceiling': 3})

    def test_missing_and_unsupported_evidence_rejected(self):
        for ref in ('request:missing', 'file:/sensitive/project', 'readme:popular', ''):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.store.observe('SYMBOL_CONTEXT', 'DEVELOPMENT', 'WORKFLOW', details(), [ref])
        self.assertEqual(self.store.list(), [])

    def test_evidence_must_match_actual_capability_and_consumer(self):
        with self.assertRaisesRegex(ValueError, 'GAP_REQUEST_MISMATCH'):
            self.store.observe('UNRELATED', 'OTHER', 'WORKFLOW', details(), ['request:human-task-1'])

    def test_request_identity_is_immutable(self):
        self.store.register_request('human-task-1', self.request)
        with self.assertRaisesRegex(ValueError, 'IDENTITY_CONFLICT'):
            self.store.register_request('human-task-1', self.request | {'quote': 'different request'})

    def test_explicit_user_request_confirms(self):
        self.assertEqual(self.confirmed()['status'], 'CONFIRMED')

    def test_duplicate_evidence_and_detection_are_idempotent(self):
        one = self.store.detect()
        two = self.store.detect()
        self.assertEqual(one, two)
        self.assertEqual(len(two['gaps'][0]['evidence']), 1)

    def test_platform_blocker_is_observed_not_confirmed_workflow_need(self):
        with self.db._connect() as connection:
            connection.execute("INSERT INTO activation_readiness VALUES ('impl:example/tool','NEEDS_SERVICE_LIFECYCLE','service unavailable','now')")
        result = self.store.detect()
        platform = next(g for g in result['gaps'] if g['gap_kind'] == 'PLATFORM')
        self.assertEqual(platform['status'], 'OBSERVED')
        with self.assertRaisesRegex(ValueError, 'NOT_CONFIRMED'):
            self.store.confirm(platform['gap_id'])
        with self.assertRaisesRegex(ValueError, 'PLATFORM_EVIDENCE'):
            self.store.observe('NEEDS_SERVICE_LIFECYCLE', 'DEVELOPMENT', 'WORKFLOW', details(), ['readiness:impl:example/tool'])

    def test_human_gate_is_not_a_platform_gap(self):
        with self.db._connect() as connection:
            connection.execute("INSERT INTO activation_readiness VALUES ('impl:example/tool','HUMAN_GATE','permission pending','now')")
        self.assertFalse(any(g['gap_kind'] == 'PLATFORM' for g in self.store.detect()['gaps']))

    def test_empty_or_unconfirmed_gap_cannot_search(self):
        with self.assertRaisesRegex(ValueError, 'CONFIRMED_OPEN'):
            self.store.discovery_intent(self.gap()['gap_id'])

    def test_intent_contains_workaround_and_independent_risk_ceilings(self):
        intent = self.store.discovery_intent(self.confirmed()['gap_id'])
        self.assertEqual(intent['baseline']['workaround'], 'manual grep')
        self.assertEqual(intent['discovery_risk_ceiling'], 4)
        self.assertEqual(intent['auto_activation_ceiling'], 2)
        self.assertEqual(_discovery_intent({'discovery_intent': intent}), intent)

    def test_all_four_coverage_states(self):
        empty = {'capabilities': []}
        self.assertEqual(capability_coverage(empty, 'SYMBOL_CONTEXT', 'DEVELOPMENT'), 'NO_COVERAGE')
        self.assertEqual(capability_coverage(empty, 'SYMBOL_CONTEXT', 'DEVELOPMENT', workaround='grep'), 'WORKAROUND')
        self.activate(7, 'example/tool7')
        profile = self.store.profile()
        self.assertEqual(capability_coverage(profile, 'SYMBOL_CONTEXT', 'DEVELOPMENT', ['source'], ['symbol context']), 'PARTIAL_COVERAGE')
        bindings = [{'implementation_id': 'impl:example/tool7', 'capability_id': 'SYMBOL_CONTEXT',
                     'consumer': 'DEVELOPMENT', 'accepted_inputs': ['source'], 'structured_outputs': ['symbol context']}]
        profile = GapStore(self.db, bindings).profile()
        self.assertEqual(capability_coverage(profile, 'SYMBOL_CONTEXT', 'DEVELOPMENT', ['source'], ['symbol context']), 'EXACT_COVERAGE')

    def test_reviewed_repo_and_stale_personal_state_not_owned(self):
        self.activate(7, 'example/tool7')
        self.db.upsert_activation({'github_repository_id': 7, 'activation_tier': 'TIER_2_EXECUTABLE_CODE', 'activation_state': 'ROLLED_BACK'})
        self.assertEqual(self.store.profile()['available'], 0)
        methods = CapabilityStore(self.db.path)
        methods.upsert_method('DISTILLED', 'github:7', 'Useful practice', 'Direct workflow practice')
        methods.record_method_evidence('DISTILLED', 'WORKFLOW_MECHANISM', 'docs/practice.md', 'One prompt', True)
        self.assertEqual(self.store.profile()['methods'], [])
        methods.record_method_evidence('DISTILLED', 'VERIFIED_USE', 'reports/use.json', 'Observed benefit', True)
        profile = gap_projection(self.root)['profile']
        self.assertEqual([m['method_id'] for m in profile['methods']], ['DISTILLED'])
        self.assertEqual(profile['methods'][0]['source_id'], 'github:7')
        self.assertEqual(profile['available'], 0)
        self.assertEqual(profile['used'], 0)
        self.assertEqual(capability_coverage(profile, 'SYMBOL_CONTEXT', 'DEVELOPMENT'), 'NO_COVERAGE')

    def test_exact_existing_coverage_prevents_new_confirmation(self):
        self.activate(7, 'example/tool7')
        self.store.bindings = [{'implementation_id': 'impl:example/tool7', 'capability_id': 'SYMBOL_CONTEXT',
                     'consumer': 'DEVELOPMENT', 'accepted_inputs': ['source'], 'structured_outputs': ['symbol context']}]
        with self.assertRaisesRegex(ValueError, 'ALREADY_COVERED'):
            self.confirmed()

    def test_rejected_candidate_leaves_gap_open(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('NO_FIT', 1, 'NONE'), 'IGNORE')
        self.assertIsNone(self.store.select_best(gap['gap_id']))
        self.assertEqual(self.store.get(gap['gap_id'])['status'], 'CANDIDATES_FOUND')

    def test_best_value_not_lower_risk_selects_human_gate(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('PARTIAL', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.review(gap['gap_id'], 8, assessment('DIRECT', 3))
        best = self.store.select_best(gap['gap_id'])
        self.assertEqual(best['repository_id'], 8)
        self.assertEqual(self.store.get(gap['gap_id'])['status'], 'SOLUTION_REQUIRES_APPROVAL')

    def test_existing_risk_assessment_cannot_be_lowered(self):
        gap = self.confirmed()
        with self.db._connect() as connection:
            connection.execute('INSERT INTO risk_assessments(implementation_id,assessment_json,evidence_ref) VALUES (?,?,?)',
                               ('impl:example/tool7', json.dumps({'risk_tier': 4, 'required_controls': ['SENSITIVE_HOST_APPROVAL']}), 'older-independent-review'))
        self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.assertEqual(self.store.select_best(gap['gap_id'])['assessment']['risk_tier'], 4)

    def test_available_is_not_filled(self):
        gap = self.confirmed()
        name = self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.activate(7, name)
        self.store.select_best(gap['gap_id'])
        self.assertEqual(self.store.get(gap['gap_id'])['status'], 'SOLUTION_AVAILABLE')

    def test_filled_requires_matching_material_workflow_receipt(self):
        gap = self.confirmed()
        name = self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.activate(7, name)
        self.store.select_best(gap['gap_id'])
        with self.assertRaisesRegex(ValueError, 'REAL_MATCHING'):
            self.store.close_from_workflow(gap['gap_id'], 999)
        self.db.record_capability_invocation(capability_id='SYMBOL_CONTEXT', implementation_id='impl:' + name,
            adapter_type='TEST_FIXTURE', consumer='DEVELOPMENT', task_run_id='real-task-fixture', input_intent=[],
            output_summary={'references': ['file.py:1']}, downstream_effect={'gap_id': gap['gap_id'],
                'satisfied_must_have': ['source references'], 'workflow_evidence_ref': 'fixture:task-outcome'},
            success=True, material_use=True)
        with self.db._connect() as connection:
            invocation_id = connection.execute('SELECT max(id) FROM capability_invocations').fetchone()[0]
        self.assertEqual(self.store.close_from_workflow(gap['gap_id'], invocation_id)['status'], 'FILLED')

    def test_formal_review_identity_and_requirements_validated(self):
        gap = self.confirmed()
        with self.assertRaises(ValueError):
            self.store.record_review(gap['gap_id'], 999, 999, assessment())
        with self.assertRaisesRegex(ValueError, 'UNRECOGNIZED_GAP_REQUIREMENT'):
            self.review(gap['gap_id'], 7, assessment() | {'must_have_coverage': ['invented requirement']})

    def test_migration_preserves_existing_rows(self):
        with self.db._connect() as connection:
            before = {table: list(connection.execute('SELECT * FROM ' + table)) for table in ('gap_requests', 'personal_states', 'chancellor_decision_history')}
        self.db.initialize()
        with self.db._connect() as connection:
            after = {table: list(connection.execute('SELECT * FROM ' + table)) for table in before}
        self.assertEqual(before, after)

    def test_dashboard_and_api_projection_readonly(self):
        self.confirmed()
        before = self.db.path.read_bytes()
        result = gap_projection(self.root)
        self.assertEqual(len(result['gaps']), 1)
        self.assertEqual(len(DashboardReadModel(self.root).snapshot()['capability_gaps']), 1)
        server = DashboardServer(self.root, port=0)
        _, url = server.start()
        try:
            with urlopen(url + '/api/gaps') as response:
                self.assertEqual(len(json.load(response)['items']), 1)
            with urlopen(url + '/api/personal-capability-profile') as response:
                self.assertEqual(json.load(response)['available'], 0)
        finally:
            server.stop()
        self.assertEqual(before, self.db.path.read_bytes())

    def test_fresh_profile_does_not_create_database(self):
        root = self.root / 'missing'
        self.assertEqual(gap_projection(root)['gaps'], [])
        self.assertFalse(root.exists())

    def test_radar_canonical_formal_gap_review_integration(self):
        gap = self.confirmed()
        class Client:
            def search_repositories(self, query, page=1, per_page=5):
                return ApiResult(items=[RepositoryRecord(7, 'example/tool7', 'https://github.com/example/tool7',
                                                        stars=100, description='Codebase agent workflow analysis')])
            def enrich_repository(self, owner, repo, level='STANDARD'):
                return EnrichmentEvidence(level=level, readme='A codebase agent workflow with source references')
        result = discover_for_gap(self.root, gap['gap_id'], ['codebase context'], client=Client())
        self.assertEqual(result['raw_candidates'], 1)
        self.assertEqual(result['deep_review_packets'], 1)
        schema = self.root / 'config/chancellor_decision.schema.json'
        schema.parent.mkdir(exist_ok=True)
        schema.write_text('{}', encoding='utf-8')
        def codex(command, **kwargs):
            path = Path(command[command.index('--output-last-message') + 1])
            decision = {key: 'Reviewed bounded source evidence' for key in REQUIRED_FIELDS}
            decision.update(ACTION='USER_REVIEW_RECOMMENDED', BEST_ROUTE='AI_AGENT')
            path.write_text(json.dumps({'decision': decision, 'gap_assessment': assessment()}), encoding='utf-8')
            from subprocess import CompletedProcess
            return CompletedProcess(command, 0, '', '')
        with patch('pti.runtime_lock._process_info', return_value=None), patch('pti.stage_b.run_with_tree_timeout', side_effect=codex):
            review = run_stage_b(self.root, limit=1)
        self.assertEqual(review['processed'], 1, review)
        best = self.store.select_best(gap['gap_id'])
        self.assertEqual(best['assessment']['fit'], 'DIRECT')
        self.assertEqual(self.store.get(gap['gap_id'])['status'], 'SOLUTION_REQUIRES_APPROVAL')
        with patch('pti.runtime_lock._process_info', return_value=None), patch('pti.stage_b.run_with_tree_timeout') as repeated:
            replay = run_stage_b(self.root, limit=1)
        self.assertEqual(replay['processed'], 0)
        repeated.assert_not_called()
        # A completion receipt wins over a later closed/deferred gap state.
        packet_name = result['packets'][0]
        processed = self.root / 'chancellor_pending' / (Path(packet_name).stem + '.processed.json')
        processed.replace(self.root / 'chancellor_pending' / packet_name)
        with self.db._connect() as connection:
            connection.execute("UPDATE capability_gaps SET status='DEFERRED' WHERE gap_id=?", (gap['gap_id'],))
        with patch('pti.runtime_lock._process_info', return_value=None), patch('pti.stage_b.run_with_tree_timeout') as closed_replay:
            result = run_stage_b(self.root, limit=1)
        closed_replay.assert_not_called()
        self.assertEqual(result['processed'], 1)

    def test_repeated_failures_confirm_only_independent_tasks(self):
        for task in ('one', 'two'):
            self.db.record_capability_invocation(capability_id='FAILED_CAPABILITY', implementation_id='impl:missing',
                adapter_type='FIXTURE', consumer='CONSUMER', task_run_id=task, input_intent=[], output_summary={},
                downstream_effect={}, success=False, material_use=False, failure_code='SOURCE_UNAVAILABLE')
        result = self.store.detect()
        failure_gap = next(g for g in result['gaps'] if g['desired_capability'] == 'FAILED_CAPABILITY')
        self.assertEqual(failure_gap['status'], 'CONFIRMED')

    def test_successful_empty_invocation_does_not_create_failure_gap(self):
        self.db.record_capability_invocation(capability_id='INDEX', implementation_id='impl:missing',
            adapter_type='FIXTURE', consumer='CONSUMER', task_run_id='one', input_intent=[], output_summary={},
            downstream_effect={}, success=True, material_use=False)
        self.assertFalse(any(g['desired_capability'] == 'INDEX' for g in self.store.detect()['gaps']))

    def test_single_failure_is_only_observed(self):
        self.db.record_capability_invocation(capability_id='FAILED_CAPABILITY', implementation_id='impl:missing',
            adapter_type='FIXTURE', consumer='CONSUMER', task_run_id='one', input_intent=[], output_summary={},
            downstream_effect={}, success=False, material_use=False, failure_code='SOURCE_UNAVAILABLE')
        gap = next(g for g in self.store.detect()['gaps'] if g['desired_capability'] == 'FAILED_CAPABILITY')
        self.assertEqual(gap['status'], 'OBSERVED')

    def test_prior_discovery_requires_independent_scans_and_real_baseline(self):
        delta = 'Useful repository analysis beyond existing Python/Node/Git and read-only PTI adapters; not a wrapper'
        for repository_id, scan in ((7, 'one'), (8, 'two')):
            name = 'example/prior' + str(repository_id)
            self.db.upsert_repository(RepositoryRecord(repository_id, name, 'https://github.com/' + name))
            item = decide_candidate(score_candidate(Candidate(name, 'agent workflow', ['AI_AGENT'], 100, 0, 4, 4, 1,
                                                              'Documented context', 'https://github.com/' + name, repository_id), {}))
            item.discovery_intent = {'target_capability': 'REPOSITORY_CONTEXT', 'desired_delta': delta,
                                     'execution_constraints': ['bounded input']}
            item.review_reason = 'FIRST_REVIEW'
            item.semantic_review = {'ACTION': 'USER_REVIEW_RECOMMENDED'}
            persist_candidate(self.db, item, scan)
        result = self.store.detect()
        gap = next(g for g in result['gaps'] if g['desired_capability'] == 'REPOSITORY_CONTEXT')
        self.assertEqual(gap['status'], 'CONFIRMED')
        self.assertEqual(gap['details']['current_workaround'], 'Python/Node/Git and read-only PTI adapters')
        self.assertEqual(self.store.detect(), result)

    def test_arbitrary_repository_id_cannot_break_value_tie(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.review(gap['gap_id'], 8, assessment('DIRECT', 3))
        with self.assertRaisesRegex(ValueError, 'TIE_REQUIRES_COMPARISON'):
            self.store.select_best(gap['gap_id'])
        result = self.store.select_best(gap['gap_id'], 8, 'Its symbol index supplies a more reusable structural context than packing alone')
        self.assertEqual(result['repository_id'], 8)

    def test_unknown_or_rejected_candidate_cannot_be_selected_by_comparison(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('NO_FIT', 1, 'NONE'), 'IGNORE')
        with self.assertRaisesRegex(ValueError, 'ELIGIBLE_CANDIDATE'):
            self.store.select_best(gap['gap_id'], 7, 'Popularity alone')

    def test_detection_does_not_reset_selected_gap(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment())
        self.store.select_best(gap['gap_id'])
        result = self.store.detect()
        self.assertEqual(next(g for g in result['gaps'] if g['gap_id'] == gap['gap_id'])['status'], 'SOLUTION_REQUIRES_APPROVAL')

    def test_enrichment_failures_surface_in_gap_run(self):
        gap = self.confirmed()
        class Client:
            def search_repositories(self, query, page=1, per_page=5):
                return ApiResult(items=[RepositoryRecord(7, 'example/tool7', 'https://github.com/example/tool7', stars=100,
                                                        description='Codebase agent workflow analysis')])
            def enrich_repository(self, owner, repo, level='STANDARD'):
                return EnrichmentEvidence(level=level, failures=[{'source': 'README', 'code': 'HTTP_403', 'message': 'rate limit exceeded'}])
        result = discover_for_gap(self.root, gap['gap_id'], ['codebase context'], client=Client())
        self.assertEqual(result['status'], 'GAP_DISCOVERY_PARTIAL')
        self.assertEqual(result['deep_review_packets'], 0)
        self.assertEqual(result['enrichment_failures'][0]['code'], 'HTTP_403')

    def test_queries_derive_from_confirmed_output_not_risk(self):
        intent = self.store.discovery_intent(self.confirmed()['gap_id'])
        self.assertEqual(suggested_queries(intent), ['symbol context in:description'])
        self.assertEqual(suggested_queries(intent | {'auto_activation_ceiling': 0}), suggested_queries(intent))

    def test_comparative_selection_persisted_and_high_risk_not_filtered(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.review(gap['gap_id'], 8, assessment('DIRECT', 3))
        def codex(command, **kwargs):
            self.assertIn('example/tool8', kwargs['input_text'])
            self.assertIn('example/tool7', kwargs['input_text'])
            path = Path(command[command.index('--output-last-message') + 1])
            path.write_text(json.dumps({'repository_id': 8, 'rationale': 'Better source relationships beyond packing convenience'}), encoding='utf-8')
            from subprocess import CompletedProcess
            return CompletedProcess(command, 0, '', '')
        with patch('pti.gap_discovery.run_with_tree_timeout', side_effect=codex):
            result = select_for_gap(self.root, gap['gap_id'])
        self.assertEqual(result['repository_id'], 8)
        with self.db._connect() as connection:
            row = connection.execute('SELECT rationale FROM gap_selections').fetchone()
        self.assertIn('relationships', row[0])
        with patch('pti.gap_discovery.run_with_tree_timeout') as repeated:
            again = select_for_gap(self.root, gap['gap_id'])
        repeated.assert_not_called()
        self.assertEqual(again, result)

    def test_selected_human_gate_never_calls_activation(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment())
        self.store.select_best(gap['gap_id'])
        with patch('pti.activation_runtime.postprocess_semantic_decision') as route, patch('pti.activation_worker.run_activation_worker') as worker:
            result = activate_selected_for_gap(self.root, gap['gap_id'])
        self.assertEqual(result['status'], 'HUMAN_GATE')
        self.assertFalse(result['activation_attempted'])
        route.assert_not_called()
        worker.assert_not_called()

    def test_low_risk_selected_candidate_uses_existing_worker_only_for_that_identity(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.store.select_best(gap['gap_id'])
        with patch('pti.activation_runtime.postprocess_semantic_decision', return_value={'status': 'ACTIVATION_QUEUED'}), \
                patch('pti.activation_worker.run_activation_worker', return_value=[{'status': 'BLOCKED_HUMAN'}]) as worker:
            result = activate_selected_for_gap(self.root, gap['gap_id'])
        self.assertEqual(worker.call_args.kwargs, {'limit': 1, 'repository_id': 7})
        self.assertTrue(result['activation_attempted'])
        self.assertNotEqual(result['gap_state'], 'FILLED')

    def test_existing_worker_identity_filter_leaves_unselected_jobs_untouched(self):
        from pti.activation_worker import run_activation_worker
        self.db.enqueue_activation(8, 'TIER_1_DECLARATIVE_SKILL', 'QUARANTINED', 'unrelated-job')
        self.db.enqueue_activation(7, 'TIER_1_DECLARATIVE_SKILL', 'QUARANTINED', 'chosen-job')
        with patch('pti.runtime_lock._process_info', return_value=None), \
                patch('pti.activation_worker._advance', return_value={'status': 'SUCCEEDED'}) as advance:
            run_activation_worker(self.root, self.db, limit=1, repository_id=7)
        self.assertEqual(advance.call_args.args[2]['repository_id'], 7)
        unselected = next(j for j in self.db.list_activation_queue() if j['repository_id'] == 8)
        self.assertEqual(unselected['status'], 'PENDING')
        self.assertEqual(unselected['attempt_count'], 0)

    def test_gap_activation_budget_is_two_attempts(self):
        gap = self.confirmed()
        self.review(gap['gap_id'], 7, assessment('DIRECT', 1), 'CANDIDATE_FOR_QUARANTINE')
        self.store.select_best(gap['gap_id'])
        job = self.db.enqueue_activation(7, 'TIER_1_DECLARATIVE_SKILL', 'QUARANTINED', 'chosen-job')
        with self.db._connect() as connection:
            connection.execute('UPDATE activation_queue SET attempt_count=2 WHERE id=?', (job,))
        with patch('pti.activation_worker.run_activation_worker') as worker:
            result = activate_selected_for_gap(self.root, gap['gap_id'])
        self.assertEqual(result['status'], 'GAP_ACTIVATION_BUDGET_EXHAUSTED')
        worker.assert_not_called()
