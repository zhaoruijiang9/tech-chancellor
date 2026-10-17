import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pti.host_bridge import host_task, resume_task
import test_capability_routing as routing_fixture


class HostBridgeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = routing_fixture.CapabilityRoutingTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.artifact = self.root/'user_artifacts/delivery.md'
        self.artifact.parent.mkdir()

    def start(self, **kwargs):
        return host_task(self.root, task_key='current-host-task', goal='Convert selected HTML to Markdown',
            selected_files=[self.fixture.input], delivery_intent='markdown', input_scope='PUBLIC', **kwargs)

    def test_native_selected_pdf_to_paraphrased_delivery_and_replay_without_internal_json(self):
        paper = self.root.parent/(self.root.name+'-selected.pdf')
        paper.write_bytes(b'%PDF-1.7\nselected source')
        self.addCleanup(paper.unlink)
        kwargs = dict(task_key='paper-reading',goal='Continue guided reading, without additional searching',
            selected_files=[paper],delivery_intent='guided paper reading')
        producer=Mock(return_value={'observation':'B adsorbs more but selects less'})
        def deliver(result):
            self.assertIn('observation',result)
            self.artifact.write_text('Capacity and selectivity measure different things.')
        with host_task(self.root,**kwargs) as task:
            self.assertEqual(task.route['decision'],'MODEL_NATIVE')
            task.run_native(producer)
            task.consume(deliver,artifact=self.artifact,benefit='Source observation used in the guide.')
        self.assertTrue(task.consumption['native_consumption_recorded'])
        self.assertFalse(task.consumption['usage_recorded'])
        self.assertEqual(self.fixture.db.list_capability_invocations(),[])
        callback=Mock(side_effect=AssertionError('must not repeat completed consumption'))
        with resume_task(self.root,task.handle) as replay:
            replay.run_native(producer)
            replay.consume(callback,artifact=self.artifact,benefit='Source observation used in the guide.')
        self.assertTrue(replay.consumption['replayed'])
        producer.assert_called_once_with(paper)
        self.assertEqual(list((self.root/'state/public-inputs').glob('*.pdf')),[])
        self.artifact.write_text('Changed delivery')
        with self.assertRaises(ValueError):
            with resume_task(self.root,task.handle) as replay:
                replay.consume(callback,artifact=self.artifact,benefit='Source observation used in the guide.')

    def test_external_consumption_is_distinct_from_gain_and_changes_same_goal_route(self):
        def deliver(result):
            self.assertIn('Release',result)
            self.artifact.write_text('The release retains its documented scope; no practical gain.')
        with patch('pti.execution_adapter.transform_text',side_effect=self.fixture.output) as caller:
            with self.start() as task:
                self.assertFalse(task.execution['usage_recorded'])
                task.consume(deliver,artifact=self.artifact,effect='USED_NO_GAIN',benefit='Result used; did not improve the task.')
            with resume_task(self.root,task.handle) as replay:
                replay.consume(Mock(side_effect=AssertionError('replayed sink')),artifact=self.artifact,
                    effect='USED_NO_GAIN',benefit='Result used; did not improve the task.')
            caller.assert_called_once()
            with host_task(self.root,task_key='next-request',goal='Convert selected HTML to Markdown',
                    selected_files=[self.fixture.input],delivery_intent='markdown',input_scope='PUBLIC') as next_task:
                self.assertEqual(next_task.route['decision'],'MODEL_NATIVE')
            caller.assert_called_once()
        rows=self.fixture.db.list_capability_invocations()
        self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]['success'],rows[0]['material_use']),(1,1))
        self.assertEqual(json.loads(rows[0]['downstream_effect_json'])['outcome'],'NONE')
        self.assertNotEqual(self.fixture.db.get_activation(7)['real_use_outcome'],'USED_SUCCESSFULLY')
        self.assertTrue(replay.consumption['replayed'])

    def test_execution_or_failed_downstream_never_records_consumption(self):
        with patch('pti.execution_adapter.transform_text',side_effect=self.fixture.output) as caller:
            with self.start() as task: pass
            with self.assertRaises(RuntimeError):
                with resume_task(self.root,task.handle) as interrupted:
                    interrupted.consume(Mock(side_effect=RuntimeError('delivery failed')),
                        artifact=self.artifact,benefit='Not completed')
            self.assertEqual(self.fixture.db.list_capability_invocations(),[])
            def deliver(result):self.artifact.write_text('A real downstream interpretation of the result.')
            with patch('pti.storage.Database.record_real_use',side_effect=OSError('projection interrupted')):
                with self.assertRaises(OSError):
                    with resume_task(self.root,task.handle) as interrupted:
                        interrupted.consume(deliver,artifact=self.artifact,effect='USED_HELPFUL',benefit='Used in delivery')
            with resume_task(self.root,task.handle) as recovered:
                recovered.consume(Mock(side_effect=AssertionError('sink already completed')),artifact=self.artifact,
                    effect='USED_HELPFUL',benefit='Used in delivery')
            caller.assert_called_once()
        self.assertEqual(len(self.fixture.db.list_capability_invocations()),1)
        self.assertEqual(self.fixture.db.get_activation(7)['activation_state'],'USED')

    def test_selected_scope_and_purpose_do_not_grant_external_or_protected_access(self):
        with self.assertRaises(ValueError):self.start(purpose='SMOKE')
        with self.assertRaises(ValueError):self.start(permissions=['paid_api'])
        with patch('pti.execution_adapter.transform_text') as caller:
            with host_task(self.root,task_key='local-only',goal='Convert HTML to Markdown',
                    selected_files=[self.fixture.input],delivery_intent='markdown') as task:
                self.assertIsNone(task.route['capability'])
            caller.assert_not_called()
        config=self.root/'state/protected_roots.local.json'
        config.write_text(json.dumps({'version':1,'protected_roots':[str(self.fixture.input)]}))
        with patch('pathlib.Path.read_bytes') as reader, self.assertRaises(ValueError):self.start()
        reader.assert_not_called()
        config.unlink()
        selected=self.root/'user_artifacts/selected.md';selected.write_text('Read-only selected input')
        with host_task(self.root,task_key='read-only',goal='Read selected notes',selected_files=[selected]) as task:
            task.run_native(lambda path:path.read_text())
            callback=Mock()
            with self.assertRaises(ValueError):task.consume(callback,artifact=selected,benefit='Cannot overwrite input')
            callback.assert_not_called()

    def test_method_and_none_routes_keep_native_result_separate_from_external_use(self):
        store=self.fixture.store
        store.upsert_method('BMAD_VERIFICATION_LOOP','github:7','Verification','method')
        for kind in ('WORKFLOW_MECHANISM','VERIFIED_USE'):
            store.record_method_evidence('BMAD_VERIFICATION_LOOP',kind,'existing-proof','verified',True)
        policy=self.root/'docs/CAPABILITY_FLOW.md'
        policy.parent.mkdir(exist_ok=True);policy.write_text('Verify actual behavior')
        with host_task(self.root,task_key='implementation',goal='Implement a change',needs_verification=True) as task:
            self.assertEqual(task.route['decision'],'USE_ADOPTED_METHOD')
            task.run_native(lambda selected:{'verified':'focused behavior and integration'})
            task.consume(lambda result:self.artifact.write_text('Implementation verified against actual behavior'),
                artifact=self.artifact,effect='UNKNOWN_EFFECT',benefit='Verification consumed; benefit unmeasured',
                methods_applied=['BMAD_VERIFICATION_LOOP'])
        self.assertFalse(task.consumption['usage_recorded'])
        with host_task(self.root,task_key='unmatched',goal='An unspecified need') as unmatched:
            self.assertEqual(unmatched.route['decision'],'NO_RELEVANT_CAPABILITY')
        self.assertEqual(self.fixture.db.list_capability_invocations(),[])

    def test_structured_result_can_be_consumed_without_verbatim_copy(self):
        config=self.root/'config/capability_consumers.json'
        values=json.loads(config.read_text());values['bindings'][0].update(adapter_type='BOUNDED_SCOPED',
            invoke_entrypoint='pti.capability_invocation.invoke_scoped',accepted_inputs=['PUBLIC_JSON_FILE'],
            structured_outputs=['VERIFIED_SKILL_STACK'])
        config.write_text(json.dumps(values))
        self.fixture.input=self.fixture.input.with_suffix('.json');self.fixture.input.write_text('{"query":"research"}')
        def output(*args,**kwargs):
            result=self.fixture.output()
            return result
        # The existing wrapper serializes JSON as text; the host receives the parsed result.
        def structured(*args,**kwargs):
            result=output()
            import hashlib
            path=Path(result['output_path']);path.write_text('{"matched":3,"excluded":2}')
            receipt=Path(result['receipt_path']);value=json.loads(receipt.read_text())
            value['output_sha256']=hashlib.sha256(path.read_text().encode()).hexdigest()
            receipt.write_text(json.dumps(value));return result
        with patch('pti.capability_invocation.invoke_scoped',side_effect=structured):
            with host_task(self.root,task_key='structured',goal='Compose verified skills',
                    selected_files=[self.fixture.input],input_scope='PUBLIC',delivery_intent='verified skill stack') as task:
                task.consume(lambda result:self.artifact.write_text(f"Kept {result['matched']} useful items."),
                    artifact=self.artifact,effect='USED_PARTIAL',benefit='Structured selection used downstream')
        self.assertTrue(task.consumption['usage_recorded'])
        self.assertEqual(len(self.fixture.db.list_capability_invocations()),1)
