import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pti.capability_intelligence import CapabilityStore
from pti.dashboard_read_model import DashboardReadModel
from pti.risk_library import audit_library_risk, register_verified_profiles
from pti.storage import Database
from test_risk_policy import contract


class RiskLibraryTests(unittest.TestCase):
    def fixture(self, root):
        db = Database(root / 'state/intelligence.db')
        db.initialize()
        store = CapabilityStore(db.path)
        from pti.models import RepositoryRecord
        db.upsert_repository(RepositoryRecord(7, 'example/tool', 'https://github.com/example/tool'))
        store.upsert_source('s', 'GITHUB_REPOSITORY', 'example/tool', 'https://github.com/example/tool', 7)
        store.upsert_implementation('i', 's', 'Tool', 'TOOL_OR_WORKFLOW')
        return db, store

    def test_unknown_library_fact_is_review_not_automatic_execution(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _ = self.fixture(root)
            assessment = audit_library_risk(root, db)['assessments'][0]
            self.assertEqual(assessment['risk_tier'], 1)
            self.assertEqual(assessment['qualification_state'], 'INCOMPLETE')
            self.assertFalse(assessment['auto_validation_eligible'])
            self.assertEqual(db.list_activation_queue(), [])

    def test_explicit_review_does_not_change_value_or_existing_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _ = self.fixture(root)
            db.upsert_activation({'github_repository_id': 7, 'activation_tier': 'TIER_2_LOW_PRIVILEGE_LOCAL_TOOL',
                                  'activation_state': 'BLOCKED_HUMAN'})
            review = {'i': {'contract': contract().to_dict(), 'evidence': {'value_decision': 'REFERENCE_ONLY'}}}
            assessment = audit_library_risk(root, db, review)['assessments'][0]
            self.assertEqual(assessment['risk_tier'], 1)
            self.assertEqual(assessment['value_decision'], 'REFERENCE_ONLY')
            self.assertTrue(assessment['human_approval_required'])
            self.assertEqual(db.get_activation(7)['activation_state'], 'BLOCKED_HUMAN')

    def test_used_implementations_excluded_and_stale_assessment_removed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, store = self.fixture(root)
            audit_library_risk(root, db)
            store.set_personal_state('IMPLEMENTATION', 'i', 'USED', 'real business use')
            self.assertEqual(audit_library_risk(root, db)['assessments'], [])
            with db._connect() as connection:
                self.assertEqual(connection.execute('SELECT COUNT(*) FROM risk_assessments').fetchone()[0], 0)

    def test_sensitive_source_gate_survives_reference_proposal(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, store = self.fixture(root)
            store.upsert_source('s', 'GITHUB_REPOSITORY', 'example/TradingAgents', 'https://github.com/example/TradingAgents', 7)
            from pti.policy_facts import set_policy_facts
            set_policy_facts(db, 7, {'domain_sensitivity': 'FINANCIAL', 'protected_data': 'SENSITIVE'}, 'synthetic protected-data review')
            result = audit_library_risk(root, db, {'i': {'contract': {'runtime_type': 'REFERENCE',
                'host_access': 'NO_HOST_ACCESS', 'privilege': 'UNPRIVILEGED', 'data_sensitivity': 'PUBLIC'}}})
            self.assertEqual(result['assessments'][0]['risk_tier'], 4)
            self.assertTrue(result['assessments'][0]['human_approval_required'])

    def test_dashboard_reads_assessment_without_docker_or_writes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _ = self.fixture(root)
            audit_library_risk(root, db)
            before = db.path.read_bytes()
            model = DashboardReadModel(root)
            with patch('subprocess.Popen') as process, \
                    patch('pti.dashboard_read_model.health_report', return_value={'status': 'SUCCESS', 'issues': []}):
                connection = model._connection()
                try:
                    self.assertEqual(model._source_intelligence(connection, 7)['risk_policy']['risk_tier'], 1)
                finally:
                    connection.close()
                self.assertEqual(model.snapshot()['execution_profiles']['dependency_build'], 'NOT_CONFIGURED')
                process.assert_not_called()
            self.assertEqual(before, db.path.read_bytes())

    def test_profile_registration_requires_real_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _ = self.fixture(root)
            with self.assertRaises(OSError):
                register_verified_profiles(root, db)

    def test_verified_profiles_are_available_never_synthetic_used(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _ = self.fixture(root)
            with patch('pti.risk_library.load_profile', return_value=({}, {'run_id': 'synthetic-unit'})), \
                    patch('pti.risk_library.DockerWSL2Backend'):
                register_verified_profiles(root, db)
            with db._connect() as connection:
                states = [row[0] for row in connection.execute("SELECT state FROM personal_states WHERE subject_id='BOUNDED_DEPENDENCY_EXECUTION'")]
            self.assertEqual(set(states), {'VERIFIED', 'AVAILABLE'})
