"use strict";

const SECTIONS = {
  mine: ['已验证工具', '这些工具在指定任务里试过。点开能看到用途，也能复制示例。'],
  methods: ['已用的做法', '这些做法已经用在实际任务中，不用安装原项目。'],
  pending: ['待处理', '只需要决定标着“等你选择”的项目。权限受限的项目会保持停用。'],
  suggestions: ['值得试试', '选一类看具体项目。建议借鉴的做法不需要安装软件。'],
  archive: ['暂时搁置', '包括只留作参考、暂时用不上，以及试过但没带来改善的项目。'],
  infrastructure: ['后台功能', '这些功能负责保护试用环境，不计入你能直接用的工具。']
};
const OUTCOMES = {tools:'已验证', methods:'已用做法', pending:'待处理', ideas:'值得试试', held:'暂时搁置', missing:'记录待补'};
const PERIODS = {recent:'近三天', all:'全部时间'};
const ACTIONS = {APPROVE_FOR_REVIEW:'继续评估', WATCH:'先留着', NOT_USEFUL:'暂时不用', TOO_RISKY:'风险太大'};

function libraryItems(key) {
  if (key === 'mine') return state.summary.capability_entities.filter(x=>x.personal_states.some(v=>v==='AVAILABLE'||v==='USED'));
  if (key === 'methods') return state.summary.method_entities;
  if (key === 'infrastructure') return state.summary.infrastructure_entities;
  const statuses = {
    pending:['HUMAN_DECISION','VALIDATING','WAITING_VALIDATION'], suggestions:['EVALUATION_SUGGESTED'],
    archive:['WATCHLIST','NOT_ADOPTED','VALIDATION_FAILED','ARCHIVED']
  };
  return state.capabilities.filter(x=>statuses[key]?.includes(x.human_category) && !['tools','methods'].includes(x.brief.outcome));
}
function entityName(item) { return item.brief?.title || item.name || displayName(item.repository); }
function searchText(item) {
  // Keep familiar format and application names searchable without showing the full source text.
  const keywords=String(item.capability_name||'').match(/\b(?:pdf|ocr|pptx?|docx?|xlsx?|excel|csv|markdown|mp[34]|png|jpeg)\b/gi);
  return [entityName(item),sourceNames(item),keywords?.join(' '),item.brief?.detail,item.brief?.why,item.brief?.advice,
          item.brief?.label,item.brief?.ask,item.name,item.best_route && category(item.best_route)].filter(Boolean).join(' ');
}
function cardLabel(item) {
  if (item.method_id) return '实际用过';
  if (item.capability_id) return item.kind === 'INFRASTRUCTURE' ? '后台功能' : item.personal_states.includes('USED') ? '实际用过' : '已验证';
  return item.brief.label;
}
function labelClass(item) {
  if (item.method_id || item.capability_id || ['methods','tools'].includes(item.brief.outcome)) return 'ok';
  return {pending:'warn',ideas:'info'}[item.brief.outcome] || 'neutral';
}
function badge(item, showRuntime=true) {
  const normal=`<span class="status-chip ${labelClass(item)}">${esc(cardLabel(item))}</span>`;
  if (!showRuntime || !item.requires_isolation) return normal;
  return `<span class="runtime-badge">${normal}<span class="status-chip warn">暂时不能运行</span></span>`;
}
function isolationState(h) {
  const probes=h?.runtime_probes||{};
  const runner=probes.docker?.status, receipt=probes.secure_execution;
  if(['STOPPED','NOT_INSTALLED'].includes(runner))return 'offline';
  if(runner!=='RUNNING'||!receipt)return 'unknown';
  if(receipt.status!=='VERIFIED_RECEIPT')return 'offline';
  if(receipt.runtime_health==='ENGINE_MATCH')return 'ready';
  return ['BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST','WSL2_LINUX_BACKEND_REQUIRED',
          'RESOURCE_LIMIT_SUPPORT_REQUIRED'].includes(receipt.runtime_health)?'offline':'unknown';
}
function runtimeNotice(count, single=false) {
  if (!count) return '';
  return `<div class="runtime-note" role="status">
    <a href="#system">${icon('shield')}<span><span class="runtime-offline">${single?'这项工具':count+' 项工具'}需要隔离环境，目前无法运行。</span><span class="runtime-unknown">还不能确认试用环境是否可用。</span><b>查看原因</b></span></a>
    <span class="runtime-pending">正在检查运行条件…</span>
  </div>`;
}
function trialStage(record) {
  if (record==='none'||record==='incomplete') return record;
  return ['useful','little','unclear','passed'].includes(record)?'finished':'unknown';
}
function reviewRows(period) {
  const model=state.summary.reviews;
  return model.projects
    .filter(p=>period==='all'||(p.date>=model.from&&p.date<=model.to))
    .map(p=>{
      const card=sourceFor(p.name), trial=trialStage(card?.trial_record);
      const age=!p.first?'unknown':p.first<model.from?'repeat':'new';
      return {card,day:p.date,trial,age,outcome:card?.brief.outcome||'missing',reason:card?.brief.reason||'missing'};
    });
}
const TRIALS={finished:'完成过试用',incomplete:'试用中断',none:'无试用记录',unknown:'记录待补'};
const AGES={new:'首次评审',repeat:'以前看过',unknown:'日期待补'};
function trialSummary(rows) {
  const count=key=>rows.filter(x=>x.trial===key).length;
  const summary={finished:'完成过试用',incomplete:'试用中断',none:'没查到试用记录',unknown:'还需要补充记录'};
  return Object.keys(summary).filter(k=>count(k)).map(k=>count(k)+' 个'+summary[k]).join('，')+'。';
}
function finishedResult(item) {
  const result=item.trial_record;
  if (result==='little') return '改善不明显';
  if (result==='unclear') return '效果还不确定';
  if (item.brief.outcome==='tools') return '已加入工具箱';
  return result==='useful'?'有帮助':'通过了试用';
}
function trialDetail(row) {
  const method=row.outcome==='methods';
  if (method&&row.trial==='none') return '没查到软件试用记录';
  if (row.trial!=='finished') return (method?'软件':'')+TRIALS[row.trial];
  if (row.card.trial_record==='passed'&&row.outcome!=='tools') return method?'软件通过试用':'通过了试用';
  return (method?'软件试过，':'试过，')+finishedResult(row.card);
}
function methodUseNote(item) {
  const trial=trialStage(item?.trial_record);
  if (trial==='finished') return '已经用过这个做法。软件也单独试过，'+finishedResult(item)+'。';
  if (trial==='incomplete') return '已经用过这个做法。软件试用中断，效果还不清楚。';
  return '已经用过这个做法，不需要安装整套软件。';
}
function completedSummary(rows) {
  const finished=rows.filter(x=>x.trial==='finished');
  if (!finished.length) return '';
  const counts=new Map();
  for (const row of finished) {
    const result=finishedResult(row.card);
    counts.set(result,(counts.get(result)||0)+1);
  }
  const parts=Array.from(counts).sort((a,b)=>b[1]-a[1]);
  const past=finished.every(x=>x.age==='repeat')&&state.reviewPeriod==='recent';
  if (finished.length===1) return (past?'试过的是以前看过的项目，':'试过的项目')+parts[0][0]+'。';
  return (past?'完成过试用的都是复查项目。':'')+'完成试用的 '+finished.length+' 个里，'+parts.map(([label,n])=>n+' 个'+label).join('，')+'。';
}
function recentSummary(rows) {
  const fresh=rows.filter(x=>x.age==='new');
  const repeat=rows.filter(x=>x.age==='repeat');
  const none=fresh.length&&fresh.every(x=>x.trial==='none');
  const total=fresh.length+repeat.length;
  if(!total)return '按最近一次评审去重，显示项目现在的结果。';
  const parts=[fresh.length?'新看了 '+fresh.length+' 个':'',repeat.length?'复查了 '+repeat.length+' 个':'',
    total<rows.length?rows.length-total+' 个日期待补':''];
  const intro=parts.filter(Boolean).join('，')+'。';
  if(!none)return intro;
  const held=fresh.filter(x=>x.outcome==='held').length;
  const methods=fresh.filter(x=>x.outcome==='ideas'&&x.card?.brief.reason==='method').length;
  if(held+methods===fresh.length&&methods){
    return intro+'新看的项目里，'+(held?held+' 个先搁置，':'')+methods+' 个只建议借鉴做法，都没有软件试用记录。';
  }
  return intro+'新看的项目都还没有软件试用记录。';
}
function finishedTrialsLink() {
  const finished=reviewRows('all').filter(x=>x.trial==='finished');
  if (!finished.length) return '';
  const adopted=finished.filter(x=>x.outcome==='tools').length;
  const result=adopted?'，其中 '+adopted+' 个已加入工具箱':'';
  return `<a class="foot-link" href="#reviews/all/all/trials/finished">
    <span>累计有 ${finished.length} 个项目完成试用${result}</span>${icon('arrow')}</a>`;
}
function trialStopLink() {
  if(state.runtime!=='ok')return '';
  const h=state.summary.health;
  if (h?.runtime_probes?.trial_control?.mode==='CHECK_ONLY') {
    const ready=h.runtime_probes.trial_readiness?.status==='READY';
    return `<a class="trial-stop paused" href="#system">${icon('shield')}<span>自动试用已暂停。${ready?'试用环境已就绪。':''}<b>查看状态</b></span></a>`;
  }
  const last=h?.autonomous_intelligence;
  if (last?.trial_status!=='RUNTIME_UNAVAILABLE'||last.trials_run!==0||!last.completed_at)return '';
  if (h?.runtime_probes?.trial_readiness?.status==='READY') {
    return `<a class="trial-stop paused" href="#system">${icon('shield')}<span>上次试用没能开始，当前环境已就绪。<b>查看状态</b></span></a>`;
  }
  const n=last.blocked_trial_runs;
  const note=Number.isInteger(n)&&n>1?'最近 '+n+' 轮自动试用都停在准备环境这一步。':'上次自动试用停在准备环境这一步。';
  return `<a class="trial-stop" href="#system">${icon('shield')}
    <span>${note}<b>查看原因</b></span></a>`;
}
function reviewPanel(period) {
  const rows = reviewRows(period);
  const count = key=>rows.filter(x=>x.outcome === key).length;
  const heading = period === 'recent' ? '这三天看了哪些项目？' : '看过的项目，后来怎么样了？';
  const range=state.summary.reviews;
  const shortDay=day=>Number(day.slice(5,7))+'月'+Number(day.slice(8))+'日';
  const detail=period==='recent' ? shortDay(range.from)+'到'+shortDay(range.to)+'，'+recentSummary(rows) : trialSummary(rows);
  const totalTools = libraryItems('mine').length;
  const labels = Object.keys(OUTCOMES).filter(k=>k!=='missing'||count(k)>0);
  const item = key=>{
    const n=count(key);
    const copy=`<b>${n}</b><span>${OUTCOMES[key]}</span>`;
    return `<a class="outcome ${n?'':'zero '}${key}" href="#reviews/${period}/${key}">${copy}</a>`;
  };
  return `<div class="section-head"><h2>${heading}</h2>
    <div class="switch" role="group" aria-label="选择评审时间">${Object.entries(PERIODS).map(([key,title])=>
      `<button data-period="${key}" aria-pressed="${period===key}">${title}</button>`).join('')}</div></div>
    ${!rows.length ? quietState('这段时间还没有评审记录',range.projects.length?'可以切换时间查看以前的结果。':'项目评完后，这里会列出有多少通过验证，有多少还没试。') : `
    <a class="review-total" href="#reviews/${period}/all">看过 <b>${rows.length}</b> 个项目 ${icon('arrow')}</a>
    <div class="outcome-bar" aria-hidden="true">${labels.filter(k=>count(k)).map(k=>`<i class="${k}" style="flex-grow:${count(k)}"></i>`).join('')}</div>
    <div class="outcomes">${labels.map(item).join('')}</div>
    <p class="plain-note">${esc(detail)}</p>
    ${period==='recent'?`<div data-trial-stop>${trialStopLink()}</div>`:''}`}
    ${range.projects.length?finishedTrialsLink():''}
    ${period==='all' && totalTools ? `<a class="foot-link" href="#capabilities/mine">工具箱共 ${totalTools} 项，也包括单独验证的工具 ${icon('arrow')}</a>` : ''}`;
}
function gettingStarted() {
  const command='scan --config config/discovery.quickstart.json';
  const code=text=>`<div class="command-example"><code>${text}</code>
    <button class="text-button" data-copy="${text}">复制命令</button></div>`;
  return `<section class="surface panel starter">
    <h2>第一次使用</h2>
    <ol><li><strong>先查一批公开项目</strong><p>会联网读取公开介绍，不会安装或运行这些项目。</p>
      <details><summary>查看查找命令</summary>
        <p>在工作目录打开终端，按安装方式任选一条。</p>
        <h3>直接使用源码</h3>${code('python run.py '+command)}
        <h3>使用已安装的命令行工具</h3>${code('techchancellor '+command)}
        <p>查找完成后，点右上角刷新。</p>
      </details></li>
      <li><strong>在“动态”里看新发现</strong><p>核对用途和来源，看看有没有值得试的。</p></li>
      <li><strong>到“工具箱”里找用法</strong><p>有了验证结果，就能按用途查找和复制用法。</p></li>
    </ol>
  </section>`;
}
function lookupNote(item, summary) {
  if(summary.search_unavailable)return '暂时读不到后台的查找记录。';
  if(!item.search||summary.can_search===false)return '会优先看已经收集到的相关项目。';
  const row=item.lookup;
  const next=item.next?(item.preferred?'按你的选择，下次先找这个方向。':'下次先找这个方向。'):'';
  if(!row?.status)return next||'已列入查找计划，还没单独查过这个方向。';
  const when=esc(date(row.at));
  if(row.status==='LIMITED')return when+' 网站限制了访问次数，这次没查成。'+next;
  if(row.status==='DEFERRED')return when+' 这一轮的查找次数已用完。'+next;
  if(row.status==='UNAVAILABLE')return when+' 没能读到查找结果。'+next;
  const partial=row.status==='INCOMPLETE';
  if(!partial&&!row.found)return when+' 查过一次，没有搜到项目。'+next;
  const result=partial?' 只收到部分结果，看到 ':' 找到 ';
  return when+result+row.found+' 个项目，'+(row.queued?'其中 '+row.queued+' 个已提交评审。':'这次没有新增评审。')+next;
}
function needsPanel() {
  const n=state.summary?.needs;
  if(!n||n.status==='DISABLED')return '';
  const action=(verb,title,extra='')=>`<button class="text-button" data-need-action="${verb}" ${extra}>${title}</button>`;
  if(n.status!=='ACTIVE'){
    const paused=n.status==='PAUSED';
    const details={PAUSED:'已暂停读取对话，找项目时也不再参考这些方向。',STALE:'之前的方向已过期。',
      WAITING:'还没有整理最近的对话。',UNAVAILABLE:'暂时无法读取本机设置或对话记录。'};
    return `<div class="needs-header"><h2>近期关注</h2><p>${details[n.status]||'暂时没有记录。'}</p>
      ${paused?action('resume','恢复识别'):action('refresh','重新检查')}</div>`;
  }
  const selected=n.active.find(x=>x.id===state.needOpen);
  const manage=state.needOpen==='manage';
  const unavailable=n.codex?.status==='UNAVAILABLE';
  const coverage=unavailable?'本机对话暂时不可用。':
    `本次检查了 ${n.codex?.sessions||0} 个本机 Codex 会话。${n.codex?.status==='PARTIAL'?'部分记录不完整，只参考了能读取的内容。':''}`;
  const summary=unavailable?'本机对话暂时无法读取':`根据最近 ${n.window_days} 天的对话自动调整${n.codex?.status==='PARTIAL'?' · 部分记录可用':''}`;
  const header=`<div class="needs-header">
    <h2>近期关注</h2><p>${summary}</p>
    <div>${action('refresh',icon('refresh')+'更新方向')}
      ${action('manage',manage?'收起设置':'管理',`aria-expanded="${manage}" aria-controls="needs-info"`)}</div>
    </div>`;
  const picks=n.active.map(item=>`<button class="need-choice" data-need-action="show"
    data-need-id="${esc(item.id)}" aria-expanded="${selected===item}" aria-controls="needs-info">
    <span>${esc(item.title)}</span>${item.next?'<small>排在最前</small>':''}${icon('chevron')}</button>`).join('');
  let body='';
  if(manage){
    const ignored=(n.ignored||[]).map(x=>`<div class="need-match"><span>${esc(x.title)}</span>
      ${action('restore','恢复关注',`data-need-id="${esc(x.id)}" aria-label="恢复关注${esc(x.title)}"`)}</div>`).join('');
    body=`<div class="needs-detail"><h3>这些方向怎么来的？</h3>
      <p>只参考你提出的任务。明确提出一次，或多次提到同一件事，就会优先找相关工具。超过 ${n.window_days} 天没再提到的需求会自动移出。</p>
      <p>每轮最多专门查一个方向。会轮流查找，遇到访问次数限制会优先补查。你也可以点开某个方向，选“下次先找”。</p>
      <p>只用预先写好的公开关键词，不发送对话原文。关注一个方向不会批准试用或安装。</p>
      <p>${coverage}更新于 ${esc(date(n.checked_at))}。${n.chatgpt_at?'另有一次 ChatGPT 话题汇总，读取于 '+esc(date(n.chatgpt_at))+'，不会自动同步。':''}</p>
      ${ignored?`<h3>不再关注</h3>${ignored}`:''}
      ${action('pause','暂停识别对话')}</div>`;
  } else if(selected){
    const matches=(selected.matches||[]).map(sourceFor).filter(Boolean);
    const why=selected.requests>1?`近 ${n.window_days} 天提到 ${selected.requests} 次`:'最近明确提出过这项需求';
    const option=`data-need-id="${esc(selected.id)}"`;
    const prefer=!n.can_search||!selected.search?'':selected.preferred?
      action('unprefer','恢复自动排序',option):!selected.next?action('prefer','下次先找',option):'';
    body=`<div class="needs-detail">
      <div class="needs-reason">
        <h3>${esc(selected.title)}</h3>
        <div>${prefer}${action('ignore','不再关注',`${option} aria-label="不再关注${esc(selected.title)}"`)}</div>
      </div>
      <p>${why}。${lookupNote(selected,n)}</p>
      ${matches.length?`<h3>以前看过的相关项目</h3>${matches.map(card=>`<a class="need-match" href="${entityRoute(card)}"><span>${esc(entityName(card))}</span><small>${esc(OUTCOMES[card.brief.outcome]||'查看记录')}</small>${icon('arrow')}</a>`).join('')}`:
        '<p>以前的评审记录里还没找到合适的项目。</p>'}
      </div>`;
  }
  return header+(picks?`<div class="needs-choices">${picks}</div>`:'<p class="needs-empty">近期还没有明确的新方向。你仍可以随时搜索工具。</p>')+
    `<div id="needs-info" ${body?'':'hidden'}>${body}</div>`;
}
function forCurrentNeeds(items) {
  const active=state.summary?.needs?.active;
  if(!active?.length)return items;
  const ranks=new Map();
  for(const task of active)for(const name of task.matches||[]){
    if(!ranks.has(name))ranks.set(name,ranks.size);
  }
  const rank=item=>ranks.get(item.repository)??ranks.size;
  return items.slice().sort((a,b)=>rank(a)-rank(b));
}
function renderHome() {
  const s=state.summary, pending=libraryItems('pending'), scans=s.recent_scans;
  const blank=!scans.length&&!s.counts.total&&!s.reviews.projects.length&&!s.capability_entities.length&&!s.method_entities.length;
  const choices=forCurrentNeeds(pending.filter(x=>x.decision_kind==='FEEDBACK'));
  const permission=pending.filter(x=>x.decision_kind==='PERMISSION_REVIEW').length;
  const extra=pending.length-choices.length-permission;
  const tools=libraryItems('mine');
  const metrics=[['mine','已验证工具',tools.length],['methods','已用的做法',libraryItems('methods').length],
    ['suggestions','值得试试',libraryItems('suggestions').length]];
  const waiting=choices.slice(0,3).map(item=>`<a class="todo-item" href="${entityRoute(item)}">
    <span><strong>${esc(entityName(item))}</strong><small>${esc((item.brief.advice || item.brief.why).split('。')[0]+'。')}</small></span>${icon('arrow')}</a>`).join('');
  const frequent=tools.slice().sort((a,b)=>Number(b.personal_states.includes('USED'))-Number(a.personal_states.includes('USED'))).slice(0,4);
  const ideas=forCurrentNeeds(libraryItems('suggestions')).slice(0,3);
  app.innerHTML=`<div class="home-stage">
    <section class="desk-hero"><div class="hero-copy">
      <span class="hero-date">${icon('clock')} 最近查找新项目　${esc(scans.length ? date(scans[0].started_at) : '暂无记录')}</span>
      <h1>今天想做什么？</h1>
      <button class="find-prompt" data-action="find">${icon('search')}<span>${blank?'查找工具、项目和文档':'试试“找论文”或“录音转文字”'}</span><kbd>Ctrl K</kbd></button>
      <nav class="home-metrics" aria-label="工具箱快捷入口">${metrics.map(m=>`<a href="#capabilities/${m[0]}"><strong>${m[2]}</strong><span>${m[1]}</span></a>`).join('')}</nav>
    </div></section>
    ${blank?gettingStarted():`<section class="surface panel todo-panel">
      ${sectionTitle('等你选择 · '+choices.length,'#capabilities/pending','全部待办')}
      ${waiting || quietState('目前不用做决定','有需要你选择的项目时，会列在这里。','check')}
      ${permission || extra ? `<a class="todo-more" href="#capabilities/pending">${icon('shield')}<span>${permission?'另有 '+permission+' 项权限受限，不会运行':''}${extra?'　其他待办 '+extra+' 项':''}</span>${icon('arrow')}</a>` : ''}
    </section>`}
    ${s.needs&&s.needs.status!=='DISABLED'?`<section class="surface needs-panel" id="needs-panel" aria-label="近期关注">${needsPanel()}</section>`:''}
    <div class="home-column">
      <section class="surface panel" id="review-panel">${reviewPanel(state.period || 'recent')}</section>
      ${ideas.length ? `<section class="surface panel recommendations">
        ${sectionTitle('值得试试','#capabilities/suggestions','全部建议')}
        ${ideas.map(item=>`<a class="recommendation" href="${entityRoute(item)}"><div>
          <strong>${esc(entityName(item))}</strong><p>${esc(item.brief.detail || item.brief.why)}</p></div>${icon('arrow')}</a>`).join('')}
      </section>` : ''}
    </div>
    <div class="home-column">
      <section class="surface panel library-preview">
        ${sectionTitle('工具用法','#capabilities/mine','全部工具')}
        ${runtimeNotice(tools.filter(x=>x.requires_isolation).length)}
        <div class="shortcut-grid">${frequent.map(item=>`<a href="${entityRoute(item)}">${entityIcon(item)}
          <span><strong>${esc(entityName(item))}</strong><small>${esc(cardLabel(item))}</small></span>
        </a>`).join('') || quietState('还没有通过验证的工具','通过验证后会显示在这里。')}</div>
      </section>
      ${changesPanel(s) || (scans.length ? scanChart(scans) : '')}
    </div>
  </div>`;
}

function reasonFor(item) {
  if (item.capability_id) return item.personal_states.includes('USED') ? 'used' : 'ready';
  return item.brief.reason || 'method_used';
}
function toolCard(item) {
  return `<article class="capability-card">
    <a class="card-open" href="${entityRoute(item)}" aria-label="查看${esc(entityName(item))}"></a>
    <div class="card-top">${entityIcon(item)}${badge(item)}</div>
    <h2>${esc(entityName(item))}</h2><p>${esc(summaryText(item))}</p>
    <div class="card-foot">${item.kind==='INFRASTRUCTURE'?'查看说明':'看看怎么用'} ${icon('arrow')}</div>
  </article>`;
}
function showDescriptions() {
  return state.descriptions??(state.librarySection!=='archive');
}
function projectRow(item, record=null) {
  const b=item.brief, aim=b.detail || b.why;
  const action=b.reason==='choice'?'做选择':b.reason==='permissions'?'看限制':'查看';
  const repeat=item.repository && state.repeated.has(b.title);
  const trial=record?trialDetail(record):'';
  const sameResult=record && (b.label===trial || b.reason===item.trial_record);
  const note=b.advice || (record&&b.detail&&!sameResult?b.label:'');
  const compact=!record&&(!showDescriptions()||(b.outcome==='held'&&!b.detail&&!b.advice));
  return `<article class="review-row${compact?' compact':''}">
    <a class="card-open" href="${entityRoute(item)}" aria-label="${esc(action+' · '+b.title+(repeat?' · '+item.repository:''))}"></a>
    <div class="review-source"><h3>${esc(b.title)}</h3>
      ${repeat?`<small>${esc(displayName(item.repository))}</small>`:''}
      ${record?`<small>${esc(record.day||'日期待补')} 评审 · ${esc(trial)}</small>`:''}</div>
    ${compact?'':`<div class="review-copy"><p>${esc(aim)}</p>${note?`<strong>${esc(note)}</strong>`:''}</div>`}
    <span class="review-open">${action} ${icon('arrow')}</span></article>`;
}
function searchField(id,label,value='') {
  return `<label class="search-field">${icon('search')}<input type="search" id="${id}" placeholder="${esc(label)}" aria-label="${esc(label)}" value="${esc(value)}" autocomplete="off"></label>`;
}
function switchOptions(values,current,field,label){
  return `<div class="switch" role="group" aria-label="${esc(label)}">${values.map(([key,text])=>
    `<button data-${field}="${esc(key)}" aria-pressed="${key===current}">${field==='mode'?icon(key==='grid'?'grid':'list')+' ':''}${esc(text)}</button>`).join('')}</div>`;
}
function selectField(id, list, selected, label) {
  return `<select id="${id}" aria-label="${esc(label)}">${list.map(([k,v])=>`<option value="${esc(k)}" ${selected===k?'selected':''}>${esc(v)}</option>`).join('')}</select>`;
}
function noMatch(what, reset='reset-list') {
  return `<div class="quiet-state"><div><strong>没有找到匹配的${esc(what)}</strong>
    <p>试试更短的词，或者换个筛选条件。</p><button class="text-button" data-action="${reset}">清除筛选</button></div></div>`;
}
function groupOptions(items) {
  const groups=new Map();
  items.forEach(item=>{
    const key=reasonFor(item);
    const group=groups.get(key)||{label:item.brief.label || cardLabel(item),count:0};
    groups.set(key,{...group,count:group.count+1});
  });
  return Array.from(groups,([key,value])=>[key,value.label+' · '+value.count]);
}
const IDEA_GROUPS={
  software:['建议试的软件','还需要检查试用条件，暂时没有可靠的效果结论。'],
  retry:['上次没能试','上次卡在准备阶段，还不能判断软件好不好用。'],
  method:['可借鉴的做法','可以先用手边的资料试试这个做法，不需要安装软件。'],
  other:['还需核对','点开项目，看看还缺哪些条件或结果。']
};
function ideaGroup(item) {
  const reason=item.brief.reason;
  if(reason==='method')return 'method';
  if(reason==='try')return 'software';
  if(reason==='environment'||reason==='materials')return 'retry';
  return 'other';
}
function ideaNav(items,current) {
  if(!items.length)return '';
  const totals={all:items.length};
  for(const item of items) {
    const group=ideaGroup(item);
    totals[group]=(totals[group]||0)+1;
  }
  const choices={all:['全部建议'],...IDEA_GROUPS};
  const links=Object.entries(choices).filter(([id])=>totals[id]).map(([key,[label]])=>
    `<a href="#capabilities/suggestions${key==='all'?'':'/'+key}" ${key===current?'aria-current="page"':''}>
      <span>${label}</span><b>${totals[key]}</b></a>`);
  return `<nav class="idea-groups" aria-label="按建议类型查看">${links.join('')}</nav>`;
}
function sectionItems(key) {
  const items=libraryItems(key);
  if(key!=='suggestions'||!Object.hasOwn(IDEA_GROUPS,state.ideaGroup))return items;
  return items.filter(item=>ideaGroup(item)===state.ideaGroup);
}
function trialBacklogLink() {
  const stalled=libraryItems('suggestions').filter(item=>ideaGroup(item)==='retry').length;
  if(!stalled)return '';
  return `<a class="foot-link" href="#capabilities/suggestions/retry">查看上次没能开始试用的 ${stalled} 个项目 ${icon('arrow')}</a>`;
}
function renderCapabilities(){
  const section=state.librarySection, items=sectionItems(section);
  const suggestions=section==='suggestions';
  const copy=suggestions&&Object.hasOwn(IDEA_GROUPS,state.ideaGroup)?IDEA_GROUPS[state.ideaGroup][1]:SECTIONS[section][1];
  const groups=groupOptions(items);
  const tabs=Object.entries(SECTIONS).map(([key,[title]])=>`<a class="library-tab ${section===key?'active':''}" data-library-section="${key}"
    href="#capabilities/${key}" ${section===key?'aria-current="page"':''}><span>${title}</span><strong>${libraryItems(key).length}</strong></a>`).join('');
  const modes=['mine','infrastructure','methods'].includes(section);
  app.innerHTML=`<div class="library-heading"><h1>工具箱</h1>
    <a class="text-button" href="#reviews/all/all">查看 ${state.summary.reviews.projects.length} 个项目的评审结果 ${icon('arrow')}</a></div>
    <nav class="library-tabs" aria-label="工具箱分类">${tabs}</nav>
    ${suggestions?ideaNav(libraryItems(section),state.ideaGroup):''}
    <div class="library-toolbar">
      ${searchField('cap-search','搜索用途或项目名',state.libraryQuery)}
      ${groups.length>1 ? selectField('cap-route',[['','全部状态'],...groups],state.category,'按状态筛选') : ''}
      ${modes ? switchOptions([['grid','卡片'],['rows','列表']],state.mode,'mode','显示方式') : ''}
      ${['archive','suggestions'].includes(section)&&items.some(x=>x.brief.detail||x.brief.advice)?
        `<button type="button" class="text-button descriptions-toggle" data-action="toggle-descriptions"
           aria-expanded="${showDescriptions()}" aria-controls="cap-list">${showDescriptions()?'只看标题':'展开说明'}</button>`:''}
      <span id="filter-count" role="status"></span>
    </div>
    <div id="library-section-copy">${copy}${suggestions&&state.ideaGroup!=='method'?'<div data-trial-stop>'+trialStopLink()+'</div>':''}</div>
    ${section==='mine'?runtimeNotice(items.filter(x=>x.requires_isolation).length):''}
    <div id="cap-list"></div>`;
  if (!groups.some(([key])=>key===state.category)) state.category='';
  filterCapabilities();
}
function filterCapabilities() {
  const key=state.librarySection;
  const modes=['mine','methods','infrastructure'].includes(key);
  const all=sectionItems(key);
  const score=searchScore(state.libraryQuery);
  const list=all.filter(item=>(!state.category||reasonFor(item)===state.category) && (!state.libraryQuery||score(searchText(item))));
  const target=app.querySelector('#cap-list');
  const priority=['choice','conditions','permissions','queued','try','materials','environment','method','tested','check','manual','compare'];
  const rank=x=>priority.includes(reasonFor(x)) ? priority.indexOf(reasonFor(x)) : priority.length;
  if(!modes)list.sort((a,b)=>rank(a)-rank(b)||a.brief.label.localeCompare(b.brief.label,'zh-CN'));
  const visible=list.slice(0,state.limit);
  app.querySelector('#filter-count').textContent=list.length===all.length?list.length+' 项':list.length+' / '+all.length+' 项';
  target.className=modes?'capability-grid '+state.mode:'project-list';
  if (!list.length) {
    target.innerHTML=all.length ? noMatch('项目') : quietState(key==='pending'?'目前没有待办':'暂时没有记录',SECTIONS[key][1]);
    return;
  }
  if (modes) target.innerHTML=visible.map(toolCard).join('');
  else {
    const groups=new Map();
    visible.forEach(item=>{
      const heading=item.brief.label;
      if (!groups.has(heading))groups.set(heading,[]);
      groups.get(heading).push(item);
    });
    const totals=new Map();
    list.forEach(x=>totals.set(x.brief.label,(totals.get(x.brief.label)||0)+1));
    target.innerHTML=Array.from(groups,([label,entries])=>`<h2 class="collection-divider">${esc(label)} · ${totals.get(label)}</h2>
      ${key==='archive'?`<p class="group-reason">${esc(entries[0].brief.why)}</p>`:''}
      <div class="review-list">${entries.map(item=>projectRow(item)).join('')}</div>`).join('');
  }
  target.insertAdjacentHTML('beforeend',moreButton(list.length));
}
function moreButton(total) {
  return total>state.limit?`<button class="more-button" data-action="show-more">再看 ${Math.min(30,total-state.limit)} 项　·　还有 ${total-state.limit} 项</button>`:'';
}
const REASON_NAMES={
  reference:'只留作参考', overlap:'相比现有办法没明显优势', later:'等有新变化再看',
  evidence:'还看不出实际效果', task:'暂时用不上', method:'建议试试做法',
  manual:'需要单独准备试用', ready:'已用样例验证', permissions:'还缺权限'
};
function reviewReasons(rows) {
  const groups=new Map();
  for(const row of rows) {
    const key=row.reason;
    const entry=groups.get(key)||{key,label:REASON_NAMES[key]||row.card?.brief.label||'记录待补',count:0};
    entry.count++;
    groups.set(key,entry);
  }
  return Array.from(groups.values()).sort((a,b)=>b.count-a.count);
}
function firstReviewBreakdown(rows) {
  const fresh=rows.filter(x=>x.age==='new');
  if (!fresh.length) return '';
  const groups=reviewReasons(fresh);
  return `<div class="reason-breakdown"><h3>新看的 ${fresh.length} 个项目去了哪里？</h3>
    ${groups.map(({key,label,count})=>`<a href="#reviews/recent/all/${esc(key)}/new">
      <span>${esc(label)}</span><meter min="0" max="${fresh.length}" value="${count}" aria-hidden="true"></meter>
      <b>${count} 个</b>${icon('arrow')}</a>`).join('')}</div>`;
}
function renderReviews() {
  const {reviewPeriod:period,outcome}=state;
  const all=reviewRows(period);
  const groups=[['all','全部'],...Object.entries(OUTCOMES).filter(([key])=>key!=='missing'||all.some(x=>x.outcome==='missing'))];
  const tabs=groups.map(([key,label])=>{
    const n=key==='all'?all.length:all.filter(x=>x.outcome===key).length;
    return `<a class="library-tab ${key===outcome?'active':''}" href="#reviews/${period}/${key}" ${key===outcome?'aria-current="page"':''}>${label}<strong>${n}</strong></a>`;
  }).join('');
  const scope=period==='recent'?state.summary.reviews.from+' 至 '+state.summary.reviews.to:'全部评审记录';
  const group=all.filter(x=>outcome==='all'||x.outcome===outcome);
  const filterField=(id,key,labels,current,label)=>{
    const options=Object.entries(labels).map(([k,text])=>[k,text,group.filter(x=>x[key]===k).length]).filter(x=>x[2]);
    if(options.length<2)return '';
    return selectField(id,[['',label],...options.map(([k,text,n])=>[k,text+' · '+n])],current,label);
  };
  const reasons=reviewReasons(group);
  if(!reasons.some(x=>x.key===state.category))state.category='';
  if(!group.some(x=>x.age===state.age))state.age='';
  if(!group.some(x=>x.trial===state.trial))state.trial='';
  const summary=all.length?trialSummary(all):'';
  app.innerHTML=`${breadcrumb('评审结果','#home','首页')}
    <div class="library-heading"><h1>评审结果</h1>
    <div class="switch">${Object.entries(PERIODS).map(([k,title])=>`<a href="#reviews/${k}/${outcome}" ${k===period?'aria-current="page"':''}>${title}</a>`).join('')}</div></div>
    <p class="description">${esc(scope)}，每个项目只算一次，显示现在的结果。${period==='recent'&&all.length?esc(recentSummary(all)):''}</p>
    ${summary?`<div class="trial-summary"><p>软件试用记录　${esc(summary)}</p>
      ${all.some(x=>x.trial==='finished')?`<p>${esc(completedSummary(all))}</p>`:''}
      ${period==='recent'?`<div data-trial-stop>${trialStopLink()}</div>`:''}</div>`:''}
    <nav class="library-tabs outcome-tabs" aria-label="按结果查看">${tabs}</nav>
    <div class="library-toolbar"${group.length?'':' hidden'}>${searchField('review-search','搜索评过的项目',state.libraryQuery)}
      ${period==='recent'?filterField('review-age','age',AGES,state.age,'首次和复查'):''}
      ${filterField('review-trial','trial',TRIALS,state.trial,'全部试用情况')}
      ${reasons.length>1?selectField('review-reason',[['','全部原因'],...reasons.map(x=>[x.key,x.label+' · '+x.count])],state.category,'按原因筛选'):''}
      <span id="filter-count" role="status"></span></div><div id="review-list" class="project-list"></div>`;
  filterReviews();
}
function filterReviews() {
  const score=searchScore(state.libraryQuery);
  const list=reviewRows(state.reviewPeriod).filter(x=>state.outcome==='all'||x.outcome===state.outcome);
  const matching=list.filter(x=>(!state.age||x.age===state.age)&&(!state.trial||x.trial===state.trial)
      &&(!state.category||x.reason===state.category)
      &&(!state.libraryQuery||(x.card&&score(searchText(x.card)))))
    .sort((a,b)=>b.day.localeCompare(a.day));
  app.querySelector('#filter-count').textContent=matching.length+' 项';
  const target=app.querySelector('#review-list');
  if (!matching.length) {
    if (list.length) target.innerHTML=noMatch('项目');
    else if (state.outcome==='tools'&&state.reviewPeriod==='recent'&&reviewRows('recent').length) {
      target.innerHTML=`<section class="surface panel"><h2>为什么没有新增工具？</h2>
        <p class="description">看完介绍只能判断值不值得试。试用中断或没有记录，都不能算试用失败。</p>
        ${firstReviewBreakdown(reviewRows('recent'))}
        ${finishedTrialsLink()}
        ${reviewRows('recent').some(x=>x.outcome==='ideas')?`<a class="foot-link" href="#reviews/recent/ideas">看看有哪些做法或工具值得试 ${icon('arrow')}</a>`:''}
        <a class="foot-link" href="#reviews/recent/all">查看这批项目的去向 ${icon('arrow')}</a>
        <a class="foot-link" href="#reviews/all/tools">看看以前哪些项目通过了验证 ${icon('arrow')}</a></section>`;
    } else target.innerHTML=quietState('这类结果目前为零','可以选择上方的其他结果查看。');
    return;
  }
  target.innerHTML=`<div class="review-list">${matching.slice(0,state.limit).map(record=>record.card?projectRow(record.card,record):
    '<div class="missing-record">有评审记录，暂时没有可显示的项目说明。</div>').join('')}</div>${moreButton(matching.length)}`;
}

function copyPrompt(ask) {
  if (!ask) return '';
  return `<section class="prompt-box">
    <h2>可以这样问</h2><p>${esc(ask)}</p>
    <button class="primary-button" data-copy="${esc(ask)}">复制这句话</button>
  </section>`;
}
function decisionPanel(item) {
  if (!item.human_action_required) return '';
  if (item.decision_kind !== 'FEEDBACK') {
    return `<section class="decision-panel locked">${icon('shield')}<div><h2>${esc(item.brief.label)}</h2>
      <p>${esc(item.brief.why)}</p></div></section>`;
  }
  if (state.uncertain.has(item.repository)){
    return `<section class="decision-panel"><p class="decision-message" role="alert">无法确认结果。请先刷新核对，再决定是否重试。</p>
      <button class="primary-button" data-action="refresh">刷新并核对</button></section>`;
  }
  const recorded=state.acknowledged.get(item.repository);
  if (recorded) return savedPanel(item.repository);
  const options=[['APPROVE_FOR_REVIEW','继续评估','再检查是否值得试'],['WATCH','先留着','保留资料，暂时不试'],['NOT_USEFUL','暂时不用','从待办里移走']];
  return `<section class="decision-panel"><h2>你想怎么处理？</h2><p>这里只记录意见，不会安装软件、读取你的文件或授予权限。</p>
    <div class="decision-actions">${options.map(([key,label,help])=>
      `<button data-feedback-label="${key}" data-feedback-repository="${esc(item.repository)}" ${state.saving.has(item.repository)?'disabled':''}>
        <strong>${label}</strong><small>${help}</small></button>`).join('')}</div>
    <p class="decision-message" role="status"></p></section>`;
}
function savedPanel(repo) {
  const saved=state.acknowledged.get(repo);
  const next=libraryItems('pending').find(x=>x.repository!==repo&&x.decision_kind==='FEEDBACK'&&!state.acknowledged.has(x.repository));
  return `<div class="decision-panel saved" role="status">${icon('check')}<div>
    <h2>已记录“${esc(ACTIONS[saved.label])}”</h2>
    <p>${saved.stale?'列表还没更新。刷新即可，不用重复提交。':'只记录了你的选择，没有运行或安装软件。'}</p>
    <a class="text-button" href="${next?entityRoute(next):'#capabilities/pending'}">${next?'处理下一项':'返回待办'} ${icon('arrow')}</a></div></div>`;
}
function sourceLine(name) {
  if (!name) return '';
  return `<p class="source-name">来源项目　${sourceLink(name)}</p>`;
}
function renderEntityDetail(item) {
  const b=item.brief, method=!!item.method_id, background=item.kind==='INFRASTRUCTURE';
  const sources=method?[item.source_name]:(item.implementations||[]).map(x=>x.source_name);
  const section=method?'methods':background?'infrastructure':'mine';
  const title=entityName(item);
  const details=(item.operational_scopes||[]).map(scope=>`<h3>试过的范围</h3><p>${esc(scope.verified_scope)}</p>
    <h3>没试过的情况</h3>${bulletList(scope.untested_paths,'暂无其他记录。')}`).join('');
  state.detailId=item.capability_id || item.method_id;
  app.innerHTML=`${breadcrumb(title,'#capabilities/'+section,SECTIONS[section][0])}
    <section class="surface detail-hero">
      <div class="detail-title">${entityIcon(item)}<h1>${esc(title)}</h1>${badge(item,false)}</div>
      <p class="lead">${esc(b.detail)}</p>
      ${runtimeNotice(item.requires_isolation, true)}
      ${versionNotices(sources)}
      ${copyPrompt(b.ask)}
      <div class="detail-foot">${method?esc(methodUseNote(sourceFor(item.source_name))):background?'由系统在后台使用，不需要手动启动。':
        item.personal_states.includes('USED')?'这项工具已经用在实际任务中。':'用样例验证过，还没有实际使用记录。'}</div>
      ${sources.map(sourceLine).join('')}
    </section>
    <details class="surface disclosure"><summary>查看原始说明和验证记录</summary>
      <div class="evidence"><h2>${esc(item.name)}</h2><p>${esc(item.description)}</p>
      ${method ? bulletList((item.use_evidence||[]).map(x=>x.mechanism),'暂无更多记录。'):details}
      ${!method&&sources[0]&&sourceFor(sources[0])?operationInsight(sourceFor(sources[0])):''}</div></details>`;
}
function originalReview(item) {
  const op=item.opportunity||{};
  const sections=[
    ['项目原名',item.repository],['项目说明',op.what_is_new||item.human_summary||item.capability_name],
    ['解决什么问题',item.problem_solved],['判断记录',item.classification_reason],
    ['与原有工具相比',op.personal_delta?.expected_improvement],['目前的办法',op.personal_delta?.baseline],
    ['还有哪些不确定',op.personal_delta?.uncertainties],['需要的权限',op.risk?.permissions],
    ['风险控制',op.risk?.containment],['建议的验证步骤',op.trial_plan],['下一步',item.next_step],
    ['版本',op.source?.revision||item.pinned_version],['最近更新',item.updated_at&&date(item.updated_at)]
  ];
  const links=(op.evidence||[]).map(row=>safeLink(row.url)).filter(Boolean);
  return `<div class="evidence"><dl>${sections.filter(pair=>pair[1]).map(([name,v])=>`<div><dt>${name}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
    ${item.main_limitations?.length?'<h3>限制</h3>'+bulletList(item.main_limitations,''):''}
    ${item.when_to_use?.length?'<h3>适用条件</h3>'+bulletList(item.when_to_use,''):''}
    ${links.map((url,i)=>`<a href="${url}" target="_blank" rel="noopener noreferrer">原始资料 ${i+1} ↗</a>`).join('　')}
    ${flowInsight(item)}${sourceInsight(item)}${candidatePipelineInsight(item)}${operationInsight(item)}
    <details><summary>内部状态</summary><pre>${esc(JSON.stringify({human_category:item.human_category,activation_state:item.activation_state,
      activation_tier:item.activation_tier,semantic_action:item.semantic_action,trial_status:op.trial_observation?.status,
      trial_outcome:op.trial_observation?.outcome,preparation:op.automatic_trial?.reason},null,2))}</pre></details></div>`;
}
function renderCapabilityDetail(item) {
  const b=item.brief;
  const sources=[...libraryItems('mine'),...libraryItems('methods')].filter(ent=>
    [ent.source_name,...(ent.implementations||[]).map(x=>x.source_name)].some(name=>name?.toLowerCase()===item.repository.toLowerCase()));
  const link=safeLink(item.url);
  const section={pending:'pending',ideas:'suggestions',methods:'methods',tools:'mine'}[b.outcome]||'archive';
  const saved=state.acknowledged.get(item.repository);
  const record=item.human_decision?.label;
  const events=state.activity.filter(x=>x.repository===item.repository).slice(0,6);
  state.detailId=item.repository;
  app.innerHTML=`${breadcrumb(b.title,'#capabilities/'+section,SECTIONS[section][0])}
    <section class="surface detail-hero">
      <div class="detail-title"><h1>${esc(b.title)}</h1>${badge(item)}</div>
      <p class="lead">${esc(b.detail||b.why)}</p>
      ${runtimeNotice(sources.some(x=>x.requires_isolation), true)}
      ${versionNotices([item.repository])}
      ${b.advice?`<div class="advice"><h2>我的建议</h2><p>${esc(b.advice)}</p></div>`:''}
      ${!saved&&b.detail&&!item.human_action_required?`<p class="why">${esc(b.outcome==='methods'?methodUseNote(item):b.why)}</p>`:''}
      ${saved?savedPanel(item.repository):record&&!item.human_action_required?`<p class="why">已记录你的选择　${esc(ACTIONS[record]||'已处理')}</p>`:decisionPanel(item)}
      ${copyPrompt(b.ask)}
      ${sources.map(source=>`<a class="text-button" href="${entityRoute(source)}">查看用法　${esc(entityName(source))} ${icon('arrow')}</a>`).join('')}
      <div class="detail-foot"><span>项目来源</span>${link?`<a href="${link}" target="_blank" rel="noopener noreferrer">${esc(item.repository)} ↗</a>`:esc(item.repository)}</div>
    </section>
    <details class="surface disclosure"><summary>查看原始评审、英文资料与技术记录</summary>${originalReview(item)}</details>
    ${events.length?`<details class="surface disclosure"><summary>查看最近记录</summary>${events.map(row=>`<p>${esc(date(row.time))}　${esc(row.detail)}</p>`).join('')}</details>`:''}`;
}
function changeDescription(row) {
  const tag = row.new_release_tag && row.old_release_tag !== row.new_release_tag;
  const before = tag ? row.old_release_tag : (row.old_head_sha || '').slice(0,8);
  const after = tag ? row.new_release_tag : (row.new_head_sha || '').slice(0,8);
  return after ? (before || '首次记录') + ' → ' + after : '上游内容变更';
}
const VERSION_LABELS={
  NO_RELEVANT_CHANGE:'不影响原来的用法', REVIEW_STILL_VALID:'原来的判断仍适用',
  REVIEW_UPDATED:'已更新判断', REVALIDATION_REQUIRED:'换新版前要再试一次',
  OWNER_DECISION_MAY_CHANGE:'值得重新考虑'
};
function versionLabel(row, item=sourceFor(row.source_name)) {
  if (needsTrial(row)&&trialStage(item?.trial_record)!=='finished') return '采用前先试新版';
  return row.review_outcome ? VERSION_LABELS[row.review_outcome] || '已核对说明' : '还没核对完';
}
function needsTrial(row) { return row.review_outcome==='REVALIDATION_REQUIRED'; }
function versionTrialNote(row) {
  const trial=trialStage(sourceFor(row.source_name)?.trial_record);
  if (trial==='none') return '没查到软件试用记录，还不清楚新版是否好用。';
  if (trial==='incomplete') return '上次试用中断，还不清楚新版是否好用。';
  if (trial==='finished') return '之前的试用结果只适用于当时试过的版本。';
  return '还不确定新版能否解决这个问题。';
}
function versionCopy(row) {
  // Legacy reviews sometimes start with a changelog rather than advice.
  const technical=/^[vV]?\d+\.\d+\.\d+\b/.test(row.summary||'')?row.summary:'';
  const note=technical?'':row.summary;
  const fallback=needsTrial(row)?versionTrialNote(row):!row.review_outcome?'发现了更新，还不清楚会不会影响原来的用法。':'';
  return {note:note||fallback, technical};
}
function versionNotices(sources) {
  const names=new Set(sources.filter(Boolean).map(name=>name.toLowerCase()));
  const rows=[...state.summary.stale_reviews,...(state.summary.version_reviews||[])];
  return rows.filter(row=>names.has(row.source_name.toLowerCase())).map(row=>{
    const prefix=names.size>1?displayName(row.source_name)+' · ':'';
    const {note,technical}=versionCopy(row);
    return `<div class="version-note${needsTrial(row)?' retest':''}">
      <strong>${esc(prefix+versionLabel(row))}</strong>${note?`<p>${esc(note)}</p>`:''}
      <details><summary>查看版本记录</summary>
        <p>${esc(changeDescription(row))} · ${esc(date(row.reviewed_at||row.created_at))}</p>
        ${technical?`<p>${esc(technical)}</p>`:''}
      </details></div>`;
  }).join('');
}
function changesPanel(s) {
  const pending=s.stale_reviews;
  const updates=(s.version_reviews||[]).filter(row=>needsTrial(row)&&sourceFor(row.source_name)?.brief.outcome==='tools');
  const rows=pending.length?pending:updates;
  if (!rows.length) return '';
  const heading=pending.length?'新版待核对':'工具升级前要再试';
  return `<section class="surface panel changes-panel">
    ${sectionTitle(heading+' · '+rows.length,'#activity/changes','所有变化')}
    <div class="source-list">${rows.slice(0,3).map(row=>`<div>${icon('branch')}<div>
      <strong>${sourceLink(row.source_name,sourceFor(row.source_name)?.brief.title || row.source_name)}</strong>
      <small>${esc(versionCopy(row).note)}</small>
    </div></div>`).join('')}</div></section>`;
}
function versionFeed(summary, query) {
  const score=searchScore(query);
  const matches=row=>score([row.source_name,sourceFor(row.source_name)?.brief?.title,
    row.summary,versionLabel(row),row.old_release_tag,row.new_release_tag].join(' '));
  const pending=summary.stale_reviews.filter(matches);
  const done=(summary.version_reviews||[]).filter(matches);
  const tool=row=>sourceFor(row.source_name)?.brief.outcome==='tools';
  const groups=[['还没核对完',pending],['工具升级前要再试',done.filter(row=>needsTrial(row)&&tool(row))],
    ['其他项目采用前先试新版',done.filter(row=>needsTrial(row)&&!tool(row))],
    ['已核对的其他变化',done.filter(row=>!needsTrial(row))]];
  const group=([label,rows])=>!rows.length?'':`<section class="version-group"><h2>${label} · ${rows.length}</h2>
    <div class="surface event-feed">${rows.map(row=>{
      const item=sourceFor(row.source_name);
      const {note,technical}=versionCopy(row);
      return `<div class="event-row"><span class="symbol">${icon('branch')}</span><div>
        <strong>${sourceLink(row.source_name,item?entityName(item):row.source_name)}</strong>
        <p>${esc(note||versionLabel(row))}</p><details>
        <summary>${row.change_summary?'查看版本和原文':'查看版本记录'}</summary>
        ${technical?`<p>${esc(technical)}</p>`:''}
        <p>${esc(row.source_name)}　${esc(changeDescription(row))}　${esc(versionLabel(row))}${row.change_summary?'\n'+esc(row.change_summary):''}</p>
        </details></div><time>${esc(shortTime(row.reviewed_at||row.created_at))}</time></div>`;
    }).join('')}</div></section>`;
  const content=groups.map(group).join('');
  return content?`<p class="description">每个项目只显示最近查到的版本。核对说明不会自动升级工具。</p>${content}`:
    query?noMatch('版本记录','reset-activity'):quietState('暂无版本变化','有变化时会显示在这里。');
}
function recentList(items) {
  return `<div class="source-list">${items.map(item=>{
    const url = safeLink(item.url);
    const source = sourceFor(item.repository);
    const link = source ? sourceLink(item.repository,entityName(source))
      : url ? `<a target="_blank" rel="noopener noreferrer" href="${url}">${esc(item.repository)} ↗</a>` : esc(item.repository);
    return `<div>${icon('search')}<div><strong>${link}</strong><small>${esc(source?.brief?.label || '新发现，还没有记录')}</small></div>
      <time>${esc(shortTime(item.time))}</time></div>`;
  }).join('')}</div>`;
}
function scanCount(run) {
  const count=run?.candidate_count;
  if(!Number.isInteger(count)||count<0)return null;
  return count>0||(run.status==='SCAN_SUCCESS'&&run.completed_at)?count:null;
}
function scanCountLabel(run) {
  if(!run)return '还没有查找记录';
  const count=scanCount(run);
  if(count===null)return run.completed_at&&run.status==='SCAN_SUCCESS'?'没有记录项目数':'没查完，数量不确定';
  if(!count)return '查完了，没有选出项目';
  return (run.status==='SCAN_SUCCESS'&&run.completed_at?'选出 ':'目前选出 ')+count+' 个项目';
}
function scanChart(scans) {
  if (!scans.length) return '';
  const max = Math.max(1, ...scans.map(x=>scanCount(x)??0));
  const bars = scans.map((run,i)=>{
    const ok = run.status === 'SCAN_SUCCESS' && run.completed_at;
    const count=scanCount(run);
    const label=date(run.started_at)+' · '+scanCountLabel(run)+' · '+scanStatus(run);
    return `<button class="scan-bar ${ok?'ok':'warn'}" data-scan="${i}" aria-label="${esc(label)}" title="${esc(label)}" aria-pressed="${i===0}">
      <span>${count??'—'}</span><i aria-hidden="true" style="--value:${(count??0)/max};${count===null?'visibility:hidden':''}"></i>
      <small>${esc(shortTime(run.started_at).split(' ')[0])}</small></button>`;
  });
  return `<section class="surface panel scan-panel">
    ${sectionTitle('近 '+scans.length+' 次查找',state.view==='system'?'':'#system','运行状态')}
    <div class="chart-key"><span>选出的项目数</span><span class="chart-ok">完成</span><span class="chart-warn">未完整结束</span></div>
    <div class="scan-chart" role="group" aria-label="按时间查看每次查找的结果">${bars.reverse().join('')}</div>
    <div id="scan-detail" aria-live="polite">${scanDetail(scans[0])}</div>
  </section>`;
}
function scanStatus(run) {
  if (!run.completed_at) return '未记录结束时间';
  if (run.status === 'SCAN_SUCCESS') return '查找完成';
  if (run.failure_class === 'RATE_LIMIT') return '网站限制了查询次数，结果不完整';
  if (run.failure_class === 'NETWORK') return '网络中断，结果不完整';
  return '部分来源未完成';
}
function scanDetail(run) {
  const calls=Number.isInteger(run.request_count)&&(run.request_count>0||scanCount(run)!==null)?run.request_count+' 次请求 · ':'';
  return `<strong>${esc(scanStatus(run))}</strong><span>${esc(date(run.started_at))} · ${calls}${esc(scanCountLabel(run))}</span>`;
}

const EVENTS = {
  ADMITTED:'进入初选', LOCALLY_SCREENED:'完成初选', WAITING_CHANCELLOR:'等进一步评审',
  CHANCELLOR_DECIDED:'已评审', SCAN_SUCCESS:'查找完成', SCAN_NOT_EVALUATED:'未能查完',
  ACTIVE_PATTERN:'留作参考', REFERENCE_ONLY:'留作参考', WATCH:'以后再看', ARCHIVE:'暂时搁置',
  NO_MATERIAL_USE:'没有用于实际任务', USED:'已用于实际任务', TRIAL_ENABLED:'通过试用',
  BLOCKED_HUMAN:'等待确认', IGNORE:'暂时不用', VALIDATION_FAILED:'验证没有通过'
};
function renderActivity(){
  const s=state.summary;
  app.innerHTML=`<div class="library-heading"><h1>最近动态</h1></div>
    <div class="activity-toolbar">
      ${switchOptions([['all','处理记录'],['discoveries','新发现'],['changes','版本变化'+(s.stale_reviews.length?' · '+s.stale_reviews.length+' 待核对':'')],['scans','查找记录']],state.activityFilter,'activity','按内容查看')}
      ${state.activityFilter!=='scans'?searchField('activity-search','查找相关项目',state.activityQuery):''}
    </div><div id="events"></div>`;
  filterActivity();
}
function filterActivity() {
  const s=state.summary, out=app.querySelector('#events'), q=state.activityQuery;
  const score=searchScore(q);
  const matches=name=>score((name||'')+' '+(sourceFor(name)?.brief?.title || ''));
  let content='';
  if (state.activityFilter==='changes') {
    out.innerHTML=versionFeed(s,q);
    return;
  } else if (state.activityFilter==='scans') {
    out.innerHTML=scanChart(s.recent_scans)||quietState('暂无查找记录','查找新项目后，会在这里显示结果。');
    return;
  } else if (state.activityFilter==='discoveries') {
    const list=s.recent_discoveries.filter(x=>matches(x.repository));
    if (list.length) content=recentList(list);
  } else {
    content=state.activity.filter(x=>score([sourceFor(x.repository)?.brief.title,x.repository,EVENTS[x.machine_status]].join(' '))).map(row=>{
      const title=sourceFor(row.repository)?.brief.title || row.repository || '查找新项目';
      const verb=EVENTS[row.machine_status]||'有一条新记录';
      return `<div class="event-row"><span class="symbol">${icon(row.type==='radar'?'search':'clock')}</span>
        <div><strong>${sourceLink(row.repository,title)}</strong><p>${esc(verb)}</p>
        <details><summary>查看原始记录</summary><p>${esc(row.repository)}　${esc(row.detail || row.status)}</p></details></div>
        <time>${esc(shortTime(row.time))}</time></div>`;
    }).join('');
  }
  out.innerHTML=content?`<section class="surface event-feed">${content}</section>`:q?noMatch('记录','reset-activity'):
    quietState('暂无记录','有变化时会显示在这里。');
}
function runLabel(run) {
  if (!run) return '暂无记录';
  if (!run.completed_at) return '没有结束记录';
  if (run.status==='NOT_DUE') return '还没到检查时间';
  if (run.status==='NOT_EVALUATED') return '未能检查';
  if (run.status==='CHANCELLOR_HOST_REVIEW_REQUIRED') return '等候复查';
  if (run.deferred_count) return '有些项目推迟';
  if (run.status==='PARTIAL_FAILURE' || run.failure_count || run.failure_class || run.exit_status || /FAIL|NOT_EVALUATED/.test(run.status||'')) return '未全部完成';
  return '已完成';
}
function systemIssues(h){
  const issues=h.issues||[];
  const list=[];
  function add(keys,title,detail,sources){
    if (keys.some(x=>issues.includes(x))) {
      list.push([title,detail,sources]);
      keys.forEach(k=>known.add(k));
    }
  }
  const known=new Set();
  const last=h.autonomous_intelligence||{};
  const limitedSearch=last.collection_failures?.some(x=>[x.code,x.cause].some(c=>String(c).startsWith('RATE_LIMIT')));
  const partialSearch=last.collection_failures?.some(x=>x.cause==='INCOMPLETE_SEARCH');
  const missingRegion=last.frontier_source?.failures?.some(x=>x.code==='FRONTIER_REGION_UNAVAILABLE');
  const invalidVersion=last.collection_failures?.some(x=>x.code==='FIXED_OPPORTUNITY_SOURCE_REQUIRED');
  const causes=[invalidVersion?'有项目缺少可核对的版本号，已单独跳过。':'',limitedSearch?'查找新项目时达到了网站的查询上限。':'',
    partialSearch?'网站只返回了部分结果，下回会继续核对。':'',missingRegion?'有个资料来源在当前地区无法访问。':''].join('');
  add(['SCHEDULER_NATURAL_VALIDATION_FAILED','TASK_LAST_RESULT_NONZERO','AUTONOMOUS_LOOP_PARTIAL_FAILURE'],
    '上次后台任务只完成了一部分',causes||'已有结果已保留。没有查到的部分，不能当作没有更新。');
  const upstream=issues.filter(x=>x.startsWith('UPSTREAM_CHECK_')||x==='UPSTREAM_UNRESOLVED_FAILURE');
  const failed=h.unresolved_upstream_sources||[], deferred=h.deferred_upstream_sources||[];
  const limited=upstream.some(x=>x.includes('RATE_LIMIT'))||h.latest_upstream_run?.failure_class==='RATE_LIMIT';
  const allMissing=failed.length&&failed.every(x=>x.last_error_code==='HTTP_404');
  add(upstream,allMissing?'有 '+failed.length+' 个项目找不到原地址':limited?'网站限制了查询次数':'部分项目没能查到新版',
    allMissing?'原地址可能已更改，项目也可能转为私有或下线。':
    limited?'等网站恢复查询额度后才能重试，已保存的工具仍可查看。':'等待下次核对，已保存的内容仍可查看。',failed);
  const rateDeferred=deferred.some(x=>x.reason==='RATE_LIMIT_DEFERRED')||h.latest_upstream_run?.deferred_reason==='RATE_LIMIT_DEFERRED';
  add(['UPSTREAM_DEFERRED'],deferred.length?'有 '+deferred.length+' 个项目推迟检查':'本次有项目没查完',
    (rateDeferred?'网站暂时限制了查询次数。':'本轮已达到查询次数上限。')+'这些项目还没查完，不能判定是否有更新。',deferred);
  const direct=h.runtime_probes?.codex?.via==='DIRECT';
  add(['CODEX_NETWORK_UNREACHABLE'],direct?'后台直连检查没通过':'后台联网检查没通过',
    (direct?'这次检查没有经过代理。':'')+'你正在用的助手可能仍能正常工作。');
  add(['PIPELINE_STALLED','BACKGROUND_REVIEW_FAILURE','HOST_REVIEW_NEEDS_ATTENTION'],'有项目没能完成评审','需要核对材料，暂时没有可靠结论。');
  add(['SCHEDULER_QUERY_FAILED','SCHEDULER_EVENTS_UNAVAILABLE'],'无法确认计划任务状态','本机暂时读不到完整的运行记录。');
  add(['DATABASE_NOT_INITIALIZED'],'还没建立本地资料库','需要完成项目初始化。');
  const runner=h.runtime_probes?.docker?.status;
  const receipt=h.runtime_probes?.secure_execution;
  const needsEngine=libraryItems('mine').some(x=>x.requires_isolation)||last.trial_status==='RUNTIME_UNAVAILABLE';
  if(needsEngine&&runner==='STOPPED'){
    list.push(['试用环境没有启动','查资料和浏览工具箱不受影响。需要运行时，先确认 Docker Desktop 正常启动，再点“重新检查”。']);
  } else if(needsEngine&&runner==='NOT_INSTALLED'){
    list.push(['找不到试用环境','需要先准备隔离环境才能运行这些工具。浏览已有内容不受影响。']);
  } else if(needsEngine&&runner==='RUNNING'&&isolationState(h)==='offline'){
    const changed=receipt?.runtime_health==='BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST';
    const missing=receipt?.status!=='VERIFIED_RECEIPT';
    list.push([changed?'试用环境的版本变了':missing?'还没有有效的隔离验证记录':'试用环境不符合运行要求',
      changed?'请重新验证隔离环境。原来的记录只适用于上次验证的版本。':
      missing?'环境已启动，还需要先验证它能把试用软件与个人文件隔开。':'环境已启动，但系统类型或资源限制不符合要求，暂时无法试用。']);
  } else if(needsEngine&&isolationState(h)==='unknown'){
    list.push(['暂时无法确认试用环境',runner==='RUNNING'?'环境有响应，但无法和上一次的验证记录核对。':'当前连接情况不明。可以稍后点“重新检查”。']);
  }
  const checks=h.runtime_probes?.trial_readiness;
  if(h.runtime_probes?.trial_control?.reason==='INVALID_TRIAL_CONTROL'){
    list.push(['暂停设置无法读取','为防止误运行，已暂停自动试用和安装。请检查本机的试用设置。']);
  }
  if(checks&&checks.status!=='READY'){
    const missing=Object.entries(checks.runtimes||{}).filter(([,v])=>v!=='READY')
      .map(([k])=>({CLI:'命令行',PYTHON:'Python',NODE:'Node'}[k])).filter(Boolean);
    list.push(['试用环境还没备齐',missing.length?'需要重新检查'+missing.join('、')+' 环境。':'未能确认本机的试用环境，请稍后重新检查。']);
  }
  const other=issues.filter(x=>!known.has(x));
  if(other.length)list.push(['还有 '+other.length+' 条运行提醒','展开下方的技术记录查看原因。']);
  return list;
}
function loading(text) { return `<div class="loading-state" role="status"><span></span>${esc(text)}</div>`; }
function unavailable(text,action) {
  return `<div class="error-state" role="alert"><strong>${esc(text)}</strong><button class="primary-button" data-action="${action}">重新读取</button></div>`;
}
function affectedProjects(sources) {
  if(!sources?.length)return '';
  const cards=new Map(state.capabilities.filter(x=>x.source_id).map(x=>[x.source_id,x]));
  const rows=sources.map(x=>cards.get(x.source_id)).filter(Boolean);
  if(!rows.length)return '';
  const links=rows.map(item=>`<a href="${entityRoute(item)}">${esc(entityName(item))} ${icon('arrow')}</a>`).join('');
  const key=sources[0].last_error_code?'failed':'deferred';
  const expanded=history.state?.expanded?.includes(key);
  return rows.length===1?`<div class="affected-projects">${links}</div>`:
    `<details class="affected-projects" data-remember="${key}" ${expanded?'open':''}><summary>查看涉及的项目 · ${rows.length}</summary>${links}</details>`;
}
function trialControlRow(h) {
  const probes=h?.runtime_probes;
  if (!probes?.trial_control) return '';
  const paused=probes.trial_control.mode==='CHECK_ONLY';
  const ready=probes.trial_readiness?.status==='READY';
  const env=ready?'三种试用环境已就绪。':isolationState(h)==='ready'?'隔离环境有响应。':'';
  const detail=paused?'仍会查找和评审项目，不会试用或安装软件。':
    '只有通过安全检查的项目才会安排试用。';
  return `<div class="event-row">${icon('shield')}<div><strong>自动试用</strong><p>${env}${detail}</p></div>
    <span class="status-chip ${paused?'neutral':'ok'}">${paused?'已暂停':'已开启'}</span></div>`;
}
function trialRunRow(loop) {
  if (!loop?.completed_at || !Number.isInteger(loop.trials_run) || loop.trials_run<0) return '';
  const count=loop.trials_run, blocked=loop.blocked_trial_runs||0;
  const reasons={
    PAUSED:['已暂停','当时已暂停自动试用。'],
    RUNTIME_UNAVAILABLE:['当时未就绪',blocked>1?'此前连续 '+blocked+' 轮没能准备好试用环境。':'当时没能准备好试用环境。'],
    PREPARATION_UNAVAILABLE:['没能备齐材料','准备试用材料时中断。'],
    NOT_AUTO_PREPARABLE:['需单独准备','已有办法无法自动试用这项软件。'],
    BUDGET_STOP:['本轮已暂停','本轮试用时间或次数已用完。'],
    IDLE:['没有试用','本轮没有安排软件试用。']
  };
  const interrupted=!loop.trial_status&&loop.collection_failures?.some(x=>x.stage==='LOOP');
  const reason=interrupted?['未开始','后台任务提前中断，没进入试用。']:
    Object.hasOwn(reasons,loop.trial_status)?reasons[loop.trial_status]:null;
  const warn=reason&&!['IDLE','PAUSED'].includes(loop.trial_status);
  const label=reason?reason[0]:count?'已运行':'没有试用';
  const explanation=reason?reason[1]:'';
  const detail=count?'这次实际运行 '+count+' 次。'+explanation:
    explanation+(warn&&!interrupted?'这次没有运行软件，无法判断效果。':explanation?'':'没有找到运行软件的记录。');
  return `<div class="event-row">${icon('shield')}<div><strong>上次试用情况</strong>
    <p>${esc(detail)}</p><small>${esc(date(loop.completed_at))}</small></div>
    <span class="status-chip ${warn?'warn':count?'ok':'neutral'}">${label}</span></div>`;
}
function renderSystem(){
  if (state.runtime!=='ok') {
    app.innerHTML=state.runtime==='loading'?loading('正在核对后台运行记录…'):unavailable('暂时读不到后台状态，工具箱仍然可用。','reload-status');
    return;
  }
  const h=state.summary.health, issues=systemIssues(h);
  const upstream=h.latest_upstream_run||{};
  const queued=h.active_pending||0, reviewed=h.latest_stage_b_run?.success_count;
  const reviewInfo=[reviewed?'这次评完 '+reviewed+' 个项目':'',queued?'还有 '+queued+' 项等评审':'']
    .filter(Boolean).join('，')||(h.latest_stage_b_run?.no_pending?'没有需要评审的项目':
      h.latest_stage_b_run?'这次没有完成项目评审':'还没有评审记录');
  const failed=upstream.failure_count||0, deferred=upstream.deferred_count||0;
  const statusRows=[
    ['search','查找新项目',h.latest_scan_run,scanCountLabel(h.latest_scan_run)],
    ['file','评审项目',h.latest_stage_b_run,reviewInfo],
    ['branch','检查版本变化',h.latest_upstream_run,h.latest_upstream_run?'本次查到 '+(upstream.checked_count||0)+' 项'+(failed?' · '+failed+' 项检查失败':'')+(deferred?' · '+deferred+' 项推迟':''):'还没有版本检查记录'],
  ];
  const title=issues.length?'有 '+issues.length+' 类运行提醒':h.status==='HEALTHY'?'后台运行正常':'后台状态待核实';
  app.innerHTML=`<div class="library-heading"><h1>运行状态</h1><button class="text-button" data-action="reload-status">${icon('refresh')} 重新检查</button></div>
    <div class="status-grid"><section class="surface panel"><h2>${title}</h2>
      ${trialControlRow(h)}${trialBacklogLink()}
      ${issues.map(([title,detail,sources])=>`<div class="notice-row"><strong>${esc(title)}</strong><p>${esc(detail)}</p>${affectedProjects(sources)}</div>`).join('')||'<p>目前没有新的运行提醒。</p>'}
    </section><section class="surface panel"><h2>最近一次运行</h2>
      ${statusRows.map(([symbol,title,row,info])=>`<div class="event-row">${icon(symbol)}<div><strong>${title}</strong>
        <p>${esc(info)}</p><small>${esc(date(row?.started_at))}</small></div><span class="status-chip ${runLabel(row)==='已完成'?'ok':'warn'}">${runLabel(row)}</span></div>`).join('')}
      ${trialRunRow(h.autonomous_intelligence)}
      <a href="#activity/changes" class="foot-link">查看版本变化和核对结果 ${icon('arrow')}</a></section></div>
    ${scanChart(state.summary.recent_scans)}
    <details class="surface disclosure"><summary>查看后台组件、运行环境与技术记录</summary><div id="technical-system"></div></details>`;
  app.querySelector('.disclosure').addEventListener('toggle',function(){
    const pane=this.querySelector('#technical-system');
    if (this.open && !pane.childElementCount) technicalSystem(pane);
  });
}

const DOC_NAMES = {
  AUTONOMOUS_LOW_RISK_TRIAL:'低风险工具的试用记录', AUTONOMOUS_TRIAL_PREPARATION:'试用前要准备什么',
  'BMAD-SPEC-KIT-PATTERN_DELTA':'两种项目规划方法的区别', CAPABILITY_ROUTING_REAL_USE:'怎样确认工具确实用过',
  CHANCELLOR_SCHEDULER_REPAIR:'后台定时评审的修复记录', CODING_AGENT_WORKFLOW_ENHANCEMENT:'改进编程助手的工作方式',
  current:'当前工具评审结果', latest:'最近一次项目初筛', prefilter_latest:'初筛明细', index:'工具箱目录',
  'karpathy-llm-wiki':'用助手整理个人知识库', REVIEW_NEXT:'接下来要看的项目',
  README:'项目介绍（英文）', 'README.zh-CN':'项目介绍（中文）', USAGE:'使用指南', CONTRIBUTING:'参与开发',
  CURRENT_PROJECT_STATE:'当前进展', CAPABILITY_FLOW:'工具从发现到使用的过程',CAPABILITY_RENEWAL:'工具更新与替换',
  CAPABILITY_ROUTING:'怎么为任务选择工具',AUTONOMOUS_INTELLIGENCE:'后台如何查找和评审项目',
  AUTONOMOUS_TRIAL:'自动试用的条件', AUTONOMOUS_CAPABILITY_GROWTH_V1:'自动扩充工具箱的规则',
  BOUNDED_FACT_CHAIN_CONTROLLER:'怎样控制事实核对的范围', BOUNDED_INTERACTIVE_FACT_CHAIN:'按步骤核对事实',
  CAPABILITY_ACQUISITION_BATCH:'批量筛选工具', CAPABILITY_BOOTSTRAP:'工具箱初始化',
  CAPABILITY_EXPANSION_RESEARCH:'扩充工具的调研记录', CAPABILITY_EXPANSION_SPRINT:'扩充工具的阶段记录',
  CAPABILITY_YIELD_REBALANCE:'调整筛选工具的优先级',TRADINGAGENTS_SCOPED_TRIAL:'研究助手的有限试用',
  EVIDENCE_CONDITIONED_SYNTHESIS:'从证据得出有条件的结论', EVIDENCE_DIRECTED_RETRIEVAL_METHOD:'根据证据补查资料',
  EXECUTABLE_TRIAL_CONTRACT:'工具试用的要求',FRONTIER_SIGNALS:'新技术线索来自哪里',
  CAPABILITY_USAGE_EVENT_FUTURE:'怎样记录工具使用情况',HIGH_LEVERAGE_CAPABILITIES:'优先考虑哪些工具',
  SECURE_EXECUTION:'如何安全地试用工具', PROACTIVE_INTELLIGENCE:'主动寻找新工具',PROBE_AI_WORKFLOW_TRIAL:'助手工作流程试用',
  GAPS:'还有哪些事情做不到',REPOMIX_VALUE_TRIAL:'代码整理工具试用',PERSONAL_CODEX_GIT_POLICY_OVERRIDE:'项目提交和发布约定',
  REVIEW_HANDOFF:'如何交接评审任务',RISK_TIERS:'不同风险的处理方式',QUALIFICATION:'怎样确认工具能用',
  TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE:'技术丞相的整体设计', VALUE_FIRST_ACQUISITION:'按实际价值选择工具',
  MY_CAPABILITIES:'我的工具清单','v0.2.0':'第二版发布说明','product-value-recovery':'改进工具的实际使用效果'
};
function docName(item) {
  const source=sourceFor(item.title);
  if (source) return entityName(source);
  const key=item.path.split('/').pop().replace(/\.md$/i,'').replace(/_\d{8}$/,'').replace(/^\d{4}-\d\d-\d\d-/,'');
  if (Object.hasOwn(DOC_NAMES,key)) return DOC_NAMES[key];
  if (key.startsWith('control-center')||key.startsWith('human-control')) return '界面与交互设计'+(key.endsWith('design')?'方案':'记录');
  if (key.startsWith('capability-')) return '工具箱设计'+(key.endsWith('design')?'方案':'记录');
  return item.title;
}
function renderDocuments(){
  if(state.docs!=='ok') {
    app.innerHTML=state.docs==='loading'?loading('正在整理文档…'):unavailable('暂时读不到文档清单。','reload-docs');
    return;
  }
  const categories=[...new Set(state.documents.map(item=>item.category))];
  app.innerHTML=`<div class="library-heading"><h1>文档</h1></div>
    <div class="library-toolbar">${searchField('doc-search','搜索标题或文件名',state.documentQuery)}
      ${selectField('doc-category',[['','全部分类'],...categories.map(x=>[x,x])],state.documentCategory,'按分类筛选')}
      <span role="status" id="filter-count"></span></div><div id="doc-list"></div>`;
  filterDocuments();
}
function filterDocuments(){
  const score=searchScore(state.documentQuery);
  const docs=state.documents.filter(item=>(!state.documentCategory||item.category===state.documentCategory)
    && score([docName(item),item.title,item.path].join(' ')));
  app.querySelector('#filter-count').textContent=docs.length+' 份';
  app.querySelector('#doc-list').innerHTML=docs.length ? `<div class="surface document-library">${docs.map(item=>
    `<a class="document-row" href="#document/${encodeURIComponent(item.path)}">${icon('file')}<strong>${esc(docName(item))}</strong>
      <span>${esc(item.category)}</span><time>${esc(shortTime(item.modified))}</time>${icon('arrow')}</a>`).join('')}</div>`
    :state.documents.length ? noMatch('文档','reset-docs') : quietState('还没有文档','这里会列出可阅读的本地报告和项目说明。');
}
async function openDocument(path){
  const page=state.page;
  app.innerHTML=loading('正在读取文档…');
  try {
    const doc=await getJSON('/api/document?path='+encodeURIComponent(path));
    if (page!==state.page) return;
    const entry=state.documents.find(item=>item.path===path);
    const label=entry?docName(entry):'文档原文';
    app.innerHTML=`${breadcrumb(label,'#documents','文档')}<article class="surface markdown-reader">
      <header><h1>${esc(label)}</h1><small>${esc(path)}</small></header><div class="markdown">${doc.html}</div></article>`;
  } catch (_) {
    if (page===state.page) app.innerHTML=breadcrumb('读取失败','#documents','文档')+unavailable('文档找不到或暂时无法读取。','retry-document');
  }
}
