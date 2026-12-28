import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.storage import Database
from pti.opportunity_intelligence import personal_snapshot, _digest, list_opportunities
from pti.stage_b import run_stage_b
from test_autonomous_intelligence import interpretation

RSS = b'''<rss><channel><item><title>Native agent permissions</title>
<guid>https://platform.claude.com/docs/en/release-notes/overview#september-10-2026</guid>
<link>https://platform.claude.com/docs/en/release-notes/overview#september-10-2026</link>
<pubDate>Thu, 10 Sep 2026 00:00:00 GMT</pubDate>
<description>Managed agents permission policies can evaluate each tool call.</description>
</item><item><title>Outside window</title><pubDate>Wed, 01 Jan 2025 00:00:00 GMT</pubDate></item>
</channel></rss>'''


class FrontierTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.db=Database(self.root/'state/intelligence.db');self.db.initialize()
        (self.root/'config').mkdir();(self.root/'chancellor_pending').mkdir()

    def test_non_repository_signal_enters_existing_stage_b_and_never_creates_repository(self):
        from pti.frontier_signals import parse_feed, queue_signal
        signal=parse_feed(io.BytesIO(RSS),'2026-10-05T00:00:00Z')[0]
        queue_signal(self.root,signal,personal_snapshot(self.root),'frontier-test')
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
            result=run_stage_b(self.root,limit=1)
        self.assertEqual(result['processed'],1)
        item=list_opportunities(self.root)['items'][0]
        self.assertEqual(item['source']['type'],'PLATFORM')
        self.assertTrue(item['source']['revision'].startswith('sha256:'))
        self.assertIsNone(item['gap_id'])
        with self.db._connect() as c:
            for table in ['repositories','activation_queue','personal_states','methods']:
                self.assertEqual(c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
            self.assertIsNone(c.execute('SELECT repository_id FROM stage_b_packet_state').fetchone()[0])

    def test_changed_content_changes_revision_not_identity_and_old_history_is_bounded(self):
        from pti.frontier_signals import parse_feed
        first=parse_feed(io.BytesIO(RSS),'2026-10-05T00:00:00Z')
        second=parse_feed(io.BytesIO(RSS.replace(b'evaluate',b'validate')),'2026-10-05T01:00:00Z')
        self.assertEqual(len(first),1)
        self.assertEqual(first[0]['identity'],second[0]['identity'])
        self.assertNotEqual(first[0]['source']['revision'],second[0]['source']['revision'])
        self.assertIsNone(first[0]['updated_at'])
        self.assertEqual(first[0]['authority']['kind'],'OFFICIAL_RELEASE_ANNOUNCEMENT')
        self.assertEqual(first[0]['community_evidence'],[])

    def test_forged_or_changed_signal_packet_is_not_admitted(self):
        from pti.frontier_signals import parse_feed, queue_signal
        signal=parse_feed(io.BytesIO(RSS),'2026-10-05T00:00:00Z')[0]
        name=queue_signal(self.root,signal,personal_snapshot(self.root),'frontier-test')
        path=self.root/'chancellor_pending'/name
        packet=json.loads(path.read_text());packet['external_signal_evidence']['content']='forged'
        path.write_text(json.dumps(packet),encoding='utf-8')
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__') as reviewer:
            result=run_stage_b(self.root,limit=1)
            reviewer.assert_not_called()
        self.assertEqual(result['processed'],0)
        self.assertTrue(result['failures'])

    def test_native_signal_can_compare_adopted_method_without_repo(self):
        from pti.frontier_signals import renewal_target
        signal={'content':'Native conversation compaction reduces context management','title':'Context update','source':{'type':'PLATFORM'}}
        snapshot={'capabilities':{'capabilities':[]},'methods':[
            {'method_id':'context','name':'Context planning','description':'Context management','adoption_state':'ADOPTED'},
            {'method_id':'reference','name':'Context reference','description':'Context management','adoption_state':'KNOWLEDGE_REFERENCE'}]}
        target=renewal_target(signal,snapshot,self.root)
        self.assertEqual(target['kind'],'METHOD');self.assertEqual(target['id'],'context')
        snapshot['methods'][0]['adoption_state']='KNOWLEDGE_REFERENCE'
        self.assertIsNone(renewal_target(signal,snapshot,self.root))

    def test_english_native_compaction_signal_matches_chinese_adopted_context_method(self):
        from pti.frontier_signals import renewal_target
        snapshot={'capabilities':{'capabilities':[]},'methods':[
            {'method_id':'method:original','name':'上下文策略','description':'对话摘要压缩','adoption_state':'ADOPTED'}]}
        signal={'title':'API update','content':'Native conversation compaction','source':{'type':'PLATFORM'}}
        self.assertEqual(renewal_target(signal,snapshot,self.root)['id'],'method:original')

    def test_old_repository_required_ledger_migration_preserves_every_value(self):
        with self.db._connect() as c:
            c.execute('DROP TABLE stage_b_packet_state')
            c.execute('''CREATE TABLE stage_b_packet_state (packet_name TEXT PRIMARY KEY,
                repository_id INTEGER NOT NULL, scan_run_id TEXT, attempt_count INTEGER NOT NULL DEFAULT 0,
                state TEXT NOT NULL,last_error TEXT,next_attempt_at REAL NOT NULL DEFAULT 0,
                projection_complete INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL)''')
            c.execute("INSERT INTO stage_b_packet_state VALUES ('old',7,'run',2,'RETRYABLE_FAILURE','failure',123,0,'then')")
            before=tuple(c.execute('SELECT * FROM stage_b_packet_state').fetchone())
        self.db.initialize();self.db.initialize()
        with self.db._connect() as c:
            self.assertEqual(tuple(c.execute('SELECT * FROM stage_b_packet_state').fetchone()),before)
            self.assertEqual(next(r for r in c.execute('PRAGMA table_info(stage_b_packet_state)') if r['name']=='repository_id')['notnull'],0)

    def test_incremental_replay_and_same_feed_without_validator_do_not_rereview(self):
        from pti.frontier_signals import collect_frontier,parse_feed
        config={'collection_policy':'DAILY_PUBLIC_READ','provider':'CLAUDE_PLATFORM','lookback_days':45}
        (self.root/'config/frontier_sources.json').write_text(json.dumps(config))
        checkpoint={}
        def fetch(headers,now,lookback):
            return {'signals':parse_feed(io.BytesIO(RSS),now),'status':'SUCCESS','etag':None,'last_modified':None}
        with patch('pti.frontier_signals.fetch_feed',side_effect=fetch) as provider:
            first=collect_frontier(self.root,checkpoint,'2026-10-05T00:00:00Z','first')
            with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=interpretation()):
                run_stage_b(self.root,limit=1)
            idle=collect_frontier(self.root,checkpoint,'2026-10-05T01:00:00Z','idle')
            later=collect_frontier(self.root,checkpoint,'2026-10-06T00:00:00Z','later')
        self.assertEqual(first['queued'],1);self.assertEqual(idle['requests'],0)
        self.assertEqual(later['unchanged'],1);self.assertEqual(later['queued'],0)
        self.assertEqual(provider.call_count,2)
        self.assertEqual(len(list((self.root/'state/external-signals').glob('*.json'))),1)

    def test_feed_rejects_entities_and_nonofficial_entry_urls(self):
        from pti.frontier_signals import parse_feed
        with self.assertRaises(ValueError):
            parse_feed(io.BytesIO(b'<!DOCTYPE rss [<!ENTITY leak "secret">]>'+RSS),'2026-10-05T00:00:00Z')
        with self.assertRaises(ValueError):
            parse_feed(io.BytesIO(RSS.replace(b'https://platform.claude.com',b'https://example.net')),'2026-10-05T00:00:00Z')
        with self.assertRaises(ValueError):
            parse_feed(io.BytesIO(b'<html><body>Blocked</body></html>'),'2026-10-05T00:00:00Z')

    def test_failed_source_keeps_health_failure_during_backoff_without_new_request(self):
        from pti.frontier_signals import collect_frontier
        (self.root/'config/frontier_sources.json').write_text(json.dumps({'collection_policy':'DAILY_PUBLIC_READ','provider':'CLAUDE_PLATFORM','lookback_days':45}))
        checkpoint={}
        with patch('pti.frontier_signals.fetch_feed',side_effect=OSError('offline')) as provider:
            failed=collect_frontier(self.root,checkpoint,'2026-10-05T00:00:00Z','failed')
            waiting=collect_frontier(self.root,checkpoint,'2026-10-05T01:00:00Z','waiting')
        self.assertEqual(failed['status'],'PARTIAL_FAILURE');self.assertEqual(waiting['status'],'RETRY_BACKOFF')
        self.assertEqual(waiting['requests'],0);self.assertTrue(waiting['failures'])
        self.assertEqual(provider.call_count,1)
        self.assertNotIn('last_collection',checkpoint['frontier_source'])

    def test_native_context_method_renewal_uses_same_reviewer_without_changing_adoption(self):
        from pti.frontier_signals import parse_feed,queue_signal,renewal_target
        with self.db._connect() as c:
            c.execute("INSERT INTO methods (method_id,name,description) VALUES ('context','Context method','Context management')")
            for kind in ('WORKFLOW_MECHANISM','VERIFIED_USE'):
                c.execute('INSERT INTO method_evidence (method_id,evidence_type,evidence_ref,qualifies) VALUES (?,?,?,1)',('context',kind,'fixture:'+kind))
        snapshot=personal_snapshot(self.root)
        signal=parse_feed(io.BytesIO(RSS.replace(b'Managed agents permission policies can evaluate each tool call.',
                     b'Native context compaction can summarize a conversation.')),'2026-10-05T00:00:00Z')[0]
        target=renewal_target(signal,snapshot,self.root)
        self.assertEqual(target['kind'],'METHOD')
        review=interpretation()
        review['renewal']={'incumbent':target,'change':'Compare native compaction, no retirement',
            'dimensions':[{'dimension':'Context effort','comparison':'Potential simplification, unmeasured'}],
            'migration_cost':'Needs equal-input verification','signals':[{'kind':'MODEL_NATIVE_SUBSUMPTION','evidence':'Supplied official claim, local gain unknown'}]}
        queue_signal(self.root,signal,snapshot,'method-fixture',target)
        with patch('pti.opportunity_review.CodexOpportunityReviewer.__call__',return_value=review):
            result=run_stage_b(self.root,limit=1)
        self.assertEqual(result['processed'],1)
        item=list_opportunities(self.root)['items'][0]
        self.assertEqual(item['renewal']['incumbent']['kind'],'METHOD')
        self.assertEqual(personal_snapshot(self.root),snapshot)
        self.assertFalse(result['opportunity_results'][0]['trial_policy']['automatic_execution'])

    def test_regional_redirect_is_reported_without_following_or_archiving_target(self):
        from pti.frontier_signals import _FixedRedirect, collect_frontier
        (self.root/'config/frontier_sources.json').write_text(json.dumps({
            'collection_policy': 'DAILY_PUBLIC_READ', 'provider': 'CLAUDE_PLATFORM', 'lookback_days': 45}))
        def blocked(*args):
            _FixedRedirect().redirect_request(None, None, 307, '', {},
                'https://www.anthropic.com/app-unavailable-in-region?private=1#_')
        checkpoint = {}
        with patch('pti.frontier_signals.fetch_feed', side_effect=blocked):
            result = collect_frontier(self.root, checkpoint, '2026-10-05T00:00:00Z', 'blocked')
        self.assertEqual(result['failures'][0]['code'], 'FRONTIER_REGION_UNAVAILABLE')
        self.assertNotIn('private', json.dumps(checkpoint))
        self.assertNotIn('last_collection', checkpoint['frontier_source'])
        with self.assertRaisesRegex(ValueError, 'FRONTIER_REDIRECT_REJECTED'):
            _FixedRedirect().redirect_request(None, None, 307, '', {},
                'https://www.anthropic.com.example.com/app-unavailable-in-region')
