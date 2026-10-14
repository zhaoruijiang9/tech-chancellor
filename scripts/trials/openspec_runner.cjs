// Candidate-specific fixture controller; executed only in the offline sandbox.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const input=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
const root='/tmp/openspec-fixture', baseline='/tmp/direct-fixture';
for(const dir of [root,baseline]){fs.mkdirSync(dir);fs.writeFileSync(path.join(dir,'format.cjs'),input.before);fs.writeFileSync(path.join(dir,'checks.cjs'),input.checks);}
const cli='/home/node/build/bin/openspec.js', steps=[];
const env={...process.env,HOME:'/tmp',XDG_CONFIG_HOME:'/tmp/config',XDG_DATA_HOME:'/tmp/data',OPENSPEC_TELEMETRY:'0',DO_NOT_TRACK:'1',NO_COLOR:'1',CI:'1'};
function run(args, cwd=root){
 const r=cp.spawnSync(process.execPath,args,{cwd,env,encoding:'utf8',timeout:15000,maxBuffer:65536});
 if(r.error)throw r.error;
 return {args,exit:r.status,stdout:r.stdout,stderr:r.stderr};
}
function command(args){const r=run([cli,...args]);steps.push(r);if(r.exit!==0)throw new Error(JSON.stringify(r));return r;}
// Fair baseline already has a frozen prompt/plan and verification, not zero planning.
fs.writeFileSync(path.join(baseline,'PLAN.md'),input.baseline_plan);
const baselineBefore=run(['checks.cjs'],baseline);
fs.writeFileSync(path.join(baseline,'format.cjs'),input.after);
fs.writeFileSync(path.join(baseline,'PLAN.md'),input.baseline_plan.replaceAll('- [ ]','- [x]'));
const baselineAfter=run(['checks.cjs'],baseline);
const baselineResume={filesRead:['PLAN.md','checks.cjs'],nextAction:'Implement unchecked tasks, then run the declared checks',artifactFiles:1};
command(['init','--tools','none','--force']);
command(['new','change','json-report']);
const empty=command(['status','--change','json-report','--json']);
const proposalInstructions=command(['instructions','proposal','--change','json-report','--json']);
const change=path.join(root,'openspec/changes/json-report');
for(const [file,text] of Object.entries(input.artifacts)){const p=path.join(change,file);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,text);}
const resume=command(['status','--change','json-report','--json']);
const apply=command(['instructions','apply','--change','json-report','--json']);
const validate=command(['validate','json-report','--json']);
const before=run(['checks.cjs']);
fs.writeFileSync(path.join(root,'format.cjs'),input.after);
fs.writeFileSync(path.join(change,'tasks.md'),input.artifacts['tasks.md'].replaceAll('- [ ]','- [x]'));
const after=run(['checks.cjs']);
command(['archive','json-report','--yes']);
const spec=fs.readFileSync(path.join(root,'openspec/specs/report-format/spec.md'),'utf8');
const archived=fs.readdirSync(path.join(root,'openspec/changes/archive'));
const files=[];function walk(dir){for(const e of fs.readdirSync(dir,{withFileTypes:true})){const p=path.join(dir,e.name);if(e.isDirectory())walk(p);else files.push(path.relative(root,p));}}walk(root);
const result={steps,empty:JSON.parse(empty.stdout),resume:JSON.parse(resume.stdout),apply:JSON.parse(apply.stdout),validation:JSON.parse(validate.stdout),before,after,archived,spec,files,
 baseline:{before:baselineBefore,after:baselineAfter,resume:baselineResume,plan:fs.readFileSync(path.join(baseline,'PLAN.md'),'utf8')},
 scope:'Same authored requirements, implementation and four functional checks; no external model, agent integration or real user repo'};
const output=JSON.stringify(result);if(Buffer.byteLength(output)>65536)throw new Error('OUTPUT_LIMIT');
fs.writeFileSync('/output/result.json',output);
