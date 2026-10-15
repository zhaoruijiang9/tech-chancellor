"""Task fit and explicit downstream consumption of already-owned capabilities.

No planner, model call or new storage: use the existing personal profile,
consumer contracts, bounded wrappers, invocation history and method evidence.
"""
import hashlib
import json
import re
from pathlib import Path

from .gap_engine import gap_projection
from .protected_roots import check_target
from .storage import Database
from .capability_invocation import scoped_input_limit


TEXT_ADAPTERS = {
    'BOUNDED_TEXT_TRANSFORM': ('PUBLIC_HTML_FILE', 'MARKDOWN_DOCUMENT', 'pti.execution_adapter.transform_text'),
    'BOUNDED_CODE_EXTRACTION': ('PROJECT_MARKDOWN_FILE', 'CODE_TEXT', 'pti.execution_adapter.extract_code'),
}
METHODS = {
    'BMAD_VERIFICATION_LOOP': ('needs_verification', 'docs/CAPABILITY_FLOW.md',
        'Set observable acceptance criteria; verify focused behavior, then the integration result before claiming completion.'),
    'EVIDENCE_CONDITIONED_SYNTHESIS': ('conflicting_evidence', 'docs/EVIDENCE_CONDITIONED_SYNTHESIS.md',
        'Group dependent evidence; preserve consequential disagreements; separate invalidation from reassessment conditions.'),
}


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _text_digest(path):
    # Existing wrappers bind UTF-8 text, with universal-newline normalization.
    return hashlib.sha256(path.read_text(encoding='utf-8').encode()).hexdigest()


def _file(root, value, suffixes, prefix=None, limit=200000):
    root = Path(root).absolute()
    original = Path(value)
    original = original if original.is_absolute() else root/original
    # Reject secret/unsupported file types before opening a file.
    if original.suffix.lower() not in suffixes:
        raise ValueError('BOUNDED_TASK_ARTIFACT_REQUIRED')
    path = check_target(root, original)
    if (path != original.absolute() or not path.is_relative_to(root/(prefix or ''))
            or not path.is_file() or not 0 < path.stat().st_size <= limit):
        raise ValueError('BOUNDED_TASK_ARTIFACT_REQUIRED')
    return path


def read_task(root, evidence_file):
    path = _file(root, evidence_file, {'.json'}, 'state/task-inputs', 50000)
    task = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(task, dict) or not isinstance(task.get('problem'), str) or not task['problem'].strip():
        raise ValueError('TASK_NEED_REQUIRED')
    return task


def route_task(root, task):
    """Read-only fit check. Availability is necessary, never sufficient."""
    root = Path(root).absolute()
    profile = gap_projection(root)['profile']
    text = str(task.get('problem','')).lower()
    # Hints are deliberately small; negative scope must not attach a method/tool.
    positive_clauses = [clause for clause in re.split(r'[,.;，。；\n]',text)
        if not re.search(r'\b(?:no|not|without)\b|无需|不用|不必|不需要|没有|不涉及|无(?:变更|冲突)',clause)]
    positive_text = ' '.join(positive_clauses)
    desired = task.get('desired_output')
    if not desired and 'html' in positive_text and 'markdown' in positive_text:
        desired = 'MARKDOWN_DOCUMENT'
    if not desired and 'markdown' in positive_text and any(word in positive_text for word in ('extract','提取')):
        desired = 'CODE_TEXT'
    needs = {'needs_verification':any(term in clause for clause in positive_clauses
                                     for term in ('implement','refactor','实现','重构','开发')),
             'conflicting_evidence':any(term in clause for clause in positive_clauses
                                       for term in ('conflicting evidence','competing interpretations','冲突证据','证据冲突'))}
    methods = [{'method_id': m['method_id'], 'policy': METHODS[m['method_id']][1],
                'instruction': METHODS[m['method_id']][2]} for m in profile['methods']
               if m['method_id'] in METHODS and task.get(METHODS[m['method_id']][0],needs[METHODS[m['method_id']][0]]) is True]
    capability = None
    reason = 'No owned capability has a matching operational input/output contract.'
    for cap in profile['capabilities']:
        for impl in cap['implementations']:
            for contract in impl['task_scope']:
                shape = TEXT_ADAPTERS.get(contract.get('adapter_type'))
                if (contract.get('adapter_type')=='BOUNDED_SCOPED'
                        and contract.get('invoke_entrypoint')=='pti.capability_invocation.invoke_scoped'
                        and contract.get('accepted_inputs')==['PUBLIC_JSON_FILE']
                        and len(contract.get('structured_outputs',[]))==1):
                    shape=('PUBLIC_JSON_FILE',contract['structured_outputs'][0],contract['invoke_entrypoint'])
                if (not shape or contract.get('invoke_entrypoint') != shape[2]
                        or desired != shape[1]
                        or shape[0] not in contract.get('accepted_inputs', [])
                        or shape[1] not in contract.get('structured_outputs', [])):
                    continue
                repository_id = impl['source']['github_repository_id']
                if contract['adapter_type'] == 'BOUNDED_CODE_EXTRACTION' and repository_id != 49781196:
                    continue
                pointer = root/'managed_capabilities'/f'repo-{repository_id}'/'active.json'
                try:
                    pointer_value = json.loads(_file(root, pointer, {'.json'}).read_text(encoding='utf-8'))
                    activation = Database(root/'state/intelligence.db').get_activation(repository_id)
                    if pointer_value['sha'] != activation['pinned_version']:
                        continue
                    if task.get('input_path'):
                        _file(root, task['input_path'], {'.html'} if shape[0] == 'PUBLIC_HTML_FILE' else
                              {'.json'} if shape[0]=='PUBLIC_JSON_FILE' else {'.md'},
                              'state/public-inputs' if shape[0] in {'PUBLIC_HTML_FILE','PUBLIC_JSON_FILE'} else None,
                              scoped_input_limit(repository_id,pointer_value['sha'],cap['capability_id']) if shape[0]=='PUBLIC_JSON_FILE' else 60000)
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                if shape[1] == 'CODE_TEXT' and not task.get('language'):
                    continue
                capability = {'capability_id': cap['capability_id'], 'implementation_id': impl['implementation_id'],
                    'repository_id': repository_id, 'source_pin': pointer_value['sha'],
                    'adapter_type': contract['adapter_type'], 'consumer': contract['consumer'],
                    'entrypoint': shape[2], 'input_contract': shape[0], 'output_contract': shape[1]}
                reason = contract.get('when_to_use', 'Owned, reversible, deterministic text workflow.')
                break
            if capability: break
        if capability: break
    if task.get('model_native_sufficient') is True:
        capability, reason = None, 'Caller assessed ordinary model processing as sufficient; avoid wrapper startup and complexity.'
    if methods and capability is None:
        reason = 'Apply the task-relevant verification or evidence-synthesis practice to ordinary processing; add no tool orchestration.'
    decision = ('CAPABILITY + METHOD' if methods else 'USE_EXISTING_CAPABILITY') if capability else (
        'USE_ADOPTED_METHOD' if methods else 'MODEL_NATIVE' if task.get('model_native_sufficient') is True else 'NO_RELEVANT_CAPABILITY')
    return {'decision': decision, 'capability': capability, 'methods': methods, 'why_selected': reason,
            'execution_ready': bool(capability and task.get('input_path')), 'usage_recorded': False}


def _save(root, path, value):
    path = check_target(root, Path(root)/path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and json.loads(path.read_text(encoding='utf-8')) != value:
        raise ValueError('TASK_USE_RECEIPT_CONFLICT')
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def execute_task(root, task):
    """Invoke only the named existing adapter; output generation is not USED."""
    root = Path(root).absolute()
    if not all(isinstance(task.get(k), str) and task[k].strip() for k in ('task_id', 'task_class', 'purpose', 'problem')):
        raise ValueError('EXPLICIT_TASK_ID_CLASS_AND_PURPOSE_REQUIRED')
    route = route_task(root, task)
    cap = route['capability']
    binding = {}
    if cap:
        if not route['execution_ready']: raise ValueError('TASK_INPUT_BINDING_REQUIRED')
        path = _file(root, task['input_path'], {'.html', '.md', '.json'},
                     limit=scoped_input_limit(cap['repository_id'],cap['source_pin'],cap['capability_id']))
        binding = {'path': str(path.relative_to(root)), 'sha256': _text_digest(path)}
    run_id = _digest({'task':task, 'route':route, 'input':binding})
    receipt_path = root/'state/capability-use'/(run_id+'.json')
    if receipt_path.exists():
        previous = json.loads(_file(root, receipt_path, {'.json'}).read_text(encoding='utf-8'))
        if previous.get('output'):
            output = _file(root, previous['output']['path'], {'.txt'})
            if _text_digest(output) != previous['output']['sha256']:
                raise ValueError('ROUTED_OUTPUT_CHANGED')
        return {**previous, 'execution_receipt':str(receipt_path.relative_to(root)), 'replayed':True}
    output = None
    if cap:
        from .execution_adapter import transform_text, extract_code
        if cap['adapter_type'] == 'BOUNDED_TEXT_TRANSFORM':
            result = transform_text(root, cap['repository_id'], task['input_path'])
        elif cap['adapter_type']=='BOUNDED_SCOPED':
            from .capability_invocation import invoke_scoped
            result=invoke_scoped(root,cap['repository_id'],task['input_path'])
        else:
            result = extract_code(root, task['language'], task['input_path'])
        output_path = _file(root, result['output_path'], {'.txt'})
        wrapper_path = _file(root, result['receipt_path'], {'.json'})
        wrapper = json.loads(wrapper_path.read_text(encoding='utf-8'))
        output = {'path':str(output_path.relative_to(root)), 'sha256':_text_digest(output_path),
                  'wrapper_receipt':str(wrapper_path.relative_to(root))}
        if (wrapper['input_sha256'] != binding['sha256'] or wrapper['output_sha256'] != output['sha256']
                or wrapper['source_pin'] != cap['source_pin']):
            raise ValueError('ROUTED_WRAPPER_BINDING_REQUIRED')
    receipt = {'task':task, 'route':route, 'task_run_id':run_id, 'input':binding, 'output':output,
               'status':'CAPABILITY_EXECUTED' if cap else 'METHOD_READY' if route['methods'] else 'ORDINARY_PROCESSING',
               'usage_recorded':False}
    _save(root, receipt_path.relative_to(root), receipt)
    return {**receipt, 'execution_receipt':str(receipt_path.relative_to(root)), 'replayed':False}


def record_consumption(root, evidence_file):
    """V1 proves consumption by a separate delivered text artifact containing
    the output. Merely pointing at a file or invoking a wrapper cannot promote.
    """
    root = Path(root).absolute()
    evidence_path = _file(root, evidence_file, {'.json'}, 'state/capability-use', 50000)
    value = json.loads(evidence_path.read_text(encoding='utf-8'))
    execution_path = _file(root, value['execution_receipt'], {'.json'}, 'state/capability-use')
    execution = json.loads(execution_path.read_text(encoding='utf-8'))
    task, route = execution['task'], execution['route']
    if _digest({'task':task,'route':route,'input':execution['input']}) != execution['task_run_id']:
        raise ValueError('TASK_USE_RECEIPT_BINDING_CHANGED')
    if (task.get('purpose') != 'PROJECT_WORK' or value.get('outcome') not in {'USEFUL','SIGNIFICANT','MARGINAL','NONE','NEGATIVE'}
            or task.get('task_class','').lower() in {'trial','smoke','fixture','benchmark','demo','test'}
            or not isinstance(value.get('benefit'), str) or not value['benefit'].strip()):
        raise ValueError('REAL_TASK_AND_OBSERVED_BENEFIT_REQUIRED')
    artifact = _file(root, value['artifact'], {'.md','.txt','.html','.json'})
    if artifact.parts[len(root.parts)] not in {'docs','reports','user_artifacts'}:
        raise ValueError('PROJECT_DELIVERY_ARTIFACT_REQUIRED')
    cap, output = route['capability'], execution['output']
    database = Database(root/'state/intelligence.db')
    downstream = {'artifact':str(artifact.relative_to(root)), 'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest(),
                  'benefit':value['benefit'], 'outcome':value['outcome']}
    material = value['outcome'] in {'USEFUL','SIGNIFICANT'}
    applied = value.get('methods_applied', [])
    fresh_route = route_task(root,task)
    current_methods = {m['method_id'] for m in fresh_route['methods']}
    if (not isinstance(applied, list) or not all(isinstance(m,str) for m in applied)
            or not set(applied) <= {m['method_id'] for m in route['methods']} & current_methods):
        raise ValueError('ONLY_TASK_APPLICABLE_METHODS_CAN_BE_RECORDED')
    for method_id in applied:
        _file(root,METHODS[method_id][1],{'.md'})
    if cap:
        path = _file(root, output['path'], {'.txt'})
        input_path = _file(root, execution['input']['path'],
                           {'.json'} if cap['adapter_type']=='BOUNDED_SCOPED' else {'.html','.md'},
                           'state/public-inputs' if cap['adapter_type']=='BOUNDED_SCOPED' else None,
                           limit=scoped_input_limit(cap['repository_id'],cap['source_pin'],cap['capability_id']))
        fresh = fresh_route['capability']
        if (fresh != cap or _text_digest(path) != output['sha256']
                or _text_digest(input_path) != execution['input']['sha256']
                or artifact in {path,input_path,execution_path,evidence_path}
                or not path.read_text(encoding='utf-8').strip()
                or path.read_text(encoding='utf-8').strip() not in artifact.read_text(encoding='utf-8')):
            raise ValueError('BOUND_OUTPUT_AND_REAL_DOWNSTREAM_CONSUMPTION_REQUIRED')
        with database._connect() as connection:
            prior = connection.execute('SELECT downstream_effect_json FROM capability_invocations WHERE implementation_id=? AND consumer=? AND task_run_id=?',
                (cap['implementation_id'],cap['consumer'],execution['task_run_id'])).fetchone()
        if prior and json.loads(prior[0]) != downstream:
            raise ValueError('CONSUMPTION_REPLAY_BINDING_CHANGED')
        database.record_capability_invocation(capability_id=cap['capability_id'],implementation_id=cap['implementation_id'],
            adapter_type=cap['adapter_type'],consumer=cap['consumer'],task_run_id=execution['task_run_id'],
            input_intent=[task['task_class']],output_summary={'input':execution['input'],'output':output,'result':value['outcome']},
            downstream_effect=downstream,success=material,material_use=material,
            failure_code=None if material else 'REAL_USE_'+value['outcome'])
        if material and (not prior or database.get_activation(cap['repository_id'])['activation_state'] != 'USED'):
            database.record_real_use(cap['repository_id'], 'TechChancellor',task['task_class'],'USED_SUCCESSFULLY',
                                     str(evidence_path.relative_to(root)),real_task_evidence=True,
                                     implementation_id=cap['implementation_id'])
    if material:
        from .capability_intelligence import CapabilityStore
        store = CapabilityStore(database.path)
        for method_id in applied:
            intake = {'method_id':method_id,'workflow':task['problem'],'mechanism':METHODS[method_id][1],
                      'result':str(artifact.relative_to(root)), 'benefit':value['benefit'],
                      'rollback':'Stop applying the optional method; no installed integration.','outcome':'SUCCESS'}
            method_path = _save(root, 'state/method-use/'+execution['task_run_id']+'-'+method_id+'.json',intake)
            store.record_method_use(root, method_path)
    return {'usage_recorded':bool(cap and material),'methods_recorded':applied if material else [],
            'result':value['outcome'],'renewal_evidence':bool(cap and not material),'replayed':bool(cap and prior)}
