"use strict";

const state = {
  summary: null, view: 'home', capabilities: [], documents: [], activity: [], detailId: null,
  librarySection: 'mine', libraryQuery: '', category: '', mode: 'grid', limit: 30,
  activityFilter: 'all', activityQuery: '', documentQuery: '', documentCategory: '',
  runtime: 'loading', docs: 'loading', loading: false, version: 0, page: 0,
  acknowledged: new Map(), saving: new Set(), uncertain: new Set()
};
const paths = {
  home:'M3 10 12 3l9 7v10H3z M9 20v-7h6v7',
  library:'M4 4v16M9 4v16M14 5l6 14M4 8h5',
  pulse:'M2 12h5l3-8 4 16 3-8h5',
  monitor:'M3 4h18v13H3z M8 21h8M12 17v4 M7 12l3-3 3 3 4-4',
  book:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  search:'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0 M15 15l6 6',
  refresh:'M20 11a8 8 0 1 0-2 7 M20 4v7h-7',
  sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  close:'M6 6l12 12M18 6 6 18',
  grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  list:'M4 5h1M4 12h1M4 19h1M9 5h11M9 12h11M9 19h11',
  arrow:'M4 12h15M13 5l7 7-7 7',
  up:'M12 20V4M5 11l7-7 7 7', chevron:'M6 15l6-6 6 6',
  branch:'M6 8a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5v8 M6 21a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5 M18 10a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5c0 6-12 2-12 6',
  file:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h5',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  check:'M5 12l5 5 9-10', code:'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
  audio:'M3 10v4M7 6v12M12 3v18M17 7v10M21 10v4',
  sum:'M18 6V4H5l8 8-8 8h13v-2', map:'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v6l4 2',
  shield:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 12l3 3 5-6'
};
function icon(key) {
  return `<svg class="line-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[key] || paths.layers}"/></svg>`;
}
function entityIcon(item) {
  const id = item.capability_id || item.method_id || '';
  const match = [[/PAPER|SYNTHESIS/,'book'],[/SPEECH/,'audio'],[/ALGEBRA|OPTIMIZATION/,'sum'],
    [/ARCHITECTURE|GRAPH|BRANCH/,'branch'],[/CODE/,'code'],[/SPEC|TEXT/,'file'],[/GEOSPATIAL/,'map'],
    [/SCORING/,'monitor'],[/VERIFICATION/,'check'],[/DISCOVERY/,'search'],[/ISOLATED|NETWORK/,'shield']].find(row=>row[0].test(id));
  const key = match ? match[1] : 'layers';
  return `<span class="entity-icon symbol-${key}">${icon(key)}</span>`;
}
function sourceFor(name) {
  return typeof name==='string' && name ? state.sources?.get(name.toLowerCase()) : undefined;
}
function sourceLink(name, label) {
  const card = sourceFor(name);
  return card ? `<a href="#capability/${encodeURIComponent(card.repository)}">${esc(label || name)}</a>`
    : `<span>${esc(label || name || '来源未登记')}</span>`;
}
function safeLink(url) {
  try { const u = new URL(url); return u.protocol === 'https:' && !u.username && !u.password ? esc(u.href) : ''; }
  catch (_) { return ''; }
}
function sourceNames(item) {
  return item.repository || item.source_name || (item.implementations || []).map(x=>x.source_name).filter(Boolean).join(' · ');
}
function summaryText(item) {
  return item.brief?.detail || item.brief?.why || '';
}
function shortTime(value) {
  const day = new Date(value);
  return value && !isNaN(day) ? day.toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}) : '暂无时间';
}
function sectionTitle(title, link, action) {
  return `<div class="section-head"><h2>${esc(title)}</h2>${link ? `<a class="text-button" href="${link}">${esc(action)} ${icon('arrow')}</a>` : ''}</div>`;
}
var app = document.querySelector('#app');
var VIEW_LABELS = {home:'总览',capabilities:'工具箱',activity:'最近动态',system:'系统状态',documents:'文档'};
var NAME_MAP = {'tt-a1i/archify':'Archify','github/spec-kit':'Spec Kit','bmad-code-org/BMAD-METHOD':'BMAD Method','langchain-ai/langchain':'LangChain','coleam00/archon':'Archon','TauricResearch/TradingAgents':'TradingAgents','nieledran/backtesting-engine':'backtesting-engine','sentrux/sentrux':'Sentrux'};
var CATEGORY_MAP = {'AI_AGENT':'智能助手','AI_EXPERIENCE':'智能应用','QUANT_DATA':'数据分析','WATCHLIST':'观察清单','DEVELOPER_TOOL':'开发工具','KNOWLEDGE':'知识与方法','RESEARCH_LEARNING':'研究与学习','PRODUCTIVITY':'效率工具','BUSINESS_MONEY':'商业与财务','CHANGE_SIGNAL':'更新动态','GENERAL':'其他'};
function esc(value) { return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function date(value, technical) { if (!value) return '暂无'; var d = new Date(value); if (isNaN(d.getTime())) return String(value); return d.toLocaleString('zh-CN', technical ? {hour12:false} : {year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}); }
function displayName(repo) { return NAME_MAP[repo] || String(repo || '未命名能力').split('/').pop().replace(/[-_]+/g, ' '); }
function category(value) { return CATEGORY_MAP[value] || String(value || '其他').replace(/_/g, ' '); }
function getJSON(url) { return fetch(url, {cache:'no-store'}).then(function (response) { if (!response.ok) throw new Error(response.statusText); return response.json(); }); }
function postJSON(url, payload) { return fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}).then(function (response) { return response.json().then(function (body) { if (!response.ok) throw new Error(body.error || response.statusText); return body; }); }); }
function quietState(title, detail, symbol='layers') {
  return `<div class="quiet-state"><span class="quiet-mark">${icon(symbol)}</span>
    <div><strong>${esc(title)}</strong><p>${esc(detail)}</p></div></div>`;
}
function viewHeader(kicker, title, subtitle, extra) { return '<div class="page-head"><div><span class="kicker">' + esc(kicker) + '</span><h1>' + esc(title) + '</h1><p>' + esc(subtitle) + '</p></div>' + (extra || '') + '</div>'; }
function entityRoute(item) { return item.capability_id ? '#ability/' + encodeURIComponent(item.capability_id) : item.method_id ? '#method/' + encodeURIComponent(item.method_id) : '#capability/' + encodeURIComponent(item.repository); }
function entityStatus(item) { return item.method_id ? 'ADOPTED_METHOD' : item.capability_id ? ((item.personal_states || []).indexOf('USED') >= 0 ? 'USED' : 'USABLE') : item.human_category; }
function initTheme() {
  var select = document.querySelector('#theme-select');
  var system = window.matchMedia('(prefers-color-scheme: dark)');
  var key = 'techchancellor-theme';
  let saved;
  try { saved = localStorage.getItem(key); } catch (_) { saved = 'system'; }
  select.value = saved === 'dark' || saved === 'light' ? saved : 'system';
  function refreshTheme() {
    var theme = select.value === 'system' ? (system.matches ? 'dark' : 'light') : select.value;
    document.documentElement.setAttribute('data-theme', theme);
  }
  refreshTheme();
  system.addEventListener('change', refreshTheme);
  select.addEventListener('change', function () {
    refreshTheme();
    try { localStorage.setItem(key, select.value); } catch (_) { /* Session only. */ }
  });
}

const finder=document.querySelector('#finder'), finderInput=document.querySelector('#finder-input');
const refreshButton=document.querySelector('[data-action="refresh"]');
const defaultFilters={libraryQuery:'',category:'',descriptions:null,trial:'',age:'',limit:30,activityQuery:'',documentQuery:'',documentCategory:''};
const notices=document.querySelector('#notice');
let noticeTimer;
function announce(message,error=false) {
  clearTimeout(noticeTimer);
  notices.hidden=false;
  notices.className=error?'error':'';
  notices.textContent=message;
  noticeTimer=setTimeout(()=>{notices.hidden=true;},error?6500:3200);
}
function remember(focus) {
  const filters={};
  Object.keys(defaultFilters).forEach(k=>filters[k]=state[k]);
  const expanded=Array.from(app.querySelectorAll('details[data-remember][open]'),el=>el.dataset.remember);
  history.replaceState({...history.state,filters,top:scrollY,focus,expanded},'',location.href);
}
function navigate(hash, focus) {
  if (!hash.startsWith('#')) return;
  if (hash===location.hash) {window.scrollTo(0,0);return;}
  remember(focus);
  history.pushState({from:location.hash||'#home',fromLabel:document.querySelector('#current-view-label').textContent},'',hash);
  routeFromHash();
}
function goLink(event) {
  const anchor=event.target.closest('a[href^="#"]');
  if(!anchor||event.defaultPrevented||event.button!==0||event.ctrlKey||event.altKey||event.metaKey||event.shiftKey)return;
  const hash=anchor.getAttribute('href');
  event.preventDefault();
  if (anchor.hasAttribute('data-back') && history.state?.from) {
    history.back();
  } else {
    navigate(hash,hash);
  }
}
function breadcrumb(title,fallback,label) {
  const from=history.state?.from;
  const text=history.state?.fromLabel || label;
  return `<nav class="breadcrumb" aria-label="当前位置"><a data-back href="${esc(from||fallback)}">← 返回${esc(text)}</a>
    <span aria-hidden="true">/</span><strong>${esc(title)}</strong></nav>`;
}
function markView(view,title) {
  state.view=view;
  state.detailId=null;
  document.body.dataset.currentView = state.view;
  document.querySelectorAll('.nav-item').forEach(nav=>{
    const active=nav.dataset.view===view;
    nav.classList.toggle('active',active);
    if (active) nav.setAttribute('aria-current','page'); else nav.removeAttribute('aria-current');
  });
  document.title=title+' · 技术丞相';
  document.querySelector('#current-view-label').textContent=title;
}
function showMissing() {
  markView('capabilities','项目未找到');
  app.innerHTML=`${breadcrumb('找不到这条记录','#capabilities','工具箱')}
    <section class="quiet-state"><div><h1>找不到这条记录</h1><p>可能已更名，或者还没有完整的评审资料。</p>
    <button class="primary-button" data-action="find">换个名字查找</button></div></section>`;
}
function renderRoute(route) {
  const [type,key='',value='',reason='',age='']=route.split('/');
  switch(type){
    case 'home':
      markView('home','首页'); renderHome(); break;
    case 'capabilities':
      state.librarySection=Object.hasOwn(SECTIONS,key)?key:'mine';
      state.ideaGroup=key==='suggestions'&&Object.hasOwn(IDEA_GROUPS,value)&&
        libraryItems(key).some(x=>ideaGroup(x)===value)?value:'all';
      markView('capabilities',SECTIONS[state.librarySection][0]); renderCapabilities(); break;
    case 'reviews':
      state.reviewPeriod=Object.hasOwn(PERIODS,key)?key:'all';
      state.outcome=Object.hasOwn(OUTCOMES,value)?value:'all';
      if(!history.state?.filters) {
        if(reason==='trials'&&Object.hasOwn(TRIALS,age))state.trial=age;
        else {
          if(/^[a-z_]+$/.test(reason))state.category=reason;
          if(state.reviewPeriod==='recent'&&Object.hasOwn(AGES,age))state.age=age;
        }
      }
      markView('capabilities','评审结果'); renderReviews(); break;
    case 'method':
    case 'ability': {
      const isMethod=type==='method';
      const entries=isMethod?state.summary.method_entities:state.summary.capability_entities.concat(state.summary.infrastructure_entities);
      const entity=entries.find(x=>(isMethod?x.method_id:x.capability_id)===decodeURIComponent(key));
      if(!entity) return showMissing();
      markView('capabilities',isMethod?'做法说明':'工具说明'); renderEntityDetail(entity); break;
    }
    case 'capability': {
      const card=sourceFor(decodeURIComponent(route.slice(11)));
      if(!card) return showMissing();
      markView('capabilities','项目详情'); renderCapabilityDetail(card); break;
    }
    case 'activity':
      state.activityFilter=['scans','discoveries','changes'].includes(key)?key:'all';
      markView('activity','最近动态');renderActivity();break;
    case 'system':
      markView('system','运行状态');renderSystem();break;
    case 'document':
      markView('documents','文档原文');openDocument(decodeURIComponent(route.slice(9)));break;
    case 'documents':
      markView('documents','文档');renderDocuments();break;
    default: showMissing();
  }
}
function routeFromHash() {
  if(!state.summary)return;
  const current=++state.page;
  Object.assign(state,defaultFilters,history.state?.filters||{});
  try {renderRoute(location.hash.slice(1)||'home');}
  catch(error){if(error instanceof URIError) showMissing(); else throw error;}
  app.focus({preventScroll:true});
  const saved=history.state;
  const restore=()=>{
    if(state.page!==current)return;
    if(saved?.focus) {
      const link=Array.from(app.querySelectorAll('a')).find(a=>a.getAttribute('href')===saved.focus);
      if(link)link.focus({preventScroll:true});
    }
    window.scrollTo(0,saved?.top||0);
  };
  restore();
  requestAnimationFrame(restore);
}
function updateHealth(){
  const status=document.querySelector('#global-health');
  const h=state.summary?.health;
  const ok=state.runtime==='ok';
  document.body.dataset.isolation=state.runtime==='loading'?'loading':ok?isolationState(h):'unknown';
  const issues=ok?systemIssues(h).length:0;
  const success=ok&&!issues&&h.status==='HEALTHY';
  const summary=state.runtime==='loading'?'核对中':!ok?'状态未知':issues?issues+' 类提醒':success?'运行正常':'待核实';
  status.className='rail-health '+(success?'is-ok':state.runtime==='loading'?'':'has-warning');
  status.querySelector('span:last-child').textContent=summary;
  status.setAttribute('aria-label','运行状态，'+summary);
  status.title=summary;
  for(const slot of app.querySelectorAll('[data-trial-stop]'))slot.innerHTML=trialStopLink();
}
let runtimeRequest=0, docRequest=0;
async function loadRuntime(refresh=false) {
  const request=++runtimeRequest;
  state.runtime='loading';
  updateHealth();
  if(state.view==='system')renderSystem();
  try {
    const data=await getJSON('/api/runtime'+(refresh?'?refresh=1':''));
    if(request!==runtimeRequest)return;
    if(!data?.health?.status)throw new Error('missing status');
    Object.assign(state.summary,data);
    state.runtime='ok';
  } catch(_) {
    if(request!==runtimeRequest)return;
    state.runtime='error';
  }
  updateHealth();
  if(state.view==='system')renderSystem();
}
async function loadDocs() {
  const request=++docRequest;
  state.docs='loading';
  if(location.hash==='#documents')renderDocuments();
  try {
    const data=await getJSON('/api/documents');
    if(request!==docRequest)return;
    state.documents=data.items||[];
    state.docs='ok';
  }catch(_) {
    if(request!==docRequest)return;
    state.docs='error';
  }
  if(location.hash==='#documents')renderDocuments();
  if(finder.open)showResults();
}
function useWorkspace(data) {
  state.summary=data.summary;
  state.capabilities=data.items;
  state.activity=data.activity;
  state.sources=new Map(data.items.map(x=>[x.repository.toLowerCase(),x]));
  state.uncertain.clear();
  for(const [repo,choice] of state.acknowledged) {
    const current=sourceFor(repo);
    if (!current || current.human_decision?.label!==choice.label) state.acknowledged.delete(repo);
    else choice.stale=false;
  }
  const counts=new Map();
  state.capabilities.forEach(item=>counts.set(item.brief.title,(counts.get(item.brief.title)||0)+1));
  state.repeated=new Set(Array.from(counts).filter(row=>row[1]>1).map(row=>row[0]));
  const now=new Date().toLocaleTimeString('zh-CN',{hour12:false});
  document.querySelector('#last-refresh').textContent='本机数据更新于 '+now;
}
async function load() {
  if(state.loading || state.saving.size) return;
  const refresh=!!state.summary;
  state.loading=true;
  refreshButton.disabled=true;
  refreshButton.setAttribute('aria-busy','true');
  if(!refresh) app.innerHTML=loading('正在读取本机的工具和评审记录…');
  else {remember();announce('正在更新本机数据…');}
  try {
    const data=await getJSON('/api/workspace');
    if(refresh)remember();
    useWorkspace(data);
    state.runtime='loading';
    routeFromHash();
    if(refresh)announce('项目和工具已更新');
    if(finder.open)showResults();
    loadRuntime(refresh);
    loadDocs();
  }catch(error){
    console.error(error);
    if(refresh)announce('刷新失败，仍显示上次读到的内容。',true);
    else {
      app.innerHTML=unavailable('暂时读不到本机资料，请确认本地服务还在运行。','refresh');
      state.runtime='error';updateHealth();
    }
  }finally{
    state.loading=false;refreshButton.disabled=false;refreshButton.removeAttribute('aria-busy');
  }
}
async function submitFeedback(button) {
  const {feedbackRepository:repository,feedbackLabel:label}=button.dataset;
  const target=sourceFor(repository);
  if(state.loading || state.saving.size){
    announce('正在更新，请稍后再选择。');return;
  }
  if(state.uncertain.has(repository)||state.acknowledged.has(repository)||!target?.human_action_required||
      target.decision_kind!=='FEEDBACK' || !Object.hasOwn(ACTIONS,label))return;
  state.saving.add(repository);
  refreshButton.disabled=true;
  const panel=button.closest('.decision-panel');
  panel.querySelectorAll('button').forEach(btn=>{btn.disabled=true;});
  panel.querySelector('.decision-message').textContent='正在记录…';
  let confirmed=false;
  try{
    const result=await postJSON('/api/feedback',{repository,label,note:'本地工具箱中的选择'});
    if(result.status!=='FEEDBACK_RECORDED')throw new Error('not saved');
    confirmed=true;
    state.acknowledged.set(repository,{label,stale:true});
    announce('已记录“'+ACTIONS[label]+'”，正在更新列表…');
    const data=await getJSON('/api/workspace');
    const runtime={health:state.summary.health,secure_execution:state.summary.secure_execution,execution_profiles:state.summary.execution_profiles};
    useWorkspace(data);
    Object.assign(state.summary,runtime);
    state.acknowledged.set(repository,{label,stale:false});
    announce('已记录“'+ACTIONS[label]+'”');
  } catch(_) {
    if(!confirmed)state.uncertain.add(repository);
    announce(confirmed?'已记录，列表暂时没有更新。无需重复提交。':'无法确认是否记录成功，请刷新后核对。',true);
  } finally {
    state.saving.delete(repository);
    refreshButton.disabled=false;
    if(state.detailId===repository && state.view==='capabilities'){
      renderCapabilityDetail(sourceFor(repository)||target);
      const notice=app.querySelector('.saved,.decision-message');
      if(notice){
        notice.setAttribute('tabindex','-1');notice.focus({preventScroll:true});
      }
    } else if(confirmed && !state.detailId && ['home','capabilities'].includes(state.view)) {
      remember();routeFromHash();
    }
  }
}

let found=[], cursor=0;
function showResults(){
  const q=finderInput.value.trim(), score=searchScore(q);
  const results=document.querySelector('#finder-results'), hint=document.querySelector('#finder-hint');
  const choices=Object.entries(SECTIONS).map(([key,[label]])=>({title:label,type:'工具箱',link:'#capabilities/'+key}));
  choices.push({title:'查看评审结果',type:'项目',link:'#reviews/all/all'},{title:'查看运行状态',type:'系统',link:'#system'});
  const entries=state.summary?Object.keys(SECTIONS).flatMap(section=>libraryItems(section).map(item=>({
    title:entityName(item),type:SECTIONS[section][0],text:searchText(item),link:entityRoute(item),
    source:sourceNames(item),preferred:section==='mine'||section==='methods',isolated:item.requires_isolation
  }))):[];
  if(q && state.summary){
    const known=new Set(entries.map(x=>x.link));
    entries.push(...state.capabilities.filter(x=>!known.has(entityRoute(x)) && score(x.repository)).map(item=>({
      title:entityName(item),type:'来源项目',source:item.repository,link:entityRoute(item)
    })));
  }
  const docs=state.documents.map(item=>({title:docName(item),type:'文档',text:item.title+' '+item.path,link:'#document/'+encodeURIComponent(item.path)}));
  const all=q?[...entries,...choices,...docs]:[...choices,...entries.slice(0,2)];
  const matches=q?rankedMatches(all,score):all;
  found=matches.slice(0,30);cursor=0;
  hint.textContent=!q?'常用入口':!matches.length?'没有匹配结果。换个关键词试试。':
    '找到 '+matches.length+' 项'+(matches.length>found.length?'，显示前 30 项':'');
  if(state.docs==='error')hint.textContent+='　暂时无法搜索文档。';
  results.innerHTML=found.map((x,i)=>`<div id="match-${i}" role="option" data-match="${i}">
    <span>${esc(x.title)}${x.source&&/[a-z]/i.test(q)&&score(x.source)>=3?`<small class="match-source">${esc(x.source)}</small>`:''}</span>
    <small>${esc(x.type)}${x.isolated?'<span class="match-offline">暂时不能运行</span>':''}</small></div>`).join('');
  highlightResult(0);
}
function highlightResult(index) {
  if (!found.length){finderInput.removeAttribute('aria-activedescendant');return;}
  cursor=(index+found.length)%found.length;
  finder.querySelectorAll('[role=option]').forEach((node,i)=>node.setAttribute('aria-selected',String(i===cursor)));
  const row=finder.querySelector('#match-'+cursor);
  finderInput.setAttribute('aria-activedescendant',row.id);
  row.scrollIntoView({block:'nearest'});
}
function openFinder(seed='') {
  if(finder.open)return;
  if(!state.summary){announce('资料读完后就可以搜索。');return;}
  finderInput.value=seed;
  finder.showModal();
  finderInput.focus();
  showResults();
}
function selectResult(index) {
  if(!found[index])return;
  finder.close();
  navigate(found[index].link);
}
finderInput.addEventListener('input',showResults);
finderInput.addEventListener('keydown',event=>{
  if(event.isComposing)return;
  if(event.key==='ArrowDown'||event.key==='ArrowUp'){
    event.preventDefault();highlightResult(cursor+(event.key==='ArrowDown'?1:-1));
  } else if(event.key==='Enter'){
    event.preventDefault();selectResult(cursor);
  }
});
finder.addEventListener('click',event=>{
  const item=event.target.closest('[data-match]');
  if(item)selectResult(Number(item.dataset.match));
  if(event.target===finder){
    const r=finder.getBoundingClientRect();
    if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)finder.close();
  }
});
window.addEventListener('keydown',event=>{
  if(event.isComposing)return;
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){
    event.preventDefault();openFinder();return;
  }
  if(finder.open || event.ctrlKey || event.metaKey || event.altKey)return;
  if(event.target.closest('input,textarea,select,[contenteditable]')) return;
  if(event.key==='/'){
    event.preventDefault();
    const local=app.querySelector('input[type=search]');
    if(local){local.focus();local.select();}else openFinder();
  }
  if(event.key==='Escape'&&state.detailId&&history.state?.from)history.back();
});
function onFilter(event){
  const {id,value}=event.target;
  if(id==='cap-search'||id==='review-search'){
    state.libraryQuery=value;state.limit=30;
    if(id==='cap-search')filterCapabilities();else filterReviews();
  }else if(id==='cap-route'){state.category=value;state.limit=30;filterCapabilities();}
  else if(['review-trial','review-age','review-reason'].includes(id)){
    const key={'review-age':'age','review-trial':'trial','review-reason':'category'}[id];
    state[key]=value;state.limit=30;filterReviews();
  }
  else if(id==='activity-search'){state.activityQuery=value;filterActivity();}
  else if(id==='doc-search'){state.documentQuery=value;filterDocuments();}
  else if(id==='doc-category'){state.documentCategory=value;filterDocuments();}
}
async function copyText(button){
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    const old=button.textContent;
    button.textContent='已复制';button.disabled=true;
    announce(button.closest('.command-example')?'已复制命令，没有运行。':'已复制，可以粘贴到对话里。');
    setTimeout(()=>{button.textContent=old;button.disabled=false;},1500);
  }catch(_){
    const range=document.createRange();
    range.selectNodeContents(button.closest('.command-example')?.querySelector('code') || button.closest('section').querySelector('p'));
    const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
    announce('浏览器没能自动复制。已选中文字，可以手动复制。',true);
  }
}
function paintNeeds(focusId, fallback='manage') {
  const panel=app.querySelector('#needs-panel');
  if(!panel)return;
  panel.innerHTML=needsPanel();
  const buttons=[...panel.querySelectorAll('button')];
  const next=(focusId&&buttons.find(b=>b.dataset.needId===focusId))||
    buttons.find(b=>b.dataset.needAction===fallback)||buttons[0];
  next?.focus({preventScroll:true});
}
async function manageNeeds(button) {
  if(state.loading||state.saving.has('needs'))return;
  const {needId:id,needAction:action}=button.dataset;
  if(action==='show'||action==='manage'){
    const key=action==='show'?id:'manage';
    state.needOpen=state.needOpen===key?null:key;
    paintNeeds(id);
    return;
  }
  const label={pause:'已暂停识别对话',resume:'已恢复识别对话',ignore:'已移出，随时可在管理里恢复',
    restore:'已恢复关注',refresh:'已更新近期方向',prefer:'下次查找会优先考虑这个方向',unprefer:'已恢复自动排序'};
  if(!Object.hasOwn(label,action))return;
  const panel=button.closest('#needs-panel');
  state.saving.add('needs');
  panel.setAttribute('aria-busy','true');
  button.setAttribute('aria-disabled','true');
  const before=button.innerHTML;
  button.textContent=action==='refresh'?'正在更新…':'正在保存…';
  try {
    const result=await postJSON('/api/needs',{action,id});
    if(!result?.status||!Array.isArray(result.active))throw new Error('missing directions');
    state.summary.needs=result;
    const keepOpen=['restore','prefer','unprefer'].includes(action);
    state.needOpen=action==='ignore'?'manage':keepOpen?id:null;
    if(panel.isConnected) {
      if(state.view==='home')renderHome();
      paintNeeds(keepOpen?id:null,action==='refresh'?'refresh':'manage');
    }
    if(result.status==='UNAVAILABLE')announce('未能更新方向，请检查本机设置。',true);
    else announce(label[action]);
  } catch(_) {
    button.innerHTML=before;
    button.removeAttribute('aria-disabled');
    announce('没能确认修改结果，请刷新页面核对。',true);
  } finally {
    panel.removeAttribute('aria-busy');
    state.saving.delete('needs');
  }
}
function handleButton(button) {
  if(button.disabled)return;
  const d=button.dataset;
  if(d.needAction){manageNeeds(button);return;}
  if(d.feedbackLabel){submitFeedback(button);return;}
  if(d.copy){copyText(button);return;}
  if(d.mode){
    state.mode=d.mode;
    app.querySelectorAll('[data-mode]').forEach(x=>x.setAttribute('aria-pressed',String(x===button)));
    filterCapabilities();return;
  }
  if(d.period){
    state.period=d.period;
    app.querySelector('#review-panel').innerHTML=reviewPanel(state.period);
    app.querySelector('[data-period="'+state.period+'"]').focus({preventScroll:true});return;
  }
  if(d.activity){navigate('#activity/'+d.activity);return;}
  if(d.scan!==undefined){
    app.querySelectorAll('[data-scan]').forEach(x=>x.setAttribute('aria-pressed',String(x===button)));
    app.querySelector('#scan-detail').innerHTML=scanDetail(state.summary.recent_scans[Number(d.scan)]);return;
  }
  switch(d.action){
    case 'toggle-descriptions':{
      state.descriptions=!showDescriptions();
      button.textContent=state.descriptions?'只看标题':'展开说明';
      button.setAttribute('aria-expanded',String(state.descriptions));
      filterCapabilities();break;
    }
    case 'refresh':load();break;
    case 'reload-status':loadRuntime(true);break;
    case 'reload-docs':loadDocs();break;
    case 'retry-document':routeFromHash();break;
    case 'find':openFinder();break;
    case 'show-more':{
      const previous=state.limit;state.limit+=30;
      if(state.reviewPeriod&&location.hash.startsWith('#reviews/'))filterReviews();else filterCapabilities();
      app.querySelectorAll('.card-open')[previous]?.focus({preventScroll:true});break;
    }
    case 'reset-list':
      state.libraryQuery='';state.category='';state.age='';state.trial='';state.limit=30;
      if(location.hash.startsWith('#reviews/'))renderReviews();else renderCapabilities();
      app.querySelector('input')?.focus();break;
    case 'reset-docs':state.documentQuery='';state.documentCategory='';renderDocuments();break;
    case 'reset-activity':state.activityQuery='';renderActivity();break;
  }
}
app.addEventListener('input',onFilter);
app.addEventListener('click',event=>{
  const button=event.target.closest('button');
  if(button)handleButton(button);else goLink(event);
});
document.querySelector('.app-chrome').addEventListener('click',event=>{
  const button=event.target.closest('button');
  if(button)handleButton(button);else goLink(event);
});
document.querySelector('.skip-link').addEventListener('click',event=>{event.preventDefault();app.focus();});
window.addEventListener('hashchange',routeFromHash);
if('scrollRestoration' in history)history.scrollRestoration='manual';
document.querySelectorAll('[data-icon]').forEach(node=>node.innerHTML=icon(node.dataset.icon));
initTheme();
load();
