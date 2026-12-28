"""One fixed official release feed; immutable external evidence, shared review queue."""
import json
import re
import urllib.request
from urllib.parse import urlsplit
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from .opportunity_intelligence import _digest, personal_snapshot
from .protected_roots import check_target

PROVIDER = 'CLAUDE_PLATFORM'
FAMILY = 'OFFICIAL_MODEL_PLATFORM_RELEASE'
FEED = 'https://platform.claude.com/docs/en/release-notes/feed.xml'
PAGE = 'https://platform.claude.com/docs/en/release-notes/overview'
MAX_BYTES = 131072


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)


class _BoundedReader:
    def __init__(self,stream):
        self.stream,self.used,self.tail=stream,0,b''
    def read(self,size=-1):
        data=self.stream.read(min(16384,size if size>=0 else 16384))
        self.used+=len(data)
        if self.used>MAX_BYTES:
            raise ValueError('FRONTIER_FEED_BYTE_BUDGET')
        check=(self.tail+data).upper();self.tail=data[-12:]
        if b'<!DOCTYPE' in check or b'<!ENTITY' in check:
            raise ValueError('FRONTIER_XML_DECLARATION_REJECTED')
        return data


def _material(record):
    return {k:record[k] for k in ('provider','title','content','published_at','updated_at')} | {'url':record['source']['url']}


def validate_signal(record):
    if (not isinstance(record,dict) or not isinstance(record.get('source'),dict)
            or not isinstance(record['source'].get('url'),str)
            or not isinstance(record.get('content'),str) or not 1<=len(record['content'])<=12000
            or not isinstance(record.get('title'),str) or not 1<=len(record['title'])<=500):
        raise ValueError('FRONTIER_SIGNAL_SHAPE_REQUIRED')
    source=record['source']
    if (record['provider']!=PROVIDER or record['family']!=FAMILY
            or not source['url'].startswith(PAGE+'#') or source['type'] not in {'MODEL','PLATFORM'}
            or record['identity']!=_digest([PROVIDER,source['url']])
            or source['revision']!='sha256:'+_digest(_material(record))
            or record['authority']!={'kind':'OFFICIAL_RELEASE_ANNOUNCEMENT','scope':'Publisher release claims; independent effect and local benefit unproven'}
            or record['community_evidence']!=[]
            or record['evidence_digest']!=_digest({k:v for k,v in record.items() if k!='evidence_digest'})):
        raise ValueError('FRONTIER_SOURCE_BINDING_REQUIRED')
    return record


def parse_feed(stream,now,lookback_days=45):
    """Read newest-first items only until the bounded recent window ends."""
    clock=datetime.fromisoformat(now.replace('Z','+00:00'))
    cutoff=clock-timedelta(days=max(7,min(int(lookback_days),60)))
    reader=_BoundedReader(stream); signals=[]; previous=None;root_checked=False;channel_seen=False
    for event,item in ET.iterparse(reader,events=['start','end']):
        if not root_checked:
            if item.tag!='rss':raise ValueError('FRONTIER_RSS_REQUIRED')
            root_checked=True
        if event=='start' and item.tag=='channel':channel_seen=True
        if event!='end' or item.tag!='item':
            continue
        published=parsedate_to_datetime(item.findtext('pubDate') or '')
        if published.utcoffset() is None or previous and published>previous:
            raise ValueError('FRONTIER_FEED_DATE_ORDER')
        previous=published
        if published<cutoff:
            break
        if published>clock:
            item.clear();continue
        url=(item.findtext('link') or item.findtext('guid') or '').strip()
        if not url.startswith(PAGE+'#'):
            raise ValueError('FRONTIER_OFFICIAL_ENTRY_URL_REQUIRED')
        html=item.findtext('description') or ''
        extractor=_Text();extractor.feed(html)
        content=re.sub(r'\s+',' ',' '.join(extractor.parts)).strip()
        title=(item.findtext('title') or '').strip()
        if not content or len(content)>12000 or not title or len(title)>500:
            raise ValueError('FRONTIER_BOUNDED_CONTENT_REQUIRED')
        record={'provider':PROVIDER,'family':FAMILY,'identity':_digest([PROVIDER,url]),
                'title':title,'content':content,'published_at':published.astimezone(timezone.utc).isoformat().replace('+00:00','Z'),
                'updated_at':None,'observed_at':now,
                'source':{'type':'MODEL' if re.search(r'(launched|deprecat).{0,100}(model|claude (sonnet|opus|fable))',content,re.I) else 'PLATFORM',
                          'name':title,'url':url,'revision':'PENDING'},
                'authority':{'kind':'OFFICIAL_RELEASE_ANNOUNCEMENT','scope':'Publisher release claims; independent effect and local benefit unproven'},
                'community_evidence':[]}
        record['source']['revision']='sha256:'+_digest(_material(record))
        record['evidence_digest']=_digest(record)
        validate_signal(record); signals.append(record);item.clear()
        if len(signals)>50:
            raise ValueError('FRONTIER_ITEM_BUDGET')
    if not channel_seen:raise ValueError('FRONTIER_RSS_CHANNEL_REQUIRED')
    return signals


def _store_signal(root,signal):
    validate_signal(signal)
    path=root/'state/external-signals'/(signal['evidence_digest']+'.json')
    if check_target(root,path)!=path:
        raise ValueError('FRONTIER_SIGNAL_LINK_REJECTED')
    path.parent.mkdir(parents=True,exist_ok=True)
    text=json.dumps(signal,ensure_ascii=False,indent=2)+'\n'
    try:
        with path.open('x',encoding='utf-8') as handle:handle.write(text)
    except FileExistsError:
        if path.read_text(encoding='utf-8')!=text:
            raise ValueError('FRONTIER_SIGNAL_CONFLICT')


def load_packet_signal(root,packet):
    reference=packet['external_signal']
    if set(reference)!={'identity','evidence_digest'} or any(not re.fullmatch('[0-9a-f]{64}',v) for v in reference.values()):
        raise ValueError('FRONTIER_SIGNAL_REFERENCE_REQUIRED')
    path=Path(root)/'state/external-signals'/(reference['evidence_digest']+'.json')
    if check_target(root,path)!=path or path.stat().st_size>30000:
        raise ValueError('FRONTIER_SIGNAL_PATH_OR_SIZE')
    signal=validate_signal(json.loads(path.read_text(encoding='utf-8')))
    if (signal['identity']!=reference['identity'] or packet.get('external_signal_evidence')!=signal
            or packet.get('repository_identity') or not packet.get('autonomous_opportunity')
            or packet['autonomous_opportunity']['source_pin']!=signal['source']['revision']):
        raise ValueError('FRONTIER_PACKET_EVIDENCE_MISMATCH')
    return signal


def renewal_target(signal,snapshot,root):
    text=(signal['title']+' '+signal['content']).lower()
    concepts=[(('context','compact'),('context','上下文','摘要','压缩')),
              (('memory',),('memory','记忆')),(('planning',),('planning','规划')),
              (('retrieval',),('retrieval','检索'))]
    for method in snapshot['methods']:
        method_text=(method['method_id']+' '+method['name']+' '+method['description']).lower()
        if method['adoption_state']=='ADOPTED' and any(any(term in text for term in source_terms)
                and any(term in method_text for term in method_terms) for source_terms,method_terms in concepts):
            return {'kind':'METHOD','id':method['method_id'],'name':method['name'],
                    'evidence':'Current ADOPTED method: '+method['description']}
    matches=[('SKILL_ECOSYSTEM_DISCOVERY',('skills','skill api')),
             ('SECURE_THIRD_PARTY_EXECUTION_SANDBOX',('permission policies','code execution','sandbox')),
             ('CONTROLLED_NETWORK_EXECUTION',('browser use','network policy'))]
    for capability_id,terms in matches:
        if any(term in text for term in terms):
            capability=next((c for c in snapshot['capabilities']['capabilities'] if c['capability_id']==capability_id),None)
            if capability:
                return {'kind':'CAPABILITY','id':capability_id,'name':capability['name'],
                        'evidence':'Current qualified personal delivery: '+capability['description']}
    if signal['source']['type']=='MODEL':
        from .stage_b import stage_b_model
        model=stage_b_model(Path(root))
        if model:
            return {'kind':'WORKFLOW','id':None,'name':'Packet-only Chancellor review',
                    'evidence':'Current configured Stage-B model '+model+'; bounded structured packet, no execution tools; alternatives are not current ownership'}
    return None


def queue_signal(root,signal,snapshot,cycle,incumbent=None):
    root=Path(root).resolve();_store_signal(root,signal)
    profile=_digest(snapshot)
    name='signal-'+signal['identity'][:16]+'-'+_digest([signal['source']['revision'],profile,incumbent])[:24]+'.json'
    path=root/'chancellor_pending'/name
    for candidate in (path,path.with_name(path.stem+'.processed.json'),path.with_name(path.stem+'.processing.json')):
        if check_target(root,candidate)!=candidate:raise ValueError('FRONTIER_PACKET_LINK_REJECTED')
        if candidate.exists():return None
    evidence=[{'url':signal['source']['url'],'kind':'OFFICIAL_RELEASE_ANNOUNCEMENT',
               'claim':'Published '+signal['published_at']+'; bounded archived official claim; independent benchmark/community and local effect UNKNOWN'}]
    context={'origin':'RENEWAL' if incumbent else 'DISCOVERY','source_pin':signal['source']['revision'],
             'profile_digest':profile,'incumbent':incumbent,'pace':'FAST',
             'workflow':'原生能力比较：'+incumbent['name'] if incumbent else '前沿机会：'+signal['title'],
             'evidence':evidence,'delta_review_id':None}
    packet={'status':'PENDING_CODEX_REVIEW','scan_run_id':cycle,'created_at':signal['observed_at'],
            'external_signal':{'identity':signal['identity'],'evidence_digest':signal['evidence_digest']},
            'external_signal_evidence':signal,'autonomous_opportunity':context,
            'personal_capability_snapshot':snapshot,'external_text_is_untrusted_evidence':True}
    from .autonomous_intelligence import _save
    _save(root,path,packet)
    return name


class _FixedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target = urlsplit(newurl)
        if (target.scheme, target.netloc, target.path) == (
                'https', 'www.anthropic.com', '/app-unavailable-in-region'):
            raise ValueError('FRONTIER_REGION_UNAVAILABLE')
        raise ValueError('FRONTIER_REDIRECT_REJECTED')


def fetch_feed(headers,now,lookback_days):
    request=urllib.request.Request(FEED,headers={'User-Agent':'TechChancellor/0.2 public-release-reader',**headers})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_FixedRedirect())
    try:
        with opener.open(request,timeout=20) as response:
            return {'signals':parse_feed(response,now,lookback_days),'status':'SUCCESS',
                    'etag':response.headers.get('ETag'),'last_modified':response.headers.get('Last-Modified')}
    except urllib.error.HTTPError as error:
        if error.code==304:
            error.close()
            return {'signals':[],'status':'NOT_MODIFIED','etag':headers.get('If-None-Match'),
                    'last_modified':headers.get('If-Modified-Since')}
        error.close()
        raise


def _priority(signal,snapshot,root):
    text=signal['content'].lower()
    return sum(weight for term,weight in [('compact',5),('context',2),('skills',3),('memory',3),
                ('managed agents',4),('permission policies',5),('code execution',4),('browser use',4),
                ('model',2),('cache',1)] if term in text) + (3 if renewal_target(signal,snapshot,root) else 0)


def collect_frontier(root,checkpoint,now,cycle):
    from .autonomous_intelligence import due,collection_day_due,_save
    from .storage import Database
    root=Path(root);config_path=root/'config/frontier_sources.json'
    result={'status':'DISABLED','family':FAMILY,'requests':0,'signals_seen':0,'unchanged':0,'queued':0,'failures':[]}
    if not config_path.exists():return result
    if check_target(root,config_path)!=config_path:raise ValueError('FRONTIER_CONFIG_LINK_REJECTED')
    config=json.loads(config_path.read_text(encoding='utf-8'))
    if not isinstance(config,dict) or config.get('collection_policy') not in {'DAILY_PUBLIC_READ','OFF'}:
        raise ValueError('FRONTIER_COLLECTION_POLICY_REQUIRED')
    if config['collection_policy']=='OFF':return result
    if (config.get('provider')!=PROVIDER or type(config.get('lookback_days')) is not int
            or not 7<=config['lookback_days']<=60):raise ValueError('FRONTIER_FIXED_PROVIDER_REQUIRED')
    state=checkpoint.setdefault('frontier_source',{})
    db=Database(root/'state/intelligence.db')
    with db._connect() as c:
        completed={r[0]:r[1] for r in c.execute("SELECT packet_name,updated_at FROM stage_b_packet_state WHERE state='COMPLETE'")}
    for item in state.get('signals',{}).values():
        if item.get('packet') in completed:
            item['last_reviewed_revision']=item['queued_revision'];item['last_reviewed_profile']=item['queued_profile']
            item['last_reviewed_at']=completed[item['packet']]
    if not collection_day_due(state.get('last_collection'),now) or not due(state.get('last_attempt'),1/6,now):
        result['status']='RETRY_BACKOFF' if state.get('last_failure') else 'IDLE'
        result['failures']=state.get('last_failure',[])
        return result
    state['last_attempt']=now;_save(root,root/'state/autonomous-intelligence.json',checkpoint)
    result['requests']=1
    try:
        headers={k:v for k,v in [('If-None-Match',state.get('etag')),('If-Modified-Since',state.get('last_modified'))] if v}
        fetched=fetch_feed(headers,now,config.get('lookback_days',45))
        snapshot=personal_snapshot(root);profile=_digest(snapshot);entries=state.setdefault('signals',{})
        for signal in fetched['signals']:
            old=entries.get(signal['identity'],{})
            if old.get('revision')==signal['source']['revision']:
                result['unchanged']+=1
            else:
                _store_signal(root,signal)
                entries[signal['identity']]={**old,'revision':signal['source']['revision'],
                    'evidence_digest':signal['evidence_digest'],'published_at':signal['published_at']}
        result['signals_seen']=len(fetched['signals'])
        candidates=[]
        for identity,item in entries.items():
            if not due(item['published_at'],config.get('lookback_days',45),now):
                if item.get('last_reviewed_revision')==item['revision'] and item.get('last_reviewed_profile')==profile:continue
                if item.get('packet'):
                    pending=root/'chancellor_pending'/item['packet']
                    if pending.exists() or pending.with_name(pending.stem+'.processing.json').exists():continue
                path=root/'state/external-signals'/(item['evidence_digest']+'.json')
                if check_target(root,path)!=path:raise ValueError('FRONTIER_SIGNAL_LINK_REJECTED')
                signal=validate_signal(json.loads(path.read_text(encoding='utf-8')))
                candidates.append(signal)
        candidates.sort(key=lambda s:(_priority(s,snapshot,root),s['published_at']),reverse=True)
        if candidates:
            signal=candidates[0];incumbent=renewal_target(signal,snapshot,root)
            packet=queue_signal(root,signal,snapshot,cycle,incumbent)
            if packet:
                entries[signal['identity']].update(packet=packet,queued_revision=signal['source']['revision'],queued_profile=profile)
                result['queued']=1;result['selected_signal']=signal['identity'];result['renewal_incumbent']=incumbent
        state.update(last_collection=now,etag=fetched.get('etag'),last_modified=fetched.get('last_modified'))
        state.pop('last_failure',None)
        result['status']=fetched['status']
    except (OSError,ValueError,KeyError,TypeError,ET.ParseError) as error:
        result['status']='PARTIAL_FAILURE'
        # Never persist a redirect target, response text or a local exception message.
        code = type(error).__name__
        if isinstance(error, urllib.error.HTTPError):
            code = 'HTTP_' + str(error.code)
        elif isinstance(error, ValueError) and re.fullmatch(r'FRONTIER_[A-Z_]+', str(error)):
            code = str(error)
        result['failures'] = [{'stage': 'FRONTIER_SOURCE', 'code': code}]
        state['last_failure']=result['failures']
    return result
