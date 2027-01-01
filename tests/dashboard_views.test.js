'use strict';

// Run the shipped view functions with synthetic records, without a browser,
// a local database, a network connection, or any third-party packages.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');
const source = readFileSync(join(__dirname, '../src/pti/dashboard_assets/views.js'), 'utf8');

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
