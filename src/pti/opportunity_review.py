"""Packet-only Chancellor interpretation; append advice, never activate or execute."""
import json
import os
import tempfile
import re
import uuid
from pathlib import Path
from datetime import datetime, timezone

from .opportunity_intelligence import _digest, _validate, record_opportunity, personal_snapshot, review_action
from .protected_roots import check_target
from .process_bounds import run_with_tree_timeout

FIELDS = {'what_is_new', 'why_people_care', 'what_it_enables', 'personal_delta',
          'try_cost', 'risk', 'recommendation', 'output_kind', 'trial_plan',
          'renewal', 'material_delta', 'renewal_decision'}


def trial_policy(review):
    action = review_action(review)
    reason = ('Compare the method on public examples without downloading or running repository code'
              if action == 'METHOD_TRIAL_RECOMMENDED' else
              'Reviewed fixed adapter, inputs, contract and evaluator still required before execution')
    return {'action': action, 'automatic_execution': False, 'reason': reason}


def attention_required(review):
    return (review['material_delta'] == 'STRONG_POTENTIAL'
            and review['recommendation'] in {'TRIAL_RECOMMENDED', 'WATCH'})


def schema():
    text = {'type':'string'}
    def obj(properties):
        return {'type':'object','additionalProperties':False,'required':list(properties),'properties':properties}
    renewal = obj({'incumbent':obj({'kind':{'type':'string','enum':['CAPABILITY','IMPLEMENTATION','METHOD','WORKFLOW']},
                                  'id':{'type':['string','null']},'name':text,'evidence':text}),
                   'change':text,'dimensions':{'type':'array','items':obj({'dimension':text,'comparison':text})},
                   'migration_cost':text,'signals':{'type':'array','items':obj({'kind':text,'evidence':text})}})
    return obj({**{k:text for k in ('what_is_new','why_people_care','what_it_enables','try_cost','trial_plan')},
                'personal_delta':obj({k:text for k in ('baseline','overlap','expected_improvement','uncertainties')}),
                'risk':obj({'tier':{'type':'integer','enum':[1,2,3,4]},'permissions':text,'containment':text}),
                'recommendation':{'type':'string','enum':['TRIAL_RECOMMENDED','WATCH','REFERENCE_ONLY','NO_ACTION']},
                'output_kind':{'type':'string','enum':['IMPLEMENTATION','METHOD','CAPABILITY','WORKFLOW_IMPROVEMENT','NO_ACTION']},
                'capability_type':{'type':'string','enum':['ADDITIVE','REPLACEMENT','UNKNOWN']},
                'renewal':{'anyOf':[renewal,{'type':'null'}]},
                'material_delta':{'type':'string','enum':['STRONG_POTENTIAL','POSSIBLE','LOW','UNKNOWN']},
                'renewal_decision':{'type':'string','enum':['KEEP_CURRENT','TRIAL_CHALLENGER','WATCH','NO_ACTION']}})


class CodexOpportunityReviewer:
    provider = 'CODEX_STAGE_B'

    def __init__(self, root, timeout_seconds=300):
        self.root = Path(root)
        self.invocations = 0
        self.timeout_seconds = max(1,min(float(timeout_seconds),300))
        self.runner_evidence = {'verification':'NOT_RUN'}

    def __call__(self, packet):
        from .stage_b import _prompt
        from .host_review import OPPORTUNITY_LANGUAGE
        instructions = (
            'Use only the supplied packet. Do not use tools, browse, read local files or execute anything. '
            'Return the opportunity schema JSON in concise Chinese. WHAT CHANGED must distinguish current '
            'features from new release claims; compare CURRENT BEST KNOWN WAY vs CHALLENGER, overlap is not '
            'zero value. Explain leverage, migration/maintenance/compatibility costs and actual permissions. '
            'Community adoption/benchmarks are evidence, not local value or safety proof. Unknown facts stay '
            'UNKNOWN. NO_CURRENT_TASK, LOCAL_BENEFIT_UNKNOWN and COMPATIBILITY_UNKNOWN are not terminal rejection reasons. '
            'For a plausible concrete delta with a cheap reversible public/synthetic input and contained runtime, '
            'recommend a representative TRIAL even when benefit is POSSIBLE or unmeasured and no current task exists. '
            'Judge permissions of that proposed narrow trial, not hypothetical production integrations or industry labels. '
            'Do not require high stars, repeated benchmarks, a closed Gap or statistical significance for a small low-risk tool. '
            'Distinguish ADDITIVE (a currently absent useful callable capability) from REPLACEMENT/OVERLAPPING. '
            'For low-risk reversible ADDITIVE capabilities, representative functional success, explicit unique '
            'usefulness and acceptable runtime/maintenance costs can justify AVAILABLE; beating human/model '
            'manual steps is not required. REPLACEMENT still needs net improvement over the incumbent. '
            'AVAILABLE means verified optional capability, not default/best-in-class/long-term winner. '
            'Name the actual differentiator and tested path. A marginal slice does not reject untested core paths. '
            'USED requires real downstream consumption. '
            'Low delta, hype, catalogs without material workflow gain should be quiet NO_ACTION or '
            'REFERENCE_ONLY. STRONG_POTENTIAL requires a concrete material workflow mechanism supported by '
            'source evidence. No automatic adoption/use/retirement. For RENEWAL, include the exact supplied '
            'incumbent and an honest keep/watch/trial comparison, even when no challenger was found. '
            'MODEL_NATIVE_SUBSUMPTION may prompt review only with supplied evidence. Preserve prior failed '
            'trial/compatibility costs; an unchanged failed challenger must not become TRIAL_RECOMMENDED. '
            'No invented vendor capability update, release date, primary implementation or measured gain. '
            'For external MODEL/PLATFORM signals, official release announcements establish publisher claims '
            'and stated availability, not independent benchmarks, safe operation or personal availability. '
            'Keep research-author claims, independent benchmarks and community adoption distinct. '
            'Native context/skills/agent features can request MODEL_NATIVE_SUBSUMPTION reassessment, '
            'but do not retire a current method without local comparison and migration/rollback evidence. '
        )
        return self.review_json(packet, schema(), instructions+'\n'+OPPORTUNITY_LANGUAGE+'\n'+_prompt(packet))

    def review_json(self, packet, output_schema, prompt):
        """Reuse the packet-only runner for bounded recipe/semantic comparisons."""
        from .stage_b import CODEX_EXE, stage_b_model, ReviewFailure
        with tempfile.TemporaryDirectory(prefix='pti-opportunity-') as sandbox:
            output, contract = Path(sandbox)/'review.json', Path(sandbox)/'schema.json'
            contract.write_text(json.dumps(output_schema),encoding='utf-8')
            model = stage_b_model(self.root)
            args = [str(CODEX_EXE),'exec','--ignore-user-config','--cd',sandbox,'--sandbox','read-only',
                    '--ephemeral','--skip-git-repo-check','--json','--output-schema',str(contract),
                    '--output-last-message',str(output),'-c','web_search="disabled"']
            if model:
                args += ['--model',model]
            for feature in ('shell_tool','unified_exec','shell_snapshot','code_mode_host','apps','browser_use','computer_use',
                            'multi_agent','memories','hooks','workspace_dependencies','skill_search',
                            'tool_suggest','image_generation','view_image','in_app_browser','goals'):
                args += ['--disable',feature]
            args += ['-']
            self.invocations += 1
            env = {k:v for k,v in os.environ.items() if k.upper() in {
                'SYSTEMROOT','WINDIR','TEMP','TMP','PATH','USERPROFILE','APPDATA','LOCALAPPDATA','CODEX_HOME','HOME'}}
            completed = run_with_tree_timeout(args, input_text=prompt, env=env,
                timeout=self.timeout_seconds, encoding='utf-8')
            if completed.returncode:
                path = self.root/'state/opportunity-reviews'/('failure-'+uuid.uuid4().hex+'.json')
                if check_target(self.root,path) != path.absolute():
                    raise ReviewFailure('OPPORTUNITY_REVIEW_LINK_REJECTED')
                path.parent.mkdir(parents=True,exist_ok=True)
                detail = re.sub(r'(?i)(gh[pousr]_\w+|github_pat_\w+|sk-[\w-]+|bearer\s+\S+)',
                                '[REDACTED]',completed.stderr[-3000:])
                with path.open('x',encoding='utf-8') as handle:
                    events = []
                    for line in completed.stdout.splitlines():
                        try:
                            event = json.loads(line)
                            if event.get('type') in {'error','turn.failed'}:
                                events.append(event)
                        except json.JSONDecodeError:
                            pass
                    errors = re.sub(r'(?i)(gh[pousr]_\w+|github_pat_\w+|sk-[\w-]+|bearer\s+\S+)',
                                    '[REDACTED]',json.dumps(events,ensure_ascii=False)[:3000])
                    json.dump({'returncode':completed.returncode,'stderr':detail,'errors':errors,
                               'packet_digest':_digest(packet)},handle,indent=2)
                raise ReviewFailure('OPPORTUNITY_CODEX_EXEC_FAILED_'+str(completed.returncode))
            events = []
            for line in completed.stdout.splitlines():
                try: events.append(json.loads(line))
                except json.JSONDecodeError: pass
            if any(e.get('item',{}).get('type') in {'command_execution','mcp_tool_call','web_search','tool_call'} for e in events):
                raise ReviewFailure('PACKET_ONLY_REVIEW_TOOL_USE_REJECTED')
            self.runner_evidence = {'exit_code':0,'tools_used':0,'sandbox':'READ_ONLY_EMPTY_TEMPORARY_DIRECTORY',
                                   'user_config':'IGNORED','shell_apps_browser_memory_hooks':'DISABLED',
                                   'event_types':sorted({e.get('type','UNKNOWN') for e in events}),
                                   'usage':[e['usage'] for e in events if e.get('usage')]}
            return json.loads(output.read_text(encoding='utf-8'))


def _cached_interpretation(cache, key):
    """Load a cache entry; discard an interrupted empty write, reject tampering."""
    if not cache.exists():
        return None
    if cache.stat().st_size > 200000:
        raise ValueError('OPPORTUNITY_REVIEW_TOO_LARGE')
    try:
        saved = json.loads(cache.read_text(encoding='utf-8'))
    except (OSError, ValueError, json.JSONDecodeError):
        cache.unlink(missing_ok=True)
        return None
    if (not isinstance(saved, dict) or saved.get('packet_digest') != key
            or saved.get('interpretation_digest') != _digest(saved.get('interpretation'))):
        raise ValueError('OPPORTUNITY_REVIEW_CACHE_INTEGRITY')
    return saved


def review_packet(root, packet, on_model=None, timeout_seconds=300, reviewer=None):
    root = Path(root).resolve()
    origin = packet['autonomous_opportunity']
    snapshot = personal_snapshot(root)
    if origin['profile_digest'] != _digest(snapshot):
        raise ValueError('OPPORTUNITY_PROFILE_CHANGED_REQUEUE_REQUIRED')
    from .storage import Database
    db = Database(root/'state/intelligence.db')
    record = None
    if packet.get('external_signal'):
        from .frontier_signals import load_packet_signal
        source = load_packet_signal(root,packet)['source']
    else:
        repo = packet['repository_identity']
        record = db.get_repository(int(repo['github_repository_id']))
        if record is None or record.url.rstrip('/').lower() != repo['url'].rstrip('/').lower():
            raise ValueError('OPPORTUNITY_SOURCE_IDENTITY_MISMATCH')
        source = {'type':'GITHUB','name':repo['canonical_owner_repo'],'url':repo['url'],
                  'revision':origin['source_pin']}
    delta = None
    if origin.get('delta_review_id') is not None:
        from .capability_intelligence import CapabilityStore
        store = CapabilityStore(db.path)
        delta = next(iter(store.delta_targets(origin['delta_review_id'])), None)
        evidence = packet.get('repository_evidence', {})
        if (not delta or not delta['target_current'] or record is None
                or delta['status'] not in {'PENDING', 'REVIEWED'}
                or delta['github_repository_id'] != record.github_repository_id
                or delta['new_head_sha'] != origin['source_pin']
                or (evidence.get('latest_commit') or {}).get('sha') != delta['new_head_sha']
                or (evidence.get('release') or {}).get('tag_name') != delta['new_release_tag']):
            raise ValueError('UPSTREAM_DELTA_TARGET_CHANGED')
    # Exact packet and profile bind replay; no inference from latest mutable decision.
    key = _digest(packet)
    cache = root/'state/opportunity-reviews'/(key+'.json')
    if check_target(root,cache) != cache:
        raise ValueError('OPPORTUNITY_REVIEW_LINK_REJECTED')
    saved = _cached_interpretation(cache, key)
    if delta and delta['status'] == 'REVIEWED':
        # Only replay a review projected by this path. An independently
        # completed upstream review cannot authorize a new opportunity.
        if saved is None or not re.match(r'opportunity:[0-9a-f]{64}; packet:' + key + r';',
                                         delta.get('review_evidence') or ''):
            raise ValueError('UPSTREAM_DELTA_ALREADY_REVIEWED')
    if saved is not None:
        review, observed_at, invoked = saved['interpretation'], saved['observed_at'], False
    else:
        review = None
    if review is None:
        if on_model and getattr(reviewer, "counts_as_model", True):
            on_model()
        reviewer = reviewer or CodexOpportunityReviewer(root,timeout_seconds)
        review = reviewer(packet)
        # Keep subsecond order: same-source re-reviews can complete within one second.
        observed_at, invoked = datetime.now(timezone.utc).isoformat().replace('+00:00','Z'), True
    if (not isinstance(review,dict) or not FIELDS <= set(review) or set(review)-FIELDS-{'capability_type'}
            or review['material_delta'] not in {'STRONG_POTENTIAL','POSSIBLE','LOW','UNKNOWN'}
            or review['renewal_decision'] not in {'KEEP_CURRENT','TRIAL_CHALLENGER','WATCH','NO_ACTION'}):
        raise ValueError('OPPORTUNITY_REVIEW_CONTRACT_REQUIRED')
    data = {k:v for k,v in review.items() if k not in {'renewal','material_delta','renewal_decision'}}
    data.update(source=source,observed_at=observed_at,
                workflow=origin['workflow'],evidence=origin['evidence'],attention=attention_required(review))
    renewal = review['renewal']
    if origin.get('incumbent') and not renewal:
        raise ValueError('RENEWAL_COMPARISON_REQUIRED')
    if renewal:
        renewal = dict(renewal)
        if origin.get('incumbent') and renewal.get('incumbent') != origin['incumbent']:
            raise ValueError('RENEWAL_INCUMBENT_MISMATCH')
        dimensions = renewal['dimensions']
        if not isinstance(dimensions,list) or not 1 <= len(dimensions) <= 15:
            raise ValueError('QUALITATIVE_RENEWAL_DIMENSIONS_REQUIRED')
        renewal['dimensions'] = {x['dimension']:x['comparison'] for x in dimensions}
        renewal['pace'] = origin.get('pace','FAST')
        data['renewal'] = renewal
    from .policy_facts import implementation_facts
    with db._connect() as c:
        facts = implementation_facts(c,record.github_repository_id) if record else {'human_gate':False}
    if facts['human_gate']:
        data['risk'] = {**data['risk'],'tier':max(3,data['risk']['tier'])}
    _validate(data)
    if not cache.exists():
        cache.parent.mkdir(parents=True,exist_ok=True)
        with cache.open('x',encoding='utf-8') as handle:
            json.dump({'packet_digest':key,'observed_at':observed_at,
                       'provider':getattr(reviewer,'provider','CODEX_STAGE_B'),
                       'interpretation':review,'interpretation_digest':_digest(review),
                       'runner_evidence':getattr(reviewer,'runner_evidence',{})},handle,ensure_ascii=False,indent=2)
    observation, created = record_opportunity(root,data,return_created=True)
    if delta and delta['status'] == 'PENDING':
        store.complete_delta_review(delta['id'],
            'OWNER_DECISION_MAY_CHANGE' if data['attention'] else 'NO_RELEVANT_CHANGE'
            if data['recommendation']=='NO_ACTION' else 'REVIEW_UPDATED',
            'opportunity:'+observation['evidence_digest']+'; packet:'+key+'; '+
            data['personal_delta']['expected_improvement'], observed_at)
    return {'opportunity_id':observation['opportunity_id'],'evidence_digest':observation['evidence_digest'],
            'origin':origin['origin'],'incumbent':origin.get('incumbent'),
            'recommendation':data['recommendation'],'renewal_decision':review['renewal_decision'],
            'attention':data['attention'],'trial_policy':trial_policy(data),'model_invoked':invoked,
            'observation_created':created}
