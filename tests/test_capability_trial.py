import json
import tempfile
import unittest
from pathlib import Path

from test_risk_policy import contract
from test_source_archive_review import archive


class CapabilityTrialTests(unittest.TestCase):
    def test_incomplete_activation_qualification_can_be_trial_eligible(self):
        from pti.capability_trial import assess_trial
        result = assess_trial(contract().to_dict(),
            {'fixed_provenance': True, 'entrypoint_reviewed': True, 'lock_verified': True,
             'qualification_state': 'LIMITED', 'maturity_evidence': ['public maintained source', 'official package']},
            {}, {'backend': True, 'dependency_build': True, 'public_egress': True})
        self.assertTrue(result['trial_eligible'])
        self.assertFalse(result['activation_eligible'])
        self.assertEqual(result['assurance_depth'], 'FOCUSED_CAPABILITY_PATH')

    def test_popularity_cannot_override_credentials_services_or_host_gate(self):
        from pti.capability_trial import assess_trial
        review = {'fixed_provenance': True, 'entrypoint_reviewed': True, 'lock_verified': True,
                  'maturity_evidence': ['many real users', 'official transparent source']}
        for changes in ({'credential_requirements': ['API_KEY']}, {'execution_mode': 'PERSISTENT_SERVICE'},
                        {'privilege': 'ADMIN'}, {'host_access': 'SELECTED_USER_FILES'},
                        {'data_sensitivity': 'SENSITIVE'}):
            result = assess_trial(contract(**changes).to_dict(), review, {},
                                  {'backend': True, 'dependency_build': True, 'public_egress': True})
            self.assertFalse(result['trial_eligible'])
            self.assertTrue(result['human_gate'])

    def test_independent_fact_and_missing_containment_block_trial(self):
        from pti.capability_trial import assess_trial
        review = {'fixed_provenance': True, 'entrypoint_reviewed': True, 'lock_verified': True}
        self.assertFalse(assess_trial(contract().to_dict(), review, {'human_gate': True},
            {'backend': True, 'dependency_build': True, 'public_egress': True})['trial_eligible'])
        self.assertFalse(assess_trial(contract().to_dict(), review, {}, {})['trial_eligible'])
        self.assertFalse(assess_trial(contract().to_dict(), review | {'entrypoint_reviewed': False}, {},
            {'backend': True, 'dependency_build': True, 'public_egress': True})['trial_eligible'])

    def test_unfamiliar_source_can_be_reviewed_without_popularity(self):
        from pti.capability_trial import assess_trial
        review = {'fixed_provenance': True, 'entrypoint_reviewed': True, 'lock_verified': True}
        controls = {'backend': True, 'dependency_build': True, 'public_egress': True}
        self.assertFalse(assess_trial(contract().to_dict(), review, {}, controls)['trial_eligible'])
        result = assess_trial(contract().to_dict(), review | {'expanded_entrypoint_review': True}, {}, controls)
        self.assertTrue(result['trial_eligible'])
        self.assertEqual(result['assurance_depth'], 'EXPANDED_ENTRYPOINT_REVIEW')

    def test_root_confined_parent_links_are_review_data_not_host_links(self):
        from pti.source_archive_review import inspect_source_archive
        result = inspect_source_archive(archive([('docs/link', '../README.md')]), allow_root_confined_parents=True)
        self.assertEqual(result['metadata_policy_result'], 'PASS')
        self.assertFalse(result['links_materialized'])
        self.assertEqual(result['symlinks'][0]['normalized_relationship'], 'repo/README.md')
        for target in ['../../outside', '/private', 'C:/private']:
            self.assertEqual(inspect_source_archive(archive([('link', target)]),
                allow_root_confined_parents=True)['metadata_policy_result'], 'REJECTED')

    def test_trial_receipt_replay_does_not_grant_adoption_or_change_history(self):
        import test_gap_engine as gt
        from pti.capability_trial import record_trial, latest_trial
        fixture = gt.GapEngineTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        gap = fixture.confirmed()
        fixture.review(gap['gap_id'], 7, gt.assessment())
        receipt = fixture.root / 'receipt.json'
        receipt.write_text(json.dumps({'status': 'SANDBOX_EVALUATED', 'outcome': 'NO_DELTA',
            'candidate_execution': True, 'cleanup': 'CONTAINER_DESTROYED',
            'filesystem_input_unchanged': True, 'artifact_cleanup': 'REMOVED'}), encoding='utf-8')
        a = record_trial(fixture.root, fixture.db, 7, gap['gap_id'], 'b' * 40, 'receipt.json')
        self.assertEqual(a, record_trial(fixture.root, fixture.db, 7, gap['gap_id'], 'b' * 40, 'receipt.json'))
        self.assertEqual(fixture.store.profile()['available'], 0)
        self.assertEqual(fixture.store.profile()['used'], 0)
        self.assertNotEqual(fixture.store.get(gap['gap_id'])['status'], 'FILLED')
        with fixture.db._connect() as c:
            self.assertEqual(latest_trial(c, 7)['outcome'], 'NO_DELTA')
            self.assertEqual(c.execute('SELECT count(*) FROM implementation_trials').fetchone()[0], 1)
            self.assertEqual(c.execute('SELECT count(*) FROM chancellor_decision_history').fetchone()[0], 1)
        receipt.write_text('tampered', encoding='utf-8')
        with fixture.db._connect() as c:
            self.assertEqual(latest_trial(c, 7)['outcome'], 'NO_DELTA')
        decision = json.loads(fixture.db.latest_chancellor_history(7)['decision_json'])
        fixture.db.record_chancellor_decision(7, decision, 'new-review.json', 'new-gap-scan')
        history = fixture.db.latest_chancellor_history(7)['id']
        fixture.store.record_review(gap['gap_id'], 7, history, gt.assessment())
        from pti.solution_qualification import gap_review_context
        with fixture.db._connect() as c:
            self.assertIsNone(gap_review_context(c, 7)['trial_observation'])

    def test_trial_receipt_cannot_reference_arbitrary_host_or_protected_path(self):
        from pti.capability_trial import record_trial
        with tempfile.TemporaryDirectory() as d:
            for path in ['../outside.json', 'D:/money/file.json']:
                with self.subTest(path=path), self.assertRaises(ValueError):
                    record_trial(Path(d), None, 7, 'gap', 'b'*40, path)

    def test_run_rejects_protected_database_before_connect_or_execution(self):
        from pti.capability_trial import run_trial
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as d:
            db = Mock(path=Path('D:/money/intelligence.db'))
            with self.assertRaises(ValueError):
                run_trial(Path(d), db, 7, 'gap', contract(), {}, Path(d)/'source', '{}', 7)
            db._connect.assert_not_called()
            # Reject an alias inside the project before opening an external database.
            from unittest.mock import patch
            root = Path(d).resolve()
            db = Mock(path=root/'linked.db')
            with patch('pti.protected_roots.check_writable',
                       side_effect=lambda target, *args: root if Path(target)==root else root/'other.db'):
                with self.assertRaisesRegex(ValueError, 'TRIAL_DATABASE_LINK_REJECTED'):
                    run_trial(root, db, 7, 'gap', contract(), {}, root/'source', '{}', 7)
            db._connect.assert_not_called()

    def test_high_risk_trial_never_prepares_or_runs_candidate(self):
        import test_gap_engine as gt
        from pti.capability_trial import run_trial
        from pti.secure_execution import SandboxRejected
        from unittest.mock import patch
        fixture = gt.GapEngineTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        gap = fixture.confirmed()
        fixture.review(gap['gap_id'], 7, gt.assessment())
        review = {'fixed_provenance': True, 'entrypoint_reviewed': True, 'lock_verified': True,
                  'maturity_evidence': ['official maintained release']}
        with patch('pti.secure_execution.DockerWSL2Backend') as backend, \
             patch('pti.tiered_execution.load_profile'), \
             patch('pti.policy_facts.implementation_facts', return_value={'human_gate': True}):
            with self.assertRaises(SandboxRejected):
                run_trial(fixture.root, fixture.db, 7, gap['gap_id'], contract(), review,
                          fixture.root/'source', '{}', 7)
            backend.return_value.prepare.assert_not_called()
            backend.return_value.run.assert_not_called()

    def test_old_database_has_no_trial_and_success_needs_execution_receipt(self):
        import sqlite3
        from pti.capability_trial import latest_trial, record_trial
        with sqlite3.connect(':memory:') as connection:
            self.assertIsNone(latest_trial(connection, 7))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'receipt.json').write_text(json.dumps({'status': 'SANDBOX_EVALUATED',
                'outcome': 'USEFUL_DELTA', 'candidate_execution': True}), encoding='utf-8')
            from unittest.mock import Mock
            db = Mock(path=root/'db')
            with self.assertRaisesRegex(ValueError, 'REAL_EXECUTION_AND_CLEANUP'):
                record_trial(root, db, 7, 'gap', 'b'*40, 'receipt.json')
            db._connect.assert_not_called()

    def test_trial_projection_is_observation_without_available_used_or_filled(self):
        from pti.human_library import project_human_library_item
        receipt = {'status':'SANDBOX_EVALUATED','outcome':'USEFUL_DELTA'}
        card = {'repository':'example/tool','activation_state':'QUARANTINE_READY',
                'gap_review_context':{'review_only':True,'qualification':{'qualification_state':'LIMITED'},
                                     'trial_observation':receipt}}
        result = project_human_library_item(card)
        self.assertEqual(result['trial_observation'], receipt)
        self.assertFalse(result['installed'])
        self.assertFalse(result['runnable'])
        self.assertFalse(result['safe_invocation_available'])
        self.assertEqual(result['processing_state'], 'NONE')
        card['gap_review_context']['trial_observation'] = receipt | {'outcome': 'MARGINAL'}
        marginal = project_human_library_item(card)
        self.assertEqual(marginal['human_category'], 'NOT_ADOPTED')
        self.assertIn('隔离试跑', marginal['classification_reason'])
        self.assertFalse(marginal['human_action_required'])
        self.assertFalse(marginal['installed'])

    def test_runtime_only_install_scope_is_explicit_and_bounded(self):
        from pti.tiered_execution import container_args, dependency_command
        spec = contract(dependency_scope='PRODUCTION', memory_mb=1024)
        self.assertIn('--omit=dev', dependency_command(spec))
        self.assertIn('--maxsockets=4', dependency_command(spec))
        self.assertNotIn('--omit=dev', dependency_command(contract()))
        minimal = dependency_command(contract(dependency_scope='PRODUCTION_NO_OPTIONAL'))
        self.assertIn('--omit=dev', minimal)
        self.assertIn('--omit=optional', minimal)
        self.assertNotIn('--omit=optional', dependency_command(spec))
        args = container_args(spec, 'fixture', spec.sandbox_image, Path('source'), Path('input'), build=True)
        self.assertIn('/home/node:rw,nosuid,nodev,size=512m,mode=1777', args)
        self.assertIn('--read-only', args)
        self.assertIn('ALL', args)
        self.assertIn('no-new-privileges=true', args)
        from pti.secure_execution import SandboxRejected
        with self.assertRaises(SandboxRejected):
            contract(dependency_scope='ARBITRARY')


if __name__ == '__main__':
    unittest.main()
