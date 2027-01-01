var STATUS_MAP = {'USED':'已经实际使用','USABLE':'现在可以使用','ADOPTED_METHOD':'已采用的方法','EVALUATION_SUGGESTED':'评估建议','WAITING_VALIDATION':'已排队，待验证','VALIDATING':'正在验证','HUMAN_DECISION':'需要你决定','WATCHLIST':'继续观察','NOT_ADOPTED':'暂不采用','VALIDATION_FAILED':'验证未通过','ARCHIVED':'已归档','TRIAL_ENABLED':'可直接使用','ACTIVE_PATTERN':'知识参考','REFERENCE_ONLY':'知识参考','QUARANTINE_READY':'等待验证','CANDIDATE_FOR_QUARANTINE':'进入验证','BLOCKED_HUMAN':'需要你决定','FAILED_VALIDATION':'验证未通过','REVIEWED':'已完成判断','SCAN_SUCCESS':'扫描完成','SCAN_NOT_EVALUATED':'扫描需要注意','CHANCELLOR_SUCCESS':'处理完成','CHANCELLOR_SUCCESS_NO_PENDING':'处理完成，无待办','RUNNING':'运行中','COMPLETED':'已完成','SUCCESS':'正常','DEGRADED':'有运行提醒','DEGRADED_HISTORY_ONLY':'有历史提醒','NOT_EVALUATED':'需要注意'};
var FEEDBACK_LABELS = {'APPROVE_FOR_REVIEW':'可继续隔离评估','WATCH':'保留参考','NOT_USEFUL':'暂不采用','TOO_RISKY':'风险过高，暂不采用'};
function humanStatus(value) { return STATUS_MAP[value] || String(value || '暂无').replace(/_/g, ' '); }
function statusClass(value) { var s = String(value || ''); if (['USED','USABLE','ADOPTED_METHOD','TRIAL_ENABLED','SUCCESS','正常','REACHABLE','OBSERVED','CURRENT_STABLE','OK'].indexOf(s) >= 0) return 'ok'; if (s === 'UNREACHABLE' || s === 'STOPPED' || s === 'STALE' || s === 'PARTIAL' || s === 'REVIEW_AVAILABLE_VERSION') return 'warn'; if (s.indexOf('FAIL') >= 0 || s.indexOf('NOT_ADOPTED') >= 0 || s === '异常' || s === 'NOT_EVALUATED') return 'bad'; if (s.indexOf('BLOCKED') >= 0 || s === 'HUMAN_DECISION' || s.indexOf('DEGRADED') >= 0 || s.indexOf('NEED') >= 0 || s.indexOf('提醒') >= 0) return 'warn'; if (s.indexOf('QUARANTINE') >= 0 || s.indexOf('CANDIDATE') >= 0 || s === 'VALIDATING' || s === 'RUNNING') return 'info'; return 'neutral'; }
function chip(value, label) { return '<span class="status-chip ' + statusClass(value) + '"><span class="status-dot" aria-hidden="true"></span>' + esc(label || humanStatus(value)) + '</span>'; }
function tag(label, cls) { return '<span class="tag ' + (cls || '') + '">' + esc(label) + '</span>'; }
function issueLabel(value) { var maintenance = {HUMAN_DECISIONS_UNAVAILABLE:'暂时无法核对人工待办',HOST_REVIEW_NEEDS_ATTENTION:'宿主评审材料需复核',AUTONOMOUS_LOOP_PARTIAL_FAILURE:'部分后台步骤未完成',BACKGROUND_REVIEW_FAILURE:'有评审未通过或等待重试',UPSTREAM_DEFERRED:'部分版本检查推迟',UPSTREAM_UNRESOLVED_FAILURE:'上游检查仍有未恢复失败',SCHEDULER_QUERY_FAILED:'无法读取计划任务状态',SCHEDULER_EVENTS_UNAVAILABLE:'无法核验自然调度记录'}; if (maintenance[value]) return maintenance[value]; if (value === 'SCHEDULER_NATURAL_VALIDATION_FAILED') return '自然调度验证失败'; if (value === 'SCHEDULER_NATURAL_REVALIDATION_PENDING') return '调度修复已应用，等待自然重跑'; if (value === 'PIPELINE_STALLED') return '候选评审交接停滞'; if (String(value).indexOf('UPSTREAM_CHECK_') === 0) return '上游变化监测未完成'; return {'UPSTREAM_REVIEW_NEEDS_ATTENTION':'上游增量复审需要检查','ACTIVE_PENDING_PACKETS':'Chancellor 尚有待重试项目','TASK_LAST_RESULT_NONZERO':'计划任务上次未完整结束','STALE_OR_MALFORMED_LOCK':'后台锁需要检查','LOCK_OWNER_IDLE':'后台锁持有者空闲','RUNNER_HEARTBEAT_STALE':'后台心跳过期','CODEX_NETWORK_UNREACHABLE':'Codex 端点探测未通过','INCOMPLETE_SCAN_RUN':'存在未完成扫描记录'}[value] || humanStatus(value); }
function issueDetail(value) { var maintenance = {HUMAN_DECISIONS_UNAVAILABLE:'读取评审材料失败，无法确认当前待办数。原有权限限制保持不变。',HOST_REVIEW_NEEDS_ATTENTION:'请求缺失、无法读取或与当前证据不符。运行 host-review --pending 查看原因，复核前请勿沿用旧答复。',PIPELINE_STALLED:'已有候选通过初筛，超过一天仍未找到对应的正式评审材料。',BACKGROUND_REVIEW_FAILURE:'待重试和已达到重试上限的材料均保留，详情见 health 中的 queue_inventory。',AUTONOMOUS_LOOP_PARTIAL_FAILURE:'部分来源或试用环境不可用。已完成的独立观察与评审结果仍然保留。',UPSTREAM_DEFERRED:'达到查询上限，推迟的项目会在后续检查中重试。',UPSTREAM_UNRESOLVED_FAILURE:'已有来源检查失败仍未恢复；六小时退避后优先重试，零次检查不会代表无变化。',SCHEDULER_QUERY_FAILED:'任务查询失败不代表任务未安装；当前状态无法确认。',SCHEDULER_EVENTS_UNAVAILABLE:'任务存在，但事件记录暂不可读；当前不能确认自然运行结果。'}; if (maintenance[value]) return maintenance[value]; if (value === 'SCHEDULER_NATURAL_VALIDATION_FAILED') return 'Windows 已记录真实自然运行失败；手工运行成功不能替代自然完成证据。历史失败保留在计划任务记录中。'; if (value === 'SCHEDULER_NATURAL_REVALIDATION_PENDING') return '已开启错过计划后补跑，历史失败仍保留。等待 Windows 按原计划或错过计划补跑，并取得完整完成链。'; if (String(value).indexOf('UPSTREAM_CHECK_') === 0) return value.indexOf('RATE_LIMIT') >= 0 ? 'GitHub API 配额不足，本轮监测未完成；不会把失败误判为无更新。' : value.indexOf('NETWORK') >= 0 ? '网络请求失败，本轮监测未完成；下次运行会重试。' : '上游监测遇到异常，已有指纹与判断不会被覆盖。'; return {'UPSTREAM_REVIEW_NEEDS_ATTENTION':'有变化已排队，但自动复审多次未完成；旧判断仍标记为待复审。','ACTIVE_PENDING_PACKETS':'这是后台判断队列，不需要你手动处理；Chancellor 会在下次运行继续尝试。','TASK_LAST_RESULT_NONZERO':'上次后台判断未完整结束，证据已保留；若后续运行恢复正常，无需你操作。','STALE_OR_MALFORMED_LOCK':'后台锁可能需要检查，系统不会在锁状态不明时继续写入。','LOCK_OWNER_IDLE':'锁进程仍存活，但长时间没有 CPU 进展，可能已挂起；先确认进程再决定是否终止。','RUNNER_HEARTBEAT_STALE':'锁仍存在，但最近一次阶段心跳超过 15 分钟；检查是否卡在外部调用。','CODEX_NETWORK_UNREACHABLE':'本机到配置端点的 TCP 探测失败。宿主评审仍可读取本地材料。','INCOMPLETE_SCAN_RUN':'最近一次扫描没有形成完整结论，不能据此判断为没有项目。'}[value] || '该提醒来自已有健康检查，不影响能力库读取。'; }
function formLabel(item) { return item.capability_id ? '能力' : item.method_id ? '方法' : item.item_kind === 'METHOD_SOURCE' ? '方法来源' : item.entity_kind === 'SOURCE' ? '来源项目' : item.item_kind === 'CANDIDATE' ? '候选项目' : item.item_kind === 'PROJECT' ? '项目' : '知识参考'; }
function primaryStatusLabel(item) { return item.human_category_label || humanStatus(item.human_category) || item.lifecycle_status || humanStatus(item.activation_state); }
function taskResultLabel(value, status, natural) { if (status === 'NOT_INSTALLED') return '未安装（可选）'; if (natural) return {'NATURAL_VALIDATION_FAILED':'自然调度失败','NATURAL_REVALIDATION_PENDING':'已修复，等待自然重跑','NATURAL_VALIDATION_PASS':'自然调度已通过','NATURAL_VALIDATION_PENDING':'尚无自然完成证据','NOT_EVALUATED':'自然调度证据暂不可读'}[natural.status] || '自然调度需检查'; if (value === 0 || value === '0') return '上次运行正常'; if (value == null || value === '' || value === 'UNKNOWN') return '暂无运行记录'; return '上次运行需检查'; }
function taskValidationDetail(task) { var n = task.natural_validation || {}; var parts = []; if (n.fix_applied_at) parts.push('已开启错过计划后补跑；仍需已登录会话和可用电源。'); if (n.last_failure) parts.push('历史失败：' + date(n.last_failure.at) + (n.last_failure.id === 153 ? '，错过计划。' : n.last_failure.id === 332 ? '，用户未登录。' : '，执行未完成。')); if (task.next_run && task.next_run !== 'UNKNOWN') parts.push('下次计划 ' + date(task.next_run)); return parts.join(' '); }
function bulletList(items, emptyText) { var values = (items || []).filter(Boolean); return values.length ? '<ul class="clean-list">' + values.map(function (item) { return '<li>' + esc(item) + '</li>'; }).join('') + '</ul>' : '<p class="muted">' + esc(emptyText) + '</p>'; }
function sourceInsight(item) {
  var mappings = item.capability_mappings || []; var freshness = item.source_freshness || {};
  var review = item.latest_delta_review || {};
  var linked = mappings.map(function (entry) { var owned = (state.summary && state.summary.capability_entities || []).some(function (x) { return x.capability_id === entry.capability_id; }); return '<li>' + (owned ? '<a href="#ability/' + encodeURIComponent(entry.capability_id) + '">' + esc(entry.name) + '</a>' : esc(entry.name)) + '<span> · ' + esc(entry.implementation_name) + '</span></li>'; }).join('');
  var deferred = ['RATE_LIMIT_DEFERRED','REQUEST_BUDGET_EXCEEDED'].includes(freshness.last_error_code) ||
    (state.summary?.health?.deferred_upstream_sources || []).some(row=>row.source_id===item.source_id);
  const sameVersion=freshness.current_head_sha && freshness.current_head_sha===freshness.reviewed_head_sha &&
    freshness.current_release_tag===freshness.reviewed_release_tag;
  const reviewState=deferred?'上次检查推迟，暂时不知道有没有新版':
    freshness.last_check_status==='CHECK_FAILED'?'上次没查到最新情况，保留上次成功的记录':
    freshness.review_freshness==='STALE'?'发现新变化，还没有核对完':
    sameVersion && freshness.review_freshness==='CURRENT'?'已核对上次查到的版本':
    freshness.last_upstream_check?'已记下版本，尚未核对这一版':'尚未检查版本';
  const original=String(review.review_evidence||'').replace(/^HOST_REVIEW [0-9a-f]{64} /,'');
  const rows=[['上次查到的版本',freshness.current_release_tag||'没有发布记录'],
    ['核对过的版本',freshness.reviewed_release_tag||'待核对'],
    ['最近成功检查',date(freshness.last_upstream_check)],['最近尝试',date(freshness.last_upstream_attempt)],
    ['最近变化',date(freshness.last_upstream_change)],['检查结果',reviewState]];
  if(review.review_outcome) rows.push(['上次判断',versionLabel(review, item)],['核对时间',date(review.reviewed_at)]);
  return `<section class="surface history-panel"><div class="section-head"><div>
    <h2>来源与版本</h2><p>检查更新不会自动更换工具。</p></div></div><dl class="clean-list">
    <div><dt>对应工具</dt><dd><ul>${linked||'<li>没有对应的工具</li>'}</ul></dd></div>
    ${rows.map(([key,value])=>`<div><dt>${key}</dt><dd>${esc(value)}</dd></div>`).join('')}
    </dl>${original?`<details><summary>上次判断的依据</summary><p>${esc(original)}</p></details>`:''}</section>`;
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
    '<div><dt>最终评审决定</dt><dd>' + esc(pipeline.final_decision ? humanStatus(pipeline.final_decision) : '尚未作出') + '</dd></div></dl></section>';
}

function technicalSystem(container) {
  var h = state.summary && state.summary.health || {}; var issues = h.issues || []; var scan = h.latest_scan_run || {}; var stage = h.latest_stage_b_run || {};
  var upstream = h.latest_upstream_run || {};
  var tasks = (h.tasks || []).map(function (task) { return '<div class="runtime-row"><span class="runtime-icon">⌁</span><div><strong>计划任务</strong><p>' + esc(task.name) + '</p><p>' + esc(taskValidationDetail(task)) + '</p></div><span class="runtime-result">' + esc(taskResultLabel(task.last_result, task.status, task.natural_validation)) + '</span></div>'; }).join('');
  var issueRows = issues.map(function (issue) { return '<div class="issue-row"><span>!</span><div><strong>' + esc(issueLabel(issue)) + '</strong><p>' + esc(issueDetail(issue)) + '</p></div><details><summary>技术字段</summary><span class="machine">' + esc(issue) + '</span></details></div>'; }).join('');
  container.innerHTML = viewHeader('本地运行','系统状态','查看后台是否按预期工作，以及是否有需要关注的事项。',chip((issues.length ? '提醒' : h.status === 'HEALTHY' ? '正常' : '状态待核实'))) + '<div class="system-grid"><section class="surface runtime-panel"><div class="section-head"><div><h2>后台组件</h2><p>最近一次运行情况</p></div></div><div class="runtime-row"><span class="runtime-icon">R</span><div><strong>Radar · 项目发现</strong><p>最近运行 ' + esc(date(scan.started_at)) + '</p></div>' + chip(scan.status || '暂无运行') + '</div><div class="runtime-row"><span class="runtime-icon">C</span><div><strong>Chancellor · 项目判断</strong><p>最近处理 ' + esc(date(stage.started_at)) + '</p></div>' + chip(stage.status || '暂无运行') + '</div>' + tasks + '</section><aside class="system-side"><div class="system-summary"><div><span>待处理材料</span><strong>' + (h.active_pending || 0) + '</strong><small>待评审</small></div><div><span>判断记录</span><strong>' + (h.decision_history_count || 0) + '</strong><small>已经留存</small></div><div><span>涉及项目</span><strong>' + (h.unique_decision_repositories || 0) + '</strong><small>不同仓库</small></div></div><section class="surface issue-panel"><div class="section-head"><div><h2>需要注意</h2><p>按最近一次运行记录显示</p></div></div>' + (issueRows || quietState('没有需要处理的提醒','Radar、Chancellor 和计划任务都处于预期状态。')) + '</section></aside></div>';
  var monitor = '<div class="runtime-row"><span class="runtime-icon">U</span><div><strong>上游变化监测</strong><p>最近检查 ' + esc(date(upstream.started_at)) + ' · 成功检查 ' + (upstream.checked_count || 0) + ' 项 · 未恢复失败 ' + (h.unresolved_upstream_sources || []).length + ' 项 · 待复核 ' + (state.summary && state.summary.stale_reviews || []).length + ' 项</p></div>' + chip((h.unresolved_upstream_sources || []).length ? 'DEGRADED' : upstream.status || '暂无运行', (h.unresolved_upstream_sources || []).length ? '检查仍未恢复' : {NOT_DUE:'尚未到检查时间',NO_CHANGE:'已检查，无变化',CHANGE_DETECTED:'已检查，发现变化'}[upstream.status]) + '</div>';
  container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', monitor);
  var sandbox = state.summary && state.summary.secure_execution || {};
  container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">S</span><div><strong>第三方代码隔离执行</strong><p>' + (sandbox.status === 'VERIFIED_RECEIPT' ? 'Docker / WSL2 · 已留存隔离验证；执行前再次检查运行状态' : '可选组件 · 未通过验证时禁止执行第三方代码') + '</p></div>' + chip(sandbox.label || '未配置') + '</div>');
  function observation(icon, title, detail, status, label) {
    container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend',
      '<div class="runtime-row"><span class="runtime-icon">' + esc(icon) + '</span><div><strong>' +
      esc(title) + '</strong><p>' + esc(detail) + '</p></div>' + chip(status, label) + '</div>');
  }
  if (h.reviewer === 'HOST') {
    var waiting = h.host_waiting || 0, ready = h.host_ready || 0, blocked = h.host_needs_attention || 0;
    observation('H', '由当前助手评审', '等评审 ' + waiting + ' 项 · 等核对 ' + ready + ' 项 · 需复查 ' + blocked +
      ' 项。通过本地文件交接，无需单独连接命令行服务。', blocked ? 'DEGRADED' : waiting + ready ? 'PENDING' : 'OK',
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
  if (probes.codex && probes.codex.status !== 'NOT_REQUIRED') {
    var codexState = probes.codex.status === 'NOT_CONFIGURED' ? 'NOT_CONFIGURED' : (probes.codex.network === 'REACHABLE' ? 'REACHABLE' : 'UNREACHABLE');
    var codexText = probes.codex.status === 'NOT_CONFIGURED' ? '可选组件 · 未配置 Codex CLI' : 'TCP 探测 ' + (probes.codex.target || '') + ' · ' + (probes.codex.via || 'DIRECT');
    container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">X</span><div><strong>Codex · 端点探测</strong><p>' + esc(codexText) + '</p></div>' + chip(codexState, {REACHABLE:'可连通',UNREACHABLE:'探测未通过',NOT_CONFIGURED:'未配置'}[codexState]) + '</div>');
  }
  if (probes.docker) {
    var dockerState = probes.docker.status || 'UNKNOWN';
    var dockerText = dockerState === 'RUNNING' ? 'Docker ' + (probes.docker.server_version || '') : dockerState === 'STOPPED' ? '已安装但守护进程未运行' : dockerState === 'NOT_INSTALLED' ? '可选组件 · 未安装' : '状态暂不可读';
    container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">D</span><div><strong>Docker · 隔离底座</strong><p>' + esc(dockerText) + '</p></div>' + chip(dockerState, {RUNNING:'运行中',STOPPED:'守护进程未运行',NOT_INSTALLED:'未安装',UNKNOWN:'未知'}[dockerState] || '未知') + '</div>');
  }
  if (h.runner_heartbeat && h.runner_heartbeat.age_seconds != null) {
    var beat = h.runner_heartbeat;
    var beatState = issues.indexOf('RUNNER_HEARTBEAT_STALE') !== -1 ? 'STALE' : beat.age_seconds >= 900 ? 'IDLE' : 'OK';
    container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">H</span><div><strong>后台心跳</strong><p>最近阶段 ' + esc(beat.stage || 'UNKNOWN') + ' · ' + beat.age_seconds + ' 秒前</p></div>' + chip(beatState, {OK:'最近有活动',STALE:'心跳过期',IDLE:'当前空闲'}[beatState]) + '</div>');
  }
  var profiles = state.summary && state.summary.execution_profiles || {};
  [['B','依赖构建',profiles.dependency_build],['N','受控公共联网',profiles.controlled_network]].forEach(function (row) {
    container.querySelector('.runtime-panel').insertAdjacentHTML('beforeend', '<div class="runtime-row"><span class="runtime-icon">' + row[0] + '</span><div><strong>' + row[1] + '</strong><p>' + esc(profiles.verified_at ? date(profiles.verified_at) : '尚无有效本机验证') + '</p></div>' + chip(row[2], {AVAILABLE:'已有验证记录',NOT_CONFIGURED:'未配置',DEGRADED:'验证需更新'}[row[2]] || '未配置') + '</div>');
  });
}
