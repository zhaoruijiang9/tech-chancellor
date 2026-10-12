"""Run the single authorized trial using existing offline Docker flags and a key-only provider child."""
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from pti.secure_execution import DockerWSL2Backend, ExecutionContract, ENDPOINT, _tree_hashes
from pti.tradingagents_budget import load_deepseek_key, historical_rows, MAX_REQUESTS, HARD_USD

SCOPE = ROOT / 'state/tradingagents-deepseek-v2'
SOURCE = ROOT / 'state/activation_work/96100602/source'
TRIAL_SECONDS = 1200


def main(dry=False, resume=False, repair_input=False):
    # No credential is read for setup/build or offline smoke checks.
    receipt = None
    if repair_input:
        previous = json.loads((SCOPE / 'trial-result.json').read_text(encoding='utf-8'))
        if (dry or resume or previous.get('status') != 'WORKFLOW_COMPLETED'
                or not (SCOPE / 'started.json').exists() or (SCOPE / 'input-repair-started.json').exists()):
            raise ValueError('ONLY_ONE_DOCUMENTED_INPUT_REPAIR_ALLOWED')
        receipt = json.loads((SCOPE / 'budget-receipt.json').read_text(encoding='utf-8'))
        from pti.tradingagents_budget import TrialBudget
        TrialBudget().restore(receipt)
        for name in ['trial-result.json','baseline.json','input-facts.json','candidate-stderr.txt']:
            shutil.copyfile(SCOPE / name, SCOPE / ('first-complete-' + name))
        if not (SCOPE / 'first-complete-candidate.py').is_file():
            raise ValueError('PRESERVE_ORIGINAL_CALLER_BEFORE_INPUT_REPAIR')
    elif resume:
        previous = json.loads((SCOPE / 'trial-result.json').read_text(encoding='utf-8'))
        if (dry or previous.get('status') != 'ENVIRONMENT_OR_SDK_FAILURE'
                or not (SCOPE / 'started.json').exists() or (SCOPE / 'resume-started.json').exists()):
            raise ValueError('ONLY_ONE_DIAGNOSED_CALLER_FAILURE_MAY_RESUME')
        receipt = json.loads((SCOPE / 'budget-receipt.json').read_text(encoding='utf-8'))
        from pti.tradingagents_budget import TrialBudget
        TrialBudget().restore(receipt)
        shutil.copyfile(SCOPE / 'trial-result.json', SCOPE / 'caller-failure.json')
        if (SCOPE / 'baseline.json').exists():
            shutil.copyfile(SCOPE / 'baseline.json', SOURCE / 'baseline.json')
    elif (SCOPE / 'started.json').exists() and not dry:
        raise ValueError('ONE_AUTHORIZED_TRIAL_ALREADY_STARTED')
    backend = DockerWSL2Backend(ROOT)
    backend.health()
    pinned_image = json.loads((SCOPE / 'runtime.json').read_text(encoding='utf-8'))['image_id']
    code, raw, _ = backend._call('image', 'inspect', pinned_image)
    image = json.loads(raw)[0]['Id']
    if image != pinned_image or not image.startswith('sha256:') or len(image) != 71:
        raise ValueError('FIXED_LOCAL_IMAGE_ID_REQUIRED')
    (SOURCE / 'pti_tradingagents_budget.py').write_bytes((ROOT / 'src/pti/tradingagents_budget.py').read_bytes())
    (SOURCE / 'trial.py').write_bytes((ROOT / 'scripts/tradingagents_candidate.py').read_bytes())
    historical_rows(SOURCE / 'historical.csv')
    hashes = _tree_hashes(SOURCE)
    spec = ExecutionContract.from_dict({'sandbox_backend': 'DOCKER_WSL2_LINUX',
        'sandbox_image': json.loads((ROOT / 'state/python-runtime.local.json').read_text(encoding='utf-8'))['image'],
        'source_pin': '1394a3f72aa4393e1a98f51b382434c4b4c2d972', 'runtime_type': 'PYTHON',
        'command': ['python3', '/candidate/trial.py'], 'expected_outputs': ['trial.json'],
        'timeout_seconds': 120, 'memory_mb': 1024, 'cpus': 2, 'pids_limit': 128})
    workspace = backend.prepare(spec, SOURCE, '{}', 96100602)
    name = 'pti-ta-' + uuid.uuid4().hex
    args = backend.create_arguments(spec, name, workspace / 'source', workspace / 'input')
    # Only this owned trial uses the dependency image. Its immutable local ID
    # is recorded; no persistent executor allowlist or qualification is changed.
    args[-3] = image
    # This API-mediated experiment has its own bounded wall-clock lifetime;
    # common offline command limits and persistent executor policy stay intact.
    args[-1] = f'exec sleep {TRIAL_SECONDS + 30}'
    provider = candidate = None
    provider_packets = queue.Queue()
    result = {'image_id': image, 'source_pin': spec.source_pin, 'candidate_key': False,
              'network': 'NONE', 'host_writable_mounts': 0, 'status': 'UNKNOWN', 'source_hashes': hashes,
              'wall_time_limit_seconds': TRIAL_SECONDS}
    created = False
    started = time.monotonic()
    with tempfile.TemporaryFile() as candidate_errors:
        try:
            backend._call(*args)
            created = True
            _, raw, _ = backend._call('inspect', name)
            meta = json.loads(raw)[0]
            hc = meta['HostConfig']
            if (hc['NetworkMode'] != 'none' or hc['Privileged'] or not hc['ReadonlyRootfs']
                    or hc['CapDrop'] != ['ALL'] or hc['SecurityOpt'] != ['no-new-privileges=true']
                    or meta['Config']['User'] != '65534:65534' or len(meta['Mounts']) != 2
                    or {m['Destination']: m['RW'] for m in meta['Mounts']} != {'/candidate': False, '/input': False}
                    or hc['Memory'] != 1024 * 1024 * 1024 or hc['PidsLimit'] != 128
                    or hc['NanoCpus'] != 2_000_000_000):
                raise ValueError('ACTUAL_CONTAINER_PROFILE_MISMATCH')
            backend._call('start', name)
            if not dry:
                key = load_deepseek_key(ROOT)
                if not key:
                    result['status'] = 'WAITING_FOR_LOCAL_DEEPSEEK_KEY'
                    return result
                child_env = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
                child_env.update(PYTHONPATH=str(ROOT / 'src'), DEEPSEEK_API_KEY=key)
                provider = subprocess.Popen([sys.executable, '-X', 'utf8', '-u', '-m', 'pti.tradingagents_budget'],
                    env=child_env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, encoding='utf-8', bufsize=1,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                del key
                child_env.clear()
                def provider_reader():
                    for line in provider.stdout:
                        provider_packets.put(json.loads(line))
                    provider_packets.put({'type': 'eof'})
                threading.Thread(target=provider_reader, daemon=True).start()
                if receipt:
                    provider.stdin.write(json.dumps({'type': 'resume', 'budget': receipt}) + '\n')
                    provider.stdin.flush()
                    ack = provider_packets.get(timeout=5)
                    if ack.get('type') != 'resumed' or ack['budget'] != receipt:
                        raise ValueError('PAID_ALLOWANCE_NOT_RESTORED')
                marker = 'input-repair-started.json' if repair_input else 'resume-started.json' if resume else 'started.json'
                (SCOPE / marker).write_text(json.dumps({'source_pin': spec.source_pin,
                    'approved_calls': MAX_REQUESTS, 'approved_usd': str(HARD_USD), 'started_utc': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}))
            command = [str(backend.executable), '--host', ENDPOINT, 'exec', '-i', '--user', '65534:65534', name,
                '/usr/bin/env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin', 'HOME=/tmp', 'LANG=C.UTF-8',
                'PYTHONDONTWRITEBYTECODE=1', 'python3', '/candidate/trial.py'] + (['--dry'] if dry else []) + (['--resume'] if resume else [])
            candidate = subprocess.Popen(command, env=backend.env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=candidate_errors, text=True, encoding='utf-8', bufsize=1,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            packets = queue.Queue()

            def reader():
                for line in candidate.stdout:
                    if len(line.encode()) > 2_097_152:
                        packets.put({'type': 'failure', 'reason': 'PROTOCOL_OUTPUT_LIMIT'})
                        break
                    try:
                        packets.put(json.loads(line))
                    except ValueError:
                        packets.put({'type': 'failure', 'reason': 'PROTOCOL_NOT_JSON'})
                packets.put({'type': 'eof'})

            threading.Thread(target=reader, daemon=True).start()
            deadline = time.monotonic() + TRIAL_SECONDS
            ledger = receipt or {}
            while time.monotonic() < deadline:
                try:
                    packet = packets.get(timeout=min(1, max(0.01, deadline - time.monotonic())))
                except queue.Empty:
                    continue
                if packet['type'] == 'request':
                    if dry or provider is None:
                        raise ValueError('DRY_RUN_ATTEMPTED_MODEL_CALL')
                    provider.stdin.write(json.dumps(packet, ensure_ascii=False) + '\n')
                    provider.stdin.flush()
                    try:
                        reply = provider_packets.get(timeout=max(0.01, deadline - time.monotonic()))
                    except queue.Empty:
                        result.update(status='TRIAL_TIMEOUT', reason='EXPERIMENT_WALL_TIME_BOUND')
                        break
                    if reply['type'] == 'reserved':
                        ledger = reply['budget']
                        result['budget'] = ledger
                        (SCOPE / 'budget-receipt.json').write_text(json.dumps(ledger, indent=2), encoding='utf-8')
                        print('MODEL_REQUESTS_STARTED', ledger['requests'], flush=True)
                        try:
                            reply = provider_packets.get(timeout=max(0.01, deadline - time.monotonic()))
                        except queue.Empty:
                            result.update(status='TRIAL_TIMEOUT', reason='EXPERIMENT_WALL_TIME_BOUND')
                            break
                    if reply['type'] not in {'response', 'error'}:
                        raise ValueError('PROVIDER_CHILD_FAILED')
                    ledger = reply['budget']
                    result['budget'] = ledger
                    trace_name = ('request-' + str(ledger['requests']) if reply['type'] == 'response'
                                  else 'blocked-request-' + str(ledger['requests'] + 1))
                    (SCOPE / (trace_name + '.json')).write_text(
                        json.dumps({'phase': packet.get('phase'), 'request': packet['body'], 'reply': reply}, ensure_ascii=False, indent=2), encoding='utf-8')
                    (SCOPE / 'budget-receipt.json').write_text(json.dumps(ledger, indent=2), encoding='utf-8')
                    # Only model content and sanitized usage come back; no headers/key.
                    candidate.stdin.write(json.dumps(reply, ensure_ascii=False) + '\n')
                    candidate.stdin.flush()
                    print('MODEL_REQUESTS_COMPLETED' if reply['type'] == 'response' else 'MODEL_REQUEST_STOPPED', ledger['requests'], flush=True)
                    if reply['type'] == 'error':
                        result.update(status='PROVIDER_OR_BUDGET_STOP', reason=reply['reason'])
                        break
                elif packet['type'] == 'baseline':
                    (SCOPE / 'baseline.json').write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding='utf-8')
                elif packet['type'] == 'facts':
                    (SCOPE / 'input-facts.json').write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding='utf-8')
                elif packet['type'] == 'result':
                    result.update(packet)
                    break
                elif packet['type'] in {'failure', 'eof'}:
                    result.update(status='ENVIRONMENT_OR_SDK_FAILURE', diagnostic=packet)
                    break
            else:
                result.update(status='TRIAL_TIMEOUT', reason='EXPERIMENT_WALL_TIME_BOUND')
            result['budget'] = ledger
            if candidate.poll() is None and result['status'] in {'WORKFLOW_COMPLETED', 'DRY_RUN_PASS'}:
                candidate.wait(timeout=5)
            result['candidate_exit'] = candidate.poll()
        finally:
            for process in (candidate, provider):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
            if created:
                backend.teardown(name)
                result['cleanup'] = 'CONTAINER_DESTROYED'
            result['input_unchanged'] = _tree_hashes(SOURCE) == hashes
            if workspace.resolve().parent == (ROOT / 'state/secure_execution/runs').resolve():
                shutil.rmtree(workspace)
            result['seconds'] = round(time.monotonic() - started, 3)
            candidate_errors.seek(0)
            # Candidate has no key; still keep diagnostics bounded and local.
            (SCOPE / ('dry-stderr.txt' if dry else 'candidate-stderr.txt')).write_bytes(candidate_errors.read(65536))
            (SCOPE / ('dry-result.json' if dry else 'trial-result.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result.get(k) for k in ('status', 'cleanup', 'input_unchanged', 'seconds')}, ensure_ascii=False))
    return result


if __name__ == '__main__':
    try:
        result = main('--dry' in sys.argv, '--resume' in sys.argv, '--repair-input' in sys.argv)
        raise SystemExit(0 if result['status'] in {'WORKFLOW_COMPLETED', 'DRY_RUN_PASS'} else 1)
    except Exception as error:
        print(json.dumps({'status': 'PREPARATION_FAILED', 'error_type': type(error).__name__}), flush=True)
        raise SystemExit(1)
