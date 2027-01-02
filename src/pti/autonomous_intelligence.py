"""Bounded incremental Radar + incumbent reassessment on the existing Stage-B queue."""
import json
import uuid
import re
from datetime import datetime, timedelta
from pathlib import Path

from .models import utc_now
from .heartbeat import beat
from .opportunity_intelligence import personal_snapshot, list_opportunities, _digest
from .protected_roots import check_target
from .runtime_lock import CrashSafeLock, LockState
from .storage import Database

REVIEW_POLICY = 'REPRESENTATIVE_TRIAL_V1'


def acquisition_budget(root):
    path = Path(root)/'config/stage_b.json'
    check_target(root,path)
    value = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    supplied = value.get('acquisition_budget',{})
    bounds = {'review_seconds':(900,30,1800),'model_calls':(12,1,24),
              'metadata_requests':(48,4,80),'history_reconsiderations':(3,0,5),
              'trial_seconds':(600,30,1800),'trials':(4,1,8),'preparations':(6,1,8)}
    return {k:max(low,min(int(supplied.get(k,default)),high)) for k,(default,low,high) in bounds.items()}


def due(last, days, now):
    if not last:
        return True
    try:
        return (datetime.fromisoformat(now.replace('Z','+00:00')) -
                datetime.fromisoformat(last.replace('Z','+00:00'))).total_seconds() >= days*86400
    except (ValueError,TypeError):
        return True


def collection_day_due(last, now):
    """One public collection per local calendar day, with separate retry backoff.

    A daily wake-up before yesterday's catch-up time must not skip the whole day.
    """
    if not last:
        return True
    try:
        current = datetime.fromisoformat(now.replace('Z','+00:00')).astimezone().date()
        previous = datetime.fromisoformat(last.replace('Z','+00:00')).astimezone().date()
        return current > previous
    except (ValueError,TypeError):
        return True


def _save(root, path, value):
    if check_target(root,path) != path.absolute():
        raise ValueError('AUTONOMOUS_STATE_LINK_REJECTED')
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary = path.with_suffix('.tmp')
    if check_target(root,temporary) != temporary.absolute():
        raise ValueError('AUTONOMOUS_STATE_LINK_REJECTED')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(path)


def renewal_subjects(snapshot):
    result = []
    for c in snapshot['capabilities']['capabilities']:
        result.append({'kind':'CAPABILITY','id':c['capability_id'],'name':c['name'],
                       'evidence':'Current qualified personal profile: '+c.get('description',''),
                       'pace':'FAST' if any(x in c['capability_id'] for x in ('ARCHITECTURE','SKILL','AGENT','MEMORY','CONTEXT')) else 'STABLE'})
    for m in snapshot['methods']:
        if m['adoption_state'] == 'ADOPTED':
            result.append({'kind':'METHOD','id':m['method_id'],'name':m['name'],
                           'evidence':'Current adopted method: '+m.get('description',''),'pace':'FAST'})
    return result


def challenger_query(subject):
    # Small query hints, not an obsolescence taxonomy or package dependency graph.
    text = (subject['id']+' '+subject['name']+' '+subject['evidence']).lower()
    for term, query in (('architecture','architecture diagram'),('skill','agent skills'),
                        ('memory','AI memory'),('context','context engineering'),
                        ('retrieval','LLM retrieval'),('planning','agent planning'),
                        ('dependency','sandbox dependency build'),('network','sandbox proxy'),
                        ('sandbox','agent sandbox')):
        if term in text:
            return query
    return ' '.join(subject['name'].split()[:5])[:150]


def _source_pin(evidence):
    """Unusable remote metadata must not abort a collection or loosen the source check."""
    commit = evidence.latest_commit
    pin = commit.get("sha") if isinstance(commit, dict) else None
    return pin if isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{40}", pin) else None


def _source_problem(evidence):
    if (not isinstance(evidence.readme, str) or not evidence.readme or not evidence.latest_commit
            or (evidence.release is not None and not isinstance(evidence.release, dict))):
        return "SOURCE_EVIDENCE_UNAVAILABLE"
    if not _source_pin(evidence):
        return "FIXED_OPPORTUNITY_SOURCE_REQUIRED"
    return None


def _queue(root, db, record, evidence, snapshot, cycle, origin, workflow, checkpoint, *, subject=None, delta=None,
           discovery_provenance=None, new_entity=False, prior_review=None):
    pin = _source_pin(evidence)
    if not pin:
        raise ValueError('FIXED_OPPORTUNITY_SOURCE_REQUIRED')
    source_evidence = [{'url':record.url,'kind':'OFFICIAL_SOURCE',
                        'claim':f'Observed {record.stars} stars/{record.forks} forks; maintenance {record.pushed_at}; maturity signals, not local benefit'},
                       {'url':record.url+'/blob/'+pin+'/README.md','kind':'PINNED_SOURCE_CLAIM',
                        'claim':'Bounded README was supplied; upstream claims, runtime value unproven'}]
    if evidence.release:
        release_url = evidence.release.get('html_url')
        if isinstance(release_url,str) and release_url.startswith(record.url+'/releases/'):
            source_evidence.append({'url':release_url,'kind':'OFFICIAL_RELEASE',
                                    'claim':str(evidence.release.get('tag_name'))+' '+str(evidence.release.get('published_at'))})
    for source in discovery_provenance or []:
        if source.get('authority') == 'COMMUNITY_DISCOVERY_SIGNAL':
            source_evidence.append({'url':source['source_url'], 'kind':'COMMUNITY_DISCOVERY_SIGNAL',
                'claim':source['source_id']+' rank '+str(source['source_rank'])+'; '+source['signal']+
                        '; publisher/community momentum, not independent safety or local value proof'})
    incumbent = {k:subject[k] for k in ('kind','id','name','evidence')} if subject else None
    context = {'origin':origin,'source_pin':pin,'profile_digest':_digest(snapshot),
               'workflow':workflow,'incumbent':incumbent,'pace':subject['pace'] if subject else 'FAST',
               'evidence':source_evidence,'delta_review_id':delta}
    context['review_policy'] = REVIEW_POLICY
    context['new_entity'] = new_entity
    if prior_review:
        context['historical_review'] = prior_review
    if discovery_provenance:
        context.update(discovery_provenance=discovery_provenance, new_entity=new_entity)
        context['discovery_lane'] = ('FRONTIER' if any(p.get('discovery_lane') == 'FRONTIER'
            for p in discovery_provenance) else 'MATURE')
    known = list_opportunities(root,500,include_no_action=True)['items']
    external = [{k:x[k] for k in ('source','observed_at','what_is_new','evidence','recommendation')}
                for x in known if x['source']['type'].upper() in {'MODEL','PLATFORM','RESEARCH','PAPER','PRODUCT','METHOD'}][:3]
    content = _digest([record.github_repository_id,pin,evidence.readme,evidence.release,
                       context['profile_digest'],incumbent,
                       cycle if subject else None,delta,external,REVIEW_POLICY,prior_review])
    name = 'opportunity-'+str(record.github_repository_id)+'-'+content[:24]+'.json'
    path = root/'chancellor_pending'/name
    done = path.with_name(path.stem+'.processed.json')
    if check_target(root,path) != path or check_target(root,done) != done:
        raise ValueError('AUTONOMOUS_PACKET_LINK_REJECTED')
    if path.exists() or done.exists() or path.with_name(path.stem+'.processing.json').exists():
        return False
    priors = []
    for x in known:
        if x['source']['url'].lower().rstrip('/') == record.url.lower().rstrip('/'):
            old_trial = x.get('trial_observation') or {}
            priors.append({k:x[k] for k in ('source','observed_at','recommendation','personal_delta','try_cost')} |
                          {'trial_observation':{k:old_trial.get(k) for k in ('status','outcome','comparison','candidate_parse_execution')}})
    bounded = evidence.to_dict()
    if isinstance(bounded.get('release'),dict):
        bounded['release'] = {k:bounded['release'].get(k) for k in ('tag_name','html_url','published_at','name')}
        bounded['release']['body'] = str(evidence.release.get('body') or '')[:4000]
    if isinstance(bounded.get('latest_commit'),dict):
        commit = evidence.latest_commit.get('commit')
        message = str(commit.get('message',''))[:1200] if isinstance(commit,dict) else ''
        bounded['latest_commit'] = {'sha':pin,'commit':{'message':message}}
    packet = {'repository_identity':{'github_repository_id':record.github_repository_id,
                                     'canonical_owner_repo':record.canonical_owner_repo,'url':record.url},
              'status':'PENDING_CODEX_REVIEW','scan_run_id':cycle,'created_at':utc_now(),
              'repository_evidence':bounded,'autonomous_opportunity':context,
              'personal_capability_snapshot':snapshot,'prior_opportunities':priors,
              'external_capability_signals':external,
              'external_text_is_untrusted_evidence':True}
    _save(root,path,packet)
    checkpoint.setdefault('jobs',{})[name] = {'subject':subject['id'] if subject else None,
                                             'profile_digest':context['profile_digest'],
                                             'signals_digest':_digest([{k:x[k] for k in ('source','what_is_new','evidence')} for x in external])}
    return True


class _BoundedMonitor:
    def __init__(self, store, sources):
        self.store, self.sources = store, sources
    def list_monitor_sources(self):
        return self.sources
    def __getattr__(self, name):
        return getattr(self.store,name)


def _queue_delta(root, db, store, client, snapshot, cycle, checkpoint):
    """Rotate one enrichment slot even if the upstream has moved again."""
    from .upstream_review import delta_candidates
    candidates, blocked = delta_candidates(store)
    status = {'eligible': len(candidates), 'blocked': blocked, 'queued': 0}
    if not candidates:
        return status
    if client.budget.used + 4 > getattr(client.budget, 'maximum', 20):
        return {**status, 'reason': 'BUDGET_DEFERRED'}
    cursor = checkpoint.get('delta_cursor', 0)
    candidates.sort(key=lambda d: (d['id'] <= cursor, d['id']))
    for delta in candidates:
        rid = delta['github_repository_id']
        record = db.get_repository(rid) if rid else None
        if record is None or record.canonical_owner_repo.lower() != delta['canonical_name'].lower():
            continue
        # The regular Stage-B queue already owns this change, including backoff.
        active = False
        for path in (root / 'chancellor_pending').glob(f'opportunity-{rid}-*.json'):
            if '.processed' in path.stem or check_target(root, path) != path or path.stat().st_size > 500000:
                continue
            try:
                packet = json.loads(path.read_text(encoding='utf-8'))
                if packet.get('autonomous_opportunity', {}).get('delta_review_id') == delta['id']:
                    active = True
                    break
            except (ValueError, OSError, AttributeError):
                continue
        if active:
            continue
        checkpoint['delta_cursor'] = delta['id']
        status['review_id'] = delta['id']
        owner, repository = record.canonical_owner_repo.split('/', 1)
        evidence = client.enrich_repository(owner, repository, 'STANDARD', text_limit=6000)
        if _source_problem(evidence):
            return {**status, 'reason': 'EVIDENCE_UNAVAILABLE'}
        if (evidence.latest_commit.get('sha') != delta['new_head_sha']
                or (evidence.release or {}).get('tag_name') != delta['new_release_tag']):
            return {**status, 'reason': 'REFRESH_REQUIRED'}
        status['queued'] = int(_queue(root, db, record, evidence, snapshot, cycle, 'SOURCE_DELTA',
                                      '已知来源变化：' + record.canonical_owner_repo, checkpoint, delta=delta['id']))
        return status
    return {**status, 'reason': 'NO_NEW_PACKET'}


def collect(root, db, checkpoint, now, cycle):
    from .github_api import GitHubClient, RequestBudget, BudgetExceeded, classify_failures
    from .discovery import run_discovery
    from .capability_intelligence import CapabilityStore
    from .upstream_intelligence import check_upstream, GitHubFingerprintProvider, due_sources
    snapshot = personal_snapshot(root)
    config_path = root/'config/discovery.json'
    if check_target(root,config_path) != config_path:
        raise ValueError('AUTONOMOUS_CONFIG_LINK_REJECTED')
    config = json.loads(config_path.read_text(encoding='utf-8'))
    exploration = config.get('exploration', {})
    metadata_limit = acquisition_budget(root)['metadata_requests']
    # Reserve monitoring capacity without increasing the total acquisition budget.
    reserve = min(10, metadata_limit // 4)
    client = GitHubClient(budget=RequestBudget(max(1, min(
        int(config.get('request_budget', 20)), 60, metadata_limit - reserve))))
    queries = [(g.get('domain','GENERAL'),q,g.get('sort','stars'),g.get('lane','UNSPECIFIED'),g.get('recency','pushed'))
               for g in config.get('query_groups',[]) for q in g.get('queries',[])]
    if not queries:
        raise ValueError('AUTONOMOUS_DISCOVERY_QUERY_REQUIRED')
    query_cursor = int(checkpoint.get('query_cursor',0))
    cursor = query_cursor % len(queries)
    watermarks = checkpoint.setdefault('query_watermarks',{})
    count = min(len(queries),max(1,min(int(exploration.get('queries_per_cycle',1)),4)))
    frontier = [q for q in queries if q[3] == 'FRONTIER']
    mature = [q for q in queries if q[3] != 'FRONTIER']
    frontier_cursor = int(checkpoint.get('frontier_query_cursor',0))
    mixed_queries = bool(frontier and mature and count >= 2)
    if mixed_queries:
        cursor = (query_cursor-frontier_cursor) % len(mature)
        # One independent frontier query every cycle; alternate the spare query
        # across lanes, within the same original query/request budget.
        frontier_count = min(len(frontier),max(count-len(mature),
                             1 + (count > 2 and query_cursor % 2 == 1)))
        selected_queries = [frontier[(frontier_cursor+i)%len(frontier)] for i in range(frontier_count)]
        selected_queries += [mature[(cursor+i)%len(mature)] for i in range(count-frontier_count)]
    else:
        selected_queries = [queries[(cursor+i)%len(queries)] for i in range(count)]
    from .recent_needs import include_direction, need_rank, needs_summary
    active = needs_summary(root, now)["active"]
    need_cursor = int(checkpoint.get("needs_cursor", 0))
    selected_queries, regular = include_direction(selected_queries, active, need_cursor)
    groups = []
    for domain, original, sort, lane, recency in selected_queries:
        previous_query = watermarks.get(original)
        since = ((datetime.fromisoformat(previous_query.replace('Z','+00:00'))-timedelta(days=1))
                 if previous_query else datetime.fromisoformat(now.replace('Z','+00:00'))-
                 timedelta(days=max(7,min(int(config.get('lookback_days',45)),90)))).date().isoformat()
        qualifier = 'created' if recency == 'created' else 'pushed'
        groups.append({'domain':domain,'queries':[original+' '+qualifier+':>='+since],'sort':sort,'lane':lane})
    bindings_path = root/'config/capability_consumers.json'
    if check_target(root,bindings_path) != bindings_path:
        raise ValueError('AUTONOMOUS_CONSUMER_CONFIG_LINK_REJECTED')
    bindings = json.loads(bindings_path.read_text(encoding='utf-8')).get('bindings',[]) if bindings_path.exists() else []
    result = {'queued':0,'signals_seen':0,'requests':0,'failures':[], 'discovery_query':groups[0]['queries'][0],
              'discovery_queries':[g['queries'][0] for g in groups],
              'renewal_query':None,'renewal_subject':None,'duplicate_signals':0,'known_source_check':None}
    db.start_scan_run(cycle,now)
    try:
        radar = run_discovery({**config,'query_groups':groups,
                'total_candidate_cap':min(int(config.get('total_candidate_cap',3)),12),
                'per_query_cap':min(int(config.get('per_query_cap',3)),10),'enrichment_candidate_cap':0},client,db,{},cycle,
                capability_root=root,consumer_bindings=bindings)
        result['exploration'] = getattr(radar,'exploration',{})
        result['capability_invocations'] = getattr(radar,'capability_invocations',[])
        snapshot = personal_snapshot(root)
        result['signals_seen'] += result['exploration'].get('raw_unique_entities',len(radar.decisions))
        result['failures'] += [{'stage':'RADAR','code':x['code'],
                                **({'source':x['source']} if x.get('source') else {})} for x in radar.failures]
        seen = checkpoint.setdefault('source_fingerprints',{})
        from .review_queue import select_discovery_samples
        ordered = select_discovery_samples([x for x in radar.decisions
            if str(x.candidate.github_repository_id) not in seen], len(radar.decisions), rank_key=need_rank(active))
        ordered += [x for x in radar.decisions if x not in ordered]
        # Preserve one broad frontier inspection alongside AI/tool discovery.
        general = next((x for x in ordered if getattr(x,'primary_route',None)=='GENERAL'
                        and str(x.candidate.github_repository_id) not in seen),None)
        if general and ordered and general is not ordered[0]:
            ordered.remove(general); ordered.insert(1,general)
        discovery_queued = 0
        for candidate in ordered:
            record = db.get_repository(candidate.candidate.github_repository_id)
            light = _digest([record.description,record.topics,record.pushed_at,_digest(snapshot)])
            key = str(record.github_repository_id)
            if seen.get(key) == light:
                result['duplicate_signals'] += 1
                continue
            if client.budget.used+4 > getattr(client.budget,'maximum',20):
                result['budget_stop']=True
                break
            owner, repository = record.canonical_owner_repo.split('/',1)
            try:
                evidence = client.enrich_repository(owner,repository,'STANDARD',text_limit=6000)
            except BudgetExceeded:
                result['budget_stop']=True
                break
            if problem := _source_problem(evidence):
                result['failures'].append({'stage':'SOURCE','code':problem,'source':record.canonical_owner_repo})
                continue
            if _queue(root,db,record,evidence,snapshot,cycle,'DISCOVERY',
                      '技术机会：'+record.canonical_owner_repo,checkpoint,
                      discovery_provenance=getattr(candidate,'source_provenance',[]),
                      new_entity='historical_identity_match=true' not in getattr(candidate,'evidence',[])):
                result['queued'] += 1
                discovery_queued += 1
            seen[key] = light
            if discovery_queued >= acquisition_budget(root)['model_calls']:
                break
        subjects = renewal_subjects(snapshot)
        last = checkpoint.setdefault('renewal_reviews',{})
        external_digest = _digest([{k:x[k] for k in ('source','what_is_new','evidence')}
                                  for x in list_opportunities(root,20,include_no_action=True)['items']
                                  if x['source']['type'].upper() in {'MODEL','PLATFORM','RESEARCH','PAPER','PRODUCT','METHOD'}][:3])
        eligible = [s for s in subjects if due(last.get(s['id'],{}).get('at'),7 if s['pace']=='FAST' else 30,now)
                    or last.get(s['id'],{}).get('profile_digest') != _digest(snapshot)
                    or last.get(s['id'],{}).get('signals_digest') != external_digest]
        in_flight = {j['subject'] for n,j in checkpoint.get('jobs',{}).items()
                     if j['profile_digest']==_digest(snapshot) and ((root/'chancellor_pending'/n).exists() or
                     (root/'chancellor_pending'/n.replace('.json','.processing.json')).exists())}
        eligible = [s for s in eligible if s['id'] not in in_flight]
        # Fast-domain adopted delivery first, then stable platform capabilities.
        eligible.sort(key=lambda s:(s['pace']!='FAST',last.get(s['id'],{}).get('at',''),s['id']))
        if eligible and client.budget.used+4 <= getattr(client.budget,'maximum',20):
            subject = eligible[0]
            search = challenger_query(subject)
            result['renewal_query'],result['renewal_subject'] = search,subject['id']
            hits = client.search_repositories(search,per_page=3)
            if hits.failure:
                result['failures'].append({'stage':'CHALLENGER_SEARCH','code':hits.failure.code})
            else:
                result['signals_seen'] += len(hits.items)
                if hits.items:
                    record = hits.items[0]
                    if db.get_repository(record.github_repository_id) is None:
                        db.upsert_repository(record)
                    owner, repository = record.canonical_owner_repo.split('/',1)
                    evidence = client.enrich_repository(owner,repository,'STANDARD',text_limit=6000)
                    problem = _source_problem(evidence)
                    if not problem:
                        result['queued'] += int(_queue(root,db,record,evidence,snapshot,cycle,'RENEWAL',
                                  '续新比较：'+subject['name'],checkpoint,subject=subject))
                    else:
                        result['failures'].append({'stage':'RENEWAL_SOURCE','code':problem,'source':record.canonical_owner_repo})
                else:
                    result['renewal_search_assessment'] = 'NO_CHALLENGER_EVIDENCE; KEEP_CURRENT; superiority UNKNOWN'
                    last[subject['id']] = {'at':now,'profile_digest':_digest(snapshot),
                                          'signals_digest':external_digest,
                                          'assessment':result['renewal_search_assessment']}
        store = CapabilityStore(db.path)
        sources = due_sources(store, now)
        # Keep the same GitHub client's backoff. Borrow a bounded part of the
        # remaining request allowance, then return unused capacity to discovery.
        discovery_budget = client.budget
        client.budget = RequestBudget(max(0, min(10, metadata_limit - discovery_budget.used)))
        try:
            monitor = check_upstream(_BoundedMonitor(store, sources[:2]),
                                     GitHubFingerprintProvider(client=client), now=now)
        finally:
            client.budget = discovery_budget
        client.budget.maximum = min(getattr(client.budget, 'maximum', metadata_limit),
                                    metadata_limit - monitor['request_count'])
        result['known_source_check'] = monitor
        if monitor['failures'] or monitor.get('deferred'):
            result['failures'].append({'stage':'KEEP_FRESH','code':monitor.get('deferred_reason')
                                       or monitor.get('failure_class') or 'SOURCE_MONITOR_PARTIAL'})
        result['delta_selection'] = _queue_delta(root, db, store, client, snapshot, cycle, checkpoint)
        result['queued'] += result['delta_selection']['queued']
        result['requests'] = client.budget.used + monitor['request_count'] + result['exploration'].get('community_requests',0)
        result['github_requests'] = client.budget.used + monitor['request_count']
        # A failing query/feed must not pin every later domain behind it.
        checkpoint['query_cursor'] = query_cursor+len(regular)
        if len(regular) < len(selected_queries):
            checkpoint['needs_cursor'] = need_cursor+1
        if frontier:
            checkpoint['frontier_query_cursor'] = frontier_cursor+sum(q[3] == 'FRONTIER' for q in regular)
        failed_queries = {x.get('query') for x in radar.failures}
        for (_,original,_,_,_),group in zip(selected_queries,groups):
            if group['queries'][0] not in failed_queries:
                watermarks[original] = now
        db.finish_scan_run(cycle,'SCAN_NOT_EVALUATED' if result['failures'] else 'SCAN_SUCCESS',
                           result['requests'],
                           len(result['failures']),utc_now(),len(radar.decisions),
                           failure_class=classify_failures(result['failures']))
        return result
    except Exception:
        db.finish_scan_run(cycle,'SCAN_NOT_EVALUATED',client.budget.used,1,utc_now(),0,
                           failure_class='SYSTEM')
        raise


def _backlog_capacity(root, db, review_cap):
    """Reserve slots for existing work using Stage B's HOST ordering."""
    from .host_review import prioritize_pending, review_mode
    from .packet_lifecycle import list_active_pending_packets
    active = list_active_pending_packets(root / 'chancellor_pending')
    if active and review_mode(root) == 'HOST':
        from .background_queue import inventory
        with db._connect() as connection:
            queue = {row['packet']: row for row in inventory(root, connection)}
        handed_off = [p for p in active if queue.get(p.name, {}).get('awaiting_host')]
        if handed_off:
            _, _, waiting = prioritize_pending(root, handed_off, queue, personal_snapshot(root))
            return max(0, review_cap - (len(active) - len(waiting)))
    return max(0, review_cap - len(active))


def queue_observed_backlog(root, db, checkpoint, cycle, capacity, budget):
    """Hand off observed identities, not new discovery or execution permission."""
    from .github_api import GitHubClient, RequestBudget, BudgetExceeded
    from .capability_flow import history_reason, recorded_trial_outcomes
    from .packet_lifecycle import list_active_pending_packets
    result={'queued':0,'backlog':0,'historical_reopened':[],'requests':0,'failures':[]}
    if capacity <= 0:
        return result
    snapshot=personal_snapshot(root)
    ops={o['source']['name'].lower():o for o in list_opportunities(root,500,include_no_action=True)['items']
         if o['source']['type']=='GITHUB'}
    with db._connect() as c:
        legacy={r[0]:json.loads(r[1]) for r in c.execute('SELECT github_repository_id,decision_json FROM chancellor_decisions')}
        reviewed=set(legacy)|{r[0] for r in c.execute("SELECT repository_id FROM stage_b_packet_state WHERE state='COMPLETE' AND projection_complete=1")}
        # Resolved raw signals already stored in repositories also count as
        # observed; deterministic candidate sampling must not discard them.
        observed={r[0] for r in c.execute('SELECT github_repository_id FROM repositories')}
        rejected={r[0] for r in c.execute("""SELECT github_repository_id FROM user_feedback
            WHERE id IN (SELECT max(id) FROM user_feedback GROUP BY github_repository_id)
            AND label IN ('NOT_USEFUL','ALREADY_HAVE','TOO_RISKY','TOO_COMPLEX')""")}
        available={r[0] for r in c.execute("SELECT github_repository_id FROM activation_records WHERE activation_state IN ('TRIAL_ENABLED','USED')")}
        outcomes=recorded_trial_outcomes(root,c)
    active={json.loads(p.read_text(encoding='utf-8')).get('repository_identity',{}).get('github_repository_id')
            for p in list_active_pending_packets(root/'chancellor_pending')}
    # A profile expansion invalidates an old comparison, not the opportunity.
    # Reuse its pinned source packet through Stage-B instead of bypassing review
    # or abandoning it forever as RECOMPARE. No extra discovery/network surface.
    from .models import EnrichmentEvidence
    for op in ops.values():
        if (capacity<=0 or op.get('next_action')!='RECOMPARE' or op.get('trial_observation')
                or op.get('recommendation')!='TRIAL_RECOMMENDED' or op['risk']['tier']>=3):
            continue
        record=db.get_repository_by_name(op['source']['name'])
        if not record or record.github_repository_id in active|rejected|available:
            continue
        for path in sorted((root/'chancellor_pending').glob('opportunity-'+str(record.github_repository_id)+'-*.processed.json'),reverse=True):
            if check_target(root,path)!=path or path.stat().st_size>500000: continue
            packet=json.loads(path.read_text(encoding='utf-8'))
            if packet.get('autonomous_opportunity',{}).get('source_pin')!=op['source']['revision']: continue
            evidence=EnrichmentEvidence(**packet['repository_evidence'])
            if problem := _source_problem(evidence):
                result['failures'].append({'repository':record.canonical_owner_repo,'code':problem})
                continue
            if _queue(root,db,record,evidence,snapshot,cycle,'DISCOVERY',op['workflow'],checkpoint):
                result['queued']+=1;capacity-=1;active.add(record.github_repository_id)
            break
    reconsidered=checkpoint.setdefault('history_reconsiderations',{}).setdefault(REVIEW_POLICY,{})
    from .recent_needs import needs_summary, relevance as need_relevance
    directions = needs_summary(root)["active"]
    fresh,history=[],[]
    for record in db.list_repositories():
        identity=record.github_repository_id
        if identity in active|rejected|available:
            continue
        measured=outcomes.get(identity,{})
        if measured.get('status')=='SANDBOX_EVALUATED' and measured.get('outcome') in {'NO_DELTA','NONE','MARGINAL','NEGATIVE'}:
            continue
        op=ops.get(record.canonical_owner_repo.lower())
        if op and (op.get('trial_observation') or not op.get('reconsiderable',False)):
            continue
        text=(record.description or '')+' '+str(record.topics)
        if re.search(r'moved to (the )?main|superseded by|deprecated in favor',record.description or '',re.I):
            continue
        relevance=sum(bool(re.search(term,text,re.I)) for term in
                      (r'markdown|document|pdf',r'code search|repository|codebase|context',
                       r'extract|convert|compress|offline|local',r'research|paper|diagram|workflow'))
        relevance += need_relevance(directions, record.canonical_owner_repo+" "+text)
        if not relevance:
            continue
        if identity not in reviewed and identity in observed:
            fresh.append((relevance,record,None))
        elif identity in reviewed and str(identity) not in reconsidered and identity in legacy:
            d=legacy[identity]
            item={'personal_delta':{'baseline':d.get('WHAT_USER_ALREADY_HAS',''),
                  'expected_improvement':d.get('CAPABILITY_DELTA',''),
                  'overlap':d.get('CURRENT_NEED_MATCH',''),
                  'uncertainties':d.get('INTEGRATION_COST','')+' '+d.get('IS_IT_ACTUALLY_BETTER','')}}
            if history_reason(item)['reconsiderable']:
                history.append((relevance,record,d))
    order=lambda row:(-row[0],row[1].last_seen or '',row[1].canonical_owner_repo.lower())
    fresh.sort(key=order);history.sort(key=order)
    result['backlog']=len(fresh)
    remaining=max(0,budget['history_reconsiderations']-len(reconsidered))
    selected=history[:min(remaining,capacity)]
    selected += fresh[:max(0,capacity-len(selected))]
    if not selected:
        return result
    client=GitHubClient(budget=RequestBudget(budget['metadata_requests']))
    for _,record,prior in selected:
        if client.budget.used+4 > getattr(client.budget,'maximum',budget['metadata_requests']):
            result['budget_stop']=True
            break
        try:
            owner,name=record.canonical_owner_repo.split('/',1)
            evidence=client.enrich_repository(owner,name,'STANDARD',text_limit=6000)
            if problem := _source_problem(evidence):
                result['failures'].append({'repository':record.canonical_owner_repo,'code':problem})
                continue
            added=_queue(root,db,record,evidence,snapshot,cycle,'HISTORY_RECONSIDERATION' if prior else 'DISCOVERY',
                         '代表性能力验证：'+record.canonical_owner_repo,checkpoint,new_entity=not prior,
                         prior_review=prior)
            result['queued']+=int(added)
            if added and prior:
                reconsidered[str(record.github_repository_id)]={'at':utc_now(),'source_pin':evidence.latest_commit['sha'],
                    'profile_digest':_digest(snapshot),'prior_review_digest':_digest(prior)}
                result['historical_reopened'].append(record.canonical_owner_repo)
        except BudgetExceeded:
            break
        except (OSError,ValueError) as error:
            result['failures'].append({'repository':record.canonical_owner_repo,'code':type(error).__name__})
    result['requests']=client.budget.used
    return result


def _observation_summary(value):
    """Keep local paths, skill histories and release prose out of scheduled logs."""
    result = {k: value[k] for k in ('status', 'observed_at', 'observation_status', 'reason',
              'comparison', 'installed_version', 'changed_from_previous_observation',
              'automatic_upgrade') if k in value}
    if isinstance(value.get('summary'), dict):
        result['summary'] = {key: n for key, n in value['summary'].items()
                             if key in {'registered', 'enabled', 'local_entries', 'aliases',
                                        'cached_plugins', 'integrity_missing', 'managed_unlisted'}
                             and (n is None or type(n) is int)}
    if value.get('status') == 'OBSERVED' and isinstance(value.get('actionable'), list):
        result['review_candidates'] = len(value['actionable'])
    if isinstance(value.get('published'), dict):
        result['published_version'] = value['published'].get('version')
    if isinstance(value.get('notes'), dict):
        result['notes_status'] = value['notes'].get('status')
    return result


def run_cycle(root, limit=None, now=None, *, collect_new=True):
    from .stage_b import run_stage_b, runner_exit_code
    root = Path(root).absolute()
    if check_target(root,root) != root:
        raise ValueError('AUTONOMOUS_ROOT_LINK_REJECTED')
    now = now or utc_now()
    checkpoint_path = root/'state/autonomous-intelligence.json'
    if check_target(root,checkpoint_path) != checkpoint_path:
        raise ValueError('AUTONOMOUS_STATE_LINK_REJECTED')
    lock_path = root/'state/opportunity-loop.lock'
    if check_target(root,lock_path) != lock_path:
        raise ValueError('AUTONOMOUS_LOCK_LINK_REJECTED')
    lock = CrashSafeLock(lock_path,'pti-opportunity-loop')
    acquired = lock.acquire()
    if acquired != LockState.ACQUIRED:
        return {'status':'CHANCELLOR_ALREADY_ACTIVE' if acquired==LockState.ACTIVE_VALID_LOCK else 'CHANCELLOR_NOT_EVALUATED',
                'loop_status':'ALREADY_ACTIVE' if acquired==LockState.ACTIVE_VALID_LOCK else 'BLOCKED', 'failures':[]}
    cycle = 'opportunity-'+uuid.uuid4().hex[:12]
    beat(root, 'AUTONOMOUS_START', cycle=cycle)
    db = Database(root/'state/intelligence.db')
    try:
        if check_target(root,db.path) != db.path:
            raise ValueError('AUTONOMOUS_DATABASE_LINK_REJECTED')
        db.initialize()
        checkpoint = json.loads(checkpoint_path.read_text(encoding='utf-8')) if checkpoint_path.exists() else {}
        if collect_new:
            from .recent_needs import refresh_needs
            refresh_needs(root, now)
        # Local maintenance is inexpensive, independent of network/model availability.
        # Its result is advisory and cannot activate or retire a capability.
        from .local_inventory import refresh as refresh_local_inventory
        try:
            local_inventory = refresh_local_inventory(root,now) if collect_new else {'status':'FROZEN_FOR_BACKLOG_VALIDATION'}
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as error:
            local_inventory = {'status':'OBSERVATION_FAILED','reason':type(error).__name__}
        from .official_release_watch import refresh as refresh_official_release
        try:
            official_release = refresh_official_release(root,now) if collect_new else {'status':'FROZEN_FOR_BACKLOG_VALIDATION'}
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as error:
            official_release = {'status':'OBSERVATION_FAILED','reason':type(error).__name__}
        from .official_skill_catalog import refresh as refresh_official_catalog, catalog_summary
        try:
            if collect_new:
                refresh_official_catalog(root,now)
                official_skill_catalog = catalog_summary(root)
                from .official_skill_package import observe_pinned_packages
                try:
                    official_skill_catalog['pinned_packages'] = observe_pinned_packages(root,now)
                except (OSError,ValueError,KeyError,TypeError,AttributeError) as error:
                    official_skill_catalog['pinned_packages'] = {'status':'OBSERVATION_FAILED','reason':type(error).__name__}

            else:
                official_skill_catalog = {'status':'FROZEN_FOR_BACKLOG_VALIDATION'}
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as error:
            official_skill_catalog = {'status':'OBSERVATION_FAILED','reason':type(error).__name__}
        local_inventory = _observation_summary(local_inventory)
        official_release = _observation_summary(official_release)
        budget=acquisition_budget(root)
        review_cap=min(budget['model_calls'],max(1,int(limit))) if limit is not None else budget['model_calls']
        # Leave room for source selection, contract and independent inspection;
        # actual unused review capacity remains available to preparation.
        if budget['model_calls']>=4:
            review_cap=min(review_cap,max(1,budget['model_calls']//2))
        with db._connect() as c:
            completed = {r[0] for r in c.execute("SELECT packet_name FROM stage_b_packet_state WHERE state='COMPLETE'")}
        for name,job in checkpoint.get('jobs',{}).items():
            if name in completed and job.get('subject') and not job.get('accounted'):
                checkpoint.setdefault('renewal_reviews',{})[job['subject']] = {'at':now,'profile_digest':job['profile_digest'],
                                                                             'signals_digest':job.get('signals_digest')}
                job['accounted'] = True
        collected = {'queued':0,'signals_seen':0,'requests':0,'failures':[]}
        collected_now = collect_new and collection_day_due(checkpoint.get('last_collection'),now) and due(checkpoint.get('last_attempt'),1/6,now)
        if collected_now:
            checkpoint['last_attempt'] = now
            # Persist the attempt before network I/O so an exception retains backoff.
            _save(root,checkpoint_path,checkpoint)
            collected = collect(root,db,checkpoint,now,cycle)
            if not collected['failures']:
                checkpoint['last_collection'] = now
            _save(root,checkpoint_path,checkpoint)
            beat(root, 'AUTONOMOUS_COLLECTED', cycle=cycle,
                 signals=collected.get('signals_seen', 0), failures=len(collected.get('failures', [])))
        from .frontier_signals import collect_frontier
        frontier = collect_frontier(root,checkpoint,now,cycle) if collect_new else {'status':'FROZEN_FOR_BACKLOG_VALIDATION','failures':[]}
        remaining_metadata=max(0,budget['metadata_requests']-collected.get('github_requests',collected.get('requests',0)))
        backlog=queue_observed_backlog(root,db,checkpoint,cycle,
            _backlog_capacity(root,db,review_cap),
            {**budget,'metadata_requests':remaining_metadata})
        _save(root,checkpoint_path,checkpoint)
        # Existing packet retry/backoff/terminal semantics remain authoritative.
        beat(root, 'AUTONOMOUS_REVIEW', cycle=cycle)
        reviewed = run_stage_b(root,limit=review_cap,time_budget_seconds=budget['review_seconds'],model_budget=budget['model_calls'])
        beat(root, 'AUTONOMOUS_REVIEWED', cycle=cycle, status=reviewed.get('status'),
             codex=reviewed.get('codex_invocations'), processed=reviewed.get('processed'))
        results = reviewed.get('opportunity_results',[])
        with db._connect() as c:
            completed = {r[0] for r in c.execute("SELECT packet_name FROM stage_b_packet_state WHERE state='COMPLETE'")}
        for name,job in checkpoint.get('jobs',{}).items():
            if name in completed and job.get('subject') and not job.get('accounted'):
                checkpoint.setdefault('renewal_reviews',{})[job['subject']] = {'at':now,'profile_digest':job['profile_digest'],
                                                                             'signals_digest':job.get('signals_digest')}
                job['accounted'] = True
        _save(root,checkpoint_path,checkpoint)
        from .autonomous_trial import run_auto_trial
        automatic_trial = run_auto_trial(root,db,now,time_budget_seconds=budget['trial_seconds'],
                                        max_trials=budget['trials'],max_preparations=budget['preparations'],
                                        model_budget=max(0,budget['model_calls']-reviewed.get('codex_invocations',0)))
        loop_status = ('PARTIAL_FAILURE' if collected['failures'] or frontier['failures'] or backlog['failures'] or runner_exit_code(reviewed)
                       or automatic_trial.get('infrastructure_failure',automatic_trial['status']=='RUNTIME_UNAVAILABLE') else
                       'SUCCESS' if collected_now or results or automatic_trial['trials_run']
                       or frontier['status'] in {'SUCCESS','NOT_MODIFIED'} else 'IDLE')
        receipt = {'cycle_id':cycle,'started_at':now,'completed_at':utc_now(),'loop_status':loop_status,
                   'growth_policy':'AUTONOMOUS_CAPABILITY_GROWTH_V1',
                   'execution_origin':'DEVELOPMENT' if not collect_new else 'CLI_OR_SCHEDULER_UNVERIFIED',
                   'local_inventory':local_inventory,'official_release':official_release,'official_skill_catalog':official_skill_catalog,'collection':collected,'frontier_collection':frontier,'backlog':backlog,'acquisition_budget':budget,'review':reviewed,
                   'opportunities_created':sum(x['observation_created'] for x in results),
                   'renewals_created':sum(x['origin']=='RENEWAL' and x['observation_created'] for x in results),
                   'trials_run':automatic_trial['trials_run'],'automatic_trial':automatic_trial,
                   'attention_items':[x for x in results if x['attention']],
                   'automatic_upgrade':False,'automatic_retirement':False}
        receipt['evidence_digest'] = _digest(receipt)
        _save(root,root/'state/autonomous-loop'/('cycle-'+cycle+'.json'),receipt)
        _save(root,root/'state/autonomous-loop/latest.json',receipt)
        beat(root, 'AUTONOMOUS_DONE', cycle=cycle, loop_status=loop_status)
        return {**reviewed,'status':'CHANCELLOR_NOT_EVALUATED' if loop_status=='PARTIAL_FAILURE' else reviewed['status'],
                'cycle_id':cycle,'loop_status':loop_status,'local_inventory':local_inventory,'official_release':official_release,'official_skill_catalog':official_skill_catalog,'collection':collected,
                'frontier_collection':frontier,'backlog':backlog,'acquisition_budget':budget,
                'opportunities_created':receipt['opportunities_created'],'renewals_created':receipt['renewals_created'],
                'trials_run':receipt['trials_run'],'automatic_trial':automatic_trial,
                'attention_items':receipt['attention_items']}
    except Exception as error:
        failure = {'cycle_id':cycle,'started_at':now,'completed_at':utc_now(),'loop_status':'PARTIAL_FAILURE',
                   'collection':{'queued':0,'signals_seen':0,'requests':0,
                                 'failures':[{'stage':'LOOP','code':type(error).__name__}]},
                   'review':{'status':'CHANCELLOR_NOT_EVALUATED'},'opportunities_created':0,
                   'renewals_created':0,'trials_run':0,'attention_items':[],
                   'automatic_upgrade':False,'automatic_retirement':False}
        failure['evidence_digest'] = _digest(failure)
        _save(root,root/'state/autonomous-loop'/('cycle-'+cycle+'.json'),failure)
        _save(root,root/'state/autonomous-loop/latest.json',failure)
        raise
    finally:
        beat(root, 'AUTONOMOUS_FINISHED', cycle=cycle)
        lock.release()
