"""Bounded declarative preparation for simple offline Node/Python transforms."""
import base64
import hashlib
import gzip
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid

from .capability_trial import trial_facts
from .common_runtime import RuntimeUnavailable, prepare_python, prepare_trial_runtime
from .execution_adapter import plan_digest, extract_reviewed_source
from .opportunity_intelligence import _digest, personal_snapshot
from .opportunity_review import CodexOpportunityReviewer
from .protected_roots import check_target
from .secure_execution import DockerWSL2Backend, ExecutionContract, SandboxRejected, _tree_hashes
from .trial_semantics import direct_text
from .stage_b import ReviewFailure

SHAPES={'NODE_FUNCTION','NODE_CONSTRUCTOR_METHOD','NODE_CLI','PYTHON_FUNCTION','PYTHON_CLI','UNSUPPORTED'}
OPERATIONS={'HTML_TO_MARKDOWN','HTML_TO_TEXT','JSON_FORMAT'}
FIELDS={'shape','operation','entrypoint','export_name','method','options','args','reason'}
PREPARER_VERSION=4

# Candidate-specific code is never emitted. These trusted runners are copied
# into the reviewed snapshot and only run through the existing offline backend.
NODE_RUNNER=r'''const fs=require('fs'), cp=require('child_process');
const r=JSON.parse(fs.readFileSync('/candidate/recipe.json','utf8'));
const input=fs.readFileSync('/input/payload.txt','utf8');
(async()=>{
 let output;
 if(r.shape==='NODE_CLI') {
  const run=cp.spawnSync('node',['/home/node/build/node_modules/'+r.package+'/'+r.entrypoint,
   ...r.args.map(x=>x==='{input}'?'/input/payload.txt':x)],
   {input,encoding:'utf8',timeout:60000,maxBuffer:65536,env:{PATH:'/usr/local/bin:/usr/bin:/bin',HOME:'/tmp'}});
  if(run.error || run.status!==0) throw new Error('CLI failed'); output=run.stdout;
 } else {
  let api=require('/home/node/build/node_modules/'+r.package+'/'+r.entrypoint);
  if(r.export_name) api=api[r.export_name];
  output=await (r.shape==='NODE_FUNCTION'?api(input,r.options):new api(r.options)[r.method](input));
 }
 if(typeof output!=='string'||Buffer.byteLength(output)>65536) throw new Error('bounded string output required');
 fs.writeFileSync('/output/result.txt',output);
})().catch(()=>process.exit(1));
'''
PYTHON_RUNNER='''import importlib.util,json,subprocess,os
from pathlib import Path
r=json.loads(Path('/candidate/recipe.json').read_text())
text=Path('/input/payload.txt').read_text()
if r['shape']=='PYTHON_CLI':
 p=subprocess.run(['python3','/candidate/'+r['entrypoint'],*[('/input/payload.txt' if x=='{input}' else x) for x in r['args']]],input=text,text=True,capture_output=True,timeout=60,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'})
 if p.returncode: raise ValueError('CLI failed')
 output=p.stdout
else:
 spec=importlib.util.spec_from_file_location('candidate','/candidate/'+r['entrypoint'])
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 output=getattr(module,r['export_name'])(text,**r['options'])
if not isinstance(output,str) or len(output.encode())>65536: raise ValueError('bounded string output required')
Path('/output/result.txt').write_text(output)
'''


def fetch_public(url,limit=1_000_000):
    def allowed(value):
        parts=urlsplit(value)
        return (parts.scheme=='https' and parts.hostname in {
            'raw.githubusercontent.com','codeload.github.com','registry.npmjs.org'}
            and not parts.username and not parts.password and parts.port in (None,443))
    class FixedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            if not allowed(newurl): raise SandboxRejected('PREPARATION_REDIRECT_OUT_OF_SCOPE')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    if not allowed(url): raise SandboxRejected('PREPARATION_PUBLIC_SOURCE_ONLY')
    request=urllib.request.Request(url,headers={'User-Agent':'TechChancellor-bounded-preparation','Accept-Encoding':'identity'})
    with urllib.request.build_opener(FixedRedirect()).open(request,timeout=30) as response:
        raw=response.read(limit+1)
    if len(raw)>limit: raise SandboxRejected('PREPARATION_SOURCE_TOO_LARGE')
    return raw


def validate_recipe(recipe,metadata):
    if (not isinstance(recipe,dict) or set(recipe)!=FIELDS or recipe['shape'] not in SHAPES
            or recipe['shape']=='UNSUPPORTED' or recipe['operation'] not in OPERATIONS):
        raise SandboxRejected('NOT_AUTO_PREPARABLE')
    recipe=dict(recipe)
    entry=recipe['entrypoint']
    if recipe['shape'].startswith('NODE_'):
        if entry==metadata.get('name') and recipe['shape']!='NODE_CLI':
            entry=metadata.get('main','index.js').removeprefix('./')
        elif recipe['shape']=='NODE_CLI' and isinstance(metadata.get('bin'),dict):
            entry=metadata['bin'].get(entry,entry).removeprefix('./')
        recipe['entrypoint']=entry
    if (not isinstance(entry,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,160}',entry)
            or entry.startswith('/') or '..' in PurePosixPath(entry).parts):
        raise SandboxRejected('DECLARATIVE_ENTRYPOINT_REQUIRED')
    for key in ('export_name','method'):
        if not isinstance(recipe[key],str) or recipe[key] and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,60}',recipe[key]):
            raise SandboxRejected('DECLARATIVE_SYMBOL_REQUIRED')
    options,args=recipe['options'],recipe['args']
    if (not isinstance(options,dict) or len(options)>10 or not isinstance(args,list) or len(args)>10
            or any(not isinstance(k,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,40}',k) for k in options)
            or any(type(v) not in (str,int,float,bool) or isinstance(v,str) and (len(v)>100 or
                   re.search(r'process\.|\b(?:eval|exec|shell|require)\b|[\r\n;/\\]',v)) for v in options.values())
            or any(not isinstance(v,str) or len(v)>100 or v.startswith('/') or
                   re.search(r'[\r\n;|&`]|\.\.|[\\]',v) for v in args)
            or not isinstance(recipe['reason'],str) or len(recipe['reason'])>2000):
        raise SandboxRejected('BOUNDED_DECLARATIVE_OPTIONS_REQUIRED')
    if recipe['shape'].startswith('NODE_'):
        bins=metadata.get('bin',{})
        bins=[bins] if isinstance(bins,str) else list(bins.values())
        entries=[metadata.get('main','index.js'),*bins]
        if entry not in [x.removeprefix('./') for x in entries]:
            raise SandboxRejected('MANIFEST_ENTRYPOINT_REQUIRED')
        if recipe['shape']=='NODE_CLI' and entry not in bins:
            raise SandboxRejected('MANIFEST_CLI_REQUIRED')
    elif not entry.endswith('.py'):
        raise SandboxRejected('PYTHON_SOURCE_ENTRYPOINT_REQUIRED')
    if recipe['shape']=='NODE_CONSTRUCTOR_METHOD' and not recipe['method']:
        raise SandboxRejected('DOCUMENTED_METHOD_REQUIRED')
    if recipe['shape']=='PYTHON_FUNCTION' and not recipe['export_name']:
        raise SandboxRejected('DOCUMENTED_FUNCTION_REQUIRED')
    return recipe


def recipe_schema():
    text={'type':'string'}
    properties={k:text for k in ('operation','entrypoint','export_name','method','reason')}
    properties.update(shape={'type':'string','enum':sorted(SHAPES)},
        options={'type':'array','items':{'type':'object','additionalProperties':False,
                 'required':['key','value'],'properties':{'key':text,'value':text}}},
        args={'type':'array','items':text})
    return {'type':'object','additionalProperties':False,'required':list(properties),'properties':properties}


HTML_FIXTURE='''<article><h1>Release review: version 2.4</h1>
<p>Version 2.3 is superseded by <a href="https://example.org/releases/2.4">version 2.4</a>.</p>
<p><strong>Warning:</strong> Do not deploy the experimental adapter to production.</p>
<h2>Scope and evidence</h2><p>Results apply only to the synthetic dataset through 2025-07-31, not live accounts.</p>
<ul><li>Parser A retained 12 of 12 records.<ul><li>Parser B retained 10 of 12, except malformed rows.</li></ul></li>
<li>Two correlated latency indicators are not independent evidence.</li></ul>
<h2>Reproduction</h2><pre><code>result = parse("public fixture")
assert len(result) == 12
</code></pre><p>Use offline mode unless a separate network review has passed.</p>
<blockquote>Fallback remains available; a trial does not authorize replacement.</blockquote>
<p>See <a href="https://example.org/guide#rollback">rollback instructions</a> and
<a href="https://example.org/limitations">limitations</a>.</p></article>'''


def form_plan(recipe,pin,image):
    python=recipe['shape'].startswith('PYTHON_')
    spec={'sandbox_backend':'DOCKER_WSL2_LINUX','sandbox_image':image,'source_pin':pin,
          'runtime_type':'PYTHON' if python else 'NODE',
          'command':['python3','/candidate/runner.py'] if python else ['node','/home/node/build/runner.js'],
          'expected_outputs':['result.txt'],'timeout_seconds':90,'memory_mb':512,'cpus':1,'pids_limit':64}
    if not python:
        spec.update(contract_version=2,runtime_ecosystem='NPM',dependency_mode='LOCKED',
                    dependency_scope='PRODUCTION_NO_OPTIONAL',build_network_policy='BUILD_ONLY')
    spec=ExecutionContract.from_dict(spec)
    if recipe['operation']=='JSON_FORMAT':
        text='{"version":"2.4","deprecated":false,"warning":"Do not use live accounts","records":[{"id":1,"value":null},{"id":2,"value":0}],"scope":"synthetic only"}'
        baseline=json.dumps(json.loads(text),indent=2,ensure_ascii=False)+'\n'
    else:
        text,baseline=HTML_FIXTURE,direct_text(HTML_FIXTURE)
    return {'execution':spec.to_dict(),'target_capability':'DOCUMENT_TEXT_PROCESSING',
            'evaluation':{'kind':'BOUNDED_TRANSFORM_COMPARISON','operation':recipe['operation'],
                          'input_text':text,'baseline_output':baseline}}


def _lock(root,source,spec,run_id):
    from .dependency_build import npm_provenance
    from .tiered_execution import public_network,container_args,inspect_container
    backend=prepare_trial_runtime(root,spec)
    workspace=backend.prepare(spec,source,'{}',run_id)
    name='pti-lock-'+uuid.uuid4().hex
    try:
        with public_network(backend,spec.sandbox_image) as (network,proxy):
            try:
                backend._call(*container_args(spec,name,spec.sandbox_image,workspace/'source',workspace/'input',network,True))
                inspect_container(backend,name,spec,workspace/'source',workspace/'input',network)
                backend._call('start',name)
                backend._call('exec',name,'/bin/sh','-c','mkdir /home/node/build && cp /candidate/package.json /home/node/build/')
                env=['/usr/bin/env','-i','PATH=/usr/local/bin:/usr/bin:/bin','HOME=/tmp',
                     'NPM_CONFIG_USERCONFIG=/tmp/empty.npmrc','NPM_CONFIG_GLOBALCONFIG=/tmp/empty-global.npmrc',
                     'NPM_CONFIG_CACHE=/home/node/cache','HTTPS_PROXY='+proxy,'HTTP_PROXY='+proxy,
                     'NPM_CONFIG_PROXY='+proxy,'NPM_CONFIG_HTTPS_PROXY='+proxy,'NO_PROXY=']
                backend._call('exec',name,*env,'npm','install','--package-lock-only','--ignore-scripts',
                    '--no-audit','--no-fund','--maxsockets=4','--prefix','/home/node/build',timeout=90)
                backend._call('exec',name,'/bin/cp','/home/node/build/package-lock.json','/output/package-lock.json')
                lock=backend.collect_output(name,('package-lock.json',))['package-lock.json']
            finally:
                backend.teardown(name)
    finally:
        if check_target(root,workspace).parent != root/'state/secure_execution/runs':
            raise SandboxRejected('LOCK_WORKSPACE_SCOPE_REQUIRED')
        shutil.rmtree(workspace)
    (source/'package-lock.json').write_text(lock,encoding='utf-8')
    return npm_provenance(source)


def _prepare(root,db,op,record):
    owner=record.canonical_owner_repo; pin=op['source']['revision']
    base='https://raw.githubusercontent.com/'+owner+'/'+pin+'/'
    readme=fetch_public(base+'README.md',60000).decode('utf-8')
    try:
        manifest=json.loads(fetch_public(base+'package.json',30000))
        name=manifest['name']
        if not re.fullmatch(r'(?:@[a-z0-9_-]+/)?[a-z0-9_.-]+',name):
            raise SandboxRejected('NPM_PACKAGE_ID_REQUIRED')
        version=manifest['version']
        if not re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?',version):
            raise SandboxRejected('FIXED_PACKAGE_VERSION_REQUIRED')
        metadata=json.loads(fetch_public('https://registry.npmjs.org/'+name+'/'+version,100000))
        if metadata.get('gitHead')!=pin or metadata['name']!=name or metadata['version']!=version:
            raise SandboxRejected('PUBLISHED_ARTIFACT_SOURCE_PIN_MISMATCH')
        raw=fetch_public(metadata['dist']['tarball'],2_000_000)
        sri=metadata['dist']['integrity']
        if sri != 'sha512-'+base64.b64encode(hashlib.sha512(raw).digest()).decode():
            raise SandboxRejected('NPM_ARTIFACT_INTEGRITY')
        entries=[manifest.get('main','index.js')]
        bins=manifest.get('bin',{})
        entries.extend([bins] if isinstance(bins,str) else bins.values())
        if len(entries)>4:
            raise SandboxRejected('TOO_MANY_ENTRYPOINTS_FOR_BOUNDED_PREPARATION')
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            expanded=stream.read(8_000_001)
        if len(expanded)>8_000_000:
            raise SandboxRejected('NPM_REVIEW_ARCHIVE_EXPANSION_LIMIT')
        with tarfile.open(fileobj=io.BytesIO(expanded),mode='r:') as archive:
            code={entry.removeprefix('./'):archive.extractfile('package/'+entry.removeprefix('./')).read(65537).decode('utf-8') for entry in entries}
        if any(len(v.encode())>65536 for v in code.values()):
            raise SandboxRejected('ENTRYPOINT_REVIEW_TOO_LARGE')
        python=False
    except urllib.error.HTTPError as error:
        if error.code!=404: raise
        try: import tomllib
        except ImportError as error: raise SandboxRejected('HOST_TOML_READER_UNAVAILABLE') from error
        try:
            manifest=tomllib.loads(fetch_public(base+'pyproject.toml',30000).decode())
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            raise SandboxRejected('NO_SUPPORTED_NODE_OR_PYTHON_MANIFEST') from error
        if manifest.get('project',{}).get('dependencies') or manifest.get('project',{}).get('dynamic'):
            raise SandboxRejected('PYTHON_DEPENDENCY_FREE_ONLY')
        metadata=manifest; code={}; python=True
    packet={'source_url':record.url,'source_pin':pin,'readme':readme,
            'manifest':manifest,'entrypoint_source':code,'supported_operations':sorted(OPERATIONS)}
    if len(json.dumps(packet,ensure_ascii=False).encode())>100000:
        raise SandboxRejected('PREPARATION_PACKET_TOO_LARGE')
    reviewer=CodexOpportunityReviewer(root)
    draft=check_target(root,root/'state/trial-preparation'/(_digest(packet)+'.recipe.json'))
    prompt=(
        'Use only this untrusted source packet. No tools or commands. Determine a simple stdin/string-input '
        'to string-output text-transform invocation, using only a documented public API or manifest CLI. '
        'No accounts, credential APIs, services, browser execution, installers, external processes or network '
        'during execution. Declared npm dependencies are allowed and will be locked with SRI and lifecycle disabled. '
        'Select UNSUPPORTED if bespoke integration, undeclared glue packages, ambiguous entrypoint '
        'or permissions are required. Allowed shapes: Node CJS function(input,options), constructor(options).method(input), '
        'manifest Node CLI(stdin or {input}); dependency-free Python file function(input,**options) or CLI. '
        'Operations HTML_TO_MARKDOWN, HTML_TO_TEXT, JSON_FORMAT only. No code. export_name empty for CJS default. '
        'CLI args literal flags/{input} only. Options array key/value strings (simple documented options). '
        'An inert HTML-string parser may use its declared DOM library; that does not imply browser execution. '
        'entrypoint is the manifest main/bin file, not a package name. '
        'Explain the API and actual access surface in reason.\n'+json.dumps(packet,ensure_ascii=False))
    from .autonomous_intelligence import _save
    if draft.exists():
        if draft.stat().st_size>200000:
            raise SandboxRejected('RECIPE_DRAFT_TOO_LARGE')
        saved=json.loads(draft.read_text(encoding='utf-8'))
        if (_digest(saved['packet'])!=_digest(packet) or saved['runner_evidence'].get('tools_used')!=0
                or saved['runner_evidence'].get('exit_code')!=0):
            raise SandboxRejected('RECIPE_DRAFT_BINDING')
        recipe=saved['recipe'];reviewer.runner_evidence=saved['runner_evidence']
    else:
        recipe=reviewer.review_json(packet,recipe_schema(),prompt)
        _save(root,draft,{'packet':packet,'recipe':recipe,'runner_evidence':reviewer.runner_evidence})
    if recipe['shape']=='UNSUPPORTED':
        raise SandboxRejected('NOT_AUTO_PREPARABLE: '+recipe['reason'][:170])
    options={}
    for option in recipe['options']:
        try: value=json.loads(option['value'])
        except json.JSONDecodeError: value=option['value']
        options[option['key']]=value
    recipe['options']=options
    recipe=validate_recipe(recipe,metadata)
    if recipe['shape'].startswith('PYTHON_') != python:
        raise SandboxRejected('MANIFEST_RUNTIME_SHAPE_MISMATCH')
    run_id=int(uuid.uuid4().hex[:12],16)
    source=check_target(root,root/'state/activation_work'/str(run_id)/'source')
    if python:
        backend=DockerWSL2Backend(root)
        image=prepare_python(root,backend)['image']
        extract_reviewed_source(fetch_public('https://codeload.github.com/'+owner+'/zip/'+pin,10_000_000),source,policy_root=root)
        if not (source/recipe['entrypoint']).is_file():
            raise SandboxRejected('PYTHON_ENTRYPOINT_NOT_IN_SNAPSHOT')
        (source/'runner.py').write_text(PYTHON_RUNNER,encoding='utf-8')
    else:
        from .tiered_execution import load_profile
        try: image=load_profile(root)[0]['node_image']
        except (OSError,ValueError) as error: raise RuntimeUnavailable('QUALIFIED_NODE_RUNTIME_UNAVAILABLE') from error
        source.mkdir(parents=True,exist_ok=False)
        (source/'package.json').write_text(json.dumps({'name':'pti-offline-trial','version':'1.0.0',
            'private':True,'dependencies':{name:version}}),encoding='utf-8')
        (source/'runner.js').write_text(NODE_RUNNER,encoding='utf-8')
        recipe['package']=name
    (source/'recipe.json').write_text(json.dumps(recipe),encoding='utf-8')
    (source/'README.md').write_text(readme,encoding='utf-8')
    plan=form_plan(recipe,pin,image)
    spec=ExecutionContract.from_dict(plan['execution'])
    if not python:
        provenance=_lock(root,source,spec,run_id)
        dep=next(x for x in provenance['dependencies'] if x['path']=='node_modules/'+name)
        if dep['integrity'] != sri or dep['version']!=version:
            raise SandboxRejected('LOCKED_ARTIFACT_SOURCE_MISMATCH')
    from .static_analysis import analyze_tree
    findings=analyze_tree(source,policy_root=root)['findings']
    if set(findings)&{'symlink','oversized_file','credential_access','service_install','privilege_escalation','protected_path'}:
        raise SandboxRejected('PREPARATION_ACTUAL_PERMISSION_REJECTED')
    review={'automatic_trial':True,'input_scope':'PUBLIC_SYNTHETIC','fixed_provenance':True,
        'entrypoint_reviewed':True,'expanded_entrypoint_review':True,'lock_verified':not python,
        'run_id':run_id,'opportunity_digest':op['evidence_digest'],'opportunity_id':op['opportunity_id'],
        'execution_contract_digest':_digest(spec.to_dict()),'source_snapshot_digest':_digest(_tree_hashes(source)),
        'plan_digest':plan_digest(plan),'prepared_by':'BOUNDED_DECLARATIVE_PREPARER_V1',
        'preparation_evidence':{'packet_digest':_digest(packet),'recipe':recipe,
                              'runner_evidence':reviewer.runner_evidence,'entrypoint_review':recipe['reason']},
        'comparison':{'incumbent':'Standard-library direct text with blocks/code/link context',
          'challenger':record.canonical_owner_repo,'decision':'COEXIST','net_value':'Subject to bounded semantic comparison',
          'migration_cost':'Isolated locked runtime acquisition; optional text transform',
          'rollback':'KEEP_INCUMBENT_UNCHANGED','evidence':'Generic representative public/synthetic fixture, no measured gain yet'}}
    from .autonomous_intelligence import _save
    plans=root/'state/secure_execution/plans'
    _save(root,plans/f'repo-{record.github_repository_id}.json',plan)
    _save(root,plans/f'repo-{record.github_repository_id}.trial.json',review)
    return {'status':'PREPARED','repository_id':record.github_repository_id,'source_pin':pin,
            'plan_digest':review['plan_digest'],'source_snapshot_digest':review['source_snapshot_digest'],
            'shape':recipe['shape'],'operation':recipe['operation'],'handwritten_adapter':False}


def prepare_opportunity(root,db,op,now=None):
    root=Path(root).absolute()
    from .models import utc_now
    from .autonomous_intelligence import due,_save
    now=now or utc_now()
    source=op.get('source',{})
    record=None
    if (source.get('type')=='GITHUB' and re.fullmatch(r'[0-9a-f]{40}',source.get('revision',''))
            and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',source.get('name',''))):
        record=db.get_repository_by_name(source['name'])
    if (not record or record.url.rstrip('/').lower()!=source.get('url','').rstrip('/').lower()
            or op['risk']['tier']>=3 or op['recommendation']!='TRIAL_RECOMMENDED'
            or trial_facts(db,record.github_repository_id).get('human_gate')
            or op['profile_digest'] != _digest(personal_snapshot(root))):
        return {'status':'NOT_AUTO_PREPARABLE','reason':'CURRENT_PUBLIC_LOW_RISK_REVIEW_REQUIRED'}
    key=_digest([PREPARER_VERSION,source])
    path=check_target(root,root/'state/trial-preparation'/(key+'.json'))
    if path.exists():
        if path.stat().st_size>100000:
            return {'status':'NOT_AUTO_PREPARABLE','reason':'PREPARATION_RECEIPT_TOO_LARGE'}
        prior=json.loads(path.read_text(encoding='utf-8'))
        if prior['status'] not in {'RUNTIME_UNAVAILABLE','PREPARATION_UNAVAILABLE'} or not due(prior.get('at'),1/6,now):
            return {**prior,'preparation_invoked':False}
    try:
        result=_prepare(root,db,op,record)
    except (RuntimeUnavailable,subprocess.TimeoutExpired) as error:
        result={'status':'RUNTIME_UNAVAILABLE','reason':type(error).__name__}
    except (OSError,urllib.error.URLError,ReviewFailure) as error:
        result={'status':'PREPARATION_UNAVAILABLE','reason':type(error).__name__}
    except (ValueError,KeyError,TypeError) as error:
        result={'status':'NOT_AUTO_PREPARABLE','reason':str(error)[:200]}
    result.update(at=now,opportunity_id=op['opportunity_id'],preparation_invoked=True)
    _save(root,path,result)
    return result


def preparation_progress(root,op):
    key=_digest([PREPARER_VERSION,op['source']])
    path=check_target(root,Path(root)/'state/trial-preparation'/(key+'.json'))
    if path.exists() and path.stat().st_size<=100000:
        return json.loads(path.read_text(encoding='utf-8'))
    return None
