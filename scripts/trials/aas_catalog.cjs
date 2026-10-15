// Full pinned offline catalog through upstream Core/MCP; no host MCP setup/apply.
const fs=require('node:fs'),core=require('/home/node/build/tools/lib/aas-v1');
const input=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
const root='/home/node/build', catalog=core.loadBundledCatalog({root});
const search=core.searchSkills(catalog,{query:input.query,limit:Math.min(input.limit||5,10),matchMode:'all'});
const ids=input.skillIds||search.results.slice(0,3).map(s=>s.id);
const selected=core.composeStack(catalog,{name:'reviewed-task-stack',skillIds:ids,targets:[{host:'codex',scope:'project'}],profile:input.profile});
const skillFiles=require(root+'/tools/lib/aas-v1/skill-files');
const {readUntrustedContent,McpServer}=require(root+'/tools/lib/aas-v1/mcp/server');
const skills=ids.map(id=>({skill:core.getSkill(catalog,id),files:skillFiles.listSkillFiles(catalog,{id,limit:5}),
 content:readUntrustedContent(core.getSkill(catalog,id),root)}));
const result={catalog:{count:catalog.skills.length,digest:catalog.digest,version:catalog.version},search,selected,skills,
 installed:false,semanticSuitability:'Human/agent review required; lexical relevance is not suitability proof'};
(async()=>{const server=new McpServer({root,catalog});
 const initialize=await server.handle({jsonrpc:'2.0',id:1,method:'initialize',params:{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'bounded-trial',version:'1'}}});
 await server.handle({jsonrpc:'2.0',method:'notifications/initialized'});
 const response=await server.handle({jsonrpc:'2.0',id:2,method:'tools/call',params:{name:'search_skills',arguments:{query:input.query,limit:5}}});
 result.mcp={initialize,response,scope:'Actual in-process JSON-RPC handler; host/transport registration not tested'};
 const out=JSON.stringify(result);if(Buffer.byteLength(out)>65536)throw new Error('OUTPUT_BOUND');fs.writeFileSync('/output/result.json',out);
})().catch(e=>{console.error(e);process.exit(1)});
