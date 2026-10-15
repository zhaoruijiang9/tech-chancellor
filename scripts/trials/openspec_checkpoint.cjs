// Pinned OpenSpec CLI, disposable workspace, reusable artifact checkpoint only.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const input=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
const root='/tmp/openspec-work';fs.mkdirSync(root);
const env={PATH:'/usr/local/bin:/usr/bin:/bin',HOME:'/tmp',LANG:'C.UTF-8',
 XDG_CONFIG_HOME:'/tmp/config',XDG_DATA_HOME:'/tmp/data',OPENSPEC_TELEMETRY:'0',DO_NOT_TRACK:'1',CI:'1',NO_COLOR:'1'};
const steps=[];
function run(args){const r=cp.spawnSync('node',['/home/node/build/bin/openspec.js',...args],{cwd:root,env,encoding:'utf8',timeout:15000,maxBuffer:65536});
 if(r.error||r.status!==0)throw new Error(r.stderr||'CLI_FAILED');steps.push({args,exit:r.status});return r.stdout;}
function write(file,text){if(!/^openspec\/[a-zA-Z0-9_./-]+$/.test(file)||file.split('/').some(x=>x==='..'||x===''))throw new Error('ARTIFACT_PATH');
 const p=path.join(root,file);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,text);}
if(!/^[a-z][a-z0-9-]{0,60}$/.test(input.change))throw new Error('CHANGE_ID');
if(input.checkpoint){for(const [file,text] of Object.entries(input.checkpoint))write(file,text);}
else {run(['init','--tools','none','--force']);run(['new','change',input.change]);
 for(const [file,text] of Object.entries(input.artifacts))write('openspec/changes/'+input.change+'/'+file,text);}
const status=JSON.parse(run(['status','--change',input.change,'--json']));
const apply=JSON.parse(run(['instructions','apply','--change',input.change,'--json']));
const validation=JSON.parse(run(['validate',input.change,'--json']));
const checkpoint={};function walk(dir){for(const e of fs.readdirSync(dir,{withFileTypes:true})){const p=path.join(dir,e.name);if(e.isDirectory())walk(p);else checkpoint[path.relative(root,p)]=fs.readFileSync(p,'utf8');}}walk(path.join(root,'openspec'));
const result={status,apply,validation,checkpoint,steps,hostIntegration:false,implementationExecuted:false,
 scope:'Typed change state and resume instructions from portable proposal/spec/design/task artifacts; task checkboxes are declared progress, not proof of implementation'};
const out=JSON.stringify(result);if(Buffer.byteLength(out)>65536)throw new Error('OUTPUT_BOUND');fs.writeFileSync('/output/result.json',out);
