import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .capability_library import _card, _read_rows
from .health import health_report
from .human_library import load_human_library_evidence, project_human_library_item
from .human_toolbox import _with_usage
from .secure_execution import secure_execution_status
from .tiered_execution import profile_status


LIFECYCLE_LABELS = {
    "DISCOVERED": "最近发现",
    "REVIEW": "待判断",
    "WAITING_VALIDATION": "已排队，待验证",
    "VALIDATING": "正在验证",
    "QUARANTINE_READY": "正在验证",
    "TRIAL_ENABLED": "已安装，可使用",
    "USED": "已经实际使用",
    "ACTIVE_PATTERN": "知识库 / 方法参考",
    "REFERENCE_ONLY": "知识库 / 方法参考",
    "KEEP_REFERENCE_ONLY": "已研究，暂不采用",
    "TESTED_NOT_ADOPTED": "已研究，暂不采用",
    "BLOCKED_HUMAN": "需要人工决定",
    "FAILED_WITH_EXPLAINED_REASON": "验证失败 / 暂不采用",
    "FAILED_TERMINAL": "验证失败 / 暂不采用",
}

DOC_ROOTS = {"docs", "reports", "library/generated"}
ROOT_DOCUMENTS = {
    "README.md",
    "README.zh-CN.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "MY_CAPABILITIES.md",
}
HUMAN_DECISION_LABELS = {"APPROVE_FOR_REVIEW", "WATCH", "NOT_USEFUL", "TOO_RISKY"}
ACTIVATION_PHASE_LABELS = {
    "QUEUED": "候选已选中", "PLAN_READY": "准备隔离验证", "SOURCE_PINNED": "来源版本已固定",
    "QUARANTINED": "静态检查", "STATIC_ANALYSIS_PASS": "建立隔离环境",
    "ISOLATED_INSTALL_PASS": "安装测试", "FUNCTIONAL_TEST_PASS": "能力评估",
    "EVALUATION_PASS": "准备启用", "AVAILABLE": "已验证可用",
    "EVALUATION_NO_DELTA": "无明确增益",
}


def _parse_time(value: str | None) -> str:
    if not value:
        return ""
    value = value.replace("+00:00", "Z")
    # SQLite CURRENT_TIMESTAMP is UTC but omits the zone suffix.
    if len(value) == 19 and value[10] in {" ", "T"}:
        return value.replace(" ", "T") + "Z"
    return value


def _json(value: Any, default: Any = None) -> Any:
    try:
        return json.loads(value) if value else default
    except (TypeError, json.JSONDecodeError):
        return default


def _safe_date_sort(value: str | None) -> str:
    return _parse_time(value)


def _human_activity_status(value: str | None) -> str:
    mapping = {
        "SCAN_SUCCESS": "扫描完成",
        "SCAN_NOT_EVALUATED": "扫描需要注意",
        "SCAN_SUCCESS_NO_HIGH_SIGNAL": "扫描完成，无高信号结果",
        "REFERENCE_ONLY": "知识库 / 方法参考",
        "CANDIDATE_FOR_QUARANTINE": "进入验证",
        "ACTIVE_PATTERN": "已启用的方法",
        "USED": "已经实际使用",
        "BLOCKED_HUMAN": "需要人工决定",
        "FAILED_WITH_EXPLAINED_REASON": "验证失败 / 暂不采用",
        "FAILED_TERMINAL": "验证失败 / 暂不采用",
    }
    return mapping.get(value or "", LIFECYCLE_LABELS.get(value or "", value or "暂无"))


SUGGESTION_LABELS = {
    "METHOD_TRIAL_RECOMMENDED": "建议手工对照",
    "TRIAL_RECOMMENDED": "建议试用",
    "RECOMPARE": "需重新比较",
    "NOT_AUTO_PREPARABLE": "需另定试用方案",
    "PREPARATION_UNAVAILABLE": "准备条件不足",
    "RUNTIME_UNAVAILABLE": "上次试用时环境未就绪",
    "REVIEW_TRIAL_RESULT": "需核对试用结果",
    "ACTIVATION_RECOMMENDED": "建议评估接入",
}


def _registered_github_name(source, registered):
    """Accept the older kind only for a known, canonical GitHub identity."""
    name = source.get("name", "")
    if source.get("type") == "GITHUB":
        return name
    if source.get("type") != "GITHUB_REPOSITORY" or not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", name):
        return None
    canonical = registered.get(name.lower())
    url = "https://github.com/" + name.lower()
    if (canonical and name.split("/")[-1] not in (".", "..")
            and source.get("url", "").lower() == url == canonical["url"].lower()):
        return canonical["canonical_owner_repo"]
    return None


def _align_decision(card):
    """Derive detail controls and status filters from the final merged card."""
    gated = card["human_category"] == "HUMAN_DECISION"
    kind = None
    if gated:
        if card.get("decision_kind") == "PERMISSION_REVIEW":
            kind = "PERMISSION_REVIEW"
        elif (card.get("validation_plan") or {}).get("status") == "HUMAN_GATE":
            kind = "SPECIFIC_REQUIREMENT"
        else:
            kind = "FEEDBACK"
    card.update(lifecycle_status=card["human_category_label"], human_action_required=gated,
                requires_human_decision=gated, decision_kind=kind)


class DashboardReadModel:
    """Read-only projection over the existing PTI SQLite state."""

    def __init__(self, root: str | Path, db_path: str | Path | None = None):
        self.root = Path(root).resolve()
        self.db_path = Path(db_path or self.root / "state" / "intelligence.db").resolve()

    def _connection(self) -> sqlite3.Connection | None:
        if not self.db_path.is_file():
            return None
        try:
            connection = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True)
            connection.row_factory = sqlite3.Row
            return connection
        except sqlite3.Error:
            return None

    def _table_exists(self, connection: sqlite3.Connection, name: str) -> bool:
        return connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None

    def _source_intelligence(self, connection: sqlite3.Connection, repository_id: int) -> dict[str, Any]:
        if not self._table_exists(connection, "capability_sources"):
            return {}
        source = connection.execute(
            "SELECT * FROM capability_sources WHERE github_repository_id=?", (repository_id,)
        ).fetchone()
        if source is None:
            return {}
        source_id = source["source_id"]
        mappings = [dict(row) for row in connection.execute("""
            SELECT c.capability_id,c.name,m.delta_kind,m.evidence_ref,
                   i.implementation_id,i.name implementation_name
            FROM capability_implementations i
            JOIN implementation_capabilities m USING(implementation_id)
            JOIN capabilities c USING(capability_id)
            WHERE i.source_id=? ORDER BY c.capability_id
        """, (source_id,))]
        freshness = connection.execute(
            "SELECT * FROM source_freshness WHERE source_id=?", (source_id,)
        ).fetchone()
        review = connection.execute(
            """SELECT review_outcome,review_evidence,reviewed_at FROM delta_review_queue
            WHERE source_id=? AND status='REVIEWED' ORDER BY id DESC LIMIT 1""", (source_id,)
        ).fetchone()
        readiness = None
        if self._table_exists(connection, "activation_readiness"):
            readiness = connection.execute("""SELECT r.category,r.blocker,r.audited_at
                FROM activation_readiness r JOIN capability_implementations i USING(implementation_id)
                WHERE i.source_id=? ORDER BY r.audited_at DESC LIMIT 1""", (source_id,)).fetchone()
        usage = None
        risk = None
        if self._table_exists(connection, 'risk_assessments'):
            risk_row = connection.execute('''SELECT r.assessment_json FROM risk_assessments r
                JOIN capability_implementations i USING(implementation_id) WHERE i.source_id=?
                ORDER BY r.assessed_at DESC,r.implementation_id LIMIT 1''', (source_id,)).fetchone()
            risk = _json(risk_row[0], {}) if risk_row else None
        if self._table_exists(connection, "capability_invocations"):
            rows = connection.execute("""SELECT v.* FROM capability_invocations v
                JOIN capability_implementations i USING(implementation_id)
                WHERE i.source_id=? ORDER BY v.id DESC LIMIT 100""", (source_id,)).fetchall()
            if rows:
                latest = rows[0]
                failures = 0
                for row in rows:
                    if row["success"]:
                        break
                    failures += 1
                usage = {"consumer": latest["consumer"], "last_invocation_at": latest["invoked_at"],
                         "last_result": _json(latest["output_summary_json"], {}),
                         "last_material_use_at": next((row["invoked_at"] for row in rows if row["material_use"]), None),
                         "last_material_summary": next((_json(row["output_summary_json"], {}) for row in rows
                                                        if row["material_use"]), None),
                         "health": {"last_successful_invocation": next((row["invoked_at"] for row in rows if row["success"]), None),
                                    "last_failed_invocation": next((row["invoked_at"] for row in rows if not row["success"]), None),
                                    "consecutive_failures": failures}}
        from .solution_qualification import gap_review_context
        context = gap_review_context(connection, repository_id)
        scoped = context.get('qualification')
        historical_risk = risk
        if scoped and context.get('review_only'):
            risk = scoped['risk_policy']
        return {
            "source_id": source_id,
            "implementation_states": [row[0] for row in connection.execute('''SELECT p.state
                FROM personal_states p JOIN capability_implementations i ON i.implementation_id=p.subject_id
                WHERE p.subject_type='IMPLEMENTATION' AND i.source_id=?''', (source_id,))],
            "source_type": source["source_type"],
            "capability_mappings": mappings,
            "source_freshness": dict(freshness) if freshness else None,
            "latest_delta_review": dict(review) if review else None,
            "activation_readiness": dict(readiness) if readiness else None,
            "risk_policy": risk,
            'historical_risk_policy': historical_risk if scoped else None,
            'source_qualification': scoped,
            "capability_usage": usage,
        }

    def _entity_snapshot(self) -> dict[str, list[dict[str, Any]]]:
        connection = self._connection()
        if connection is None:
            return {"capability_entities": [], "method_entities": [], "stale_reviews": []}
        try:
            if not self._table_exists(connection, "capabilities"):
                return {"capability_entities": [], "method_entities": [], "stale_reviews": []}
            capabilities = []
            has_activation_records = self._table_exists(connection, "activation_records")
            pinned_column = "a.pinned_version" if has_activation_records else "NULL AS pinned_version"
            activation_join = (
                "LEFT JOIN activation_records a ON a.github_repository_id=s.github_repository_id"
                if has_activation_records else ""
            )
            for row in connection.execute("SELECT * FROM capabilities ORDER BY name"):
                item = dict(row)
                item["personal_states"] = [record[0] for record in connection.execute(
                    """SELECT state FROM personal_states WHERE subject_type='CAPABILITY'
                    AND subject_id=? ORDER BY state""", (row["capability_id"],)
                )]
                item["implementations"] = [dict(record) for record in connection.execute(f"""
                    SELECT i.implementation_id,i.name,i.implementation_type,i.lifecycle_state,
                           s.canonical_name source_name,s.url source_url,
                           {pinned_column},f.current_release_tag,f.reviewed_release_tag,
                           f.review_freshness,f.last_upstream_check
                    FROM implementation_capabilities m
                    JOIN capability_implementations i USING(implementation_id)
                    LEFT JOIN capability_sources s USING(source_id)
                    {activation_join}
                    LEFT JOIN source_freshness f USING(source_id)
                    WHERE m.capability_id=? ORDER BY i.implementation_id
                """, (row["capability_id"],))]
                item['kind'] = 'USER_CAPABILITY' if item['implementations'] else 'INFRASTRUCTURE'
                if any(state in {"OWNED", "AVAILABLE", "USED"} for state in item["personal_states"]):
                    capabilities.append(item)
            methods = []
            for row in connection.execute("""
                SELECT m.*,s.canonical_name source_name,s.url source_url
                FROM methods m LEFT JOIN capability_sources s USING(source_id)
                ORDER BY m.name
            """):
                item = dict(row)
                evidence_types = {record[0] for record in connection.execute("""
                    SELECT evidence_type FROM method_evidence
                    WHERE method_id=? AND qualifies=1
                """, (row["method_id"],))}
                if {"WORKFLOW_MECHANISM", "VERIFIED_USE"}.issubset(evidence_types):
                    item['use_evidence'] = [dict(record) for record in connection.execute(
                        "SELECT evidence_type,evidence_ref,mechanism,observed_at FROM method_evidence "
                        "WHERE method_id=? AND qualifies=1 ORDER BY id DESC", (row['method_id'],))]
                    item['how_to_use'] = item['use_evidence'][0]['mechanism']
                    methods.append(item)
            stale = []
            if self._table_exists(connection, "delta_review_queue"):
                stale = [dict(row) for row in connection.execute("""
                    SELECT q.id,q.source_id,q.trigger_reason,q.change_summary,q.suggested_outcome,
                           q.review_attempts,q.review_error,q.created_at,
                           q.old_head_sha,q.new_head_sha,q.old_release_tag,q.new_release_tag,
                           s.canonical_name source_name,s.github_repository_id,
                           f.review_freshness
                    FROM delta_review_queue q JOIN capability_sources s USING(source_id)
                    LEFT JOIN source_freshness f USING(source_id)
                    WHERE q.status='PENDING' ORDER BY q.created_at DESC,q.id DESC
                """)]
            return {
                "capability_entities": capabilities,
                "method_entities": methods,
                "stale_reviews": stale,
            }
        finally:
            connection.close()

    def capabilities(self, filters: dict[str, str] | None = None, *, observations=None, profile=None) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        try:
            rows = _read_rows(self.db_path)
        except (OSError, sqlite3.Error, json.JSONDecodeError):
            return []
        latest_feedback, activation_queues = load_human_library_evidence(self.db_path)
        from .capability_flow import load_flow
        flow_notes = load_flow(self.root)
        method_adoption: dict[int, str] = {}
        source_intelligence: dict[int, dict[str, Any]] = {}
        pipeline = {}
        pending_cards = []
        connection = self._connection()
        if connection is not None:
            try:
                if self._table_exists(connection, "canonical_candidates"):
                    from .candidate_pipeline import STAGE_LABELS
                    for candidate in connection.execute("""SELECT c.*,r.canonical_owner_repo,r.url,r.description,r.stars,r.topics,
                        d.decision_json FROM canonical_candidates c JOIN repositories r USING(github_repository_id)
                        LEFT JOIN chancellor_decisions d USING(github_repository_id)"""):
                        metadata = {"stage": candidate["stage"], "stage_label": STAGE_LABELS.get(candidate["stage"], candidate["stage"]),
                                    "source_provenance": _json(candidate["provenance_json"], []),
                                    "final_decision": _json(candidate["decision_json"], {}).get("ACTION"),
                                    "local_review_label": "初步语义筛选", "final_review_label": "最终 Chancellor 评审"}
                        pipeline[int(candidate["github_repository_id"])] = metadata
                        if not candidate["decision_json"] and candidate["stage"] in {"LOCALLY_SCREENED", "WAITING_CHANCELLOR"}:
                            evaluation = _json(candidate["evaluation_json"], {})
                            card = _card({**dict(candidate), "decision_json": "{}", "packet_name": "",
                                          "imported_at": candidate["updated_at"]})
                            card.update({"entity_kind": "SOURCE", "capability_name": candidate["description"],
                                "human_summary": candidate["description"], "problem_solved": evaluation.get("semantic_review", {}).get("WHAT_IS_IT", ""),
                                "best_route": evaluation.get("primary_route", "GENERAL"), "human_category": "WATCHLIST",
                                "human_category_label": metadata["stage_label"], "lifecycle_status": metadata["stage_label"],
                                "semantic_action": "PENDING_EXTERNAL_REVIEW", "evidence_maturity": "LOCALLY_SCREENED",
                                "activation_state": "NOT_EVALUATED", "installed": False, "runnable": False,
                                "requires_human_decision": False, "human_action_required": False,
                                "classification_reason": "通过候选准入，尚无最终 Chancellor 判断。",
                                "next_step": "等待正式 Chancellor 评审；不自动安装。",
                                "candidate_pipeline": metadata, "updated_at": candidate["updated_at"]})
                            pending_cards.append(card)
                if self._table_exists(connection, "methods") and self._table_exists(connection, "method_evidence"):
                    method_rows = connection.execute("""
                        SELECT s.github_repository_id,
                               MAX(CASE WHEN mechanism.evidence_type IS NOT NULL
                                         AND used.evidence_type IS NOT NULL THEN 1 ELSE 0 END) adopted
                        FROM methods m
                        JOIN capability_sources s ON s.source_id=m.source_id
                        LEFT JOIN method_evidence mechanism ON mechanism.method_id=m.method_id
                          AND mechanism.evidence_type='WORKFLOW_MECHANISM' AND mechanism.qualifies=1
                        LEFT JOIN method_evidence used ON used.method_id=m.method_id
                          AND used.evidence_type='VERIFIED_USE' AND used.qualifies=1
                        GROUP BY s.github_repository_id
                    """).fetchall()
                    method_adoption = {
                        int(row["github_repository_id"]): "ADOPTED" if row["adopted"] else "KNOWLEDGE_REFERENCE"
                        for row in method_rows if row["github_repository_id"] is not None
                    }
                for row in rows:
                    repository_id = int(row["github_repository_id"])
                    source_intelligence[repository_id] = self._source_intelligence(connection, repository_id)
            finally:
                connection.close()
        cards = []
        for row in rows:
            card = _with_usage(self.root, _card(row))
            state = card.get("activation_state", "")
            feedback = latest_feedback.get(int(row["github_repository_id"]))
            human_decision = feedback if feedback and feedback.get("label") in HUMAN_DECISION_LABELS else None
            card["human_decision"] = human_decision
            card["method_adoption_state"] = method_adoption.get(int(row["github_repository_id"]))
            card.update(source_intelligence.get(int(row["github_repository_id"]), {}))
            if int(row["github_repository_id"]) in pipeline:
                card["candidate_pipeline"] = pipeline[int(row["github_repository_id"])]
            card["entity_kind"] = "SOURCE"
            card = project_human_library_item(
                card,
                latest_feedback=human_decision,
                queue_records=activation_queues.get(int(row["github_repository_id"]), []),
                flow=flow_notes.get(card['repository'], {}),
            )
            card["updated_at"] = card.get("evidence_timestamp") or ""
            cards.append(card)
        cards.extend(pending_cards)
        for card in cards:
            if card.get('human_category') in {'ARCHIVED','NOT_ADOPTED','VALIDATION_FAILED'}:
                from .capability_flow import history_reason
                reason=history_reason({'personal_delta':{'expected_improvement':card.get('capability_delta',''),
                    'uncertainties':' '.join(str(x) for x in card.get('limitations',{}).values())},
                    'trial_plan':card.get('next_step','')})
                card.update(history_reason=reason,reconsiderable=reason['reconsiderable'])
        # Opportunity reviews use the same source identity but do not create a
        # legacy chancellor_decision row. Keep advisory-only records explicit.
        from .opportunity_intelligence import opportunity_inventory
        by_name = {card['repository'].lower(): card for card in cards}
        connection = self._connection()
        if connection:
            try:
                reviewed = self._reviewed_projects(connection)
                from .capability_flow import recorded_trial_outcomes,history_reason
                from .dashboard_brief import trial_record
                historical_trials=recorded_trial_outcomes(self.root,connection)
                registered = {}
                if self._table_exists(connection, "capability_sources"):
                    registered = {row["canonical_owner_repo"].lower(): row for row in connection.execute("""
                        SELECT r.canonical_owner_repo, r.url FROM repositories r
                        JOIN capability_sources s USING(github_repository_id)
                        WHERE lower(r.canonical_owner_repo) = lower(s.canonical_name)
                            AND lower(r.url) = lower(s.url)
                            AND s.source_type IN ('GITHUB', 'GITHUB_REPOSITORY')
                    """)}
                if observations is None:
                    observations = opportunity_inventory(self.root, include_no_action=True)["items"]
                for op in observations:
                    source = op["source"]
                    name = _registered_github_name(source, registered)
                    if not name:
                        continue
                    existing = by_name.get(name.lower())
                    previous = (existing or {}).get("opportunity")
                    if previous and not previous["history_only"] and op["history_only"]:
                        # A retired workflow must not displace the current source or its trial.
                        continue
                    row=connection.execute('SELECT github_repository_id,description FROM repositories WHERE lower(canonical_owner_repo)=?',(name.lower(),)).fetchone()
                    repository_id=row[0] if row else None
                    action = op['next_action']
                    if action == 'AVAILABLE':
                        category = 'USABLE'
                    elif action == 'HUMAN_REVIEW':
                        category = 'HUMAN_DECISION'
                    elif action in SUGGESTION_LABELS and not op['history_only']:
                        category = 'EVALUATION_SUGGESTED'
                    elif (op.get('watch_condition') or {}).get('active'):
                        category = 'WATCHLIST'
                    else:
                        category = 'ARCHIVED'
                    independent_gate=False
                    if (repository_id and op['recommendation']=='TRIAL_RECOMMENDED' and not op['history_only']
                            and self._table_exists(connection,'risk_assessments')):
                        from .capability_trial import trial_facts_from_connection
                        independent_gate = trial_facts_from_connection(connection, repository_id)['human_gate']
                        if independent_gate:
                            category='HUMAN_DECISION'
                    reason=history_reason({**op,'source_description':row[1] if row else ''},op.get('trial_observation'))
                    if reason['reason']=='DUPLICATE_SUPERSEDED':
                        category='ARCHIVED'
                    projected={'repository':name,'repository_id':repository_id,'url':source['url'],
                        'capability_name':op['what_is_new'],'human_summary':op['what_is_new'],
                        'best_route':'GENERAL','entity_kind':'SOURCE','semantic_action':op['recommendation'],
                        'formal_reviewed':repository_id in reviewed,'human_category':category,
                        'human_category_label':{'ARCHIVED':'历史参考','USABLE':'已验证可用',
                            'EVALUATION_SUGGESTED': SUGGESTION_LABELS.get(action),
                            'HUMAN_DECISION':'需复核权限','WATCHLIST':'有条件观察'}[category],
                        'decision_kind': 'PERMISSION_REVIEW' if category == 'HUMAN_DECISION' else None,
                        'updated_at':op['observed_at'],'reviewed_at':op['observed_at'],
                        'reconsiderable':op['reconsiderable'] and reason['reconsiderable'],'history_reason':reason,
                        'next_step':(op['trial_plan'] + ('；准备阻点：'+str(op['automatic_trial'].get('reason',''))
                            if op.get('automatic_trial') and op['automatic_trial'].get('reason') else '')
                            + ('；独立权限审查仍有 Human Gate；低风险建议不能替代已记录的权限证据。' if independent_gate else '')),
                        'runnable':False,'installed':False,
                        'main_limitations':[op['personal_delta']['uncertainties']],
                        'opportunity':op}
                    if reason['reason']=='DUPLICATE_SUPERSEDED':
                        projected['next_step']='来源已迁移；旧建议保留为历史，不重复试验同一核心。维护中的来源须依新证据另行判断。'
                    if existing:
                        existing['opportunity']=op
                        # A suggestion cannot evict a real queue entry, user feedback, or an owned capability.
                        keep_decision = (existing.get('human_category') == 'HUMAN_DECISION'
                                         and category == 'EVALUATION_SUGGESTED')
                        if (existing.get('human_category') not in {'USED','USABLE','ADOPTED_METHOD',
                                                                  'WAITING_VALIDATION','VALIDATING'}
                                and not keep_decision and not existing.get('human_decision')):
                            existing.update({k:projected[k] for k in ('human_category','human_category_label','updated_at',
                                'reviewed_at','reconsiderable','history_reason','next_step','formal_reviewed','decision_kind')})
                    else:
                        if repository_id and name.lower() in registered:
                            projected.update(self._source_intelligence(connection, repository_id))
                        cards.append(projected)
                        by_name[name.lower()] = projected
                sources={r[1].lower():(r[0],r[2]) for r in connection.execute('SELECT github_repository_id,canonical_owner_repo,description FROM repositories')}
                for card in cards:
                    identity,description=sources.get(card['repository'].lower(),(None,''))
                    trial=historical_trials.get(identity)
                    card['trial_record'] = trial_record(card, trial)
                    if card.get('human_category') in {'ARCHIVED','NOT_ADOPTED','VALIDATION_FAILED'} and (trial or description):
                        op=card.get('opportunity') or {}
                        reason=history_reason({'personal_delta':op.get('personal_delta') or {
                            'expected_improvement':card.get('capability_delta',''),
                            'uncertainties':' '.join(str(x) for x in card.get('limitations',{}).values())},
                            'source_description':description,'trial_plan':card.get('next_step','')},trial or op.get('trial_observation'))
                        card.update(history_reason=reason,reconsiderable=reason['reconsiderable'])
            finally:
                connection.close()
        for card in cards:
            _align_decision(card)
            for key in ("updated_at", "evidence_timestamp", "reviewed_at"):
                card[key] = _parse_time(card.get(key))
        filters = filters or {}
        query = filters.get("q", "").strip().lower()
        state = filters.get("state", "").strip()
        category = filters.get("category", "").strip()
        if query:
            cards = [card for card in cards if query in json.dumps(card, ensure_ascii=False).lower()]
        if state:
            cards = [card for card in cards if state in {
                card.get("human_category"), card.get("lifecycle_status"), card.get("activation_state")
            }]
        if category:
            cards = [card for card in cards if card.get("best_route") == category]
        from .gap_engine import gap_projection
        if profile is None:
            profile = gap_projection(self.root, self.db_path)['profile']
        scopes={impl['source']['canonical_name'].lower():impl['verified_scope']
                for cap in profile['capabilities'] for impl in cap['implementations'] if impl.get('verified_scope')}
        for card in cards:
            scope=scopes.get(card.get('repository','').lower())
            if scope and card.get('human_category') in {'USABLE','USED'}:
                card.update(human_summary=scope['problem_solved'],capability_name=scope['name'],
                    problem_solved=scope['problem_solved'],when_to_use=[scope['when_to_use']],
                    main_limitations=['已验证：'+scope['verified_scope'],'未验证：'+', '.join(scope['untested_paths'])],
                    operational_scope=scope,runnable=True,installed=True,safe_invocation_available=True,
                    next_step='匹配任务后通过已验证入口处理选定的公开输入；普通模型足够时直接处理，调用不记为 USED。')
        return sorted(cards, key=lambda item: _safe_date_sort(item.get("updated_at")), reverse=True)

    def _reviewed_projects(self, connection):
        ids = {r[0] for r in connection.execute('SELECT github_repository_id FROM chancellor_decisions')}
        if self._table_exists(connection,'stage_b_packet_state'):
            ids.update(r[0] for r in connection.execute("SELECT repository_id FROM stage_b_packet_state WHERE state='COMPLETE' AND projection_complete=1 AND repository_id IS NOT NULL"))
        return ids

    def _repository_names(self, connection: sqlite3.Connection, ids: list[int]) -> dict[int, str]:
        if not ids or not self._table_exists(connection, "repositories"):
            return {}
        placeholders = ",".join("?" for _ in ids)
        rows = connection.execute(
            f"SELECT github_repository_id, canonical_owner_repo FROM repositories WHERE github_repository_id IN ({placeholders})",
            ids,
        ).fetchall()
        return {int(row[0]): row[1] for row in rows}

    def _recent_discoveries(self, connection: sqlite3.Connection, limit: int = 8) -> list[dict[str, Any]]:
        if not self._table_exists(connection, "candidate_observations"):
            return []
        rows = connection.execute("""
            SELECT o.github_repository_id, o.observed_at, o.discovery_domain, o.source_query,
                   o.priority, o.deterministic_decision, r.canonical_owner_repo, r.url,
                   r.description, r.previous_decision
            FROM candidate_observations o
            JOIN repositories r ON r.github_repository_id=o.github_repository_id
            ORDER BY o.observed_at DESC, o.id DESC LIMIT ?
        """, (limit,)).fetchall()
        items = [{
            "type": "discovery",
            "time": row["observed_at"],
            "repository": row["canonical_owner_repo"],
            "url": row["url"],
            "summary": row["description"] or "暂无项目简介",
            "source": row["discovery_domain"] or row["source_query"],
            "stage": "发现与初筛记录（尚非最终判断）",
            "priority": row["priority"],
            "decision": row["deterministic_decision"],
        } for row in rows]
        from .candidate_pipeline import STAGE_LABELS
        for item, row in zip(items, rows):
            if self._table_exists(connection, "canonical_candidates"):
                candidate = connection.execute("SELECT stage FROM canonical_candidates WHERE github_repository_id=?", (row["github_repository_id"],)).fetchone()
                if candidate:
                    item["stage"] = STAGE_LABELS.get(candidate[0], candidate[0])
            final = connection.execute("SELECT decision_json FROM chancellor_decisions WHERE github_repository_id=?", (row["github_repository_id"],)).fetchone()
            if final:
                item["stage"] = "Chancellor 最终决定：" + _human_activity_status(_json(final[0], {}).get("ACTION"))
        return items

    def _validating(self, connection: sqlite3.Connection) -> list[dict[str, Any]]:
        if not self._table_exists(connection, "activation_queue"):
            return []
        rows = connection.execute("""
            SELECT q.*, r.canonical_owner_repo, r.url
            FROM activation_queue q LEFT JOIN repositories r
              ON r.github_repository_id=q.repository_id
            WHERE q.status IN ('PENDING','PROCESSING','RETRYABLE')
            ORDER BY q.created_at DESC, q.id DESC
        """).fetchall()
        return [{
            "repository": row["canonical_owner_repo"] or f"repository:{row['repository_id']}",
            "url": row["url"],
            "step": ACTIVATION_PHASE_LABELS.get(row["phase"], "等待验证") if row["status"] != "RETRYABLE" else "等待重试",
            "started_at": row["last_attempt_at"] or row["created_at"],
            "risk": row["activation_tier"],
            "result": row["failure_class"] or row["desired_next_state"],
            "status": row["status"],
        } for row in rows]

    def activity(self, limit: int = 30) -> list[dict[str, Any]]:
        connection = self._connection()
        if connection is None:
            return []
        try:
            events: list[dict[str, Any]] = []
            if self._table_exists(connection, "candidate_pipeline_events"):
                from .candidate_pipeline import STAGE_LABELS
                for row in connection.execute("""SELECT e.*,r.canonical_owner_repo,r.url FROM candidate_pipeline_events e
                    LEFT JOIN repositories r USING(github_repository_id) ORDER BY e.id DESC LIMIT 30"""):
                    events.append({"type": "candidate_pipeline", "time": row["created_at"],
                        "title": "候选准入" if row["event"] == "ADMITTED" else "候选流水线",
                        "repository": row["canonical_owner_repo"], "url": row["url"],
                        "status": STAGE_LABELS.get(row["event"], "准入通过" if row["event"] == "ADMITTED" else "单候选恢复"),
                        "machine_status": row["event"], "detail": row["detail"]})
            if self._table_exists(connection, "scan_runs"):
                for row in connection.execute("SELECT * FROM scan_runs ORDER BY started_at DESC LIMIT 20"):
                    raw_status = row["status"] or "运行中"
                    events.append({"type": "radar", "time": row["started_at"], "title": "Radar 扫描", "repository": "", "status": _human_activity_status(raw_status), "machine_status": raw_status, "detail": f"候选 {row['candidate_count']} 个，失败 {row['failure_count']} 个"})
            if self._table_exists(connection, "chancellor_decision_history"):
                rows = connection.execute("""
                    SELECT h.*, r.canonical_owner_repo, r.url
                    FROM chancellor_decision_history h LEFT JOIN repositories r
                      ON r.github_repository_id=h.github_repository_id
                    ORDER BY h.imported_at DESC, h.id DESC LIMIT 30
                """).fetchall()
                for row in rows:
                    decision = _json(row["decision_json"], {})
                    raw_status = decision.get("ACTION", "已判断")
                    events.append({"type": "chancellor", "time": row["imported_at"], "title": "Chancellor 判断", "repository": row["canonical_owner_repo"] or "未知项目", "url": row["url"], "status": _human_activity_status(raw_status), "machine_status": raw_status, "detail": decision.get("WHAT_IS_IT", "")})
            if self._table_exists(connection, "activation_records"):
                rows = connection.execute("""
                    SELECT a.*, r.canonical_owner_repo, r.url
                    FROM activation_records a LEFT JOIN repositories r
                      ON r.github_repository_id=a.github_repository_id
                    ORDER BY a.updated_at DESC LIMIT 30
                """).fetchall()
                for row in rows:
                    raw_status = row["activation_state"]
                    events.append({"type": "activation", "time": row["updated_at"], "title": "能力状态变化", "repository": row["canonical_owner_repo"] or "未知项目", "url": row["url"], "status": _human_activity_status(raw_status), "machine_status": raw_status, "detail": row["notes"] or ""})
            if self._table_exists(connection, "activation_queue"):
                rows = connection.execute("""SELECT q.*,r.canonical_owner_repo,r.url FROM activation_queue q
                    LEFT JOIN repositories r ON r.github_repository_id=q.repository_id
                    ORDER BY q.id DESC LIMIT 30""").fetchall()
                for row in rows:
                    phase = row["phase"]
                    events.append({"type": "activation", "time": row["updated_at"],
                        "title": "能力验证", "repository": row["canonical_owner_repo"] or "未知项目",
                        "url": row["url"], "status": ACTIVATION_PHASE_LABELS.get(phase, phase),
                        "machine_status": row["status"],
                        "detail": row["failure_class"] or ("阶段：" + phase)})
            if self._table_exists(connection, "capability_invocations"):
                rows = connection.execute("""SELECT v.*,s.canonical_name,s.url
                    FROM capability_invocations v
                    JOIN capability_implementations i USING(implementation_id)
                    JOIN capability_sources s USING(source_id)
                    ORDER BY v.id DESC LIMIT 30""").fetchall()
                for row in rows:
                    summary = _json(row["output_summary_json"], {})
                    effect = _json(row["downstream_effect_json"], {})
                    status = "CAPABILITY_INVOCATION_FAILED" if not row["success"] else "USED" if row["material_use"] else "NO_MATERIAL_USE"
                    detail = (f"发现 {summary.get('raw_count', 0)} 条索引链接，规范化 {summary.get('normalized_count', 0)} 个仓库，"
                              f"新线索 {summary.get('new_count', 0)} 个，进入处理 {summary.get('selected_new_count', 0)} 个，"
                              f"初步语义筛选 {summary.get('semantic_reviewed_count', 0)} 个（不是最终采纳）")
                    if row["failure_code"]:
                        detail += f"；来源提醒：{row['failure_code']}"
                    if effect.get("material_rejected_reason") == "IRRELEVANT_FAMILY_HISTORY_RESULT":
                        detail += "；主题不匹配，未计入真实使用"
                    events.append({"type": "capability_invocation", "time": row["invoked_at"],
                                   "title": "Radar 使用能力" if row["consumer"] == "RADAR_DISCOVERY" else "能力调用",
                                   "repository": row["canonical_name"], "url": row["url"],
                                   "status": "调用失败" if not row["success"] else "已实际使用" if row["material_use"] else "已调用，无有效新结果",
                                   "machine_status": status, "detail": detail})
            for event in events:
                event["time"] = _parse_time(event.get("time"))
            events.sort(key=lambda item: _safe_date_sort(item.get("time")), reverse=True)
            return events[:max(1, limit)]
        finally:
            connection.close()

    def documents(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        candidates: list[Path] = []
        for name in ROOT_DOCUMENTS:
            candidates.append(self.root / name)
        for directory in DOC_ROOTS:
            path = self.root / directory
            if path.is_dir():
                candidates.extend(path.rglob("*.md"))
        for path in candidates:
            try:
                relative = path.resolve().relative_to(self.root).as_posix()
            except (OSError, ValueError):
                continue
            if path.is_file() and path.suffix.lower() == ".md" and self._is_allowed_document(relative):
                found.append({"path": relative, "title": self._title(path), "category": self._category(relative), "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")})
        return sorted({item["path"]: item for item in found}.values(), key=lambda item: (item["category"], item["title"].lower()))

    def document_text(self, relative_path: str) -> str:
        path = self._resolve_document(relative_path)
        return path.read_text(encoding="utf-8")

    def _is_allowed_document(self, relative_path: str) -> bool:
        normalized = relative_path.replace("\\", "/").lstrip("/")
        if normalized in ROOT_DOCUMENTS:
            return True
        return any(normalized == root or normalized.startswith(root + "/") for root in DOC_ROOTS)

    def _resolve_document(self, relative_path: str) -> Path:
        if not relative_path or Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
            raise ValueError("document path is outside the approved documentation roots")
        candidate = (self.root / relative_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as error:
            raise ValueError("document path is outside the project root") from error
        if not self._is_allowed_document(candidate.relative_to(self.root).as_posix()) or not candidate.is_file():
            raise FileNotFoundError("document is not an approved project document")
        return candidate

    @staticmethod
    def _title(path: Path) -> str:
        try:
            first = path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
        except (OSError, IndexError):
            first = path.stem
        return first.lstrip("# ").strip() or path.stem

    @staticmethod
    def _category(relative: str) -> str:
        if relative.startswith("docs/"):
            return "产品文档"
        if "RELEASE" in relative.upper() or "PUBLIC" in relative.upper():
            return "发布文档"
        if relative.startswith("reports/") or relative.startswith("library/"):
            return "能力报告"
        if relative in {"README.md", "README.zh-CN.md", "CONTRIBUTING.md"}:
            return "产品文档"
        return "开发历史"

    def runtime(self, *, refresh: bool = False) -> dict[str, Any]:
        """Slow probes are independent of the local library and navigation."""
        return {"health": health_report(self.root, refresh_probes=refresh),
                "secure_execution": secure_execution_status(self.root),
                "execution_profiles": profile_status(self.root)}

    def workspace(self) -> dict[str, Any]:
        """Read validated observations once. Do not send repeated historical profiles to the UI."""
        return self._snapshot(fast=True)

    def snapshot(self) -> dict[str, Any]:
        return self._snapshot(fast=False)

    def _snapshot(self, *, fast: bool) -> dict[str, Any]:
        from .gap_engine import gap_projection
        from .opportunity_intelligence import list_opportunities, opportunity_inventory
        from .dashboard_brief import needs_isolation
        gaps = gap_projection(self.root, self.db_path)
        if fast:
            result = opportunity_inventory(self.root, include_no_action=True)
            observations = [{k: v for k, v in op.items() if k != "personal_snapshot"}
                            for op in result["items"]]
            cards = self.capabilities(observations=observations, profile=gaps["profile"])
            highlights = [op for op in observations if not op["history_only"] and op.get("attention") is not False]
            opportunities = {"status": result["status"], "items": highlights[:3]}
        else:
            opportunities = list_opportunities(self.root)
            cards = self.capabilities(profile=gaps["profile"])
        entities = self._entity_snapshot()
        owned_capabilities = entities["capability_entities"]
        for item in owned_capabilities:
            personal=next((c for c in gaps['profile']['capabilities'] if c['capability_id']==item['capability_id']),{})
            implementations = personal.get("implementations", [])
            item["operational_scopes"] = [i["verified_scope"] for i in implementations if i.get("verified_scope")]
            if fast:
                item["requires_isolation"] = needs_isolation(implementations)
        infrastructure = [x for x in owned_capabilities if x['kind']=='INFRASTRUCTURE']
        user_capabilities = [x for x in owned_capabilities if x['kind']=='USER_CAPABILITY']
        entities['capability_entities'] = user_capabilities
        entities['infrastructure_entities'] = infrastructure
        adopted_methods = entities["method_entities"]
        stale_reviews = entities["stale_reviews"]
        categories = [card.get("human_category", "") for card in cards]
        validating = []
        recent = []
        reviewed_count = 0
        dates = {}
        scans = []
        versions = []
        connection = self._connection()
        if connection is not None:
            try:
                if fast:
                    from .dashboard_brief import review_dates, version_reviews
                    if self._table_exists(connection, "delta_review_queue"):
                        versions = version_reviews(connection)
                        for version in versions:
                            version["reviewed_at"] = _parse_time(version["reviewed_at"])
                    dates = review_dates(connection)
                    reviewed_count = len(dates)
                else:
                    reviewed_count = len(self._reviewed_projects(connection))
                recent = self._recent_discoveries(connection)
                validating = self._validating(connection)
                if fast and self._table_exists(connection, "scan_runs"):
                    scans = [dict(row) for row in connection.execute("""
                        SELECT started_at, completed_at, status, request_count, candidate_count,
                               failure_count, failure_class
                        FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 7
                    """)]
            finally:
                connection.close()
        summary = {
            "opportunities": opportunities,
            "recent_discoveries": recent,
            **entities,
            "counts": {
                "total": len(cards),
                "reviewed_projects": reviewed_count,
                "reviewed_projects_basis": "UNIQUE_REPOSITORY_ID; legacy decision or completed projected Stage-B receipt; advisory-only excluded",
                "user_capabilities": sum('AVAILABLE' in x['personal_states'] for x in user_capabilities),
                "infrastructure_capabilities": sum('AVAILABLE' in x['personal_states'] for x in infrastructure),
                "used_user_capabilities": sum('USED' in x['personal_states'] for x in user_capabilities),
                "usable": sum(any(state in {"AVAILABLE", "USED"} for state in item["personal_states"]) for item in owned_capabilities),
                "directly_usable": sum(any(state in {"AVAILABLE", "USED"} for state in item["personal_states"]) for item in owned_capabilities),
                "used": sum("USED" in item["personal_states"] for item in owned_capabilities),
                "used_capabilities": sum("USED" in item["personal_states"] for item in owned_capabilities),
                "available_capabilities": sum("AVAILABLE" in item["personal_states"] for item in owned_capabilities),
                "adopted_methods": len(adopted_methods),
                "active_patterns": len(adopted_methods),
                "processing": categories.count("VALIDATING"),
                "validating": categories.count("VALIDATING"),
                "waiting_validation": categories.count("WAITING_VALIDATION"),
                "evaluation_suggestions": categories.count("EVALUATION_SUGGESTED"),
                "watchlist": categories.count("WATCHLIST"),
                "human_gated": categories.count("HUMAN_DECISION"),
                "not_adopted": sum(category in {"NOT_ADOPTED", "VALIDATION_FAILED", "ARCHIVED"} for category in categories),
                "stale_reviews": len(stale_reviews),
            },
        }
        if fast:
            from .dashboard_brief import explain
            explain(self.root, summary, cards, dates)
            for row in summary["stale_reviews"]:
                row["created_at"] = _parse_time(row.get("created_at"))
            summary["recent_scans"] = scans
            summary["version_reviews"] = versions
            return {"summary": summary, "items": cards, "activity": self.activity()}
        health = health_report(self.root, cards=cards)
        return {
            **summary,
            "product": "TechChancellor",
            "name_zh": "技术丞相",
            "personal_capability_profile": gaps["profile"],
            "capability_gaps": gaps["gaps"],
            "status": "异常" if health.get("status") == "NOT_EVALUATED" else "提醒" if str(health.get("status", "")).startswith("DEGRADED") else "正常",
            "health": health,
            "secure_execution": secure_execution_status(self.root),
            "execution_profiles": profile_status(self.root),
            "latest_scan": health.get("latest_scan_run"),
            "latest_chancellor": health.get("latest_stage_b_run"),
            "validating": validating,
            "my_capabilities_cards": user_capabilities,
            "method_cards": adopted_methods,
            "pending_cards": [card for card in cards if card.get("human_category") in {"WAITING_VALIDATION", "VALIDATING", "HUMAN_DECISION"}],
            "watch_archive_cards": [card for card in cards if card.get("human_category") in {"WATCHLIST", "NOT_ADOPTED", "VALIDATION_FAILED", "ARCHIVED"}],
            "directly_usable_cards": [card for card in cards if card.get("human_category") in {"USED", "USABLE"}],
            "knowledge_cards": [card for card in cards if card.get("human_category") == "ADOPTED_METHOD"],
            "not_adopted_cards": [card for card in cards if card.get("human_category") in {"NOT_ADOPTED", "VALIDATION_FAILED", "ARCHIVED"}],
            "human_gated_cards": [card for card in cards if card.get("human_category") == "HUMAN_DECISION"],
        }
