"""Explicit real fresh-DB Worker integration; synthetic only, never third-party USED."""

import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--verify', action='store_true', required=True)
    args = parser.parse_args()
    root = args.root.absolute()
    sys.path.insert(0, str(root / 'src'))
    sys.path.insert(0, str(root / 'tests'))
    from test_execution_adapter import fixture_candidate, FakeProvider
    from pti.activation_worker import run_activation_worker, rollback_activation
    from pti.tiered_execution import load_profile
    from pti.secure_execution import ExecutionContract
    config, _ = load_profile(root)
    source = root / 'state/activation_work/900101/source'
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'w') as archive:
        archive.writestr('fixture/README.md', '# Synthetic Worker integration only')
        package = json.loads((source / 'package.json').read_text())
        package.pop('scripts', None)
        lock = json.loads((source / 'package-lock.json').read_text())
        lock['packages'][''].pop('hasInstallScript', None)
        archive.writestr('fixture/package.json', json.dumps(package))
        archive.writestr('fixture/package-lock.json', json.dumps(lock))
        archive.writestr('fixture/main.js', "const fs=require('fs');const parse=require('minimist');"
            "if(parse(['--ok']).ok!==true)throw Error('dependency');"
            "const text=fs.readFileSync('/input/payload.txt','utf8');"
            "fs.writeFileSync('/output/result.txt',text.split('\\n')[0]+'\\n');")
    receipt = {'kind': 'REAL_FRESH_DB_RISK_WORKER_INTEGRATION', 'third_party_pilot': False, 'results': []}
    for network in ('NONE', 'PUBLIC_EGRESS'):
        with tempfile.TemporaryDirectory(prefix='risk-worker-', dir=root / 'state') as directory:
            scope = Path(directory)
            db, store, plan = fixture_candidate(scope, config['node_image'])
            for filename in ('secure_execution.local.json', 'containment-evidence.json',
                             'risk_execution.local.json', 'risk-execution-evidence.json'):
                shutil.copyfile(root / 'state' / filename, scope / 'state' / filename)
            plan['execution'] = ExecutionContract.from_dict({**plan['execution'], 'contract_version': 2,
                'runtime_type': 'NODE', 'runtime_ecosystem': 'NPM', 'dependency_mode': 'LOCKED',
                'build_network_policy': 'BUILD_ONLY', 'network_policy': network,
                'network_purpose': 'synthetic Worker text transformation integration',
                'command': ['node', '/home/node/build/main.js'], 'timeout_seconds': 120, 'memory_mb': 512}).to_dict()
            (scope / 'state/secure_execution/plans/repo-7.json').write_text(json.dumps(plan))
            result = run_activation_worker(scope, db, provider=FakeProvider(raw.getvalue()))
            assert result[0]['status'] == 'SUCCEEDED', result
            job = db.list_activation_queue()[0]
            evidence = json.loads(job['evidence_json'])
            assert evidence['functional']['dependency_provenance']['lock_verified']
            assert evidence['functional']['artifact_cleanup'] == 'REMOVED'
            assert evidence['evaluation']['outcome'] == 'IMPROVED'
            assert 'USED' not in {s['state'] for s in store.get_implementation('impl:example/skill-index')['personal_states']}
            assert rollback_activation(scope, 7, job['id'], db=db)['status'] == 'ROLLED_BACK'
            receipt['results'].append({'network': network, 'worker': result, 'functional': evidence['functional'],
                                       'evaluation': evidence['evaluation'], 'rollback': 'PASS', 'used': False})
            print(json.dumps({'network': network, 'status': 'PASS'}), flush=True)
    receipt.update(status='PASS', finished_utc=datetime.now(timezone.utc).isoformat())
    (root / 'state/risk-worker-evidence.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
