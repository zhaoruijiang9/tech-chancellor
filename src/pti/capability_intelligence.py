from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from .registry import load_registry


SCHEMA_VERSION = 1
DEFERRED_CHECK_CODES = {"RATE_LIMIT_DEFERRED", "REQUEST_BUDGET_EXCEEDED"}
DELTA_KINDS = {
    "NEW_CAPABILITY",
    "OVERLAP",
    "REPLACEMENT",
    "COMPLEMENT",
    "NO_MEANINGFUL_DELTA",
}
RELATION_TYPES = {
    "DEPENDS_ON",
    "REPLACES",
    "OVERLAPS",
    "COMPLEMENTS",
    "CONFLICTS_WITH",
}


def project_activation_state(db_path: str | Path, repository_id: int, state: str, evidence_ref: str,
                             *, implementation_id: str | None = None) -> None:
    """Project verified execution facts; activation_records remains the lifecycle authority."""
    if state not in {"VERIFIED", "AVAILABLE", "USED"} or not evidence_ref:
        raise ValueError("projection requires a verified state and evidence")
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute("""SELECT i.implementation_id,a.activation_state,a.isolated_test_status,
            a.rollback_status FROM capability_implementations i
            JOIN capability_sources s ON s.source_id=i.source_id
            JOIN activation_records a ON a.github_repository_id=s.github_repository_id
            WHERE s.github_repository_id=? AND (? IS NULL OR i.implementation_id=?)""",
            (repository_id,implementation_id,implementation_id)).fetchone()
        if row is None:
            return
        implementation_id, activation_state, test_status, rollback = row
        if activation_state not in {"ISOLATED_TEST_PASS", "TRIAL_ENABLED", "USED"} or test_status != "PASS" or rollback != "READY":
            raise ValueError("verified activation evidence missing")
        if state in {"AVAILABLE", "USED"} and activation_state not in {"TRIAL_ENABLED", "USED"}:
            raise ValueError("availability requires enabled trial")
        if state == "USED" and activation_state != "USED":
            raise ValueError("real-use record missing")
        targets = [item[0] for item in connection.execute(
            "SELECT capability_id FROM implementation_capabilities WHERE implementation_id=?", (implementation_id,)
        )]
        connection.execute("""DELETE FROM personal_states WHERE subject_type='IMPLEMENTATION'
            AND subject_id=? AND state IN ('WATCHLIST','VALIDATING')""", (implementation_id,))
        for subject_type, subject_ids in (("IMPLEMENTATION", [implementation_id]), ("CAPABILITY", targets)):
            for subject_id in subject_ids:
                connection.execute("""INSERT INTO personal_states(subject_type,subject_id,state,evidence_ref)
                    VALUES (?,?,?,?) ON CONFLICT(subject_type,subject_id,state) DO UPDATE SET
                    evidence_ref=excluded.evidence_ref,updated_at=CURRENT_TIMESTAMP""",
                    (subject_type, subject_id, state, evidence_ref))
        connection.execute("""UPDATE capability_implementations SET lifecycle_state=?, updated_at=CURRENT_TIMESTAMP
            WHERE implementation_id=?""", (activation_state, implementation_id))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def revoke_activation_availability(db_path: str | Path, repository_id: int) -> None:
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute("""SELECT i.implementation_id FROM capability_implementations i
            JOIN capability_sources s ON s.source_id=i.source_id WHERE s.github_repository_id=?""",
            (repository_id,)).fetchone()
        if row is None:
            return
        implementation_id = row[0]
        connection.execute("""DELETE FROM personal_states WHERE subject_type='IMPLEMENTATION'
            AND subject_id=? AND state='AVAILABLE'""", (implementation_id,))
        connection.execute("""UPDATE capability_implementations SET lifecycle_state='ROLLED_BACK',
            updated_at=CURRENT_TIMESTAMP WHERE implementation_id=?""", (implementation_id,))
        capability_ids = [item[0] for item in connection.execute(
            "SELECT capability_id FROM implementation_capabilities WHERE implementation_id=?", (implementation_id,)
        )]
        for capability_id in capability_ids:
            other = connection.execute("""SELECT 1 FROM implementation_capabilities m
                JOIN capability_implementations i ON i.implementation_id=m.implementation_id
                JOIN capability_sources s ON s.source_id=i.source_id
                JOIN activation_records a ON a.github_repository_id=s.github_repository_id
                WHERE m.capability_id=? AND i.implementation_id<>? AND a.activation_state IN ('TRIAL_ENABLED','USED')
                LIMIT 1""", (capability_id, implementation_id)).fetchone()
            if not other:
                connection.execute("""DELETE FROM personal_states WHERE subject_type='CAPABILITY'
                    AND subject_id=? AND state='AVAILABLE'""", (capability_id,))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_capability_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS capability_schema_meta (
            schema_version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS implementation_policy_facts (
            repository_id INTEGER PRIMARY KEY,
            facts_json TEXT NOT NULL,
            evidence_ref TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS capability_migrations (
            migration_name TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS capability_sources (
            source_id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            url TEXT NOT NULL,
            github_repository_id INTEGER UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS capability_implementations (
            implementation_id TEXT PRIMARY KEY,
            source_id TEXT REFERENCES capability_sources(source_id),
            name TEXT NOT NULL,
            implementation_type TEXT NOT NULL,
            lifecycle_state TEXT NOT NULL DEFAULT 'OBSERVED',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS capabilities (
            capability_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS implementation_capabilities (
            implementation_id TEXT NOT NULL REFERENCES capability_implementations(implementation_id),
            capability_id TEXT NOT NULL REFERENCES capabilities(capability_id),
            delta_kind TEXT NOT NULL CHECK(delta_kind IN ('NEW_CAPABILITY','OVERLAP','REPLACEMENT','COMPLEMENT','NO_MEANINGFUL_DELTA')),
            evidence_ref TEXT NOT NULL,
            PRIMARY KEY (implementation_id, capability_id)
        );
        CREATE TABLE IF NOT EXISTS methods (
            method_id TEXT PRIMARY KEY,
            source_id TEXT REFERENCES capability_sources(source_id),
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS method_evidence (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            method_id TEXT NOT NULL REFERENCES methods(method_id),
            evidence_type TEXT NOT NULL,
            evidence_ref TEXT NOT NULL,
            mechanism TEXT NOT NULL DEFAULT '',
            qualifies INTEGER NOT NULL DEFAULT 0,
            observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(method_id, evidence_type, evidence_ref)
        );
        CREATE TABLE IF NOT EXISTS capability_relations (
            from_capability_id TEXT NOT NULL REFERENCES capabilities(capability_id),
            relation_type TEXT NOT NULL CHECK(relation_type IN ('DEPENDS_ON','REPLACES','OVERLAPS','COMPLEMENTS','CONFLICTS_WITH')),
            to_capability_id TEXT NOT NULL REFERENCES capabilities(capability_id),
            evidence_ref TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(from_capability_id, relation_type, to_capability_id)
        );
        CREATE TABLE IF NOT EXISTS personal_states (
            subject_type TEXT NOT NULL CHECK(subject_type IN ('CAPABILITY','IMPLEMENTATION','METHOD')),
            subject_id TEXT NOT NULL,
            state TEXT NOT NULL,
            evidence_ref TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(subject_type, subject_id, state)
        );
        CREATE TABLE IF NOT EXISTS source_freshness (
            source_id TEXT PRIMARY KEY REFERENCES capability_sources(source_id),
            current_head_sha TEXT,
            current_release_tag TEXT,
            current_release_published_at TEXT,
            current_readme_sha TEXT,
            current_repository_updated_at TEXT,
            current_repository_pushed_at TEXT,
            reviewed_head_sha TEXT,
            reviewed_release_tag TEXT,
            reviewed_readme_sha TEXT,
            last_upstream_check TEXT,
            last_upstream_attempt TEXT,
            last_upstream_change TEXT,
            last_review TEXT,
            upstream_freshness TEXT NOT NULL DEFAULT 'UNKNOWN',
            review_freshness TEXT NOT NULL DEFAULT 'UNKNOWN',
            last_check_status TEXT NOT NULL DEFAULT 'NEVER_CHECKED',
            last_error_class TEXT,
            last_error_code TEXT
        );
        CREATE TABLE IF NOT EXISTS upstream_check_runs (
            run_id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            completed_at TEXT,
            status TEXT NOT NULL,
            checked_count INTEGER NOT NULL DEFAULT 0,
            baseline_count INTEGER NOT NULL DEFAULT 0,
            no_change_count INTEGER NOT NULL DEFAULT 0,
            changed_count INTEGER NOT NULL DEFAULT 0,
            failure_count INTEGER NOT NULL DEFAULT 0,
            request_count INTEGER NOT NULL DEFAULT 0,
            failure_class TEXT,
            deferred_count INTEGER NOT NULL DEFAULT 0,
            deferred_reason TEXT
        );
        CREATE TABLE IF NOT EXISTS upstream_deferred_sources (
            source_id TEXT PRIMARY KEY REFERENCES capability_sources(source_id) ON DELETE CASCADE,
            deferred_at TEXT NOT NULL,
            reason TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS delta_review_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES capability_sources(source_id),
            old_head_sha TEXT,
            new_head_sha TEXT,
            old_release_tag TEXT,
            new_release_tag TEXT,
            trigger_reason TEXT NOT NULL,
            suggested_outcome TEXT,
            change_summary TEXT,
            review_outcome TEXT,
            review_evidence TEXT,
            review_attempts INTEGER NOT NULL DEFAULT 0,
            review_error TEXT,
            reviewed_at TEXT,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_active_delta_review_per_source
        ON delta_review_queue(source_id)
        WHERE status IN ('PENDING','PROCESSING');
        """
    )
    connection.execute(
        "INSERT OR IGNORE INTO capability_schema_meta(schema_version) VALUES (?)",
        (SCHEMA_VERSION,),
    )
    monitor_columns = {row[1] for row in connection.execute("PRAGMA table_info(upstream_check_runs)")}
    if "deferred_count" not in monitor_columns:
        connection.execute("ALTER TABLE upstream_check_runs ADD COLUMN deferred_count INTEGER NOT NULL DEFAULT 0")
    if "deferred_reason" not in monitor_columns:
        connection.execute("ALTER TABLE upstream_check_runs ADD COLUMN deferred_reason TEXT")
    columns = {row[1] for row in connection.execute("PRAGMA table_info(delta_review_queue)")}
    for column, definition in {
        "review_evidence": "TEXT", "suggested_outcome": "TEXT", "change_summary": "TEXT",
        "review_attempts": "INTEGER NOT NULL DEFAULT 0", "review_error": "TEXT", "reviewed_at": "TEXT",
    }.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE delta_review_queue ADD COLUMN {column} {definition}")
    if 'last_upstream_attempt' not in {row[1] for row in connection.execute("PRAGMA table_info(source_freshness)")}:
        connection.execute("ALTER TABLE source_freshness ADD COLUMN last_upstream_attempt TEXT")
        # Legacy failure timestamps describe attempts, not successful evidence.
        # The previous success time is unknown; fingerprints/history are retained.
        connection.execute("UPDATE source_freshness SET last_upstream_attempt=last_upstream_check")
        connection.execute("UPDATE source_freshness SET last_upstream_check=NULL WHERE last_check_status='CHECK_FAILED'")


def upstream_backlog(connection):
    """Read legacy deferrals without rewriting old checks. Give real failures precedence."""
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    failures, deferred = {}, {}
    if "source_freshness" in tables:
        for source, kind, code in connection.execute("""
            SELECT source_id,last_error_class,last_error_code FROM source_freshness
            WHERE last_check_status='CHECK_FAILED'
        """):
            if code in DEFERRED_CHECK_CODES:
                deferred[source] = {"source_id": source, "reason": code}
            else:
                failures[source] = {"source_id": source, "last_error_class": kind, "last_error_code": code}
    if "upstream_deferred_sources" in tables:
        for source, code in connection.execute("SELECT source_id,reason FROM upstream_deferred_sources"):
            if source not in failures:
                deferred[source] = {"source_id": source, "reason": code}
    return list(failures.values()), list(deferred.values())


@dataclass
class CapabilityStore:
    path: Path

    def __init__(self, path: str | Path):
        self.path = Path(path)

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            initialize_capability_schema(connection)
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def upsert_source(
        self,
        source_id: str,
        source_type: str,
        canonical_name: str,
        url: str,
        github_repository_id: int | None = None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO capability_sources
                (source_id,source_type,canonical_name,url,github_repository_id)
                VALUES (?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                source_type=excluded.source_type,canonical_name=excluded.canonical_name,
                url=excluded.url,github_repository_id=excluded.github_repository_id,
                updated_at=CURRENT_TIMESTAMP""",
                (source_id, source_type, canonical_name, url, github_repository_id),
            )

    def upsert_implementation(
        self,
        implementation_id: str,
        source_id: str | None,
        name: str,
        implementation_type: str,
        lifecycle_state: str = "OBSERVED",
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO capability_implementations
                (implementation_id,source_id,name,implementation_type,lifecycle_state)
                VALUES (?,?,?,?,?)
                ON CONFLICT(implementation_id) DO UPDATE SET
                source_id=excluded.source_id,name=excluded.name,
                implementation_type=excluded.implementation_type,
                lifecycle_state=excluded.lifecycle_state,updated_at=CURRENT_TIMESTAMP""",
                (implementation_id, source_id, name, implementation_type, lifecycle_state),
            )

    def upsert_capability(self, capability_id: str, name: str, description: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO capabilities(capability_id,name,description) VALUES (?,?,?)
                ON CONFLICT(capability_id) DO UPDATE SET name=excluded.name,
                description=excluded.description,updated_at=CURRENT_TIMESTAMP""",
                (capability_id, name, description),
            )

    def link_implementation_capability(
        self,
        implementation_id: str,
        capability_id: str,
        delta_kind: str,
        evidence_ref: str,
    ) -> None:
        if delta_kind not in DELTA_KINDS:
            raise ValueError(f"unsupported capability delta: {delta_kind}")
        if not evidence_ref.strip():
            raise ValueError("capability mapping requires evidence")
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO implementation_capabilities
                (implementation_id,capability_id,delta_kind,evidence_ref) VALUES (?,?,?,?)
                ON CONFLICT(implementation_id,capability_id) DO UPDATE SET
                delta_kind=excluded.delta_kind,evidence_ref=excluded.evidence_ref""",
                (implementation_id, capability_id, delta_kind, evidence_ref),
            )

    def upsert_method(
        self,
        method_id: str,
        source_id: str | None,
        name: str,
        description: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO methods(method_id,source_id,name,description) VALUES (?,?,?,?)
                ON CONFLICT(method_id) DO UPDATE SET source_id=excluded.source_id,
                name=excluded.name,description=excluded.description,updated_at=CURRENT_TIMESTAMP""",
                (method_id, source_id, name, description),
            )

    def record_method_evidence(
        self,
        method_id: str,
        evidence_type: str,
        evidence_ref: str,
        mechanism: str,
        qualifies: bool,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO method_evidence
                (method_id,evidence_type,evidence_ref,mechanism,qualifies) VALUES (?,?,?,?,?)
                ON CONFLICT(method_id,evidence_type,evidence_ref) DO UPDATE SET
                mechanism=excluded.mechanism,qualifies=excluded.qualifies""",
                (method_id, evidence_type, evidence_ref, mechanism, int(qualifies)),
            )

    def record_method_use(self, root, evidence_file):
        """One reversible workflow use is enough; no executable qualification."""
        import hashlib
        import json
        from .protected_roots import check_target
        root = Path(root).absolute()
        if (check_target(root, self.path) != Path(self.path).absolute()
                or not Path(self.path).absolute().is_relative_to(root)):
            raise ValueError('METHOD_DATABASE_OUTSIDE_PROJECT')
        original = Path(evidence_file)
        original = original if original.is_absolute() else root / original
        path = check_target(root, original)
        if (path != original.absolute() or not path.is_relative_to(root / 'state/method-use')
                or not path.is_file() or path.stat().st_size > 50000):
            raise ValueError('BOUNDED_METHOD_USE_EVIDENCE_REQUIRED')
        value = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(value, dict) or not all(isinstance(value.get(k), str) and value[k].strip()
                for k in ('method_id', 'workflow', 'mechanism', 'result', 'benefit', 'rollback'))
                or value.get('outcome') != 'SUCCESS' or self.get_method(value['method_id']) is None):
            raise ValueError('KNOWN_METHOD_AND_SUCCESSFUL_WORKFLOW_USE_REQUIRED')
        artifacts = {}
        for key in ('mechanism', 'result'):
            original = root / value[key]
            target = check_target(root, original)
            if (target != original.absolute() or not target.is_relative_to(root)
                    or not target.is_file() or not 0 < target.stat().st_size <= 200000):
                raise ValueError('METHOD_WORKFLOW_ARTIFACT_REQUIRED')
            artifacts[key] = hashlib.sha256(target.read_bytes()).hexdigest()
        # Replaying the same use keeps the existing unique evidence rows.
        use_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for key, kind in [('mechanism', 'WORKFLOW_MECHANISM'), ('result', 'VERIFIED_USE')]:
            self.record_method_evidence(value['method_id'], kind,
                value[key] + '#sha256=' + artifacts[key] + ';use=' + use_digest,
                value['workflow'] + '；' + value['benefit'] + '；回滚：' + value['rollback'], True)
        return self.get_method(value['method_id'])

    def set_personal_state(
        self, subject_type: str, subject_id: str, state: str, evidence_ref: str
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO personal_states(subject_type,subject_id,state,evidence_ref)
                VALUES (?,?,?,?) ON CONFLICT(subject_type,subject_id,state) DO UPDATE SET
                evidence_ref=excluded.evidence_ref,updated_at=CURRENT_TIMESTAMP""",
                (subject_type, subject_id, state, evidence_ref),
            )

    def upsert_capability_relation(
        self,
        from_capability_id: str,
        relation_type: str,
        to_capability_id: str,
        evidence_ref: str,
    ) -> None:
        if relation_type not in RELATION_TYPES:
            raise ValueError(f"unsupported capability relation: {relation_type}")
        if not evidence_ref.strip():
            raise ValueError("capability relation requires evidence")
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO capability_relations
                (from_capability_id,relation_type,to_capability_id,evidence_ref)
                VALUES (?,?,?,?) ON CONFLICT(from_capability_id,relation_type,to_capability_id)
                DO UPDATE SET evidence_ref=excluded.evidence_ref""",
                (from_capability_id, relation_type, to_capability_id, evidence_ref),
            )

    @staticmethod
    def _method_state(connection: sqlite3.Connection, method_id: str) -> str:
        types = {
            row[0]
            for row in connection.execute(
                "SELECT evidence_type FROM method_evidence WHERE method_id=? AND qualifies=1",
                (method_id,),
            )
        }
        if {"WORKFLOW_MECHANISM", "VERIFIED_USE"}.issubset(types):
            return "ADOPTED"
        return "KNOWLEDGE_REFERENCE"

    def get_method(self, method_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM methods WHERE method_id=?", (method_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["evidence"] = [
                dict(item)
                for item in connection.execute(
                    "SELECT * FROM method_evidence WHERE method_id=? ORDER BY id", (method_id,)
                )
            ]
            result["adoption_state"] = self._method_state(connection, method_id)
            return result

    def get_capability(self, capability_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM capabilities WHERE capability_id=?", (capability_id,)
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["implementations"] = [
                dict(item)
                for item in connection.execute(
                    """SELECT i.*,m.delta_kind,m.evidence_ref
                    FROM implementation_capabilities m
                    JOIN capability_implementations i USING(implementation_id)
                    WHERE m.capability_id=? ORDER BY i.implementation_id""",
                    (capability_id,),
                )
            ]
            result["personal_states"] = [
                dict(item)
                for item in connection.execute(
                    """SELECT state,evidence_ref,updated_at FROM personal_states
                    WHERE subject_type='CAPABILITY' AND subject_id=? ORDER BY state""",
                    (capability_id,),
                )
            ]
            return result

    def get_implementation(self, implementation_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM capability_implementations WHERE implementation_id=?",
                (implementation_id,),
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["capabilities"] = [
                dict(item)
                for item in connection.execute(
                    """SELECT c.*,m.delta_kind,m.evidence_ref
                    FROM implementation_capabilities m JOIN capabilities c USING(capability_id)
                    WHERE m.implementation_id=? ORDER BY c.capability_id""",
                    (implementation_id,),
                )
            ]
            result["personal_states"] = [
                dict(item)
                for item in connection.execute(
                    """SELECT state,evidence_ref,updated_at FROM personal_states
                    WHERE subject_type='IMPLEMENTATION' AND subject_id=? ORDER BY state""",
                    (implementation_id,),
                )
            ]
            return result

    def list_capability_relations(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM capability_relations ORDER BY from_capability_id,relation_type,to_capability_id"
            )]

    def library_snapshot(self) -> dict[str, Any]:
        with self._connect() as connection:
            sources = [dict(row) for row in connection.execute(
                "SELECT * FROM capability_sources ORDER BY canonical_name"
            )]
            implementations = [dict(row) for row in connection.execute(
                "SELECT * FROM capability_implementations ORDER BY implementation_id"
            )]
            capabilities = [dict(row) for row in connection.execute(
                "SELECT * FROM capabilities ORDER BY capability_id"
            )]
            methods = []
            for row in connection.execute("SELECT * FROM methods ORDER BY method_id"):
                item = dict(row)
                item["adoption_state"] = self._method_state(connection, item["method_id"])
                methods.append(item)
            return {
                "sources": sources,
                "implementations": implementations,
                "capabilities": capabilities,
                "methods": methods,
                "adopted_methods": [item for item in methods if item["adoption_state"] == "ADOPTED"],
            }

    def list_monitor_sources(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            return [dict(row) for row in connection.execute("""
                SELECT s.*,
                    CASE
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION' AND p.state='USED')
                            THEN 'USED'
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION'
                            AND p.state='APPROVED_WAITING_VALIDATION') THEN 'APPROVED_WAITING_VALIDATION'
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION'
                            AND p.state='HUMAN_DECISION') THEN 'HUMAN_DECISION'
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION'
                            AND p.state='VALIDATION_FAILED') THEN 'VALIDATION_FAILED'
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION'
                            AND p.state='ARCHIVED') THEN 'ARCHIVED'
                        WHEN EXISTS(SELECT 1 FROM methods m WHERE m.source_id=s.source_id)
                            THEN 'METHOD_SOURCE'
                        WHEN EXISTS(SELECT 1 FROM personal_states p JOIN capability_implementations i
                            ON i.implementation_id=p.subject_id
                            WHERE i.source_id=s.source_id AND p.subject_type='IMPLEMENTATION'
                            AND p.state='REJECTED') THEN 'REJECTED'
                        ELSE 'WATCHLIST'
                    END AS monitoring_state
                FROM capability_sources s
                LEFT JOIN source_freshness f ON f.source_id=s.source_id
                LEFT JOIN upstream_deferred_sources d ON d.source_id=s.source_id
                WHERE s.source_type='GITHUB_REPOSITORY'
                ORDER BY CASE WHEN f.last_check_status='CHECK_FAILED' OR d.source_id IS NOT NULL THEN 0 ELSE 1 END,
                    COALESCE(d.deferred_at, f.last_upstream_attempt, f.last_upstream_check, ''), s.canonical_name
            """)]

    def get_source_freshness(self, source_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM source_freshness WHERE source_id=?", (source_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_source_failures(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM source_freshness WHERE last_check_status='CHECK_FAILED'")
                if row["last_error_code"] not in DEFERRED_CHECK_CODES]

    def record_source_baseline(self, source_id: str, fingerprint: Any, checked_at: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM upstream_deferred_sources WHERE source_id=?", (source_id,))
            connection.execute("""
                INSERT INTO source_freshness(
                    source_id,current_head_sha,current_release_tag,current_release_published_at,
                    current_readme_sha,current_repository_updated_at,current_repository_pushed_at,
                    last_upstream_check,last_upstream_attempt,upstream_freshness,review_freshness,last_check_status)
                VALUES(?,?,?,?,?,?,?,?,?,'BASELINE_CAPTURED','UNKNOWN','BASELINE_CAPTURED')
                ON CONFLICT(source_id) DO UPDATE SET
                    current_head_sha=excluded.current_head_sha,
                    current_release_tag=excluded.current_release_tag,
                    current_release_published_at=excluded.current_release_published_at,
                    current_readme_sha=excluded.current_readme_sha,
                    current_repository_updated_at=excluded.current_repository_updated_at,
                    current_repository_pushed_at=excluded.current_repository_pushed_at,
                    last_upstream_check=excluded.last_upstream_check,
                    last_upstream_attempt=excluded.last_upstream_attempt,
                    upstream_freshness='BASELINE_CAPTURED',
                    review_freshness='UNKNOWN',
                    last_check_status='BASELINE_CAPTURED',
                    last_error_class=NULL,last_error_code=NULL
                WHERE source_freshness.current_head_sha IS NULL
            """, (
                source_id, fingerprint.head_sha, fingerprint.release_tag,
                fingerprint.release_published_at, fingerprint.readme_sha,
                fingerprint.repository_updated_at, fingerprint.repository_pushed_at,
                checked_at, checked_at,
            ))

    def record_source_check(
        self, source_id: str, fingerprint: Any, checked_at: str,
        changed: bool, queue_review: bool, review_outcome: str | None,
        trigger_reason: str, change_summary: str = "",
    ) -> bool:
        with self._connect() as connection:
            connection.execute("DELETE FROM upstream_deferred_sources WHERE source_id=?", (source_id,))
            old = connection.execute(
                "SELECT * FROM source_freshness WHERE source_id=?", (source_id,)
            ).fetchone()
            if old is None:
                raise ValueError(f"source baseline missing: {source_id}")
            previously_stale = old["review_freshness"] == "STALE"
            review_stale = queue_review or previously_stale
            connection.execute("""
                UPDATE source_freshness SET
                    current_head_sha=?,current_release_tag=?,current_release_published_at=?,
                    current_readme_sha=?,current_repository_updated_at=?,current_repository_pushed_at=?,
                    last_upstream_check=?,last_upstream_attempt=?,last_upstream_change=CASE WHEN ? THEN ? ELSE last_upstream_change END,
                    upstream_freshness=?,review_freshness=?,last_check_status=?,
                    last_error_class=NULL,last_error_code=NULL
                WHERE source_id=?
            """, (
                fingerprint.head_sha, fingerprint.release_tag,
                fingerprint.release_published_at, fingerprint.readme_sha,
                fingerprint.repository_updated_at, fingerprint.repository_pushed_at,
                checked_at, checked_at, int(changed), checked_at,
                "CHANGED" if changed or previously_stale else "UNCHANGED",
                "STALE" if review_stale else old["review_freshness"],
                "CHANGE_DETECTED" if changed else "NO_CHANGE",
                source_id,
            ))
            pending = connection.execute("""
                SELECT * FROM delta_review_queue
                WHERE source_id=? AND status IN ('PENDING','PROCESSING')
            """, (source_id,)).fetchone()
            if not queue_review and pending is None:
                return False
            # A released version can acquire more commits while awaiting review.
            # Keep the original comparison baseline and never reuse a review ID
            # for a new target. Late answers then cannot close a newer change.
            before_sha, before_tag = old["current_head_sha"], old["current_release_tag"]
            attempts, error = 0, None
            if pending:
                if (pending["new_head_sha"] == fingerprint.head_sha
                        and pending["new_release_tag"] == fingerprint.release_tag):
                    return False
                before_sha, before_tag = pending["old_head_sha"], pending["old_release_tag"]
                if not queue_review:
                    # A minor follow-up is not a fresh allowance for model retries.
                    attempts, error = pending["review_attempts"], pending["review_error"]
                    trigger_reason, review_outcome = pending["trigger_reason"], pending["suggested_outcome"]
                    prior = pending["change_summary"] or ""
                    change_summary = (prior if not change_summary or change_summary in prior else
                                      prior[:3600] + "\nFollow-up at " + fingerprint.head_sha + ": " + change_summary)
                connection.execute("""
                    UPDATE delta_review_queue SET status='SUPERSEDED',updated_at=?
                    WHERE id=? AND status IN ('PENDING','PROCESSING')
                """, (checked_at, pending["id"]))
            connection.execute("""
                INSERT INTO delta_review_queue(
                    source_id,old_head_sha,new_head_sha,old_release_tag,new_release_tag,
                    trigger_reason,suggested_outcome,change_summary,review_attempts,review_error)
                VALUES(?,?,?,?,?,?,?,?,?,?)
            """, (
                source_id, before_sha, fingerprint.head_sha, before_tag, fingerprint.release_tag,
                trigger_reason, review_outcome, change_summary[:5000], attempts, error,
            ))
            return True

    def record_source_failure(
        self, source_id: str, checked_at: str, failure_class: str, failure_code: str
    ) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM upstream_deferred_sources WHERE source_id=?", (source_id,))
            connection.execute("""
                INSERT INTO source_freshness(
                    source_id,last_upstream_attempt,last_check_status,last_error_class,last_error_code)
                VALUES(?,?,'CHECK_FAILED',?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                    last_upstream_attempt=excluded.last_upstream_attempt,
                    last_check_status=excluded.last_check_status,
                    last_error_class=excluded.last_error_class,
                    last_error_code=excluded.last_error_code
            """, (source_id, checked_at, failure_class, failure_code))

    def list_delta_reviews(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as connection:
            if status is None:
                rows = connection.execute("SELECT * FROM delta_review_queue ORDER BY id").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM delta_review_queue WHERE status=? ORDER BY id", (status,)
                ).fetchall()
            return [dict(row) for row in rows]

    def delta_targets(self, review_id: int | None = None) -> list[dict[str, Any]]:
        """Return pending targets, or an exact ID for verifying a projection retry."""
        with self._connect() as connection:
            return [dict(row) for row in connection.execute("""
                SELECT q.*, s.github_repository_id, s.canonical_name,
                       (f.current_head_sha IS NOT NULL AND f.current_head_sha=q.new_head_sha
                        AND f.current_release_tag IS q.new_release_tag) AS target_current
                FROM delta_review_queue q JOIN capability_sources s USING(source_id)
                LEFT JOIN source_freshness f USING(source_id)
                WHERE (q.status='PENDING' AND ? IS NULL) OR q.id=?
                ORDER BY q.id
            """, (review_id, review_id))]

    def complete_delta_review(
        self, review_id: int, outcome: str, evidence: str, reviewed_at: str
    ) -> None:
        allowed = {
            "NO_RELEVANT_CHANGE", "REVIEW_STILL_VALID", "REVIEW_UPDATED",
            "REVALIDATION_REQUIRED", "OWNER_DECISION_MAY_CHANGE",
        }
        if outcome not in allowed or not evidence.strip():
            raise ValueError("delta review requires a valid outcome and evidence")
        with self._connect() as connection:
            review = connection.execute(
                "SELECT * FROM delta_review_queue WHERE id=? AND status='PENDING'",
                (review_id,),
            ).fetchone()
            if review is None:
                raise ValueError("pending delta review not found")
            freshness = connection.execute(
                "SELECT * FROM source_freshness WHERE source_id=?",
                (review["source_id"],),
            ).fetchone()
            if freshness is None or freshness["current_head_sha"] != review["new_head_sha"] or freshness["current_release_tag"] != review["new_release_tag"]:
                raise ValueError("upstream changed again; refresh review evidence first")
            connection.execute("""
                UPDATE delta_review_queue SET status='REVIEWED',review_outcome=?,
                    review_evidence=?,review_error=NULL,reviewed_at=?,updated_at=? WHERE id=?
            """, (outcome, evidence.strip(), reviewed_at, reviewed_at, review_id))
            connection.execute("""
                UPDATE source_freshness SET reviewed_head_sha=current_head_sha,
                    reviewed_release_tag=current_release_tag,
                    reviewed_readme_sha=current_readme_sha,
                    last_review=?,review_freshness='CURRENT',
                    upstream_freshness='UNCHANGED'
                WHERE source_id=?
            """, (reviewed_at, review["source_id"]))

    def record_delta_review_failure(self, review_id: int, failure_code: str) -> None:
        with self._connect() as connection:
            connection.execute("""
                UPDATE delta_review_queue SET review_attempts=review_attempts+1,
                    review_error=?,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND status='PENDING'
            """, (failure_code[:100], review_id))

    def record_upstream_run(self, record: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO upstream_check_runs(
                    run_id,started_at,completed_at,status,checked_count,baseline_count,
                    no_change_count,changed_count,failure_count,request_count,failure_class,
                    deferred_count,deferred_reason)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                record["run_id"], record["started_at"], record["completed_at"],
                record["status"], record["checked"], record["baseline_captured"],
                record["no_change"], record["changes_detected"], record["failures"],
                record["request_count"], record.get("failure_class"),
                record.get("deferred", 0), record.get("deferred_reason"),
            ))
            # Store outstanding work separately. A skipped request cannot change
            # the last real attempt, the successful version or its review status.
            connection.executemany("""
                INSERT INTO upstream_deferred_sources(source_id,deferred_at,reason)
                VALUES(?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                    deferred_at=excluded.deferred_at, reason=excluded.reason
            """, [(source, record["started_at"], record["deferred_reason"])
                  for source in record.get("deferred_source_ids", ())])

    def _sync_registry_knowledge(self, registry: dict) -> None:
        """Add reviewed-source knowledge only; never overwrite local lifecycle facts."""
        definitions = {c['id']: c for c in registry['capabilities']}
        methods = {m['id']: m for m in registry['methods']}
        with self._connect() as connection:
            for source in registry['sources']:
                rows = connection.execute('''SELECT i.implementation_id,s.source_id FROM capability_sources s
                    JOIN capability_implementations i USING(source_id)
                    JOIN chancellor_decisions d ON d.github_repository_id=s.github_repository_id
                    WHERE lower(s.canonical_name)=?''', (source['repository'].lower(),)).fetchall()
                for implementation in rows:
                    for mapping in source['capabilities']:
                        c = definitions[mapping['capability_id']]
                        connection.execute('INSERT OR IGNORE INTO capabilities(capability_id,name,description) VALUES (?,?,?)',
                                           (c['id'], c['name'], c['description']))
                        connection.execute('''INSERT OR IGNORE INTO implementation_capabilities
                            (implementation_id,capability_id,delta_kind,evidence_ref) VALUES (?,?,?,?)''',
                            (implementation['implementation_id'], c['id'], mapping['delta'], 'registry:v1 source mapping hypothesis'))
                    for method_id in source['methods']:
                        m = methods[method_id]
                        connection.execute('INSERT OR IGNORE INTO methods(method_id,source_id,name,description) VALUES (?,?,?,?)',
                                           (m['id'], implementation['source_id'], m['name'], m['description']))
            known = {r[0] for r in connection.execute('SELECT capability_id FROM capabilities')}
            for relation in registry['relations']:
                if relation['from'] in known and relation['to'] in known:
                    connection.execute('''INSERT OR IGNORE INTO capability_relations
                        (from_capability_id,relation_type,to_capability_id,evidence_ref) VALUES (?,?,?,?)''',
                        (relation['from'], relation['relation'], relation['to'], relation['evidence']))

    def migrate_reviewed_sources(self) -> dict[str, int]:
        registry = load_registry()
        definitions = {c['id']: c for c in registry['capabilities']}
        methods = {m['id']: m for m in registry['methods']}
        sources = {s['repository'].lower(): s for s in registry['sources']}
        with self._connect() as connection:
            migrated = connection.execute(
                "SELECT 1 FROM capability_migrations WHERE migration_name='reviewed_sources_v1'"
            ).fetchone()
            rows = connection.execute(
                """SELECT r.github_repository_id,r.canonical_owner_repo,r.url,
                COALESCE(a.activation_state,'') activation_state,
                COALESCE(a.evidence_maturity,'') evidence_maturity,
                COALESCE(a.isolated_test_status,'') isolated_test_status,
                COALESCE(a.trial_status,'') trial_status,
                COALESCE(a.rollback_status,'') rollback_status,
                COALESCE(a.real_use_outcome,'') real_use_outcome,
                (SELECT label FROM user_feedback f WHERE f.github_repository_id=r.github_repository_id
                 ORDER BY f.id DESC LIMIT 1) feedback_label,
                (SELECT status FROM activation_queue q WHERE q.repository_id=r.github_repository_id
                 ORDER BY q.id DESC LIMIT 1) queue_status
                FROM repositories r
                JOIN chancellor_decisions d USING(github_repository_id)
                LEFT JOIN activation_records a USING(github_repository_id)
                WHERE NOT EXISTS (SELECT 1 FROM capability_sources s WHERE s.github_repository_id=r.github_repository_id)
                ORDER BY r.github_repository_id"""
            ).fetchall()
        if migrated and not rows:
            self._sync_registry_knowledge(registry)
            snapshot = self.library_snapshot()
            return {
                "reviewed_sources": len(snapshot["sources"]),
                "implementations": len(snapshot["implementations"]),
                "capabilities": len(snapshot["capabilities"]),
                "methods": len(snapshot["methods"]),
                "adopted_methods": len(snapshot["adopted_methods"]),
            }
        if not rows:
            return {"reviewed_sources": 0, "implementations": 0, "capabilities": 0, "methods": 0, "adopted_methods": 0}
        for row in rows:
            repository_id = int(row["github_repository_id"])
            repository = str(row["canonical_owner_repo"])
            repository_key = repository.lower()
            source_id = f"github:{repository_id}"
            implementation_id = f"impl:{repository}"
            self.upsert_source(
                source_id,
                "GITHUB_REPOSITORY",
                repository,
                str(row["url"]),
                repository_id,
            )
            self.upsert_implementation(
                implementation_id,
                source_id,
                repository.rsplit("/", 1)[-1],
                "TOOL_OR_WORKFLOW",
                str(row["activation_state"] or "OBSERVED"),
            )
            source = sources.get(repository_key, {'capabilities': [], 'methods': []})
            for mapping in source['capabilities']:
                capability_id, delta_kind = mapping['capability_id'], mapping['delta']
                definition = definitions[capability_id]
                self.upsert_capability(capability_id, definition['name'], definition['description'])
                self.link_implementation_capability(
                    implementation_id,
                    capability_id,
                    delta_kind,
                    f"V0.9 decision and source review: {repository}",
                )
            for method_id in source['methods']:
                method = methods[method_id]
                self.upsert_method(method_id, source_id, method['name'], method['description'])
                self.record_method_evidence(
                    method_id,
                    "DISTILLED_REFERENCE",
                    f"source:{repository}",
                    "Repository review and local summary; no qualifying workflow mechanism or use record found",
                    qualifies=False,
                )
            with self._connect() as connection:
                connection.execute(
                    """DELETE FROM personal_states WHERE subject_type='IMPLEMENTATION'
                    AND subject_id=? AND evidence_ref LIKE 'migration:%'""",
                    (implementation_id,),
                )
            if (row["activation_state"] == "USED"
                    and row["evidence_maturity"] == "USED" and row["isolated_test_status"] == "PASS"
                    and row['trial_status'] == 'ENABLED_CONTROLLED' and row['rollback_status'] == 'READY'
                    and row["real_use_outcome"] == "USED_SUCCESSFULLY"):
                for state in ("VERIFIED", "USED", "AVAILABLE"):
                    self.set_personal_state(
                        "IMPLEMENTATION", implementation_id, state, "migration: activation and real-use evidence"
                    )
                    # A multi-capability source does not prove every hypothesis was used.
                    for mapping in source['capabilities'] if len(source['capabilities']) == 1 else []:
                        self.set_personal_state("CAPABILITY", mapping['capability_id'], state,
                                                "migration: controlled activation and real-use evidence")
            elif row["feedback_label"] == "APPROVE_FOR_REVIEW":
                state = "VALIDATING" if row["queue_status"] == "PROCESSING" else "APPROVED_WAITING_VALIDATION"
                self.set_personal_state("IMPLEMENTATION", implementation_id, state, "migration: owner feedback APPROVE_FOR_REVIEW")
            elif row["activation_state"] == "BLOCKED_HUMAN":
                self.set_personal_state("IMPLEMENTATION", implementation_id, "HUMAN_DECISION", "migration: sensitive boundary unresolved")
            elif row["activation_state"] in {"FAILED_WITH_EXPLAINED_REASON", "ISOLATED_TEST_FAIL", "STATIC_ANALYSIS_FAIL"}:
                self.set_personal_state("IMPLEMENTATION", implementation_id, "VALIDATION_FAILED", "migration: controlled activation stopped safely")
            elif row["feedback_label"] in {"NOT_USEFUL", "TOO_RISKY"}:
                self.set_personal_state("IMPLEMENTATION", implementation_id, "REJECTED", "migration: owner rejection evidence")
            else:
                self.set_personal_state("IMPLEMENTATION", implementation_id, "WATCHLIST", "migration: reviewed reference only")
        for item in registry['relations']:
            from_id, relation, to_id, evidence = item['from'], item['relation'], item['to'], item['evidence']
            if self.get_capability(from_id) and self.get_capability(to_id):
                self.upsert_capability_relation(from_id, relation, to_id, evidence)
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO capability_migrations(migration_name) VALUES ('reviewed_sources_v1')"
            )
        self._sync_registry_knowledge(registry)
        snapshot = self.library_snapshot()
        return {
            "reviewed_sources": len(snapshot["sources"]),
            "implementations": len(snapshot["implementations"]),
            "capabilities": len(snapshot["capabilities"]),
            "methods": len(snapshot["methods"]),
            "adopted_methods": len(snapshot["adopted_methods"]),
        }
