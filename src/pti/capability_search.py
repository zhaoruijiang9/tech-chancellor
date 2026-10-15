import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from .capability_library import _card, _read_rows


def _tokens(value: str) -> set[str]:
    return {token.lower() for token in re.findall(r"[A-Za-z0-9_]{3,}", value or "")}


def _is_local_maintenance_request(problem: str, task_context: str) -> bool:
    text = " ".join((problem, task_context)).lower()
    markers = (
        "typo", "spelling", "rename", "formatting", "format a ", "git status",
        "simple local maintenance", "known file", "deterministic calculation",
        "arithmetic", "local formatting",
    )
    return any(marker in text for marker in markers)


def search_capabilities(db_path: str | Path, *, problem: str, task_context: str,
                        project_context: str, current_capabilities: list[str],
                        constraints: list[str], limit: int = 3, project_label: str = "") -> dict[str, Any]:
    limit = max(0, min(3, int(limit)))
    if _is_local_maintenance_request(problem, task_context):
        return {"status": "NO_MATCH", "project_label": project_label, "results": []}
    cards = [_card(dict(row)) for row in _read_rows(db_path)]
    # New qualified slices need not have a legacy chancellor_decisions row.
    # Reuse actual ownership and activation facts; never manufacture a source
    # review or install an advisory recommendation during a read-only lookup.
    path=Path(db_path).absolute()
    if path.parent.name.lower()=='state':
        from .gap_engine import gap_projection
        profile=gap_projection(path.parent.parent,path)['profile']
        with closing(sqlite3.connect('file:'+path.as_posix()+'?mode=ro',uri=True)) as connection:
            connection.row_factory=sqlite3.Row
            for cap in profile['capabilities']:
                for impl in cap['implementations']:
                    scope=impl.get('verified_scope')
                    if not scope:continue
                    source=impl['source']
                    activation=dict(connection.execute('SELECT * FROM activation_records WHERE github_repository_id=?',
                                                       (source['github_repository_id'],)).fetchone())
                    card=next((c for c in cards if c['repository']==source['canonical_name']),None)
                    if card is None:
                        card={'repository':source['canonical_name'],'repository_id':source['github_repository_id'],
                              'url':source['url'],'best_route':'GENERAL'}
                        cards.append(card)
                    card.update(capability_name=scope['name'],problem_solved=scope['problem_solved'],
                        capability_delta=scope['problem_solved'],human_summary=scope['problem_solved'],
                        activation_state=activation['activation_state'],activation_tier=activation['activation_tier'],
                        pinned_version=activation['pinned_version'],evidence_maturity=activation['evidence_maturity'],
                        availability='GLOBAL_CODEX_CONTROLLED',safe_invocation_available=True,consumption_form='TOOL',
                        authorization='CURRENT_TASK_ALLOWED',authorization_boundary='PUBLIC_SYNTHETIC_JSON_ONLY_WITH_REVIEWED_SCOPE',
                        when_to_use=[scope['when_to_use']],task_scope=impl['task_scope'],verified_scope=scope,
                        limitations={'IS_IT_ACTUALLY_BETTER':'Verified useful optional slice; not a best-in-class or whole-repository claim'})
    query_tokens = _tokens(" ".join([problem, task_context, project_context]))
    current_tokens = _tokens(" ".join(current_capabilities))
    constraint_tokens = _tokens(" ".join(constraints))
    ranked = []
    for card in cards:
        if card.get("semantic_action") in {"IGNORE", "NOT_EVALUATED"} and not card.get('verified_scope'):
            continue
        text = " ".join(str(card[field]) for field in ("capability_name", "problem_solved", "capability_delta", "best_route"))
        if card.get('verified_scope'):
            text+=' '+card['verified_scope']['verified_scope']+' '+card['verified_scope']['when_to_use']
            text+=' '+card['verified_scope']['capability_id'].replace('_',' ')
        terms = _tokens(text)
        overlap = len(query_tokens & terms)
        duplication = len(current_tokens & terms)
        conflict = len(constraint_tokens & _tokens(str(card["limitations"])))
        score = overlap * 10 - duplication * 4 - conflict * 8
        if overlap or not query_tokens:
            card["matched_problem"] = problem
            card["relation_to_current_capabilities"] = "OVERLAP_REQUIRES_COMPARISON" if duplication else "POTENTIAL_INCREMENT"
            card["incremental_value"] = card["capability_delta"]
            card["constraint_fit"] = "CONFLICT" if conflict else "NO_KNOWN_CONFLICT"
            card["why_ranked"] = f"token_overlap={overlap}; current_overlap={duplication}; constraint_conflict={conflict}"
            ranked.append((score, card))
    ranked.sort(key=lambda item: (-item[0], item[1]["repository"]))
    results = [card for _, card in ranked[:limit]]
    return {"status": "MATCH" if results else "NO_MATCH", "project_label": project_label,
            "results": results}
