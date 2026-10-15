"""Tier 1 npm build and Tier 2 proxy egress profiles of the existing substrate."""

from contextlib import contextmanager
import hashlib
import io
import json
import posixpath
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import time
import uuid

from .dependency_build import npm_provenance
from .risk_policy import evaluate_risk_policy
from .secure_execution import IMAGE, SandboxRejected, _tree_hashes

REQUIRED = {'locked_build', 'offline_runtime', 'public_network', 'private_destinations_denied',
            'direct_egress_denied', 'credentials_absent', 'host_secret_denied', 'lifecycle_disabled',
            'timeout_cleanup', 'network_cleanup', 'artifact_provenance'}

ARTIFACT_LIMIT = 128 * 1024 * 1024
ARTIFACT_FILE_LIMIT = 64 * 1024 * 1024  # Bounded monolithic native releases.
SCRYBE_SOURCE = (1255779457, '756d91963d9ce708c226212daa0b6d09f3e784af')
SCRYBE_MODEL = ('model/ggml-tiny.bin', 77691713,
                'be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21')


def profile_status(root: Path) -> dict:
    try:
        config, proof = load_profile(root)
        return {'dependency_build': 'AVAILABLE', 'controlled_network': 'AVAILABLE',
                'verification': 'RECEIPT_VERIFIED_HEALTH_CHECKED_AT_EXECUTION',
                'network_scope': 'CONNECT proxy only; public IPv4 port 443; no domain allowlist or TLS enforcement',
                'credential_execution': 'HUMAN_GATE_MODEL_ONLY', 'service_execution': 'HUMAN_GATE_MODEL_ONLY',
                'sensitive_host_access': 'HUMAN_GATE', 'verified_at': proof.get('finished_utc')}
    except (SandboxRejected, OSError, ValueError):
        exists = (root / 'state/risk_execution.local.json').exists()
        return {'dependency_build': 'DEGRADED' if exists else 'NOT_CONFIGURED',
                'controlled_network': 'DEGRADED' if exists else 'NOT_CONFIGURED',
                'credential_execution': 'HUMAN_GATE_MODEL_ONLY', 'service_execution': 'HUMAN_GATE_MODEL_ONLY',
                'sensitive_host_access': 'HUMAN_GATE'}


def load_profile(root: Path, qualification: bool = False) -> tuple[dict, dict]:
    path = root / 'state/risk_execution.local.json'
    if path.resolve() != path.absolute():
        raise SandboxRejected('PROFILE_LINK_FORBIDDEN')
    config = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise SandboxRejected('INVALID_PROFILE_CONFIG')
    image = config.get('node_image', '')
    if not isinstance(image, str) or not IMAGE.fullmatch(image) or image.split('@')[0] not in {'node', 'docker.io/library/node'}:
        raise SandboxRejected('OFFICIAL_PINNED_NODE_IMAGE_REQUIRED')
    if qualification:
        return config, {}
    proof_path = root / 'state/risk-execution-evidence.json'
    if proof_path.resolve() != proof_path.absolute():
        raise SandboxRejected('PROFILE_RECEIPT_LINK_FORBIDDEN')
    raw = proof_path.read_bytes()
    proof = json.loads(raw)
    if (not isinstance(proof, dict) or not isinstance(proof.get('checks'), list)
            or any(not isinstance(check, str) for check in proof['checks'])):
        raise SandboxRejected('INVALID_PROFILE_RECEIPT')
    if (hashlib.sha256(raw).hexdigest() != config.get('verification_sha256')
            or proof.get('status') != 'PASS' or not REQUIRED <= set(proof.get('checks', []))
            or proof.get('node_image') != image or proof.get('residual_containers') != 0
            or proof.get('residual_networks') != 0
            or proof.get('proxy_sha256') != hashlib.sha256(proxy_path().read_bytes()).hexdigest()
            or proof.get('profile_code_sha256') != profile_code_digest()):
        raise SandboxRejected('REAL_RISK_PROFILE_QUALIFICATION_REQUIRED')
    return config, proof


def proxy_path() -> Path:
    return Path(__file__).with_name('public_egress_proxy.js')


def profile_code_digest() -> str:
    base = Path(__file__).parent
    return hashlib.sha256(b''.join((base / name).read_bytes() for name in (
        'secure_execution.py', 'tiered_execution.py', 'dependency_build.py',
        'risk_policy.py', 'public_egress_proxy.js', 'protected_roots.py'))).hexdigest()


@contextmanager
def public_network(backend, image: str):
    """Candidate only joins an internal network; a trusted proxy owns egress."""
    network, relay = 'pti-net-' + uuid.uuid4().hex, 'pti-relay-' + uuid.uuid4().hex
    network_created = relay_created = False
    try:
        backend._call('network', 'create', '--internal', '--driver', 'bridge',
                      '--opt', 'com.docker.network.bridge.gateway_mode_ipv4=isolated',
                      '--label', 'techchancellor.risk-execution=true', network)
        network_created = True
        _, network_raw, _ = backend._call('network', 'inspect', network)
        network_meta = json.loads(network_raw)[0]
        if (not network_meta['Internal'] or network_meta['Options'].get(
                'com.docker.network.bridge.gateway_mode_ipv4') != 'isolated' or network_meta.get('EnableIPv6')):
            raise SandboxRejected('ISOLATED_INTERNAL_NETWORK_REQUIRED')
        relay_created = True
        backend._call('create', '--pull', 'never', '--name', relay,
            '--label', 'techchancellor.risk-execution=true', '--network', 'bridge',
            '--read-only', '--user', '65534:65534', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges=true', '--memory', '128m', '--memory-swap', '128m',
            '--cpus', '0.5', '--pids-limit', '32', '--log-driver', 'none', '--init',
            '--mount', f'type=bind,source={proxy_path()},target=/proxy.js,readonly',
            '--entrypoint', 'node', image, '/proxy.js')
        backend._call('network', 'connect', network, relay)
        backend._call('start', relay)
        _, raw, _ = backend._call('inspect', relay)
        metadata = json.loads(raw)[0]
        ip = metadata['NetworkSettings']['Networks'][network]['IPAddress']
        if (not re.fullmatch(r'[0-9.]+', ip) or metadata['HostConfig']['Privileged']
                or metadata['HostConfig']['PortBindings'] or len(metadata['Mounts']) != 1
                or metadata['Mounts'][0]['RW']):
            raise SandboxRejected('PROXY_PROFILE_MISMATCH')
        for attempt in range(12):
            code, _, _ = backend._call('exec', relay, 'node', '-e',
                "require('net').connect(3128,'127.0.0.1').on('connect',function(){this.end()}).on('error',()=>process.exit(1))",
                check=False)
            if code == 0:
                break
            if attempt == 11:
                raise SandboxRejected('PROXY_NOT_READY')
            time.sleep(0.25)
        yield network, 'http://' + ip + ':3128'
    finally:
        try:
            if relay_created:
                backend.teardown(relay)
        finally:
            if network_created:
                backend._call('network', 'rm', network)
                code, _, error = backend._call('network', 'inspect', network, check=False)
                if code == 0 or 'not found' not in error.lower() and 'no such' not in error.lower():
                    raise SandboxRejected('NETWORK_TEARDOWN_FAILED')


def artifact_context(raw: bytes, base_image: str, *, speech_source=None) -> bytes:
    """Validate a container-created archive; never extract it onto host paths."""
    if len(raw) > ARTIFACT_LIMIT or not IMAGE.fullmatch(base_image):
        raise SandboxRejected('ARTIFACT_BOUND_EXCEEDED')
    if speech_source is not None and speech_source != SCRYBE_SOURCE:
        raise SandboxRejected('UNREVIEWED_SPEECH_ARTIFACT')
    output = io.BytesIO()
    total, count, seen = 0, 0, set()
    with tarfile.open(fileobj=io.BytesIO(raw)) as source, tarfile.open(fileobj=output, mode='w') as dest:
        for member in source:
            name = member.name.removeprefix('./').rstrip('/')
            if name in {'', '.'}:
                continue
            parts = PurePosixPath(name).parts
            total += member.size
            count += 1
            if (name.startswith('/') or posixpath.normpath(name) != name
                    or '..' in parts or '\\' in name or name in seen
                    or len(name) > 500 or count > 12000 or total > ARTIFACT_LIMIT
                    or (member.size > ARTIFACT_FILE_LIMIT and not (
                        speech_source == SCRYBE_SOURCE and name == SCRYBE_MODEL[0]
                        and member.size == SCRYBE_MODEL[1] and member.isfile()))
                    or not (member.isfile() or member.isdir() or member.issym())):
                raise SandboxRejected('UNSAFE_BUILD_ARTIFACT')
            seen.add(name)
            if member.size > ARTIFACT_FILE_LIMIT:
                if hashlib.sha256(source.extractfile(member).read()).hexdigest() != SCRYBE_MODEL[2]:
                    raise SandboxRejected('SPEECH_MODEL_DIGEST_MISMATCH')
            if member.issym():
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), member.linkname))
                if (member.linkname.startswith('/') or '\\' in member.linkname
                        or target == '..' or target.startswith('../')):
                    raise SandboxRejected('ARTIFACT_LINK_ESCAPES_ROOT')
            member.name = 'artifact/' + name
            member.pax_headers = {}
            member.uid = member.gid = 65534
            member.uname = member.gname = ''
            dest.addfile(member, source.extractfile(member) if member.isfile() else None)
        dockerfile = (f'FROM {base_image}\nCOPY --chown=65534:65534 artifact /home/node/build\n'
                      'USER 65534:65534\nWORKDIR /candidate\n').encode()
        info = tarfile.TarInfo('Dockerfile')
        info.size = len(dockerfile)
        dest.addfile(info, io.BytesIO(dockerfile))
    return output.getvalue()


def container_args(spec, name, image, source, inputs, network='none', build=False):
    args = ['create', '--pull', 'never', '--name', name, '--label', 'techchancellor.risk-execution=true',
            '--network', network, '--dns', '127.0.0.1', '--read-only', '--user', '65534:65534',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges=true', '--pids-limit', str(spec.pids_limit),
            '--memory', f'{spec.memory_mb}m', '--memory-swap', f'{spec.memory_mb}m', '--cpus', str(spec.cpus),
            '--ipc', 'private', '--init', '--log-driver', 'none',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777',
            '--tmpfs', '/output:rw,nosuid,nodev,noexec,size=16m,mode=1777',
            '--mount', f'type=bind,source={source},target=/candidate,readonly',
            '--mount', f'type=bind,source={inputs},target=/input,readonly', '--workdir', '/candidate']
    if build:
        args += ['--tmpfs', f'/home/node:rw,nosuid,nodev,size={max(32, spec.memory_mb // 2)}m,mode=1777']
    return args + ['--entrypoint', '/bin/sh', image, '-c', 'exec sleep 240']


def dependency_command(spec):
    # The relay admits eight concurrent tunnels. npm defaults to more sockets;
    # bound acquisition concurrency instead of weakening the relay admission.
    command = ['npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund', '--maxsockets=4',
               '--prefix', '/home/node/build']
    if spec.dependency_scope in {'PRODUCTION', 'PRODUCTION_NO_OPTIONAL'}:
        command.append('--omit=dev')
    if spec.dependency_scope == 'PRODUCTION_NO_OPTIONAL':
        command.append('--omit=optional')
    return command


def inspect_container(backend, name, spec, source, inputs, network):
    _, raw, _ = backend._call('inspect', name)
    obj = json.loads(raw)[0]
    hc = obj['HostConfig']
    if ({x['Destination']: (x['Source'].lower(), x['RW']) for x in obj['Mounts']} !=
            {'/candidate': (str(source).lower(), False), '/input': (str(inputs).lower(), False)}
            or len(obj['Mounts']) != 2 or hc['NetworkMode'] != network or hc['Privileged']
            or not hc['ReadonlyRootfs'] or hc['CapDrop'] != ['ALL']
            or hc['SecurityOpt'] != ['no-new-privileges=true'] or hc.get('PortBindings')
            or hc.get('Devices') or hc.get('DeviceRequests') or hc.get('PidMode') or hc['IpcMode'] != 'private'
            or obj['Config']['User'] != '65534:65534' or hc['Dns'] != ['127.0.0.1']
            or hc['Memory'] != spec.memory_mb * 1024 * 1024 or hc['PidsLimit'] != spec.pids_limit
            or hc['NanoCpus'] != int(spec.cpus * 1_000_000_000)):
        raise SandboxRejected('ACTUAL_TIERED_CONTAINER_PROFILE_MISMATCH')


def execute(backend, spec, workspace, image, *, network='none', proxy='', build=False):
    name, created = 'pti-risk-' + uuid.uuid4().hex, False
    source, inputs = workspace / 'source', workspace / 'input'
    result = {'network_policy': 'PUBLIC_EGRESS_PROXY' if proxy else 'NONE', 'timed_out': False,
              'host_writable_mounts': 0, 'cleanup': 'NOT_COMPLETED'}
    try:
        created = True
        backend._call(*container_args(spec, name, image, source, inputs, network, build))
        inspect_container(backend, name, spec, source, inputs, network)
        backend._call('start', name)
        env = ['/usr/bin/env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin', 'HOME=/tmp',
               'LANG=C.UTF-8', 'NPM_CONFIG_USERCONFIG=/tmp/pti-user.npmrc', 'NPM_CONFIG_GLOBALCONFIG=/tmp/pti-global.npmrc',
               'NPM_CONFIG_IGNORE_SCRIPTS=true',
               'NPM_CONFIG_CACHE=' + ('/home/node/npm-cache' if build else '/tmp/npm-cache'), 'NO_PROXY=']
        if proxy:
            env += ['HTTPS_PROXY=' + proxy, 'HTTP_PROXY=' + proxy, 'https_proxy=' + proxy,
                    'http_proxy=' + proxy, 'NPM_CONFIG_PROXY=' + proxy, 'NPM_CONFIG_HTTPS_PROXY=' + proxy]
        if build:
            backend._call('exec', name, '/bin/sh', '-c', 'mkdir /home/node/build && cp -R /candidate/. /home/node/build/')
            command = dependency_command(spec)
        else:
            command = list(spec.command)
        start = time.monotonic()
        try:
            code, out, err = backend._call('exec', name, *env, *command, timeout=spec.timeout_seconds, check=False)
            result.update(exit_code=code, duration_seconds=round(time.monotonic() - start, 3))
            if code:
                raise SandboxRejected(('BUILD_FAILED:' if build else 'RUNTIME_FAILED:') + (err or out)[-700:])
            if build:
                if spec.build_command:
                    backend._call('exec', '--workdir', '/home/node/build', name, *env, *spec.build_command,
                                  timeout=spec.timeout_seconds)
                _, raw, _ = backend._call('exec', name, '/bin/tar', '-C', '/home/node/build', '-cf', '-', '.',
                                         binary=True, output_limit=ARTIFACT_LIMIT)
                result['artifact_tar'] = raw
            else:
                result['outputs'] = backend.collect_output(name, spec.expected_outputs)
            return result
        except subprocess.TimeoutExpired:
            result.update(timed_out=True, exit_code=None)
            return result
    finally:
        if created:
            backend.teardown(name)
            result['cleanup'] = 'CONTAINER_DESTROYED'


def run_tiered(backend, spec, workspace: Path, *, qualification=False) -> dict:
    base = backend.root / 'state/secure_execution/runs'
    if workspace.absolute().parent != base.absolute() or workspace.resolve() != workspace.absolute():
        raise SandboxRejected('EXECUTION_WORKSPACE_OUTSIDE_ALLOWLIST')
    try:
        return _run_tiered(backend, spec, workspace, qualification=qualification)
    finally:
        shutil.rmtree(workspace)


def execute_retained_artifact(backend, spec, workspace, raw, *, speech_source=None):
    """Copy-only assembly for the two reviewed SDK/model bundles; offline use."""
    if spec.network_policy != 'NONE':
        raise SandboxRejected('RETAINED_ARTIFACT_OFFLINE_REQUIRED')
    base=backend.root/'state/secure_execution/runs'
    if workspace.absolute().parent!=base.absolute() or workspace.resolve()!=workspace.absolute():
        raise SandboxRejected('OWNED_ARTIFACT_WORKSPACE_REQUIRED')
    tag='pti-artifact:'+uuid.uuid4().hex;built=False
    before=(_tree_hashes(workspace/'source'),_tree_hashes(workspace/'input'))
    try:
        context=artifact_context(raw,spec.sandbox_image,speech_source=speech_source)
        backend._call('build','--network','none','--no-cache','--tag',tag,'-',
            input_bytes=context,timeout=120,output_limit=2000000)
        built=True
        _,identity,_=backend._call('image','inspect',tag,'--format','{{.Id}}')
        result=execute(backend,spec,workspace,identity.strip())
        result.update(artifact_cleanup='REMOVED',runtime_artifact_sha256=hashlib.sha256(raw).hexdigest(),
            filesystem_input_unchanged=before==(_tree_hashes(workspace/'source'),_tree_hashes(workspace/'input')))
        return result
    finally:
        try:
            if built:
                backend._call('image','rm','-f',tag)
                code,_,error=backend._call('image','inspect',tag,check=False)
                if not code or ('no such' not in error.lower() and 'not found' not in error.lower()):
                    raise SandboxRejected('RETAINED_ARTIFACT_TEARDOWN_REQUIRED')
        finally:
            shutil.rmtree(workspace)


def _run_tiered(backend, spec, workspace: Path, *, qualification=False) -> dict:
    base = backend.root / 'state/secure_execution/runs'
    if workspace.absolute().parent != base.absolute() or workspace.resolve() != workspace.absolute():
        raise SandboxRejected('EXECUTION_WORKSPACE_OUTSIDE_ALLOWLIST')
    config, _ = load_profile(backend.root, qualification)
    from .common_runtime import registered_python
    python = registered_python(backend.root, backend.proof) if spec.runtime_type == 'PYTHON' else None
    python_public = (python and spec.sandbox_image == python['image']
        and spec.runtime_ecosystem == 'NONE' and spec.dependency_mode == 'NONE'
        and not spec.build_command and spec.build_network_policy == 'NONE')
    if not python_public and (spec.sandbox_image != config['node_image'] or spec.runtime_ecosystem != 'NPM'):
        raise SandboxRejected('QUALIFIED_NPM_PROFILE_REQUIRED')
    backend.health()
    source, inputs = workspace / 'source', workspace / 'input'
    before = (_tree_hashes(source), _tree_hashes(inputs))
    provenance = npm_provenance(source, spec.dependency_mode) if spec.dependency_mode != 'NONE' else {}
    risk = evaluate_risk_policy(spec.to_dict(), {'source_reviewed': True,
                               'lock_verified': provenance.get('lock_verified')},
                               {'backend': True, 'dependency_build': True, 'public_egress': True})
    if not risk['auto_validation_eligible']:
        raise SandboxRejected('RISK_CONTROLS_MISSING:' + risk['why_blocked'])
    artifact_id, tag, result = None, None, {}
    try:
        image = spec.sandbox_image
        if spec.dependency_mode != 'NONE':
            if spec.build_network_policy != 'BUILD_ONLY':
                raise SandboxRejected('EXPLICIT_BUILD_NETWORK_REQUIRED')
            with public_network(backend, image) as (network, proxy):
                build = execute(backend, spec, workspace, image, network=network, proxy=proxy, build=True)
            if build.get('timed_out') or build.get('cleanup') != 'CONTAINER_DESTROYED':
                return {**build, 'phase': 'BUILD'}
            raw = build.pop('artifact_tar')
            context = artifact_context(raw, image)
            tag = 'pti-artifact:' + uuid.uuid4().hex
            backend._call('build', '--network', 'none', '--no-cache', '--tag', tag, '-',
                          input_bytes=context, timeout=spec.timeout_seconds, output_limit=2_000_000)
            _, identity, _ = backend._call('image', 'inspect', tag, '--format', '{{.Id}}')
            artifact_id = identity.strip()
            if not re.fullmatch(r'sha256:[0-9a-f]{64}', artifact_id):
                raise SandboxRejected('IMMUTABLE_LOCAL_ARTIFACT_REQUIRED')
            image = artifact_id
            provenance.update(source_pin=spec.source_pin, source_hashes=before[0],
                              artifact_tar_sha256=hashlib.sha256(raw).hexdigest(),
                              runtime_image_id=artifact_id, base_image=spec.sandbox_image,
                              build_network='PUBLIC_EGRESS_PROXY', lifecycle_scripts='DISABLED',
                              dependency_scope=spec.dependency_scope,
                              builder='BOUNDED_TMPFS_PLUS_TRUSTED_COPY_ONLY_IMAGE_ASSEMBLY')
            result['build'] = build
        if spec.network_policy == 'PUBLIC_EGRESS':
            with public_network(backend, config['node_image']) as (network, proxy):
                result.update(execute(backend, spec, workspace, image, network=network, proxy=proxy))
        else:
            result.update(execute(backend, spec, workspace, image))
        result.update(dependency_provenance=provenance, risk_policy=risk,
                      filesystem_input_unchanged=before == (_tree_hashes(source), _tree_hashes(inputs)),
                      source_pin=spec.source_pin, sandbox_backend='DOCKER_WSL2_LINUX',
                      artifact_cleanup='REMOVED' if artifact_id else 'NOT_CREATED')
        return result
    finally:
        if tag:
            backend._call('image', 'rm', '-f', tag)
            code, _, error = backend._call('image', 'inspect', artifact_id or tag, check=False)
            if code == 0 or ('no such' not in error.lower() and 'not found' not in error.lower()):
                raise SandboxRejected('ARTIFACT_TEARDOWN_FAILED')
