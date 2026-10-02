import copy
import json
from pathlib import Path
import tempfile
import unittest

from pti.packet_lifecycle import claim_packet, complete_packet


class CoreGenericizationTests(unittest.TestCase):
    def test_processed_packet_cannot_be_claimed_and_completion_is_repeatable(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'job.json'
            path.write_text(json.dumps({'status':'PENDING_CODEX_REVIEW',
                                      'repository_identity':{'github_repository_id':1}}))
            done = complete_packet(claim_packet(path))
            self.assertEqual(complete_packet(done), done)
            with self.assertRaises(ValueError):
                claim_packet(done)
            self.assertEqual([p.name for p in Path(d).iterdir()], ['job.processed.json'])

    def test_generic_registry_validation(self):
        from pti.registry import load_registry, validate_registry
        good = load_registry()
        for mutation in ('duplicate', 'unknown_capability', 'unknown_method', 'bad_relation', 'personal_state', 'bad_source'):
            data = copy.deepcopy(good)
            if mutation == 'duplicate': data['capabilities'].append(data['capabilities'][0])
            if mutation == 'unknown_capability': data['sources'][0]['capabilities'][0]['capability_id'] = 'NOT_DEFINED'
            if mutation == 'unknown_method': data['sources'][0]['methods'] = ['NOT_DEFINED']
            if mutation == 'bad_relation': data['relations'][0]['relation'] = 'FAKE'
            if mutation == 'personal_state': data['sources'][0]['approval'] = True
            if mutation == 'bad_source': data['sources'][0]['repository'] = '../invalid'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): validate_registry(data)

    def test_configured_root_blocks_descendants_and_ancestor_mounts(self):
        from pti.protected_roots import check_target
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / 'product'
            (root / 'state').mkdir(parents=True)
            protected = Path(d) / 'sensitive'
            (root / 'state/protected_roots.local.json').write_text(json.dumps({'version':1,'protected_roots':[str(protected)]}))
            for target in (protected, protected / 'out', Path(d)):
                with self.assertRaises(ValueError): check_target(root, target)
            check_target(root, root / 'state/output')

    def test_repo_name_is_not_sensitive_policy(self):
        from pti.activation_policy import classify_activation_tier, TIER_2
        self.assertEqual(classify_activation_tier('TOOL','GENERAL','owner/TradingAgents'), TIER_2)
        self.assertEqual(classify_activation_tier('TOOL','GENERAL','owner/archify'), TIER_2)

    def test_scoring_exposes_defaults_and_star_proxy(self):
        from pti.policy import Candidate, score_candidate
        result = score_candidate(Candidate('owner/tool','tool',['AI_AGENT'],100,1,3,3,1), {}).to_dict()
        self.assertEqual(result['score_provenance']['MAINTENANCE']['kind'], 'HEURISTIC_DEFAULT')
        self.assertEqual(result['score_provenance']['MATURITY']['kind'], 'DERIVED_SIGNAL')
        self.assertEqual(result['score_provenance']['MATURITY']['observed_input'], {'stars':100})

    def test_conflicting_processed_evidence_is_retained(self):
        with tempfile.TemporaryDirectory() as d:
            claimed = Path(d) / 'job.processing.json'
            claimed.write_text('{"new":true}')
            done = Path(d) / 'job.processed.json'
            done.write_text('{"old":true}')
            with self.assertRaises(ValueError): complete_packet(claimed)
            self.assertEqual(claimed.read_text(), '{"new":true}')
            self.assertEqual(done.read_text(), '{"old":true}')

    def test_non_object_and_uppercase_processed_inputs_are_not_active(self):
        from pti.packet_lifecycle import list_active_pending_packets
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'list.json').write_text('[]')
            (root/'legacy.PROCESSED.json').write_text(json.dumps({'status':'PENDING_CODEX_REVIEW','repository_identity':{'github_repository_id':1}}))
            self.assertEqual(list_active_pending_packets(root), [])
            with self.assertRaises(ValueError): claim_packet(root/'legacy.PROCESSED.json')

    def test_configured_protection_covers_scan_activation_and_mount(self):
        from pti.cli import run_once
        from pti.activation_worker import run_activation_worker
        from pti.secure_execution import DockerWSL2Backend, SandboxRejected, ExecutionContract
        from unittest.mock import patch
        from test_execution_adapter import fixture_candidate
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db, _, plan = fixture_candidate(root)
            protected = root / 'state/activation_work/7/source'
            protected.mkdir(parents=True)
            config = root / 'state/protected_roots.local.json'
            config.write_text(json.dumps({'version':1,'protected_roots':[str(protected)]}))
            with self.assertRaises(ValueError): run_once(root, root/'missing', root/'missing')
            with self.assertRaises(ValueError): run_activation_worker(root, db)
            backend = object.__new__(DockerWSL2Backend)
            backend.root = root
            with patch('pti.secure_execution._tree_hashes') as hashes, self.assertRaises(SandboxRejected):
                backend.prepare(ExecutionContract.from_dict(plan['execution']), protected, 'synthetic', 7)
            hashes.assert_not_called()

    def test_sensitive_metadata_survives_repository_rename(self):
        from pti.policy_facts import set_policy_facts, implementation_facts
        from test_execution_adapter import fixture_candidate
        with tempfile.TemporaryDirectory() as d:
            db, _, _ = fixture_candidate(Path(d))
            set_policy_facts(db, 7, {'domain_sensitivity':'FINANCIAL','credential_requirements':['token'],
                'execution_requirements':[], 'service_persistence':'NONE','host_access':'NONE',
                'protected_data':'NONE','human_authorization':'REQUIRED','activation_restriction':'HUMAN_GATE'}, 'synthetic-review')
            with db._connect() as connection:
                before = implementation_facts(connection, 7)
                connection.execute("UPDATE repositories SET canonical_owner_repo='neutral/renamed' WHERE github_repository_id=7")
                self.assertEqual(implementation_facts(connection, 7), before)
                self.assertTrue(before['human_gate'])

    def test_registry_paths_and_malformed_reference_types_fail_closed(self):
        from pti.registry import load_registry, validate_registry
        data = load_registry()
        data['capabilities'][0]['description'] = 'C:/PrivateProject'
        with self.assertRaises(ValueError): validate_registry(data)
        data = load_registry()
        data['sources'][0]['capabilities'][0]['capability_id'] = []
        with self.assertRaises(ValueError): validate_registry(data)

    def test_registry_update_adds_knowledge_without_personal_promotion(self):
        from pti.capability_intelligence import CapabilityStore
        from pti.storage import Database
        from pti.models import RepositoryRecord
        from pti.registry import load_registry
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d)/'state/intelligence.db')
            db.initialize()
            store = CapabilityStore(db.path)
            db.upsert_repository(RepositoryRecord(1,'cased/kit','https://github.com/cased/kit'))
            db.record_chancellor_decision(1, {'ACTION':'REFERENCE_ONLY','BEST_ROUTE':'AI_AGENT'}, 'unit-test')
            store.migrate_reviewed_sources()
            store.set_personal_state('IMPLEMENTATION','impl:cased/kit','USED','existing real use evidence')
            data = load_registry()
            data['capabilities'].append({'id':'NEW_KNOWLEDGE','name':'new','description':'new','sensitivity':'PUBLIC'})
            next(s for s in data['sources'] if s['repository']=='cased/kit')['capabilities'].append({'capability_id':'NEW_KNOWLEDGE','delta':'COMPLEMENT'})
            with patch('pti.capability_intelligence.load_registry', return_value=data):
                store.migrate_reviewed_sources()
                store.migrate_reviewed_sources()
            with db._connect() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM implementation_capabilities WHERE capability_id='NEW_KNOWLEDGE'").fetchone()[0], 1)
                self.assertEqual(c.execute("SELECT count(*) FROM personal_states WHERE subject_id='NEW_KNOWLEDGE'").fetchone()[0], 0)
                self.assertEqual(c.execute("SELECT count(*) FROM personal_states WHERE state='USED'").fetchone()[0], 1)

    def test_packaged_defaults_match_public_config(self):
        root = Path(__file__).parents[1]
        for path in (root/'src/pti/data/defaults').glob('*.json'):
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')),
                             json.loads((root/'config'/path.name).read_text(encoding='utf-8')))

    def test_feedback_unknown_repository_fails_without_history(self):
        from pti.cli import record_feedback
        from pti.storage import Database
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(ValueError): record_feedback(root, 'unknown/repo', 'WATCH')
            with Database(root/'state/intelligence.db')._connect() as c:
                self.assertEqual(c.execute('SELECT count(*) FROM user_feedback').fetchone()[0], 0)

    def test_invalid_registry_causes_no_migration_writes(self):
        from pti.storage import Database
        from pti.capability_intelligence import CapabilityStore
        from pti.registry import load_registry, validate_registry
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d)/'state/intelligence.db')
            db.initialize()
            before = db.path.read_bytes()
            data = load_registry()
            data['sources'][0]['approval'] = True
            with patch('pti.capability_intelligence.load_registry', side_effect=lambda: validate_registry(data)):
                with self.assertRaises(ValueError): CapabilityStore(db.path).migrate_reviewed_sources()
            self.assertEqual(db.path.read_bytes(), before)

    def test_scan_cli_rejects_removed_dry_run_and_remains_discovery_only(self):
        from pti.entrypoint import main
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch('sys.argv', ['techchancellor','scan','--dry-run']):
            with self.assertRaises(SystemExit): main(Path(d))
        with tempfile.TemporaryDirectory() as d, patch('sys.argv', ['techchancellor','scan']), \
                patch('pti.entrypoint.run_once', return_value={'status':'SCAN_SUCCESS'}) as scan:
            self.assertEqual(main(Path(d)), 0)
            self.assertTrue(scan.call_args.kwargs['dry_run'])
        root = Path(__file__).parents[1]
        for name in ('run_scheduled_scan.ps1', 'run_scheduled_scan.cmd', 'README.md', 'README.zh-CN.md'):
            self.assertNotIn('--dry-run', (root/name).read_text(encoding='utf-8'))

if __name__ == '__main__':
    unittest.main()
