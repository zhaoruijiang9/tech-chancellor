import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone
from unittest.mock import patch

from pti.storage import Database
from pti.models import RepositoryRecord
from pti.opportunity_intelligence import personal_snapshot, list_opportunities, _digest
from pti.stage_b import run_stage_b


def interpretation():
    return {'what_is_new':'Maintained release adds structured local output',
            'why_people_care':'Official source and published comparison, local benefit unmeasured',
            'what_it_enables':'Simpler bounded document workflow',
            'personal_delta':{'baseline':'Existing extraction path', 'overlap':'Text already covered',
                              'expected_improvement':'Potential structured output improvement', 'uncertainties':'Unmeasured'},
            'try_cost':'One adapter and paired trial', 'risk':{'tier':1,'permissions':'Public inputs only',
            'containment':'Offline disposable container'}, 'recommendation':'TRIAL_RECOMMENDED',
            'output_kind':'WORKFLOW_IMPROVEMENT','trial_plan':'Use same public input',
            'renewal':None,'material_delta':'STRONG_POTENTIAL','renewal_decision':'TRIAL_CHALLENGER'}


class AutonomousTests(unittest.TestCase):
    def test_stale_trial_opportunity_reenters_stage_b_with_pinned_evidence_without_network(self):
        from pti.autonomous_intelligence import queue_observed_backlog,acquisition_budget
        self.packet['repository_evidence'].update(level='STANDARD',latest_commit={'sha':'a'*40})
        self.enqueue()
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
            run_stage_b(self.root,limit=1)
        cached=self.root/'chancellor_pending/opportunity-7-cached.processed.json'
        cached.write_text(json.dumps(self.packet),encoding='utf-8')
        with self.db._connect() as c:
            c.execute("INSERT INTO methods(method_id,name) VALUES('profile-change','new method')")
        self.assertEqual(list_opportunities(self.root)['items'][0]['next_action'],'RECOMPARE')
        with patch('pti.github_api.GitHubClient') as github:
            result=queue_observed_backlog(self.root,self.db,{},'next-cycle',1,acquisition_budget(self.root))
        self.assertEqual(result['queued'],1)
        github.return_value.enrich_repository.assert_not_called()
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
            reviewed=run_stage_b(self.root,limit=1)
        self.assertEqual(reviewed['processed'],1)
        self.assertEqual(list_opportunities(self.root)['items'][0]['next_action'],'TRIAL_RECOMMENDED')

    def test_new_discovery_gets_review_slots_ahead_of_known_filename_order_without_adoption(self):
        import copy
        (self.root/'chancellor_pending/000-known.json').write_text(json.dumps(self.packet))
        legacy = copy.deepcopy(self.packet)
        legacy['autonomous_opportunity']['new_entity'] = True
        (self.root/'chancellor_pending/001-legacy-new.json').write_text(json.dumps(legacy))
        for identity in (8,9,10):
            self.db.upsert_repository(RepositoryRecord(identity,f'new/tool-{identity}',f'https://github.com/new/tool-{identity}'))
            packet=copy.deepcopy(self.packet)
            packet['repository_identity']={'github_repository_id':identity,'canonical_owner_repo':f'new/tool-{identity}',
                                           'url':f'https://github.com/new/tool-{identity}'}
            packet['autonomous_opportunity']['new_entity']=True
            packet['autonomous_opportunity']['discovery_lane']='FRONTIER' if identity == 10 else 'MATURE'
            (self.root/f'chancellor_pending/999-new-{identity}.json').write_text(json.dumps(packet))
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()) as reviewer:
            result=run_stage_b(self.root,limit=2)
        self.assertEqual(result['processed'],2)
        self.assertEqual({call.args[0]['repository_identity']['github_repository_id'] for call in reviewer.call_args_list},{8,10})
        self.assertTrue((self.root/'chancellor_pending/000-known.json').exists())
        self.assertEqual(personal_snapshot(self.root)['capabilities']['capabilities'],[])

    def test_active_topic_keeps_the_reserved_discovery_slot_without_overwriting_ordinary_lane(self):
        import copy
        for rid, lane in [(8, "FRONTIER"), (9, "MATURE"), (10, "FRONTIER")]:
            self.db.upsert_repository(RepositoryRecord(rid, f"org/tool-{rid}", f"https://github.com/org/tool-{rid}"))
            packet = copy.deepcopy(self.packet)
            packet["repository_identity"] = {"github_repository_id": rid, "canonical_owner_repo": f"org/tool-{rid}",
                                             "url": f"https://github.com/org/tool-{rid}"}
            context = packet["autonomous_opportunity"]
            context.update(new_entity=True, discovery_lane=lane)
            if rid == 10:
                context["discovery_provenance"] = [{"source_type": "GITHUB_RADAR",
                   "source_query": "study flashcards fork:false archived:false pushed:>=2026-11-01"}]
            (self.root / f"chancellor_pending/new-{rid:02d}.json").write_text(json.dumps(packet))
        with patch("pti.recent_needs.needs_summary", return_value={"active":[{"id":"tutoring"}]}), \
             patch("pti.opportunity_review.CodexOpportunityReviewer.__call__", return_value=interpretation()) as reviewer:
            result = run_stage_b(self.root, limit=2)
        self.assertEqual(result["processed"], 2)
        self.assertEqual([call.args[0]["repository_identity"]["github_repository_id"]
                          for call in reviewer.call_args_list], [10, 9])
        self.assertTrue((self.root / "chancellor_pending/new-08.json").is_file())
        self.assertEqual(self.db.list_activation_queue(), [])

    def test_unpinned_source_is_skipped_and_does_not_block_the_next_review(self):
        from pti.autonomous_intelligence import collect
        from pti.models import EnrichmentEvidence
        (self.root/'config/discovery.json').write_text(json.dumps({
            'query_groups':[{'domain':'GENERAL','lane':'MATURE','queries':['tools','editor']},
                            {'domain':'GENERAL','lane':'FRONTIER','queries':['fresh']}],
            'exploration':{'queries_per_cycle':3}}))
        self.db.upsert_repository(RepositoryRecord(8,'example/next','https://github.com/example/next'))
        self.db.upsert_repository(RepositoryRecord(9,'example/later','https://github.com/example/later'))
        rows = [SimpleNamespace(candidate=SimpleNamespace(github_repository_id=rid), intent_relevant=False)
                for rid in (7, 8, 9)]
        radar = SimpleNamespace(decisions=rows, failures=[], exploration={})
        client = SimpleNamespace(budget=SimpleNamespace(used=2))
        def enrich(owner, name, level, text_limit):
            version = {'tool':{'sha':'short'},'next':{'unexpected':'shape'},
                       'later':{'sha':'a'*40,'commit':None}}[name]
            return EnrichmentEvidence(level=level, readme='Example', latest_commit=version)
        client.enrich_repository = enrich
        checkpoint = {}
        with patch('pti.github_api.GitHubClient',return_value=client), \
             patch('pti.discovery.run_discovery',return_value=radar), \
             patch('pti.review_queue.select_discovery_samples',return_value=list(rows)), \
             patch('pti.autonomous_intelligence.renewal_subjects',return_value=[]), \
             patch('pti.recent_needs.needs_summary',return_value={'active':[{'id':'voice'}]}):
            result = collect(self.root,self.db,checkpoint,'2026-10-13T00:00:00Z','mixed')
        self.assertEqual([x['code'] for x in result['failures']], ['FIXED_OPPORTUNITY_SOURCE_REQUIRED']*2)
        self.assertEqual(len(result['discovery_queries']), 3)
        self.assertIn('speech transcription offline', result['discovery_queries'][-1])
        self.assertEqual(checkpoint['needs_cursor'], 1)
        self.assertEqual(checkpoint['query_cursor'], 2)
        self.assertEqual(set(checkpoint['source_fingerprints']), {'9'})
        self.assertEqual(result['queued'], 1)
        packet, = list((self.root/'chancellor_pending').glob('*.json'))
        self.assertEqual(json.loads(packet.read_text(encoding='utf-8'))['autonomous_opportunity']['source_pin'], 'a'*40)

    def test_direction_limit_is_retried_first_without_stopping_regular_searches_or_advancing_its_watermark(self):
        from pti.autonomous_intelligence import collect
        from pti.github_api import GitHubClient, HttpFailure, RequestBudget
        from pti.models import EnrichmentEvidence
        from pti.need_search import plan_queries
        config = {"query_groups": [{"domain":"GENERAL", "lane":"MATURE", "queries":["tools","editor"]},
                                   {"domain":"GENERAL", "lane":"FRONTIER", "queries":["fresh"]}],
                  "exploration": {"queries_per_cycle":3}}
        (self.root/"config/discovery.json").write_text(json.dumps(config))
        checkpoint = {}
        active = [{"id": "slides"}, {"id": "voice"}]
        calls = []
        class Transport:
            def get(self, path, params):
                if path != "/search/repositories":
                    raise AssertionError("no other transport calls expected")
                calls.append(params["q"])
                if len(calls) == 3:
                    raise HttpFailure(429, "rate limit", {}, 60)
                if not params["q"].startswith("topic:pptx"):
                    return {"items": []}
                return {"items":[{"id":8, "full_name":"example/deck",
                                  "html_url":"https://github.com/example/deck",
                                  "description":"Create presentation slides"}],
                        "incomplete_results": len(calls) == 4}
        clients = [GitHubClient(Transport(), RequestBudget(20)) for _ in range(3)]
        evidence = EnrichmentEvidence(level="STANDARD", readme="Demo", latest_commit={"sha":"b"*40})
        with patch("pti.github_api.GitHubClient", side_effect=clients), \
             patch("pti.autonomous_intelligence.renewal_subjects", return_value=[]), \
             patch("pti.recent_needs.needs_summary", return_value={"active":active}), \
             patch.object(GitHubClient, "enrich_repository", return_value=evidence):
            first = collect(self.root, self.db, checkpoint, "2026-10-13T00:00:00Z", "first")
            self.assertTrue(first["github_deferred"])
            self.assertEqual(first["failures"][0]["cause"], "RATE_LIMIT")
            self.assertEqual(checkpoint["needs_searches"]["slides"]["status"], "LIMITED")
            self.assertNotIn("needs_cursor", checkpoint)
            self.assertEqual(len(checkpoint["query_watermarks"]), 2)
            active.reverse()
            self.assertEqual(plan_queries(config, checkpoint, active)[2], "slides")
            second = collect(self.root, self.db, checkpoint, "2026-10-14T00:00:00Z", "second")
            self.assertEqual(second["failures"][0]["cause"], "INCOMPLETE_SEARCH")
            self.assertTrue(calls[3].startswith("topic:pptx"))
            self.assertNotIn("topic:pptx presentation fork:false archived:false", checkpoint["query_watermarks"])
            receipt = checkpoint["needs_searches"]["slides"]
            self.assertEqual((receipt["status"], receipt["found"], receipt["queued"]), ("INCOMPLETE", 1, 1))
            self.assertEqual(plan_queries(config, checkpoint, active)[2], "voice")
            collect(self.root, self.db, checkpoint, "2026-10-15T00:00:00Z", "third")
            last = checkpoint["needs_searches"]["voice"]
            self.assertEqual((last["status"], last["found"], last["queued"]), ("DONE", 0, 0))
        self.assertEqual(len(calls), 9)
        self.assertEqual(self.db.list_activation_queue(), [])
        self.assertEqual(len(list((self.root / "chancellor_pending").glob("*.json"))), 1)

    def test_exploration_rotates_multiple_queries_with_independent_failure_watermarks(self):
        from pti.autonomous_intelligence import collect
        (self.root/'config/discovery.json').write_text(json.dumps({'query_groups':[
            {'domain':'AI_EXPERIENCE','lane':'MATURE','queries':['skills','context']},
            {'domain':'AI_EXPERIENCE','lane':'FRONTIER','recency':'created','sort':'updated',
             'queries':['topic:mcp','topic:agent-skills']}],
            'exploration':{'queries_per_cycle':3}}))
        radar=SimpleNamespace(decisions=[], failures=[{'code':'DISCOVERY_NOT_EVALUATED','query':'skills pushed:>=2026-08-29'}],
                              exploration={})
        client=SimpleNamespace(budget=SimpleNamespace(used=2))
        checkpoint={}
        with patch('pti.github_api.GitHubClient',return_value=client), \
             patch('pti.discovery.run_discovery',return_value=radar) as discovery, \
             patch('pti.autonomous_intelligence.renewal_subjects',return_value=[]):
            collect(self.root,self.db,checkpoint,'2026-10-13T00:00:00Z','explore')
        self.assertEqual(len(discovery.call_args.args[0]['query_groups']),3)
        self.assertNotIn('skills',checkpoint['query_watermarks'])
        self.assertEqual(checkpoint['query_watermarks']['topic:mcp'],'2026-10-13T00:00:00Z')
        self.assertEqual(checkpoint['query_cursor'],3)
        self.assertEqual(checkpoint['frontier_query_cursor'],1)
        groups = discovery.call_args.args[0]['query_groups']
        self.assertEqual(groups[0]['queries'],['topic:mcp created:>=2026-08-29'])
        self.assertEqual({g['lane'] for g in groups},{'FRONTIER','MATURE'})
        self.assertEqual(discovery.call_args.kwargs['capability_root'],self.root)
        with patch('pti.github_api.GitHubClient',return_value=client), \
             patch('pti.discovery.run_discovery',return_value=radar) as discovery, \
             patch('pti.autonomous_intelligence.renewal_subjects',return_value=[]):
            counts=[]
            for day in (14,15):
                collect(self.root,self.db,checkpoint,f'2026-10-{day}T00:00:00Z',f'explore-{day}')
                batch=discovery.call_args.args[0]['query_groups']
                counts.append(sum(g['lane']=='FRONTIER' for g in batch))
                self.assertEqual(len({g['queries'][0] for g in batch}),3)
            self.assertEqual(counts,[2,1])

    def setUp(self):
        preparation=patch('pti.trial_preparation.prepare_opportunity',return_value={
            'status':'NOT_AUTO_PREPARABLE','reason':'Synthetic discovery fixture has no executable package'})
        preparation.start(); self.addCleanup(preparation.stop)
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); self.db = Database(self.root/'state/intelligence.db')
        self.db.initialize(); (self.root/'config').mkdir(); (self.root/'chancellor_pending').mkdir()
        self.db.upsert_repository(RepositoryRecord(7,'example/tool','https://github.com/example/tool'))
        self.packet = {'repository_identity':{'github_repository_id':7,'canonical_owner_repo':'example/tool',
                       'url':'https://github.com/example/tool'},'scan_run_id':'cycle',
                       'status':'PENDING_CODEX_REVIEW','autonomous_opportunity':{
                       'origin':'DISCOVERY','source_pin':'a'*40,'workflow':'Public document workflow',
                       'profile_digest':_digest(personal_snapshot(self.root)), 'incumbent':None,
                       'pace':'FAST','evidence':[{'url':'https://github.com/example/tool','kind':'OFFICIAL_SOURCE',
                       'claim':'Bounded README and release supplied'}]},
                       'repository_evidence':{'readme':'Public tool with structured output'}}

    def enqueue(self):
        (self.root/'chancellor_pending/opportunity-test.json').write_text(json.dumps(self.packet),encoding='utf-8')

    def test_stage_b_automatically_records_opportunity_without_activation_and_replay_is_quiet(self):
        self.enqueue()
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()) as reviewer:
            result=run_stage_b(self.root,limit=1)
            self.assertEqual(result['processed'],1)
            self.assertEqual(result['opportunity_results'][0]['recommendation'],'TRIAL_RECOMMENDED')
            repeat=run_stage_b(self.root,limit=1)
            self.assertEqual(repeat['codex_invocations'],0)
            self.assertEqual(reviewer.call_count,1)
        item=list_opportunities(self.root)['items'][0]
        self.assertIsNone(item['gap_id']); self.assertEqual(item['source']['revision'],'a'*40)
        from pti.dashboard_read_model import DashboardReadModel
        self.assertEqual(DashboardReadModel(self.root).snapshot()['counts']['reviewed_projects'],1)
        with self.db._connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM activation_queue').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM personal_states').fetchone()[0],0)

    def test_unknown_gain_high_risk_and_low_delta_do_not_get_automatic_trial_permission(self):
        from pti.opportunity_review import trial_policy, attention_required
        data=interpretation()
        self.assertEqual(trial_policy(data)['action'],'TRIAL_RECOMMENDED')
        self.assertFalse(trial_policy(data)['automatic_execution'])
        data['risk']['tier']=3
        self.assertEqual(trial_policy(data)['action'],'HUMAN_REVIEW')
        data['recommendation']='NO_ACTION'; data['material_delta']='LOW'
        self.assertFalse(attention_required(data))
        from pti.health import growth_projection
        loop={'growth_policy':'AUTONOMOUS_CAPABILITY_GROWTH_V1','execution_origin':'DEVELOPMENT',
              'loop_status':'SUCCESS','automatic_trial':{'items':[{'activation':None},{'activation':{'status':'AVAILABLE'}}]}}
        with patch('pti.health.subprocess.run') as os_query:
            growth=growth_projection(self.root,loop)
        self.assertTrue(growth['implemented']);self.assertFalse(growth['naturally_proven'])
        os_query.assert_not_called()

    def test_invalid_review_has_bounded_retry_and_no_journal_entry(self):
        self.enqueue()
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value={'recommendation':'TRIAL_RECOMMENDED'}):
            result=run_stage_b(self.root,limit=1)
        self.assertEqual(result['processed'],0); self.assertTrue(result['failures'])
        self.assertEqual(result['codex_invocations'],1)
        self.assertEqual(list_opportunities(self.root)['items'],[])

    def test_profile_change_rejects_before_model_and_projection_retry_reuses_interpretation(self):
        from pti.opportunity_review import review_packet
        import copy
        raw={'capabilities':[{'implementations':[{'usage_evidence':[]}]}]}
        with patch('pti.opportunity_intelligence.gap_projection',side_effect=lambda root:{'profile':copy.deepcopy(raw)}):
            initial=personal_snapshot(self.root)
            usage=raw['capabilities'][0]['implementations'][0]['usage_evidence']
            usage.append({'id':1,'consumer':'RADAR_DISCOVERY','material_use':False,'success':True})
            self.assertEqual(personal_snapshot(self.root),initial)
            usage.append({'id':2,'consumer':'RADAR_DISCOVERY','material_use':True,'success':True})
            self.assertNotEqual(personal_snapshot(self.root),initial)
            self.assertEqual(len(usage),2)  # observational logs are retained
        original=self.packet['autonomous_opportunity']['profile_digest']
        self.packet['autonomous_opportunity']['profile_digest']='0'*64
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__') as reviewer:
            with self.assertRaises(ValueError): review_packet(self.root,self.packet)
            reviewer.assert_not_called()
        self.packet['autonomous_opportunity']['profile_digest']=original
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()) as reviewer:
            with patch('pti.opportunity_review.record_opportunity',side_effect=RuntimeError('projection failed')):
                with self.assertRaises(RuntimeError): review_packet(self.root,self.packet)
            review_packet(self.root,self.packet)
            self.assertEqual(reviewer.call_count,1)

    def test_delta_slot_rotates_and_binds_source_release_and_exact_packet(self):
        from pti.autonomous_intelligence import _queue_delta
        from pti.capability_intelligence import CapabilityStore
        from pti.models import EnrichmentEvidence
        from pti.opportunity_review import review_packet
        from pti.upstream_intelligence import Fingerprint
        from unittest.mock import Mock
        store = CapabilityStore(self.db.path)
        self.db.upsert_repository(RepositoryRecord(8, 'example/next', 'https://github.com/example/next'))
        for rid, name in ((7, 'example/tool'), (8, 'example/next')):
            source = f'github:{rid}'
            store.upsert_source(source, 'GITHUB_REPOSITORY', name, 'https://github.com/' + name, rid)
            before = Fingerprint('a'*40, 'v1', None, None, None, None)
            after = Fingerprint('b'*40, 'v2', None, None, None, None)
            store.record_source_baseline(source, before, '2026-09-01T00:00:00Z')
            store.record_source_check(source, after, '2026-09-02T00:00:00Z', True, True,
                                      'REVIEW_UPDATED', 'RELEASE_TAG', 'new release')
        checkpoint, client = {}, Mock()
        client.budget = SimpleNamespace(used=0, maximum=4)
        client.enrich_repository.side_effect = [
            EnrichmentEvidence('STANDARD', readme='public', latest_commit={'sha':'b'*40}, release={'tag_name':tag})
            for tag in ('v3', 'v2')]
        args = (self.root, self.db, store, client, personal_snapshot(self.root), 'cycle', checkpoint)
        self.assertEqual(_queue_delta(*args)['reason'], 'REFRESH_REQUIRED')
        self.assertEqual(_queue_delta(*args)['queued'], 1)
        self.assertEqual(client.enrich_repository.call_count, 2)
        queued, = (self.root/'chancellor_pending').glob('*.json')
        packet = json.loads(queued.read_text(encoding='utf-8'))
        self.assertEqual(packet['repository_identity']['github_repository_id'], 8)
        first, second = store.list_delta_reviews('PENDING')
        mismatch = {**packet, 'autonomous_opportunity': {**packet['autonomous_opportunity'],
                                                          'delta_review_id': first['id']}}
        reviewer = Mock(return_value=interpretation(), provider='TEST', runner_evidence={})
        with self.assertRaisesRegex(ValueError, 'UPSTREAM_DELTA_TARGET_CHANGED'):
            review_packet(self.root, mismatch, reviewer=reviewer)
        reviewer.assert_not_called()
        self.assertTrue(review_packet(self.root, packet, reviewer=reviewer)['observation_created'])
        self.assertFalse(review_packet(self.root, packet, reviewer=reviewer)['observation_created'])
        with self.assertRaisesRegex(ValueError, 'UPSTREAM_DELTA_ALREADY_REVIEWED'):
            review_packet(self.root, dict(packet, scan_run_id='other'), reviewer=reviewer)
        self.assertEqual(reviewer.call_count, 1)
        self.assertEqual(store.list_delta_reviews('PENDING'), [first])
        self.assertEqual(store.list_delta_reviews('REVIEWED')[0]['id'], second['id'])

    def test_fast_and_stable_cadence_requests_challenger_search_not_retirement(self):
        from pti.autonomous_intelligence import due, renewal_subjects, challenger_query
        self.assertTrue(due('2026-09-26T00:00:00Z',7,'2026-10-05T00:00:00Z'))
        self.assertFalse(due('2026-09-26T00:00:00Z',30,'2026-10-05T00:00:00Z'))
        snap={'capabilities':{'capabilities':[{'capability_id':'PROJECT_ARCHITECTURE_VISUALIZATION',
              'name':'Architecture','description':'Diagram workflow','implementations':[]}]},
              'methods':[{'method_id':'method:test','name':'Context planning','description':'Planning workflow',
                          'adoption_state':'ADOPTED'}]}
        subjects=renewal_subjects(snap)
        self.assertEqual({x['kind'] for x in subjects},{'CAPABILITY','METHOD'})
        self.assertIn('architecture',challenger_query(subjects[0]).lower())

    def test_observed_backlog_and_small_history_reopen_once_without_destroying_evidence(self):
        from pti.autonomous_intelligence import queue_observed_backlog, acquisition_budget
        from pti.models import EnrichmentEvidence
        old={'ACTION':'WATCH','BEST_ROUTE':'PRODUCTIVITY','CAPABILITY_DELTA':'Potential context compression','CURRENT_NEED_MATCH':'No current task',
             'IS_IT_ACTUALLY_BETTER':'Unknown local benefit'}
        self.db.upsert_repository(RepositoryRecord(7,'example/tool','https://github.com/example/tool',description='Local repository context compress'))
        self.db.record_chancellor_decision(7,old,'old.json','old')
        self.db.upsert_repository(RepositoryRecord(8,'example/new','https://github.com/example/new',description='Offline document extract'))
        with self.db._connect() as c:
            c.execute("INSERT INTO candidate_observations(scan_run_id,github_repository_id,discovery_domain,source_query,deterministic_score,deterministic_decision,priority,observed_at) VALUES ('old',8,'PRODUCTIVITY','old',1,'WATCH','LOW','2026-10-01')")
        client=SimpleNamespace(budget=SimpleNamespace(used=4),enrich_repository=lambda *a,**k:
            EnrichmentEvidence('STANDARD',readme='Public transform source',latest_commit={'sha':'b'*40}))
        checkpoint={}
        with patch('pti.github_api.GitHubClient',return_value=client):
            result=queue_observed_backlog(self.root,self.db,checkpoint,'new',6,acquisition_budget(self.root))
            repeat=queue_observed_backlog(self.root,self.db,checkpoint,'repeat',6,acquisition_budget(self.root))
        self.assertEqual(result['queued'],2)
        self.assertEqual(result['historical_reopened'],['example/tool'])
        self.assertEqual(repeat['queued'],0)
        with self.db._connect() as c:
            self.assertEqual(json.loads(c.execute('SELECT decision_json FROM chancellor_decisions WHERE github_repository_id=7').fetchone()[0]),old)
        packets=[json.loads(p.read_text()) for p in (self.root/'chancellor_pending').glob('*.json')]
        self.assertTrue(any(p['autonomous_opportunity'].get('historical_review')==old for p in packets))
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()) as model:
            reviewed=run_stage_b(self.root,limit=6,model_budget=1,time_budget_seconds=60)
        self.assertEqual(model.call_count,1)
        self.assertEqual(reviewed['processed'],1)
        self.assertTrue(reviewed['budget_stop'])

    def test_unanswered_host_request_leaves_backlog_capacity_but_a_ready_answer_reserves_it(self):
        from pti.autonomous_intelligence import run_cycle
        from pti.host_review import pending_reviews
        from pti.models import EnrichmentEvidence
        self.enqueue()
        client = SimpleNamespace(budget=SimpleNamespace(used=0, maximum=4))
        with patch.dict("os.environ", PTI_REVIEWER="HOST"), \
                patch("pti.autonomous_trial.run_auto_trial", return_value={"status": "IDLE", "trials_run": 0}), \
                patch("pti.github_api.GitHubClient", return_value=client), \
                patch("pti.opportunity_review.CodexOpportunityReviewer.__call__") as model:
            run_stage_b(self.root, limit=1)
            first, = pending_reviews(self.root)["requests"]
            self.db.upsert_repository(RepositoryRecord(8, "example/new", "https://github.com/example/new",
                                                       description="Offline document extract"))
            client.enrich_repository = lambda *a, **kw: EnrichmentEvidence(
                "STANDARD", readme="Public transform source", latest_commit={"sha": "b" * 40})
            waiting = run_cycle(self.root, limit=1, collect_new=False)
            self.assertEqual(waiting["backlog"]["queued"], 1)
            self.assertEqual(pending_reviews(self.root)["waiting"], 2)
            self.db.upsert_repository(RepositoryRecord(9, "example/next", "https://github.com/example/next",
                                                       description="Offline document extract"))
            answer = self.root / "state/host-review/opportunities" / (first["key"] + ".decision.json")
            answer.write_text(json.dumps(interpretation()), encoding="utf-8")
            ready = run_cycle(self.root, limit=1, collect_new=False)
            self.assertEqual((ready["processed"], ready["backlog"]["queued"]), (1, 0))
            self.assertEqual(pending_reviews(self.root)["waiting"], 1)
            self.assertTrue((self.root / "chancellor_pending/opportunity-test.processed.json").is_file())
            model.assert_not_called()

    def test_github_cooldown_also_covers_backlog_and_keeps_paused_trial_policy(self):
        from pti.autonomous_intelligence import run_cycle
        (self.root / "state/trial-control.local.json").write_text(json.dumps({
            "version":1, "mode":"CHECK_ONLY", "start_docker_when_needed":True}))
        self.db.upsert_repository(RepositoryRecord(8,"example/doc","https://github.com/example/doc",
                                                   description="Offline document extract"))
        result = {"queued":0, "signals_seen":0, "requests":1, "github_deferred":True,
                  "failures":[{"stage":"RADAR","code":"DISCOVERY_NOT_EVALUATED","cause":"RATE_LIMIT"}]}
        with patch("pti.autonomous_intelligence.collect", return_value=result), \
             patch("pti.github_api.GitHubClient.enrich_repository") as enrich, \
             patch("pti.autonomous_trial._run_auto_trial_one") as worker, \
             patch("pti.local_inventory.refresh", return_value={}), \
             patch("pti.official_release_watch.refresh", return_value={}), \
             patch("pti.official_skill_catalog.refresh"), \
             patch("pti.official_skill_catalog.catalog_summary", return_value={}), \
             patch("pti.official_skill_package.observe_pinned_packages", return_value={}):
            receipt = run_cycle(self.root, now="2026-10-12T00:00:00Z")
        self.assertEqual(receipt["loop_status"], "PARTIAL_FAILURE")
        self.assertTrue(receipt["backlog"]["budget_stop"])
        self.assertEqual(receipt["backlog"]["requests"], 0)
        self.assertEqual(receipt["automatic_trial"]["status"], "PAUSED")
        enrich.assert_not_called()
        worker.assert_not_called()

    def test_cadence_and_fingerprint_skip_same_cycle_without_network_or_llm(self):
        from pti.autonomous_intelligence import run_cycle, collection_day_due
        self.assertTrue(collection_day_due('2026-10-12T02:12:13Z','2026-10-13T01:39:56Z'))
        self.assertFalse(collection_day_due('2026-10-12T02:12:13Z','2026-10-12T03:00:00Z'))
        clock='2026-10-05T00:00:00Z'
        with patch('pti.autonomous_intelligence.collect',return_value={'queued':0,'signals_seen':0,'requests':0,'failures':[]}) as collect, \
             patch('pti.autonomous_trial.run_auto_trial',side_effect=[
                 {'status':'COMPLETED','trials_run':1,'items':[],'skipped':[]},
                 {'status':'IDLE','trials_run':0,'items':[],'skipped':[]},
                 {'status':'COMPLETED','trials_run':1,'items':[],'skipped':[]},
                 {'status':'RUNTIME_UNAVAILABLE','trials_run':0,'items':[],'skipped':[]}]) as trial:
            first=run_cycle(self.root,limit=1,now=clock)
            second=run_cycle(self.root,limit=1,now=clock)
            third=run_cycle(self.root,limit=1,now=clock)
            unavailable=run_cycle(self.root,limit=1,now=clock)
            self.assertEqual(first['loop_status'],'SUCCESS')
            self.assertEqual(second['loop_status'],'IDLE')
            self.assertEqual(collect.call_count,1)
            self.assertEqual(first['trials_run'],1)
            self.assertEqual(second['trials_run'],0)
            self.assertEqual(third['loop_status'],'SUCCESS')
            self.assertEqual(unavailable['loop_status'],'PARTIAL_FAILURE')
            self.assertEqual(unavailable['trials_run'],0)
            self.assertEqual(trial.call_count,4)

    def test_independent_facts_force_human_gate_and_low_delta_stays_in_quiet_history(self):
        from pti.opportunity_review import review_packet
        from pti.policy_facts import set_policy_facts
        set_policy_facts(self.db,7,{'protected_data':'SENSITIVE'},'independent evidence')
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
            result=review_packet(self.root,self.packet)
        self.assertEqual(result['trial_policy']['action'],'HUMAN_REVIEW')
        self.assertFalse(result['trial_policy']['automatic_execution'])
        self.packet['autonomous_opportunity']['source_pin']='b'*40
        output=interpretation(); output['material_delta']='LOW'; output['recommendation']='NO_ACTION'
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=output):
            review_packet(self.root,self.packet)
        self.assertEqual(list_opportunities(self.root)['items'],[])
        self.assertEqual(len(list_opportunities(self.root,20,include_no_action=True)['items']),1)

    def test_real_radar_glue_fingerprints_skip_reenrichment_and_queries_use_watermarks(self):
        from pti.autonomous_intelligence import collect
        from pti.models import EnrichmentEvidence
        client=SimpleNamespace(budget=SimpleNamespace(used=1))
        client.enrich_repository=lambda *a,**k: EnrichmentEvidence('STANDARD',readme='Owned public evidence',
                                                 latest_commit={'sha':'a'*40})
        (self.root/'config/discovery.json').write_text(json.dumps({'query_groups':[{'domain':'AI_AGENT','queries':['agent']}]}))
        checkpoint={}
        from pti.policy import Candidate, score_candidate, decide_candidate
        candidate = decide_candidate(score_candidate(Candidate('example/tool','Owned public evidence',
            ['AI_AGENT'],8,0,4,4,1,github_repository_id=7),{}))
        radar=SimpleNamespace(decisions=[candidate],failures=[])
        with (patch('pti.github_api.GitHubClient',return_value=client),
              patch('pti.discovery.run_discovery',return_value=radar) as discovery,
              patch('pti.autonomous_intelligence.renewal_subjects',return_value=[])):
            first=collect(self.root,self.db,checkpoint,'2026-10-05T00:00:00Z','first')
            second=collect(self.root,self.db,checkpoint,'2026-10-13T00:00:00Z','second')
        self.assertEqual(first['queued'],1); self.assertEqual(second['queued'],0)
        self.assertEqual(second['duplicate_signals'],1)
        self.assertIn('pushed:>=2026-10-04',second['discovery_query'])
        from pti.github_api import BudgetExceeded
        with (patch('pti.github_api.GitHubClient',return_value=client),
              patch('pti.discovery.run_discovery',return_value=radar),
              patch('pti.autonomous_intelligence.renewal_subjects',return_value=[]),
              patch.object(client,'enrich_repository',side_effect=BudgetExceeded('bounded acquisition'))):
            bounded=collect(self.root,self.db,{},'2026-10-14T00:00:00Z','budget')
        self.assertEqual(bounded['queued'],0)
        self.assertTrue(bounded['budget_stop'])
        self.assertEqual(bounded['failures'],[])

    def test_reconciliation_does_not_slide_renewal_date_on_every_idle_run(self):
        from pti.autonomous_intelligence import run_cycle
        self.enqueue()
        checkpoint={'last_collection':'2026-10-05T00:00:00Z','jobs':{'opportunity-test.json':{
                    'subject':'subject','profile_digest':self.packet['autonomous_opportunity']['profile_digest']}}}
        (self.root/'state/autonomous-intelligence.json').write_text(json.dumps(checkpoint))
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
            run_cycle(self.root,now='2026-10-05T00:00:00Z')
        run_cycle(self.root,now='2026-10-05T01:00:00Z')
        state=json.loads((self.root/'state/autonomous-intelligence.json').read_text())
        self.assertEqual(state['renewal_reviews']['subject']['at'],'2026-10-05T00:00:00Z')

    def test_loop_receipt_omits_private_inventory_and_untrusted_release_prose(self):
        from pti.autonomous_intelligence import run_cycle
        inventory = {'status': 'OBSERVED', 'report': 'private-path',
                     'summary': {'enabled': 2, 'home': 'private-home'},
                     'actionable': [{'subject': 'local-skill'}],
                     'historical_evidence': {'items': ['private-history']}}
        release = {'status': 'OBSERVED', 'comparison': 'REVIEW_AVAILABLE_VERSION',
                   'published': {'version': '1.2.3'}, 'automatic_upgrade': False,
                   'notes': {'status': 'OBSERVED', 'highlights': {'CLI': 'external-prose'}}}
        (self.root/'state/autonomous-intelligence.json').write_text(
            '{"last_collection":"2026-10-05T00:00:00Z"}', encoding='utf-8')
        with patch('pti.local_inventory.refresh', return_value=inventory), \
             patch('pti.official_release_watch.refresh', return_value=release):
            result = run_cycle(self.root, now='2026-10-05T00:01:00Z')
        receipt = json.loads((self.root/'state/autonomous-loop/latest.json').read_text(encoding='utf-8'))
        for output in (result, receipt):
            self.assertEqual(output['local_inventory']['review_candidates'], 1)
            self.assertEqual(output['local_inventory']['summary'], {'enabled': 2})
            self.assertEqual(output['official_release']['published_version'], '1.2.3')
            self.assertEqual(output['official_release']['notes_status'], 'OBSERVED')
            for item in ('private-path', 'private-home', 'local-skill', 'private-history', 'external-prose'):
                self.assertNotIn(item, json.dumps(output))

    def test_collection_exception_is_visible_and_retains_retry_backoff(self):
        from pti.autonomous_intelligence import run_cycle
        with patch('pti.autonomous_intelligence.collect',side_effect=RuntimeError('network failed')) as collect:
            with self.assertRaises(RuntimeError):
                run_cycle(self.root,now='2026-10-05T00:00:00Z')
            failed=json.loads((self.root/'state/autonomous-loop/latest.json').read_text())
            self.assertEqual(failed['loop_status'],'PARTIAL_FAILURE')
            repeated=run_cycle(self.root,now='2026-10-05T01:00:00Z')
            self.assertEqual(collect.call_count,1)
            self.assertEqual(repeated['collection']['requests'],0)

    def test_packet_reviewer_disables_tools_and_omits_github_credentials(self):
        from pti.opportunity_review import CodexOpportunityReviewer
        def execute(args,**kwargs):
            self.assertIn('--ignore-user-config',args)
            self.assertIn('shell_snapshot',args)
            self.assertIn('shell_tool',args)
            self.assertIn('web_search="disabled"',args)
            self.assertNotIn('GITHUB_TOKEN',kwargs['env'])
            self.assertNotIn('GH_TOKEN',kwargs['env'])
            self.assertNotIn('DEEPSEEK_API_KEY',kwargs['env'])
            Path(args[args.index('--output-last-message')+1]).write_text(json.dumps(interpretation()),encoding='utf-8')
            return SimpleNamespace(returncode=0,stderr='',stdout='{"type":"turn.completed","usage":{"input_tokens":1}}')
        with patch.dict('os.environ',{'GH_TOKEN':'test-only','GITHUB_TOKEN':'test-only','DEEPSEEK_API_KEY':'test-only'}), patch('pti.opportunity_review.run_with_tree_timeout',side_effect=execute):
            reviewer=CodexOpportunityReviewer(self.root)
            self.assertEqual(reviewer(self.packet)['recommendation'],'TRIAL_RECOMMENDED')
            self.assertEqual(reviewer.runner_evidence['tools_used'],0)

    def test_tool_event_rejects_even_schema_valid_interpretation(self):
        from pti.opportunity_review import CodexOpportunityReviewer
        from pti.stage_b import ReviewFailure
        def execute(args,**kwargs):
            Path(args[args.index('--output-last-message')+1]).write_text(json.dumps(interpretation()),encoding='utf-8')
            return SimpleNamespace(returncode=0,stderr='',stdout='{"type":"item.completed","item":{"type":"command_execution"}}')
        with patch('pti.opportunity_review.run_with_tree_timeout',side_effect=execute):
            with self.assertRaises(ReviewFailure):
                CodexOpportunityReviewer(self.root)(self.packet)

    def test_health_receipt_digest_detects_tampered_success(self):
        from pti.autonomous_intelligence import run_cycle
        from pti.health import health_report
        with patch('pti.autonomous_intelligence.collect',return_value={'queued':0,'signals_seen':0,'requests':0,'failures':[]}):
            run_cycle(self.root,now='2026-10-05T00:00:00Z')
        path=self.root/'state/autonomous-loop/latest.json'
        with patch('pti.health._task',return_value={'name':'task','last_result':'0'}):
            self.assertEqual(health_report(self.root)['autonomous_intelligence']['status'],'SUCCESS')
            receipt=json.loads(path.read_text()); receipt['opportunities_created']=10
            path.write_text(json.dumps(receipt),encoding='utf-8')
            report=health_report(self.root)
            self.assertEqual(report['status'],'NOT_EVALUATED')
            self.assertIn('AUTONOMOUS_LOOP_HEALTH_INVALID',report['issues'])

    def test_same_second_lower_delta_review_supersedes_old_attention(self):
        from pti.opportunity_review import review_packet
        quiet=interpretation(); quiet['material_delta']='LOW'; quiet['recommendation']='NO_ACTION'
        with patch('pti.opportunity_review.datetime') as clock, patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',side_effect=[interpretation(),quiet]):
            clock.now.side_effect=[datetime(2026,10,5,0,0,0,1,tzinfo=timezone.utc),
                                   datetime(2026,10,5,0,0,0,2,tzinfo=timezone.utc)]
            review_packet(self.root,self.packet)
            self.packet['autonomous_opportunity']['source_pin']='b'*40
            review_packet(self.root,self.packet)
        self.assertEqual(list_opportunities(self.root)['items'],[])
        history=list_opportunities(self.root,20,include_no_action=True)['items']
        self.assertEqual(len(history),1)
        self.assertTrue(history[0]['observed_at'].endswith('.000002Z'))

    def test_cached_projection_replay_does_not_count_existing_observation_as_new(self):
        from pti.opportunity_review import review_packet
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()) as reviewer:
            first=review_packet(self.root,self.packet)
            second=review_packet(self.root,self.packet)
        self.assertTrue(first['observation_created'])
        self.assertFalse(second['observation_created'])
        self.assertFalse(second['model_invoked'])
        self.assertEqual(reviewer.call_count,1)
        self.assertEqual(len(list((self.root/'state/opportunities').glob('*.json'))),1)
