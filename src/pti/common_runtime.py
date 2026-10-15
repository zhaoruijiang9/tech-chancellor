"""Provision one official Python runtime for the existing offline executor."""
import json
from pathlib import Path
import shutil
import subprocess
import uuid

from .protected_roots import check_target
from .secure_execution import DockerWSL2Backend, ExecutionContract, IMAGE, SandboxRejected

PYTHON_TAG = 'python:3.11-slim-bookworm'


class RuntimeUnavailable(SandboxRejected):
    """Execution preparation failed before candidate code was started."""


def prepare_trial_runtime(root, spec):
    """Reuse qualified Node or managed Python; never resolve a candidate runtime."""
    from .tiered_execution import load_profile
    try:
        backend = DockerWSL2Backend(root)
        backend.health()
        if spec.contract_version == 2:
            config, _ = load_profile(Path(root))
            python = (spec.runtime_type == 'PYTHON' and spec.runtime_ecosystem == 'NONE'
                      and spec.dependency_mode == 'NONE' and not spec.build_command
                      and spec.build_network_policy == 'NONE')
            if python:
                runtime = prepare_python(root, backend)
                if spec.sandbox_image != runtime['image']:
                    raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:managed Python pin changed')
            elif spec.runtime_ecosystem != 'NPM' or spec.sandbox_image != config['node_image']:
                raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:qualified Node required')
            code, _, _ = backend._call('image', 'inspect', spec.sandbox_image, check=False)
            if code:
                backend._call('pull', spec.sandbox_image, timeout=300, output_limit=2_000_000)
        elif spec.runtime_type == 'PYTHON':
            runtime = prepare_python(root, backend)
            if spec.sandbox_image != runtime['image']:
                raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:managed Python pin changed')
        elif spec.sandbox_image not in backend.config['approved_images']:
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:approved runtime required')
        return backend
    except (SandboxRejected, OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:existing runtime preparation failed') from error


def registered_python(root, backend_proof):
    path = Path(root) / 'state/python-runtime.local.json'
    if check_target(root, path) != path.absolute():
        raise SandboxRejected('PYTHON_RUNTIME_STATE_LINK_REJECTED')
    if not path.exists():
        return None
    if path.stat().st_size > 20000:
        raise SandboxRejected('PYTHON_RUNTIME_RECEIPT_TOO_LARGE')
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        image, run = value.get('image', ''), value.get('verification', {})
        python = value.get('python', {})
        version = tuple(int(part) for part in python['version'].split('.'))
        observed = json.loads(run['outputs']['runtime.json'])
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise SandboxRejected('PYTHON_RUNTIME_RECEIPT_INVALID') from error
    if (value.get('official_tag') != PYTHON_TAG or not isinstance(image, str)
            or not IMAGE.fullmatch(image) or not image.startswith('python@')
            or not backend_proof.get('backend') or value.get('backend') != backend_proof['backend']
            or value.get('status') != 'READY' or version < (3, 11) or python != observed
            or python.get('uid') != 65534 or python.get('network') != 'NONE'
            or run.get('sandbox_image') != image or run.get('exit_code') != 0
            or run.get('cleanup') != 'CONTAINER_DESTROYED' or not run.get('filesystem_input_unchanged')):
        raise SandboxRejected('PYTHON_RUNTIME_RECEIPT_INVALID')
    return value


def prepare_python(root, backend=None):
    root = Path(root).absolute()
    backend = backend or DockerWSL2Backend(root)
    saved = registered_python(root, backend.proof)
    try:
        backend.health()
    except (SandboxRejected, OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:Python backend unavailable') from error
    if saved:
        try:
            code, _, _ = backend._call('image', 'inspect', saved['image'], check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:Python image inventory unavailable') from error
        if code == 0:
            return saved
        image = saved['image']
    else:
        try:
            _, raw, _ = backend._call('manifest', 'inspect', PYTHON_TAG, timeout=45, output_limit=2000000)
            candidates = [m for m in json.loads(raw)['manifests']
                          if m.get('platform', {}).get('os') == 'linux'
                          and m.get('platform', {}).get('architecture') == 'amd64']
        except (SandboxRejected, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:official Python manifest unavailable') from error
        if len(candidates) != 1:
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:unique official Python manifest required')
        image = 'python@' + candidates[0]['digest']
        if not IMAGE.fullmatch(image):
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:invalid official Python digest')
    try:
        backend._call('pull', image, timeout=300, output_limit=2000000)
        job_id = int(uuid.uuid4().hex[:12], 16)
        job = root / 'state/activation_work' / str(job_id)
        if check_target(root, job) != job:
            raise SandboxRejected('RUNTIME_PROBE_PATH_REJECTED')
        source = job / 'source'
        source.mkdir(parents=True, exist_ok=False)
        (source / 'runtime_probe.py').write_text(
            "import json,os,sys,socket\n"
            "assert sys.version_info >= (3,11) and os.getuid()==65534\n"
            "assert not any(k in os.environ for k in ['OPENAI_API_KEY','DEEPSEEK_API_KEY','GH_TOKEN','SSH_AUTH_SOCK'])\n"
            "assert not any(os.path.exists(p) for p in ['/var/run/docker.sock','/root/.ssh','/mnt/d/money'])\n"
            "with socket.socket() as s:\n"
            " s.settimeout(1)\n"
            " assert s.connect_ex(('1.1.1.1',443)) != 0\n"
            "with open('/output/runtime.json','w') as f: json.dump({'version':sys.version.split()[0],'uid':os.getuid(),'network':'NONE'},f)\n",
            encoding='utf-8')
        spec = ExecutionContract.from_dict({'sandbox_backend': 'DOCKER_WSL2_LINUX', 'sandbox_image': image,
            'source_pin': '0'*40, 'runtime_type': 'PYTHON', 'command': ['python3', '/candidate/runtime_probe.py'],
            'expected_outputs': ['runtime.json']})
        # The authorized official runtime is tested with trusted synthetic code,
        # through the same mount/resource/teardown checks as candidate execution.
        prior = backend.config['approved_images']
        try:
            backend.config['approved_images'] = [*prior, image]
            result = backend.run(spec, backend.prepare(spec, source, '{}', job_id))
        finally:
            backend.config['approved_images'] = prior
            if job.resolve().parent == (root / 'state/activation_work').resolve():
                shutil.rmtree(job)
        if result.get('exit_code') != 0 or result.get('timed_out'):
            raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:official Python probe failed')
        value = {'status': 'READY', 'official_tag': PYTHON_TAG, 'image': image,
                 'python': json.loads(result['outputs']['runtime.json']),
                 'backend': backend.proof['backend'], 'verification': result}
        path = root / 'state/python-runtime.local.json'
        check_target(root, path).write_text(json.dumps(value, indent=2), encoding='utf-8')
        return value
    except (SandboxRejected, OSError, KeyError, subprocess.TimeoutExpired) as error:
        raise RuntimeUnavailable('RUNTIME_UNAVAILABLE:' + type(error).__name__) from error
