import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pti.secure_execution import (ExecutionContract, SandboxRejected, DockerWSL2Backend,
                                  secure_execution_status, REQUIRED_CHECKS, register_verified_backend)


IMAGE = 'busybox@sha256:' + 'a' * 64


class SecureExecutionTests(unittest.TestCase):
    def spec(self, **changes):
        return ExecutionContract.from_dict({
            'sandbox_backend': 'DOCKER_WSL2_LINUX', 'sandbox_image': IMAGE,
            'source_pin': 'b' * 40, 'runtime_type': 'CLI',
            'command': ['/bin/sh', '/candidate/main.sh'],
            'expected_outputs': ['result.txt'], **changes})

    def test_contract_roundtrip_and_conservative_defaults(self):
        spec = self.spec()
        self.assertEqual(ExecutionContract.from_dict(spec.to_dict()), spec)
        self.assertEqual(spec.network_policy, 'NONE')
        self.assertEqual(spec.timeout_seconds, 30)

    def test_rejects_floating_image(self):
        with self.assertRaises(SandboxRejected):
            self.spec(sandbox_image='busybox:latest')

    def test_rejects_unpinned_source(self):
        with self.assertRaises(SandboxRejected):
            self.spec(source_pin='main')

    def test_rejects_network(self):
        with self.assertRaises(SandboxRejected):
            self.spec(network_policy='HOST')

    def test_rejects_credentials_and_arbitrary_mounts(self):
        for extra in ({'environment': {'GH_TOKEN': 'synthetic'}}, {'mounts': ['C:/ProtectedProject']},
                      {'privileged': True}, {'docker_socket': True}, {'service_behavior': 'DAEMON'}):
            with self.subTest(extra=extra), self.assertRaises(SandboxRejected):
                self.spec(**extra)

    def test_rejects_invalid_outputs_and_runtime(self):
        for changes in ({'expected_outputs': ['../secret']}, {'expected_outputs': ['/etc/passwd']},
                        {'expected_outputs': ['nested/file']}, {'runtime_type': 'MCP'},
                        {'command': []}, {'command': ['x' * 2000]}):
            with self.subTest(changes=changes), self.assertRaises(SandboxRejected):
                self.spec(**changes)

    def test_rejects_unbounded_resources(self):
        for changes in ({'timeout_seconds': 0}, {'timeout_seconds': 10000}, {'memory_mb': 4096},
                        {'pids_limit': 0}, {'cpus': 100}, {'timeout_seconds': True}):
            with self.subTest(changes=changes), self.assertRaises(SandboxRejected):
                self.spec(**changes)

    def test_fresh_install_is_unconfigured_without_docker_call(self):
        with tempfile.TemporaryDirectory() as d, patch('subprocess.Popen') as popen:
            self.assertEqual(secure_execution_status(d)['status'], 'UNCONFIGURED')
            with self.assertRaises(SandboxRejected):
                DockerWSL2Backend(d)
            popen.assert_not_called()

    def test_host_environment_is_stripped(self):
        with patch.dict('os.environ', {'GH_TOKEN': 'fake', 'OPENAI_API_KEY': 'fake',
                                      'SSH_AUTH_SOCK': 'fake', 'PATH': 'unsafe'}, clear=False):
            env = DockerWSL2Backend.client_environment(Path('isolated-config'))
        self.assertFalse({'GH_TOKEN', 'OPENAI_API_KEY', 'SSH_AUTH_SOCK'} & env.keys())
        self.assertEqual(env['DOCKER_CONFIG'], str(Path('isolated-config')))
        self.assertNotEqual(env['PATH'], 'unsafe')

    def test_python_runtime_reuses_verified_pin_and_retries_preparation_without_candidate_execution(self):
        from pti.common_runtime import PYTHON_TAG, RuntimeUnavailable, prepare_python, registered_python
        image = 'python@sha256:' + 'c' * 64
        observed = {'version': '3.11.17', 'uid': 65534, 'network': 'NONE'}
        receipt = {'status': 'READY', 'official_tag': PYTHON_TAG, 'image': image, 'python': observed,
                   'backend': 'synthetic-backend', 'verification': {'sandbox_image': image, 'exit_code': 0,
                       'cleanup': 'CONTAINER_DESTROYED', 'filesystem_input_unchanged': True,
                       'outputs': {'runtime.json': json.dumps(observed)}}}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'state').mkdir()
            path = root / 'state/python-runtime.local.json'
            path.write_text(json.dumps(receipt), encoding='utf-8')
            backend = Mock(proof={'backend': 'synthetic-backend'})
            backend._call.return_value = (0, '', '')
            self.assertEqual(prepare_python(root, backend), receipt)
            backend._call.assert_called_once_with('image', 'inspect', image, check=False)
            backend.run.assert_not_called()

            backend._call.reset_mock()
            backend._call.side_effect = [(1, '', 'missing'), SandboxRejected('registry unavailable')]
            with self.assertRaisesRegex(RuntimeUnavailable, 'RUNTIME_UNAVAILABLE'):
                prepare_python(root, backend)
            self.assertEqual(backend._call.call_args.args, ('pull', image))
            backend.run.assert_not_called()
            self.assertEqual(json.loads(path.read_text()), receipt)

            receipt['verification']['sandbox_image'] = IMAGE
            path.write_text(json.dumps(receipt), encoding='utf-8')
            with self.assertRaisesRegex(SandboxRejected, 'PYTHON_RUNTIME_RECEIPT_INVALID'):
                registered_python(root, backend.proof)

    def test_profile_has_only_readonly_inputs_and_bounded_tmpfs_output(self):
        backend = object.__new__(DockerWSL2Backend)
        args = backend.create_arguments(self.spec(), 'test', Path('scope/source'), Path('scope/input'))
        joined = ' '.join(args)
        for flag in ('--read-only', '--network none', '--cap-drop ALL', '--user 65534:65534',
                     '--security-opt no-new-privileges=true', '--pids-limit 32', '--cpus 0.5'):
            self.assertIn(flag, joined)
        mounts = [args[i+1] for i, arg in enumerate(args) if arg == '--mount']
        self.assertEqual(len(mounts), 2)
        self.assertTrue(all(m.endswith(',readonly') for m in mounts))
        self.assertIn('/output:rw', joined)
        self.assertNotIn('--privileged', args)
        self.assertNotIn('--pid', args)

    def test_verification_receipt_cannot_be_a_mock_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'state').mkdir()
            (root/'state/secure_execution.local.json').write_text(json.dumps({
                'docker_path': str(root/'docker.exe'), 'approved_images': [IMAGE],
                'verification_sha256': 'a'*64}))
            (root/'state/containment-evidence.json').write_text('{"phase_c":"PASS"}')
            self.assertEqual(secure_execution_status(root)['status'], 'NOT_VERIFIED')

    def receipt_fixture(self, root):
        # Synthetic receipt is for parser unit tests only, never host qualification.
        (root/'state').mkdir()
        proof = {'phase_c': 'PASS_VERIFIED_FOR_BOUNDED_EVALUATION',
                 'fixture_checks': ['PASS:'+c for c in REQUIRED_CHECKS],
                 'observed_process_ids_removed': [999], 'host_service_scheduler_path_check': 'PASS_UNCHANGED_INVENTORY',
                 'fixture_exit_code': 0, 'background_children_observed': True, 'timeout_observed': True,
                 'timeout_cleanup': 'PASS_CONTAINER_REMOVED_WITH_CHILDREN', 'host_secret_unchanged': True,
                 'residual_container_check': 'PASS', 'secret_sentinel_removed': True,
                 'd_money_accessed': False, 'd_money_mounted': False, 'd_money_container_paths_visible': False,
                 'image_digest': IMAGE}
        raw = json.dumps(proof).encode()
        (root/'state/containment-evidence.json').write_bytes(raw)
        config = {'docker_path': str(root/'missing/docker.exe'), 'approved_images': [IMAGE],
                  'verification_sha256': hashlib.sha256(raw).hexdigest()}
        (root/'state/secure_execution.local.json').write_text(json.dumps(config))
        return config

    def test_qualified_receipt_does_not_claim_engine_health_and_missing_cli_blocks(self):
        with tempfile.TemporaryDirectory() as d, patch('subprocess.Popen') as popen:
            root = Path(d)
            self.receipt_fixture(root)
            status = secure_execution_status(root)
            self.assertEqual(status['status'], 'VERIFIED_RECEIPT')
            self.assertEqual(status['runtime_health'], 'CHECKED_AT_EXECUTION')
            with self.assertRaisesRegex(SandboxRejected, 'DOCKER_EXECUTABLE_UNAVAILABLE'):
                DockerWSL2Backend(root)
            popen.assert_not_called()

    def test_dashboard_compares_engine_to_receipt_without_starting_it(self):
        from pti.runtime_probe import observed_execution_status
        with tempfile.TemporaryDirectory() as d, patch('subprocess.Popen') as process:
            root = Path(d).resolve()
            client = root / "docker.exe"
            client.touch()
            config = self.receipt_fixture(root)
            config['docker_path'] = str(client)
            evidence = root / 'state/containment-evidence.json'
            receipt = json.loads(evidence.read_bytes())
            receipt["backend"] = {"ServerVersion": "29", "KernelVersion": "6-WSL2"}
            evidence.write_bytes(json.dumps(receipt).encode())
            config['verification_sha256'] = hashlib.sha256(evidence.read_bytes()).hexdigest()
            (root / 'state/secure_execution.local.json').write_text(json.dumps(config))
            info = dict(receipt["backend"], OSType="linux", MemoryLimit=True, PidsLimit=True, CpuCfsQuota=True)

            def report(**updates):
                probe = {"status": "RUNNING", "engine": dict(info, **updates)}
                return observed_execution_status(root, docker=probe)["runtime_health"]

            with patch('pti.runtime_probe.shutil.which', return_value=str(client)):
                self.assertEqual(report(), "ENGINE_MATCH")
                self.assertEqual(report(ServerVersion="30"), "BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST")
                self.assertEqual(report(KernelVersion="7-WSL2"), "BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST")
                self.assertEqual(report(OSType="windows"), "WSL2_LINUX_BACKEND_REQUIRED")
                self.assertEqual(report(PidsLimit=False), "RESOURCE_LIMIT_SUPPORT_REQUIRED")
                self.assertEqual(observed_execution_status(root, docker={"status": "RUNNING"})["runtime_health"],
                                 "ENGINE_UNCONFIRMED")
            with patch('pti.runtime_probe.shutil.which', return_value=None):
                self.assertEqual(report(), "CLIENT_UNCONFIRMED")
            process.assert_not_called()
            self.assertFalse((root / 'state/secure_execution/docker-config').exists())

    def test_untested_image_cannot_be_added_to_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = self.receipt_fixture(root)
            config['approved_images'].append('busybox@sha256:'+'c'*64)
            (root/'state/secure_execution.local.json').write_text(json.dumps(config))
            self.assertEqual(secure_execution_status(root)['status'], 'NOT_VERIFIED')

    def test_explicit_registration_updates_fresh_db_without_real_use_claim(self):
        from pti.storage import Database
        from pti.capability_intelligence import CapabilityStore
        with tempfile.TemporaryDirectory() as d, patch('pti.secure_execution.DockerWSL2Backend') as mocked:
            db = Database(Path(d)/'state/intelligence.db')
            db.initialize()
            cap = 'SECURE_THIRD_PARTY_EXECUTION_SANDBOX'
            store = CapabilityStore(db.path)
            store.upsert_capability(cap, 'sandbox', 'gap')
            store.set_personal_state('CAPABILITY', cap, 'MISSING_CAPABILITY', 'unit-fixture')
            mocked.return_value.proof = {'run_id': 'unit-test-only'}
            register_verified_backend(d, db)
            with db._connect() as c:
                states = {r[0] for r in c.execute('SELECT state FROM personal_states WHERE subject_id=?', (cap,))}
            self.assertEqual(states, {'VERIFIED', 'AVAILABLE'})


if __name__ == '__main__':
    unittest.main()
