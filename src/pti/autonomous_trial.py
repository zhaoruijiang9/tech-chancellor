"""Bounded offline trials; local reviewed plans remain execution authority."""
import json
from pathlib import Path
import re
import subprocess
import time

from .capability_trial import assess_trial, run_trial, record_trial, trial_facts, _opportunity_context
from .common_runtime import prepare_trial_runtime, RuntimeUnavailable
from .execution_adapter import load_execution_plan, plan_digest, evaluate_trial_result
from .models import utc_now
from .trial_control import paused_report, trial_policy
from .opportunity_intelligence import list_opportunities, _digest
from .protected_roots import check_target
from .secure_execution import ExecutionContract, SandboxRejected, _tree_hashes


def automatic_admission(spec, review, facts):
    admission = assess_trial(spec.to_dict(), review, facts,
                            {'backend':True, 'dependency_build':True, 'public_egress':True})
    missing = admission['missing_controls'][:]
    if review.get('automatic_trial') is not True or review.get('input_scope') != 'PUBLIC_SYNTHETIC':
        missing.append('REVIEWED_PUBLIC_AUTOMATIC_PLAN_REQUIRED')
    # Initial route is offline. Build egress is only locked npm acquisition with
    # lifecycle disabled; no runtime HTTP, credentials or paid calls are admitted.
    if (spec.network_policy != 'NONE' or spec.credential_requirements
            or spec.execution_mode != 'ONE_SHOT' or spec.privilege != 'UNPRIVILEGED'
            or spec.host_access not in {'NO_HOST_ACCESS','EXPLICIT_READ_ONLY_INPUT'}
            or spec.data_sensitivity != 'PUBLIC' or spec.lifecycle_policy != 'DISABLED'
            or spec.dependency_mode not in {'NONE','LOCKED'} or spec.build_command):
        missing.append('OFFLINE_PUBLIC_ONE_SHOT_REQUIRED')
    if spec.memory_mb > 512 or spec.cpus > 1 or spec.pids_limit > 64:
        missing.append('LOW_RESOURCE_TRIAL_REQUIRED')
    return {**admission, 'policy':'AUTONOMOUS_OFFLINE_TRIAL_V1',
            'trial_eligible':not missing, 'missing_controls':missing}


def _read(root, path, limit=100_000):
    if check_target(root,path) != path.absolute() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('AUTOMATIC_TRIAL_FILE_PATH_OR_SIZE')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value,dict):
        raise ValueError('AUTOMATIC_TRIAL_OBJECT_REQUIRED')
    return value


def _write(root, path, value):
    from .autonomous_intelligence import _save
    _save(root,path,value)


def _prepared_review(root, op):
    plans = root/'state/secure_execution/plans'
    if check_target(root,plans) != plans:
        raise ValueError('AUTOMATIC_TRIAL_PLAN_DIRECTORY_LINK')
    for path in sorted(plans.glob('repo-*.trial.json')) if plans.exists() else []:
        try:
            match = re.fullmatch(r'repo-(\d+)\.trial\.json',path.name)
            review = _read(root,path)
            if match and (review.get('opportunity_digest') == op['evidence_digest']
                          or review.get('opportunity_id') == op['opportunity_id']):
                return int(match[1]), {**review,'opportunity_digest':op['evidence_digest']}
        except (OSError,ValueError):
            continue
    return None, None


def automatic_trial_progress(root, op):
    """A mutable attempt explains waiting; it never proves value or adoption."""
    root = Path(root).absolute()
    try:
        repository_id, review = _prepared_review(root,op)
        if review is None:
            from .trial_preparation import preparation_progress
            return preparation_progress(root,op)
        plan = load_execution_plan(root,repository_id)
        if (plan is None or plan_digest(plan) != review.get('plan_digest')
                or plan['execution']['source_pin'] != op['source']['revision']):
            return None
        key = _digest([repository_id,review['plan_digest'],review['source_snapshot_digest']])
        path = root/'state/automatic-trials'/(key+'.json')
        return _read(root,path) if path.exists() else None
    except (ValueError,OSError,KeyError,TypeError):
        return None


def _run_auto_trial_one(root, db, now=None, *, activate=True, excluded=(), budget=None):
    """Called under the autonomous-cycle lock. No adoption or usage projection."""
    from .autonomous_intelligence import due
    policy = trial_policy(root)
    if policy["mode"] == "CHECK_ONLY":
        return paused_report(policy)
    root, now = Path(root).absolute(), now or utc_now()
    report = {'status':'IDLE','trials_run':0,'items':[],'skipped':[]}
    # Quiet advice controls notifications, not eligibility: a useful small tool
    # must not need STRONG_POTENTIAL merely to receive a cheap bounded trial.
    opportunities = list_opportunities(root,500,include_no_action=True)['items']
    # Alternate first attempts with retries. A dead download must not consume
    # all preparation slots, and older failed sources must still get a turn.
    retry_first = bool((budget or {}).get("retry_first"))
    def order(op):
        retry = op.get("next_action") in {"RUNTIME_UNAVAILABLE", "PREPARATION_UNAVAILABLE"}
        last = (op.get("automatic_trial") or {}).get("at") if retry else None
        return (retry != retry_first, str(last or "") if retry else "",
                op.get("capability_type") != "ADDITIVE", op["observed_at"])
    opportunities.sort(key=order)
    for op in opportunities:
        if op['opportunity_id'] in excluded:
            continue
        if op['next_action'] not in {'TRIAL_RECOMMENDED','RUNTIME_UNAVAILABLE','PREPARATION_UNAVAILABLE'} or op['risk']['tier'] >= 3:
            continue
        from .capability_flow import history_reason
        record=db.get_repository_by_name(op['source']['name']) if op['source']['type']=='GITHUB' else None
        if record and history_reason({'source_description':record.description})['reason']=='DUPLICATE_SUPERSEDED':
            report['skipped'].append({'opportunity_id':op['opportunity_id'],'reason':'SUPERSEDED_SOURCE'})
            continue
        # Public observations cannot supply executable commands or authorize
        # installation. Only a prepared local plan and its bound review can.
        repository_id, review = _prepared_review(root,op)
        if review is None:
            from .trial_preparation import prepare_opportunity
            preparation=prepare_opportunity(root,db,op,now=now,budget=budget)
            if preparation["status"] == "PAUSED":
                return paused_report(trial_policy(root))
            report['preparation']=preparation
            repository_id, review = _prepared_review(root,op)
            if review is None:
                report['skipped'].append({'opportunity_id':op['opportunity_id'],
                                          'reason':preparation['status'],'detail':preparation.get('reason','')})
                if preparation.get('preparation_invoked') or preparation.get('infrastructure_failure'):
                    report['status']=preparation['status']
                    report['infrastructure_failure']=preparation.get('infrastructure_failure',False)
                    return report
                continue
        try:
            plan = load_execution_plan(root,repository_id)
            if plan is None or plan_digest(plan) != review.get('plan_digest'):
                raise ValueError('REVIEWED_PLAN_CHANGED')
            spec = ExecutionContract.from_dict(plan['execution'])
            context = _opportunity_context(root,db,repository_id,spec,review)
            run_id = review.get('run_id')
            if type(run_id) is not int or run_id < 1:
                raise ValueError('REVIEWED_SOURCE_RUN_REQUIRED')
            source = root/'state/activation_work'/str(run_id)/'source'
            if check_target(root,source) != source or _digest(_tree_hashes(source)) != review.get('source_snapshot_digest'):
                raise ValueError('REVIEWED_SOURCE_CHANGED')
            admission = automatic_admission(spec,review,trial_facts(db,repository_id))
            if not admission['trial_eligible']:
                raise ValueError(';'.join(admission['missing_controls']))
            key = _digest([repository_id,review['plan_digest'],review['source_snapshot_digest']])
            claim = root/'state/automatic-trials'/(key+'.json')
            prior = _read(root,claim) if claim.exists() else {}
            if prior and (prior.get('status') != 'RUNTIME_UNAVAILABLE' or not due(prior.get('at'),1/6,now)):
                report['skipped'].append({'opportunity_id':op['opportunity_id'],
                                          'reason':'ONE_SHOT_ALREADY_CLAIMED','status':prior.get('status')})
                continue
            try:
                from .trial_readiness import ensure_trial_engine
                ensure_trial_engine(root, budget)
                prepare_trial_runtime(root,spec)
            except RuntimeUnavailable as error:
                if str(error) == "CHECK_ONLY":
                    return paused_report(trial_policy(root))
                if str(error) == "ACQUISITION_MODEL_OR_TIME_BUDGET_EXHAUSTED":
                    return {**report, "status": "BUDGET_STOP"}
                _write(root,claim,{'status':'RUNTIME_UNAVAILABLE','at':now,'opportunity_id':op['opportunity_id']})
                report['status']='RUNTIME_UNAVAILABLE'
                report['infrastructure_failure']=True
                report['items'].append({'opportunity_id':op['opportunity_id'],'status':'RUNTIME_UNAVAILABLE',
                                        'candidate_execution':False,'outcome':'UNKNOWN','reason':str(error)[:120]})
                return report
            policy = trial_policy(root)
            if policy["mode"] != "AUTO":
                return paused_report(policy)
            if prior:
                # Only preparation failures may retry. Once candidate execution
                # is claimed, crashes require reconciliation rather than rerun.
                check_target(root,claim).unlink()
            check_target(root,claim)
            claim.parent.mkdir(parents=True,exist_ok=True)
            with claim.open('x',encoding='utf-8') as handle:
                json.dump({'status':'STARTED','at':now,'opportunity_id':op['opportunity_id']},handle)
            receipt_path = claim.with_suffix('.receipt.json')
            report['status']='COMPLETED'
            try:
                _, result = run_trial(root,db,repository_id,None,spec,review,source,plan['evaluation']['input_text'],run_id)
                candidate_execution = result.get('phase') != 'BUILD'
                if not candidate_execution:
                    failed = {'status':'RUNTIME_UNAVAILABLE','at':now,'outcome':'UNKNOWN',
                              'opportunity_id':op['opportunity_id'],'candidate_execution':False,
                              'reason':'DEPENDENCY_PREPARATION_INCOMPLETE'}
                    _write(root,claim,failed)
                    report['status']='RUNTIME_UNAVAILABLE'
                    report['items'].append(failed)
                    return report
                report['trials_run'] = int(candidate_execution)
                outputs = result.get('outputs',{})
                comparison = dict(review['comparison'])
                valid = (not result.get('timed_out') and result.get('exit_code') == 0
                         and result.get('cleanup') == 'CONTAINER_DESTROYED'
                         and result.get('artifact_cleanup') in {'REMOVED','NOT_CREATED'}
                         and result.get('filesystem_input_unchanged') is True)
                if valid:
                    try:
                        result, evaluation = evaluate_trial_result(plan,result)
                        from .trial_semantics import apply_semantic_check
                        evaluation=apply_semantic_check(root,plan,outputs[spec.expected_outputs[0]],evaluation,budget=budget)
                        outcome = {'IMPROVED':'USEFUL_DELTA','MARGINAL':'MARGINAL','NEGATIVE':'NEGATIVE',
                                   'UNKNOWN':'UNKNOWN'}.get(evaluation['outcome'],'NO_DELTA')
                    except SandboxRejected as error:
                        evaluation, outcome = {'outcome':'FAILED','reason':str(error)}, 'NEGATIVE'
                    status = 'SANDBOX_EVALUATED'
                    if evaluation.get('functional',{}).get('status')=='INCOMPLETE':
                        status='TRIAL_FAILED'
                else:
                    evaluation, outcome, status = {'outcome':'INCOMPLETE'}, 'UNKNOWN', 'TRIAL_FAILED'
                if (result.get('cleanup')!='CONTAINER_DESTROYED'
                        or result.get('artifact_cleanup') not in {'REMOVED','NOT_CREATED'}
                        or result.get('filesystem_input_unchanged') is not True):
                    report['infrastructure_failure']=True
                semantic=evaluation.get('semantic',{})
                if semantic.get('reason') in {'ReviewFailure','TimeoutExpired'}:
                    report['infrastructure_failure']=True
                if semantic:
                    comparison['net_value']=semantic.get('reason','')+' '+semantic.get('gain','')+'; '+outcome
                if outcome != 'USEFUL_DELTA':
                    comparison.update(decision='KEEP_CURRENT')
                    if not semantic:
                        comparison['net_value']='No verified net gain; '+outcome
                receipt = {**context,**result,'source_snapshot_digest':review['source_snapshot_digest'],
                           'observed_at':now,'status':status,'outcome':outcome,
                           'candidate_execution':candidate_execution,'outputs':outputs,'evaluation':evaluation,
                           'comparison':comparison,'automatic_trial':True,'admission':admission}
                if review.get('scope'):
                    receipt.update(tested_capability=plan['target_capability'],tested_path=review['scope']['verified_scope'],
                        capability_type=plan['evaluation']['capability_type'],untested_paths=review['scope']['untested_paths'])
                _write(root,receipt_path,receipt)
                saved=record_trial(root,db,repository_id,None,spec.source_pin,receipt_path.relative_to(root))
                receipt['evidence_digest']=saved['evidence_digest']
                activation=None
                prepared=review.get('prepared_by') in {'BOUNDED_DECLARATIVE_PREPARER_V1','BOUNDED_CANDIDATE_CONTRACT_V1'}
                if activate and outcome=='USEFUL_DELTA' and prepared:
                    from .activation_worker import activate_completed_trial
                    try:
                        activation=activate_completed_trial(root,db,repository_id,review,receipt)
                    except (ValueError,OSError,subprocess.TimeoutExpired) as error:
                        activation={'status':'ACTIVATION_PENDING','reason':type(error).__name__}
                _write(root,claim,{'status':'COMPLETED','at':now,'receipt':str(receipt_path.relative_to(root)),
                                  'opportunity_id':op['opportunity_id'],'outcome':outcome,'activation':activation})
                report['items'].append({'opportunity_id':op['opportunity_id'],'status':status,'outcome':outcome,
                                       'receipt':str(receipt_path.relative_to(root)),'activation':activation,
                                       'evidence_digest':saved['evidence_digest'],
                                       **({'_activation':{'repository_id':repository_id,'review':review}}
                                          if not activate and outcome=='USEFUL_DELTA' and prepared else {})})
            except (SandboxRejected,OSError,ValueError,KeyError,subprocess.TimeoutExpired) as error:
                # The executor always tears down. Without a returned execution
                # receipt, value is UNKNOWN; dependency/provider glue is not a
                # negative candidate value judgment. Do not silently rerun.
                preparation_failed = str(error).startswith('BUILD_FAILED:')
                if str(error).startswith('RUNTIME_FAILED:'):
                    report['trials_run'] = 1
                failed = {'status':'RUNTIME_UNAVAILABLE' if preparation_failed else 'EXECUTION_INCOMPLETE',
                          'at':now,'outcome':'UNKNOWN',
                          'opportunity_id':op['opportunity_id'],'reason':type(error).__name__}
                _write(root,claim,failed)
                report['status']=failed['status']
                if not preparation_failed and not str(error).startswith('RUNTIME_FAILED:'):
                    # No executor receipt: containment/transport/cleanup must be
                    # investigated, never recast as a harmless candidate result.
                    report['infrastructure_failure']=True
                report['items'].append(failed)
            return report
        except (OSError,ValueError,KeyError,TypeError) as error:
            report['skipped'].append({'opportunity_id':op['opportunity_id'],'reason':str(error)[:200]})
    return report


def run_auto_trial(root, db, now=None, *, time_budget_seconds=600, max_trials=4, max_preparations=6, model_budget=12):
    """Reuse the one-shot worker sequentially; one failed recipe cannot starve all others."""
    policy = trial_policy(root)
    if policy["mode"] == "CHECK_ONLY":
        return paused_report(policy)
    started=time.monotonic()
    report={'status':'IDLE','trials_run':0,'items':[],'skipped':[]}
    preparations=0
    excluded=set()
    budget={'remaining':max(0,int(model_budget)),'deadline':started+max(1,float(time_budget_seconds))}
    for step in range(max(1,min(int(max_trials)+int(max_preparations),16))):
        if (time.monotonic()-started >= max(1,float(time_budget_seconds))
                or report['trials_run'] >= max(1,min(int(max_trials),8))
                or preparations >= max(1,min(int(max_preparations),8))):
            report['budget_stop']=True
            break
        budget["retry_first"] = bool(step % 2)
        one=_run_auto_trial_one(root,db,now,activate=False,excluded=excluded,budget=budget)
        excluded.update(x['opportunity_id'] for x in [*one['items'],*one['skipped']] if x.get('opportunity_id'))
        report['trials_run'] += one['trials_run']
        report['items'].extend(one['items'])
        report['skipped'].extend(one['skipped'])
        preparation=one.get('preparation')
        if preparation:
            report['preparation']=preparation
            preparations += int(preparation.get('preparation_invoked',False))
        if one['status'] != 'IDLE':
            report['status']=one['status']
        # An infrastructure failure or uncertain claimed execution must not be
        # retried to consume the remaining quota. Its existing receipt is truth.
        if one.get('infrastructure_failure'):
            report['infrastructure_failure']=True
            break
        if one['status']=='BUDGET_STOP':
            report['budget_stop']=True
            break
        if not one['trials_run'] and not (preparation and preparation.get('preparation_invoked')):
            break
    report['model_calls']=max(0,int(model_budget))-budget['remaining']
    if not report.get('infrastructure_failure') and report['trials_run']:
        report['status']='COMPLETED'
    for item in report['items']:
        pending=item.pop('_activation',None)
        if pending:
            from .activation_worker import activate_completed_trial
            try:
                receipt=_read(Path(root).absolute(),Path(root).absolute()/item['receipt'],2_000_000)
                receipt['evidence_digest']=item['evidence_digest']
                item['activation']=activate_completed_trial(root,db,pending['repository_id'],pending['review'],receipt)
            except (ValueError,OSError,subprocess.TimeoutExpired,SandboxRejected) as error:
                item['activation']={'status':'ACTIVATION_PENDING','reason':str(error)[:200]}
            # Keep the one-shot claim in sync with the completed activation;
            # a receipt replay must not reinstall or create usage.
            review=pending['review']
            key=_digest([pending['repository_id'],review['plan_digest'],review['source_snapshot_digest']])
            claim=Path(root).absolute()/'state/automatic-trials'/(key+'.json')
            if claim.exists():
                _write(Path(root).absolute(),claim,{**_read(Path(root).absolute(),claim),'activation':item.get('activation')})
    return report
