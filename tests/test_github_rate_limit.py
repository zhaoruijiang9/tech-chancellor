import time
import unittest

from pti.github_api import (
    GitHubClient, HttpFailure, RequestBudget, classify_failures,
)


class RateLimitedTransport:
    def __init__(self, status=403, headers=None):
        self.calls = 0
        self.status = status
        self.headers = headers or {}

    def get(self, path, params):
        self.calls += 1
        raise HttpFailure(self.status, "rate limit exceeded", self.headers, None)


class GitHubRateLimitTests(unittest.TestCase):
    def test_403_with_exhausted_quota_opens_a_bounded_backoff(self):
        reset = str(int(time.time()) + 120)
        transport = RateLimitedTransport(headers={"X-RateLimit-Remaining": "0",
                                                  "X-RateLimit-Reset": reset})
        client = GitHubClient(transport, RequestBudget(5))
        first = client.search_repositories("agent")
        self.assertEqual(first.failure.code, "RATE_LIMIT")
        self.assertGreaterEqual(first.failure.retry_after, 30)
        second = client.search_repositories("agent")
        self.assertEqual(second.failure.code, "RATE_LIMIT_DEFERRED")
        self.assertEqual(transport.calls, 1)

    def test_missing_items_or_bad_metadata_do_not_claim_a_successful_empty_search(self):
        class Transport:
            def get(self, path, params):
                return next(self.values)
        transport = Transport()
        transport.values = iter([{}, {"items": "x"}, {"items": [{}]}, {"items": []}])
        client = GitHubClient(transport, RequestBudget(4))
        for _ in range(3):
            self.assertEqual(client.search_repositories("local").failure.code, "INVALID_SEARCH_RESULT")
        self.assertIsNone(client.search_repositories("local").failure)

    def test_plain_403_is_not_treated_as_rate_limit(self):
        transport = RateLimitedTransport(headers={"X-RateLimit-Remaining": "42"})
        client = GitHubClient(transport, RequestBudget(5))
        self.assertEqual(client.search_repositories("agent").failure.code, "HTTP_403")
        client.search_repositories("agent")
        self.assertEqual(transport.calls, 2)

    def test_classify_failures_prefers_rate_limit_cause(self):
        self.assertEqual(classify_failures([
            {"code": "DISCOVERY_NOT_EVALUATED", "cause": "RATE_LIMIT_DEFERRED"},
            {"code": "DISCOVERY_NOT_EVALUATED", "cause": "NETWORK_ERROR"},
        ]), "RATE_LIMIT")
        self.assertEqual(classify_failures([{"code": "NETWORK_ERROR"}]), "NETWORK")
        self.assertIsNone(classify_failures([]))


if __name__ == "__main__":
    unittest.main()
