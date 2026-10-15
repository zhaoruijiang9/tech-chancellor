"""Small read-model notes for concrete validation plans and bounded watches."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .protected_roots import check_target


def history_reason(item, observation=None):
    """Explain a historical judgment without rewriting it or authorizing execution."""
    if observation and observation.get('status') == 'SANDBOX_EVALUATED':
        outcome = observation.get('outcome')
        if outcome in {'NO_DELTA','MARGINAL','NEGATIVE'}:
            if observation.get('untested_paths') or (item.get('evidence_digest') and
                    observation.get('opportunity_digest')!=item['evidence_digest']):
                return {'reason':'CORE_PATH_UNTESTED','reconsiderable':True,
                        'basis':'Observed '+outcome+' applies only to '+str(observation.get('tested_path'))+
                                '; untested: '+', '.join(observation.get('untested_paths',[]))+
                                '; a different scoped review is not closed by this receipt'}
            return {'reason':'FAILED_REAL_TRIAL' if outcome == 'NEGATIVE' else 'NO_REAL_DELTA',
                    'reconsiderable':False,'basis':'Observed contained trial: '+outcome}
    delta = item.get('personal_delta', {})
    text = ' '.join(str(delta.get(k,'')) for k in ('baseline','overlap','expected_improvement','uncertainties'))
    text += ' '+str(item.get('trial_plan',''))
    if re.search(r'moved to (the )?main|superseded by|deprecated in favor',str(item.get('source_description','')),re.I):
        return {'reason':'DUPLICATE_SUPERSEDED','reconsiderable':False,'basis':'Explicit upstream migration/deprecation metadata'}
    if observation and observation.get('status') in {'TRIAL_FAILED','RUNTIME_UNAVAILABLE'}:
        return {'reason':'COMPATIBILITY_UNKNOWN','reconsiderable':True,
                'basis':'Runtime/build failure, candidate value UNKNOWN; scoped reassessment required'}
    if re.search(r'增量价值低|关联弱|cleanup gains are marginal',text,re.I):
        return {'reason':'NO_REAL_DELTA','reconsiderable':False,'basis':'Reviewed mechanism/overlap judgment; not a new trial'}
    if re.search(r'no current|no active|没有当前|没有.*任务|当前需求|现用.*UNKNOWN|若.*需求|未来.*需求|真实项目含',text,re.I):
        reason='NO_CURRENT_TASK'
    elif re.search(r'compatib|兼容',text,re.I):
        reason='COMPATIBILITY_UNKNOWN'
    elif re.search(r'unknown|unmeasured|未知|未测|尚未.*实测|未记录',text,re.I):
        reason='LOCAL_BENEFIT_UNKNOWN'
    else:
        reason='NEEDS_REPRESENTATIVE_TRIAL'
    return {'reason':reason,'reconsiderable':bool(delta.get('expected_improvement')),
            'basis':'Unresolved evidence; a fresh scoped review is required, not execution permission'}


def recorded_trial_outcomes(root, connection):
    """Reuse existing recorded outcomes; execution attempts never prove poor value."""
    result={}
    if connection.execute("SELECT 1 FROM sqlite_master WHERE name='implementation_trials'").fetchone():
        for row in connection.execute('SELECT repository_id,receipt_json FROM implementation_trials ORDER BY id'):
            value=json.loads(row[1])
            result[row[0]]={k:value.get(k) for k in ('status','outcome','candidate_execution')}
    notes=load_flow(root)
    for row in connection.execute('SELECT github_repository_id,canonical_owner_repo FROM repositories'):
        trial=notes.get(row[1],{}).get('validation',{})
        if trial.get('status')=='COMPLETED' and trial.get('outcome') in {'MARGINAL','NEGATIVE','NONE'}:
            result[row[0]]={'status':'SANDBOX_EVALUATED','outcome':trial['outcome'],
                            'candidate_execution':True,'receipt':trial.get('receipt')}
    return result


def load_flow(root):
    root = Path(root).absolute()
    path = root / 'state/capability-flow.local.json'
    if check_target(root, path) != path:
        raise ValueError('FLOW_NOTES_LINK_REJECTED')
    if not path.exists():
        return {}
    if path.stat().st_size > 100000:
        raise ValueError('FLOW_NOTES_TOO_LARGE')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('FLOW_NOTES_OBJECT_REQUIRED')
    return value


def watch_view(condition, now=None):
    """No concrete condition means searchable history, not an active watch."""
    if not isinstance(condition, dict):
        return None
    if not all(isinstance(condition.get(k), str) and condition[k].strip()
               for k in ('missing_evidence', 'reassessment_trigger', 'review_after')):
        return None
    try:
        deadline = datetime.fromisoformat(condition['review_after'].replace('Z', '+00:00'))
        if deadline.utcoffset() is None:
            return None
    except ValueError:
        return None
    return {**condition, 'active': (now or datetime.now(timezone.utc)) < deadline,
            'expiry_action': 'ARCHIVE_UNLESS_NEW_EVIDENCE'}


def apply_watch(item, condition):
    watch = watch_view(condition)
    active = bool(watch and watch['active'])
    return {**item, 'watch_condition': watch,
            'human_category': 'WATCHLIST' if active else 'ARCHIVED',
            'human_category_label': '继续观察' if active else '已归档',
            'classification_reason': item.get('classification_reason', '') + ('' if active else '没有明确的后续观察条件，保留为历史参考。'),
            'human_action_required': False,
            'next_step': (watch['reassessment_trigger'] + '；复查期限：' + watch['review_after'])
                         if active else '按具体任务检索历史；没有待执行的观察计划。'}
