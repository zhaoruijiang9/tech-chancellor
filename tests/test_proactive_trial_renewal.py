import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.capability_trial import run_trial, record_trial
from pti.models import RepositoryRecord
from pti.opportunity_intelligence import record_opportunity, _digest
from pti.secure_execution import SandboxRejected
from pti.storage import Database
from test_opportunity_intelligence import opportunity
from test_risk_policy import contract


class ProactiveTrialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.db = Database(self.root/'state/intelligence.db')
        self.db.initialize()
        self.db.upsert_repository(RepositoryRecord(7, 'a/b', 'https://github.com/a/b'))
        self.spec = contract()
        data = opportunity()
        data['source']['revision'] = self.spec.source_pin
        self.op = record_opportunity(self.root, data)
        self.review = {'fixed_provenance': True, 'entrypoint_reviewed': True,
                       'lock_verified': True, 'maturity_evidence': ['official maintained package'],
                       'opportunity_digest': self.op['evidence_digest'],
                       'execution_contract_digest': _digest(self.spec.to_dict())}
        self.source = self.root/'state/activation_work/12/source'
        self.source.mkdir(parents=True)
        self.review['source_snapshot_digest'] = _digest({})

    def run_candidate(self, review=None, spec=None):
        return run_trial(self.root, self.db, 7, None, spec or self.spec,
                         review or self.review, self.source, '{}', 12)

    def test_reviewed_opportunity_can_use_shared_backend_without_gap_or_business_writes(self):
        before = Path(self.db.path).read_bytes()
        with patch('pti.secure_execution.DockerWSL2Backend') as backend, patch('pti.tiered_execution.load_profile'):
            backend.return_value.run.return_value = {'exit_code': 0, 'cleanup': 'CONTAINER_DESTROYED'}
            admission, result = self.run_candidate()
            self.assertTrue(admission['trial_eligible'])
            backend.return_value.prepare.assert_called_once()
            backend.return_value.run.assert_called_once()
            self.assertEqual(result['trial_origin'], 'OPPORTUNITY')
            self.assertEqual(result['opportunity_digest'], self.op['evidence_digest'])
        self.assertEqual(Path(self.db.path).read_bytes(), before)

    def test_method_advice_cannot_inherit_a_code_trial_or_launch_preparation(self):
        from pti.opportunity_intelligence import list_opportunities
        from pti.opportunity_review import trial_policy
        from pti.trial_preparation import prepare_opportunity
        from pti.autonomous_trial import run_auto_trial
        data = opportunity()
        data.update(output_kind='METHOD', observed_at='2026-10-05T09:00:00Z',
                    trial_plan='Compare two public specifications manually')
        data['source']['revision'] = self.spec.source_pin
        method = record_opportunity(self.root, data)
        prior = {'opportunity_id': self.op['opportunity_id'], 'source_pin': self.spec.source_pin,
                 'opportunity_digest': self.op['evidence_digest'], 'status': 'SANDBOX_EVALUATED',
                 'outcome': 'USEFUL_DELTA'}
        with patch('pti.capability_trial.opportunity_trial_history', return_value={'items': [prior], 'errors': []}), \
             patch('pti.autonomous_trial.automatic_trial_progress') as progress:
            item, = list_opportunities(self.root)['items']
        self.assertEqual(item['next_action'], 'METHOD_TRIAL_RECOMMENDED')
        self.assertEqual(trial_policy(method)['action'], item['next_action'])
        self.assertEqual(trial_policy(dict(method, risk={'tier': 3}))['action'], 'HUMAN_REVIEW')
        self.assertIsNone(item['trial_observation'])
        progress.assert_not_called()
        with patch('pti.trial_preparation._prepare') as prepare, \
             patch('pti.autonomous_trial._prepared_review') as plan, \
             patch('pti.secure_execution.DockerWSL2Backend') as backend:
            self.assertEqual(run_auto_trial(self.root, self.db)['trials_run'], 0)
            self.assertEqual(prepare_opportunity(self.root, self.db, method)['status'], 'NOT_AUTO_PREPARABLE')
            with self.assertRaisesRegex(ValueError, 'METHOD'):
                self.run_candidate(self.review | {'opportunity_digest': method['evidence_digest']})
            prepare.assert_not_called()
            plan.assert_not_called()
            backend.assert_not_called()

    def test_pin_contract_source_and_stale_profile_are_checked_before_backend(self):
        cases = [self.review | {'execution_contract_digest': '0'*64},
                 self.review | {'source_snapshot_digest': '0'*64},
                 self.review | {'opportunity_digest': '0'*64}]
        with patch('pti.secure_execution.DockerWSL2Backend') as backend, patch('pti.tiered_execution.load_profile'):
            for review in cases:
                with self.assertRaises(ValueError): self.run_candidate(review=review)
            with self.assertRaises(ValueError): self.run_candidate(spec=contract(source_pin='c'*40))
            self.db.upsert_repository(RepositoryRecord(7, 'other/source', 'https://github.com/other/source'))
            with self.assertRaises(ValueError): self.run_candidate()
            self.db.upsert_repository(RepositoryRecord(7, 'a/b', 'https://github.com/a/b'))
            with self.db._connect() as c:
                c.execute("INSERT INTO methods(method_id,name) VALUES('changed','changed')")
            with self.assertRaises(ValueError): self.run_candidate()
            backend.assert_not_called()

    def test_independent_high_risk_fact_cannot_be_downgraded_by_opportunity(self):
        from pti.policy_facts import set_policy_facts
        set_policy_facts(self.db, 7, {'protected_data': 'SENSITIVE'}, 'independent-review')
        with patch('pti.secure_execution.DockerWSL2Backend') as backend, patch('pti.tiered_execution.load_profile'):
            with self.assertRaises(SandboxRejected): self.run_candidate()
            backend.return_value.prepare.assert_not_called()
            backend.return_value.run.assert_not_called()

    def test_scoped_promotion_requires_bound_functional_output_and_uses_quarantine_job_path(self):
        import hashlib
        from pti.activation_worker import activate_scoped_trial,activate_completed_trial
        from pti.capability_invocation import invoke_scoped
        from pti.capability_intelligence import CapabilityStore
        from pti.policy_facts import set_policy_facts
        output='{"resumed":true}'
        scope={'capability_id':'DURABLE_STATE_QUERY','name':'状态查询','problem_solved':'查询可恢复的变更状态',
               'when_to_use':'恢复变更','accepted_inputs':['PUBLIC_JSON_FILE'],
               'structured_outputs':['CHANGE_STATE'],'verified_scope':'local-state-query','untested_paths':['host-integration']}
        receipt={'status':'SANDBOX_EVALUATED','outcome':'USEFUL_DELTA','candidate_execution':True,
            'exit_code':0,'timed_out':False,'cleanup':'CONTAINER_DESTROYED','filesystem_input_unchanged':True,
            'artifact_cleanup':'REMOVED','trial_origin':'OPPORTUNITY','source_pin':self.spec.source_pin,
            **{k:self.review[k] for k in ('opportunity_digest','source_snapshot_digest','execution_contract_digest')},
            'execution_contract':self.spec.to_dict(),'outputs':{'result.txt':output},
            'tested_capability':scope['capability_id'],'tested_path':scope['verified_scope'],
            'untested_paths':scope['untested_paths'],'capability_type':'ADDITIVE',
            'evaluation':{'outcome':'IMPROVED','capability_type':'ADDITIVE','functional':{
                'status':'COMPLETE','passed':True,'baseline_coverage':'ABSENT',
                'unique_capability':'Durable typed state query','cost_acceptable':True,
                'output_sha256':hashlib.sha256(output.encode()).hexdigest()}},
            'comparison':{'incumbent':'manual files','challenger':'a/b','decision':'COEXIST',
                'net_value':'A new optional callable state query','migration_cost':'Small pinned adapter',
                'rollback':'Remove pointer','evidence':'Bound functional output'}}
        path=self.root/'scoped.json';path.write_text(json.dumps(receipt),encoding='utf-8')
        saved=record_trial(self.root,self.db,7,None,self.spec.source_pin,'scoped.json')
        from pti.execution_adapter import plan_digest
        plan={'execution':self.spec.to_dict(),'target_capability':scope['capability_id'],
            'evaluation':{'kind':'BOUNDED_CAPABILITY_CONTRACT','input_text':'{}','expected_output':output,
                'baseline_output':'Manual state files','criterion':'Resumption preserves state',
                'capability_type':'ADDITIVE','baseline_coverage':'ABSENT','unique_capability':'Typed state query'}}
        plans=self.root/'state/secure_execution/plans';plans.mkdir(parents=True)
        (plans/'repo-7.json').write_text(json.dumps(plan),encoding='utf-8')
        self.review.update(automatic_trial=True,input_scope='PUBLIC_SYNTHETIC',run_id=12,
            prepared_by='BOUNDED_CANDIDATE_CONTRACT_V1',scope=scope,plan_digest=plan_digest(plan),
            preparation_evidence={'inspection':{'approved':True}})
        with patch('pti.activation_worker.DockerWSL2Backend'),patch('pti.activation_worker.load_profile'):
            with self.assertRaises(SandboxRejected):
                activate_scoped_trial(self.root,self.db,saved['evidence_digest'],self.source,scope | {'verified_scope':'other'},self.review)
            result=activate_completed_trial(self.root,self.db,7,self.review,saved)
        self.assertEqual(result['status'],'AVAILABLE')
        self.assertEqual(self.db.get_activation(7)['activation_state'],'TRIAL_ENABLED')
        store=CapabilityStore(self.db.path)
        self.assertFalse(any(s['state']=='USED' for s in store.get_capability(scope['capability_id'])['personal_states']))
        from pti.gap_engine import gap_projection
        profile=gap_projection(self.root)['profile']
        owned=next(c for c in profile['capabilities'] if c['capability_id']==scope['capability_id'])
        self.assertEqual(owned['implementations'][0]['task_scope'][0]['adapter_type'],'BOUNDED_SCOPED')
        self.assertFalse((self.root/'config/capability_consumers.json').exists())
        public=self.root/'state/public-inputs/one.json';public.parent.mkdir(parents=True);public.write_text('{}')
        with patch('pti.common_runtime.prepare_trial_runtime') as runtime:
            backend=runtime.return_value
            backend.run.return_value={'exit_code':0,'cleanup':'CONTAINER_DESTROYED',
                'filesystem_input_unchanged':True,'outputs':{'result.txt':output}}
            if self.spec.contract_version==2:backend.run.return_value['artifact_cleanup']='REMOVED'
            self.assertFalse(invoke_scoped(self.root,7,public)['usage_recorded'])
            self.assertEqual(backend.prepare.call_args.args[1],self.root/'state/activation_work'/str(result['job_id'])/'source')
            from pti.dashboard_read_model import DashboardReadModel
            view=DashboardReadModel(self.root).snapshot()
            entity=next(c for c in view['my_capabilities_cards'] if c['capability_id']==scope['capability_id'])
            self.assertEqual(entity['operational_scopes'][0]['verified_scope'],scope['verified_scope'])
            from pti.capability_search import search_capabilities
            hits=search_capabilities(self.db.path,problem='durable',task_context='',project_context='',
                                     current_capabilities=[],constraints=[])['results']
            self.assertEqual(hits[0]['verified_scope']['capability_id'],scope['capability_id'])
            self.assertEqual(hits[0]['activation_state'],'TRIAL_ENABLED')
            set_policy_facts(self.db,7,{'protected_data':'SENSITIVE'},'new independent fact')
            with self.assertRaises(SandboxRejected):invoke_scoped(self.root,7,public)
            self.assertEqual(backend.run.call_count,1)

    def test_v1_scoped_invocation_has_no_build_artifact(self):
        self.spec=contract(contract_version=1,runtime_type='PYTHON',
            runtime_ecosystem='NONE',dependency_mode='NONE',build_network_policy='NONE',
            sandbox_image='python@sha256:'+'a'*64,command=['python3','/candidate/query.py'])
        self.review['execution_contract_digest']=_digest(self.spec.to_dict())
        self.test_scoped_promotion_requires_bound_functional_output_and_uses_quarantine_job_path()

    def test_receipt_is_append_only_and_replay_does_not_create_gap_available_or_used(self):
        before = Path(self.db.path).read_bytes()
        receipt = {'status':'SANDBOX_EVALUATED', 'outcome':'USEFUL_DELTA', 'candidate_execution':True,
                   'cleanup':'CONTAINER_DESTROYED', 'filesystem_input_unchanged':True,
                   'artifact_cleanup':'REMOVED', 'trial_origin':'OPPORTUNITY',
                   'opportunity_digest':self.op['evidence_digest'], 'execution_contract':self.spec.to_dict(),
                   'execution_contract_digest':_digest(self.spec.to_dict()),
                   'comparison':{'incumbent':'existing PDF workflow', 'challenger':'a/b',
                                 'decision':'COEXIST', 'net_value':'Useful supplementary path, not universal replacement',
                                 'migration_cost':'Add one bounded adapter', 'rollback':'KEEP_INCUMBENT_UNCHANGED',
                                 'evidence':'Same three public input digests, raw observed outputs'}}
        (self.root/'receipt.json').write_text(json.dumps(receipt), encoding='utf-8')
        a = record_trial(self.root, self.db, 7, None, self.spec.source_pin, 'receipt.json')
        b = record_trial(self.root, self.db, 7, None, self.spec.source_pin, 'receipt.json')
        self.assertEqual(a,b)
        self.assertIsNone(a['gap_id'])
        self.assertEqual(a['adoption_effect'], 'NONE')
        self.assertEqual(a['usage_effect'], 'NONE')
        self.assertEqual(Path(self.db.path).read_bytes(), before)
        self.assertEqual(len(list((self.root/'state/opportunity-trials').glob('*.json'))),1)
        from pti.opportunity_intelligence import list_opportunities
        item = list_opportunities(self.root)['items'][0]
        self.assertEqual(item['trial_observation']['comparison']['decision'], 'COEXIST')
        self.assertEqual(item['next_action'], 'ACTIVATION_RECOMMENDED')
        # Candidate-specific/manual contracts use the same verified journal.
        # Their measured rejection must also finish the pending recommendation.
        receipt.update(outcome='MARGINAL', observed_at='2026-10-05T00:00:00Z')
        receipt['comparison'].update(decision='NO_ACTION', net_value='No net gain over the competent baseline')
        (self.root/'marginal.json').write_text(json.dumps(receipt), encoding='utf-8')
        record_trial(self.root,self.db,7,None,self.spec.source_pin,'marginal.json')
        item=list_opportunities(self.root,include_no_action=True)['items'][0]
        self.assertEqual(item['next_action'],'NO_ACTION')
        self.assertTrue(item['history_only']);self.assertFalse(item['reconsiderable'])
        self.assertEqual(Path(self.db.path).read_bytes(),before)
        # The same measured rejection cannot close a different core path.
        receipt.update(tested_capability='SCOPED_PREVIEW',tested_path='selected-corpus-preview',
                       capability_type='ADDITIVE',untested_paths=['full-catalog-distribution'],
                       observed_at='2026-10-05T01:00:00Z')
        (self.root/'scoped.json').write_text(json.dumps(receipt),encoding='utf-8')
        record_trial(self.root,self.db,7,None,self.spec.source_pin,'scoped.json')
        item=list_opportunities(self.root,include_no_action=True)['items'][0]
        self.assertEqual(item['next_action'],'RECOMPARE')
        self.assertFalse(item['history_only']);self.assertTrue(item['history_reason']['reconsiderable'])
        self.assertEqual(item['history_reason']['reason'],'CORE_PATH_UNTESTED')
        newer = opportunity()
        newer['source']['revision'] = 'c'*40
        newer['observed_at'] = '2026-10-06T00:00:00Z'
        record_opportunity(self.root,newer)
        self.assertIsNone(list_opportunities(self.root)['items'][0]['trial_observation'])


class AutoTrialTests(unittest.TestCase):
    setUp = ProactiveTrialTests.setUp

    def test_unsupported_preparation_does_not_starve_multiple_trials_and_budget_stops_batch(self):
        from pti.autonomous_trial import run_auto_trial
        unsupported={'status':'PREPARATION_UNAVAILABLE','trials_run':0,'items':[],'skipped':[
                     {'opportunity_id':'blocked','reason':'PREPARATION_UNAVAILABLE'}],
                     'preparation':{'status':'PREPARATION_UNAVAILABLE','preparation_invoked':True}}
        executed={'status':'COMPLETED','trials_run':1,'items':[{'outcome':'MARGINAL'}],'skipped':[]}
        with patch('pti.autonomous_trial._run_auto_trial_one',side_effect=[unsupported,executed,executed]) as worker:
            batch=run_auto_trial(self.root,self.db,max_trials=2,max_preparations=3)
        self.assertEqual(worker.call_count,3)
        self.assertEqual(batch['trials_run'],2)
        self.assertTrue(batch['budget_stop'])
        self.assertFalse(any(x.get('activation') for x in batch['items']))
        self.assertEqual(batch['status'],'COMPLETED')
        self.assertIn('blocked',worker.call_args_list[1].kwargs['excluded'])
        with patch('pti.autonomous_trial._run_auto_trial_one',return_value={
                'status':'RUNTIME_UNAVAILABLE','infrastructure_failure':True,'trials_run':0,'items':[],'skipped':[]}) as worker:
            failed=run_auto_trial(self.root,self.db)
        self.assertTrue(failed['infrastructure_failure']);self.assertEqual(worker.call_count,1)

    def prepare(self):
        from pti.execution_adapter import plan_digest
        from pti.opportunity_intelligence import OPPORTUNITY_FIELDS
        # Low attention is a notification choice, not a trial eligibility gate.
        from datetime import datetime,timedelta
        later=(datetime.fromisoformat(self.op['observed_at'].replace('Z','+00:00'))+timedelta(seconds=1)).isoformat()
        self.op=record_opportunity(self.root,{k:self.op[k] for k in OPPORTUNITY_FIELDS} | {
            'attention':False,'observed_at':later})
        self.review['opportunity_digest']=self.op['evidence_digest']
        self.plan = {'execution': self.spec.to_dict(), 'target_capability': 'WEB_TEXT_EXTRACTION',
                     'evaluation': {'kind': 'BOUNDED_EXACT_TEXT_TRANSFORM', 'input_text': 'public fixture',
                                    'expected_output': 'article facts', 'baseline_output': 'navigation article facts'}}
        directory = self.root/'state/secure_execution/plans'
        directory.mkdir(parents=True)
        self.review.update(automatic_trial=True, input_scope='PUBLIC_SYNTHETIC', run_id=12,
                           plan_digest=plan_digest(self.plan),
                           comparison={'incumbent':'Direct extraction', 'challenger':'a/b',
                                       'decision':'COEXIST', 'net_value':'Bounded article cleanup',
                                       'migration_cost':'One optional adapter', 'rollback':'KEEP_INCUMBENT_UNCHANGED',
                                       'evidence':'Frozen public fixture and observed outputs'})
        (directory/'repo-7.json').write_text(json.dumps(self.plan))
        (directory/'repo-7.trial.json').write_text(json.dumps(self.review))

    def test_actual_permissions_and_resource_bounds_veto_auto_execution(self):
        from pti.autonomous_trial import automatic_admission
        self.prepare()
        self.assertTrue(automatic_admission(self.spec, self.review, {})['trial_eligible'])
        for changes in ({'credential_requirements':['DEEPSEEK_API_KEY']}, {'data_sensitivity':'SENSITIVE'},
                        {'privilege':'ADMIN'}, {'host_access':'SENSITIVE_HOST_ACCESS'},
                        {'execution_mode':'PERSISTENT_SERVICE'}, {'lifecycle_policy':'REVIEWED_BUILD_ONLY'},
                        {'build_command':['node','unrestricted-network-build.js']},
                        {'network_policy':'PUBLIC_EGRESS','network_purpose':'Unbounded public requests'},
                        {'memory_mb':1024}, {'cpus':2}):
            with self.subTest(changes=changes):
                self.assertFalse(automatic_admission(contract(**changes),self.review,{})['trial_eligible'])
        self.assertFalse(automatic_admission(self.spec,self.review,{'human_gate':True})['trial_eligible'])

    def test_cycle_trial_and_replay_are_one_shot_with_no_adoption_or_usage_writes(self):
        from pti.autonomous_trial import run_auto_trial
        self.prepare()
        before = Path(self.db.path).read_bytes()
        result = {'trial_origin':'OPPORTUNITY', 'opportunity_digest':self.op['evidence_digest'],
                  'execution_contract':self.spec.to_dict(), 'execution_contract_digest':_digest(self.spec.to_dict()),
                  'cleanup':'CONTAINER_DESTROYED','artifact_cleanup':'REMOVED',
                  'filesystem_input_unchanged':True,'exit_code':0,'outputs':{'result.txt':'article facts'}}
        with patch('pti.autonomous_trial.prepare_trial_runtime'), patch('pti.autonomous_trial.run_trial',
                  return_value=({'trial_eligible':True},result)) as execute:
            first = run_auto_trial(self.root,self.db,'2026-10-07T00:00:00Z')
            repeat = run_auto_trial(self.root,self.db,'2026-10-07T01:00:00Z')
        self.assertEqual(first['trials_run'],1)
        self.assertEqual(first['items'][0]['outcome'],'USEFUL_DELTA')
        self.assertEqual(repeat['trials_run'],0)
        self.assertEqual(execute.call_count,1)
        self.assertEqual(Path(self.db.path).read_bytes(),before)
        from pti.opportunity_intelligence import list_opportunities
        self.assertEqual(list_opportunities(self.root,include_no_action=True)['items'][0]['next_action'],'ACTIVATION_RECOMMENDED')
        # A completed execution with failed fact retention is not adoptable.
        receipt=json.loads(next((self.root/'state/automatic-trials').glob('*.receipt.json')).read_text())
        self.assertEqual(receipt['admission']['activation_eligible'],False)

    def test_runtime_failure_retries_after_backoff_without_candidate_failure(self):
        from pti.autonomous_trial import run_auto_trial
        from pti.common_runtime import RuntimeUnavailable
        self.prepare()
        with patch('pti.autonomous_trial.prepare_trial_runtime',side_effect=RuntimeUnavailable('offline')) as runtime, \
             patch('pti.autonomous_trial.run_trial') as execute:
            first=run_auto_trial(self.root,self.db,'2026-10-07T00:00:00Z')
            run_auto_trial(self.root,self.db,'2026-10-07T01:00:00Z')
            run_auto_trial(self.root,self.db,'2026-10-07T05:00:00Z')
        self.assertEqual(first['items'][0]['status'],'RUNTIME_UNAVAILABLE')
        from pti.opportunity_intelligence import list_opportunities
        self.assertEqual(list_opportunities(self.root,include_no_action=True)['items'][0]['next_action'],'RUNTIME_UNAVAILABLE')
        self.assertEqual(runtime.call_count,2)
        execute.assert_not_called()
        self.assertFalse((self.root/'state/opportunity-trials').exists())
        with patch('pti.autonomous_trial.prepare_trial_runtime'), patch('pti.autonomous_trial.run_trial',
                   return_value=({}, {'phase':'BUILD','timed_out':True})):
            build=run_auto_trial(self.root,self.db,'2026-10-07T10:00:00Z')
        self.assertEqual(build['trials_run'],0)
        self.assertEqual(build['items'][0]['status'],'RUNTIME_UNAVAILABLE')
        self.assertFalse((self.root/'state/opportunity-trials').exists())

    def test_stale_or_changed_plan_and_independent_gate_never_reach_runtime(self):
        from pti.autonomous_trial import run_auto_trial
        from pti.policy_facts import set_policy_facts
        self.prepare()
        with patch('pti.autonomous_trial.prepare_trial_runtime') as runtime:
            set_policy_facts(self.db,7,{'credential_requirements':['DEEPSEEK_API_KEY']},'independent-review')
            self.assertEqual(run_auto_trial(self.root,self.db)['trials_run'],0)
            runtime.assert_not_called()
        from pti.dashboard_read_model import DashboardReadModel
        item = DashboardReadModel(self.root).capabilities()[0]
        self.assertEqual(item['human_category'], 'HUMAN_DECISION')
        self.assertEqual(item['decision_kind'], 'PERMISSION_REVIEW')
        self.assertTrue(item['human_action_required'])
        self.assertFalse(item['runnable'])
        # A reviewed plan is required even if an advisory opportunity says low risk.
        (self.root/'state/secure_execution/plans/repo-7.json').write_text(json.dumps(self.plan | {
            'evaluation':self.plan['evaluation'] | {'input_text':'changed input'}}))
        with patch('pti.autonomous_trial.run_trial') as execute:
            self.assertEqual(run_auto_trial(self.root,self.db)['trials_run'],0)
            execute.assert_not_called()


class RenewalTests(unittest.TestCase):
    def test_failed_trial_cannot_justify_replacement_or_retirement(self):
        from pti.capability_renewal import validate_comparison
        data = {'incumbent':'Current', 'challenger':'New', 'decision':'REPLACE',
                'net_value':'Unproven', 'migration_cost':'Unknown', 'rollback':'Keep old', 'evidence':'Failed'}
        with self.assertRaises(ValueError): validate_comparison(data,'UNKNOWN')
        with self.assertRaises(ValueError): validate_comparison(data,'USEFUL_DELTA','TRIAL_FAILED')
        data['decision'] = 'RETIRE_RECOMMENDED'
        with self.assertRaises(ValueError): validate_comparison(data,'UNKNOWN')
        data['decision'] = 'KEEP_CURRENT'
        validate_comparison(data,'UNKNOWN')

    def test_overlap_can_request_improvement_trial_without_registering_fake_capability(self):
        from pti.opportunity_intelligence import list_opportunities
        with tempfile.TemporaryDirectory() as d:
            data = opportunity()
            data['renewal'] = {'incumbent':{'kind':'WORKFLOW', 'id':None, 'name':'Existing PDF workflow',
                                           'evidence':'Bundled PDF toolchain currently callable'},
                               'change':'IMPROVEMENT', 'dimensions':{'quality':'Compare exact text and position'},
                               'migration_cost':'One optional wrapper', 'pace':'FAST',
                               'signals':[{'kind':'COMPATIBILITY_DRIFT', 'evidence':'Observed native runtime mismatch'}]}
            record_opportunity(Path(d), data)
            item = list_opportunities(Path(d))['items'][0]
            self.assertEqual(item['next_action'], 'TRIAL_RECOMMENDED')
            self.assertEqual(item['renewal']['change'], 'IMPROVEMENT')
            self.assertTrue(item['renewal_reassessment']['reassess'])
            self.assertFalse(item['renewal_reassessment']['automatic_upgrade'])
            data['renewal']['pace'] = []
            with self.assertRaises(ValueError): record_opportunity(Path(d), data)

    def test_freshness_requests_reassessment_not_obsolete_and_stable_age_is_not_failure(self):
        from pti.capability_renewal import reassessment
        now = '2026-10-05T00:00:00Z'
        fast = reassessment('FAST', '2025-10-01T00:00:00Z', [], now)
        stable = reassessment('STABLE', '2020-10-01T00:00:00Z', [], now)
        self.assertTrue(fast['reassess'])
        self.assertFalse(stable['reassess'])
        self.assertFalse(fast['obsolete'])
        native = reassessment('STABLE', None, [{'kind':'MODEL_NATIVE_SUBSUMPTION',
                              'evidence':'Official platform release plus current workflow comparison'}], now)
        self.assertTrue(native['reassess'])
        self.assertFalse(native['obsolete'])

    def test_deprecation_commit_queues_existing_keep_fresh_review(self):
        from pti.upstream_intelligence import Fingerprint, classify_change
        old = Fingerprint('a'*40, 'v1', None, 'same', None, None)
        new = Fingerprint('b'*40, 'v1', None, 'same', None, None,
                          commit_message='Deprecated in favor of successor implementation')
        result = classify_change(old,new,'USED')
        self.assertTrue(result['queue_review'])


if __name__ == '__main__':
    unittest.main()
