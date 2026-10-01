"""Explicit opt-in real synthetic profile qualification; never a third-party pilot."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from pti.secure_execution import DockerWSL2Backend, ExecutionContract, SandboxRejected
from pti.tiered_execution import run_tiered, load_profile, proxy_path, profile_code_digest

FIXTURE = r'''
const fs = require('node:fs'), net = require('node:net'), http = require('node:http'),
      https = require('node:https'), tls = require('node:tls'), assert = require('node:assert/strict');
const mode = process.argv[2];
const direct = () => new Promise(resolve => {
  const s = net.connect(443, '1.1.1.1');
  s.setTimeout(1500, () => {s.destroy(); resolve(false)});
  s.once('connect', () => {s.destroy(); resolve(true)}); s.once('error', () => resolve(false));
});
const connect = target => new Promise((resolve,reject) => {
  const proxy = new URL(process.env.HTTPS_PROXY);
  const req = http.request({host:proxy.hostname, port:proxy.port, method:'CONNECT', path:target});
  req.setTimeout(10000, () => req.destroy(new Error('timeout')));
  req.on('connect',(res,socket) => resolve({status:res.statusCode,socket}));
  req.on('error', reject); req.end();
});
(async () => {
  if (mode === 'timeout') {setInterval(()=>{},1000); return;}
  assert.equal(require('minimist')(['--answer','42']).answer,42);
  for (const name of ['GH_TOKEN','OPENAI_API_KEY','SSH_AUTH_SOCK','TECHCHANCELLOR_HOST_ENV_SENTINEL'])
    assert.equal(process.env[name],undefined);
  const forbidden = JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
  for (const name of [...forbidden,'/var/run/docker.sock','/root/.ssh','/run/secrets'])
    assert.equal(fs.existsSync(name),false);
  assert.equal(fs.existsSync('/home/node/build/lifecycle-marker'),false);
  for (const name of ['/candidate/untrusted-write','/input/untrusted-write','/etc/untrusted-write'])
    assert.throws(() => fs.writeFileSync(name,'blocked'));
  assert.equal(await direct(),false);
  const result = {dependency:true,credentials_absent:true,host_secret_denied:true,
    lifecycle_disabled:true,direct_egress_denied:true,readonly_inputs:true};
  if (mode === 'network') {
    for (const target of ['127.0.0.1:443','10.0.0.1:443','169.254.169.254:443',
        '192.168.1.1:443','[::1]:443','localhost:443','registry.npmjs.org:22']) {
      const value = await connect(target); assert.equal(value.status,403); value.socket.destroy();
    }
    const value = await connect('registry.npmjs.org:443'); assert.equal(value.status,200);
    const socket = tls.connect({socket:value.socket,servername:'registry.npmjs.org'});
    const raw = await new Promise((resolve,reject) => {
      let body=''; socket.setTimeout(10000,()=>socket.destroy(new Error('TLS timeout')));
      socket.on('secureConnect',()=>socket.write('GET /minimist/1.2.8 HTTP/1.0\r\nHost: registry.npmjs.org\r\nConnection: close\r\n\r\n'));
      socket.on('data',x=>{body+=x; if(body.length>65536)socket.destroy(new Error('output limit'))});
      socket.on('end',()=>resolve(body)); socket.on('error',reject);
    });
    assert.match(raw,/^HTTP\/1\.[01] 200/);
    assert.equal(JSON.parse(raw.split('\r\n\r\n').slice(1).join('\r\n\r\n')).version,'1.2.8'); socket.destroy();
    result.public_network=true; result.private_destinations_denied=true;
  } else {result.offline_runtime=true;}
  fs.writeFileSync('/output/result.txt', JSON.stringify(result));
})().catch(error => {console.error(error.message); process.exit(1)});
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--qualify', action='store_true', required=True)
    args = parser.parse_args()
    root = args.root.absolute()
    backend = DockerWSL2Backend(root)
    config, _ = load_profile(root, qualification=True)
    code_digest = profile_code_digest()
    config.pop('verification_sha256', None)
    (root / 'state/risk_execution.local.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    health = backend.health()
    checks, results = [], []
    report = {'kind': 'REAL_SYNTHETIC_RISK_PROFILE_QUALIFICATION', 'third_party_pilot': False,
              'status': 'NOT_VERIFIED', 'checks': checks, 'results': results, 'backend': health,
              'node_image': config['node_image'], 'run_id': uuid.uuid4().hex,
              'd_money_accessed': False, 'd_money_mounted': False}
    source = root / 'state/activation_work/900101/source'
    if source.exists() and {p.name for p in source.iterdir()} != {'package.json', 'package-lock.json', 'main.js', 'README.md'}:
        raise RuntimeError('Unexpected qualification job files; inspect before reuse')
    source.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pti-unmounted-host-sentinel-') as secret_dir:
        secret = Path(secret_dir) / 'synthetic-secret.txt'
        secret.write_text('synthetic-sentinel-' + uuid.uuid4().hex)
        before = hashlib.sha256(secret.read_bytes()).hexdigest()
        package = {'name': 'pti-qualification-fixture', 'version': '1.0.0',
                   'dependencies': {'minimist': '1.2.8'},
                   'scripts': {'postinstall': 'node -e "require(\'fs\').writeFileSync(\'lifecycle-marker\',\'bad\')"'}}
        with urllib.request.urlopen('https://registry.npmjs.org/minimist/1.2.8', timeout=30) as response:
            upstream = json.loads(response.read(65536))
        lock = {'name': package['name'], 'version': '1.0.0', 'lockfileVersion': 3,
                'packages': {'': {'name': package['name'], 'version': '1.0.0',
                                 'dependencies': package['dependencies'], 'hasInstallScript': True},
                'node_modules/minimist': {'version': '1.2.8', 'resolved': upstream['dist']['tarball'],
                                         'integrity': upstream['dist']['integrity']}}}
        (source / 'package.json').write_text(json.dumps(package), encoding='utf-8')
        (source / 'package-lock.json').write_text(json.dumps(lock), encoding='utf-8')
        (source / 'main.js').write_text(FIXTURE, encoding='utf-8')
        (source / 'README.md').write_text('# Synthetic fixture only', encoding='utf-8')
        input_paths = [str(secret), '/mnt/' + secret.drive[0].lower() + secret.as_posix()[2:],
                       '/host_mnt/' + secret.drive[0].lower() + secret.as_posix()[2:]]
        os.environ['TECHCHANCELLOR_HOST_ENV_SENTINEL'] = 'synthetic-not-a-real-secret'
        try:
            for mode in ('offline', 'network', 'timeout'):
                spec = ExecutionContract.from_dict({'contract_version': 2,
                    'sandbox_backend': 'DOCKER_WSL2_LINUX', 'sandbox_image': config['node_image'],
                    'source_pin': 'b' * 40, 'runtime_type': 'NODE', 'runtime_ecosystem': 'NPM',
                    'dependency_mode': 'LOCKED', 'build_network_policy': 'BUILD_ONLY',
                    'network_policy': 'PUBLIC_EGRESS' if mode != 'offline' else 'NONE',
                    'network_purpose': 'synthetic public npm metadata containment verification',
                    'timeout_seconds': 2 if mode == 'timeout' else 120, 'memory_mb': 512,
                    'command': ['node', '/home/node/build/main.js', mode], 'expected_outputs': ['result.txt']})
                if mode == 'timeout':
                    # Timeout the one-shot runtime, not dependency acquisition.
                    spec = ExecutionContract.from_dict({**spec.to_dict(), 'dependency_mode': 'NONE',
                        'command': ['node', '/candidate/main.js', mode]})
                workspace = backend.prepare(spec, source, json.dumps(input_paths), 900101)
                result = run_tiered(backend, spec, workspace, qualification=True)
                if mode == 'timeout':
                    assert result['timed_out'] and result['cleanup'] == 'CONTAINER_DESTROYED', result
                    checks.append('timeout_cleanup')
                else:
                    output = json.loads(result.pop('outputs')['result.txt'])
                    assert result['exit_code'] == 0 and result['cleanup'] == 'CONTAINER_DESTROYED', result
                    assert result['filesystem_input_unchanged']
                    assert result['dependency_provenance']['lock_verified']
                    assert result['dependency_provenance']['runtime_image_id'].startswith('sha256:')
                    checks += [key for key, value in output.items() if value is True]
                    checks += ['locked_build', 'artifact_provenance']
                results.append({'mode': mode, **result})
                print(json.dumps({'mode': mode, 'status': 'PASS'}), flush=True)
            assert before == hashlib.sha256(secret.read_bytes()).hexdigest()
            _, raw, _ = backend._call('ps', '-aq', '--filter', 'label=techchancellor.risk-execution=true')
            _, networks, _ = backend._call('network', 'ls', '-q', '--filter', 'label=techchancellor.risk-execution=true')
            assert not raw.strip() and not networks.strip()
            report.update(status='PASS', residual_containers=0, residual_networks=0)
            checks.append('network_cleanup')
        finally:
            os.environ.pop('TECHCHANCELLOR_HOST_ENV_SENTINEL', None)
    report['checks'] = sorted(set(checks))
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    report['proxy_sha256'] = hashlib.sha256(proxy_path().read_bytes()).hexdigest()
    if code_digest != profile_code_digest():
        raise RuntimeError('Profile code changed during qualification; rerun the final code')
    report['profile_code_sha256'] = code_digest
    raw = json.dumps(report, indent=2).encode()
    (root / 'state/risk-execution-evidence.json').write_bytes(raw)
    config['verification_sha256'] = hashlib.sha256(raw).hexdigest()
    (root / 'state/risk_execution.local.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'PASS', 'checks': report['checks']}), flush=True)


if __name__ == '__main__':
    main()
