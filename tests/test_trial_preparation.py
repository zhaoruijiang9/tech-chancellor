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

    def test_recipe_is_declarative_fixed_and_rejects_host_commands(self):
        from pti.trial_preparation import validate_recipe, form_plan
        recipe = {'shape':'NODE_CONSTRUCTOR_METHOD','operation':'HTML_TO_MARKDOWN',
                  'entrypoint':'lib/index.js','export_name':'','method':'convert',
                  'options':{'headingStyle':'atx'},'args':[], 'reason':'Documented passive conversion'}
        metadata={'name':'test-converter','version':'1.2.3','main':'lib/index.js','bin':{}}
        recipe=validate_recipe(recipe,metadata)
        formed=form_plan(recipe,'b'*40,'node@sha256:'+'a'*64)
        self.assertEqual(formed['execution']['network_policy'],'NONE')
        self.assertEqual(formed['execution']['command'],('node','/home/node/build/runner.js'))
        self.assertNotIn('test-converter',formed['evaluation']['input_text'])
        with self.assertRaises(SandboxRejected):
            validate_recipe(recipe | {'entrypoint':'../../host','args':['powershell','-Command','x']},metadata)
        with self.assertRaises(SandboxRejected):
            validate_recipe(recipe | {'options':{'code':'process.env.SECRET'}},metadata)
        alias=validate_recipe(recipe | {'entrypoint':metadata['name']},metadata)
        self.assertEqual(alias['entrypoint'],metadata['main'])
        from pti.execution_adapter import transform_text
        with tempfile.TemporaryDirectory() as directory, patch('pti.secure_execution.DockerWSL2Backend') as backend:
            with self.assertRaises(SandboxRejected):
                transform_text(Path(directory),7,Path(directory)/'state/secrets.local.env')
            backend.assert_not_called()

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
            # A data/method repo lacking both manifests is unsupported, not a
            # provider outage that stops the rest of the trial batch.
            from pti.trial_preparation import _prepare
            from urllib.error import HTTPError
            def missing_manifest(url,*args):
                if url.endswith('README.md'): return b'Public artifact'
                raise HTTPError(url,404,'not found',{},None)
            with patch('pti.trial_preparation.fetch_public',side_effect=missing_manifest):
                with self.assertRaisesRegex(SandboxRejected,'NO_SUPPORTED_NODE_OR_PYTHON_MANIFEST'):
                    _prepare(fixture.root,fixture.db,fixture.op,fixture.db.get_repository(7))
            # Product-generated plans are also bound to a fixed source and no
            # host-side candidate invocation. A repeated preparation reads cache.
            with patch('pti.trial_preparation._prepare',return_value={'repository_id':7,'status':'PREPARED'}) as prepare:
                first=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                second=prepare_opportunity(fixture.root,fixture.db,fixture.op)
                self.assertEqual(first['status'],second['status'])
                self.assertEqual(prepare.call_count,1)
        finally:
            fixture.doCleanups()
