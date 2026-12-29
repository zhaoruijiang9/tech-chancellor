import tempfile
import unittest
from pathlib import Path

from pti.discovery import run_discovery
from pti.github_api import ApiResult
from pti.models import RepositoryRecord
from pti.storage import Database


def repo(repository_id: int, name: str, stars: int = 100) -> RepositoryRecord:
    return RepositoryRecord(
        github_repository_id=repository_id,
        canonical_owner_repo=name,
        url=f"https://github.com/{name}",
        stars=stars,
        description=f"Useful capability {name}",
    )


class QueryClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def search_repositories(self, query, page=1, per_page=10):
        self.calls.append(query)
        return ApiResult(items=list(self.responses.get(query, [])))


class DiscoveryFairnessTests(unittest.TestCase):
    def test_frontier_sample_survives_popular_pool_without_using_stars_as_novelty(self):
        popular = [repo(i, f'mature/framework-{i}', 100000) for i in range(1, 9)]
        frontier = repo(9, 'frontier/narrow-tool', 8)
        frontier.description = 'Reverse engineering binary evidence through MCP'
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory)/'state.db'); db.initialize()
            result = run_discovery({'query_groups':[
                {'domain':'AI_EXPERIENCE','queries':['popular'],'lane':'MATURE'},
                {'domain':'AI_EXPERIENCE','queries':['recent'],'lane':'FRONTIER'}],
                'total_candidate_cap':2, 'enrichment_candidate_cap':0,
                'exploration':{'new_entity_reserve':2}},
                QueryClient({'popular':popular, 'recent':[frontier]}), db, {})
            self.assertIn(frontier.canonical_owner_repo, [x.candidate.name for x in result.decisions])
            self.assertEqual(len(result.decisions), 2)
            self.assertEqual({p['discovery_lane'] for x in result.decisions for p in x.source_provenance},
                             {'FRONTIER','MATURE'})
            from pti.policy import score_candidate, Candidate
            low = Candidate('small','same capability',['AI_AGENT'],8,0,4,4,1)
            high = Candidate('large','same capability',['AI_AGENT'],100000,0,4,4,1)
            self.assertEqual(score_candidate(low,{}).score_components['NOVELTY'],
                             score_candidate(high,{}).score_components['NOVELTY'])

    def test_exploration_preserves_new_entities_and_source_evidence_under_known_star_dominance(self):
        from pti.discovery_surfaces import parse_surface
        from unittest.mock import patch
        trending = '<article><h2><a href="/new/tool">new / tool</a></h2><span>123 stars this week</span></article>'
        skills = '<a href="/new/tool/workflow">workflow</a><a href="/site/example.com/skill">not a repo</a>'
        surfaces = parse_surface('GITHUB_WEEKLY_TRENDING', trending) + parse_surface('SKILLS_WEEKLY_TRENDING', skills)
        self.assertEqual(len(surfaces),2)
        self.assertEqual(surfaces[1]['source_url'], 'https://www.skills.sh/')
        self.assertIsNone(surfaces[1]['weekly_stars_claim'])
        self.assertEqual(surfaces[1:], parse_surface('SKILLS_DIRECTORY', skills))
        with self.assertRaisesRegex(ValueError,'SOURCE_SHAPE_CHANGED'):
            parse_surface('GITHUB_WEEKLY_TRENDING','<html>layout changed</html>')
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state.db'); db.initialize()
            known = repo(1, 'known/framework', 1000000)
            db.upsert_repository(known)
            fresh = repo(2, 'new/tool', 50)
            fresh.description = 'MCP workflow tool'
            class Client(QueryClient):
                def get_repository(self, owner, name):
                    self.calls.append('metadata:'+owner+'/'+name)
                    return ApiResult(items=[fresh])
            client = Client({'query':[known, repo(3,'new/unreviewed',1)]})
            with patch('pti.discovery_surfaces.fetch_surfaces', return_value=(surfaces, [])):
                result = run_discovery({'query_groups':[{'domain':'AI_AGENT','queries':['query']}],
                    'total_candidate_cap':1, 'enrichment_candidate_cap':0,
                    'exploration':{'new_entity_reserve':1,'community_sources':['GITHUB_WEEKLY_TRENDING','SKILLS_WEEKLY_TRENDING'],
                                   'community_metadata_cap':1}}, client, db, {}, 'explore', capability_root=directory)
            self.assertEqual([x.candidate.name for x in result.decisions], ['new/tool'])
            self.assertEqual(client.calls, ['query','metadata:new/tool'])
            self.assertEqual({p['source_id'] for p in result.decisions[0].source_provenance},
                             {'GITHUB_WEEKLY_TRENDING','SKILLS_DIRECTORY'})
            self.assertTrue(all(p['authority']=='COMMUNITY_DISCOVERY_SIGNAL' for p in result.decisions[0].source_provenance))
            self.assertEqual(result.exploration['raw_unique_entities'], 3)
            self.assertEqual(result.exploration['new_entities_selected'], 1)
            self.assertIsNotNone(db.get_repository(3))
            self.assertIsNone(db.get_repository(3).previous_decision)
            with db._connect() as c:
                self.assertEqual(c.execute('SELECT count(*) FROM activation_records').fetchone()[0], 0)

    def test_directory_uses_displayed_skill_position_before_repository_deduplication(self):
        from pti.discovery_surfaces import parse_surface
        page = ('<a href="/a/b/one"><span>1</span> One</a>'
                '<a href="/a/b/two"><span>2</span> Two</a>'
                '<a href="/org/dev/tool"><span>231</span> Example</a>')
        first, second = parse_surface('SKILLS_DIRECTORY', page)
        self.assertEqual((first['source_rank'], second['source_rank']), (1, 231))
        self.assertEqual(second['owner_repo'], 'org/dev')
        self.assertIsNone(second['weekly_stars_claim'])

    def test_single_directory_alias_is_not_a_source_outage(self):
        from unittest.mock import patch
        from pti.discovery_surfaces import parse_surface, resolve_surfaces
        from pti.github_api import ApiFailure

        class Client:
            def get_repository(self, owner, name):
                if owner == 'public':
                    return ApiResult(items=[repo(42, 'public/valid')])
                return ApiResult(failure=ApiFailure(failure, 'untrusted response text'))

        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state.db')
            db.initialize()
            for source, failure, partial, expect_failure in (
                    ('SKILLS_DIRECTORY', 'HTTP_404', True, False),
                    ('SKILLS_DIRECTORY', 'HTTP_404', False, True),
                    ('SKILLS_DIRECTORY', 'RATE_LIMIT', True, True),
                    ('SKILLS_DIRECTORY', 'NETWORK_ERROR', True, True),
                    ('SKILLS_DIRECTORY', 'HTTP_403', True, True),
                    ('GITHUB_WEEKLY_TRENDING', 'HTTP_404', True, True)):
                with self.subTest(source=source, error=failure, partial=partial):
                    page = ('<a href="/alias/dev/tool">Example</a><a href="/public/valid/name">Valid</a>'
                            if source == 'SKILLS_DIRECTORY' else
                            '<article><h2><a href="/alias/dev">Example</a></h2></article>'
                            '<article><h2><a href="/public/valid">Valid</a></h2></article>')
                    rows = parse_surface(source, page)[:2 if partial else 1]
                    hits = {}
                    with patch('pti.discovery_surfaces.fetch_surfaces', return_value=(rows, [])):
                        result, failures, calls = resolve_surfaces(
                            {'community_sources': [source]}, Client(), db, hits, 'test')
                    self.assertEqual(calls, len(rows))
                    self.assertEqual(list(hits), [42] if partial else [])
                    self.assertEqual(bool(failures), expect_failure)
                    self.assertEqual(result[0]['metadata_error'], failure)
                    self.assertEqual(result[0]['intake'], 'METADATA_UNAVAILABLE')
                    self.assertNotIn('untrusted response text', str(result))
                    self.assertNotIn('repository_id', result[0])

    def test_task_intent_survives_discovery_and_formal_packet_without_changing_rank(self):
        from pti.candidate_pipeline import build_stage_b_packet
        intent = {'target_capability': 'BOUNDED_CODE_OR_DOCUMENT_PROCESSING',
                  'execution_constraints': ['offline', 'no dependency installation'],
                  'desired_delta': 'Repeatable structured output for coding research'}
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state/intelligence.db')
            db.initialize()
            client = QueryClient({'targeted': [repo(1, 'owner/tool')]})
            config = {'query_groups': [{'domain': 'AI_AGENT', 'queries': ['targeted']}],
                      'enrichment_candidate_cap': 0}
            baseline = run_discovery(config, client, db, {}).decisions[0]
            result = run_discovery({**config, 'discovery_intent': intent}, client, db, {}).decisions[0]
            self.assertEqual(result.discovery_intent, intent)
            self.assertEqual(result.total, baseline.total)
            self.assertEqual(build_stage_b_packet(result, db, 'intent-test')['discovery_intent'], intent)

    def test_invalid_task_intent_rejected_before_source_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state.db')
            db.initialize()
            client = QueryClient({})
            for intent in ({'choose_repository': 'owner/tool'},
                           {'target_capability': 'x', 'execution_constraints': ['x'] * 13,
                            'desired_delta': 'x'},
                           {'target_capability': 'x', 'execution_constraints': ['offline'],
                            'desired_delta': 'x', 'candidate_form': []}):
                with self.subTest(intent=intent), self.assertRaises(ValueError):
                    run_discovery({'discovery_intent': intent}, client, db, {})
            self.assertEqual(client.calls, [])

    def test_executable_intent_preserves_tools_processing_lists(self):
        from pti.discovery import _matches_candidate_form
        tool = repo(1, 'owner/file-extractor')
        tool.description = 'Extract code from a list of files into bounded context'
        catalog = repo(2, 'owner/resource-index')
        catalog.description = 'A list of resources for agent development'
        intent = {'candidate_form': 'EXECUTABLE_TOOL'}
        self.assertTrue(_matches_candidate_form(tool, intent))
        self.assertFalse(_matches_candidate_form(catalog, intent))

    def test_executable_intent_does_not_spend_enrichment_budget_on_catalogs(self):
        from pti.models import EnrichmentEvidence
        class EnrichClient(QueryClient):
            def __init__(self, responses):
                super().__init__(responses)
                self.enriched = []

            def enrich_repository(self, owner, name, level='LIGHT'):
                self.enriched.append(f'{owner}/{name}')
                return EnrichmentEvidence(level=level, readme='# Standalone tool')

        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / 'state.db')
            db.initialize()
            db.start_scan_run('intent-test', '2026-10-01T00:00:00Z')
            client = EnrichClient({'query': [repo(1, 'owner/awesome-tools', 100000),
                                           repo(2, 'owner/extractor', 10)]})
            result = run_discovery({'query_groups': [{'domain': 'AI_AGENT', 'queries': ['query']}],
                'enrichment_candidate_cap': 1, 'discovery_intent': {
                    'target_capability': 'TEXT_EXTRACTION', 'execution_constraints': ['offline'],
                    'desired_delta': 'Structured text extraction', 'candidate_form': 'EXECUTABLE_TOOL'}},
                client, db, {}, 'intent-test')
            self.assertEqual(client.enriched, ['owner/extractor'])
            self.assertFalse(next(item for item in result.decisions if item.candidate.github_repository_id == 1).intent_relevant)
            with db._connect() as connection:
                self.assertEqual(connection.execute('SELECT count(*) FROM candidate_observations').fetchone()[0], 2)

    def run_case(self, responses, queries, total_cap=20):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / "state.db")
            db.initialize()
            db.start_scan_run("fairness-run", "2026-09-06T00:00:00Z")
            client = QueryClient(responses)
            result = run_discovery(
                {
                    "query_groups": [{"domain": "AI_AGENT", "queries": queries}],
                    "per_query_cap": 5,
                    "total_candidate_cap": total_cap,
                    "enrichment_candidate_cap": 0,
                },
                client,
                db,
                {},
                run_id="fairness-run",
            )
            with db._connect() as connection:
                observations = connection.execute(
                    "SELECT source_query FROM candidate_observations WHERE scan_run_id = ? ORDER BY source_query",
                    ("fairness-run",),
                ).fetchall()
            return result, client, [row[0] for row in observations]

    def test_all_configured_queries_receive_first_pass_before_candidate_cap(self):
        queries = [f"query-{index}" for index in range(8)]
        responses = {query: [repo(index + 1, f"owner/repo-{index}")] for index, query in enumerate(queries)}
        result, client, _ = self.run_case(responses, queries, total_cap=3)

        self.assertEqual(client.calls, queries)
        self.assertEqual(result.request_count, 8)
        self.assertEqual(len(result.decisions), 3)

    def test_duplicate_identity_is_counted_once_but_query_observations_are_preserved(self):
        shared = repo(1, "owner/shared", stars=1000)
        result, client, observations = self.run_case(
            {"first": [shared], "second": [shared], "third": [repo(2, "owner/other")]},
            ["first", "second", "third"],
        )

        self.assertEqual(client.calls, ["first", "second", "third"])
        self.assertEqual(len(result.decisions), 2)
        self.assertEqual(observations, ["first", "second", "third"])

    def test_final_candidates_are_ranked_deterministically_after_merge(self):
        responses = {
            "a": [repo(2, "owner/low", stars=100)],
            "b": [repo(1, "owner/high", stars=100)],
        }
        result, _, _ = self.run_case(responses, ["a", "b"], total_cap=1)

        self.assertEqual(len(result.decisions), 1)
        self.assertEqual(result.decisions[0].candidate.github_repository_id, 1)


if __name__ == "__main__":
    unittest.main()
