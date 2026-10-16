"""Bounded executable adapter helpers used by the existing activation worker."""

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from .secure_execution import DockerWSL2Backend, ExecutionContract, SandboxRejected, _tree_hashes
from .static_analysis import analyze_tree


ADAPTER = 'DOCKER_BOUNDED_OFFLINE'


def transform_text(root,repository_id,input_path,*,project='',workflow=''):
    """Call an AVAILABLE generic text recipe on one staged public input."""
    import uuid
    from .protected_roots import check_target
    from .storage import Database
    from .trial_semantics import adoption_allowed
    from .common_runtime import prepare_trial_runtime
    root=Path(root).absolute()
    original=Path(input_path)
    original=original if original.is_absolute() else root/original
    path=check_target(root,original)
    if (path!=original.absolute() or not path.is_relative_to(root/'state/public-inputs')
            or path.suffix.lower() not in {'.html','.txt','.json'} or not path.is_file()
            or not 0<path.stat().st_size<=60000):
        raise SandboxRejected('ONE_STAGED_BOUNDED_PUBLIC_INPUT_REQUIRED')
    db=Database(check_target(root,root/'state/intelligence.db'))
    activation=db.get_activation(repository_id) or {}
    if activation.get('activation_state') not in {'TRIAL_ENABLED','USED'}:
        raise SandboxRejected('TEXT_TRANSFORM_NOT_AVAILABLE')
    pointer_path=check_target(root,root/'managed_capabilities'/f'repo-{repository_id}'/'active.json')
    pointer=json.loads(pointer_path.read_text(encoding='utf-8'))
    job=next((j for j in db.list_activation_queue() if j['id']==pointer['activation_job_id']
              and j['repository_id']==repository_id and j['status']=='SUCCEEDED'),None)
    if not job: raise SandboxRejected('QUALIFIED_TEXT_TRANSFORM_JOB_REQUIRED')
    contract,evidence=json.loads(job['contract_json']),json.loads(job['evidence_json'])
    plan=validate_plan(contract['execution_plan'])
    if (contract.get('fetch_strategy')!='REUSE_VERIFIED_COMPLETED_TRIAL'
            or not adoption_allowed(evidence['evaluation']) or plan_digest(plan)!=contract['execution_plan_sha256']
            or pointer['sha']!=activation['pinned_version'] or pointer['sha']!=plan['execution']['source_pin']):
        raise SandboxRejected('ACTIVE_TEXT_RECIPE_BINDING_REQUIRED')
    hashes=evidence['static_review']['source_hashes']
    managed=check_target(root,pointer_path.parent/'versions'/pointer['sha']/'source')
    source=check_target(root,root/'state/activation_work'/str(job['id'])/'source')
    if _tree_hashes(managed)!=hashes or _tree_hashes(source)!=hashes:
        raise SandboxRejected('QUALIFIED_TEXT_SOURCE_CHANGED')
    spec=ExecutionContract.from_dict(plan['execution'])
    backend=prepare_trial_runtime(root,spec)
    text=path.read_text(encoding='utf-8')
    result=backend.run(spec,backend.prepare(spec,source,text,job['id']))
    if (result.get('exit_code')!=0 or result.get('timed_out') or result.get('cleanup')!='CONTAINER_DESTROYED'
            or not result.get('filesystem_input_unchanged') or result.get('artifact_cleanup') not in {'REMOVED','NOT_CREATED'}):
        raise SandboxRejected('TEXT_TRANSFORM_EXECUTION_FAILED')
    output=result.pop('outputs')[spec.expected_outputs[0]]
    destination=check_target(root,root/'reports/text-transforms'/(uuid.uuid4().hex+'.txt'))
    destination.parent.mkdir(parents=True,exist_ok=True);destination.write_text(output,encoding='utf-8')
    receipt={**result,'input_path':str(path.relative_to(root)),'input_scope':'PUBLIC_SYNTHETIC',
        'input_sha256':hashlib.sha256(text.encode()).hexdigest(),'source_pin':pointer['sha'],
        'output_path':str(destination),'output_sha256':hashlib.sha256(output.encode()).hexdigest()}
    receipt_path=destination.with_suffix('.json')
    receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    # A caller label and an output are not downstream consumption. Promotion
    # goes through record_consumption after a separate real delivery exists.
    return {'status':'TEXT_TRANSFORMED','output_path':str(destination),'receipt_path':str(receipt_path),
            'usage_recorded':False}


def extract_code(root, language, input_path):
    """Reuse a qualified Codedown installation on one explicitly selected file."""
    import uuid
    from .protected_roots import check_target
    from .storage import Database
    root = Path(root).absolute()
    original = Path(input_path)
    original = original if original.is_absolute() else root / original
    path = check_target(root, original)
    if (path != original.absolute() or not path.is_relative_to(root) or path.suffix.lower() != '.md'
            or not path.is_file() or not 0 < path.stat().st_size <= 60000
            or not re.fullmatch(r'[A-Za-z0-9_+-]{1,40}', language)):
        raise SandboxRejected('ONE_EXPLICIT_BOUNDED_MARKDOWN_INPUT_REQUIRED')
    database_path = root / 'state/intelligence.db'
    if check_target(root, database_path) != database_path:
        raise SandboxRejected('LOCAL_DATABASE_LINK_REJECTED')
    db = Database(database_path)
    repository_id = 49781196
    activation = db.get_activation(repository_id) or {}
    if activation.get('activation_state') not in {'TRIAL_ENABLED', 'USED'}:
        raise SandboxRejected('CODEDOWN_NOT_AVAILABLE')
    pointer_path = root / 'managed_capabilities' / f'repo-{repository_id}' / 'active.json'
    if check_target(root, pointer_path) != pointer_path:
        raise SandboxRejected('ACTIVE_POINTER_LINK_REJECTED')
    pointer = json.loads(pointer_path.read_text(encoding='utf-8'))
    job = next((j for j in db.list_activation_queue() if j['id'] == pointer['activation_job_id']
                and j['repository_id'] == repository_id and j['status'] == 'SUCCEEDED'), None)
    if job is None:
        raise SandboxRejected('QUALIFIED_ACTIVATION_JOB_REQUIRED')
    contract, evidence = json.loads(job['contract_json']), json.loads(job['evidence_json'])
    plan = validate_plan(contract['execution_plan'])
    if (plan['target_capability'] != 'CODE_BLOCK_EXTRACTION' or pointer['sha'] != activation['pinned_version']
            or pointer['sha'] != plan['execution']['source_pin']):
        raise SandboxRejected('ACTIVE_TEXT_ADAPTER_BINDING_REQUIRED')
    source = pointer_path.parent / 'versions' / pointer['sha'] / 'source'
    if (check_target(root, source) != source or not source.is_relative_to(root / 'managed_capabilities')
            or _tree_hashes(source) != evidence['static_review']['source_hashes']):
        raise SandboxRejected('MANAGED_SOURCE_CHANGED_AFTER_REVIEW')
    spec = ExecutionContract.from_dict(plan['execution'])
    text = path.read_text(encoding='utf-8')
    run_id = uuid.uuid4().hex[:12]
    snapshot = root / 'state/activation_work' / str(job['id']) / 'source'
    if check_target(root, snapshot) != snapshot or _tree_hashes(snapshot) != evidence['static_review']['source_hashes']:
        raise SandboxRejected('QUALIFIED_SNAPSHOT_CHANGED_AFTER_REVIEW')
    backend = DockerWSL2Backend(root)
    workspace = backend.prepare(spec, snapshot, json.dumps({'language': language, 'markdown': text}), job['id'])
    result = backend.run(spec, workspace)
    if (result.get('exit_code') != 0 or result.get('timed_out') or result.get('cleanup') != 'CONTAINER_DESTROYED'
            or not result.get('filesystem_input_unchanged') or result.get('artifact_cleanup') != 'REMOVED'):
        raise SandboxRejected('TEXT_EXTRACTION_EXECUTION_FAILED')
    output = result.pop('outputs')['code.txt']
    destination = check_target(root, root / 'reports/code-blocks' / (run_id + '.txt'))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(output, encoding='utf-8')
    receipt = {**result, 'input_path': str(path.relative_to(root)), 'input_sha256': hashlib.sha256(text.encode()).hexdigest(),
               'source_pin': pointer['sha'], 'output_path': str(destination),
               'output_sha256': hashlib.sha256(output.encode()).hexdigest(), 'extracted_code_executed': False}
    receipt_path = destination.with_suffix('.json')
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': 'CODE_EXTRACTED' if output.strip() else 'NO_CODE_BLOCKS', 'output_path': str(destination),
            'receipt_path': str(receipt_path), 'extracted_code_executed': False, 'usage_recorded':False}


def load_execution_plan(root: Path, repository_id: int) -> dict | None:
    path = root / 'state/secure_execution/plans' / f'repo-{repository_id}.json'
    if not path.exists():
        return None
    if path.resolve() != path.absolute() or path.stat().st_size > 100_000:
        raise SandboxRejected('LOCAL_PLAN_LINK_OR_SIZE_LIMIT')
    return validate_plan(json.loads(path.read_text(encoding='utf-8')))


def validate_plan(plan: dict) -> dict:
    if not isinstance(plan, dict) or set(plan) != {'execution', 'target_capability', 'evaluation'}:
        raise SandboxRejected('EXPLICIT_BOUNDED_EXECUTION_PLAN_REQUIRED')
    spec = ExecutionContract.from_dict(plan['execution'])
    evaluation = plan['evaluation']
    if isinstance(evaluation,dict) and evaluation.get('kind')=='BOUNDED_CAPABILITY_CONTRACT':
        if (set(evaluation)!={'kind','input_text','expected_output','baseline_output','criterion','capability_type',
                              'baseline_coverage','unique_capability'}
                or not re.fullmatch(r'[A-Z][A-Z0-9_]{2,80}',plan['target_capability'])
                or evaluation['capability_type'] not in {'ADDITIVE','REPLACEMENT'}
                or evaluation['baseline_coverage'] not in {'ABSENT','PARTIAL','PRESENT'}
                or len(spec.expected_outputs)!=1
                or any(not isinstance(evaluation[k],str) or not 1<=len(evaluation[k].encode())<=60000
                       for k in ('input_text','expected_output','baseline_output','criterion','unique_capability'))):
            raise SandboxRejected('INVALID_CANDIDATE_SPECIFIC_CONTRACT')
        for key in ('input_text','expected_output'):
            if not isinstance(json.loads(evaluation[key]),(dict,list)):
                raise SandboxRejected('STRUCTURED_CAPABILITY_INPUT_OUTPUT_REQUIRED')
        return {**plan,'execution':spec.to_dict()}
    if plan['target_capability'] not in {'CONTEXT_COMPRESSION', 'DOCUMENT_TEXT_PROCESSING',
                                       'CODE_BLOCK_EXTRACTION', 'WEB_TEXT_EXTRACTION'}:
        raise SandboxRejected('NO_EXECUTABLE_EVALUATOR_FOR_TARGET_CAPABILITY')
    evaluation = plan['evaluation']
    if isinstance(evaluation, dict) and evaluation.get('kind') == 'BOUNDED_TRANSFORM_COMPARISON':
        if (set(evaluation) != {'kind','operation','input_text','baseline_output'}
                or evaluation['operation'] not in {'HTML_TO_MARKDOWN','HTML_TO_TEXT','JSON_FORMAT'}
                or any(not isinstance(evaluation[k],str) or not 1 <= len(evaluation[k].encode()) <= 65536
                       for k in ('input_text','baseline_output')) or len(spec.expected_outputs) != 1):
            raise SandboxRejected('INVALID_BOUNDED_TRANSFORM_COMPARISON')
        return {**plan,'execution':spec.to_dict()}
    if isinstance(evaluation, dict) and evaluation.get('kind') == 'BOUNDED_EXACT_TEXT_TRANSFORM':
        if (spec.contract_version != 2 or set(evaluation) != {'kind', 'input_text', 'expected_output', 'baseline_output'}
                or any(not isinstance(evaluation[key], str) or not 1 <= len(evaluation[key].encode()) <= 65536
                       for key in ('input_text', 'expected_output', 'baseline_output'))
                or len(spec.expected_outputs) != 1):
            raise SandboxRejected('INVALID_BOUNDED_EXACT_TEXT_EVALUATION')
        return {**plan, 'execution': spec.to_dict()}
    if not isinstance(evaluation, dict) or set(evaluation) != {'kind', 'input_text', 'required_facts', 'minimum_reduction'}:
        raise SandboxRejected('EXPLICIT_SYNTHETIC_EVALUATION_REQUIRED')
    text, facts, minimum = evaluation['input_text'], evaluation['required_facts'], evaluation['minimum_reduction']
    if (evaluation['kind'] != 'BOUNDED_TEXT_COMPRESSION' or not isinstance(text, str)
            or not 20 <= len(text.encode('utf-8')) <= 65_536
            or not isinstance(facts, list) or not 1 <= len(facts) <= 20
            or any(not isinstance(f, str) or not f or len(f) > 200 or f not in text for f in facts)
            or isinstance(minimum, bool) or not isinstance(minimum, (int, float)) or not 0.1 <= minimum <= 0.9
            or len(spec.expected_outputs) != 1):
        raise SandboxRejected('INVALID_BOUNDED_TEXT_EVALUATION')
    return {**plan, 'execution': spec.to_dict()}


def plan_digest(plan: dict) -> str:
    return hashlib.sha256(json.dumps(validate_plan(plan), sort_keys=True).encode()).hexdigest()


def extract_reviewed_source(payload: bytes, scope: Path, execution: dict | None = None,
                            policy_root: Path | None = None) -> dict:
    # Existing archive validator runs first. This adds Windows filename and
    # full-source restrictions before any candidate file is written.
    from .activation_worker import safe_readme_from_archive
    safe_readme_from_archive(payload)
    scope = scope.absolute()
    if scope.resolve() != scope or scope.name != 'source':
        raise SandboxRejected('SOURCE_SCOPE_LINK_FORBIDDEN')
    contents = {}
    tiered = execution is not None and execution.get('contract_version') == 2
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        prefix = None
        for member in archive.infolist():
            path = PurePosixPath(member.filename.replace('\\', '/'))
            if not path.parts:
                raise SandboxRejected('EMPTY_ARCHIVE_PATH')
            prefix = prefix or path.parts[0]
            if path.parts[0] != prefix:
                raise SandboxRejected('SINGLE_SOURCE_ROOT_REQUIRED')
            for part in path.parts:
                if (part.lower() in {'.', '..', '.git'} or not re.fullmatch(r'[A-Za-z0-9_.+@ ()-]+', part)
                        or part.endswith((' ', '.')) or part.split('.')[0].upper() in
                        {'CON', 'PRN', 'AUX', 'NUL', *('COM'+str(i) for i in range(1, 10)),
                         *('LPT'+str(i) for i in range(1, 10))}):
                    raise SandboxRejected('UNSAFE_WINDOWS_ARCHIVE_PATH')
            if member.is_dir():
                continue
            if len(path.parts) < 2 or member.file_size > (2_000_000 if tiered else 200_000):
                raise SandboxRejected('BOUNDED_FULL_STATIC_REVIEW_REQUIRED')
            relative = PurePosixPath(*path.parts[1:]).as_posix()
            if relative.lower() in {key.lower() for key in contents}:
                raise SandboxRejected('DUPLICATE_ARCHIVE_PATH')
            raw = archive.read(member)
            try:
                raw.decode('utf-8', errors='strict')
            except UnicodeError as error:
                if not tiered or path.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.gif', '.ico'}:
                    raise SandboxRejected('V01_TEXT_SOURCE_ONLY_NO_OPAQUE_BINARIES') from error
            contents[relative] = raw
    scope.mkdir(parents=True, exist_ok=True)
    expected = {key: hashlib.sha256(raw).hexdigest() for key, raw in contents.items()}
    existing = _tree_hashes(scope)
    if existing and existing != expected:
        raise SandboxRejected('REVIEWED_SOURCE_CONFLICT')
    for relative, raw in contents.items():
        path = scope / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    analysis = analyze_tree(scope, policy_root=policy_root)
    forbidden = {'symlink', 'oversized_file', 'credential_access', 'service_install',
                 'privilege_escalation', 'protected_path', 'postinstall', 'malformed_manifest'}
    if tiered and execution.get('lifecycle_policy') == 'DISABLED':
        forbidden.remove('postinstall')
        analysis['lifecycle_classification'] = 'DISABLED_PENDING_REVIEW'
    if set(analysis['findings']) & forbidden:
        raise SandboxRejected('EXECUTABLE_STATIC_REVIEW_REQUIRES_HUMAN')
    analysis.update(reviewed_surface=('bounded source plus hashed inert image assets' if tiered else
                                     'entire bounded UTF-8 source snapshot'), source_hashes=expected,
                    upstream_code_executed=False, documentation_commands_executed=False)
    return analysis


def functional_execution(root: Path, job_id: int, contract: dict, review: dict) -> tuple[dict, dict]:
    plan = validate_plan(contract['execution_plan'])
    if plan_digest(plan) != contract['execution_plan_sha256']:
        raise SandboxRejected('EXECUTION_PLAN_INTEGRITY_FAILURE')
    spec = ExecutionContract.from_dict(plan['execution'])
    source = root / 'state/activation_work' / str(job_id) / 'source'
    if source.resolve() != source.absolute() or _tree_hashes(source) != review['source_hashes']:
        raise SandboxRejected('SOURCE_CHANGED_AFTER_STATIC_REVIEW')
    backend = DockerWSL2Backend(root)
    workspace = backend.prepare(spec, source, plan['evaluation']['input_text'], job_id)
    result = backend.run(spec, workspace)
    output = result.get('outputs',{}).get(spec.expected_outputs[0],'')
    result, evaluation = evaluate_trial_result(plan, result)
    from .trial_semantics import apply_semantic_check
    return result, apply_semantic_check(root,plan,output,evaluation)


def evaluate_trial_result(plan, result):
    """Apply the existing bounded evaluator to an already completed execution."""
    plan = validate_plan(plan)
    spec = ExecutionContract.from_dict(plan['execution'])
    if spec.contract_version == 2 and result.get('artifact_cleanup') not in {'REMOVED', 'NOT_CREATED'}:
        raise SandboxRejected('ARTIFACT_CLEANUP_REQUIRED')
    if (result.get('timed_out') or result.get('exit_code') != 0
            or result.get('cleanup') != 'CONTAINER_DESTROYED' or not result.get('filesystem_input_unchanged')):
        raise SandboxRejected('SANDBOX_FUNCTIONAL_EXECUTION_FAILED')
    result = dict(result)
    output = result.pop('outputs')[spec.expected_outputs[0]]
    task = plan['evaluation']
    if task['kind']=='BOUNDED_CAPABILITY_CONTRACT':
        try: parsed=json.loads(output);passed=parsed==json.loads(task['expected_output'])
        except ValueError: parsed=None;passed=False
        # A caller may serialize an import/SDK exception and exit zero. That is
        # an incomplete workflow, not evidence that the candidate has no value.
        incomplete=isinstance(parsed,dict) and parsed.get('ok') is False and isinstance(parsed.get('error'),str)
        evaluation={'outcome':'UNKNOWN' if incomplete else 'IMPROVED' if passed else 'NEGATIVE',
            'metric':'DECLARED_CAPABILITY_FUNCTIONAL_CONTRACT',
            'capability_type':task['capability_type'],
            'functional':{'status':'INCOMPLETE' if incomplete else 'COMPLETE','passed':passed,
                'baseline_coverage':task['baseline_coverage'],
                'unique_capability':task['unique_capability'],'cost_acceptable':True,
                'criterion':task['criterion'],'output_sha256':hashlib.sha256(output.encode()).hexdigest()}}
        if incomplete:evaluation['reason']='ADAPTER_OR_DEPENDENCY_INCOMPLETE'
        result.update(output_sha256=hashlib.sha256(output.encode()).hexdigest(),upstream_code_executed=True)
        return result,evaluation
    if task['kind']=='BOUNDED_TRANSFORM_COMPARISON':
        evaluation={'outcome':'SEMANTIC_REVIEW_REQUIRED','metric':'BOUNDED_DIRECT_TRANSFORM_COMPARISON',
                    'baseline_bytes':len(task['baseline_output'].encode()),'candidate_bytes':len(output.encode()),
                    'adoption_allowed':False,'scope':'one representative public/synthetic workflow'}
        result.update(output_sha256=hashlib.sha256(output.encode()).hexdigest(),upstream_code_executed=True)
        return result,evaluation
    if task['kind'] == 'BOUNDED_EXACT_TEXT_TRANSFORM':
        if output != task['expected_output']:
            raise SandboxRejected('GOLDEN_TEXT_OUTPUT_MISMATCH')
        evaluation = {'outcome': 'IMPROVED' if task['baseline_output'] != output else 'NO_MEANINGFUL_DELTA',
                      'metric': 'EXACT_GOLDEN_TEXT_ON_DECLARED_SYNTHETIC_TASK',
                      'baseline_correct': task['baseline_output'] == output, 'candidate_correct': True,
                      'scope': 'single trusted declared synthetic baseline; not general usefulness or quality'}
        result.update(output_sha256=hashlib.sha256(output.encode()).hexdigest(), upstream_code_executed=True)
        return result, evaluation
    if not all(fact in output for fact in task['required_facts']):
        raise SandboxRejected('REQUIRED_SYNTHETIC_FACTS_NOT_RETAINED')
    baseline, candidate = len(task['input_text'].encode()), len(output.encode())
    reduction = 1 - candidate / baseline
    evaluation = {'outcome': 'SEMANTIC_REVIEW_REQUIRED', 'adoption_allowed':False,
                  'compression_target_met':reduction >= task['minimum_reduction'],
                  'metric': 'UTF8_BYTES_WITH_REQUIRED_LITERAL_FACT_RETENTION', 'baseline_bytes': baseline,
                  'candidate_bytes': candidate, 'reduction_ratio': round(reduction, 6),
                  'required_facts_retained': len(task['required_facts']),
                  'scope': 'single declared public/synthetic task only; no general semantic quality claim'}
    result.update(output_sha256=hashlib.sha256(output.encode()).hexdigest(), upstream_code_executed=True)
    return result, evaluation
