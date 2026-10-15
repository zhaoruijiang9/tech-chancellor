// Boolean constraint solving with upstream MiniSat; no free-form code/expressions.
const fs=require('node:fs'),Logic=require('/home/node/build/node_modules/logic-solver');
const p=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
if(!Array.isArray(p.variables)||p.variables.length<1||p.variables.length>64||new Set(p.variables).size!==p.variables.length||p.variables.some(v=>typeof v!=='string'||!/^[A-Za-z][A-Za-z0-9_]{0,39}$/.test(v)))throw Error('VARIABLE_BOUND');
const names=new Set(p.variables),solver=new Logic.Solver();
function literal(v){if(typeof v!=='string'||!names.has(v.replace(/^!/,'')))throw Error('DECLARED_LITERAL_REQUIRED');return v.startsWith('!')?Logic.not(v.slice(1)):v;}
if(!Array.isArray(p.constraints)||p.constraints.length>256)throw Error('CONSTRAINT_BOUND');
for(const c of p.constraints){
 if(!Array.isArray(c.terms)||!c.terms.length||c.terms.length>64)throw Error('TERMS_BOUND');const a=c.terms.map(literal);
 if(c.op==='any')solver.require(Logic.or(a));else if(c.op==='exactlyOne')solver.require(Logic.exactlyOne(a));
 else if(c.op==='atMostOne')solver.require(Logic.atMostOne(a));else if(c.op==='all')solver.require(Logic.and(a));
 else if(c.op==='implies'&&a.length===2)solver.require(Logic.implies(...a));else throw Error('UNSUPPORTED_CONSTRAINT');
}
let solution=solver.solve(),cost=null;
if(solution&&p.costs){const entries=Object.entries(p.costs);if(entries.length>64||entries.some(([v,w])=>!names.has(v)||!Number.isInteger(w)||w<0||w>1000000))throw Error('COST_BOUND');
 const variables=entries.map(e=>e[0]),weights=entries.map(e=>e[1]);solution=solver.minimizeWeightedSum(solution,variables,weights);cost=solution.getWeightedSum(variables,weights);}
const result={satisfiable:!!solution,selected:solution?solution.getTrueVars():[],assignment:solution?solution.getMap():null,minimum_cost:cost,scope:'Boolean feasibility and optional weighted minimum; no scheduling/calendar or unsat-core claim'};
fs.writeFileSync('/output/result.json',JSON.stringify(result));
