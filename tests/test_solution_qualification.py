import hashlib
import json
import sqlite3
import unittest
from unittest.mock import patch
import zipfile

import test_gap_engine as gap_tests
from test_risk_policy import contract
from pti.gap_discovery import activate_selected_for_gap
from pti.human_library import project_human_library_item
from pti.solution_qualification import record_qualification, gap_review_context, latest_qualification
from pti.storage import Database


class SolutionQualificationTests(unittest.TestCase):
    setUp = gap_tests.GapEngineTests.setUp
    gap = gap_tests.GapEngineTests.gap
    confirmed = gap_tests.GapEngineTests.confirmed
    review = gap_tests.GapEngineTests.review
    activate = gap_tests.GapEngineTests.activate

    def fixture(self, state='REJECTED', **changes):
        gap = self.confirmed()
        name = self.review(gap['gap_id'], 7, gap_tests.assessment())
        self.store.select_best(gap['gap_id'])
        file = self.root / 'source.zip'
        with zipfile.ZipFile(file, 'w') as archive:
            archive.writestr('tool7-' + 'b' * 40 + '/README.md', 'Synthetic source; no candidate execution')
        review = {'gap_id': gap['gap_id'], 'scope': 'OFFLINE_READ_ONLY_CLI',
                  'source_pin': 'b' * 40, 'qualification_state': state,
                  'license_result': 'VERIFIED', 'dependency_result': 'VERIFIED', 'source_review_result': 'PASS',
                  'source_provenance': {'repository': name,
                    'url': 'https://codeload.github.com/' + name + '/zip/' + 'b' * 40,
                    'archive_path': 'source.zip', 'archive_sha256': hashlib.sha256(file.read_bytes()).hexdigest()},
                  'evidence_files': [{'path': 'source.zip', 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}],
                  'contract': contract().to_dict(), 'risk_evidence': {'source_reviewed': True, 'lock_verified': True},
                  'controls': {'backend': True, 'dependency_build': True, 'public_egress': True},
                  'findings': ['Synthetic package failed the bounded source entry point'], **changes}
        return gap, review

    def test_qualification_replay_is_append_only_and_has_no_adoption_effect(self):
        gap, review = self.fixture('QUALIFIED')
        first = record_qualification(self.root, self.db, 7, review)
        second = record_qualification(self.root, self.db, 7, review)
        self.assertEqual(first, second)
        self.assertTrue(first['auto_validation_eligible'])
        self.assertEqual(self.store.profile()['available'], 0)
        self.assertEqual(self.store.profile()['used'], 0)
        self.assertNotEqual(self.store.get(gap['gap_id'])['status'], 'FILLED')
        changed = record_qualification(self.root, self.db, 7, {**review, 'qualification_state': 'LIMITED'})
        self.assertNotEqual(first['record_id'], changed['record_id'])
        with self.db._connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM implementation_qualifications').fetchone()[0], 2)
            self.assertEqual(c.execute('SELECT count(*) FROM chancellor_decision_history').fetchone()[0], 1)

    def test_failed_qualification_blocks_activation_before_postprocess_and_reopens_gap(self):
        gap, review = self.fixture()
        record_qualification(self.root, self.db, 7, review)
        with patch('pti.activation_runtime.postprocess_semantic_decision') as process, \
                patch('pti.activation_worker.run_activation_worker') as worker:
            result = activate_selected_for_gap(self.root, gap['gap_id'])
            self.assertEqual(result['status'], 'SOLUTION_QUALIFICATION_BLOCKED')
            self.assertFalse(result['activation_attempted'])
            process.assert_not_called()
            worker.assert_not_called()
        after = self.store.get(gap['gap_id'])
        self.assertEqual(after['status'], 'CANDIDATES_FOUND')
        self.assertIsNone(after['selected_repository_id'])
        self.assertIsNone(self.store.select_best(gap['gap_id']))
        with self.db._connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM gap_selections').fetchone()[0], 1)

    def test_tampered_source_license_dependency_and_provenance_block_qualification(self):
        _, review = self.fixture('QUALIFIED')
        for change in ({'license_result': 'CONFLICTING'}, {'dependency_result': 'INCOMPLETE'},
                       {'source_review_result': 'REJECTED'}, {'source_provenance': {}},
                       {'risk_evidence': {'unknown_behaviors': ['installer']}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record_qualification(self.root, self.db, 7, review | change)
        (self.root / 'source.zip').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'INTEGRITY_FAILURE'):
            record_qualification(self.root, self.db, 7, review)

    def test_reference_qualification_cannot_override_real_sensitive_or_service_gate(self):
        from pti.policy_facts import set_policy_facts
        for facts, tier in (({'service_persistence': 'PERSISTENT'}, 3),
                            ({'credential_requirements': ['API_KEY']}, 3),
                            ({'host_access': 'SENSITIVE'}, 4)):
            with self.subTest(facts=facts):
                gap, review = self.fixture('QUALIFIED')
                set_policy_facts(self.db, 7, facts, 'synthetic independent authoritative gate')
                result = record_qualification(self.root, self.db, 7, review)
                self.assertEqual(result['risk_policy']['risk_tier'], tier)
                self.assertTrue(result['human_gate'])
                self.assertFalse(result['auto_validation_eligible'])

    def test_nonselected_side_effect_is_review_only_but_independent_gate_survives(self):
        gap, _ = self.fixture()
        self.review(gap['gap_id'], 8, gap_tests.assessment())
        self.db.upsert_activation({'github_repository_id': 8, 'activation_tier': 'TIER_2_EXECUTABLE_CODE',
                                  'activation_state': 'BLOCKED_HUMAN', 'notes': 'HUMAN_GATE'})
        with self.db._connect() as c:
            context = gap_review_context(c, 8)
        card = {'repository': 'example/tool8', 'activation_state': 'BLOCKED_HUMAN', 'gap_review_context': context}
        before = self.db.get_activation(8)
        projected = project_human_library_item(card)
        self.assertEqual(projected['human_category'], 'WATCHLIST')
        self.assertFalse(projected['human_action_required'])
        self.assertEqual(before, self.db.get_activation(8))
        from pti.policy_facts import set_policy_facts
        set_policy_facts(self.db, 8, {'credential_requirements': ['API_KEY']}, 'independent credential requirement')
        with self.db._connect() as c:
            card['gap_review_context'] = gap_review_context(c, 8)
        self.assertEqual(project_human_library_item(card)['human_category'], 'HUMAN_DECISION')

    def test_review_alone_does_not_project_running_validation(self):
        gap, _ = self.fixture()
        self.review(gap['gap_id'], 8, gap_tests.assessment(risk=1))
        with self.db._connect() as c:
            context = gap_review_context(c, 8)
        card = {'repository': 'example/tool8', 'activation_state': 'QUARANTINE_READY', 'gap_review_context': context}
        result = project_human_library_item(card)
        self.assertEqual(result['processing_state'], 'NONE')
        self.assertEqual(result['activation_state'], 'REVIEW_ONLY')

    def test_actual_available_is_not_hidden_or_gap_closed_by_review_projection(self):
        gap, review = self.fixture('QUALIFIED')
        record_qualification(self.root, self.db, 7, review)
        self.activate(7, 'example/tool7')
        self.assertEqual(self.store.reconcile_solution(gap['gap_id'])['status'], 'SOLUTION_AVAILABLE')
        with self.db._connect() as c:
            context = gap_review_context(c, 7)
        self.assertEqual(project_human_library_item({'repository': 'example/tool7', 'activation_state': 'TRIAL_ENABLED',
            'gap_review_context': context})['human_category'], 'USABLE')
        self.assertEqual(self.store.profile()['used'], 0)

    def test_fresh_and_prequalification_database_compatibility(self):
        old = self.root / 'legacy.db'
        c = sqlite3.connect(old)
        self.assertIsNone(latest_qualification(c, 7))
        self.assertEqual(gap_review_context(c, 7), {})
        c.close()
        db = Database(old)
        db.initialize()
        db.initialize()
        with db._connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM implementation_qualifications').fetchone()[0], 0)

    def test_material_new_review_invalidates_stale_qualification_without_history_loss(self):
        gap, review = self.fixture()
        record_qualification(self.root, self.db, 7, review)
        from pti.chancellor_contract import REQUIRED_FIELDS
        decision = {key: 'New inspected source evidence' for key in REQUIRED_FIELDS}
        decision.update(ACTION='USER_REVIEW_RECOMMENDED', BEST_ROUTE='AI_AGENT')
        self.db.record_chancellor_decision(7, decision, 'new-source-evidence.json', 'new-scan')
        with self.db._connect() as c:
            history = c.execute('SELECT max(id) FROM chancellor_decision_history').fetchone()[0]
        self.store.record_review(gap['gap_id'], 7, history, gap_tests.assessment())
        with self.db._connect() as c:
            self.assertIsNone(gap_review_context(c, 7)['qualification'])
            self.assertEqual(c.execute('SELECT count(*) FROM implementation_qualifications').fetchone()[0], 1)
        self.assertIsNotNone(self.store.select_best(gap['gap_id']))

    def test_evidence_path_cannot_escape_project_or_use_protected_root(self):
        _, review = self.fixture()
        for path in ('../outside', 'D:/money/anything'):
            bad = review | {'evidence_files': [{'path': path, 'sha256': '0' * 64}]}
            with self.subTest(path=path), self.assertRaises(ValueError):
                record_qualification(self.root, self.db, 7, bad)

    def test_archive_from_different_revision_is_not_provenance(self):
        _, review = self.fixture()
        file = self.root / 'source.zip'
        with zipfile.ZipFile(file, 'w') as archive:
            archive.writestr('tool7-' + 'a' * 40 + '/README.md', 'Different revision')
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        review['source_provenance']['archive_sha256'] = digest
        review['evidence_files'][0]['sha256'] = digest
        with self.assertRaisesRegex(ValueError, 'IDENTITY_MISMATCH'):
            record_qualification(self.root, self.db, 7, review)

    def test_selection_replay_with_no_eligible_solution_withdraws_stale_selection(self):
        gap, review = self.fixture()
        record_qualification(self.root, self.db, 7, review)
        self.assertIsNone(self.store.select_best(gap['gap_id']))
        self.assertIsNone(self.store.get(gap['gap_id'])['selected_repository_id'])
        self.assertEqual(self.store.get(gap['gap_id'])['status'], 'CANDIDATES_FOUND')

    def test_metadata_review_cannot_qualify_symlink_archive_for_existing_executor(self):
        from test_source_archive_review import archive
        for target in ('docs/base.md', '../outside'):
            with self.subTest(target=target):
                _, review = self.fixture('QUALIFIED')
                payload = archive([('AGENTS.md', target)], root='tool7-' + 'b' * 40)
                file = self.root / 'source.zip'
                file.write_bytes(payload)
                digest = hashlib.sha256(file.read_bytes()).hexdigest()
                review['source_provenance']['archive_sha256'] = digest
                review['evidence_files'][0]['sha256'] = digest
                with self.assertRaisesRegex(ValueError, 'EXECUTABLE_SOURCE_SYMLINK_REJECTED'):
                    record_qualification(self.root, self.db, 7, review)
                rejected = record_qualification(self.root, self.db, 7, review | {'qualification_state': 'REJECTED'})
                self.assertEqual(rejected['source_archive_inspection']['materialization_result'], 'REJECT_SYMLINK')
                self.assertFalse(rejected['auto_validation_eligible'])
                self.assertEqual(self.store.profile()['available'], 0)


if __name__ == '__main__':
    unittest.main()
