"""One candidate-specific trial using existing admission, runtime and sandbox.

Run with the project's Python runtime, PYTHONPATH=src. This stages only the
reviewed dependency-free FTS import closure, never installs the Athena SDK.
The claim prevents accidental replay. Value judgment is recorded separately
after inspecting the output, not inferred from a successful invocation.
"""
import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

from pti.autonomous_trial import automatic_admission
from pti.capability_trial import run_trial, trial_facts
from pti.common_runtime import prepare_python
from pti.models import utc_now
from pti.opportunity_intelligence import load_opportunity, personal_snapshot, _digest
from pti.protected_roots import check_target
from pti.runtime_lock import CrashSafeLock, LockState
from pti.secure_execution import ExecutionContract, _tree_hashes
from pti.storage import Database
from pti.trial_preparation import fetch_public

NAME = 'winstonkoh87/Athena-Public'
PIN = '4d384bd95a32a06aa11157670b78d5971dfb2411'
OBSERVATION = '53093257ca087cc459cec2a2a5d91895ddca17bb04ff5641d6333a0edb0364bc'
FILES = ('src/athena/__init__.py', 'src/athena/core/__init__.py',
         'src/athena/core/config.py', 'src/athena/tools/__init__.py',
         'src/athena/tools/fts_search.py', 'LICENSE')


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def compare(output, criteria):
    rows = []
    for row in output['queries']:
        expected = criteria['expected'][row['id']]
        candidate = row['keyword_retry'] if row['keyword_retry'] is not None else row['hits']
        def score(hits):
            hit = next((x for x in hits if x['file_path'] == expected['path']), None)
            snippet = (hit or {}).get('snippet', '').replace('[MATCH]', '').replace('[/MATCH]', '')
            return {'located': hit is not None,
                    'conditions_retained': all(f.casefold() in snippet.casefold() for f in expected['facts']),
                    'hit_count': len(hits), 'excerpt_bytes': sum(len(x['snippet'].encode()) for x in hits)}
        rows.append({'id': row['id'], 'candidate': score(candidate), 'baseline': score(row['baseline']),
                     'keyword_retry_needed': row['keyword_retry'] is not None,
                     'candidate_first_hit': candidate[0]['file_path'] if candidate else None})
    return {'queries': rows,
            'candidate_located': sum(x['candidate']['located'] for x in rows),
            'baseline_located': sum(x['baseline']['located'] for x in rows),
            'candidate_conditions_retained': sum(x['candidate']['conditions_retained'] for x in rows),
            'baseline_conditions_retained': sum(x['baseline']['conditions_retained'] for x in rows),
            'candidate_excerpt_bytes': sum(x['candidate']['excerpt_bytes'] for x in rows),
            'baseline_excerpt_bytes': sum(x['baseline']['excerpt_bytes'] for x in rows),
            'persisted_recall': any(x['file_path'] == '.context/decisions/rotation.md' for x in output['persisted']),
            'deleted_record_absent_after_rebuild': not output['after_delete'],
            'scope': 'Eight declared retrieval tasks; relevance/status still requires reading evidence'}


def main(root):
    root = root.resolve()
    evidence = check_target(root, root/'state/contract-coverage-20261014')
    claim = evidence/'athena-execution-claim.json'
    if claim.exists():
        print(json.dumps({'status': 'ONE_SHOT_ALREADY_CLAIMED', 'claim': str(claim)}))
        return
    lock = CrashSafeLock(root/'state/opportunity-loop.lock', 'pti-opportunity-loop')
    if lock.acquire() != LockState.ACQUIRED:
        raise ValueError('EXISTING_AUTONOMOUS_LOOP_BUSY')
    try:
        op = load_opportunity(root, OBSERVATION)
        if op['source']['name'] != NAME or op['source']['revision'] != PIN:
            raise ValueError('FIXED_REVIEWED_OPPORTUNITY_REQUIRED')
        if op['profile_digest'] != _digest(personal_snapshot(root)):
            raise ValueError('FRESH_PROFILE_COMPARISON_REQUIRED')
        db = Database(root/'state/intelligence.db')
        record = db.get_repository_by_name(NAME)
        if record is None:
            raise ValueError('REVIEWED_REPOSITORY_REQUIRED')
        runtime = prepare_python(root)
        run_id = time.time_ns()
        source = check_target(root, root/'state/activation_work'/str(run_id)/'source')
        source.mkdir(parents=True)
        cached = evidence/'Athena-Public'
        tree = json.loads((cached/'tree.json').read_text(encoding='utf-8'))
        if tree.get('sha') != PIN or tree.get('truncated') is not False:
            raise ValueError('COMPLETE_PINNED_SOURCE_TREE_REQUIRED')
        provenance = {}
        for relative in FILES:
            blob = next(x for x in tree['tree'] if x['path'] == relative and x['type'] == 'blob')
            if blob['mode'] != '100644':
                raise ValueError('REGULAR_REVIEWED_SOURCE_ONLY')
            local = cached/relative
            raw = local.read_bytes() if local.is_file() else fetch_public(
                f'https://raw.githubusercontent.com/{NAME}/{PIN}/{relative}', 30000)
            if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() != blob['sha']:
                raise ValueError('PINNED_GIT_BLOB_MISMATCH')
            target = source/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            provenance[relative] = {'git_blob': blob['sha'], 'sha256': hashlib.sha256(raw).hexdigest()}
        scripts = root/'scripts/trials'
        shutil.copyfile(scripts/'athena_fts_runner.py', source/'athena_fts_runner.py')
        payload = (scripts/'athena_fts_input.json').read_text(encoding='utf-8')
        criteria = json.loads((scripts/'athena_fts_criteria.json').read_text(encoding='utf-8'))
        spec = ExecutionContract.from_dict({
            'runtime_type': 'PYTHON', 'sandbox_backend': 'DOCKER_WSL2_LINUX',
            'sandbox_image': runtime['image'], 'source_pin': PIN,
            'command': ['python3', '/candidate/athena_fts_runner.py'],
            'expected_outputs': ['result.json'], 'timeout_seconds': 60,
            'memory_mb': 256, 'cpus': 1, 'pids_limit': 32})
        review = {'fixed_provenance': True, 'entrypoint_reviewed': True,
                  'expanded_entrypoint_review': True, 'lock_verified': True,
                  'maturity_evidence': [], 'automatic_trial': True,
                  'input_scope': 'PUBLIC_SYNTHETIC', 'opportunity_digest': OBSERVATION,
                  'execution_contract_digest': _digest(spec.to_dict()),
                  'source_snapshot_digest': _digest(_tree_hashes(source)),
                  'reviewed_scope': 'Unmodified stdlib FTS import closure plus explicit scratch-workspace glue'}
        admission = automatic_admission(spec, review, trial_facts(db, record.github_repository_id))
        if not admission['trial_eligible']:
            raise ValueError('TRIAL_NOT_ADMITTED:'+','.join(admission['missing_controls']))
        write(evidence/'athena-contract.json', {'candidate': NAME, 'repository_id': record.github_repository_id,
             'run_id': run_id, 'execution': spec.to_dict(), 'review': review, 'provenance': provenance,
             'input_digest': hashlib.sha256(payload.encode()).hexdigest(), 'criteria': criteria,
             'admission': admission, 'preparation': 'CANDIDATE_SPECIFIC_MANUAL; not a new automatic recipe',
             'dependency_note': 'No third-party dependencies in this import closure; python-dotenv absent'})
        with claim.open('x', encoding='utf-8') as handle:
            json.dump({'status': 'STARTED', 'at': utc_now(), 'run_id': run_id}, handle)
        _, result = run_trial(root, db, record.github_repository_id, None, spec, review, source, payload, run_id)
        write(evidence/'athena-runtime.json', result)
        if (result.get('exit_code') != 0 or result.get('timed_out') or
                result.get('cleanup') != 'CONTAINER_DESTROYED' or not result.get('filesystem_input_unchanged')):
            write(claim, {'status': 'EXECUTION_INCOMPLETE', 'value': 'UNKNOWN', 'at': utc_now()})
            raise ValueError('REAL_EXECUTION_FAILED; candidate value UNKNOWN')
        output = json.loads(result['outputs']['result.json'])
        write(evidence/'athena-output.json', output)
        comparison = compare(output, criteria)
        write(evidence/'athena-comparison.json', comparison)
        write(claim, {'status': 'EXECUTED_AWAITING_VALUE_JUDGMENT', 'at': utc_now(), 'run_id': run_id})
        print(json.dumps({'status': 'REAL_CANDIDATE_EXECUTED', 'run_id': run_id,
                         'duration_seconds': result['duration_seconds'], **comparison}, ensure_ascii=False))
    finally:
        lock.release()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    main(args.root)
