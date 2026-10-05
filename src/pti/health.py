import json
import sqlite3
import subprocess
import time
import os
import shutil
from pathlib import Path

from .packet_lifecycle import active_pending_count


def _task(name: str) -> dict:
    try:
        completed = subprocess.run(["schtasks", "/query", "/tn", name, "/fo", "LIST", "/v"],
                                   capture_output=True, text=True, encoding="oem", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError) as error:
        return {"name": name, "status": "QUERY_FAILED", "error": str(error)}
    values = {}
    for line in completed.stdout.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            values[key.strip()] = value.strip()
    return {"name": name, "status": values.get("Status", "UNKNOWN"),
            "last_result": values.get("Last Result", "UNKNOWN"),
            "last_run": values.get("Last Run Time", "UNKNOWN"),
            "next_run": values.get("Next Run Time", "UNKNOWN"),
            "action": values.get("Task To Run", "UNKNOWN"), "query_exit": completed.returncode}


def _latest(connection, table: str) -> dict | None:
    row = connection.execute(f"SELECT * FROM {table} ORDER BY started_at DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def _task_belongs_to_root(task: dict, root: Path) -> bool:
    action = str(task.get("action", "")).lower()
    if not action or action == "unknown":
        return False
    return str(root).lower().replace("/", "\\") in action.replace("/", "\\")


def health_report(root: str | Path) -> dict:
    root = Path(root).resolve()
    state = root / "state"
    db_path = state / "intelligence.db"
    if not db_path.is_file():
        return {
            "status": "NOT_INITIALIZED",
            'background_processing_health': 'BLOCKED',
            "active_pending": 0,
            "locks": {"scan.lock": "ABSENT", "chancellor.lock": "ABSENT"},
            "tasks": [],
            "latest_scan_run": None,
            "latest_stage_b_run": None,
            "latest_upstream_run": None,
            "decision_history_count": 0,
            "unique_decision_repositories": 0,
            "issues": ["DATABASE_NOT_INITIALIZED"],
        }
    connection = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        connection.row_factory = sqlite3.Row
        scan = _latest(connection, "scan_runs")
        stage_b = _latest(connection, "stage_b_runs")
        upstream = _latest(connection, "upstream_check_runs") if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='upstream_check_runs'"
        ).fetchone() else None
        review_exhausted = connection.execute(
            "SELECT count(*) FROM delta_review_queue WHERE status='PENDING' AND review_attempts>=3"
        ).fetchone()[0] if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='delta_review_queue'"
        ).fetchone() else 0
        history_count = connection.execute("SELECT count(*) FROM chancellor_decision_history").fetchone()[0]
        unique_history = connection.execute("SELECT count(DISTINCT github_repository_id) FROM chancellor_decision_history").fetchone()[0]
        legacy_incomplete = connection.execute("SELECT count(*) FROM scan_runs WHERE completed_at IS NULL").fetchone()[0]
        from .background_queue import inventory
        queue_inventory = inventory(root, connection)
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        human_waiting = connection.execute("SELECT count(*) FROM activation_records WHERE activation_state='BLOCKED_HUMAN'").fetchone()[0] if 'activation_records' in tables else 0
        terminal_explained = sum(json.loads(row[0]).get('ACTION') in {'IGNORE', 'ARCHIVE'} for row in
            connection.execute('SELECT decision_json FROM chancellor_decisions')) if 'chancellor_decisions' in tables else 0
    finally:
        connection.close()
    locks = {}
    stale_locks = []
    for name in ("scan.lock", "chancellor.lock"):
        path = state / name
        if not path.exists():
            locks[name] = "ABSENT"
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            age = time.time() - path.stat().st_mtime
            locks[name] = {"state": "PRESENT", "age_seconds": round(age), "metadata": payload}
            if age >= 900:
                stale_locks.append(name)
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            locks[name] = {"state": "MALFORMED", "error": str(error)}
            stale_locks.append(name)
    tasks = [_task(r"\PersonalTechIntelligence\PTI-Radar-Scan"),
             _task(r"\PersonalTechIntelligence\PTI-Chancellor")]
    tasks = [task if _task_belongs_to_root(task, root) else
             {"name": task["name"], "status": "NOT_INSTALLED", "last_result": "UNKNOWN"}
             for task in tasks]
    task_failures = [task["name"] for task in tasks
                     if _task_belongs_to_root(task, root) and task.get("last_result") not in {"0", "UNKNOWN"}
                     and not (task.get('status') == 'Running' and task.get('last_result') == '267009')]
    active = active_pending_count(root / "chancellor_pending")
    status = "HEALTHY"
    issues = []
    from .candidate_pipeline import stalled_candidates
    stalled = stalled_candidates(root)
    if stalled:
        status = "DEGRADED"
        issues.append("PIPELINE_STALLED")
    if stale_locks:
        status = "NOT_EVALUATED"
        issues.append("STALE_OR_MALFORMED_LOCK")
    if legacy_incomplete:
        status = "NOT_EVALUATED"
        issues.append("INCOMPLETE_SCAN_RUN")
    retry_failures = [item for item in queue_inventory if item['classification'] in {'RETRYABLE_FAILURE', 'TERMINAL_FAILURE', 'ORPHANED_STATE'}]
    if retry_failures:
        status = 'DEGRADED'
        issues.append('BACKGROUND_REVIEW_FAILURE')
    stale_processing = [item for item in queue_inventory if item.get('processing')
                        and time.time() - item['file_updated_at'] >= 900]
    if stale_processing:
        status = 'DEGRADED'
        issues.append('STALE_PROCESSING_PACKET')
    if stage_b and stage_b.get('exit_status') not in {None, 0}:
        status = 'DEGRADED'
        issues.append('STAGE_B_PROCESS_FAILURE')
    if task_failures:
        status = "NOT_EVALUATED"
        issues.append("TASK_LAST_RESULT_NONZERO")
    if history_count > unique_history and status == "HEALTHY":
        status = "DEGRADED_HISTORY_ONLY"
        issues.append("LEGACY_DUPLICATE_HISTORY_PRESERVED")
    if upstream and upstream["status"] in {"FAILED", "PARTIAL_FAILURE"}:
        issues.append("UPSTREAM_CHECK_" + str(upstream.get("failure_class") or "SYSTEM") + "_FAILED")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    if review_exhausted:
        issues.append("UPSTREAM_REVIEW_NEEDS_ATTENTION")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    codex = os.environ.get("PTI_CODEX_EXE") or shutil.which("codex")
    codex_available = bool(codex and (Path(codex).is_file() or shutil.which(codex)))
    automatable_pending = sum(item['classification'] in {'VALID_WAITING', 'RETRYABLE_FAILURE'} for item in queue_inventory)
    background_issues = [issue for issue in issues if issue not in {'LEGACY_DUPLICATE_HISTORY_PRESERVED'} and not issue.startswith('UPSTREAM_')]
    autonomous = {'status':'NOT_RUN','last_cycle':None}
    loop_path = state/'autonomous-loop/latest.json'
    if loop_path.exists():
        try:
            from .protected_roots import check_target
            if check_target(root,loop_path) != loop_path or loop_path.stat().st_size > 200000:
                raise ValueError('AUTONOMOUS_HEALTH_PATH_OR_SIZE')
            loop = json.loads(loop_path.read_text(encoding='utf-8'))
            from .opportunity_intelligence import _digest
            if loop.get('evidence_digest') != _digest({k:v for k,v in loop.items() if k!='evidence_digest'}):
                raise ValueError('AUTONOMOUS_HEALTH_DIGEST')
            autonomous = {'status':loop['loop_status'],'last_cycle':loop['cycle_id'],
                          'completed_at':loop['completed_at'],'signals_seen':loop['collection']['signals_seen'],
                          'opportunities_created':loop['opportunities_created'],
                          'renewals_created':loop['renewals_created'],'trials_run':loop['trials_run'],
                          'attention_items':len(loop['attention_items'])}
            frontier=loop.get('frontier_collection',{})
            autonomous['frontier_source']={k:frontier.get(k) for k in ('status','family','signals_seen','queued','requests')}
            if loop['loop_status']=='PARTIAL_FAILURE':
                issues.append('AUTONOMOUS_LOOP_PARTIAL_FAILURE')
                background_issues.append('AUTONOMOUS_LOOP_PARTIAL_FAILURE')
                if status in {'HEALTHY','DEGRADED_HISTORY_ONLY'}:
                    status='DEGRADED'
        except (OSError,ValueError,KeyError,TypeError):
            status = 'NOT_EVALUATED'
            autonomous = {'status':'NOT_EVALUATED','last_cycle':None}
            issues.append('AUTONOMOUS_LOOP_HEALTH_INVALID')
            background_issues.append('AUTONOMOUS_LOOP_HEALTH_INVALID')
    return {"status": status, "active_pending": active, "pipeline_stalled": stalled, "locks": locks, "tasks": tasks,
            'autonomous_intelligence':autonomous,
            'background_processing_health': 'DEGRADED' if background_issues else 'HEALTHY',
            'automatable_pending': automatable_pending, 'automatable_stalled': len(stalled) + len(stale_processing),
            'human_waiting': human_waiting, 'terminal_explained': terminal_explained,
            'queue_inventory': queue_inventory,
            "optional_components": {"codex": "AVAILABLE_AUTH_NOT_CHECKED" if codex_available else "NOT_CONFIGURED",
                                    "github": "ENV_AUTH_CONFIGURED" if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") else "PUBLIC_ANONYMOUS",
                                    "scheduler": "INSTALLED" if any(task["status"] != "NOT_INSTALLED" for task in tasks) else "NOT_INSTALLED"},
            "latest_scan_run": scan, "latest_stage_b_run": stage_b,
            "latest_upstream_run": upstream,
            "decision_history_count": history_count, "unique_decision_repositories": unique_history,
            "issues": issues}
