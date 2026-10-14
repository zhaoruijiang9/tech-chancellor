import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from pti.activation_worker import run_activation_worker, rollback_activation
from pti.execution_adapter import extract_reviewed_source
from pti.execution_adapter import validate_plan
from pti.secure_execution import SandboxRejected
from test_execution_adapter import fixture_candidate, FakeProvider
from test_risk_policy import contract


def npm_archive(script="require('fs').writeFileSync('/output/result.txt','KEEP\\n')", lifecycle=False):
    raw = io.BytesIO()
    package = {'name': 'synthetic-worker-fixture', 'version': '1.0.0', 'dependencies': {'minimist': '1.2.8'}}
    if lifecycle:
        package['scripts'] = {'postinstall': 'node -e "console.log(1)"'}
    with zipfile.ZipFile(raw, 'w') as archive:
        archive.writestr('fixture/README.md', '# Synthetic worker fixture')
        archive.writestr('fixture/package.json', json.dumps(package))
        archive.writestr('fixture/main.js', script)
    return raw.getvalue()


def risk_candidate(root, image='node@sha256:' + 'a'*64, **changes):
    db, store, plan = fixture_candidate(root, image)
    plan['execution'] = contract(sandbox_image=image, timeout_seconds=120, memory_mb=512, **changes).to_dict()
    (root/'state/secure_execution/plans/repo-7.json').write_text(json.dumps(plan))
    return db, store, plan


class RiskActivationIntegrationTests(unittest.TestCase):
    def test_exact_text_transform_requires_reviewed_bounded_v2_task(self):
        plan = {'execution': contract().to_dict(), 'target_capability': 'CODE_BLOCK_EXTRACTION',
                'evaluation': {'kind': 'BOUNDED_EXACT_TEXT_TRANSFORM', 'input_text': '```js\nlet a=1;\n```',
                               'expected_output': 'let a=1;\n', 'baseline_output': 'not extracted'}}
        self.assertEqual(validate_plan(plan)['evaluation']['kind'], 'BOUNDED_EXACT_TEXT_TRANSFORM')
        with self.assertRaises(SandboxRejected):
            validate_plan({**plan, 'target_capability': 'TRADING'})

    def test_exact_output_and_no_delta_gates(self):
        for output, baseline, outcome in (('KEEP\n', 'not transformed', 'SUCCEEDED'),
                                          ('KEEP\n', 'KEEP\n', 'FAILED_TERMINAL'),
                                          ('wrong', 'not transformed', 'BLOCKED_HUMAN')):
            with self.subTest(output=output, baseline=baseline), tempfile.TemporaryDirectory() as d:
                self.mocks(outputs={'result.txt': output})
                root = Path(d)
                db, store, plan = risk_candidate(root)
                store.upsert_capability('CODE_BLOCK_EXTRACTION', 'Code extraction', 'synthetic test')
                store.link_implementation_capability('impl:example/skill-index', 'CODE_BLOCK_EXTRACTION', 'COMPLEMENT', 'review')
                plan.update(target_capability='CODE_BLOCK_EXTRACTION', evaluation={
                    'kind': 'BOUNDED_EXACT_TEXT_TRANSFORM', 'input_text': '```text\nKEEP\n```',
                    'expected_output': 'KEEP\n', 'baseline_output': baseline})
                (root/'state/secure_execution/plans/repo-7.json').write_text(json.dumps(plan))
                result = run_activation_worker(root, db, provider=FakeProvider(npm_archive()))
                self.assertEqual(result[0]['status'], outcome, result)
                patch.stopall()

    def mocks(self, **changes):
        result = {'exit_code': 0, 'timed_out': False, 'outputs': {'result.txt': 'KEEP\n'},
                  'cleanup': 'CONTAINER_DESTROYED', 'filesystem_input_unchanged': True,
                  'artifact_cleanup': 'REMOVED', 'dependency_provenance': {'lock_verified': True}, **changes}
        backend = patch('pti.execution_adapter.DockerWSL2Backend').start()
        backend.return_value.run.return_value = result
        patch('pti.activation_worker.DockerWSL2Backend').start()
        patch('pti.activation_worker.load_profile', return_value=({}, {})).start()
        # This suite tests permission/provenance boundaries, not live LLM value.
        patch('pti.trial_semantics.compare_text',return_value={
            'status':'COMPLETE','value':'USEFUL','material_loss':False,
            'packet_digest':'unit-test-only','gain':'Declared synthetic cleanup'}).start()
        self.addCleanup(patch.stopall)
        return backend

    def test_tier_one_and_two_follow_existing_queue_and_never_used(self):
        for network in ('NONE', 'PUBLIC_EGRESS'):
            with self.subTest(network=network), tempfile.TemporaryDirectory() as d:
                self.mocks()
                root = Path(d)
                db, store, _ = risk_candidate(root, network_policy=network,
                    network_purpose='synthetic public text transformation benchmark')
                result = run_activation_worker(root, db, provider=FakeProvider(npm_archive()))
                self.assertEqual(result[0]['status'], 'SUCCEEDED', result)
                job = db.list_activation_queue()[0]
                saved = json.loads(job['contract_json'])
                self.assertEqual(saved['install_strategy'], 'CONTAINER_BUILD_IMMUTABLE_ARTIFACT')
                self.assertEqual(saved['risk_policy']['risk_tier'], 1 if network == 'NONE' else 2)
                self.assertNotIn('USED', [p['state'] for p in store.get_implementation('impl:example/skill-index')['personal_states']])
                self.assertEqual(rollback_activation(root, 7, job['id'], db=db)['status'], 'ROLLED_BACK')
                patch.stopall()

    def test_credentials_services_and_host_require_human_before_fetch(self):
        for changes in ({'credential_requirements': ['API_KEY']}, {'execution_mode': 'PERSISTENT_SERVICE'},
                        {'host_access': 'SELECTED_USER_FILES'}, {'privilege': 'ADMIN'},
                        {'data_sensitivity': 'SENSITIVE'}, {'dependency_mode': 'UNLOCKED'}):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as d:
                self.mocks()
                db, _, _ = risk_candidate(Path(d), **changes)
                provider = FakeProvider(npm_archive())
                result = run_activation_worker(Path(d), db, provider=provider)
                self.assertEqual(result[0]['status'], 'BLOCKED_HUMAN', result)
                self.assertEqual(provider.fetches, 0)
                patch.stopall()

    def test_missing_provenance_blocks_promotion(self):
        self.mocks(dependency_provenance={})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _, _ = risk_candidate(root)
            result = run_activation_worker(root, db, provider=FakeProvider(npm_archive()))
            self.assertEqual(result[0]['status'], 'BLOCKED_HUMAN', result)
            self.assertFalse((root/'managed_capabilities/repo-7/active.json').exists())

    def test_artifact_cleanup_failure_blocks_functional_pass(self):
        self.mocks(artifact_cleanup='FAILED')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _, _ = risk_candidate(root)
            result = run_activation_worker(root, db, provider=FakeProvider(npm_archive()))
            self.assertEqual(result[0]['reason'], 'ARTIFACT_CLEANUP_REQUIRED')

    def test_lifecycle_presence_is_disabled_pending_review_not_permanent_reject(self):
        with tempfile.TemporaryDirectory() as d:
            review = extract_reviewed_source(npm_archive(lifecycle=True), Path(d)/'source', contract().to_dict())
            self.assertEqual(review['lifecycle_classification'], 'DISABLED_PENDING_REVIEW')
        with tempfile.TemporaryDirectory() as d, self.assertRaises(SandboxRejected):
            extract_reviewed_source(npm_archive(lifecycle=True), Path(d)/'source')
