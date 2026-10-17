"""Explicit local host integration; no listener, credentials or new executor.

The trusted host supplies facts it already owns and runs its own downstream
consumer. A completed callback is consumption evidence, not a quality oracle.
"""
import hashlib
import json
from pathlib import Path

from .capability_routing import _digest, _file, _save, _text_digest, execute_task, record_consumption, route_task
from .protected_roots import check_target


EFFECTS = {'USED_HELPFUL':'USEFUL', 'USED_PARTIAL':'MARGINAL', 'USED_NO_GAIN':'NONE',
           'USED_NEGATIVE':'NEGATIVE', 'UNKNOWN_EFFECT':'UNKNOWN'}
OUTPUTS = {'markdown':'MARKDOWN_DOCUMENT', 'code':'CODE_TEXT',
           'guided paper reading':'GUIDED_PAPER_READING'}


def _selected(root, value):
    original=Path(value)
    if not original.is_absolute() or original.suffix.lower() not in {'.pdf','.html','.md','.json','.txt'}:
        raise ValueError('ONE_EXPLICIT_SELECTED_DOCUMENT_REQUIRED')
    path=check_target(root,original)
    if path!=original.absolute() or not path.is_file() or not 0<path.stat().st_size<=20_000_000:
        raise ValueError('ONE_EXPLICIT_SELECTED_DOCUMENT_REQUIRED')
    return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def host_task(root, *, goal, task_key=None, selected_files=(), delivery_intent='', input_scope='SELECTED_LOCAL',
              working_directory=None, host='codex', purpose='PROJECT_WORK', permissions=(),
              model_native_sufficient=None, needs_verification=None, conflicting_evidence=None, language=None):
    """Enter from current host context. No capability IDs or intake JSON required.

    PUBLIC is an explicit data assertion by the trusted host, never inferred
    from a path or document. Only existing bounded deliveries are executable.
    """
    root=Path(root).absolute()
    if check_target(root,root/'state/capability-use')!=root/'state/capability-use':
        raise ValueError('HOST_STATE_OUTSIDE_PROJECT')
    if (purpose!='PROJECT_WORK' or permissions or input_scope not in {'SELECTED_LOCAL','PUBLIC'}
            or task_key is not None and (not isinstance(task_key,str) or not task_key.strip())
            or not isinstance(goal,str) or not goal.strip()
            or len(selected_files)>1):
        raise ValueError('EXPLICIT_BOUNDED_HOST_TASK_REQUIRED')
    # Context metadata never grants access to, or scans, a working directory.
    working=Path(working_directory or root).absolute()
    selected=[_selected(root,path) for path in selected_files]
    if task_key is None:
        task_key=_digest({'host':host,'goal':goal,'selected':selected,'intent':delivery_intent,'working':str(working)})
    desired=OUTPUTS.get(delivery_intent.lower(),delivery_intent.upper().replace(' ','_')) or None
    task={'task_id':_digest({'host':host,'key':task_key}), 'task_class':'paper_reading' if desired=='GUIDED_PAPER_READING' else 'host_work',
          'purpose':purpose,'problem':goal,'desired_output':desired,'host_bridge':True,
          'host':host,'host_task_key':task_key,'working_directory':str(working),'selected_inputs':selected,
          'input_scope':input_scope}
    for name,value in [('needs_verification',needs_verification),('conflicting_evidence',conflicting_evidence),
                       ('model_native_sufficient',model_native_sufficient),('language',language)]:
        if value is not None:task[name]=value
    handle=Path('state/capability-use')/('host-'+_digest(task)+'.json')
    if (root/handle).exists():return resume_task(root,handle)
    route=route_task(root,task)
    if route['capability'] and selected and input_scope=='PUBLIC':
        source=Path(selected[0]['path'])
        if source.suffix.lower() not in {'.html','.md','.json'} or source.stat().st_size>200000:
            raise ValueError('EXISTING_DELIVERY_INPUT_SCOPE_REQUIRED')
        staged=check_target(root,root/'state/public-inputs'/('host-'+selected[0]['sha256']+source.suffix.lower()))
        staged.parent.mkdir(parents=True,exist_ok=True)
        content=source.read_text(encoding='utf-8')
        if staged.exists():
            if staged.read_text(encoding='utf-8')!=content:raise ValueError('STAGED_INPUT_CHANGED')
        else:staged.write_text(content,encoding='utf-8')
        task['input_path']=str(staged.relative_to(root))
    elif route['capability']:
        # A selected private/local file is not public candidate input.
        task['model_native_sufficient']=True
    if selected and not task.get('input_path'):
        task['native_input']=selected[0]['path']
        task['input_authorization']='USER_SELECTED_LOCAL_READ_ONLY'
        if desired=='GUIDED_PAPER_READING' and model_native_sufficient is None:
            task['model_native_sufficient']=True
    if any(_selected(root,item['path'])!=item for item in selected):
        raise ValueError('HOST_SELECTED_INPUT_CHANGED')
    execution=execute_task(root,task)
    binding=execution['route']['capability']
    delivery={'delivery_id':'delivery:'+_digest(binding),**binding} if binding else None
    _save(root,handle,{'task':task,'execution_receipt':execution['execution_receipt'],'delivery':delivery})
    return HostTask(root,str(handle),execution,delivery)


def resume_task(root, handle):
    """Resume the returned host handle; never re-run a delivery to recover usage."""
    root=Path(root).absolute()
    value=json.loads(_file(root,handle,{'.json'},'state/capability-use').read_text(encoding='utf-8'))
    execution=json.loads(_file(root,value['execution_receipt'],{'.json'},'state/capability-use').read_text(encoding='utf-8'))
    if (execution['task']!=value['task'] or _digest({'task':execution['task'],'route':execution['route'],
                                                   'input':execution['input']})!=execution['task_run_id']):
        raise ValueError('HOST_TASK_BINDING_CHANGED')
    return HostTask(root,str(Path(handle).relative_to(root) if Path(handle).is_absolute() else handle),
                    {**execution,'execution_receipt':value['execution_receipt'],'replayed':True},value['delivery'])


class HostTask:
    def __init__(self, root, handle, execution, delivery):
        self.root,self.handle,self.execution,self.delivery=root,handle,execution,delivery
        self.route=execution['route']
        self.prefix=Path('state/capability-use')/('host-'+execution['task_run_id'])
        self.consumption=None
        self._pending=None
        self._validate()

    def _validate(self):
        for selected in self.execution['task']['selected_inputs']:
            if _selected(self.root,selected['path'])!=selected:raise ValueError('HOST_SELECTED_INPUT_CHANGED')
        if self.execution['output']:
            output=self.execution['output']
            if _text_digest(_file(self.root,output['path'],{'.txt'}))!=output['sha256']:
                raise ValueError('ROUTED_OUTPUT_CHANGED')

    def __enter__(self):return self

    def __exit__(self, kind, error, traceback):
        if kind is None and self._pending:
            self._validate()
            self.consumption=record_consumption(self.root,self._pending)
        return False

    @property
    def result(self):
        self._validate()
        if self.execution['output']:
            text=_file(self.root,self.execution['output']['path'],{'.txt'}).read_text(encoding='utf-8')
            try:return json.loads(text)
            except ValueError:return text
        path=_file(self.root,str(self.prefix)+'.source.json',{'.json'},'state/capability-use')
        return json.loads(path.read_text(encoding='utf-8'))['value']

    def run_native(self, processor):
        """The existing trusted host performs native work, not candidate code."""
        if self.route['capability']:raise ValueError('NATIVE_PROCESSOR_ON_NATIVE_ROUTE_ONLY')
        self._validate()
        path=Path(str(self.prefix)+'.source.json')
        if not (self.root/path).exists():
            selected=self.execution['task']['selected_inputs']
            value=processor(Path(selected[0]['path']) if selected else None)
            self._validate()
            body={'source_sha256':self.execution['input'].get('sha256'),'value':value}
            if len(json.dumps(body,ensure_ascii=False).encode('utf-8'))>200000:
                raise ValueError('BOUNDED_NATIVE_RESULT_REQUIRED')
            _save(self.root,path,body)
        return self.result

    def consume(self, consumer, *, artifact, benefit, effect='UNKNOWN_EFFECT', methods_applied=()):
        """Run the real downstream step; commit its result on normal context exit.

        The callback receives the actual structured/text result. Its completed
        output need not copy that result verbatim. Failed/unconsumed work is not
        usage. Existing callback receipts allow recovery without delivery replay.
        """
        if effect not in EFFECTS or not isinstance(benefit,str) or not benefit.strip():
            raise ValueError('OBSERVED_EFFECT_AND_BENEFIT_REQUIRED')
        self._validate()
        original=Path(artifact)
        original=original if original.is_absolute() else self.root/original
        path=check_target(self.root,original)
        if (path!=original.absolute() or not path.is_relative_to(self.root)
                or path.parts[len(self.root.parts)] not in {'docs','reports','user_artifacts'}
                or path.suffix.lower() not in {'.md','.txt','.json','.html'}):
            raise ValueError('PROJECT_DELIVERY_ARTIFACT_REQUIRED')
        forbidden={Path(item['path']) for item in self.execution['task']['selected_inputs']}
        if self.execution['output']:forbidden.add(self.root/self.execution['output']['path'])
        if path in forbidden:raise ValueError('SEPARATE_HOST_DELIVERY_REQUIRED')
        proof_path=Path(str(self.prefix)+'.sink.json')
        intake=Path(str(self.prefix)+'.consumption.json')
        source=None if self.execution['output'] else str(self.prefix)+'.source.json'
        value={'execution_receipt':self.execution['execution_receipt'],'artifact':str(path.relative_to(self.root)),
               'benefit':benefit,'outcome':EFFECTS[effect],'methods_applied':list(methods_applied),
               'host_consumption':str(proof_path)}
        if source:value['native_result']=source
        if (self.root/proof_path).exists():
            existing=json.loads(_file(self.root,intake,{'.json'},'state/capability-use').read_text(encoding='utf-8'))
            if value!=existing:raise ValueError('HOST_CONSUMPTION_REPLAY_CHANGED')
        else:
            result=self.result
            before=path.stat().st_mtime_ns if path.exists() else None
            consumer(result)
            self._validate()
            artifact_path=_file(self.root,path,{'.md','.txt','.json','.html'})
            if before is not None and path.stat().st_mtime_ns==before:
                raise ValueError('HOST_DOWNSTREAM_STEP_DID_NOT_DELIVER')
            proof={'host':self.execution['task']['host'],'task_run_id':self.execution['task_run_id'],
                   'input':self.execution['input'],'output':self.execution['output'],
                   'native_result':source,'native_result_sha256':_text_digest(_file(self.root,source,{'.json'})) if source else None,
                   'artifact':str(path.relative_to(self.root)),'artifact_sha256':hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
                   'effect':effect,'outcome':EFFECTS[effect],'benefit':benefit,'methods_applied':list(methods_applied),
                   'delivery':self.delivery,'completed':True,
                   'basis':'Trusted host callback consumed the bound result and completed the downstream delivery; effect remains separately assessed.'}
            proof['evidence_digest']=_digest(proof)
            _save(self.root,intake,value)
            _save(self.root,proof_path,proof)
        self._pending=str(intake)
