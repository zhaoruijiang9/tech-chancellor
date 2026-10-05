from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from .registry import load_registry


HUMAN_CATEGORY_LABELS = {
    "USED": "已经实际使用",
    "USABLE": "现在可以使用",
    "ADOPTED_METHOD": "已采用的方法",
    "WAITING_VALIDATION": "已排队，待验证",
    "VALIDATING": "正在处理",
    "HUMAN_DECISION": "需要你决定",
    "WATCHLIST": "继续观察",
    "NOT_ADOPTED": "暂不采用",
    "VALIDATION_FAILED": "验证未通过",
    "ARCHIVED": "已归档",
}


def _queue_attempted(queue_records: list[dict[str, Any]]) -> bool:
    return any(
        int(record.get("attempt_count") or 0) > 0
        or record.get("status") in {"PROCESSING", "FAILED_TERMINAL"}
        for record in queue_records
    )


def load_human_library_evidence(
    db_path: str | Path,
) -> tuple[dict[int, dict[str, Any]], dict[int, list[dict[str, Any]]]]:
    """Load the latest owner feedback and activation queue facts read-only."""
    feedback: dict[int, dict[str, Any]] = {}
    queues: dict[int, list[dict[str, Any]]] = {}
    path = Path(db_path).resolve()
    if not path.is_file():
        return feedback, queues
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "user_feedback" in tables:
            rows = connection.execute("""
                SELECT f.github_repository_id, f.label, f.note, f.created_at
                FROM user_feedback f
                JOIN (
                    SELECT github_repository_id, MAX(id) AS id
                    FROM user_feedback
                    GROUP BY github_repository_id
                ) latest ON latest.id = f.id
            """).fetchall()
            feedback = {int(row["github_repository_id"]): dict(row) for row in rows}
        if "activation_queue" in tables:
            for row in connection.execute("SELECT * FROM activation_queue ORDER BY id"):
                queues.setdefault(int(row["repository_id"]), []).append(dict(row))
    finally:
        connection.close()
    return feedback, queues


def project_human_library_item(
    card: dict[str, Any],
    latest_feedback: dict[str, Any] | None = None,
    queue_records: list[dict[str, Any]] | None = None,
    flow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive the human-facing library state without rewriting source history."""
    repository = str(card.get("repository") or "")
    source = next((s for s in load_registry()["sources"] if s["repository"].lower() == repository.lower()), {})
    is_method_source = bool(card.get("methods") or source.get("methods"))
    state = str(card.get("activation_state") or "")
    feedback = latest_feedback or card.get("human_decision") or None
    queue = queue_records or []
    flow = flow or {}
    validation = flow.get('validation') or {}
    category = "WATCHLIST"
    item_kind = "KNOWLEDGE_REFERENCE"
    reason = "当前只有评审或参考证据，没有安装、可运行或实际采用证据。"
    next_step = "继续观察；出现明确需求和新增证据后再评审。"
    processing_state = "NONE"
    human_action_required = False
    context = card.get('gap_review_context', {})
    if context.get('review_only') and not feedback and state not in {'TRIAL_ENABLED', 'USED'}:
        # A formal review (and its legacy boundary row) is not an activation request.
        qualification = context.get('qualification') or {}
        if qualification.get('qualification_state') in {'REJECTED', 'LIMITED'}:
            category = 'NOT_ADOPTED' if qualification['qualification_state'] == 'REJECTED' else 'WATCHLIST'
            reason = '固定版本的资格审查尚未形成可执行方案；原始评审与阻断记录保留。'
            next_step = '只有源码、依赖或受控执行路径出现新证据后再评估。'
        elif context.get('selected') and context.get('gap_state') == 'SOLUTION_REQUIRES_APPROVAL':
            category, human_action_required = 'HUMAN_DECISION', True
            reason = '当前选中方案仍有评审层面的授权边界，需要先完成实现资格审查。'
            next_step = '先确认实际执行需求和风险，再判断是否需要授权。'
        else:
            reason = '仅完成缺口候选评审，尚未选中或进入受控验证。'
        trial = context.get('trial_observation') or {}
        if trial.get('status') == 'SANDBOX_EVALUATED':
            if trial.get('outcome') in {'MARGINAL', 'NO_DELTA', 'NEGATIVE'}:
                category = 'NOT_ADOPTED'
                reason = '已完成隔离试跑；当前任务的能力增量不足以支持正式接入。'
                next_step = '保留比较证据；优先评估现有清单中更匹配当前缺口的方案。'
            else:
                category = 'WATCHLIST'
                reason = '已完成隔离试跑；试跑证据尚不代表长期可调用或实际使用。'
                next_step = '结合实际价值与可复现接入方案判断是否继续激活。'
        elif trial.get('status') == 'TRIAL_FAILED':
            category = 'WATCHLIST'
            reason = '隔离试跑已尝试并停止；失败证据已保留，尚未形成能力价值结论。'
            next_step = '先处理已观察到的具体失败，再判断重试是否值得。'
        result = {**card, 'historical_activation_state': state, 'activation_state': 'REVIEW_ONLY',
                'human_category': category, 'human_category_label': HUMAN_CATEGORY_LABELS[category],
                'item_kind': 'CANDIDATE', 'classification_reason': reason, 'next_step': next_step,
                'human_action_required': human_action_required, 'processing_state': 'NONE',
                'installed': False, 'runnable': False, 'safe_invocation_available': False,
                'qualification': qualification or None,
                'trial_observation': context.get('trial_observation')}
        if category == 'WATCHLIST':
            from .capability_flow import apply_watch
            result = apply_watch(result, flow.get('watch'))
        return result

    if state == "USED" or card.get("real_use_outcome") == "USED_SUCCESSFULLY":
        category = "USED"
        item_kind = "CAPABILITY"
        reason = "已有受控安装、隔离测试和真实任务成功使用证据。"
        next_step = "在授权范围内继续复用，并保留现有安全边界。"
    elif state == "TRIAL_ENABLED":
        category = "USABLE"
        item_kind = "CAPABILITY"
        reason = "受控试用已启用，当前具备可调用入口，但还没有真实使用证据。"
        next_step = "在合适的低风险任务中使用并记录结果。"
    elif is_method_source and card.get("method_adoption_state") == "ADOPTED":
        category = "ADOPTED_METHOD"
        item_kind = "METHOD_SOURCE"
        reason = "该来源至少有一个方法同时具备可验证的工作流机制和真实使用证据。"
        next_step = "继续通过已记录的工作流机制使用，并保留使用证据。"
    elif is_method_source:
        category = "WATCHLIST"
        item_kind = "METHOD_SOURCE"
        reason = "已提炼出方法参考，但没有发现可验证的本地工作流机制和对应使用证据。"
        next_step = "保留为知识参考；只有真实进入工作流后才能标记为已采用。"
    elif feedback and feedback.get("label") == "APPROVE_FOR_REVIEW":
        active = any(record.get("status") == "PROCESSING" for record in queue)
        item_kind = "CANDIDATE"
        reason = "用户已允许隔离评估；批准本身不会创建执行计划，也不会消除实际权限边界。"
        if active:
            category, processing_state = 'VALIDATING', 'IN_PROGRESS'
            next_step = '正在执行队列中的验证；查看结果与阻断原因。'
        elif validation.get('status') == 'COMPLETED':
            category = 'VALIDATION_FAILED' if validation.get('outcome') == 'FAILED' else 'NOT_ADOPTED'
            processing_state = 'VALIDATION_COMPLETE'
            reason = validation['result']
            next_step = validation['next_step']
        elif validation.get('status') == 'READY' and validation.get('execute_after') and validation.get('execution_condition'):
            category, processing_state = 'WAITING_VALIDATION', 'QUEUED_WITH_CONDITION'
            next_step = validation['execution_condition'] + '；计划时间：' + validation['execute_after']
        elif any(record.get('status') in {'PENDING', 'RETRYABLE'} for record in queue):
            category, processing_state = 'WAITING_VALIDATION', 'QUEUED'
            next_step = '已有验证任务；下一次 activation worker 处理满足条件的队列项。'
        elif validation.get('status') == 'HUMAN_GATE':
            category, processing_state, human_action_required = 'HUMAN_DECISION', 'SPECIFIC_HUMAN_GATE', True
            next_step = validation['user_action']
        else:
            category, processing_state = 'ARCHIVED', 'NO_EXECUTABLE_PLAN'
            reason += '当前没有可执行计划，旧队列已阻断或结束。'
            next_step = '需先限定入口、公开或合成输入及执行条件；同一评审批准无需重复提交。'
    elif feedback and feedback.get("label") == "WATCH":
        category = "WATCHLIST"
        item_kind = "CANDIDATE"
        reason = "用户已经选择继续观察；当前不安装、不运行。"
        next_step = "等待新的项目证据或明确需求。"
    elif feedback and feedback.get("label") in {"NOT_USEFUL", "TOO_RISKY"}:
        category = "NOT_ADOPTED"
        item_kind = "PROJECT"
        reason = "用户已经明确选择暂不采用。"
        next_step = "保留历史记录，不再主动推进。"
    elif 'REJECTED' in card.get('implementation_states', []):
        category = "NOT_ADOPTED"
        item_kind = "PROJECT"
        reason = "已有持久化的不采用结论；当前没有新的采用证据。"
        next_step = "保留历史记录，只有实质新证据时重新评审。"
    elif card.get("semantic_action") in {"IGNORE", "ARCHIVE"}:
        category = "ARCHIVED" if card.get("semantic_action") == "ARCHIVE" else "NOT_ADOPTED"
        item_kind = "PROJECT"
        reason = "最终 Chancellor 判断不继续采用；没有安装或运行。"
        next_step = "保留决策证据；只有出现实质新证据时重新评审。"
    elif state == "BLOCKED_HUMAN":
        category = "HUMAN_DECISION"
        item_kind = "CANDIDATE"
        human_action_required = True
        reason = "该候选涉及需要用户明确授权的风险或集成边界。"
        next_step = "等待用户选择继续隔离评估、观察或不采用。"
    elif state in {"FAILED_WITH_EXPLAINED_REASON", "FAILED_TERMINAL"} and _queue_attempted(queue):
        category = "VALIDATION_FAILED"
        item_kind = "CANDIDATE"
        processing_state = "STOPPED_SAFELY"
        reason = "受控验证已经尝试并安全停止，未形成可运行能力。"
        next_step = "只有阻断条件发生实质变化时才重新验证。"
    elif any(record.get("status") in {"PENDING", "PROCESSING", "RETRYABLE"} for record in queue):
        category = "VALIDATING"
        item_kind = "CANDIDATE"
        processing_state = "IN_PROGRESS"
        reason = "候选正在受控验证；尚未形成可用或真实使用证据。"
        next_step = "查看验证阶段和阻断原因。"
    elif state in {"QUARANTINE_READY", "VALIDATING"}:
        category = "VALIDATING"
        item_kind = "CANDIDATE"
        processing_state = "IN_PROGRESS"
        reason = "候选已进入受控验证，但尚未形成可用或实际使用证据。"
        next_step = "完成隔离验证并记录结果。"
    elif state in {"TESTED_NOT_ADOPTED", "KEEP_REFERENCE_ONLY"}:
        category = "NOT_ADOPTED"
        item_kind = "PROJECT"
        reason = "现有结论明确为评审后暂不采用。"
        next_step = "保留历史记录，只有新增证据时重新评审。"
    elif card.get("semantic_action") == "REFERENCE_ONLY":
        category = "WATCHLIST"
        item_kind = "KNOWLEDGE_REFERENCE"
        reason = "最终 Chancellor 判断仅作知识参考，不代表安装、采用或可运行。"
        next_step = "按具体任务查阅参考；不自动部署整包。"

    installed = state in {"TRIAL_ENABLED", "USED"}
    runnable = installed and card.get("trial_status") in {"ENABLED", "ENABLED_CONTROLLED"}
    result = {
        **card,
        "human_category": category,
        "human_category_label": HUMAN_CATEGORY_LABELS[category],
        "item_kind": item_kind,
        "classification_reason": reason,
        "next_step": next_step,
        "human_action_required": human_action_required,
        "processing_state": processing_state,
        "installed": installed,
        "runnable": runnable,
        'validation_plan': validation or None,
    }
    if category == 'WATCHLIST':
        from .capability_flow import apply_watch
        result = apply_watch(result, flow.get('watch'))
    return result
