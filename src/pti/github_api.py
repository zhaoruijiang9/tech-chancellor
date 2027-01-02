import base64
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .models import EnrichmentEvidence, RepositoryRecord, utc_now
from . import __version__


class HttpFailure(Exception):
    def __init__(self, status: int, message: str, headers: dict[str, str] | None = None,
                 retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.headers = headers or {}
        self.retry_after = retry_after


class BudgetExceeded(Exception):
    pass


@dataclass
class RequestBudget:
    maximum: int
    used: int = 0

    def consume(self) -> None:
        if self.used >= self.maximum:
            raise BudgetExceeded(f"request budget exhausted at {self.maximum}")
        self.used += 1


@dataclass
class TransportResponse:
    data: Any
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class ApiFailure:
    code: str
    message: str
    retry_after: int | None = None


@dataclass
class ApiResult:
    items: list[RepositoryRecord] = field(default_factory=list)
    raw: Any = None
    failure: ApiFailure | None = None
    rate_headers: dict[str, str] = field(default_factory=dict)


class UrllibTransport:
    def get(self, path: str, params: dict[str, Any]) -> TransportResponse:
        url = "https://api.github.com" + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "TechChancellor/" + __version__}
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            url,
            headers=headers,
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                data = json.loads(response.read().decode("utf-8"))
                headers = {key: response.headers.get(key, "") for key in (
                    "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset",
                    "X-RateLimit-Resource", "Retry-After"
                )}
                return TransportResponse(data, headers)
        except urllib.error.HTTPError as error:
            headers = {key: error.headers.get(key, "") for key in (
                "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset",
                "X-RateLimit-Resource", "Retry-After"
            )}
            raise HttpFailure(error.code, error.reason or "HTTP failure", headers,
                              _retry_after(headers)) from error
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            raise HttpFailure(0, _redact(str(error))) from error


def _retry_after(headers: dict[str, str]) -> int | None:
    try:
        value = int(headers.get("Retry-After", "0"))
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _redact(value: str) -> str:
    return re.sub(r"(?i)(token|authorization|password|secret)=?[^\s,;]+", r"\1=[REDACTED]", value)


def classify_failures(failures: list[dict[str, Any]]) -> str | None:
    """Map a scan's failure entries to one persisted failure class."""
    codes = set()
    for item in failures or []:
        for key in ("cause", "code"):
            value = item.get(key) if isinstance(item, dict) else None
            if value:
                codes.add(str(value))
    if any(code == "RATE_LIMIT" or code.startswith("RATE_LIMIT") for code in codes):
        return "RATE_LIMIT"
    if any(code == "NETWORK_ERROR" or code.startswith("HTTP_5") for code in codes):
        return "NETWORK"
    if codes:
        return "SYSTEM"
    return None


def normalize_repository(item: dict[str, Any]) -> RepositoryRecord:
    license_data = item.get("license") or {}
    parent = item.get("parent") or {}
    owner_repo = item.get("full_name") or f"{(item.get('owner') or {}).get('login', '')}/{item.get('name', '')}"
    return RepositoryRecord(
        github_repository_id=int(item["id"]),
        canonical_owner_repo=owner_repo,
        url=item.get("html_url") or item.get("url") or "",
        last_seen=utc_now(),
        stars=int(item.get("stargazers_count") or 0),
        forks=int(item.get("forks_count") or 0),
        pushed_at=item.get("pushed_at"),
        license_spdx=license_data.get("spdx_id"),
        is_fork=bool(item.get("fork")),
        parent_repository_id=parent.get("id"),
        description=item.get("description") or "",
        topics=list(item.get("topics") or []),
        default_branch=item.get("default_branch"),
    )


class GitHubClient:
    def __init__(self, transport: Any | None = None, budget: RequestBudget | None = None,
                 clock: Any | None = None):
        self.transport = transport or UrllibTransport()
        self.budget = budget or RequestBudget(20)
        self._clock = clock or time.monotonic
        self._blocked_until = 0.0

    @property
    def rate_limited(self) -> bool:
        return self._clock() < self._blocked_until

    def _defer_seconds(self, error: HttpFailure) -> int:
        seconds = error.retry_after
        reset = error.headers.get("X-RateLimit-Reset") if error.headers else None
        if reset:
            try:
                seconds = int(reset) - int(time.time())
            except (TypeError, ValueError):
                pass
        return max(30, min(900, int(seconds or 60)))

    @staticmethod
    def _failure_code(error: HttpFailure) -> str:
        if error.status == 429:
            return "RATE_LIMIT"
        if error.status == 403 and ((error.headers or {}).get("X-RateLimit-Remaining") == "0"
                                    or error.retry_after):
            return "RATE_LIMIT"
        return f"HTTP_{error.status}" if error.status else "NETWORK_ERROR"

    def _request(self, path: str, params: dict[str, Any] | None = None) -> tuple[Any, dict[str, str], ApiFailure | None]:
        if self.rate_limited:
            remaining = max(1, math.ceil(self._blocked_until - self._clock()))
            return None, {}, ApiFailure("RATE_LIMIT_DEFERRED",
                                        f"rate limit backoff active for {remaining}s", remaining)
        try:
            self.budget.consume()
            response = self.transport.get(path, params or {})
            if isinstance(response, TransportResponse):
                return response.data, response.headers, None
            return response, {}, None
        except BudgetExceeded as error:
            return None, {}, ApiFailure("REQUEST_BUDGET_EXCEEDED", str(error))
        except HttpFailure as error:
            code = self._failure_code(error)
            if code == "RATE_LIMIT":
                delay = self._defer_seconds(error)
                self._blocked_until = self._clock() + delay
                return None, error.headers, ApiFailure(code, error.message, delay)
            return None, error.headers, ApiFailure(code, error.message)
        except Exception as error:
            return None, {}, ApiFailure("CLIENT_ERROR", str(error))

    def search_repositories(self, query: str, page: int = 1, per_page: int = 10, *, sort: str = 'stars') -> ApiResult:
        if sort not in {'stars', 'updated', 'forks'}:
            raise ValueError('SUPPORTED_REPOSITORY_SEARCH_SORT_REQUIRED')
        data, headers, failure = self._request(
            "/search/repositories", {"q": query, "sort": sort, "order": "desc", "page": page, "per_page": per_page}
        )
        if failure:
            return ApiResult(failure=failure, rate_headers=headers)
        try:
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError
            items = [normalize_repository(item) for item in data["items"]]
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return ApiResult(failure=ApiFailure("INVALID_SEARCH_RESULT", "Invalid repository search response"),
                             rate_headers=headers)
        return ApiResult(items=items, raw=data, rate_headers=headers)

    def get_repository(self, owner: str, repo: str) -> ApiResult:
        data, headers, failure = self._request(f"/repos/{owner}/{repo}")
        if failure:
            return ApiResult(failure=failure, rate_headers=headers)
        return ApiResult(items=[normalize_repository(data)], raw=data, rate_headers=headers)

    def get_latest_release(self, owner: str, repo: str) -> ApiResult:
        data, headers, failure = self._request(f"/repos/{owner}/{repo}/releases/latest")
        return ApiResult(raw=data, rate_headers=headers, failure=failure)

    def get_latest_commit(self, owner: str, repo: str) -> ApiResult:
        data, headers, failure = self._request(f"/repos/{owner}/{repo}/commits", {"per_page": 1})
        return ApiResult(raw=data, rate_headers=headers, failure=failure)

    def compare_commits(self, owner: str, repo: str, base: str, head: str) -> ApiResult:
        path = f"/repos/{owner}/{repo}/compare/{urllib.parse.quote(base, safe='')}...{urllib.parse.quote(head, safe='')}"
        data, headers, failure = self._request(path, {"per_page": 30})
        return ApiResult(raw=data, rate_headers=headers, failure=failure)

    def get_readme(self, owner: str, repo: str) -> ApiResult:
        data, headers, failure = self._request(f"/repos/{owner}/{repo}/readme")
        if failure:
            return ApiResult(raw=None, rate_headers=headers, failure=failure)
        return ApiResult(raw=data, rate_headers=headers)

    def get_tree(self, owner: str, repo: str, branch: str | None = None) -> ApiResult:
        path = f"/repos/{owner}/{repo}/git/trees/{urllib.parse.quote(branch or 'HEAD', safe='')}"
        data, headers, failure = self._request(path, {"recursive": 1})
        return ApiResult(raw=data, rate_headers=headers, failure=failure)

    def enrich_repository(self, owner: str, repo: str, level: str = "LIGHT", text_limit: int = 12000) -> EnrichmentEvidence:
        level = level.upper()
        evidence = EnrichmentEvidence(level=level)
        def capture(label: str, result: ApiResult) -> Any:
            if result.failure:
                evidence.failures.append({"source": label, "code": result.failure.code, "message": _redact(result.failure.message)})
                return None
            return result.raw
        readme = capture("README", self.get_readme(owner, repo))
        if isinstance(readme, dict):
            raw = readme.get("content", "")
            try:
                evidence.readme = base64.b64decode(raw).decode("utf-8", errors="replace")[:text_limit]
            except (ValueError, UnicodeError):
                evidence.failures.append({"source": "README", "code": "INVALID_CONTENT", "message": "README content was not valid base64"})
        if level in {"STANDARD", "DEEP_REVIEW"}:
            evidence.release = capture("RELEASE", self.get_latest_release(owner, repo))
            commits = capture("COMMIT", self.get_latest_commit(owner, repo))
            if isinstance(commits, list) and commits:
                evidence.latest_commit = commits[0]
        if level in {"STANDARD", "DEEP_REVIEW"}:
            tree = capture("TREE", self.get_tree(owner, repo))
            if isinstance(tree, dict):
                evidence.tree_paths = [str(item.get("path", "")) for item in tree.get("tree", []) if item.get("path")][:200]
        return evidence
