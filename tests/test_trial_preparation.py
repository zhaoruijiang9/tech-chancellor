import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.execution_adapter import evaluate_trial_result
from pti.secure_execution import SandboxRejected


def plan():
    return {'execution': {'contract_version': 2, 'sandbox_backend': 'DOCKER_WSL2_LINUX',
        'sandbox_image': 'node@sha256:'+'a'*64, 'source_pin': 'b'*40, 'runtime_type': 'NODE',
        'runtime_ecosystem': 'NPM', 'dependency_mode': 'LOCKED', 'build_network_policy': 'BUILD_ONLY',
        'command': ['node','/home/node/build/runner.js'], 'expected_outputs': ['result.txt']},
        'target_capability': 'DOCUMENT_TEXT_PROCESSING', 'evaluation': {
            'kind':'BOUNDED_TEXT_COMPRESSION', 'input_text':
            'Version 1 is superseded by version 2. Do not deploy version 1. Article facts. '*8,
            'required_facts':['Article facts'], 'minimum_reduction':0.1}}


class TrialPreparationTests(unittest.TestCase):
    def test_additive_ownership_does_not_require_baseline_victory_but_needs_functional_evidence(self):
        from pti.trial_semantics import adoption_allowed
        e={'outcome':'IMPROVED','capability_type':'ADDITIVE','functional':{
            'status':'COMPLETE','passed':True,'baseline_coverage':'ABSENT',
            'unique_capability':'Persistent typed change-state query',
            'cost_acceptable':True,'output_sha256':'a'*64}}
        self.assertTrue(adoption_allowed(e))
        self.assertFalse(adoption_allowed(e | {'capability_type':'REPLACEMENT'}))
        for changes in ({'passed':False},{'status':'UNKNOWN'},{'baseline_coverage':'EXACT'},
                        {'unique_capability':''},{'cost_acceptable':False},{'output_sha256':''}):
            self.assertFalse(adoption_allowed(e | {'functional':e['functional'] | changes}))

    def test_length_and_literal_facts_cannot_prove_semantic_quality(self):
        result = {'exit_code':0, 'cleanup':'CONTAINER_DESTROYED', 'artifact_cleanup':'REMOVED',
                  'filesystem_input_unchanged':True, 'outputs':{'result.txt':'Article facts'}}
        _, evaluation = evaluate_trial_result(plan(),result)
        self.assertNotEqual(evaluation['outcome'],'IMPROVED')
        self.assertFalse(evaluation.get('adoption_allowed',False))

    def test_material_qualifier_loss_vetoes_model_gain_and_unknown_is_not_adoptable(self):
        from pti.trial_semantics import compare_text, adoption_allowed
        task = {'kind':'BOUNDED_TRANSFORM_COMPARISON','operation':'HTML_TO_MARKDOWN',
                'input_text':'<p>Version 1 is superseded by version 2. Do not deploy version 1.</p>',
                'baseline_output':'Version 1 is superseded by version 2. Do not deploy version 1.'}
        good = {'status':'COMPLETE','value':'USEFUL','material_loss':False,
                'gain':'Cleaner headings','reason':'Measured clearer structure','findings':[]}
        with tempfile.TemporaryDirectory() as directory:
            reviewer = unittest.mock.Mock()
            reviewer.runner_evidence={}
            reviewer.review_json.return_value=good
            lost = compare_text(Path(directory),task,'Version 1.',reviewer=reviewer)
            self.assertTrue(lost['material_loss'])
            self.assertFalse(adoption_allowed({'outcome':'IMPROVED','semantic':lost}))
            from pti.activation_worker import activate_completed_trial
            database=unittest.mock.Mock()
            with patch('pti.activation_worker.load_execution_plan',return_value=None):
                blocked=activate_completed_trial(Path(directory),database,7,{}, {'evaluation':{'semantic':lost}})
                self.assertEqual(blocked['status'],'NOT_ADOPTED')
                database.enqueue_activation.assert_not_called()
            # Important preserved evidence and list marker changes are not loss.
            preserved=task | {'input_text':'<ul><li>Use offline mode unless reviewed.</li></ul>',
                              'baseline_output':'• Use offline mode unless reviewed.'}
            good['findings']=[{'kind':'CAVEAT','source_quote':'Use offline mode unless reviewed.',
                'candidate_quote':'Use offline mode unless reviewed.','impact':'MATERIAL','loss':False,
                'reason':'Important restriction preserved'}]
            intact=compare_text(Path(directory),preserved,'* Use offline mode unless reviewed.',reviewer=reviewer)
            self.assertFalse(intact['material_loss'])
            self.assertTrue(adoption_allowed({'outcome':'IMPROVED','semantic':intact}))
            reviewer.review_json.side_effect=ValueError('provider unavailable')
            unknown=compare_text(Path(directory),task,task['baseline_output'],reviewer=reviewer)
            self.assertEqual(unknown['value'],'UNKNOWN')
            self.assertFalse(adoption_allowed({'outcome':'IMPROVED','semantic':unknown}))

    def test_preparation_gate_precedes_fetch_and_recipe_replay_never_reexecutes(self):
        from pti.trial_preparation import prepare_opportunity
        from test_proactive_trial_renewal import ProactiveTrialTests
        fixture=ProactiveTrialTests(); fixture.setUp()
        try:
            with patch('pti.trial_preparation.fetch_public') as fetch:
                op=fixture.op | {'risk':{'tier':3}}
                result=prepare_opportunity(fixture.root,fixture.db,op)
                self.assertEqual(result['status'],'NOT_AUTO_PREPARABLE')
                fetch.assert_not_called()
                import time
                stopped=prepare_opportunity(fixture.root,fixture.db,fixture.op,
                    budget={'remaining':0,'deadline':time.monotonic()+10})
                self.assertEqual(stopped['status'],'BUDGET_STOP')
                fetch.assert_not_called()
                from pti.execution_adapter import transform_text
                with self.assertRaises(SandboxRejected):
                    transform_text(fixture.root,7,fixture.root/'state/secrets.local.env')
            # A real archive without a package manifest may still expose a
            # useful candidate-specific entrypoint. None runs on the host.
            import io,zipfile
            raw=io.BytesIO()
            with zipfile.ZipFile(raw,'w') as archive:
                archive.writestr('repo/README.md','Original directed reachability API')
                archive.writestr('repo/core.py','def reach(edges, node): return sorted({b for a,b in edges if a==node})')
            draft={'supported':True,'reason':'Original directed reachability slice','runtime':'PYTHON',
                'capability_type':'ADDITIVE','baseline_coverage':'ABSENT','unique_capability':'Directed relation query',
                'scope':{'capability_id':'DIRECTED_RELATION_QUERY','name':'Reachability','problem_solved':'Direct relation query',
                    'when_to_use':'Directed edges','accepted_inputs':['PUBLIC_JSON_FILE'],'structured_outputs':['RELATED_NODES'],
                    'verified_scope':'directed immediate edges','untested_paths':['transitive queries']},
                'adapter':'from core import reach','input_text':'{"edges":[[1,2],[2,3]],"node":1}',
                'expected_output':'{"related":[2]}','baseline_output':'Manual graph reading',
                'criterion':'Only the outgoing edge from 1 reaches 2','npm_package':'','npm_version':''}
            with patch('pti.trial_preparation.fetch_public',return_value=raw.getvalue()) as fetch, \
                 patch('pti.trial_preparation.CodexOpportunityReviewer.review_json',side_effect=[
                    {'files':['core.py'],'reason':'Source closure'},draft,{'approved':True,'reason':'Independent oracle checked'}]), \
                 patch('pti.trial_preparation.DockerWSL2Backend'), \
                 patch('pti.trial_preparation.prepare_python',return_value={'image':'python@sha256:'+'a'*64}):
                first=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                second=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                self.assertEqual(first['status'],'PREPARED');self.assertFalse(second['preparation_invoked'])
                self.assertEqual(fetch.call_count,1)
                self.assertEqual(first['source_allowance']['size'],len(raw.getvalue()))
                from pti.trial_preparation import _prepare
                from pti.common_runtime import RuntimeUnavailable
                with patch('pti.trial_preparation._model',side_effect=[
                        {'files':['core.py'],'reason':'Source closure'},draft,{'approved':True,'reason':'Checked'}]), \
                     patch('pti.trial_preparation.DockerWSL2Backend',side_effect=SandboxRejected('SANDBOX_NOT_CONFIGURED')):
                    with self.assertRaises(RuntimeUnavailable):
                        _prepare(fixture.root,fixture.db,fixture.op,fixture.db.get_repository(7))
            from pti.execution_adapter import load_execution_plan
            from pti.trial_semantics import apply_semantic_check,adoption_allowed
            formed=load_execution_plan(fixture.root,7)
            result={'exit_code':0,'cleanup':'CONTAINER_DESTROYED','artifact_cleanup':'NOT_CREATED',
                    'filesystem_input_unchanged':True,'outputs':{'result.json':'{"related":[2]}'}}
            _,evaluation=evaluate_trial_result(formed,result)
            self.assertTrue(adoption_allowed(apply_semantic_check(fixture.root,formed,'{"related":[2]}',evaluation)))
            _,wrong=evaluate_trial_result(formed,result | {'outputs':{'result.json':'{"related":[3]}'}})
            self.assertFalse(adoption_allowed(wrong))
            _,incomplete=evaluate_trial_result(formed,result | {
                'outputs':{'result.json':'{"ok":false,"error":"ModuleNotFoundError: yaml"}'}})
            self.assertEqual(incomplete['outcome'],'UNKNOWN')
            self.assertEqual(incomplete['functional']['status'],'INCOMPLETE')
            self.assertFalse(adoption_allowed(incomplete))
            self.assertFalse(adoption_allowed(evaluation | {'capability_type':'REPLACEMENT'}))
            # Product-generated plans are also bound to a fixed source and no
            # host-side candidate invocation. A repeated preparation reads cache.
            with patch('pti.trial_preparation._prepare',return_value={'repository_id':7,'status':'PREPARED'}) as prepare:
                # Remove only this test's preparation cache to exercise replay.
                for p in (fixture.root/'state/trial-preparation').glob('*.json'):p.unlink()
                first=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                second=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                self.assertEqual(first['status'],second['status'])
                self.assertEqual(prepare.call_count,1)
        finally:
            fixture.doCleanups()
