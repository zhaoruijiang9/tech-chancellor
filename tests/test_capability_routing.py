import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.capability_routing import route_task, execute_task, record_consumption
import test_activation_worker as legacy


class NativeHistoryCompatibilityTests(unittest.TestCase):
    def test_previous_native_receipt_remains_replayable_and_binding_checked(self):
        from pti.capability_routing import _digest, _text_digest, _native_feedback
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            paper=root/'selected.pdf';paper.write_bytes(b'%PDF-1.7 selected')
            task={'task_id':'historical-reading','task_class':'paper_reading','purpose':'PROJECT_WORK',
                  'problem':'Read the selected paper','desired_output':'GUIDED_PAPER_READING',
                  'native_input':str(paper),'input_authorization':'USER_SELECTED_LOCAL_READ_ONLY',
                  'model_native_sufficient':True}
            execution=execute_task(root,task)
            source=root/'state/capability-use/previous-source.json'
            source.write_text(json.dumps({'source_sha256':execution['input']['sha256'],'pages':[]}))
            artifact=root/'user_artifacts/previous-guide.md';artifact.parent.mkdir()
            artifact.write_text('Previously delivered interpretation')
            evidence=root/'state/capability-use/previous-consumption.json'
            value={'execution_receipt':execution['execution_receipt'],'native_result':str(source.relative_to(root)),
                   'artifact':str(artifact.relative_to(root)),'outcome':'UNKNOWN','benefit':'Previously consumed'}
            evidence.write_text(json.dumps(value))
            with self.assertRaisesRegex(ValueError,'REQUIRES_HOST_BRIDGE'):record_consumption(root,evidence)
            body={'delivery':'HOST_LOCAL_PDF_READING','task_class':'paper_reading','task_run_id':execution['task_run_id'],
                  'input':execution['input'],'native_result':value['native_result'],'native_result_sha256':_text_digest(source),
                  'downstream':{'artifact':value['artifact'],'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()},
                  'outcome':'UNKNOWN','benefit':value['benefit'],'consumed_fragments':[],
                  'basis':'Host-observed source-to-delivery consumption; not proof of user learning or comparative gain.'}
            body['evidence_digest']=_digest(body)
            receipt=root/'state/capability-use'/('native-'+execution['task_run_id']+'.consumed.json')
            receipt.write_text(json.dumps(body,ensure_ascii=False,indent=2),encoding='utf-8')
            before=(receipt.read_bytes(),receipt.stat().st_mtime_ns)
            self.assertTrue(record_consumption(root,evidence)['replayed'])
            self.assertEqual(before,(receipt.read_bytes(),receipt.stat().st_mtime_ns))
            self.assertIsNotNone(_native_feedback(root))
            artifact.write_text('Modified history')
            with self.assertRaises(ValueError):record_consumption(root,evidence)
            self.assertIsNone(_native_feedback(root))
            self.assertFalse((root/'state/intelligence.db').exists())


class CapabilityRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db, self.store = legacy.ActivationWorkerTests().setup_candidate(self.root)
        self.store.upsert_capability('DOCUMENT_TEXT_PROCESSING', 'Text', 'Public HTML to Markdown')
        self.store.link_implementation_capability('impl:example/skill-index', 'DOCUMENT_TEXT_PROCESSING', 'COMPLEMENT', 'qualified')
        for kind, identifier in [('IMPLEMENTATION', 'impl:example/skill-index'), ('CAPABILITY', 'DOCUMENT_TEXT_PROCESSING')]:
            self.store.set_personal_state(kind, identifier, 'AVAILABLE', 'qualified')
        self.db.upsert_activation({'github_repository_id':7,'activation_tier':'TIER_2_LOW_PRIVILEGE_LOCAL_TOOL',
            'activation_state':'TRIAL_ENABLED','evidence_maturity':'TESTED','pinned_version':'b'*40,
            'static_analysis_status':'PASS','isolated_test_status':'PASS','trial_status':'ENABLED_CONTROLLED',
            'rollback_status':'READY','notes':'Unit fixture, not production usage'})
        pointer = self.root/'managed_capabilities/repo-7/active.json'
        pointer.parent.mkdir(parents=True)
        pointer.write_text(json.dumps({'sha':'b'*40,'activation_job_id':1}))
        config=self.root/'config/capability_consumers.json'
        config.parent.mkdir(exist_ok=True)
        config.write_text(json.dumps({'bindings':[{'capability_id':'DOCUMENT_TEXT_PROCESSING',
            'implementation_id':'impl:example/skill-index','consumer':'PROJECT_DOCUMENT_PROCESSING',
            'adapter_type':'BOUNDED_TEXT_TRANSFORM','invoke_entrypoint':'pti.execution_adapter.transform_text',
            'accepted_inputs':['PUBLIC_HTML_FILE'],'structured_outputs':['MARKDOWN_DOCUMENT'],
            'when_to_use':'Preserve structured public documentation'}]}))
        self.input=self.root/'state/public-inputs/release.html'
        self.input.parent.mkdir(parents=True)
        self.input.write_bytes(b'<h1>Release</h1>\r\n<ul><li>Scope retained</li></ul>\r\n')
        self.task={'task_id':'document-delivery','task_class':'documentation','purpose':'PROJECT_WORK',
                   'problem':'Convert structured public documentation to Markdown for delivery',
                   'input_path':str(self.input.relative_to(self.root)), 'desired_output':'MARKDOWN_DOCUMENT'}

    def output(self, *args, **kwargs):
        out=self.root/'reports/text-transforms/one.txt'
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text('# Release\n\n- Scope retained\n',encoding='utf-8')
        receipt=out.with_suffix('.json')
        receipt.write_text(json.dumps({'input_path':str(self.input.relative_to(self.root)),
            'input_sha256':hashlib.sha256(self.input.read_text(encoding='utf-8').encode()).hexdigest(),
            'source_pin':'b'*40,'output_path':str(out),
            'output_sha256':hashlib.sha256(out.read_text(encoding='utf-8').encode()).hexdigest()}))
        return {'output_path':str(out),'receipt_path':str(receipt),'usage_recorded':False}

    def consume(self, execution):
        delivery=self.root/'reports/release.md'
        delivery.write_text('Published documentation:\n\n# Release\n\n- Scope retained\n')
        evidence=self.root/'state/capability-use/consumption.json'
        evidence.write_text(json.dumps({'execution_receipt':execution['execution_receipt'],
            'artifact':str(delivery.relative_to(self.root)), 'benefit':'Preserved structure in delivered documentation',
            'outcome':'USEFUL', 'methods_applied':[]}))
        return evidence

    def test_task_fit_native_preference_and_method_applicability(self):
        self.assertEqual(route_task(self.root,self.task)['decision'],'USE_EXISTING_CAPABILITY')
        self.assertEqual(route_task(self.root,{**self.task,'model_native_sufficient':True})['decision'],'MODEL_NATIVE')
        self.assertIsNone(route_task(self.root,{'problem':'What is two plus two?'})['capability'])
        self.assertIsNone(route_task(self.root,{'problem':'No HTML to Markdown conversion required.'})['capability'])
        for method in ('BMAD_VERIFICATION_LOOP','EVIDENCE_CONDITIONED_SYNTHESIS'):
            self.store.upsert_method(method,'github:7',method,'method')
            for kind in ('WORKFLOW_MECHANISM','VERIFIED_USE'):
                self.store.record_method_evidence(method,kind,'existing-proof','verified',True)
        self.assertEqual(route_task(self.root,{'problem':'A factual lookup'})['methods'],[])
        self.assertEqual(route_task(self.root,{'problem':'一个普通事实查询；无需变更实现，无冲突证据'})['methods'],[])
        self.assertEqual([m['method_id'] for m in route_task(self.root,{'problem':'Implement a change','needs_verification':True})['methods']],['BMAD_VERIFICATION_LOOP'])
        self.assertEqual([m['method_id'] for m in route_task(self.root,{'problem':'Decide between interpretations','conflicting_evidence':True})['methods']],['EVIDENCE_CONDITIONED_SYNTHESIS'])
        method_task={'task_id':'method-delivery','task_class':'implementation','purpose':'PROJECT_WORK',
                     'problem':'Implement a change','needs_verification':True}
        execution=execute_task(self.root,method_task)
        self.assertFalse(execution['usage_recorded'])
        policy=self.root/'docs/CAPABILITY_FLOW.md'
        policy.parent.mkdir()
        policy.write_text('Verify focused behavior and the final integration before claiming completion.')
        delivery=self.root/'reports/verification.md'
        delivery.parent.mkdir()
        delivery.write_text('Implemented the change; verified the intended behavior and integration.')
        evidence=self.root/'state/capability-use/method-consumption.json'
        consumption={'execution_receipt':execution['execution_receipt'],'artifact':'reports/verification.md',
            'benefit':'Verified delivery through the selected method','outcome':'USEFUL',
            'methods_applied':['EVIDENCE_CONDITIONED_SYNTHESIS']}
        evidence.write_text(json.dumps(consumption))
        with self.assertRaises(ValueError):record_consumption(self.root,evidence)
        consumption['methods_applied']=['BMAD_VERIFICATION_LOOP']
        evidence.write_text(json.dumps(consumption))
        self.assertEqual(record_consumption(self.root,evidence)['methods_recorded'],['BMAD_VERIFICATION_LOOP'])
        before=self.store.get_method('BMAD_VERIFICATION_LOOP')['evidence']
        record_consumption(self.root,evidence)
        self.assertEqual(before,self.store.get_method('BMAD_VERIFICATION_LOOP')['evidence'])
        self.assertEqual(self.db.get_activation(7)['activation_state'],'TRIAL_ENABLED')

    def test_scoped_used_projection_does_not_claim_other_repository_slices(self):
        from pti.capability_intelligence import project_activation_state
        self.store.upsert_implementation('impl:example/skill-index#state','github:7','State','TOOL_OR_WORKFLOW')
        self.store.upsert_capability('STATE_QUERY','State','A distinct verified slice')
        self.store.link_implementation_capability('impl:example/skill-index#state','STATE_QUERY','NEW_CAPABILITY','functional')
        self.store.set_personal_state('IMPLEMENTATION','impl:example/skill-index#state','AVAILABLE','functional')
        self.store.set_personal_state('CAPABILITY','STATE_QUERY','AVAILABLE','functional')
        self.db.record_real_use(7,'test project','state-query','USED_SUCCESSFULLY','isolated unit fixture',
            real_task_evidence=True,implementation_id='impl:example/skill-index#state')
        self.assertIn('USED',{s['state'] for s in self.store.get_capability('STATE_QUERY')['personal_states']})
        self.assertNotIn('USED',{s['state'] for s in self.store.get_capability('DOCUMENT_TEXT_PROCESSING')['personal_states']})

    def test_execution_only_and_smoke_cannot_promote_but_delivery_can_idempotently(self):
        with patch('pti.execution_adapter.transform_text',side_effect=self.output) as caller:
            execution=execute_task(self.root,self.task)
            self.assertFalse(execution['usage_recorded'])
            self.assertEqual(self.db.get_activation(7)['activation_state'],'TRIAL_ENABLED')
            replay=execute_task(self.root,self.task)
            self.assertEqual(execution['execution_receipt'],replay['execution_receipt'])
            self.assertEqual(caller.call_count,1)
        evidence=self.consume(execution)
        result=record_consumption(self.root,evidence)
        self.assertTrue(result['usage_recorded'])
        self.assertEqual(self.db.get_activation(7)['activation_state'],'USED')
        before=self.db.list_capability_invocations()
        record_consumption(self.root,evidence)
        self.assertEqual(before,self.db.list_capability_invocations())
        with patch('pti.execution_adapter.transform_text',side_effect=self.output):
            smoke=execute_task(self.root,{**self.task,'task_id':'smoke','purpose':'SMOKE'})
        with self.assertRaises(ValueError):record_consumption(self.root,self.consume(smoke))

    def test_absent_consumption_or_changed_output_never_promotes(self):
        with patch('pti.execution_adapter.transform_text',side_effect=self.output):
            execution=execute_task(self.root,self.task)
        evidence=self.consume(execution)
        (self.root/'reports/release.md').write_text('No converted output here.')
        with self.assertRaises(ValueError):record_consumption(self.root,evidence)
        self.consume(execution)
        (self.root/'reports/text-transforms/one.txt').write_text('Changed after execution')
        with self.assertRaises(ValueError):record_consumption(self.root,evidence)
        self.assertEqual(self.db.get_activation(7)['activation_state'],'TRIAL_ENABLED')

    def test_scoped_public_json_real_consumption_and_replay(self):
        config=self.root/'config/capability_consumers.json'
        value=json.loads(config.read_text())
        value['bindings'][0].update(adapter_type='BOUNDED_SCOPED',
            invoke_entrypoint='pti.capability_invocation.invoke_scoped',
            accepted_inputs=['PUBLIC_JSON_FILE'],structured_outputs=['VERIFIED_SKILL_STACK'])
        config.write_text(json.dumps(value))
        self.input=self.input.with_suffix('.json')
        self.input.write_text('{"query":"network analysis"}')
        task={**self.task,'input_path':str(self.input.relative_to(self.root)),
              'desired_output':'VERIFIED_SKILL_STACK'}
        with patch('pti.capability_invocation.invoke_scoped',side_effect=self.output):
            execution=execute_task(self.root,task)
        self.assertEqual(self.db.get_activation(7)['activation_state'],'TRIAL_ENABLED')
        evidence=self.consume(execution)
        self.assertTrue(record_consumption(self.root,evidence)['usage_recorded'])
        before=self.db.list_capability_invocations()
        self.assertTrue(record_consumption(self.root,evidence)['replayed'])
        self.assertEqual(before,self.db.list_capability_invocations())
