var state = { summary: null, view: 'home', capabilities: [], documents: [], activity: [], detailId: null, librarySection: 'mine' };
var app = document.querySelector('#app');
var VIEW_LABELS = {home:'总览',capabilities:'能力库',activity:'最近动态',system:'系统状态',documents:'文档'};
var NAME_MAP = {'tt-a1i/archify':'Archify','github/spec-kit':'Spec Kit','bmad-code-org/BMAD-METHOD':'BMAD Method','langchain-ai/langchain':'LangChain','coleam00/archon':'Archon','TauricResearch/TradingAgents':'TradingAgents','nieledran/backtesting-engine':'backtesting-engine','sentrux/sentrux':'Sentrux'};
var CATEGORY_MAP = {'AI_AGENT':'AI / 智能体','AI_EXPERIENCE':'AI / 体验','QUANT_DATA':'量化 / 数据','WATCHLIST':'观察清单','DEVELOPER_TOOL':'开发工具','KNOWLEDGE':'知识与方法','RESEARCH_LEARNING':'研究与学习','PRODUCTIVITY':'效率工具','BUSINESS_MONEY':'商业与财务','CHANGE_SIGNAL':'更新动态','GENERAL':'其他'};
var STATUS_MAP = {'USED':'已经实际使用','USABLE':'现在可以使用','ADOPTED_METHOD':'已采用的方法','EVALUATION_SUGGESTED':'评估建议','WAITING_VALIDATION':'已排队，待验证','VALIDATING':'正在验证','HUMAN_DECISION':'需要你决定','WATCHLIST':'继续观察','NOT_ADOPTED':'暂不采用','VALIDATION_FAILED':'验证未通过','ARCHIVED':'已归档','TRIAL_ENABLED':'可直接使用','ACTIVE_PATTERN':'知识参考','REFERENCE_ONLY':'知识参考','QUARANTINE_READY':'等待验证','CANDIDATE_FOR_QUARANTINE':'进入验证','BLOCKED_HUMAN':'需要你决定','FAILED_VALIDATION':'验证未通过','REVIEWED':'已完成判断','SCAN_SUCCESS':'扫描完成','SCAN_NOT_EVALUATED':'扫描需要注意','CHANCELLOR_SUCCESS':'处理完成','CHANCELLOR_SUCCESS_NO_PENDING':'处理完成，无待办','RUNNING':'运行中','COMPLETED':'已完成','SUCCESS':'正常','DEGRADED':'有运行提醒','DEGRADED_HISTORY_ONLY':'有历史提醒','NOT_EVALUATED':'需要注意'};
var FEEDBACK_LABELS = {'APPROVE_FOR_REVIEW':'可继续隔离评估','WATCH':'保留参考','NOT_USEFUL':'暂不采用','TOO_RISKY':'风险过高，暂不采用'};
var DELTA_LABELS = {'NO_RELEVANT_CHANGE':'变化不影响原判断','REVIEW_STILL_VALID':'原判断仍适用','REVIEW_UPDATED':'判断已更新','REVALIDATION_REQUIRED':'需要重新验证','OWNER_DECISION_MAY_CHANGE':'可能需要重新决定'};

function esc(value) { return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function date(value, technical) { if (!value) return '暂无'; var d = new Date(value); if (isNaN(d.getTime())) return String(value); return d.toLocaleString('zh-CN', technical ? {hour12:false} : {year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}); }
function displayName(repo) { return NAME_MAP[repo] || String(repo || '未命名能力').split('/').pop().replace(/[-_]+/g, ' '); }
function category(value) { return CATEGORY_MAP[value] || String(value || '其他').replace(/_/g, ' '); }
function humanStatus(value) { return STATUS_MAP[value] || String(value || '暂无').replace(/_/g, ' '); }
function statusClass(value) { var s = String(value || ''); if (['USED','USABLE','ADOPTED_METHOD','TRIAL_ENABLED','SUCCESS','正常','REACHABLE','OBSERVED','CURRENT_STABLE','OK'].indexOf(s) >= 0) return 'ok'; if (s === 'UNREACHABLE' || s === 'STOPPED' || s === 'STALE' || s === 'PARTIAL' || s === 'REVIEW_AVAILABLE_VERSION') return 'warn'; if (s.indexOf('FAIL') >= 0 || s.indexOf('NOT_ADOPTED') >= 0 || s === '异常' || s === 'NOT_EVALUATED') return 'bad'; if (s.indexOf('BLOCKED') >= 0 || s === 'HUMAN_DECISION' || s.indexOf('DEGRADED') >= 0 || s.indexOf('NEED') >= 0 || s.indexOf('提醒') >= 0) return 'warn'; if (s.indexOf('QUARANTINE') >= 0 || s.indexOf('CANDIDATE') >= 0 || s === 'VALIDATING' || s === 'RUNNING') return 'info'; return 'neutral'; }
function chip(value, label) { return '<span class="status-chip ' + statusClass(value) + '"><span class="status-dot" aria-hidden="true"></span>' + esc(label || humanStatus(value)) + '</span>'; }
function tag(label, cls) { return '<span class="tag ' + (cls || '') + '">' + esc(label) + '</span>'; }
function getJSON(url) { return fetch(url, {cache:'no-store'}).then(function (response) { if (!response.ok) throw new Error(response.statusText); return response.json(); }); }
function postJSON(url, payload) { return fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}).then(function (response) { return response.json().then(function (body) { if (!response.ok) throw new Error(body.error || response.statusText); return body; }); }); }
function issueLabel(value) { var maintenance = {HUMAN_DECISIONS_UNAVAILABLE:'暂时无法核对人工待办',HOST_REVIEW_NEEDS_ATTENTION:'宿主评审材料需复核',AUTONOMOUS_LOOP_PARTIAL_FAILURE:'部分后台步骤未完成',BACKGROUND_REVIEW_FAILURE:'有评审未通过或等待重试',UPSTREAM_UNRESOLVED_FAILURE:'上游检查仍有未恢复失败',SCHEDULER_QUERY_FAILED:'无法读取计划任务状态',SCHEDULER_EVENTS_UNAVAILABLE:'无法核验自然调度记录'}; if (maintenance[value]) return maintenance[value]; if (value === 'SCHEDULER_NATURAL_VALIDATION_FAILED') return '自然调度验证失败'; if (value === 'SCHEDULER_NATURAL_REVALIDATION_PENDING') return '调度修复已应用，等待自然重跑'; if (value === 'PIPELINE_STALLED') return '候选评审交接停滞'; if (String(value).indexOf('UPSTREAM_CHECK_') === 0) return '上游变化监测未完成'; return {'UPSTREAM_REVIEW_NEEDS_ATTENTION':'上游增量复审需要检查','ACTIVE_PENDING_PACKETS':'Chancellor 尚有待重试项目','TASK_LAST_RESULT_NONZERO':'计划任务上次未完整结束','STALE_OR_MALFORMED_LOCK':'后台锁需要检查','LOCK_OWNER_IDLE':'后台锁持有者空闲','RUNNER_HEARTBEAT_STALE':'后台心跳过期','CODEX_NETWORK_UNREACHABLE':'Codex 端点探测未通过','INCOMPLETE_SCAN_RUN':'存在未完成扫描记录'}[value] || humanStatus(value); }
function issueDetail(value) { var maintenance = {HUMAN_DECISIONS_UNAVAILABLE:'读取评审材料失败，无法确认当前待办数。原有权限限制保持不变。',HOST_REVIEW_NEEDS_ATTENTION:'请求缺失、无法读取或与当前证据不符。运行 host-review --pending 查看原因，复核前请勿沿用旧答复。',PIPELINE_STALLED:'已有候选通过初筛，超过一天仍未找到对应的正式评审材料。',BACKGROUND_REVIEW_FAILURE:'待重试和已达到重试上限的材料均保留，详情见 health 中的 queue_inventory。',AUTONOMOUS_LOOP_PARTIAL_FAILURE:'部分来源或试用环境不可用。已完成的独立观察与评审结果仍然保留。',UPSTREAM_UNRESOLVED_FAILURE:'已有来源检查失败仍未恢复；六小时退避后优先重试，零次检查不会代表无变化。',SCHEDULER_QUERY_FAILED:'任务查询失败不代表任务未安装；当前状态无法确认。',SCHEDULER_EVENTS_UNAVAILABLE:'任务存在，但事件记录暂不可读；当前不能确认自然运行结果。'}; if (maintenance[value]) return maintenance[value]; if (value === 'SCHEDULER_NATURAL_VALIDATION_FAILED') return 'Windows 已记录真实自然运行失败；手工运行成功不能替代自然完成证据。历史失败保留在计划任务记录中。'; if (value === 'SCHEDULER_NATURAL_REVALIDATION_PENDING') return '已开启错过计划后补跑，历史失败仍保留。等待 Windows 按原计划或错过计划补跑，并取得完整完成链。'; if (String(value).indexOf('UPSTREAM_CHECK_') === 0) return value.indexOf('RATE_LIMIT') >= 0 ? 'GitHub API 配额不足，本轮监测未完成；不会把失败误判为无更新。' : value.indexOf('NETWORK') >= 0 ? '网络请求失败，本轮监测未完成；下次运行会重试。' : '上游监测遇到异常，已有指纹与判断不会被覆盖。'; return {'UPSTREAM_REVIEW_NEEDS_ATTENTION':'有变化已排队，但自动复审多次未完成；旧判断仍标记为待复审。','ACTIVE_PENDING_PACKETS':'这是后台判断队列，不需要你手动处理；Chancellor 会在下次运行继续尝试。','TASK_LAST_RESULT_NONZERO':'上次后台判断未完整结束，证据已保留；若后续运行恢复正常，无需你操作。','STALE_OR_MALFORMED_LOCK':'后台锁可能需要检查，系统不会在锁状态不明时继续写入。','LOCK_OWNER_IDLE':'锁进程仍存活，但长时间没有 CPU 进展，可能已挂起；先确认进程再决定是否终止。','RUNNER_HEARTBEAT_STALE':'锁仍存在，但最近一次阶段心跳超过 15 分钟；检查是否卡在外部调用。','CODEX_NETWORK_UNREACHABLE':'本机到配置端点的 TCP 探测失败。宿主评审仍可读取本地材料。','INCOMPLETE_SCAN_RUN':'最近一次扫描没有形成完整结论，不能据此判断为没有项目。'}[value] || '该提醒来自已有健康检查，不影响能力库读取。'; }
function formLabel(item) { return item.capability_id ? '能力' : item.method_id ? '方法' : item.item_kind === 'METHOD_SOURCE' ? '方法来源' : item.entity_kind === 'SOURCE' ? '来源项目' : item.item_kind === 'CANDIDATE' ? '候选项目' : item.item_kind === 'PROJECT' ? '项目' : '知识参考'; }
function primaryStatusLabel(item) { return item.human_category_label || humanStatus(item.human_category) || item.lifecycle_status || humanStatus(item.activation_state); }
function taskResultLabel(value, status, natural) { if (status === 'NOT_INSTALLED') return '未安装（可选）'; if (natural) return {'NATURAL_VALIDATION_FAILED':'自然调度失败','NATURAL_REVALIDATION_PENDING':'已修复，等待自然重跑','NATURAL_VALIDATION_PASS':'自然调度已通过','NATURAL_VALIDATION_PENDING':'尚无自然完成证据','NOT_EVALUATED':'自然调度证据暂不可读'}[natural.status] || '自然调度需检查'; if (value === 0 || value === '0') return '上次运行正常'; if (value == null || value === '' || value === 'UNKNOWN') return '暂无运行记录'; return '上次运行需检查'; }
function taskValidationDetail(task) { var n = task.natural_validation || {}; var parts = []; if (n.fix_applied_at) parts.push('已开启错过计划后补跑；仍需已登录会话和可用电源。'); if (n.last_failure) parts.push('历史失败：' + date(n.last_failure.at) + (n.last_failure.id === 153 ? '，错过计划。' : n.last_failure.id === 332 ? '，用户未登录。' : '，执行未完成。')); if (task.next_run && task.next_run !== 'UNKNOWN') parts.push('下次计划 ' + date(task.next_run)); return parts.join(' '); }
function collectionReason(item) { return item.classification_reason || 'TechChancellor 已完成项目判断并保留记录，便于后续追踪和重新评估。'; }
function artPosition(value) { var hash = 0; String(value || '').split('').forEach(function (char) { hash = ((hash << 5) - hash) + char.charCodeAt(0); hash |= 0; }); return Math.abs(hash % 5) * 25; }
function chineseFirst(value, fallback) { return /[\u3400-\u9fff]/.test(String(value || '')) ? value : fallback; }
function quietState(title, detail) { return '<div class="quiet-state"><span class="quiet-mark">✓</span><div><strong>' + esc(title) + '</strong><p>' + esc(detail) + '</p></div></div>'; }
function viewHeader(kicker, title, subtitle, extra) { return '<div class="page-head"><div><span class="kicker">' + esc(kicker) + '</span><h1>' + esc(title) + '</h1><p>' + esc(subtitle) + '</p></div>' + (extra || '') + '</div>'; }
function bulletList(items, emptyText) { var values = (items || []).filter(Boolean); return values.length ? '<ul class="clean-list">' + values.map(function (item) { return '<li>' + esc(item) + '</li>'; }).join('') + '</ul>' : '<p class="muted">' + esc(emptyText) + '</p>'; }
function reviewReason(item) {
  var readiness = item.activation_readiness || {};
  if (item.decision_kind === 'PERMISSION_REVIEW') {
    return item.opportunity && item.opportunity.comparison_stale
      ? '评估依据已变化。重新比较后还需核对权限。'
      : '试用涉及额外权限。先核对版本、输入范围和执行条件。';
  }
  if (item.decision_kind === 'SPECIFIC_REQUIREMENT') {
    return (item.validation_plan || {}).user_action || item.next_step;
  }
  if (item.decision_kind === 'FEEDBACK') {
    if (readiness.blocker === 'CREDENTIAL_REQUIRED' || item.activation_notes === 'CREDENTIAL_REQUIRED') {
      return '涉及凭据。可以选择是否继续隔离评估，无需在这里提供凭据。';
    }
    return '请选择继续隔离评估、保留参考或暂不采用。';
  }
  return item.opportunity && item.opportunity.trial_plan || item.next_step;
}

function decisionPanel(item) {
  if (!item.human_action_required) return '';
  if (item.decision_kind === 'PERMISSION_REVIEW') {
    return '<section class="detail-section decision-panel"><h2>需复核权限</h2><p>' + esc(reviewReason(item)) +
      '这里没有发起授权或运行请求。</p></section>';
  }
  if (item.validation_plan && item.validation_plan.status === 'HUMAN_GATE') return '<section class="detail-section decision-panel"><h2>需要你做什么</h2><p>' + esc(item.validation_plan.user_action) + '</p><p>已有评审批准保留；重复点击批准不会解决此执行条件。</p></section>';
  var selected = item.human_decision && item.human_decision.label || '';
  var intro = selected ? '当前已记录“' + (FEEDBACK_LABELS[selected] || humanStatus(selected)) + '”。你可以重新选择，最后一次记录为准。' : reviewReason(item);
  function option(label, copy, primary) { return '<button class="decision-button' + (primary ? ' primary' : '') + '" data-feedback-label="' + label + '" data-feedback-repository="' + esc(item.repository) + '" aria-pressed="' + (selected === label ? 'true' : 'false') + '">' + copy + '</button>'; }
  return '<section class="detail-section decision-panel"><span class="section-label">需要你的决定</span><h2>下一步怎么处理</h2><p>' + esc(intro) + '</p><div class="decision-actions">' + option('APPROVE_FOR_REVIEW','可继续隔离评估',true) + option('WATCH','保留参考',false) + option('NOT_USEFUL','暂不采用',false) + '</div><small class="decision-safety">这里只记录你的处理意见，不会自动安装、运行，也不会接入受保护项目。</small><p class="decision-message" aria-live="polite"></p></section>';
}

function capabilityCard(item, index) {
  var position = Number.isInteger(index) ? (index % 5) * 25 : artPosition(item.repository);
  return '<article class="capability-card"><a class="card-open" href="#capability/' + encodeURIComponent(item.repository) + '" aria-label="查看 ' + esc(displayName(item.repository)) + ' 详情"></a><div class="card-visual" style="--art-pos:' + position + '%"><span>' + esc(category(item.best_route)) + '</span></div><div class="card-content"><div class="card-top">' + chip(item.human_category || item.activation_state, primaryStatusLabel(item)) + '</div><div class="card-title"><h3>' + esc(displayName(item.repository)) + '</h3><span>' + esc(item.repository || '') + '</span></div><p>' + esc(item.human_summary || item.capability_name) + '</p><div class="card-foot"><span>' + esc(formLabel(item)) + '</span><strong>查看详情 →</strong></div></div></article>';
}

function entityName(item) { return item.name || displayName(item.repository); }
function entityRoute(item) { return item.capability_id ? '#ability/' + encodeURIComponent(item.capability_id) : item.method_id ? '#method/' + encodeURIComponent(item.method_id) : '#capability/' + encodeURIComponent(item.repository); }
function entityStatus(item) { return item.method_id ? 'ADOPTED_METHOD' : item.capability_id ? ((item.personal_states || []).indexOf('USED') >= 0 ? 'USED' : 'USABLE') : item.human_category; }
function entityCard(item, index) {
  if (item.repository) return capabilityCard(item, index);
  var source = item.method_id ? item.source_name : (item.implementations || []).map(function (entry) { return entry.source_name; }).filter(Boolean).join(' · ');
  return '<article class="capability-card"><a class="card-open" href="' + entityRoute(item) + '" aria-label="查看 ' + esc(entityName(item)) + ' 详情"></a><div class="card-visual" style="--art-pos:' + (index % 5) * 25 + '%"><span>' + esc(formLabel(item)) + '</span></div><div class="card-content"><div class="card-top">' + chip(entityStatus(item)) + '</div><div class="card-title"><h3>' + esc(entityName(item)) + '</h3><span>' + esc(source || '') + '</span></div><p>' + esc(item.description || '') + '</p><div class="card-foot"><span>' + esc(formLabel(item)) + '</span><strong>查看详情 →</strong></div></div></article>';
}

function listRow(item, status) { return '<div class="compact-row"><div class="compact-symbol">' + esc(displayName(item.repository).charAt(0).toUpperCase()) + '</div><div class="compact-copy"><strong>' + esc(displayName(item.repository)) + '</strong><span>' + esc(item.repository || '') + '</span><p>' + esc(item.summary || item.human_summary || item.detail || '') + '</p></div>' + (status ? chip(status, humanStatus(status)) : '<time>' + esc(date(item.time || item.updated_at)) + '</time>') + '</div>'; }

function opportunityPanel(result) {
  var actions = {TRIAL_RECOMMENDED:'等待准备或后台小规模试用', ACTIVATION_RECOMMENDED:'试用已完成，可考虑启用', RUNTIME_UNAVAILABLE:'等待运行环境恢复，后台至少间隔四小时重试', REVIEW_TRIAL_RESULT:'试用已开始；若执行中断，需要核查收据', NO_ACTION:'本次不采用，查看判断依据', WATCH:'继续观察', REFERENCE_ONLY:'方法参考', HUMAN_REVIEW:'需要人工评审', RECOMPARE:'证据仍未知，可重新评审后安排验证'};
  actions.METHOD_TRIAL_RECOMMENDED='建议用公开样例对比方法，不下载或运行仓库代码';
  actions.NOT_AUTO_PREPARABLE='超出通用准备范围，需要具体适配';
  actions.PREPARATION_UNAVAILABLE='来源或准备暂时不可用，后台稍后重试';
  actions.AVAILABLE='试用已通过，已可使用';
  var rows = (result.items || []).map(function (item) {
    var delta = item.personal_delta || {}; var source = item.source || {};
    var renewal = item.renewal || {}; var trial = item.trial_observation || {};
    var renewalCopy = renewal.incumbent ? '<p><strong>与当前方案比较：</strong>' + esc(renewal.incumbent.name) + '；' + esc(renewal.change) + '</p>' : '';
    var decisions = {KEEP_CURRENT:'保留当前方案', COEXIST:'建议并存', REPLACE:'建议替换', UPGRADE:'建议升级', RETIRE_RECOMMENDED:'建议停用并保留回滚', WATCH:'继续观察', NO_ACTION:'无需行动', TRIAL_CHALLENGER:'建议比较试用'};
    var trialCopy = trial.comparison ? '<p><strong>' + (trial.automatic_trial ? '后台试用判断：' : '试用判断：') + '</strong>' + esc(decisions[trial.comparison.decision] || '待判断') + '。' + (trial.status === 'TRIAL_FAILED' ? '试用未完成，收益仍待验证。' : esc(trial.comparison.net_value)) + '</p>' : '';
    return '<article class="history-row opportunity-row"><div><a href="' + esc(source.url) + '" target="_blank" rel="noreferrer"><strong>' + esc(source.name) + '</strong></a><p>' + esc(item.what_is_new) + '</p><p><strong>对我的增量：</strong>' + esc(delta.expected_improvement) + '</p>' + renewalCopy + trialCopy + flowInsight(item) + '<details><summary>' + esc(actions[item.next_action] || '待判断') + (item.next_action === 'AVAILABLE' ? ' · 已采用' : ' · 尚未采用') + '</summary><dl class="clean-list"><div><dt>已有能力与重叠</dt><dd>' + esc(delta.baseline) + '；' + esc(delta.overlap) + '</dd></div><div><dt>为什么值得关注</dt><dd>' + esc(item.why_people_care) + '</dd></div><div><dt>能改善什么</dt><dd>' + esc(item.what_it_enables) + '</dd></div><div><dt>试用成本</dt><dd>' + esc(item.try_cost) + '</dd></div><div><dt>风险与范围</dt><dd>' + esc(item.risk.permissions) + '；' + esc(item.risk.containment) + '</dd></div><div><dt>试用建议</dt><dd>' + esc(item.trial_plan) + '</dd></div><div><dt>仍待验证</dt><dd>' + esc(delta.uncertainties) + '</dd></div></dl></details></div></article>';
  }).join('');
  return rows ? '<section class="surface history-panel"><div class="section-head"><div><h2>值得尝试的新机会</h2><p>与当前能力比较后的最多三项机会，不要求先有缺口；潜在收益仍需真实试用验证。</p></div></div><div class="history-list">' + rows + '</div></section>' : '';
}

function renderHome() {
  var s = state.summary || {counts:{},recent_discoveries:[],my_capabilities_cards:[],method_cards:[],health:{}};
  var c = s.counts || {}; var h = s.health || {}; var issueCount = (h.issues || []).length;
  var discovery = (s.recent_discoveries || [])[0] || {};
  var discoverySummary = chineseFirst(discovery.summary, '这是 Radar 最新捕捉到的高相关项目，已经进入技术丞相的判断范围。打开动态可查看来源与处理记录。');
  var cards = (s.my_capabilities_cards || []).concat(s.method_cards || []).slice(0,5);
  var featured = cards.map(function (x, index) { return '<a class="gallery-card" href="' + entityRoute(x) + '"><span class="gallery-art" style="--art-pos:' + (index * 25) + '%"></span><span class="gallery-copy"><strong>' + esc(entityName(x)) + '</strong><small>' + esc(formLabel(x)) + '</small></span></a>'; }).join('');
  var stale = (s.stale_reviews || []).slice(0,3);
  var stalePanel = stale.length ? '<section class="surface history-panel"><div class="section-head"><div><h2>需要复审 ' + (s.stale_reviews || []).length + '</h2><p>上游出现可能影响旧判断的变化</p></div></div><div class="history-list">' + stale.map(function (x) { return '<div class="history-row"><span class="timeline-dot warn"></span><div><a href="#capability/' + encodeURIComponent(x.source_name) + '"><strong>' + esc(displayName(x.source_name)) + '</strong></a><p>' + esc(x.trigger_reason || '上游变化待复核') + '</p></div></div>'; }).join('') + '</div></section>' : '';
  var healthCopy = issueCount ? issueCount + ' 项运行提醒' : '后台运行正常';
  var metrics = [['用户能力',c.user_capabilities],['运行底座',c.infrastructure_capabilities],['已采用方法',c.adopted_methods],['待你选择',h.feedback_waiting]].map(function (metric) { return '<div><strong>' + (metric[1] == null ? '—' : metric[1]) + '</strong><span>' + metric[0] + '</span></div>'; }).join('');
  app.innerHTML = '<section class="home-stage deskmat-stage"><div class="home-status ' + (issueCount ? 'warn' : 'ok') + '"><span class="pulse-dot"></span><span>' + esc(healthCopy) + '</span><time>' + esc(date(new Date().toISOString())) + '</time></div><section class="home-focus intelligence-veil"><span class="kicker">今日重点情报</span><p class="focus-repo">' + esc(discovery.repository || 'TECHCHANCELLOR') + '</p><h1>' + esc(discovery.repository ? displayName(discovery.repository) : '让值得关注的技术浮出水面') + '</h1><p class="focus-summary">' + esc(discovery.repository ? discoverySummary : 'Radar 下一次完成扫描后，这里只会保留最值得你关注的一项发现。') + '</p><div class="home-metrics">' + metrics + '</div><div class="focus-actions"><a class="primary-button" href="#activity">查看判断 <span>→</span></a><span>已评审项目总数 ' + (c.reviewed_projects || 0) + '</span></div></section><section class="capability-gallery glass-panel"><div class="gallery-head"><div><span class="section-label">能力与方法</span><h2>现在真正可复用的资产</h2></div><a class="text-button" href="#capabilities" aria-label="浏览能力库">浏览全部 →</a></div><div class="gallery-grid">' + (featured || quietState('还没有可复用能力','通过验证或明确采用后，项目才会出现在这里。')) + '</div></section>' + opportunityPanel(s.opportunities || {}) + stalePanel + '</section>';
}

var LIBRARY_SECTIONS = {
  mine: {label:'我的能力', categories:['USED','USABLE'], empty:'还没有可直接使用的能力', detail:'只有通过验证并可调用或已经真实使用的能力会出现在这里。'},
  infrastructure: {label:'运行底座',categories:[],empty:'暂无已验证底座',detail:'隔离、依赖构建和网络控制保障能力执行，单独统计，不计作用户能力增益。'},
  methods: {label:'方法库', categories:['ADOPTED_METHOD'], empty:'还没有已采用的方法', detail:'只有已经提炼并进入当前工作方式的方法会出现在这里。'},
  pending: {label:'待处理', categories:['WAITING_VALIDATION','VALIDATING','HUMAN_DECISION'], empty:'当前没有待处理项目', detail:'可直接反馈的项目、需复核的权限和实际排队的验证分开列出。'},
  suggestions: {label:'评估建议', categories:['EVALUATION_SUGGESTED'], empty:'暂无评估建议', detail:'这些建议还没有排入验证队列。点开卡片可查看适用条件和试用计划。'},
  archive: {label:'观察与归档', categories:['WATCHLIST','NOT_ADOPTED','VALIDATION_FAILED','ARCHIVED'], empty:'当前没有观察或归档记录', detail:'有明确条件的观察与历史记录分开展示；没有后续计划的参考不占用观察清单。'}
};

function renderCapabilities() {
  var routes = {}; state.capabilities.forEach(function (item) { routes[item.best_route] = true; });
  var tabs = Object.keys(LIBRARY_SECTIONS).map(function (key) { var section = LIBRARY_SECTIONS[key]; var count = libraryItems(key).length; return '<button class="library-tab' + (state.librarySection === key ? ' active' : '') + '" data-library-section="' + key + '"><span>' + section.label + '</span><strong>' + count + '</strong></button>'; }).join('');
  app.innerHTML = viewHeader('能力资产','能力库','区分真正可用的能力、已经采用的方法，以及仍在评估或仅供观察的项目。','<div class="page-count"><strong>' + ((state.summary && state.summary.counts || {}).reviewed_projects || 0) + '</strong><span>已评审项目总数</span></div>') + '<div class="library-tabs" role="tablist" aria-label="能力库分区">' + tabs + '</div><div class="library-toolbar"><label class="search-field"><span>⌕</span><input id="cap-search" placeholder="搜索名称、用途或仓库" aria-label="搜索能力库"></label><select id="cap-route" aria-label="按类别筛选"><option value="">全部类别</option>' + Object.keys(routes).map(function (route) { return '<option value="' + esc(route) + '">' + esc(category(route)) + '</option>'; }).join('') + '</select><span id="filter-count" class="filter-count"></span></div><div id="library-section-copy" class="library-section-copy"></div><div id="cap-list" class="capability-grid"></div>';
  document.querySelector('#cap-search').addEventListener('input', filterCapabilities);
  document.querySelector('#cap-route').addEventListener('change', filterCapabilities);
  document.querySelectorAll('[data-library-section]').forEach(function (button) { button.addEventListener('click', function () { state.librarySection = button.dataset.librarySection; renderCapabilities(); }); });
  filterCapabilities();
}

function libraryItems(key) { if (key === 'infrastructure') return state.summary && state.summary.infrastructure_entities || []; if (key === 'mine') return state.summary && state.summary.capability_entities || []; if (key === 'methods') return state.summary && state.summary.method_entities || []; var section = LIBRARY_SECTIONS[key] || LIBRARY_SECTIONS.mine; return state.capabilities.filter(function (item) { return section.categories.indexOf(item.human_category) >= 0; }); }
function reviewRow(item) {
  var label = item.decision_kind === 'FEEDBACK' ? '查看并选择' :
              item.decision_kind === 'PERMISSION_REVIEW' ? '查看限制' : '查看详情';
  var name = displayName(item.repository);
  var summary = item.opportunity && item.opportunity.what_is_new || item.human_summary || item.capability_name;
  return '<article class="review-row"><a class="card-open" href="#capability/' + encodeURIComponent(item.repository) +
    '" aria-label="' + esc(label + ' · ' + item.repository) + '"></a><div class="review-source"><h3>' +
    esc(name) + '</h3><span>' + esc(item.repository) + '</span></div><div class="review-copy"><p>' +
    esc(summary || '') + '</p><strong>' + esc(reviewReason(item) || '') +
    '</strong></div><span class="review-open">' + esc(label) + ' →</span></article>';
}

function groupedCards(items, group) {
  var groups = new Map();
  items.forEach(function (item) {
    var title = group(item);
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title).push(item);
  });
  return Array.from(groups, function (entry) {
    return '<h2 class="collection-divider">' + esc(entry[0]) + ' · ' + entry[1].length + '</h2>' +
      '<div class="review-list">' + entry[1].map(reviewRow).join('') + '</div>';
  }).join('');
}

function filterCapabilities() { var q = document.querySelector('#cap-search').value.toLowerCase(); var route = document.querySelector('#cap-route').value; var section = LIBRARY_SECTIONS[state.librarySection] || LIBRARY_SECTIONS.mine; var list = libraryItems(state.librarySection).filter(function (item) { return (!q || (entityName(item) + ' ' + JSON.stringify(item)).toLowerCase().indexOf(q) >= 0) && (!route || item.best_route === route || item.domain === route); }); document.querySelector('#filter-count').textContent = list.length + ' 项'; document.querySelector('#library-section-copy').innerHTML = '<strong>' + esc(section.label) + '</strong><span>' + esc(section.detail) + '</span>';
  if (state.librarySection === 'pending' && list.length) {
    var titles = {FEEDBACK:'待你选择', SPECIFIC_REQUIREMENT:'需补充条件', PERMISSION_REVIEW:'需复核权限'};
    var priority = {FEEDBACK:1, SPECIFIC_REQUIREMENT:2, PERMISSION_REVIEW:3};
    list.sort(function (a,b) { return (priority[a.decision_kind] || 4) - (priority[b.decision_kind] || 4); });
    document.querySelector('#cap-list').innerHTML = groupedCards(list, function (item) {
      return titles[item.decision_kind] || '已排队或验证中';
    });
  } else if (state.librarySection === 'suggestions' && list.length) {
    document.querySelector('#cap-list').innerHTML = groupedCards(list, primaryStatusLabel);
  } else if (state.librarySection === 'archive' && list.length) {
    var watched = list.filter(function (item) { return item.human_category === 'WATCHLIST'; });
    var history = list.filter(function (item) { return item.human_category !== 'WATCHLIST'; });
    document.querySelector('#cap-list').innerHTML = '<h2 class="collection-divider">有条件观察 · ' + watched.length + '</h2>' + watched.map(entityCard).join('') + '<h2 class="collection-divider">可重新考虑 · ' + history.filter(function(x){return x.reconsiderable;}).length + '</h2>' + history.filter(function(x){return x.reconsiderable;}).map(entityCard).join('') + '<h2 class="collection-divider">失败、拒绝与其他历史 · ' + history.filter(function(x){return !x.reconsiderable;}).length + '</h2>' + history.filter(function(x){return !x.reconsiderable;}).map(entityCard).join('');
  } else { document.querySelector('#cap-list').innerHTML = list.length ? list.map(entityCard).join('') : quietState(section.empty,section.detail); } }

function sourceInsight(item) {
  var mappings = item.capability_mappings || []; var freshness = item.source_freshness || {};
  var review = item.latest_delta_review || {};
  var linked = mappings.map(function (entry) { var owned = (state.summary && state.summary.capability_entities || []).some(function (x) { return x.capability_id === entry.capability_id; }); return '<li>' + (owned ? '<a href="#ability/' + encodeURIComponent(entry.capability_id) + '">' + esc(entry.name) + '</a>' : esc(entry.name)) + '<span> · ' + esc(entry.implementation_name) + '</span></li>'; }).join('');
  var reviewState = freshness.last_check_status === 'CHECK_FAILED' ? '最近尝试失败，等待退避后重试；已有版本证据保留' : freshness.review_freshness === 'STALE' ? '上游已变化，等待重新判断' : freshness.review_freshness === 'CURRENT' ? '已对当前版本完成复审' : freshness.last_upstream_check ? '已建立监测基线，旧评审版本未核对' : '尚未检查上游';
  return '<section class="surface history-panel"><div class="section-head"><div><h2>来源与版本</h2><p>上游变化不会自动改动本地能力</p></div></div><dl class="clean-list"><div><dt>对应能力</dt><dd><ul>' + (linked || '<li>暂无结构化映射</li>') + '</ul></dd></div><div><dt>当前发布</dt><dd>' + esc(freshness.current_release_tag || '无发布记录') + '</dd></div><div><dt>评审时发布</dt><dd>' + esc(freshness.reviewed_release_tag || '待核对') + '</dd></div><div><dt>最近成功检查</dt><dd>' + esc(date(freshness.last_upstream_check)) + '</dd></div><div><dt>最近尝试</dt><dd>' + esc(date(freshness.last_upstream_attempt)) + '</dd></div><div><dt>最近变化</dt><dd>' + esc(date(freshness.last_upstream_change)) + '</dd></div><div><dt>评审状态</dt><dd>' + esc(reviewState) + '</dd></div>' + (review.review_outcome ? '<div><dt>最新复审</dt><dd>' + esc(DELTA_LABELS[review.review_outcome] || review.review_outcome) + '</dd></div>' : '') + '</dl></section>';
}

var READINESS_LABELS = {READY_WITH_EXISTING_ADAPTER:'现有适配器可继续',NEEDS_SAFE_ADAPTER:'需要安全适配器',REQUIRES_OS_SANDBOX:'需要系统级隔离',HUMAN_GATE:'需要人工决定',NO_MEANINGFUL_DELTA:'暂无明确增益',WAITING_UPSTREAM_CHANGE:'等待上游变化',NOT_WORTH_ACTIVATING:'当前不值得激活',NEEDS_DEPENDENCY_BUILD:'需要依赖构建与来源审查',NEEDS_RUNTIME_NETWORK:'需要受控运行时联网',NEEDS_CREDENTIAL_CHANNEL:'需要凭据通道审查',NEEDS_SERVICE_LIFECYCLE:'需要服务生命周期控制',NEEDS_SENSITIVE_HOST_ACCESS:'需要敏感主机访问授权',NEEDS_TASK_ADAPTER_AND_EVALUATION:'需要任务适配与价值评估'};
function flowInsight(item) {
  var watch = item.watch_condition; var plan = item.validation_plan;
  var history = ['ARCHIVED','NOT_ADOPTED','VALIDATION_FAILED'].indexOf(item.human_category) >= 0 ? item.history_reason : null;
  if (!watch && !plan && !history) return '';
  var reasons = {NO_CURRENT_TASK:'当时没有当前任务',LOCAL_BENEFIT_UNKNOWN:'本地收益尚未实测',COMPATIBILITY_UNKNOWN:'兼容性尚未确认',NEEDS_REPRESENTATIVE_TRIAL:'仍需代表性验证',NO_REAL_DELTA:'评审或试验未见足够增益',FAILED_REAL_TRIAL:'真实试验出现负增益',DUPLICATE_SUPERSEDED:'来源重复或已迁移'};
  return '<section class="detail-section"><h2>下一步与条件</h2>' +
    (history ? '<p><strong>保留依据：</strong>' + esc(reasons[history.reason] || history.reason) + '</p><p>' + esc(history.basis) + '</p><p>' + (item.reconsiderable ? '仍可依据具体增量与窄验证计划重新评审；尚未证明没有价值。' : esc(item.next_step || '保留原结果，只有新证据才重新处理。')) + '</p>' : '') +
    (plan ? '<p>' + esc(plan.scope || '') + '</p><p>' + esc(plan.result || plan.execution_condition || '') + '</p><p>' + esc(plan.user_action || plan.next_step || item.next_step || '') + '</p>' : '') +
    (watch ? '<p><strong>正在等：</strong>' + esc(watch.missing_evidence) + '</p><p><strong>重新处理条件：</strong>' + esc(watch.reassessment_trigger) + '</p><p><strong>复查期限：</strong>' + esc(date(watch.review_after)) + '；期限内没有新证据则归档。</p>' : '') + '</section>';
}
function operationInsight(item) {
  var readiness = item.activation_readiness || {}; var usage = item.capability_usage || {};
  var risk = item.risk_policy || {};
  if (!readiness.category && !usage.consumer && risk.risk_tier == null) return '';
  var health = usage.health || {}; var result = usage.last_material_summary || {};
  var useText = item.real_use_at && !usage.consumer ? (item.real_use_outcome === 'USED_SUCCESSFULLY' ? '已成功完成真实任务；结果与回执已记录' : item.real_use_outcome) : usage.last_material_use_at ? '新增 ' + (result.new_count || 0) + ' 个候选，初步语义筛选 ' + (result.semantic_reviewed_count || 0) + ' 个；不代表最终采用' : '尚无有效生产使用';
  return '<section class="surface history-panel"><div class="section-head"><div><h2>调用与阻断</h2></div></div><dl class="clean-list">' +
    '<div><dt>激活准备度</dt><dd>' + esc(READINESS_LABELS[readiness.category] || readiness.category || (item.activation_state === 'USED' ? '已实际使用' : '尚未审计')) + '</dd></div>' +
    (readiness.blocker ? '<div><dt>当前阻断</dt><dd>' + esc(readiness.blocker) + '</dd></div>' : '') +
    (risk.risk_tier == null ? '' : '<div><dt>风险分层</dt><dd>T' + esc(risk.risk_tier) + '</dd></div><div><dt>执行配置</dt><dd>' + esc(risk.execution_profile) + '</dd></div><div><dt>评估依据</dt><dd>' + esc(risk.assessment_basis) + '</dd></div><div><dt>需要的控制</dt><dd>' + esc((risk.required_controls || []).join(' · ')) + '</dd></div><div><dt>缺少的风险控制</dt><dd>' + esc((risk.missing_controls || []).join(' · ') || '无') + '</dd></div><div><dt>人工批准</dt><dd>' + (risk.human_approval_required ? '需要' : '不需要额外授权') + '</dd></div>') +
    '<div><dt>使用方</dt><dd>' + esc(usage.consumer === 'RADAR_DISCOVERY' ? 'Radar 发现流程' : usage.consumer || item.real_use_project || '尚无') + '</dd></div>' +
    '<div><dt>最近真实使用</dt><dd>' + esc(usage.last_material_use_at ? date(usage.last_material_use_at) : item.real_use_at ? date(item.real_use_at) : '尚无') + '</dd></div>' +
    '<div><dt>使用结果</dt><dd>' + esc(useText) + '</dd></div>' +
    '<div><dt>调用健康</dt><dd>' + esc(health.consecutive_failures ? '连续失败 ' + health.consecutive_failures + ' 次' : usage.consumer ? '正常' : item.real_use_at ? '已记录单次使用，尚无持续监测' : '尚无调用') + '</dd></div></dl></section>';
}

function candidatePipelineInsight(item) {
  var pipeline = item.candidate_pipeline;
  if (!pipeline) return '';
  var sources = (pipeline.source_provenance || []).map(function (source) {
    return source.source_type === 'CAPABILITY' ? 'Skill 生态发现 · ' + (source.implementation_id || source.source_id) : 'GitHub Radar';
  }).filter(function (value, index, values) { return values.indexOf(value) === index; }).join('；');
  return '<section class="surface history-panel"><div class="section-head"><h2>候选处理进度</h2></div><dl class="clean-list">' +
    '<div><dt>来源</dt><dd>' + esc(sources || '历史来源待核对') + '</dd></div>' +
    '<div><dt>当前阶段</dt><dd>' + esc(pipeline.stage_label) + '</dd></div>' +
    '<div><dt>初步语义筛选</dt><dd>已完成，只作为证据与排序参考</dd></div>' +
    '<div><dt>最终 Chancellor 决定</dt><dd>' + esc(pipeline.final_decision ? humanStatus(pipeline.final_decision) : '尚未作出') + '</dd></div></dl></section>';
}

function renderEntityDetail(item) {
  var isMethod = !!item.method_id; var title = entityName(item); var entries = item.implementations || [];
  var sourceLinks = isMethod ? (item.source_name ? '<li><a href="#capability/' + encodeURIComponent(item.source_name) + '">' + esc(displayName(item.source_name)) + '</a></li>' : '') : entries.map(function (entry) { return '<li><a href="#capability/' + encodeURIComponent(entry.source_name) + '">' + esc(entry.name) + '</a><span> · ' + esc(entry.source_name) + '</span></li>'; }).join('');
  state.detailId = item.capability_id || item.method_id;
  document.querySelector('#current-view-label').textContent = isMethod ? '方法详情' : '能力详情';
  app.innerHTML = '<div class="breadcrumb"><a href="#capabilities">能力库</a><span>›</span><strong>' + esc(title) + '</strong></div><section class="detail-hero"><div class="detail-identity"><span class="detail-monogram">' + esc(title.charAt(0)) + '</span><div><span class="kicker">' + esc(isMethod ? '已采用方法' : '我的能力') + '</span><h1>' + esc(title) + '</h1><p>' + esc(item.domain || item.source_name || '') + '</p></div></div><div class="detail-status">' + chip(entityStatus(item)) + '</div></section><div class="detail-layout"><div class="detail-main"><section class="detail-section"><span class="section-label">这是什么</span><h2>' + esc(title) + '</h2><p class="detail-copy">' + esc(item.description || '') + '</p></section><section class="detail-section"><span class="section-label">' + esc(isMethod ? '来源项目' : '可用实现与来源') + '</span><ul class="clean-list">' + (sourceLinks || '<li>暂无来源记录</li>') + '</ul></section></div><aside class="detail-aside"><section class="aside-card"><span class="section-label">当前状态</span><h3>' + esc(humanStatus(entityStatus(item))) + '</h3><dl><div><dt>条目类型</dt><dd>' + esc(formLabel(item)) + '</dd></div>' + (isMethod ? '<div><dt>采用依据</dt><dd>已记录方法机制和实际使用证据</dd></div>' : '<div><dt>个人状态</dt><dd>' + esc((item.personal_states || []).map(humanStatus).join('、')) + '</dd></div>') + '</dl></section></aside></div>';
  if (isMethod) app.insertAdjacentHTML('beforeend', '<section class="detail-section"><h2>怎么使用</h2><p>' + esc(item.how_to_use || '') + '</p><p>一次已记录的真实工作流使用；不安装整个来源框架，不适用时停止复用。</p></section>');
  if (!isMethod && entries.length) {
    var source = state.capabilities.find(function (card) { return card.repository === entries[0].source_name; });
    if (source) app.insertAdjacentHTML('beforeend', operationInsight(source));
  }
  if (!isMethod && (item.operational_scopes || []).length) {
    document.querySelector('.detail-main').insertAdjacentHTML('beforeend', item.operational_scopes.map(function (scope) {
      return '<section class="detail-section"><h2>什么时候调用</h2><p>' + esc(scope.when_to_use) + '</p><h3>已验证范围</h3><p>' + esc(scope.verified_scope) + '</p><h3>尚未验证</h3>' + bulletList(scope.untested_paths, '没有额外范围声明。') + '<p>这是可选的有限范围能力；功能验证和生成输出都不计为实际使用。</p></section>';
    }).join(''));
  }
  restartViewEntrance();
}

function renderCapabilityDetail(item) {
  var ask = (item.how_to_ask_codex || [])[0] || '直接描述你的目标，Codex 会判断是否适合使用这项能力。';
  var events = state.activity.filter(function (event) { return event.repository === item.repository; }).slice(0,6);
  var eventHtml = events.map(function (event) { return '<div class="history-row"><span class="timeline-dot ' + statusClass(event.machine_status) + '"></span><div><strong>' + esc(event.title) + '</strong><p>' + esc(event.detail) + '</p><time>' + esc(date(event.time)) + '</time></div></div>'; }).join('');
  state.detailId = item.repository;
  document.querySelector('#current-view-label').textContent = '能力详情';
  app.innerHTML = '<div class="breadcrumb"><a href="#capabilities">能力库</a><span>›</span><strong>' + esc(displayName(item.repository)) + '</strong></div><section class="detail-hero"><div class="detail-identity"><span class="detail-monogram">' + esc(displayName(item.repository).charAt(0).toUpperCase()) + '</span><div><span class="kicker">' + esc(category(item.best_route)) + '</span><h1>' + esc(displayName(item.repository)) + '</h1><p>' + esc(item.repository) + '</p></div></div><div class="detail-status">' + chip(item.human_category || item.activation_state, primaryStatusLabel(item)) + '<span>更新于 ' + esc(date(item.updated_at)) + '</span></div></section><div class="detail-layout"><div class="detail-main"><section class="detail-section"><span class="section-label">这是什么</span><h2>' + esc(item.human_summary || item.capability_name) + '</h2><p class="detail-copy">' + esc(item.problem_solved || '') + '</p></section><section class="detail-section"><span class="section-label">为什么在这里</span><p class="detail-copy">' + esc(collectionReason(item)) + '</p><div class="next-step"><strong>下一步</strong><span>' + esc(item.next_step || '等待新的证据。') + '</span></div></section>' + decisionPanel(item) + '<section class="detail-section"><span class="section-label">什么时候该用</span>' + bulletList(item.when_to_use, '当前没有额外的适用场景说明。') + '</section><section class="codex-callout"><div><span class="section-label">' + (item.human_category === 'USED' || item.human_category === 'USABLE' || item.human_category === 'ADOPTED_METHOD' ? '让 Codex 使用' : '与 Codex 讨论') + '</span><p>' + esc(ask) + '</p></div><button class="copy-button" data-copy="' + esc(ask) + '">复制调用语句</button></section><section class="detail-section"><span class="section-label">限制与边界</span>' + bulletList(item.main_limitations, '当前没有额外限制说明。') + '</section></div><aside class="detail-aside"><section class="aside-card"><span class="section-label">当前状态</span><h3>' + esc(primaryStatusLabel(item)) + '</h3><dl><div><dt>条目类型</dt><dd>' + esc(formLabel(item)) + '</dd></div><div><dt>已经安装</dt><dd>' + (item.installed ? '是' : '否') + '</dd></div><div><dt>当前可运行</dt><dd>' + (item.runnable ? '是' : '否') + '</dd></div><div><dt>证据成熟度</dt><dd>' + esc(humanStatus(item.evidence_maturity)) + '</dd></div></dl></section><section class="aside-card"><span class="section-label">来源</span><a class="source-link" href="' + esc(item.url || '#') + '" target="_blank" rel="noreferrer"><strong>GitHub 仓库</strong><span>' + esc(item.repository) + '</span><b>↗</b></a></section></aside></div><section class="surface history-panel"><div class="section-head"><div><h2>过去发生了什么</h2><p>与这项能力相关的本地判断记录</p></div></div><div class="history-list">' + (eventHtml || quietState('暂无单独动态','当前状态来自能力库记录；后续判断会按时间排列在这里。')) + '</div></section><details class="technical-details"><summary>查看技术字段</summary><dl><div><dt>human_category</dt><dd>' + esc(item.human_category) + '</dd></div><div><dt>activation_state</dt><dd>' + esc(item.activation_state) + '</dd></div><div><dt>activation_tier</dt><dd>' + esc(item.activation_tier) + '</dd></div><div><dt>semantic_action</dt><dd>' + esc(item.semantic_action) + '</dd></div></dl></details>';
  app.insertAdjacentHTML('beforeend', flowInsight(item) + sourceInsight(item));
  app.insertAdjacentHTML('beforeend', candidatePipelineInsight(item) + operationInsight(item));
  restartViewEntrance();
}

function renderActivity() {
  var rows = state.activity.map(function (item) { return '<article class="activity-row"><div class="activity-track"><span class="timeline-dot ' + statusClass(item.machine_status) + '"></span></div><div class="activity-body"><div class="activity-title"><strong>' + esc(item.title) + '</strong>' + (item.repository ? '<a href="#capability/' + encodeURIComponent(item.repository) + '">' + esc(displayName(item.repository)) + '</a>' : '') + '</div><p>' + esc(item.detail) + '</p><details><summary>内部记录</summary><span class="machine">' + esc(item.machine_status || '') + '</span></details></div><div class="activity-meta">' + chip(item.machine_status,item.status || humanStatus(item.machine_status)) + '<time>' + esc(date(item.time)) + '</time></div></article>'; }).join('');
  app.innerHTML = viewHeader('运行记录','最近动态','Radar、Chancellor 与能力生命周期的统一时间线。','') + '<section class="surface activity-feed">' + (rows || quietState('当前没有动态','下一次扫描或判断完成后，记录会出现在这里。')) + '</section>';
}

function renderSystem() {
  var h = state.summary && state.summary.health || {}; var issues = h.issues || []; var scan = h.latest_scan_run || {}; var stage = h.latest_stage_b_run || {};
  var upstream = h.latest_upstream_run || {};
  var tasks = (h.tasks || []).map(function (task) { return '<div class="runtime-row"><span class="runtime-icon">⌁</span><div><strong>计划任务</strong><p>' + esc(task.name) + '</p><p>' + esc(taskValidationDetail(task)) + '</p></div><span class="runtime-result">' + esc(taskResultLabel(task.last_result, task.status, task.natural_validation)) + '</span></div>'; }).join('');
  var issueRows = issues.map(function (issue) { return '<div class="issue-row"><span>!</span><div><strong>' + esc(issueLabel(issue)) + '</strong><p>' + esc(issueDetail(issue)) + '</p></div><details><summary>技术字段</summary><span class="machine">' + esc(issue) + '</span></details></div>'; }).join('');
  app.innerHTML = viewHeader('本地运行','系统状态','查看后台是否按预期工作，以及是否有需要关注的事项。',chip(state.summary && state.summary.status || '正常')) + '<div class="system-grid"><section class="surface runtime-panel"><div class="section-head"><div><h2>后台组件</h2><p>最近一次运行情况</p></div></div><div class="runtime-row"><span class="runtime-icon">R</span><div><strong>Radar · 项目发现</strong><p>最近运行 ' + esc(date(scan.started_at)) + '</p></div>' + chip(scan.status || '暂无运行') + '</div><div class="runtime-row"><span class="runtime-icon">C</span><div><strong>Chancellor · 项目判断</strong><p>最近处理 ' + esc(date(stage.started_at)) + '</p></div>' + chip(stage.status || '暂无运行') + '</div>' + tasks + '</section><aside class="system-side"><div class="system-summary"><div><span>待处理材料</span><strong>' + (h.active_pending || 0) + '</strong><small>Chancellor 队列</small></div><div><span>判断记录</span><strong>' + (h.decision_history_count || 0) + '</strong><small>已经留存</small></div><div><span>涉及项目</span><strong>' + (h.unique_decision_repositories || 0) + '</strong><small>不同仓库</small></div></div><section class="surface issue-panel"><div class="section-head"><div><h2>需要注意</h2><p>按最近一次运行记录显示</p></div></div>' + (issueRows || quietState('没有需要处理的提醒','Radar、Chancellor 和计划任务都处于预期状态。')) + '</section></aside></div>';
  var monitor = '<div class="runtime-row"><span class="runtime-icon">U</span><div><strong>上游变化监测</strong><p>最近检查 ' + esc(date(upstream.started_at)) + ' · 成功检查 ' + (upstream.checked_count || 0) + ' 项 · 未恢复失败 ' + (h.unresolved_upstream_sources || []).length + ' 项 · 待复核 ' + (state.summary && state.summary.stale_reviews || []).length + ' 项</p></div>' + chip((h.unresolved_upstream_sources || []).length ? 'DEGRADED' : upstream.status || '暂无运行', (h.unresolved_upstream_sources || []).length ? '检查仍未恢复' : {NOT_DUE:'尚未到检查时间',NO_CHANGE:'已检查，无变化',CHANGE_DETECTED:'已检查，发现变化'}[upstream.status]) + '</div>';
  document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', monitor);
  var sandbox = state.summary && state.summary.secure_execution || {};
  document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">S</span><div><strong>第三方代码隔离执行</strong><p>' + (sandbox.status === 'VERIFIED_RECEIPT' ? 'Docker / WSL2 · 已留存隔离验证；执行前再次检查运行状态' : '可选组件 · 未通过验证时禁止执行第三方代码') + '</p></div>' + chip(sandbox.label || '未配置') + '</div>');
  function observation(icon, title, detail, status, label) {
    document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend',
      '<div class="runtime-row"><span class="runtime-icon">' + esc(icon) + '</span><div><strong>' +
      esc(title) + '</strong><p>' + esc(detail) + '</p></div>' + chip(status, label) + '</div>');
  }
  if (h.reviewer === 'HOST') {
    var waiting = h.host_waiting || 0, ready = h.host_ready || 0, blocked = h.host_needs_attention || 0;
    observation('H', '宿主评审', '未答复 ' + waiting + ' · 答复待校验 ' + ready + ' · 需复核 ' + blocked +
      ' · 运行 host-review --pending 查看待办', blocked ? 'DEGRADED' : waiting + ready ? 'PENDING' : 'OK',
      blocked ? '需复核' : waiting + ready ? '有待办' : '暂无待办');
  }
  var inventory = h.local_observation || {};
  if (inventory.summary) {
    observation('L', '本机技能', '已注册 ' + inventory.summary.registered + ' · 启用 ' + inventory.summary.enabled +
      ' · 待复核 ' + inventory.review_candidates + ' · ' + date(inventory.observed_at),
      inventory.status, inventory.status === 'OBSERVED' ? '已盘点' : '盘点不完整');
  }
  var release = h.official_release || {};
  if (release.observed_at) {
    var areas = (release.areas || []).map(function (a) {
      return {CONTEXT:'上下文', WINDOWS:'Windows', SKILLS:'技能'}[a] || a;
    });
    var note = release.notes_status === 'UNAVAILABLE' ? ' · 发布说明暂不可读' : areas.length ? ' · ' + areas.join('、') : '';
    observation('V', 'Codex CLI 版本', '本机 ' + (release.installed_version || '未知') + ' · 稳定版 ' +
      (release.published_version || '未知') + note, release.comparison || release.status,
      {REVIEW_AVAILABLE_VERSION:'有新版可复核',CURRENT_STABLE:'版本一致',LOCAL_AHEAD_OF_STABLE:'本机较新'}[release.comparison] || '暂无法比较');
  }
  var catalog = h.official_skill_catalog || {};
  if (catalog.status && catalog.status !== 'DISABLED' && catalog.status !== 'NOT_OBSERVED') {
    var counts = catalog.counts || {};
    var catalogDetail = catalog.last_complete ?
      '官方精选 ' + catalog.catalog_count + ' · 入口一致 ' + (counts.ENTRY_EXACT_MATCH || 0) +
      ' · 托管同名 ' + (counts.MANAGED_NAME_MATCH_NO_DIRECT_UPDATE || 0) +
      ' · 本机 HOME 未注册 ' + (catalog.local_registry_known ? (counts.NOT_IN_HOME_REGISTRY || 0) : '未知') +
      ' · 上游变化 ' + (catalog.new_or_changed || 0) + ' · ' + date(catalog.last_complete) :
      '尚未取得完整目录；不会据此安装或更新技能。';
    observation('C', '官方精选技能目录', catalogDetail, catalog.status,
      catalog.status === 'OBSERVED' ? '已对照（仅建议）' : '检查不完整（保留旧基线）');
  }
  var leads = (h.autonomous_intelligence || {}).community_metadata || {};
  if (leads.observed || leads.unavailable || leads.deferred) {
    observation('R', '社区目录线索',
      '已核对仓库 ' + leads.observed + ' · 元数据不可用 ' + leads.unavailable + ' · 预算延后 ' + leads.deferred,
      leads.unavailable || leads.deferred ? 'PARTIAL' : 'OBSERVED',
      leads.unavailable || leads.deferred ? '部分待核实' : '已核对');
  }
  var frontier = (h.autonomous_intelligence || {}).frontier_source || {};
  if (frontier.status && frontier.status !== 'DISABLED') {
    var failure = (frontier.failures || [])[0] || {};
    observation('F', 'Claude 平台发布动态', failure.code === 'FRONTIER_REGION_UNAVAILABLE' ?
      '发布方在当前地区未提供此订阅源，已停止跳转。' : failure.code === 'ValueError' ? '上次检查未通过来源校验，旧回执未区分具体原因。' : failure.code ||
      ('本轮读取 ' + (frontier.signals_seen || 0) + ' 条 · 进入评审 ' + (frontier.queued || 0) + ' 条'),
      frontier.status, failure.code ? '检查未完成' : {SUCCESS:'已检查',NOT_MODIFIED:'无变化',IDLE:'本轮无需检查'}[frontier.status]);
  }
  var probes = h.runtime_probes || {};
  if (probes.codex) {
    var codexState = probes.codex.status === 'NOT_CONFIGURED' ? 'NOT_CONFIGURED' : (probes.codex.network === 'REACHABLE' ? 'REACHABLE' : 'UNREACHABLE');
    var codexText = probes.codex.status === 'NOT_CONFIGURED' ? '可选组件 · 未配置 Codex CLI' : 'TCP 探测 ' + (probes.codex.target || '') + ' · ' + (probes.codex.via || 'DIRECT');
    document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">X</span><div><strong>Codex · 端点探测</strong><p>' + esc(codexText) + '</p></div>' + chip(codexState, {REACHABLE:'可连通',UNREACHABLE:'探测未通过',NOT_CONFIGURED:'未配置'}[codexState]) + '</div>');
  }
  if (probes.docker) {
    var dockerState = probes.docker.status || 'UNKNOWN';
    var dockerText = dockerState === 'RUNNING' ? 'Docker ' + (probes.docker.server_version || '') : dockerState === 'STOPPED' ? '已安装但守护进程未运行' : dockerState === 'NOT_INSTALLED' ? '可选组件 · 未安装' : '状态暂不可读';
    document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">D</span><div><strong>Docker · 隔离底座</strong><p>' + esc(dockerText) + '</p></div>' + chip(dockerState, {RUNNING:'运行中',STOPPED:'守护进程未运行',NOT_INSTALLED:'未安装',UNKNOWN:'未知'}[dockerState] || '未知') + '</div>');
  }
  if (h.runner_heartbeat && h.runner_heartbeat.age_seconds != null) {
    var beat = h.runner_heartbeat;
    var beatState = issues.indexOf('RUNNER_HEARTBEAT_STALE') !== -1 ? 'STALE' : beat.age_seconds >= 900 ? 'IDLE' : 'OK';
    document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">H</span><div><strong>后台心跳</strong><p>最近阶段 ' + esc(beat.stage || 'UNKNOWN') + ' · ' + beat.age_seconds + ' 秒前</p></div>' + chip(beatState, {OK:'最近有活动',STALE:'心跳过期',IDLE:'当前空闲'}[beatState]) + '</div>');
  }
  var profiles = state.summary && state.summary.execution_profiles || {};
  [['B','依赖构建',profiles.dependency_build],['N','受控公共联网',profiles.controlled_network]].forEach(function (row) {
    document.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">' + row[0] + '</span><div><strong>' + row[1] + '</strong><p>' + esc(profiles.verified_at ? date(profiles.verified_at) : '尚无有效本机验证') + '</p></div>' + chip(row[2], {AVAILABLE:'已有验证记录',NOT_CONFIGURED:'未配置',DEGRADED:'验证需更新'}[row[2]] || '未配置') + '</div>');
  });
}

function renderDocuments() {
  var rows = state.documents.map(function (item) { return '<a class="document-row" href="#document/' + encodeURIComponent(item.path) + '"><span class="document-glyph">§</span><span class="document-copy"><strong>' + esc(item.title) + '</strong><small>' + esc(item.path) + '</small></span>' + tag(item.category || '项目文档') + '<time>' + esc(date(item.modified)) + '</time><b>→</b></a>'; }).join('');
  app.innerHTML = viewHeader('项目资料','文档','在本地阅读设计记录、运行报告与项目说明。','<div class="page-count"><strong>' + state.documents.length + '</strong><span>份文档</span></div>') + '<section class="surface document-library">' + (rows || quietState('还没有可阅读文档','项目文档进入允许目录后会自动出现在这里。')) + '</section>';
}

function openDocument(path) { getJSON('/api/document?path=' + encodeURIComponent(path)).then(function (doc) { document.querySelector('#current-view-label').textContent = '文档阅读'; app.innerHTML = '<div class="reader-bar"><a class="text-button" href="#documents">← 返回文档</a><span>' + esc(path) + '</span></div><article class="markdown-reader"><header><span class="kicker">本地文档</span><h1>' + esc(path.split('/').pop()) + '</h1><p>' + esc(path) + '</p></header><div class="markdown">' + doc.html + '</div></article>'; restartViewEntrance(); }); }
function submitFeedback(repository, label, button) {
  var panel = button.closest('.decision-panel'); var message = panel.querySelector('.decision-message');
  panel.querySelectorAll('[data-feedback-label]').forEach(function (item) { item.disabled = true; });
  message.className = 'decision-message'; message.textContent = '正在记录你的选择…';
  postJSON('/api/feedback', {repository:repository,label:label,note:'Recorded from the local TechChancellor Control Center.'}).then(function () {
    return Promise.all([getJSON('/api/summary'), getJSON('/api/capabilities')]);
  }).then(function (values) {
    state.summary = values[0]; state.capabilities = values[1].items || []; updateHealth();
    var updated = state.capabilities.find(function (item) { return item.repository === repository; });
    if (updated) renderCapabilityDetail(updated);
  }).catch(function (error) {
    panel.querySelectorAll('[data-feedback-label]').forEach(function (item) { item.disabled = false; });
    message.className = 'decision-message error'; message.textContent = '记录失败：' + error.message;
  });
}

function setView(view) { state.view = view; state.detailId = null; document.querySelectorAll('.nav-item').forEach(function (item) { item.classList.toggle('active', item.dataset.view === view); }); document.querySelector('#current-view-label').textContent = VIEW_LABELS[view] || '总览'; render(); window.scrollTo(0,0); }
function routeFromHash() {
  var route = window.location.hash.replace(/^#/, '');
  if (route.indexOf('ability/') === 0 || route.indexOf('method/') === 0) {
    var isMethod = route.indexOf('method/') === 0;
    var id = decodeURIComponent(route.slice(isMethod ? 'method/'.length : 'ability/'.length));
    var items = state.summary && state.summary[isMethod ? 'method_entities' : 'capability_entities'] || []; if (!isMethod) items = items.concat(state.summary && state.summary.infrastructure_entities || []);
    var entity = items.find(function (candidate) { return candidate[isMethod ? 'method_id' : 'capability_id'] === id; });
    if (entity) { state.view = 'capabilities'; document.body.dataset.currentView = state.view; document.querySelectorAll('.nav-item').forEach(function (nav) { nav.classList.toggle('active', nav.dataset.view === state.view); }); renderEntityDetail(entity); window.scrollTo(0,0); return true; }
  }
  if (route.indexOf('capability/') === 0) {
    var repository = decodeURIComponent(route.slice('capability/'.length));
    var item = state.capabilities.find(function (candidate) { return candidate.repository === repository; });
    if (item) { state.view = 'capabilities'; document.body.dataset.currentView = state.view; document.querySelectorAll('.nav-item').forEach(function (nav) { nav.classList.toggle('active', nav.dataset.view === state.view); }); renderCapabilityDetail(item); window.scrollTo(0,0); return true; }
  }
  if (route.indexOf('document/') === 0) {
    state.view = 'documents'; document.body.dataset.currentView = state.view; document.querySelectorAll('.nav-item').forEach(function (nav) { nav.classList.toggle('active', nav.dataset.view === state.view); }); openDocument(decodeURIComponent(route.slice('document/'.length))); window.scrollTo(0,0); return true;
  }
  if (VIEW_LABELS[route]) { setView(route); return true; }
  return false;
}
function restartViewEntrance() { app.classList.remove('view-enter'); void app.offsetWidth; app.classList.add('view-enter'); }
function render() { document.body.dataset.currentView = state.view; if (state.view === 'home') renderHome(); if (state.view === 'capabilities') renderCapabilities(); if (state.view === 'activity') renderActivity(); if (state.view === 'system') renderSystem(); if (state.view === 'documents') renderDocuments(); restartViewEntrance(); }
function initTheme() {
  var select = document.querySelector('#theme-select');
  var system = window.matchMedia('(prefers-color-scheme: dark)');
  var key = 'techchancellor-theme';
  var saved = localStorage.getItem(key);
  select.value = saved === 'dark' || saved === 'light' ? saved : 'system';
  function refreshTheme() {
    var theme = select.value === 'system' ? (system.matches ? 'dark' : 'light') : select.value;
    document.documentElement.setAttribute('data-theme', theme);
  }
  refreshTheme();
  system.addEventListener('change', refreshTheme);
  select.addEventListener('change', function () {
    refreshTheme();
    localStorage.setItem(key, select.value);
  });
}
function updateHealth() { var health = state.summary && state.summary.health || {}; var count = (health.issues || []).length; var node = document.querySelector('#global-health'); node.className = 'rail-health ' + (count ? 'has-warning' : 'is-ok'); node.querySelector('span:last-child').textContent = count ? count + ' 项提醒' : '系统运行正常'; }
function load() { app.innerHTML = '<div class="loading-state"><span></span><strong>正在读取本地情报库</strong></div>'; Promise.all([getJSON('/api/summary'),getJSON('/api/capabilities'),getJSON('/api/activity'),getJSON('/api/documents')]).then(function (values) { state.summary=values[0]; state.capabilities=values[1].items||[]; state.activity=values[2].items||[]; state.documents=values[3].items||[]; document.querySelector('#last-refresh').textContent='更新于 '+new Date().toLocaleTimeString('zh-CN',{hour12:false}); updateHealth(); if (!routeFromHash()) render(); }).catch(function (error) { app.innerHTML='<div class="error-state"><strong>控制中心暂时无法读取数据</strong><p>'+esc(error.message)+'。请确认本地服务仍在运行。</p></div>'; }); }

app.addEventListener('click', function (event) {
  var feedback = event.target.closest('[data-feedback-label]'); if (feedback) { submitFeedback(feedback.dataset.feedbackRepository, feedback.dataset.feedbackLabel, feedback); return; }
  var copy = event.target.closest('[data-copy]'); if (copy && navigator.clipboard) navigator.clipboard.writeText(copy.dataset.copy).then(function () { var old = copy.textContent; copy.textContent='已复制'; setTimeout(function () { copy.textContent=old; },1200); });
});
window.addEventListener('hashchange', routeFromHash);
document.querySelector('[data-action=refresh]').addEventListener('click',load);
initTheme(); load();
