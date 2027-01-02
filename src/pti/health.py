import json
import sqlite3
import subprocess
import time
import os
import shutil
import base64
from datetime import datetime, timezone
from pathlib import Path

from .packet_lifecycle import active_pending_count
from .runtime_probe import process_metrics, probe_codex, probe_docker
from .heartbeat import latest as latest_heartbeat


def _read_cycle(root, path):
    from .opportunity_intelligence import _digest
    from .protected_roots import check_target

    if check_target(root, path) != path or path.stat().st_size > 200_000:
        raise ValueError("AUTONOMOUS_HEALTH_PATH_OR_SIZE")
    loop = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loop, dict) or loop.get("evidence_digest") != _digest(
        {k: v for k, v in loop.items() if k != "evidence_digest"}
    ):
        raise ValueError("AUTONOMOUS_HEALTH_DIGEST")
    return loop


def _blocked_trial_runs(root, latest):
    """Bounded streak of recorded stops. No claim about scheduler origin or missing days."""
    from heapq import nlargest

    def blocked(run):
        trial = run.get("automatic_trial")
        return (run.get("execution_origin") == "CLI_OR_SCHEDULER_UNVERIFIED"
                and type(run.get("trials_run")) is int and run["trials_run"] == 0
                and isinstance(trial, dict) and trial.get("status") == "RUNTIME_UNAVAILABLE")

    if not blocked(latest):
        return 0
    count = 1
    try:
        # latest.json duplicates one immutable cycle. Only extend backwards
        # through that exact cycle and a strictly older, intact chain.
        directory = root / "state" / "autonomous-loop"
        paths = nlargest(30, directory.glob("cycle-*.json"), key=lambda p: p.lstat().st_mtime_ns)
        if not paths or paths[0].stem != "cycle-" + latest["cycle_id"]:
            return count
        if _read_cycle(root, paths[0])["evidence_digest"] != latest["evidence_digest"]:
            return count
        previous = datetime.fromisoformat(latest["completed_at"].replace("Z", "+00:00"))
        for path in paths[1:]:
            run = _read_cycle(root, path)
            if not blocked(run) or path.stem != "cycle-" + run["cycle_id"]:
                break
            when = datetime.fromisoformat(run["completed_at"].replace("Z", "+00:00"))
            if not when.tzinfo or when >= previous:
                break
            previous = when
            count += 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # A bad historical file cannot discredit the verified latest receipt.
        pass
    return count


def growth_projection(root, loop):
    """Implementation evidence is separate from OS-proven autonomous adoption."""
    policy='AUTONOMOUS_CAPABILITY_GROWTH_V1'
    result={'implemented':True,'naturally_proven':False,'policy':policy,
        'latest_origin':loop.get('execution_origin','LEGACY_UNVERIFIED'),
        'next_condition':'Natural Scheduler chain + matching successful wrapper/cycle + scoped AVAILABLE adoption'}
    adoptions=[x for x in loop.get('automatic_trial',{}).get('items',[])
               if (x.get('activation') or {}).get('status')=='AVAILABLE']
    if (os.name!='nt' or loop.get('growth_policy')!=policy or not adoptions
            or loop.get('loop_status')!='SUCCESS' or loop.get('execution_origin')=='DEVELOPMENT'):
        return result
    try:
        run_id=loop['review']['run_id']
        path=Path(root)/'state/background-runner.jsonl'
        from .protected_roots import check_target
        if check_target(root,path)!=path.absolute(): return result
        # Existing wrapper records identify the process that Scheduler ran.
        if path.stat().st_size>4_000_000: return result
        records=[json.loads(line.lstrip('\ufeff')) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        record=next((r for r in reversed(records) if r.get('run_id')==run_id
                     and r.get('reason_code')=='RUNNER_COMPLETE' and r.get('process_exit')==0),None)
        if not record: return result
        started=datetime.fromisoformat(loop['started_at'].replace('Z','+00:00')).timestamp()
        ended=datetime.fromisoformat(record['at'].replace('Z','+00:00')).timestamp()
        # Numeric timestamps only are interpolated into the read-only OS query.
        script=r'''$ErrorActionPreference='Stop'
$xpath="*[System[TimeCreated[@SystemTime>='SINCE']]] and *[EventData[Data[@Name='TaskName']='\PersonalTechIntelligence\PTI-Chancellor']]"
$rows=@(Get-WinEvent -LogName 'Microsoft-Windows-TaskScheduler/Operational' -FilterXPath $xpath -MaxEvents 100 | ForEach-Object {
 $x=[xml]$_.ToXml();$d=@{};foreach($v in $x.Event.EventData.Data){$d[[string]$v.Name]=[string]$v.'#text'}
 @{id=$_.Id;time=([DateTimeOffset]$_.TimeCreated).ToUnixTimeMilliseconds()/1000;instance=$(if($d.InstanceId){$d.InstanceId}else{$d.TaskInstanceId});result=$d.ResultCode}
});ConvertTo-Json -InputObject $rows -Compress
'''.replace('SINCE',datetime.fromtimestamp(started-600,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'))
        completed=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',
            base64.b64encode(script.encode('utf-16-le')).decode('ascii')],capture_output=True,text=True,
            encoding='utf-8',timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if completed.returncode: return result
        events=json.loads(completed.stdout)
        for event in events:
            if event['id']!=201 or str(event.get('result'))!='0' or not ended<=event['time']<=ended+30: continue
            chain=[e for e in events if e.get('instance')==event['instance'] and event['instance']]
            ids={e['id'] for e in chain}
            starts=[e['time'] for e in chain if e['id']==200]
            if ({100,200,201,102}<=ids and ids&{107,114,118} and starts
                    and min(starts)<=started<=ended):
                result.update(naturally_proven=True,instance=event['instance'],cycle_id=loop['cycle_id'],
                              event_ids=sorted(ids),adoptions=len(adoptions))
                break
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired):
        result['verification']='OS_CHAIN_NOT_CONFIRMED'
    return result


def _task(name: str) -> dict:
    if os.name != "nt":
        return {"name": name, "status": "NOT_INSTALLED", "last_result": "UNKNOWN"}
    # Scheduler COM properties have stable names and numeric state/result codes.
    # Display labels from schtasks vary with the Windows UI language.
    script = r"""$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$name = TASK_NAME
try {
    $service = New-Object -ComObject Schedule.Service
    $service.Connect()
    $split = $name.LastIndexOf('\')
    $folder = $service.GetFolder($name.Substring(0, $split))
    $task = $folder.GetTask($name.Substring($split + 1))
    $states = @('Unknown','Disabled','Queued','Ready','Running')
    $actions = @($task.Definition.Actions | ForEach-Object { $_.Path + ' ' + $_.Arguments })
    [pscustomobject]@{name=$name;status=$states[[int]$task.State];last_result=[string]$task.LastTaskResult;
        last_run=$task.LastRunTime.ToString('o');next_run=$task.NextRunTime.ToString('o');action=($actions -join '; ')} |
        ConvertTo-Json -Compress
} catch {
    $exception = $_.Exception
    while ($exception.InnerException) { $exception = $exception.InnerException }
    $status = if ($exception.HResult -in @(-2147024894,-2147024893)) { 'NOT_INSTALLED' } else { 'QUERY_FAILED' }
    [pscustomobject]@{name=$name;status=$status;last_result='UNKNOWN';error_code=$exception.HResult} |
        ConvertTo-Json -Compress
}
""".replace("TASK_NAME", "'" + name.replace("'", "''") + "'")
    try:
        completed = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                    base64.b64encode(script.encode("utf-16-le")).decode("ascii")],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if completed.returncode == 0:
            value = json.loads(completed.stdout)
            if isinstance(value, dict) and value.get("name") == name and value.get("status"):
                if value.get("last_result") != "UNKNOWN":
                    value["last_result"] = str(int(value["last_result"]) & 0xffffffff)
                return value
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {"name": name, "status": "QUERY_FAILED", "last_result": "UNKNOWN"}


def _latest(connection, table: str) -> dict | None:
    row = connection.execute(f"SELECT * FROM {table} ORDER BY started_at DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def _task_belongs_to_root(task: dict, root: Path) -> bool:
    action = str(task.get("action", "")).lower()
    if not action or action == "unknown":
        return False
    return str(root).lower().replace("/", "\\") in action.replace("/", "\\")


def _scheduler_evidence(names: list[str]) -> dict:
    # Named event data avoids dependence on Windows' display language. Read only;
    # neither querying health nor updating the dashboard can trigger a task.
    script = r"""$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$folder = $service.GetFolder('\PersonalTechIntelligence')
$rows = foreach ($name in TASK_NAMES) {
    $task = $folder.GetTask($name.Split('\')[-1])
    $eventStatus = 'READABLE'
    $events = @()
    try {
        $events = @(Get-WinEvent -LogName 'Microsoft-Windows-TaskScheduler/Operational' -FilterXPath "*[EventData[Data[@Name='TaskName']='$name']]" -MaxEvents 100)
    } catch {
        if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { $eventStatus = 'UNAVAILABLE' }
    }
    $records = @($events | ForEach-Object {
        [xml]$xml = $_.ToXml()
        $data = @{}
        foreach ($v in $xml.Event.EventData.Data) { $data[[string]$v.Name] = [string]$v.'#text' }
        [pscustomobject]@{id=$_.Id;record_id=$_.RecordId;at=[string]$xml.Event.System.TimeCreated.SystemTime;
            instance_id=$(if ($data.InstanceId) {$data.InstanceId} else {$data.TaskInstanceId});result_code=$data.ResultCode}
    })
    [pscustomobject]@{name=$name;start_when_available=$task.Definition.Settings.StartWhenAvailable;event_status=$eventStatus;events=$records}
}
ConvertTo-Json -InputObject @($rows) -Depth 5 -Compress
""".replace("TASK_NAMES", "@(" + ",".join("'" + name.replace("'", "''") + "'" for name in names) + ")")
    try:
        completed = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                    base64.b64encode(script.encode("utf-16-le")).decode("ascii")],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if completed.returncode == 0:
            return {item["name"]: item for item in json.loads(completed.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        pass
    return {}


def _natural_validation(snapshot: dict, fix: dict | None = None) -> dict:
    events = sorted(snapshot.get("events", []), key=lambda event: event["record_id"])
    timers = [event for event in events if event["id"] in {107, 114} and event.get("instance_id")]
    natural_instances = {event['instance_id'] for event in timers}
    manual_instances = {event.get('instance_id') for event in events if event['id'] == 110}
    failures = [event for event in events if event["id"] in {153, 332} or (
        event.get('instance_id') in natural_instances - manual_instances and (
            event['id'] in {101, 103, 203} or
            (event['id'] == 201 and str(event.get('result_code')) != '0')))]
    last_failure = failures[-1] if failures else None
    result = {"status": "NATURAL_VALIDATION_PENDING", "last_failure": last_failure}
    if snapshot.get("event_status") != "READABLE":
        result["status"] = "NOT_EVALUATED"
        return result
    if timers:
        timer = timers[-1]
        chain = [event for event in events if event.get("instance_id") == timer["instance_id"]
                 and event["record_id"] >= timer["record_id"]]
        # A timer or OS missed-schedule catch-up needs the complete ordered chain.
        # Event 110 (manual/API launch) is never natural validation.
        ordered = []
        for event in chain:
            if event["id"] in {107, 114, 100, 200, 201, 102}:
                ordered.append(event["id"])
            if event["id"] in {101, 103, 203} or (event["id"] == 201 and str(event.get("result_code")) != "0"):
                if not last_failure or event["record_id"] > last_failure["record_id"]:
                    last_failure = event
                    result["last_failure"] = event
        if (ordered == [timer["id"], 100, 200, 201, 102]
                and not any(event["id"] == 110 for event in chain)
                and (not last_failure or timer["record_id"] > last_failure["record_id"])):
            result.update(status="NATURAL_VALIDATION_PASS", completed_at=chain[-1]["at"],
                          instance_id=timer["instance_id"], origin_event=timer["id"])
    if result["status"] != "NATURAL_VALIDATION_PASS" and last_failure:
        result["status"] = "NATURAL_VALIDATION_FAILED"
    if (fix and fix.get("task_name") == snapshot.get("name") and fix.get("definition_delta_verified") is True
            and fix.get("changed_setting") == "StartWhenAvailable" and fix.get("after") is True
            and snapshot.get("start_when_available") is True):
        try:
            applied = datetime.fromisoformat(fix["applied_at"].replace("Z", "+00:00"))
            observed = datetime.fromisoformat((result.get("completed_at") or (last_failure or {}).get("at")
                                              or "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
            if applied.tzinfo is not None and observed.tzinfo is not None and applied > observed:
                result.update(status="NATURAL_REVALIDATION_PENDING", fix_applied_at=fix["applied_at"])
        except (KeyError, TypeError, ValueError):
            pass
    return result


def _decision_counts(root, cards):
    # Reuse the dashboard projection. A stored activation gate may have been
    # archived, answered, or superseded, and advice can carry a separate gate.
    if cards is None:
        from .dashboard_read_model import DashboardReadModel
        cards = DashboardReadModel(root).capabilities()
    return {
        "human_waiting": sum(item.get("human_category") == "HUMAN_DECISION" for item in cards),
        "feedback_waiting": sum(item.get("decision_kind") == "FEEDBACK" for item in cards),
        "specific_requirements": sum(item.get("decision_kind") == "SPECIFIC_REQUIREMENT" for item in cards),
        "permission_review": sum(item.get("decision_kind") == "PERMISSION_REVIEW" for item in cards),
    }


def health_report(root: str | Path, *, cards=None, refresh_probes=False) -> dict:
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
        from .capability_intelligence import upstream_backlog
        unresolved_sources, deferred_sources = upstream_backlog(connection)
        blocked_activation_records = connection.execute("SELECT count(*) FROM activation_records WHERE activation_state='BLOCKED_HUMAN'").fetchone()[0] if 'activation_records' in tables else 0
        terminal_explained = sum(json.loads(row[0]).get('ACTION') in {'IGNORE', 'ARCHIVE'} for row in
            connection.execute('SELECT decision_json FROM chancellor_decisions')) if 'chancellor_decisions' in tables else 0
    finally:
        connection.close()
    locks = {}
    stale_locks = []
    idle_locks = []
    for name in ("scan.lock", "chancellor.lock"):
        path = state / name
        if not path.exists():
            locks[name] = "ABSENT"
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            age = time.time() - path.stat().st_mtime
            metrics = process_metrics(int(payload.get("pid") or 0))
            locks[name] = {"state": "PRESENT", "age_seconds": round(age), "metadata": payload,
                           "pid_alive": bool(metrics and metrics.get("alive")),
                           "cpu_seconds": (metrics or {}).get("cpu_seconds")}
            if age >= 900:
                stale_locks.append(name)
            if metrics and metrics.get("alive") and age >= 900 and (metrics.get("cpu_seconds") or 0) < 1.0:
                idle_locks.append(name)
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            locks[name] = {"state": "MALFORMED", "error": str(error)}
            stale_locks.append(name)
    tasks = [_task(r"\PersonalTechIntelligence\PTI-Radar-Scan"),
             _task(r"\PersonalTechIntelligence\PTI-Chancellor")]
    tasks = [task if _task_belongs_to_root(task, root) or task.get("status") == "QUERY_FAILED" else
             {"name": task["name"], "status": "NOT_INSTALLED", "last_result": "UNKNOWN"}
             for task in tasks]
    names = [task["name"] for task in tasks if _task_belongs_to_root(task, root)
             and task["name"].startswith("\\PersonalTechIntelligence\\PTI-")]
    if names:
        snapshots = _scheduler_evidence(names)
        try:
            fix = json.loads((state / "scheduler-repair.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            fix = None
        for task in tasks:
            if task["name"] in names:
                try:
                    task_fix = json.loads((state / "scheduler-repairs" / (task["name"].split("\\")[-1] + ".json")).read_text(encoding="utf-8-sig"))
                except (OSError, ValueError):
                    task_fix = fix
                task["natural_validation"] = _natural_validation(snapshots.get(task["name"], {}), task_fix)
    task_failures = [task["name"] for task in tasks
                     if _task_belongs_to_root(task, root) and task.get("last_result") not in {"0", "UNKNOWN"}
                     and not (task.get('status') == 'Running' and task.get('last_result') == '267009')]
    active = active_pending_count(root / "chancellor_pending")
    status = "HEALTHY"
    issues = []
    if any(task.get("status") == "QUERY_FAILED" for task in tasks):
        status = "NOT_EVALUATED"
        issues.append("SCHEDULER_QUERY_FAILED")
    natural_states = {task.get("natural_validation", {}).get("status") for task in tasks}
    if "NATURAL_VALIDATION_FAILED" in natural_states:
        status = "DEGRADED"
        issues.append("SCHEDULER_NATURAL_VALIDATION_FAILED")
    elif "NATURAL_REVALIDATION_PENDING" in natural_states:
        status = "DEGRADED"
        issues.append("SCHEDULER_NATURAL_REVALIDATION_PENDING")
    if "NOT_EVALUATED" in natural_states:
        status = "NOT_EVALUATED"
        issues.append("SCHEDULER_EVENTS_UNAVAILABLE")
    from .candidate_pipeline import stalled_candidates
    stalled = stalled_candidates(root)
    if stalled:
        status = "DEGRADED"
        issues.append("PIPELINE_STALLED")
    if stale_locks:
        status = "NOT_EVALUATED"
        issues.append("STALE_OR_MALFORMED_LOCK")
    if idle_locks:
        status = "NOT_EVALUATED"
        issues.append("LOCK_OWNER_IDLE")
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
        status = "DEGRADED"
        issues.append("TASK_LAST_RESULT_NONZERO")
    if history_count > unique_history and status == "HEALTHY":
        status = "DEGRADED_HISTORY_ONLY"
        issues.append("LEGACY_DUPLICATE_HISTORY_PRESERVED")
    if deferred_sources or (upstream and upstream.get("deferred_count")):
        issues.append("UPSTREAM_DEFERRED")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    if (upstream and upstream["status"] in {"FAILED", "PARTIAL_FAILURE"}
            and (upstream.get("failure_count") or not upstream.get("deferred_count"))):
        issues.append("UPSTREAM_CHECK_" + str(upstream.get("failure_class") or "SYSTEM") + "_FAILED")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    if review_exhausted:
        issues.append("UPSTREAM_REVIEW_NEEDS_ATTENTION")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    if unresolved_sources:
        issues.append("UPSTREAM_UNRESOLVED_FAILURE")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    codex = os.environ.get("PTI_CODEX_EXE") or shutil.which("codex")
    codex_available = bool(codex and (Path(codex).is_file() or shutil.which(codex)))
    from .host_review import pending_reviews
    from .local_inventory import manifest_summary
    from .official_release_watch import release_summary
    from .official_skill_catalog import catalog_summary
    handoffs = pending_reviews(root, queue=queue_inventory)
    if handoffs['needs_attention']:
        issues.append('HOST_REVIEW_NEEDS_ATTENTION')
        if status in {'HEALTHY', 'DEGRADED_HISTORY_ONLY'}:
            status = 'DEGRADED'
    automatable_pending = sum(item['classification'] in {'VALID_WAITING', 'RETRYABLE_FAILURE'}
                              and not (handoffs['reviewer'] == 'HOST' and item.get('awaiting_host'))
                              for item in queue_inventory) + handoffs['answer_present']
    try:
        decisions = _decision_counts(root, cards)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        decisions = {"human_waiting": None, "feedback_waiting": None,
                     "specific_requirements": None, "permission_review": None}
        issues.append("HUMAN_DECISIONS_UNAVAILABLE")
        if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
            status = "DEGRADED"
    local_observation = manifest_summary(root)
    local_observation.pop('report', None)
    background_issues = [issue for issue in issues if issue != 'LEGACY_DUPLICATE_HISTORY_PRESERVED']
    autonomous = {'status':'NOT_RUN','last_cycle':None}
    loop_path = state/'autonomous-loop/latest.json'
    if loop_path.exists():
        try:
            loop = _read_cycle(root, loop_path)
            autonomous = {'status':loop['loop_status'],'last_cycle':loop['cycle_id'],
                          'completed_at':loop['completed_at'],'signals_seen':loop['collection']['signals_seen'],
                          'opportunities_created':loop['opportunities_created'],
                          'renewals_created':loop['renewals_created'],'trials_run':loop['trials_run'],
                          'attention_items':len(loop['attention_items'])}
            frontier=loop.get('frontier_collection',{})
            autonomous['frontier_source']={k:frontier.get(k) for k in ('status','family','signals_seen','queued','requests','failures')}
            autonomous['collection_failures'] = loop['collection'].get('failures', [])
            leads = loop['collection'].get('exploration', {}).get('community_signals', [])
            autonomous['community_metadata'] = {
                'observed': sum(x.get('intake') == 'OBSERVED' for x in leads),
                'unavailable': sum(x.get('intake') == 'METADATA_UNAVAILABLE' for x in leads),
                'deferred': sum(x.get('intake') == 'METADATA_BUDGET_DEFERRED' for x in leads)}
            autonomous['trial_status'] = loop.get('automatic_trial', {}).get('status')
            autonomous['blocked_trial_runs'] = _blocked_trial_runs(root, loop)
            autonomous['capability_growth']=growth_projection(root,loop)
            if loop['loop_status']=='PARTIAL_FAILURE':
                issues.append('AUTONOMOUS_LOOP_PARTIAL_FAILURE')
                background_issues.append('AUTONOMOUS_LOOP_PARTIAL_FAILURE')
                if status in {'HEALTHY','DEGRADED_HISTORY_ONLY'}:
                    status='DEGRADED'
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError):
            status = 'NOT_EVALUATED'
            autonomous = {'status':'NOT_EVALUATED','last_cycle':None}
            issues.append('AUTONOMOUS_LOOP_HEALTH_INVALID')
            background_issues.append('AUTONOMOUS_LOOP_HEALTH_INVALID')
    heartbeat = latest_heartbeat(root)
    if heartbeat:
        try:
            beat_age = time.time() - datetime.fromisoformat(
                str(heartbeat["at"]).replace("Z", "+00:00")).timestamp()
            heartbeat = {**heartbeat, "age_seconds": round(beat_age)}
            if beat_age >= 900 and any(isinstance(value, dict) and value.get("state") == "PRESENT"
                                       for value in locks.values()):
                issues.append("RUNNER_HEARTBEAT_STALE")
                if status in {"HEALTHY", "DEGRADED_HISTORY_ONLY"}:
                    status = "DEGRADED"
        except (KeyError, TypeError, ValueError):
            pass
    options = {"ttl": 0} if refresh_probes else {}
    # A HOST handoff uses a local review packet and does not invoke the CLI.
    # A direct connection from this process cannot diagnose the host's network.
    cli = ({"status": "NOT_REQUIRED", "network": None, "target": None, "via": None}
           if handoffs["reviewer"] == "HOST" else probe_codex(**options))
    probes = {"codex": cli, "docker": probe_docker(**options)}
    if probes["codex"].get("network") == "UNREACHABLE":
        issues.append("CODEX_NETWORK_UNREACHABLE")
    from .runtime_probe import observed_execution_status, trial_readiness
    probes["secure_execution"] = observed_execution_status(root, docker=probes["docker"])
    from .trial_control import trial_policy
    probes["trial_control"] = trial_policy(root)
    if probes["secure_execution"].get("runtime_health") == "ENGINE_MATCH":
        probes["trial_readiness"] = trial_readiness(root, **options)
    return {"status": status, "active_pending": active, "pipeline_stalled": stalled, "locks": locks, "tasks": tasks,
            'autonomous_intelligence':autonomous, 'reviewer': handoffs['reviewer'],
            'host_waiting': handoffs['waiting'], 'host_ready': handoffs['answer_present'],
            'host_needs_attention': handoffs['needs_attention'],
            'local_observation': local_observation, 'official_release': release_summary(root),
            'official_skill_catalog': catalog_summary(root),
            'background_processing_health': 'DEGRADED' if background_issues else 'HEALTHY',
            'automatable_pending': automatable_pending, 'automatable_stalled': len(stalled) + len(stale_processing),
            **decisions, 'blocked_activation_records': blocked_activation_records,
            'terminal_explained': terminal_explained,
            'queue_inventory': queue_inventory,
            "runtime_probes": probes,
            "runner_heartbeat": heartbeat,
            "optional_components": {"codex": "AVAILABLE_AUTH_NOT_CHECKED" if codex_available else "NOT_CONFIGURED",
                                    "github": "ENV_AUTH_CONFIGURED" if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") else "PUBLIC_ANONYMOUS",
                                    "scheduler": "NOT_EVALUATED" if any(task["status"] == "QUERY_FAILED" for task in tasks)
                                        else "INSTALLED" if any(task["status"] != "NOT_INSTALLED" for task in tasks) else "NOT_INSTALLED"},
            "latest_scan_run": scan, "latest_stage_b_run": stage_b,
            "latest_upstream_run": upstream,
            "unresolved_upstream_sources": unresolved_sources,
            "deferred_upstream_sources": deferred_sources,
            "upstream_deferred_count": len(deferred_sources),
            "decision_history_count": history_count, "unique_decision_repositories": unique_history,
            "issues": issues}
