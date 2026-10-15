"""Original public search, dedup and citation view; no server or account setup."""
import hashlib,json,os,threading,time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse,parse_qs
os.environ['APPDATA']='/tmp'
import requests

p=json.loads(Path('/input/payload.txt').read_text());queries=p['queries'];limit=p.get('limit_per_source',8)
if not isinstance(queries,list) or not 1<=len(queries)<=2 or any(not isinstance(q,str) or not 3<=len(q)<=180 for q in queries) or type(limit) is not int or not 1<=limit<=10:raise ValueError('PUBLIC_RESEARCH_INPUT_BOUND')
year_from=p.get('year_from',2023);year_to=p.get('year_to',2026)
if type(year_from) is not int or type(year_to) is not int or not 1900<=year_from<=year_to<=2026:raise ValueError('YEAR_BOUND')
allowed={'api.openalex.org','api.crossref.org','export.arxiv.org'};trace=[];started=time.monotonic();total_bytes=0
original_send=requests.sessions.Session.send
def bounded_send(self,request,**kwargs):
    global total_bytes
    u=urlparse(request.url)
    if u.scheme!='https' or u.hostname not in allowed or request.method!='GET' or any(k in request.headers for k in ['Authorization','Cookie']) or set(parse_qs(u.query))&{'api_key','key','token','mailto'}:raise ValueError('PUBLIC_NO_CREDENTIAL_ENDPOINT_REQUIRED')
    if len(trace)>=18 or time.monotonic()-started>95:raise ValueError('REQUEST_OR_TIME_BOUND')
    entry={'url':request.url};trace.append(entry);kwargs['timeout']=min(kwargs.get('timeout') or 9,9)
    try:
        r=original_send(self,request,**kwargs);body=r.content;total_bytes+=len(body)
        if len(body)>2500000 or total_bytes>10000000:raise ValueError('RESPONSE_BYTE_BOUND')
        entry.update(status=r.status_code,bytes=len(body),sha256=hashlib.sha256(body).hexdigest());return r
    except Exception as e:entry['error']=str(e)[:240];raise
requests.sessions.Session.send=bounded_send
import search_engine as engine
from dedup import deduplicate_papers
retry=engine._http_retry
engine._http_retry=lambda session,url,**kw:retry(session,url,**{**kw,'retries':1,'timeout':9})
raw=[];source_results=[]
for query in queries:
    for name,cls in [('openalex',engine.OpenAlexSearch),('crossref',engine.CrossRefSearch),('arxiv',engine.ArxivSearch)]:
        before=len(trace);papers=cls().search(query,year_from=year_from,year_to=year_to,max_results=limit)
        raw.extend(papers);source_results.append({'query':query,'source':name,'count':len(papers),'requests':list(range(before,len(trace)))})
before=json.dumps([engine._paper_to_dict(x) for x in raw],sort_keys=True)
merged=deduplicate_papers(raw)
unchanged=before==json.dumps([engine._paper_to_dict(x) for x in raw],sort_keys=True)
# Invoke the real citation route in an in-process Flask context. This embeds
# that route with empty public settings; it does not start PaperLens/AppState AI.
from flask import Flask
from routes.graph import graph_bp
app=Flask(__name__);app.register_blueprint(graph_bp)
app.config['APP_STATE']=SimpleNamespace(config={'sources':{'openalex':{}}},cache_lock=threading.Lock(),citation_lock=threading.Lock(),citation_cache={})
seed=next((x for x in merged if 'generative agents' in x.title.lower() and x.doi.startswith('10.')),None)
seed=seed or next((x for x in merged if x.doi.startswith('10.')),None)
graph={'status':'NOT_REQUESTED'}
if seed:
    with app.test_client() as client:
        r=client.post('/api/citation-graph',json={'doi':seed.doi});graph={'status':r.status_code,'seed_doi':seed.doi,'result':r.get_json()}
def compact(paper):
    d=engine._paper_to_dict(paper)
    return {k:d[k] for k in ['title','authors','year','doi','pmid','journal','source','sources','related_versions','oa_url']}
result={'source_pin':'736af5af98c659153182ceefa5aee46e166055cb','source_results':source_results,
    'raw_count':len(raw),'merged_count':len(merged),'duplicates_or_related_versions_collapsed':len(raw)-len(merged),
    'original_results_unchanged':unchanged,'papers':[compact(x) for x in merged],
    'raw_identities':[compact(x) for x in raw],'citation_graph':graph,'requests':trace,'response_bytes':total_bytes,
    'seconds':round(time.monotonic()-started,3),'scope':'Original public metadata search/dedup/citation view only. Citation counts are source observations, not quality evidence.'}
text=json.dumps(result,ensure_ascii=False)
if len(text.encode())>65536:raise ValueError('RESEARCH_OUTPUT_BOUND')
Path('/output/result.json').write_text(text)
