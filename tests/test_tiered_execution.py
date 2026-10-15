import base64
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from pti.dependency_build import npm_provenance
from pti.secure_execution import DockerWSL2Backend, SandboxRejected
from pti.tiered_execution import artifact_context, container_args, profile_status
from test_risk_policy import contract


class TieredExecutionTests(unittest.TestCase):
    def fixture(self, root, **changes):
        (root / 'package.json').write_text(json.dumps({'name': 'fixture', 'dependencies': {'minimist': '1.2.8'}}))
        package = {'version': '1.2.8', 'resolved': 'https://registry.npmjs.org/minimist/-/minimist-1.2.8.tgz',
                   'integrity': 'sha512-' + base64.b64encode(bytes(64)).decode(), **changes}
        (root / 'package-lock.json').write_text(json.dumps({'lockfileVersion': 3, 'packages': {
            '': {'dependencies': {'minimist': '1.2.8'}}, 'node_modules/minimist': package}}))

    def test_lock_provenance_and_lifecycle_disable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.fixture(root, hasInstallScript=True)
            result = npm_provenance(root)
            self.assertTrue(result['lock_verified'])
            self.assertIn('--ignore-scripts', result['install_command'])
            self.assertEqual(result['lifecycle_classification'], 'DISABLED_PENDING_REVIEW')
            self.assertEqual(result['dependencies'][0]['version'], '1.2.8')

    def test_no_lock_gits_local_links_and_bad_integrity_require_review(self):
        for changes in ({'resolved': 'file:../local'}, {'resolved': 'git+https://github.com/x/y'},
                        {'resolved': 'http://registry.npmjs.org/x'}, {'integrity': 'sha1-old'},
                        {'link': True}, {'version': '*'}):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                self.fixture(root, **changes)
                with self.assertRaises(SandboxRejected):
                    npm_provenance(root)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.fixture(root)
            with self.assertRaisesRegex(SandboxRejected, 'NO_LOCK'):
                npm_provenance(root, 'UNLOCKED')

    def test_manifest_lock_mismatch_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.fixture(root)
            (root / 'package.json').write_text('{"dependencies":{"minimist":"2.0.0"}}')
            with self.assertRaises(SandboxRejected):
                npm_provenance(root)

    def test_build_and_runtime_have_no_writable_host_mounts(self):
        for build in (True, False):
            args = container_args(contract(), 'fixture', 'node@sha256:' + 'a'*64,
                                  Path('source'), Path('input'), build=build)
            self.assertIn('--read-only', args)
            self.assertIn('none', args)
            self.assertIn('65534:65534', args)
            mounts = [args[i+1] for i, x in enumerate(args) if x == '--mount']
            self.assertEqual(len(mounts), 2)
            self.assertTrue(all(x.endswith(',readonly') for x in mounts))
            self.assertEqual(any('/home/node:rw' in x for x in args), build)

    def test_artifact_traversal_devices_and_escaping_symlinks_rejected(self):
        for name, kind, link in (('../escape', tarfile.REGTYPE, ''),
                                 ('a//b', tarfile.REGTYPE, ''), ('././alias', tarfile.REGTYPE, ''),
                                 ('dev', tarfile.CHRTYPE, ''), ('link', tarfile.SYMTYPE, '../../secret'),
                                 ('link', tarfile.SYMTYPE, '..')):
            with self.subTest(name=name):
                raw = io.BytesIO()
                with tarfile.open(fileobj=raw, mode='w') as archive:
                    member = tarfile.TarInfo(name)
                    member.type, member.linkname = kind, link
                    archive.addfile(member)
                with self.assertRaises(SandboxRejected):
                    artifact_context(raw.getvalue(), 'node@sha256:' + 'a'*64)

    def test_trusted_dockerfile_does_not_execute_candidate_dockerfile(self):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode='w') as archive:
            info = tarfile.TarInfo('Dockerfile')
            payload = b'RUN dangerous'
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        result = artifact_context(raw.getvalue(), 'node@sha256:' + 'a'*64)
        with tarfile.open(fileobj=io.BytesIO(result)) as archive:
            text = archive.extractfile('Dockerfile').read().decode()
            self.assertNotIn('RUN', text)
            self.assertIn('COPY --chown', text)
            self.assertEqual(archive.extractfile('artifact/Dockerfile').read(), b'RUN dangerous')

    def test_native_release_size_still_has_a_single_file_bound(self):
        from pti.tiered_execution import ARTIFACT_FILE_LIMIT
        member = tarfile.TarInfo('native')
        member.size = ARTIFACT_FILE_LIMIT + 1
        raw = member.tobuf() + b'\0' * 1024
        with self.assertRaises(SandboxRejected):
            artifact_context(raw, 'node@sha256:' + 'a'*64)

    def test_reviewed_speech_allowance_is_exact_and_does_not_raise_global_bound(self):
        import hashlib
        from pti.tiered_execution import SCRYBE_SOURCE
        payload=b'fixed public model';raw=io.BytesIO()
        with tarfile.open(fileobj=raw,mode='w') as archive:
            member=tarfile.TarInfo('model/ggml-tiny.bin');member.size=len(payload)
            archive.addfile(member,io.BytesIO(payload))
        image='python@sha256:'+'a'*64
        with patch('pti.tiered_execution.ARTIFACT_FILE_LIMIT',4),patch('pti.tiered_execution.SCRYBE_MODEL',
                ('model/ggml-tiny.bin',len(payload),hashlib.sha256(payload).hexdigest())):
            with self.assertRaises(SandboxRejected):artifact_context(raw.getvalue(),image)
            self.assertTrue(artifact_context(raw.getvalue(),image,speech_source=SCRYBE_SOURCE))
            with self.assertRaises(SandboxRejected):artifact_context(raw.getvalue(),image,speech_source=(7,'b'*40))
            with patch('pti.tiered_execution.SCRYBE_MODEL',('model/ggml-tiny.bin',len(payload),'0'*64)):
                with self.assertRaisesRegex(SandboxRejected,'DIGEST'):
                    artifact_context(raw.getvalue(),image,speech_source=SCRYBE_SOURCE)

    def test_python_public_profile_requires_registered_image_without_dependency_build(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from pti.tiered_execution import _run_tiered
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);workspace=root/'state/secure_execution/runs/one';workspace.mkdir(parents=True)
            backend=SimpleNamespace(root=root,proof={},health=Mock())
            for runtime in (None,{'image':'python@sha256:'+'c'*64}):
                with patch('pti.tiered_execution.load_profile',return_value=({'node_image':'node@sha256:'+'a'*64},{})),patch('pti.common_runtime.registered_python',return_value=runtime):
                    spec=contract(runtime_type='PYTHON',runtime_ecosystem='NONE',dependency_mode='NONE',
                        build_network_policy='NONE',sandbox_image='python@sha256:'+'b'*64,
                        network_policy='PUBLIC_EGRESS',network_purpose='public metadata',command=['python3','/candidate/public.py'])
                    with self.assertRaises(SandboxRejected):_run_tiered(backend,spec,workspace)
            backend.health.assert_not_called()

    def test_pax_headers_cannot_override_validated_artifact_prefix(self):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode='w', format=tarfile.PAX_FORMAT) as archive:
            info = tarfile.TarInfo('nested/safe.txt')
            info.pax_headers = {'path': 'nested/safe.txt'}
            archive.addfile(info)
        context = artifact_context(raw.getvalue(), 'node@sha256:' + 'a'*64)
        with tarfile.open(fileobj=io.BytesIO(context)) as archive:
            self.assertEqual(archive.getnames(), ['artifact/nested/safe.txt', 'Dockerfile'])

    def test_fresh_install_profiles_not_configured_no_docker(self):
        with tempfile.TemporaryDirectory() as d, patch('subprocess.Popen') as call:
            self.assertEqual(profile_status(Path(d))['dependency_build'], 'NOT_CONFIGURED')
            call.assert_not_called()

    def test_malformed_local_profile_is_degraded_without_docker(self):
        for payload in ('[]', '{"node_image":42}', '{invalid'):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                (root/'state').mkdir()
                (root/'state/risk_execution.local.json').write_text(payload)
                with patch('subprocess.Popen') as process:
                    self.assertEqual(profile_status(root)['controlled_network'], 'DEGRADED')
                    process.assert_not_called()

    def test_v1_contract_cannot_bypass_credential_gate(self):
        spec = contract(contract_version=1, runtime_ecosystem='NONE', dependency_mode='NONE',
                        build_network_policy='NONE', credential_requirements=['TOKEN'])
        backend = object.__new__(DockerWSL2Backend)
        with self.assertRaisesRegex(SandboxRejected, 'HUMAN_POLICY'):
            backend.run(spec, Path('unused'))
