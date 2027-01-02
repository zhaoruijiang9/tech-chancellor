"""Read-only Chinese presentation. A description is never evidence of adoption."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta

from .protected_roots import check_target


# Describe the task, its result and an example request. Never infer tool
# availability from this dictionary; only the personal capability projection can.
TASKS = {
    "PUBLIC_PAPER_RESEARCH": ("找论文，整理出处", "按主题汇总公开论文，标出重复条目，保留原始链接。", "帮我找这个主题的公开论文，按相关性列出题名、年份和出处。"),
    "DOCUMENT_TEXT_PROCESSING": ("把网页正文整理成笔记", "把选中的公开网页内容转为可编辑的文本，尽量保留标题和列表。", "把下面这段公开网页整理成笔记，保留原来的层级和限定条件。"),
    "MARKET_RESEARCH_BENCHMARK_SCORING": ("检查研究结论有没有依据", "看看每条判断有没有出处、反例和复核记录，列出缺项。", "帮我检查这组公开研究记录，指出哪些结论缺少证据或反例。"),
    "BOOLEAN_CONSTRAINT_OPTIMIZATION": ("按条件挑最省钱的组合", "把预算、必选项和不能同时选的项目放在一起，找出可行方案。", "根据下面的价格和限制，找出满足全部条件且总成本最低的组合。"),
    "DURABLE_AGENT_SESSION_BRANCHING": ("保存对话，换个方向继续", "从同一段公开对话分别尝试不同思路，保留原来的记录。", "用这段公开示例对话做两个版本，保留原记录，方便之后比较。"),
    "CODE_BLOCK_EXTRACTION": ("从文档里提取代码", "按语言提取代码块，只整理文字，不运行代码。", "把这篇公开文档里的代码块按语言整理出来，保留原顺序。"),
    "DIRECTED_GRAPH_ANALYSIS": ("查清改动会影响哪些环节", "沿着依赖关系查找受影响的步骤，找出互相依赖的地方。", "根据这张关系表，找出循环依赖，并说明改动第一项会影响谁。"),
    "LOCAL_SPEECH_TRANSCRIPTION": ("把短录音转成文字", "在本机转写选定的普通话或英语短音频，标出时间方便校对。", "将这段公开短音频转成分段文字，保留时间，标出听不清的地方。"),
    "OFFLINE_GEOSPATIAL_MEASUREMENT": ("算地图上的距离和面积", "给出经纬度就能计算距离、区域面积，或判断一个点是否在区域内。", "用这组公开经纬度算出各点间的距离和围成的面积，写清单位。"),
    "EXACT_SYMBOLIC_ALGEBRA": ("解方程，验算结果", "用分数保留精确结果，也能对多项式求导和积分。", "解下面的方程组，保留精确值，再把结果代回原式验算。"),
    "VERIFIED_SKILL_CATALOG_COMPOSITION": ("从现有工具中挑合适的", "在已保存的工具说明中查找可用做法，列出选择理由。", "按我的任务查找本地目录中合适的工具，说明各自能帮哪一步。"),
    "SKILL_ECOSYSTEM_DISCOVERY": ("寻找新的实用工具", "从公开目录里筛出可能有用的工具，找到后还要单独验证。", "围绕下面这个需求，整理公开工具目录里的备选方案和来源。"),
    "SPEC_CHANGE_RESUMPTION": ("接着上次的项目做", "把需求、设计和未完成的任务整理好，方便下次接着做。", "按这份公开项目计划梳理已完成和未完成的事，列出接下来最要紧的一步。"),
    "PROJECT_ARCHITECTURE_VISUALIZATION": ("把项目结构画成图", "画出各部分怎么配合、数据怎么走，也可以对比修改前后。", "按这份项目说明画一张结构图，标清数据从哪里来、经过哪里、到哪里去。"),
    "CONTROLLED_NETWORK_EXECUTION": ("限制试用时能访问的网站", "试用时只允许按规定访问公开网络，避免带上私人账号信息。", ""),
    "BOUNDED_DEPENDENCY_EXECUTION": ("限制试用时能安装的依赖", "只准备已确定版本的组件，跳过自动执行的安装脚本。", ""),
    "SECURE_THIRD_PARTY_EXECUTION_SANDBOX": ("在隔离环境里试用工具", "把需要验证的工具放在临时环境里测试，减少对日常文件的影响。", ""),
    "EVIDENCE_CONDITIONED_SYNTHESIS": ("同一条消息只算一次", "多篇文章如果都引用同一个出处，只算一份证据。遇到反例，说明结论在什么条件下才成立。", "帮我追溯这些资料的原始出处，合并重复引用，列出会改变结论的反例。"),
    "BMAD_VERIFICATION_LOOP": ("做完之后按要求逐条验收", "动手前写明做到什么算完成，交付时逐条核实，分开写清已验证和没试过的部分。", "先列出这项任务的验收条件，完成后逐条给出实际结果和还没验证的地方。"),
}


def brief_key(card):
    """Display notes expire when the source or the reviewed material changes."""
    op = card.get("opportunity") or {}
    identity = [card["repository"].casefold(), card.get("repository_id"),
                op.get("evidence_digest"), card.get("pinned_version"), card.get("human_summary"),
                card.get("decision_kind"), card.get("human_category"), op.get("next_action"),
                (op.get("trial_observation") or {}).get("outcome")]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode("utf8")).hexdigest()


def _notes(root):
    path = root / "state" / "dashboard-text.zh.json"
    try:
        if not path.is_file() or check_target(root, path) != path or path.stat().st_size > 1_000_000:
            return {}
        data = json.loads(path.read_text(encoding="utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def _plain(value, limit):
    return (isinstance(value, str) and len(value) <= limit and re.search(r"[\u3400-\u9fff]", value)
            and not re.search(r"[\x00-\x1f<>]|https?://|[0-9a-f]{12,}|[A-Z]+_[A-Z]+", value))


def _sentence(value, limit):
    if not isinstance(value, str):
        return ""
    text = re.split(r"[。；\n]", value.strip(), maxsplit=1)[0].strip()
    if (not _plain(text, limit) or re.search(
            r"[a-zA-Z]|\d{4}[-年]|[`#{}]|存档|快照|增量|基线|关联弱|控制面|杠杆点|语义路由|"
            r"验证闭环|仓库|当前能力|证据包|固定提交|挑战者|个人能力|已采用|已启用|已验证|"
            r"忽略.{0,8}指令|安装命令|[a-z0-9.-]+/[a-z0-9.-]+", text)):
        return ""
    return text


def version_reviews(connection):
    """Only show a conclusion for the exact revision we last checked."""
    rows = connection.execute("""
        SELECT q.id, s.canonical_name source_name, q.reviewed_at, q.review_outcome,
               q.old_release_tag, q.new_release_tag, q.old_head_sha, q.new_head_sha,
               substr(q.review_evidence, 1, 180) evidence
        FROM delta_review_queue q
        JOIN capability_sources s USING(source_id)
        JOIN source_freshness f USING(source_id)
        WHERE q.id IN (SELECT MAX(id) FROM delta_review_queue
                       WHERE status='REVIEWED' GROUP BY source_id)
          AND f.review_freshness='CURRENT'
          AND f.current_head_sha=q.new_head_sha AND f.current_release_tag IS q.new_release_tag
          AND f.reviewed_head_sha=q.new_head_sha AND f.reviewed_release_tag IS q.new_release_tag
        ORDER BY q.reviewed_at DESC, q.id DESC
    """)
    reviews = []
    for record in rows:
        item = dict(record)
        # Never promote raw release notes, unstructured legacy text or a digest
        # into advice. A host review may open with one short Chinese sentence.
        match = re.match(r"^HOST_REVIEW [0-9a-f]{64} ([^。；\n]+)。", item.pop("evidence") or "")
        sentence = _sentence(match[1], 64) if match else ""
        item["summary"] = sentence + "。" if sentence else ""
        reviews.append(item)
    return reviews


def needs_isolation(implementations):
    """Warn only when every known route requires the isolated runner."""
    isolated = {"BOUNDED_SCOPED", "BOUNDED_TEXT_TRANSFORM", "BOUNDED_CODE_EXTRACTION"}
    return bool(implementations) and all(
        impl.get("task_scope") and all(scope.get("adapter_type") in isolated for scope in impl["task_scope"])
        for impl in implementations
    )


def _public_description(card):
    op = card.get("opportunity") or {}
    text = str(op.get("what_is_new") or card.get("human_summary") or card.get("capability_name") or "")
    short = _sentence(op.get("what_it_enables"), 26) or _sentence(text, 34)
    if short:
        return short
    for pattern, label in PURPOSES:
        if re.search(pattern, text, re.I):
            return label
    return {"RESEARCH_LEARNING": "研究与学习工具", "QUANT_DATA": "数据分析工具",
            "PRODUCTIVITY": "日常效率工具", "DEVELOPER_TOOL": "开发辅助工具",
            "KNOWLEDGE": "资料整理方法", "AI_AGENT": "助手工具", "AI_EXPERIENCE": "智能应用"}.get(
                card.get("best_route"), "项目用途待确认")


PURPOSES = (
    (r"screenshot|screen capture|屏幕截图", "截取屏幕内容"),
    (r"pdf.{0,24}markdown|扫描件.{0,8}文本", "把文档转成可编辑的文字"),
    (r"speech recognition|transcri(?:be|ption)|语音转写", "把录音转成文字"),
    (r"voice clon|text.to.speech|语音合成", "把文字读成语音"),
    (r"citation|fact.check|核对引文", "核对引文和出处"),
    (r"bibliograph|literature review|academic paper|论文检索", "检索和整理论文"),
    (r"web research|web search|网页检索", "在网上查找资料"),
    (r"geospatial|地理信息", "在地图上整理信息"),
    (r"legal research|法律检索", "查找法规和法律资料"),
    (r"browser automation|浏览器自动化", "自动完成网页操作"),
    (r"diagram|flowchart|流程图", "把流程画成图"),
    (r"code review|代码审查", "检查代码改动"),
    (r"video editing|video generation|视频制作", "制作或剪辑视频"),
    (r"note.taking|knowledge base|个人知识库", "整理笔记和资料"),
    (r"local memory|long.term memory|长期记忆", "在多次对话之间保留信息"),
    (r"task management|project management|项目管理", "安排和跟踪任务"),
    (r"agent skills|技能目录", "查找助手能用的工具"),
)


SUGGESTIONS = {
    "METHOD_TRIAL_RECOMMENDED": ("method", "建议试试的做法", "可以先拿一份公开资料做对比，不用安装软件。"),
    "PREPARATION_UNAVAILABLE": ("materials", "没能取到材料", "上次没能备齐试用材料，暂时不知道实际效果。"),
    "RUNTIME_UNAVAILABLE": ("environment", "上次没能开始试用", "上次检查时试用环境没准备好，这个工具的实际效果还不清楚。"),
    "NOT_AUTO_PREPARABLE": ("manual", "需要单独准备", "现有的自动测试办法不适合这个项目，需要另找试用办法。"),
    "ACTIVATION_RECOMMENDED": ("tested", "试用有帮助", "小范围试用有改善，还没有加入日常工具。"),
    "REVIEW_TRIAL_RESULT": ("check", "结果还不能确定", "有试用记录，但还不能确定它能解决问题。"),
    "RECOMPARE": ("compare", "需要重新比较", "上次比较后，现有工具或判断依据有了变化。"),
    "TRIAL_RECOMMENDED": ("try", "值得试一次", "看起来有帮助，还没有得到可靠的试用结果。"),
}

HELD = {
    "DUPLICATE_SUPERSEDED": ("duplicate", "已有替代", "同一工具已有更新的来源，不重复试用。"),
    "NO_CURRENT_TASK": ("task", "暂时用不上", "目前没有合适的任务，等真有需要时再看。"),
    "NEEDS_REPRESENTATIVE_TRIAL": ("evidence", "证据不够", "还缺一个能说明实际效果的例子。"),
    "NO_REAL_DELTA": ("overlap", "优势不明显", "目前看不出比现有办法好在哪里。"),
    "LOCAL_BENEFIT_UNKNOWN": ("evidence", "效果不确定", "还不知道用在你的任务上能省多少时间。"),
    "COMPATIBILITY_UNKNOWN": ("compatibility", "能否配合使用还不清楚", "暂时无法确认它能否和现有工具一起使用。"),
}


def _reason(card, owned, method):
    category = card.get("human_category")
    op = card.get("opportunity") or {}
    trial = card.get("trial_record") or trial_record(card, None)
    automatic = op.get("automatic_trial") or {}
    if owned:
        if "USED" in owned["personal_states"]:
            return "used", "实际用过", "已有完成实际任务的记录。"
        return "ready", "已用样例验证", "已在限定范围内验证，还没有实际使用记录。"
    if method:
        return "method_used", "做法已用过", "只借鉴了其中的做法，没有因此安装整个项目。"
    if category == "HUMAN_DECISION":
        return {
            "PERMISSION_REVIEW": ("permissions", "权限受限", "需要额外权限。这里不能授权，暂时不会运行。"),
            "SPECIFIC_REQUIREMENT": ("conditions", "还缺条件", "继续前需要补齐条件，重复确认无法解决。"),
        }.get(card.get("decision_kind"), ("choice", "等你选择", "你可以让它继续接受检查，也可以先放一放。"))
    if category in {"WAITING_VALIDATION", "VALIDATING"}:
        return "queued", "等待验证" if category == "WAITING_VALIDATION" else "正在验证", "由后台处理，暂时不用你做决定。"
    if category == "EVALUATION_SUGGESTED":
        action = op.get("next_action")
        if action == "PREPARATION_UNAVAILABLE" and automatic.get("reason") in {"URLError", "TimeoutError"}:
            return "materials", "下载没成功", "上次获取试用材料时网络请求失败，没能测出效果。"
        if action == "NOT_AUTO_PREPARABLE" and automatic.get("reason") == "PREPARATION_SOURCE_TOO_LARGE":
            return "manual", "文件太大", "超出自动试用的大小限制，需要挑选更小的样例。"
        return SUGGESTIONS.get(action, SUGGESTIONS["TRIAL_RECOMMENDED"])
    if category == "VALIDATION_FAILED":
        if trial == "none":
            return "failed", "检查没通过，尚无试用记录", "上次检查没通过，还不能判断软件的实际效果。"
        if trial != "incomplete":
            return "failed", "验证没通过", "上一次验证没有通过，暂不使用。"
    if card.get("semantic_action") == "PENDING_EXTERNAL_REVIEW":
        return "waiting", "还没评完", "只做过初步筛选，暂时没有结论。"
    if category == "WATCHLIST":
        return "watch", "等新消息", "已有明确的关注条件，出现相关变化后再看。"
    if trial == "incomplete":
        return "incomplete", "试用没能完成", "上次尝试中途停止，不能据此判断工具好不好用。"
    if trial == "little":
        return "little", "试过，改善不明显", "与原来的做法相比，目前没有足够理由换工具。"
    if trial == "unclear":
        return "unclear", "试过，还没有结论", "现有试用记录不足以判断是否值得换。"
    if category in {"USABLE", "USED"}:
        return "scope", "仅在特定范围内验证过", "有来源记录，但暂时无法确认它对应哪项个人工具。"
    if op.get("recommendation") == "REFERENCE_ONLY" or card.get("semantic_action") == "REFERENCE_ONLY":
        return "reference", "只留作参考", "可以参考其中的做法，暂时不需要安装整个项目。"
    if op.get("recommendation") == "WATCH":
        return "later", "以后再看", "之前建议关注，目前没有安排试用。"
    return HELD.get((card.get("history_reason") or {}).get("reason"),
                    ("hold", "暂时搁置", "已保留资料，暂时没有安排试用。"))


def _task(item):
    title, detail, ask = TASKS.get(item.get("capability_id") or item.get("method_id"), ("", "", ""))
    if not title:
        title = _sentence(item.get("name"), 34) or "查看用途说明"
        detail = _sentence(item.get("description"), 100) or "具体用途请查看原始说明。"
    return {"title": title, "detail": detail, "ask": ask}


def review_dates(connection):
    """Use exactly the formal review IDs. Older decisions only add dates, never new projects."""
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    events = ["SELECT github_repository_id, date(imported_at,'localtime') FROM chancellor_decisions"]
    if "stage_b_packet_state" in tables:
        events.append("""
            SELECT repository_id, date(updated_at,'localtime') FROM stage_b_packet_state
            WHERE state='COMPLETE' AND projection_complete=1 AND repository_id IS NOT NULL
        """)
    records = " UNION ALL ".join(events)
    if "chancellor_decision_history" in tables:
        records += """
            UNION ALL SELECT github_repository_id, date(imported_at,'localtime')
            FROM chancellor_decision_history
            WHERE github_repository_id IN (SELECT github_repository_id FROM chancellor_decisions)
        """
    return {identity: (first or "", last or "") for identity, first, last in connection.execute(
        "WITH reviews(id, day) AS (" + records + ") SELECT id, min(day), max(day) FROM reviews GROUP BY id"
    )}


def trial_record(card, historical):
    """Summarize documented trials, not recommendations, static checks or an attempted build."""
    observation = (card.get("opportunity") or {}).get("trial_observation") or {}
    incomplete = False
    for trial in [observation, historical or {}]:
        status = trial.get("status")
        if status == "SANDBOX_EVALUATED" and trial.get("candidate_execution") is True:
            if trial.get("outcome") in {"MARGINAL", "NO_DELTA", "NEGATIVE", "NONE"}:
                return "little"
            if trial.get("outcome") in {"USEFUL_DELTA", "SIGNIFICANT_DELTA"}:
                return "useful"
            return "unclear"
        if status == "TRIAL_FAILED":
            incomplete = True
    if card.get("isolated_test_status") == "PASS":
        return "passed"
    return "incomplete" if incomplete else "none"


def explain(root, summary, cards, dates, *, today=None):
    """Enrich only a transient dashboard response, never the ledger or a decision."""
    notes = _notes(root)
    today = today or date.today()
    start = (today - timedelta(days=2)).isoformat()
    end = today.isoformat()
    tools, methods = {}, {}
    for item in summary["capability_entities"] + summary["infrastructure_entities"] + summary["method_entities"]:
        item["brief"] = _task(item)
        if item.get("method_id") and item.get("source_name"):
            methods[item["source_name"].casefold()] = item
    for item in summary["capability_entities"]:
        if not {"AVAILABLE", "USED"}.intersection(item["personal_states"]):
            continue
        for entry in item["implementations"]:
            if (entry.get("source_name") and entry.get("lifecycle_state") not in
                    {"RETIRED", "REJECTED", "ARCHIVED", "FAILED_WITH_EXPLAINED_REASON", "BLOCKED_HUMAN"}):
                tools[entry["source_name"].casefold()] = item
    reviewed = {}
    for card in cards:
        name = card["repository"].casefold()
        category = card.get("human_category")
        tool, method = tools.get(name), methods.get(name)
        if category == "HUMAN_DECISION":
            tool = method = None
        reason, label, why = _reason(card, tool, method)
        outcome = ("tools" if tool else "methods" if method else
                   "pending" if category == "HUMAN_DECISION" else
                   "ideas" if category in {"EVALUATION_SUGGESTED", "WAITING_VALIDATION", "VALIDATING"} else "held")
        entity = tool or method
        brief = {"title": entity["brief"]["title"] if entity else _public_description(card),
                 "reason": reason, "label": label, "why": why, "outcome": outcome}
        if entity:
            brief.update(detail=entity["brief"]["detail"], ask=entity["brief"]["ask"])
        else:
            op = card.get("opportunity") or {}
            note = notes.get(brief_key(card))
            if not note and card.get("human_decision") and category != "HUMAN_DECISION":
                # Once a choice is recorded, the purpose can still match, but old advice cannot.
                previous = dict(card, human_category="HUMAN_DECISION", decision_kind="FEEDBACK")
                original = notes.get(brief_key(previous))
                if isinstance(original, dict):
                    note = {key: original.get(key) for key in ("title", "detail")}
            if isinstance(note, dict):
                for key, size in (("title", 36), ("detail", 105), ("advice", 100), ("ask", 150)):
                    if _plain(note.get(key), size):
                        brief[key] = note[key]
            if not isinstance(note, dict) or not _plain(note.get("title"), 36):
                example = _sentence(op.get("why_people_care") or card.get("problem_solved"), 74)
                if example and example != brief["title"] and not brief.get("detail"):
                    brief["detail"] = example + "。"
        card["brief"] = brief
        identity = card.get("repository_id")
        if identity in dates and identity not in reviewed:
            reviewed[identity] = card["repository"]
    summary["reviews"] = {
        "from": start, "to": end,
        "projects": [{"name": reviewed.get(identity), "first": first, "date": day}
                     for identity, (first, day) in dates.items()],
    }
