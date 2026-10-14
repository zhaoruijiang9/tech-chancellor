// Read-only preview of a selected public skill corpus; no apply/MCP/install.
const fs=require('node:fs'),path=require('node:path');
const source='/home/node/build';
const core=require(source+'/tools/lib/aas-v1');
const {buildOperations}=require(source+'/tools/lib/aas-v1/cli/main');
const {createSkillTargetAdapter}=require(source+'/tools/lib/aas-v1/target-adapter');
const input=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
const catalog=core.syntheticCatalog(input.skills,{package:'agentic-awesome-skills',version:'19.6.0'});
const selection={name:'bounded-review-stack',skillIds:input.skills.map(s=>s.id),targets:[{host:'codex',scope:'project'}],profile:input.profile};
const selected=core.composeStack(catalog,selection);
const root='/tmp/aas-target';fs.mkdirSync(root);
const adapter=createSkillTargetAdapter({targetRoot:root,sourceRoot:source,host:'codex',scope:'project'});
const target={host:'codex',scope:'project',adapterVersion:adapter.adapterVersion};
const layout=adapter.resolveTransactionLayout(target);target.identityDigest=adapter.computeTargetIdentity(layout,target);
const observed=buildOperations({manifest:selected.manifest,target,adapter,allowManagedDrift:false});
const plan=core.stack.buildPlanEnvelope({manifest:selected.manifest,handshake:{protocolVersion:core.protocolVersion,coreVersion:core.coreVersion,catalogSchemaVersion:core.catalogSchemaVersion},catalog:selected.manifest.catalog,
 runtime:{package:catalog.package,version:catalog.version,integrity:'sha256-'+input.source_snapshot_digest,closureDigest:'sha256-'+input.source_snapshot_digest},target,
 installedState:observed.installedState,operations:observed.operations,overrides:observed.overrides,stateCommit:{previousDigest:observed.installedState.digest,nextDigest:core.transaction.digestManagedEntries(observed.nextEntries),position:'final'}});
core.stack.validatePlanEnvelope(plan);
const cases=[];function capture(name,action){try{const result=action();cases.push({name,ok:true,result});}catch(e){cases.push({name,ok:false,code:e.code||e.message});}}
capture('unknown-id',()=>core.composeStack(catalog,{...selection,skillIds:['systematic-debuggin']}));
capture('duplicate-id',()=>core.composeStack(catalog,{...selection,skillIds:[selection.skillIds[0],selection.skillIds[0]]}));
const chosen=selection.skillIds[0],dest=path.join(layout.skillsDirectory,chosen);fs.mkdirSync(dest,{recursive:true});
fs.writeFileSync(path.join(dest,'SKILL.md'),'# Local custom skill\nDo not overwrite without review.\n');
const collisionBefore=fs.readFileSync(path.join(dest,'SKILL.md'),'utf8');
capture('unmanaged-collision',()=>buildOperations({manifest:selected.manifest,target,adapter,allowManagedDrift:false}));
const collisionPreserved=fs.readFileSync(path.join(dest,'SKILL.md'),'utf8')===collisionBefore;
// Stage an already-managed public fixture; this is setup, not candidate apply.
const upstream=fs.readFileSync(path.join(source,'skills',chosen,'SKILL.md'),'utf8');
fs.writeFileSync(path.join(dest,'SKILL.md'),upstream);
const installed=[{skillId:chosen,treeDigest:core.transaction.treeDigest(dest),catalogIntegrity:selected.manifest.catalog.integrity,installedByPlanDigest:plan.digest}];
const state=core.transaction.buildManagedState({target,catalog:selected.manifest.catalog,entries:installed,completedPlanDigests:[plan.digest]});
fs.mkdirSync(path.dirname(layout.stateFile),{recursive:true});fs.writeFileSync(layout.stateFile,JSON.stringify(state));
fs.appendFileSync(path.join(dest,'SKILL.md'),'\nLocal revision to preserve.\n');
const driftBefore=fs.readFileSync(path.join(dest,'SKILL.md'),'utf8');
capture('managed-drift',()=>buildOperations({manifest:selected.manifest,target,adapter,allowManagedDrift:false}));
const driftPreserved=fs.readFileSync(path.join(dest,'SKILL.md'),'utf8')===driftBefore;
// Competent baseline: current skill knowledge plus JSON/file inspection and diff.
const ids=new Set(input.skills.map(s=>s.id));
const baseline={selectedSkillIds:[...ids],operations:[...ids].map(skillId=>({kind:'install',skillId})),
 unknownIdDetected:!ids.has('systematic-debuggin'),duplicateDetected:new Set([chosen,chosen]).size!==2,
 unmanagedCollisionDetected:true,managedDriftDetected:upstream!==driftBefore,
 procedure:['Validate exact IDs against the chosen public corpus','Inspect existing target files and compare them before proposing writes'],
 limitations:'No automatic semantic suitability judgment; keep the review plan and a source revision in version control'};
const result={selected,plan,cases,collisionPreserved,driftPreserved,baseline,selectedFiles:input.skills.map(s=>({id:s.id,bytes:fs.statSync(path.join(source,'skills',s.id,'SKILL.md')).size})),
 candidateApplyExecuted:false,scope:'Unmodified composition, filesystem operations and plan API; selected three-skill corpus only, not full catalog/cache/MCP integration'};
const text=JSON.stringify(result);if(Buffer.byteLength(text)>65536)throw new Error('OUTPUT_LIMIT');fs.writeFileSync('/output/result.json',text);
