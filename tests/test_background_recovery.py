import json
import os
import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pti.chancellor_contract import REQUIRED_FIELDS
from pti.models import RepositoryRecord
from pti.storage import Database
from pti.stage_b import run_stage_b


def decision(action='WATCH'):
    return {**{field: 'Bounded evidence' for field in REQUIRED_FIELDS}, 'ACTION': action, 'BEST_ROUTE': 'AI_AGENT'}


class BackgroundRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = Database(self.root / 'state/intelligence.db')
        self.db.initialize()
        (self.root / 'config').mkdir()
        (self.root / 'config/chancellor_decision.schema.json').write_text('{}')
        (self.root / 'chancellor_pending').mkdir()

    def packet(self, repo=1):
        self.db.upsert_repository(RepositoryRecord(repo, f'example/project-{repo}', f'https://github.com/example/project-{repo}'))
        path = self.root / f'chancellor_pending/{repo}.json'
        path.write_text(json.dumps({'repository_identity': {'github_repository_id': repo, 'canonical_owner_repo': f'example/project-{repo}'}, 'scan_run_id': 'scan', 'status': 'PENDING_CODEX_REVIEW'}))
        return path

    def reviewer(self, action='WATCH', invalid=False):
        original = subprocess.run
        def execute(args, **kwargs):
            if '--output-last-message' not in args:
                return original(args, **kwargs)
            Path(args[args.index('--output-last-message') + 1]).write_text(json.dumps({'ACTION': 'WATCH'} if invalid else decision(action)))
            return SimpleNamespace(returncode=0, stdout='', stderr='')
        return execute

    def test_no_work_and_concurrent_runner_are_process_success(self):
        from pti.stage_b import runner_exit_code
        self.assertEqual(runner_exit_code(run_stage_b(self.root)), 0)
        self.assertEqual(runner_exit_code({'status': 'CHANCELLOR_ALREADY_ACTIVE'}), 0)

    def test_business_outcomes_are_process_success(self):
        from pti.stage_b import runner_exit_code
        for repo, action in enumerate(('USER_REVIEW_RECOMMENDED', 'IGNORE', 'REFERENCE_ONLY'), 1):
            self.packet(repo)
            with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer(action)):
                result = run_stage_b(self.root, limit=1)
            self.assertEqual(runner_exit_code(result), 0)
            self.assertEqual(result['processed'], 1)

    def test_failure_retries_after_backoff_then_exhausts_without_loop(self):
        from pti.background_queue import get_packet_state
        from pti.stage_b import runner_exit_code
        self.packet()
        original = subprocess.run
        def fail(args, **kwargs):
            return SimpleNamespace(returncode=1, stdout='', stderr='secret private details') if '--output-last-message' in args else original(args, **kwargs)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=fail):
            for attempt in range(3):
                with patch('pti.background_queue.time.time', return_value=1000 + attempt * 10000):
                    result = run_stage_b(self.root)
                self.assertEqual(runner_exit_code(result), 1)
            result = run_stage_b(self.root)
        self.assertEqual(result['codex_invocations'], 0)
        state = get_packet_state(self.db, '1.json')
        self.assertEqual(state['state'], 'TERMINAL_FAILURE')
        self.assertEqual(state['attempt_count'], 3)
        self.assertTrue((self.root / 'chancellor_pending/1.json').exists())
        self.assertNotIn('private details', json.dumps(result))

    def test_backoff_is_consumed_not_only_recorded(self):
        self.packet()
        original = subprocess.run
        def fail(args, **kwargs):
            return SimpleNamespace(returncode=1, stdout='', stderr='') if '--output-last-message' in args else original(args, **kwargs)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=fail), patch('pti.background_queue.time.time', return_value=1000):
            first = run_stage_b(self.root)
            second = run_stage_b(self.root)
        self.assertEqual(first['codex_invocations'], 1)
        self.assertEqual(second['codex_invocations'], 0)
        self.assertEqual(second['status'], 'CHANCELLOR_SUCCESS_NO_WORK')

    def test_invalid_output_fail_closed_and_does_not_import_stale_raw(self):
        self.packet()
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer(invalid=True)):
            result = run_stage_b(self.root)
        self.assertEqual(result['failures'][0]['code'], 'OUTPUT_CONTRACT_FAILURE')
        self.assertFalse(self.db.has_current_semantic_decision(1))

    def test_partial_failure_is_nonzero(self):
        from pti.stage_b import runner_exit_code
        self.packet(1)
        self.packet(2)
        good = self.reviewer()
        def execute(args, **kwargs):
            if '--output-last-message' in args and 'project-2' in kwargs.get('input_text', ''):
                return SimpleNamespace(returncode=1, stdout='', stderr='')
            return good(args, **kwargs)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=execute):
            result = run_stage_b(self.root, limit=2)
        self.assertEqual(result['processed'], 1)
        self.assertEqual(runner_exit_code(result), 1)

    def test_projection_failure_reconciles_without_second_decision(self):
        self.packet()
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()), patch('pti.candidate_pipeline.project_final_decision', side_effect=RuntimeError('projection failed')):
            failed = run_stage_b(self.root)
        self.assertEqual(failed['processed'], 0)
        with patch('pti.background_queue.time.time', return_value=10**12), patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()) as reviewer:
            recovered = run_stage_b(self.root)
        self.assertEqual(recovered['codex_invocations'], 0)
        self.assertEqual(recovered['processed'], 1)
        with self.db._connect() as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM chancellor_decision_history').fetchone()[0], 1)
        repeated = run_stage_b(self.root)
        self.assertEqual(repeated['processed'], 0)

    def test_completed_replay_does_not_duplicate_activation_or_personal_state(self):
        source = self.packet()
        original = source.read_bytes()
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()):
            run_stage_b(self.root)
        with self.db._connect() as connection:
            counts = [connection.execute('SELECT count(*) FROM ' + t).fetchone()[0] for t in ('chancellor_decision_history', 'activation_queue', 'personal_states')]
        done = source.with_name('1.processed.json')
        done.rename(done.with_name('retained-history.processed.json'))
        source.write_bytes(original)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()):
            repeated = run_stage_b(self.root)
        self.assertEqual(repeated['codex_invocations'], 0)
        with self.db._connect() as connection:
            self.assertEqual(counts, [connection.execute('SELECT count(*) FROM ' + t).fetchone()[0] for t in ('chancellor_decision_history', 'activation_queue', 'personal_states')])

    def test_background_runner_picks_up_stranded_admitted_backlog(self):
        from test_candidate_pipeline import evaluation
        from pti.candidate_pipeline import persist_candidate, stalled_candidates
        item = evaluation(7)
        self.db.upsert_repository(RepositoryRecord(7, item.candidate.name, item.candidate.url))
        persist_candidate(self.db, item, 'scan')
        with self.db._connect() as connection:
            connection.execute("UPDATE canonical_candidates SET screened_at='2000-01-01T00:00:00Z'")
        self.assertEqual(len(stalled_candidates(self.root)), 1)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()):
            result = run_stage_b(self.root, limit=1)
        self.assertEqual(result['processed'], 1)
        self.assertEqual(stalled_candidates(self.root), [])

    def test_health_distinguishes_pending_human_gate_and_runtime_failure(self):
        from pti.health import health_report
        self.packet()
        with patch('pti.health._task', return_value={'name': 'task', 'last_result': '0'}):
            self.assertEqual(health_report(self.root)['background_processing_health'], 'HEALTHY')
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer('USER_REVIEW_RECOMMENDED')):
            run_stage_b(self.root)
        with patch('pti.health._task', return_value={'name': 'task', 'last_result': '0'}):
            health = health_report(self.root)
        self.assertEqual(health['background_processing_health'], 'HEALTHY')
        self.assertEqual(health['human_waiting'], 1)

    def test_fresh_schema_is_additive_and_idempotent(self):
        self.packet()
        self.db.initialize()
        self.db.initialize()
        with self.db._connect() as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM stage_b_packet_state').fetchone()[0], 0)
            self.assertEqual(connection.execute('SELECT count(*) FROM repositories').fetchone()[0], 1)

    def test_crashed_attempt_budget_does_not_create_infinite_replay(self):
        from pti.background_queue import record_attempt
        source = self.packet()
        for _ in range(3):
            record_attempt(self.db, source.name, json.loads(source.read_text()))
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=self.reviewer()):
            result = run_stage_b(self.root)
        self.assertEqual(result['codex_invocations'], 0)

    def test_missing_output_cannot_import_a_previous_raw_file(self):
        self.packet()
        (self.root / 'state/1.chancellor.raw.json').write_text(json.dumps(decision()))
        original = subprocess.run
        def no_output(args, **kwargs):
            return SimpleNamespace(returncode=0, stdout='', stderr='') if '--output-last-message' in args else original(args, **kwargs)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=no_output):
            result = run_stage_b(self.root)
        self.assertEqual(result['failures'][0]['code'], 'OUTPUT_CONTRACT_FAILURE')
        self.assertFalse(self.db.has_current_semantic_decision(1))

    def test_timeout_is_retryable_and_redacted(self):
        self.packet()
        original = subprocess.run
        def timeout(args, **kwargs):
            if '--output-last-message' in args:
                raise subprocess.TimeoutExpired(args, 300)
            return original(args, **kwargs)
        with patch('pti.stage_b.run_with_tree_timeout', side_effect=timeout):
            result = run_stage_b(self.root)
        self.assertEqual(result['failures'][0]['code'], 'CODEX_TIMEOUT')
        self.assertTrue(result['failures'][0]['retryable'])
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_health_does_not_recover_or_rename_processing_evidence(self):
        import os
        from pti.health import health_report
        path = self.packet().rename(self.root / 'chancellor_pending/1.processing.json')
        os.utime(path, (1, 1))
        with patch('pti.health._task', return_value={'name': 'task', 'last_result': '0'}):
            report = health_report(self.root)
        self.assertTrue(path.exists())
        self.assertEqual(report['automatable_stalled'], 1)

    def test_running_scheduler_is_not_a_failed_scheduler(self):
        from pti.health import health_report
        task = {'name': 'task', 'last_result': '267009', 'status': 'Running', 'action': str(self.root)}
        with patch('pti.health._task', return_value=task):
            self.assertEqual(health_report(self.root)['background_processing_health'], 'HEALTHY')
        task.update(last_result='2147946720', status='Ready')
        with patch('pti.health._task', return_value=task):
            self.assertEqual(health_report(self.root)['background_processing_health'], 'DEGRADED')

    def test_processed_marker_without_authoritative_decision_is_not_completion(self):
        from test_candidate_pipeline import evaluation
        from pti.candidate_pipeline import persist_candidate, stalled_candidates
        item = evaluation(7)
        self.db.upsert_repository(RepositoryRecord(7, item.candidate.name, item.candidate.url))
        persist_candidate(self.db, item, 'scan')
        with self.db._connect() as connection:
            connection.execute("UPDATE canonical_candidates SET screened_at='2000-01-01T00:00:00Z'")
        path = self.root / 'chancellor_pending/old.processed.json'
        path.write_text(json.dumps({'repository_identity': {'github_repository_id': 7}}))
        self.assertEqual(len(stalled_candidates(self.root)), 1)

    def test_orphaned_packet_is_not_silently_healthy(self):
        from pti.health import health_report
        path = self.root / 'chancellor_pending/orphan.json'
        path.write_text(json.dumps({'status': 'PENDING_CODEX_REVIEW', 'repository_identity': {'github_repository_id': 555}}))
        with patch('pti.health._task', return_value={'name': 'task', 'last_result': '0'}):
            result = health_report(self.root)
        self.assertEqual(result['background_processing_health'], 'DEGRADED')
        self.assertEqual(result['queue_inventory'][0]['classification'], 'ORPHANED_STATE')
        from pti.stage_b import runner_exit_code
        recovered = run_stage_b(self.root)
        self.assertEqual(recovered['codex_invocations'], 0)
        self.assertEqual(runner_exit_code(recovered), 1)

    @unittest.skipUnless(shutil.which('powershell'), 'Windows scheduler wrapper')
    def test_real_wrapper_preserves_no_work_and_engineering_exit_semantics(self):
        wrapper = Path(__file__).resolve().parents[1] / 'run_scheduled_chancellor.ps1'
        shutil.copy2(wrapper, self.root / wrapper.name)
        (self.root / 'scripts').mkdir(exist_ok=True)
        shutil.copy2(wrapper.parent / 'scripts/scheduled_runtime.ps1', self.root / 'scripts/scheduled_runtime.ps1')
        (self.root / 'run_scheduled_activation.ps1').write_text('exit 0')
        # Hosted runners and developer machines can have multiple interpreters.
        # Put an inert second match last to exercise PATH ordering in PowerShell.
        extra = self.root / 'second-python'
        extra.mkdir()
        (extra / 'pythonw.exe').touch()
        env = {**os.environ, 'PATH': os.environ['PATH'] + os.pathsep + str(extra)}
        for status, code, expected in [('CHANCELLOR_SUCCESS_NO_PENDING', 0, 0), ('CHANCELLOR_SUCCESS_NO_WORK', 0, 0),
                ('CHANCELLOR_NOT_EVALUATED', 1, 1), ('INVALID', 0, 1)]:
            (self.root / 'run.py').write_text(f'import json\nprint(json.dumps({{"status": {status!r}, "run_id": "fixture"}}))\nraise SystemExit({code})\n')
            result = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-File', str(self.root / wrapper.name), '-Limit', '1'],
                                    cwd=self.root, env=env, capture_output=True, timeout=30,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if result.returncode != expected:
                log = self.root / 'state/background-runner.jsonl'
                last = log.read_text(encoding='utf-8-sig').splitlines()[-1] if log.is_file() else 'startup failed'
                self.fail(f'{status} expected exit {expected}, got {result.returncode}. {last}')
        records = [json.loads(line.lstrip('\ufeff')) for line in (self.root / 'state/background-runner.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertTrue(any(row['reason_code'] == 'RUNNER_COMPLETE' and row['process_exit'] == 0 for row in records))
        self.assertTrue(any(row['reason_code'] == 'STAGE_B_PROCESS_FAILURE' and row['process_exit'] == 1 for row in records))
