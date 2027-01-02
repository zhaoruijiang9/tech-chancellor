'use strict';

// Run the shipped view functions with synthetic records, without a browser,
// a local database, a network connection, or any third-party packages.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');
const source = ['search.js', 'views.js'].map(asset =>
  readFileSync(join(__dirname, '../src/pti/dashboard_assets', asset), 'utf8')).join('\n');

function dashboard(items = []) {
  const from = '2026-06-02', to = '2026-06-04';
  const projects = items.map((item, i) => ({name: String(i), first: item.first || from, date: item.date || to}));
  const state = {runtime: 'ok', reviewPeriod: 'recent', summary: {reviews: {from, to, projects}, health: {}}};
  const context = vm.createContext({
    state, icon: () => '', date: String, esc: String, sourceFor: name => items[Number(name)]
  });
  vm.runInContext(source, context);
  return context;
}

test('software totals require a known result and do not count an adopted method as an installed tool', () => {
  const view = dashboard([
    {trial_record: 'none', brief: {outcome: 'ideas', reason: 'method'}},
    {trial_record: 'incomplete', brief: {outcome: 'held'}},
    {trial_record: 'little', brief: {outcome: 'methods'}},
    {trial_record: 'unclear', brief: {outcome: 'ideas'}},
    {trial_record: 'useful', brief: {outcome: 'tools'}},
    {trial_record: 'passed', brief: {outcome: 'tools'}, date: '2026-05-31', first: '2026-05-29'},
    {trial_record: 'new-unrecognized-status', brief: {outcome: 'tools'}},
    {brief: {outcome: 'held'}}
  ]);
  const rows = view.reviewRows('recent');
  assert.equal(rows.length, 7);
  assert.equal(rows.filter(r => r.trial === 'finished').length, 3);
  assert.equal(rows.filter(r => r.trial === 'unknown').length, 2);
  assert.equal(rows[1].trial, 'incomplete');
  assert.equal(rows[0].trial, 'none');
  assert.match(view.completedSummary(rows), /1 个已加入工具箱/);
  assert.match(view.finishedTrialsLink(), /4 个项目完成试用，其中 2 个已加入工具箱/);
  assert.match(view.finishedTrialsLink(), /#reviews\/all\/all\/trials\/finished/);
  assert.equal(dashboard().finishedTrialsLink(), '');
});

test('environment stops refer to runs, never a count of failed projects', () => {
  const view = dashboard();
  const loop = {completed_at: '2026-06-04T10:00:00Z', trials_run: 0,
    trial_status: 'RUNTIME_UNAVAILABLE', blocked_trial_runs: 5};
  view.state.summary.health.autonomous_intelligence = loop;
  assert.match(view.trialStopLink(), /5 轮/);
  assert.match(view.trialRunRow(loop), /没有运行软件，无法判断效果/);
  assert.doesNotMatch(view.trialRunRow(loop), /项目失败/);
  loop.trials_run = 1;
  assert.equal(view.trialStopLink(), '');
  assert.match(view.trialRunRow(loop), /实际运行 1 次/);
  assert.doesNotMatch(view.trialRunRow(loop), /没有运行软件/);
  loop.trials_run = null;
  assert.equal(view.trialRunRow(loop), '');
});

test('daemon availability alone never clears an isolation warning', () => {
  const view = dashboard();
  const probe = {docker: {status: 'STOPPED'}};
  const state = () => view.isolationState({runtime_probes: probe});
  assert.equal(state(), 'offline');
  probe.docker.status = 'RUNNING';
  assert.equal(state(), 'unknown');
  probe.secure_execution = {status: 'UNCONFIGURED'};
  assert.equal(state(), 'offline');
  probe.secure_execution = {status: 'VERIFIED_RECEIPT', runtime_health: 'ENGINE_UNCONFIRMED'};
  assert.equal(state(), 'unknown');
  probe.secure_execution.runtime_health = 'BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST';
  assert.equal(state(), 'offline');
  probe.secure_execution.runtime_health = 'ENGINE_MATCH';
  assert.equal(state(), 'ready');
  probe.docker.status = 'UNKNOWN';
  assert.equal(state(), 'unknown');
});

test('a change in version does not imply that the earlier version was tried', () => {
  const items = ['none', 'incomplete', 'little', 'passed'].map(trial_record =>
    ({trial_record, brief: {outcome: trial_record==='passed'?'tools':'held'}}));
  const view = dashboard(items);
  const change = {review_outcome: 'REVALIDATION_REQUIRED', new_release_tag: 'v2'};
  view.state.summary.stale_reviews = [];
  view.state.summary.version_reviews = ['0', '1', '2', '3', 'missing'].map(source_name => ({...change, source_name}));
  for (const name of ['0', '1', 'missing']) {
    const note = view.versionNotices([name]);
    assert.match(note, /采用前先试新版/);
    assert.doesNotMatch(note, /再试一次|当时试过/);
  }
  assert.match(view.versionNotices(['0']), /没查到软件试用记录/);
  assert.match(view.versionNotices(['1']), /上次试用中断/);
  assert.match(view.versionNotices(['2']), /当时试过/);
  assert.match(view.versionNotices(['3']), /换新版前要再试一次/);
  assert.match(view.versionLabel(change, items[3]), /换新版前要再试一次/);
});

test('review rows distinguish using a method from trying its software and avoid duplicate results', () => {
  const items = [
    {trial_record: 'little', brief: {outcome: 'methods', label: '做法已用过'}},
    {trial_record: 'little', brief: {outcome: 'held', reason: 'little', label: '试过，改善不明显'}},
    {trial_record: 'none', brief: {outcome: 'methods', label: '做法已用过'}}
  ];
  const view = dashboard(items);
  view.entityRoute = () => '#details';
  const rows = view.reviewRows('all');
  const render = i => view.projectRow({...items[i], brief: {title: '示例', detail: '示例说明', ...items[i].brief}}, rows[i]);
  assert.match(render(0), /软件试过，改善不明显/);
  assert.match(render(0), /做法已用过/);
  assert.match(view.methodUseNote(items[0]), /做法。软件也单独试过，改善不明显/);
  assert.equal(render(1).split('改善不明显').length-1, 1);
  assert.match(render(2), /没查到软件试用记录/);
  assert.doesNotMatch(view.methodUseNote(items[2]), /软件也单独试过/);
});

test('version details keep older release notes available without showing them as advice', () => {
  const view = dashboard();
  const row = {source_name: 'example', review_outcome: 'REVIEW_STILL_VALID', summary: 'v2.5.0 更换了底层组件。'};
  view.state.summary.stale_reviews = [];
  view.state.summary.version_reviews = [row];
  const [visible, details] = view.versionNotices(['example']).split('<details>');
  assert.match(visible, /原来的判断仍适用/);
  assert.doesNotMatch(visible, /底层组件/);
  assert.match(details, /底层组件/);
  row.summary = '换版本前请备份文件。';
  assert.match(view.versionNotices(['example']).split('<details>')[0], /备份文件/);
});

test('ordinary task descriptions work without spaces and keep all meaningful terms', () => {
  const {searchScore} = dashboard();
  for (const [query, title] of [
    ['截图翻译', '截图后直接识字、标注和翻译'],
    ['截图 识别文字', '在截屏中识字'],
    ['合并讲义', '把几份讲义合成一份'],
    ['请帮我把录音变成文字', '把短录音转成文字'],
    ['文献检索', '找论文，整理出处'],
    ['代码结构图', '把项目结构画成图'],
    ['工具　ＡＢＣ', 'abc 工具']
  ]) assert.ok(searchScore(query)(title), query);
  assert.equal(searchScore('截图翻译')('在截屏中识字'), 0);
  assert.equal(searchScore('合并讲义')('整理讲义'), 0);
  assert.equal(searchScore('无关词 截图')('截图翻译'), 0);
  assert.equal(searchScore('A/B.js')('a b js'), 0);
  assert.equal(searchScore('[.*]')('普通标题'), 0);
  assert.ok(searchScore('整理表格')('清理表格') > searchScore('整理表格')('整理文档，检查表格'));
});

test('rank relevant verified tools first while keeping an exact project or title first', () => {
  const {searchScore, rankedMatches} = dashboard();
  const reference = {title: '校对文献出处', source: 'abc/reader'};
  const tool = {title: '找论文，整理出处', preferred: true, text: '校对文献出处 abc/reader'};
  const unrelated = {title: '整理表格', preferred: true};
  const entries = [reference, unrelated, tool];
  for (const [query, first] of [['文献', tool], ['校对文献出处', reference], ['ABC/reader', reference]]) {
    const hits = rankedMatches(entries, searchScore(query));
    assert.equal(hits[0], first);
    assert.ok(!hits.includes(unrelated));
  }
});

test('search for formats without promoting raw project descriptions to the search index', () => {
  const view = dashboard();
  view.sourceNames = item => item.repository;
  const text = view.searchText({brief: {title: '识别扫描件'}, repository:'a/b', capability_name:'Private example PDF and OCR'});
  assert.ok(view.searchScore('pdf')(text));
  assert.ok(view.searchScore('文字识别')(text));
  assert.doesNotMatch(text, /Private/);
});

test('current pause and verified local images are distinct from the last failed run', () => {
  const view = dashboard();
  const h = view.state.summary.health;
  h.autonomous_intelligence = {trial_status:'RUNTIME_UNAVAILABLE', trials_run:0, blocked_trial_runs:16, completed_at:'2026-06-04'};
  h.runtime_probes = {trial_control:{mode:'CHECK_ONLY'}, trial_readiness:{status:'READY'}};
  assert.match(view.trialStopLink(), /自动试用已暂停。试用环境已就绪/);
  assert.doesNotMatch(view.trialStopLink(), /16 轮/);
  assert.match(view.trialControlRow(h), /不会试用或安装软件/);
  assert.match(view.trialRunRow(h.autonomous_intelligence), /此前连续 16 轮/);
  const paused = view.trialRunRow({...h.autonomous_intelligence,trial_status:'PAUSED'});
  assert.doesNotMatch(paused, /warn|失败|无法判断/);
  h.runtime_probes.trial_control.mode='AUTO';
  assert.match(view.trialStopLink(), /当前环境已就绪/);
  h.runtime_probes.trial_readiness.status='PARTIAL';
  assert.doesNotMatch(view.trialStopLink(), /就绪/);
});

test('needs panel explains the scope and separates interest from installation', () => {
  const view = dashboard();
  assert.equal(view.needsPanel(), '');
  const n = {status:'ACTIVE', codex:{status:'PARTIAL',sessions:2},active:[
    {id:'documents', title:'整理文档',requests:3,matches:[],search:true}],
    window_days:21, ignored:[{id:'video',title:'制作视频'}]};
  view.state.summary.needs=n;
  assert.match(view.needsPanel(), /部分记录可用/);
  view.state.needOpen='documents';
  const open=view.needsPanel();
  assert.match(open,/近 21 天提到 3 次/);
  assert.match(open,/还没找到合适的项目/);
  assert.match(open,/aria-expanded="true"/);
  view.state.needOpen='manage';
  assert.match(view.needsPanel(), /不会批准试用或安装/);
  assert.match(view.needsPanel(), /恢复关注制作视频/);
  n.status='PAUSED';
  assert.match(view.needsPanel(), /已暂停读取对话/);
  assert.doesNotMatch(view.needsPanel(), /整理文档/);
});

test('suggestions separate methods, failed preparation and trials without counting them as passes', () => {
  const view=dashboard();
  const rows=['try','method','environment','materials','compare','manual','check'].map((reason,i)=>({
    repository:'owner/'+i,human_category:'EVALUATION_SUGGESTED',brief:{reason,outcome:'ideas'}
  }));
  view.state.capabilities=rows;
  view.state.ideaGroup='retry';
  const blocked=view.sectionItems('suggestions');
  assert.deepEqual(blocked.map(item=>item.brief.reason),['environment','materials']);
  assert.match(view.trialBacklogLink(),/suggestions\/retry/);
  assert.match(view.trialBacklogLink(),/2 个项目/);
  assert.match(view.ideaNav(rows,'retry'),/上次没能试<\/span><b>2/);
  view.state.ideaGroup='method';
  assert.equal(view.sectionItems('suggestions').length,1);
  view.state.summary.needs={active:[{matches:['owner/3']}]};
  assert.equal(view.forCurrentNeeds(rows)[0].repository,'owner/3');
  assert.equal(rows[0].repository,'owner/0');
  view.state.summary.needs={active:[]};
  assert.equal(view.forCurrentNeeds(rows)[0].repository,'owner/0');
});

test('interest status distinguishes a deferred lookup, partial results and a real empty search', () => {
  const view=dashboard();
  const item={id:'slides',title:'制作演示文稿',requests:1,search:true,next:true,preferred:true,
    lookup:{status:'LIMITED',at:'2026-06-04'}};
  const summary={status:'ACTIVE',can_search:true,codex:{status:'OK',sessions:1},window_days:21,active:[item]};
  view.state.summary.needs=summary;
  view.state.needOpen=item.id;
  let text=view.needsPanel();
  assert.match(text,/网站限制了访问次数/);
  assert.match(text,/按你的选择/);
  assert.match(text,/恢复自动排序/);
  assert.doesNotMatch(text,/没有搜到项目|找到 0 个项目/);
  item.next=item.preferred=false;
  item.lookup={status:'DONE',at:'2026-06-04',found:0,queued:0};
  text=view.needsPanel();
  assert.match(text,/没有搜到项目/);
  assert.match(text,/data-need-action="prefer"/);
  item.lookup={status:'INCOMPLETE',at:'2026-06-04',found:3,queued:2};
  assert.match(view.needsPanel(),/只收到部分结果，看到 3 个项目，其中 2 个已提交评审/);
  item.search=false;
  assert.doesNotMatch(view.needsPanel(),/data-need-action="prefer"/);
});

test('an interrupted scan with zero recorded is different from an empty completed scan', () => {
  const view=dashboard();
  const scan={completed_at:'2026-06-01',status:'SCAN_NOT_EVALUATED',candidate_count:0,failure_class:'RATE_LIMIT'};
  assert.equal(view.scanCount(scan),null);
  assert.match(view.scanDetail(scan),/没查完，数量不确定/);
  assert.doesNotMatch(view.scanDetail(scan),/0 个项目/);
  assert.match(view.scanCountLabel({...scan,candidate_count:4}),/目前选出 4 个项目/);
  const empty={...scan,status:'SCAN_SUCCESS',failure_class:null};
  assert.equal(view.scanCount(empty),0);
  assert.match(view.scanDetail(empty),/查完了，没有选出项目/);
  assert.equal(view.scanCount({...empty,completed_at:null}),null);
});

test('a failed collection before the trial step never implies a failed trial', () => {
  const view = dashboard();
  const loop = {completed_at:'2026-06-02T02:00:00Z', trials_run:0, collection_failures:[{stage:'LOOP'}]};
  assert.match(view.trialRunRow(loop), /没进入试用/);
  assert.doesNotMatch(view.trialRunRow(loop), /环境未就绪|试用失败/);
});
