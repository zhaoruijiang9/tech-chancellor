"""Task fit and explicit downstream consumption of already-owned capabilities.

No planner, model call or new storage: use the existing personal profile,
consumer contracts, bounded wrappers, invocation history and method evidence.
"""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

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


def _native_input(root, task):
    # The host binds the exact file selected by the user; no directory scan,
    # candidate mount, network permission or general private-data grant.
    if (not task.get('host_bridge') and
            (task.get('task_class')!='paper_reading' or task.get('desired_output')!='GUIDED_PAPER_READING')
            or task.get('input_authorization')!='USER_SELECTED_LOCAL_READ_ONLY'):
        raise ValueError('SELECTED_LOCAL_PDF_AUTHORIZATION_REQUIRED')
    original=Path(task['native_input'])
    suffixes={'.pdf','.html','.md','.json','.txt'} if task.get('host_bridge') else {'.pdf'}
    if not original.is_absolute() or original.suffix.lower() not in suffixes:
        raise ValueError('ONE_SELECTED_LOCAL_PDF_REQUIRED')
    path=check_target(root,original)
    if path!=original.absolute() or not path.is_file() or not 0<path.stat().st_size<=20_000_000:
        raise ValueError('ONE_SELECTED_LOCAL_PDF_REQUIRED')
    return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'scope':'USER_SELECTED_LOCAL_PDF' if original.suffix.lower()=='.pdf' else 'USER_SELECTED_LOCAL_DOCUMENT',
            'processing':'LOCAL_ONLY'}


def _native_feedback(root):
    directory=Path(root)/'state/capability-use'
    if check_target(root,directory)!=directory.absolute():
        return None
    paths=[]
    for path in directory.glob('native-*.consumed.json'):
        try:
            path=_file(root,path,{'.json'},'state/capability-use')
            paths.append((path.stat().st_mtime,path))
        except (ValueError,OSError):
            continue
    for _,path in sorted(paths,reverse=True)[:50]:
        try:
            value=json.loads(_file(root,path,{'.json'},'state/capability-use').read_text(encoding='utf-8'))
            if (not isinstance(value,dict)
                    or value.get('evidence_digest')!=_digest({k:v for k,v in value.items() if k!='evidence_digest'})
                    or value.get('delivery')!='HOST_LOCAL_PDF_READING'
                    or value.get('task_class')!='paper_reading'
                    or value.get('outcome') not in {'USEFUL','SIGNIFICANT','UNKNOWN','MARGINAL','NONE','NEGATIVE'}):
                continue
            artifact=_file(root,value['downstream']['artifact'],{'.md','.txt','.html','.json'})
            result=_file(root,value['native_result'],{'.json'},'state/capability-use')
            if (hashlib.sha256(artifact.read_bytes()).hexdigest()!=value['downstream']['sha256']
                    or _text_digest(result)!=value['native_result_sha256']):
                continue
            return value
        except (ValueError,OSError,KeyError,TypeError):
            continue
    return None


def _past_host_outcome(root, implementation_id, pin, desired, goal):
    path=Path(root)/'state/intelligence.db'
    with closing(sqlite3.connect(f'file:{path.as_posix()}?mode=ro',uri=True)) as connection:
        rows=connection.execute('SELECT downstream_effect_json FROM capability_invocations WHERE implementation_id=? ORDER BY id DESC LIMIT 10',
                                (implementation_id,)).fetchall()
    scope={'source_pin':pin,'desired_output':desired,'goal_digest':_digest(goal)}
    return next((value['outcome'] for row in rows if (value:=json.loads(row[0])).get('host_scope')==scope),None)


def route_task(root, task, *, for_existing_execution=False):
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
    native_fallback=False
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
                if (task.get('host_bridge') and not for_existing_execution
                        and task.get('model_native_sufficient') is not False
                        and _past_host_outcome(root,impl['implementation_id'],pointer_value['sha'],desired,task['problem']) in {'NONE','NEGATIVE'}):
                    native_fallback=True
                    reason='The latest same-goal consumption of this delivery had no gain or a negative effect; try ordinary processing, without retiring the capability.'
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
    elif (task.get('model_native_sufficient') is None and task.get('task_class')=='paper_reading'
            and desired=='GUIDED_PAPER_READING' and task.get('native_input')
            and task.get('input_authorization')=='USER_SELECTED_LOCAL_READ_ONLY'):
        feedback=_native_feedback(root)
        if feedback and feedback['outcome'] in {'USEFUL','SIGNIFICANT','UNKNOWN'}:
            capability,reason=None,'A local native paper-reading result was consumed; reuse this bounded route, not external search. User learning remains unmeasured.'
            task={**task,'model_native_sufficient':True}
    if methods and capability is None:
        reason = 'Apply the task-relevant verification or evidence-synthesis practice to ordinary processing; add no tool orchestration.'
    decision = ('CAPABILITY + METHOD' if methods else 'USE_EXISTING_CAPABILITY') if capability else (
        'USE_ADOPTED_METHOD' if methods else 'MODEL_NATIVE' if task.get('model_native_sufficient') is True or native_fallback else 'NO_RELEVANT_CAPABILITY')
    result={'decision': decision, 'capability': capability, 'methods': methods, 'why_selected': reason,
            'execution_ready': bool(capability and task.get('input_path')), 'usage_recorded': False}
    if capability is None and task.get('host_bridge'):
        result['native_delivery']='HOST_NATIVE'
    if capability is None and task.get('native_input') and (task.get('host_bridge') or decision=='MODEL_NATIVE'):
        result['native_delivery']='HOST_LOCAL_PDF_READING' if Path(task['native_input']).suffix.lower()=='.pdf' else 'HOST_NATIVE'
    return result


def _save(root, path, value):
    original=Path(root).absolute()/path
    path = check_target(root, original)
    if path!=original.absolute() or not path.is_relative_to(Path(root).absolute()):
        raise ValueError('TASK_RECEIPT_OUTSIDE_ROOT')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8')) != value:
            raise ValueError('TASK_USE_RECEIPT_CONFLICT')
        return path
    with NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False,suffix='.tmp') as handle:
        temporary=Path(handle.name)
        json.dump(value,handle,ensure_ascii=False,indent=2)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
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
    elif task.get('native_input'):
        if route.get('native_delivery') not in {'HOST_LOCAL_PDF_READING','HOST_NATIVE'}:
            raise ValueError('LOCAL_NATIVE_READING_ROUTE_REQUIRED')
        binding=_native_input(root,task)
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
               'status':'CAPABILITY_EXECUTED' if cap else 'NATIVE_INPUT_BOUND' if binding else 'METHOD_READY' if route['methods'] else 'ORDINARY_PROCESSING',
               'usage_recorded':False}
    _save(root, receipt_path.relative_to(root), receipt)
    return {**receipt, 'execution_receipt':str(receipt_path.relative_to(root)), 'replayed':False}


def _host_consumed(root, value, execution, artifact):
    """Validate host callback linkage, not human intent or semantic benefit.

    The host is trusted local code. This digest detects changed history; it is
    not a signature and grants no authority to candidate output or documents.
    """
    if not value.get('host_consumption'):return None
    proof=json.loads(_file(root,value['host_consumption'],{'.json'},'state/capability-use').read_text(encoding='utf-8'))
    if (not isinstance(proof,dict) or proof.get('evidence_digest')!=_digest({k:v for k,v in proof.items() if k!='evidence_digest'})
            or not execution['task'].get('host_bridge') or proof.get('completed') is not True
            or proof.get('host')!=execution['task'].get('host')
            or proof.get('task_run_id')!=execution['task_run_id'] or proof.get('input')!=execution['input']
            or proof.get('output')!=execution['output'] or proof.get('artifact')!=str(artifact.relative_to(root))
            or proof.get('artifact_sha256')!=hashlib.sha256(artifact.read_bytes()).hexdigest()
            or any(proof.get(key)!=value.get(key) for key in ('outcome','benefit','methods_applied'))):
        raise ValueError('HOST_CONSUMPTION_BINDING_CHANGED')
    if proof.get('native_result'):
        result=_file(root,proof['native_result'],{'.json'},'state/capability-use')
        if proof['native_result']!=value.get('native_result') or _text_digest(result)!=proof['native_result_sha256']:
            raise ValueError('HOST_RESULT_BINDING_CHANGED')
    binding=execution['route']['capability']
    expected={'delivery_id':'delivery:'+_digest(binding),**binding} if binding else None
    if proof.get('delivery')!=expected:raise ValueError('HOST_DELIVERY_BINDING_CHANGED')
    return proof


def _record_native_consumption(root, value, execution, artifact, host_proof=None):
    binding=_native_input(root,execution['task']) if execution['task'].get('native_input') else {}
    if (execution['input']!=binding or execution['route']['capability'] is not None
            or not host_proof and (value.get('methods_applied',[]) or execution.get('status')!='NATIVE_INPUT_BOUND'
                                   or execution['route']['decision']!='MODEL_NATIVE')):
        raise ValueError('NATIVE_SOURCE_BINDING_REQUIRED')
    result_path=_file(root,value['native_result'],{'.json'},'state/capability-use')
    if artifact==result_path:
        raise ValueError('SEPARATE_NATIVE_DELIVERY_REQUIRED')
    result=json.loads(result_path.read_text(encoding='utf-8'))
    if not isinstance(result,dict) or result.get('source_sha256')!=execution['input'].get('sha256'):
        raise ValueError('NATIVE_RESULT_SOURCE_REQUIRED')
    fragments=value.get('consumed_fragments',[])
    body={'delivery':execution['route']['native_delivery'],'task_class':execution['task']['task_class'],
          'task_run_id':execution['task_run_id'],'input':execution['input'],
          'native_result':str(result_path.relative_to(root)),'native_result_sha256':_text_digest(result_path),
          'downstream':{'artifact':str(artifact.relative_to(root)),
                        'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()},
          'outcome':value['outcome'],'benefit':value['benefit'],'consumed_fragments':fragments,
          'basis':'Host-observed source-to-delivery consumption; not proof of user learning or comparative gain.'}
    if host_proof:body['host_consumption']=value['host_consumption']
    body['evidence_digest']=_digest(body)
    destination=Path('state/capability-use')/('native-'+execution['task_run_id']+'.consumed.json')
    replayed=(Path(root)/destination).exists()
    if not host_proof and not replayed:
        # Compatibility is replay-only. New native consumption comes from the
        # actual host, not the previous development-only excerpt protocol.
        raise ValueError('NATIVE_CONSUMPTION_REQUIRES_HOST_BRIDGE')
    path=_save(root,destination,body)
    return {'usage_recorded':False,'native_consumption_recorded':True,
            'route_feedback_recorded':execution['task']['task_class']=='paper_reading',
            'consumption_receipt':str(path.relative_to(root)),'result':value['outcome'],'replayed':replayed}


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
    outcomes={'USEFUL','SIGNIFICANT','MARGINAL','NONE','NEGATIVE'}
    if route.get('native_delivery') or value.get('host_consumption'):outcomes.add('UNKNOWN')
    if (task.get('purpose') != 'PROJECT_WORK' or value.get('outcome') not in outcomes
            or task.get('task_class','').lower() in {'trial','smoke','fixture','benchmark','demo','test'}
            or not isinstance(value.get('benefit'), str) or not value['benefit'].strip()):
        raise ValueError('REAL_TASK_AND_OBSERVED_BENEFIT_REQUIRED')
    artifact = _file(root, value['artifact'], {'.md','.txt','.html','.json'})
    if artifact.parts[len(root.parts)] not in {'docs','reports','user_artifacts'}:
        raise ValueError('PROJECT_DELIVERY_ARTIFACT_REQUIRED')
    host_proof=_host_consumed(root,value,execution,artifact)
    applied=value.get('methods_applied',[])
    fresh_route=route_task(root,task,for_existing_execution=True)
    if (not isinstance(applied,list) or not all(isinstance(m,str) for m in applied)
            or not set(applied)<={m['method_id'] for m in route['methods']} & {m['method_id'] for m in fresh_route['methods']}):
        raise ValueError('ONLY_TASK_APPLICABLE_METHODS_CAN_BE_RECORDED')
    if route.get('native_delivery'):
        if artifact==execution_path or artifact==evidence_path:
            raise ValueError('SEPARATE_NATIVE_DELIVERY_REQUIRED')
        result=_record_native_consumption(root,value,execution,artifact,host_proof)
        _record_consumed_methods(root,value,execution,artifact,applied)
        return {**result,'methods_recorded':applied if value['outcome'] in {'USEFUL','SIGNIFICANT'} else []}
    cap, output = route['capability'], execution['output']
    database = Database(root/'state/intelligence.db')
    downstream = {'artifact':str(artifact.relative_to(root)), 'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest(),
                  'benefit':value['benefit'], 'outcome':value['outcome']}
    if host_proof and cap:
        downstream['host_scope']={'source_pin':cap['source_pin'],'desired_output':task['desired_output'],
                                  'goal_digest':_digest(task['problem'])}
        downstream['host_consumption']=value['host_consumption']
    material = value['outcome'] in {'USEFUL','SIGNIFICANT'}
    consumed=bool(host_proof) or material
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
                or not host_proof and path.read_text(encoding='utf-8').strip() not in artifact.read_text(encoding='utf-8')):
            raise ValueError('BOUND_OUTPUT_AND_REAL_DOWNSTREAM_CONSUMPTION_REQUIRED')
        with database._connect() as connection:
            prior = connection.execute('SELECT downstream_effect_json FROM capability_invocations WHERE implementation_id=? AND consumer=? AND task_run_id=?',
                (cap['implementation_id'],cap['consumer'],execution['task_run_id'])).fetchone()
        if prior and json.loads(prior[0]) != downstream:
            raise ValueError('CONSUMPTION_REPLAY_BINDING_CHANGED')
        database.record_capability_invocation(capability_id=cap['capability_id'],implementation_id=cap['implementation_id'],
            adapter_type=cap['adapter_type'],consumer=cap['consumer'],task_run_id=execution['task_run_id'],
            input_intent=[task['task_class']],output_summary={'input':execution['input'],'output':output,'result':value['outcome']},
            downstream_effect=downstream,success=consumed,material_use=consumed,
            failure_code=None if consumed else 'REAL_USE_'+value['outcome'])
        if consumed and (not prior or database.get_activation(cap['repository_id'])['activation_state'] != 'USED'):
            database.record_real_use(cap['repository_id'], 'TechChancellor',task['task_class'],
                                     'USED_SUCCESSFULLY' if material else host_proof['effect'],
                                     str(evidence_path.relative_to(root)),real_task_evidence=True,
                                     implementation_id=cap['implementation_id'])
    _record_consumed_methods(root,value,execution,artifact,applied)
    return {'usage_recorded':bool(cap and consumed),'methods_recorded':applied if material else [],
            'result':value['outcome'],'renewal_evidence':bool(cap and value['outcome'] in {'MARGINAL','NONE','NEGATIVE'}),
            'replayed':bool(cap and prior)}


def _record_consumed_methods(root, value, execution, artifact, applied):
    if applied and value['outcome'] in {'USEFUL','SIGNIFICANT'}:
        from .capability_intelligence import CapabilityStore
        store = CapabilityStore(Path(root)/'state/intelligence.db')
        for method_id in applied:
            _file(root,METHODS[method_id][1],{'.md'})
            intake = {'method_id':method_id,'workflow':execution['task']['problem'],'mechanism':METHODS[method_id][1],
                      'result':str(artifact.relative_to(root)), 'benefit':value['benefit'],
                      'rollback':'Stop applying the optional method; no installed integration.','outcome':'SUCCESS'}
            method_path = _save(root, 'state/method-use/'+execution['task_run_id']+'-'+method_id+'.json',intake)
            store.record_method_use(root, method_path)
