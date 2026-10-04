"""Experimental frozen-corpus retrieval and explicit-unknown stop checks.

Only stdlib data processing: no filesystem access, model/provider, graph service,
database writes, activation, or source edits. Completion still needs external
semantic grading; a model ledger is not ground truth.
"""
import ast
from dataclasses import dataclass
import json

def wire(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')

def fit_rows(rows, limit, remaining, cursor=None, *, formatter=None,
             truncated=False, status='OK', reason=''):
    """Fit the entire canonical UTF-8 reply, including continuation/error metadata."""
    rows=list(rows);had_rows=bool(rows);ceiling=min(limit,remaining)
    while True:
        continuation=None
        if truncated and cursor:
            continuation=dict(cursor)
            if 'offset' in cursor:
                continuation['offset']=cursor['offset']+len(rows)
            elif rows and 'line' in rows[-1]:
                continuation['line']=rows[-1]['line']+1
        empty_reason='FIRST_ROW_DOES_NOT_FIT_COMPLETE_REPLY_BUDGET' if had_rows and not rows else reason
        value={'status':'INSUFFICIENT_BUDGET' if had_rows and not rows else status,
               'result':formatter(rows) if formatter else rows,
               'truncated':truncated,'cursor':continuation,'reason':empty_reason}
        if len(wire(value))<=ceiling:return value
        if rows:rows.pop();truncated=True;continue
        fallback={'status':'INSUFFICIENT_BUDGET','reason':'REPLY_METADATA_OR_FIRST_ROW_DOES_NOT_FIT'}
        if len(wire(fallback))<=ceiling:return fallback
        if ceiling>=2:return {}
        return None  # No bytes delivered: do not charge a fictitious JSON null.

def assess_completion(requirements, missing, remaining, *, insufficient_reason='', no_gain=False):
    critical=[r for r in requirements if r.get('critical')]
    unresolved=[r['id'] for r in critical if r.get('state') not in {'RESOLVED','NOT_REQUIRED'} or not r.get('evidence')]
    if critical and not unresolved and not missing:
        return {'decision':'COMPLETE','reason':'declared critical needs closed with source evidence'}
    if any(remaining.get(key,0)<=0 for key in ('calls','bytes','turns')):
        return {'decision':'INSUFFICIENT_EVIDENCE','reason':'HARD_BUDGET_EXHAUSTED','open':unresolved}
    if insufficient_reason.strip() and no_gain:
        return {'decision':'INSUFFICIENT_EVIDENCE','reason':'EXPLICIT_EVIDENCED_NO_INFORMATION_GAIN','open':unresolved}
    return {'decision':'CONTINUE_REQUIRED','reason':'critical unknowns remain and retrieval budget is available','open':unresolved}

@dataclass
class RetrievalBudget:
    max_calls:int=10
    max_bytes:int=40000
    per_reply:int=7000
    calls:int=0
    used_bytes:int=0

    def charge(self,value):
        raw=b'' if value is None else wire(value)
        if len(raw)>min(self.per_reply,self.max_bytes-self.used_bytes):
            raise ValueError('COMPLETE_REPLY_BUDGET_EXCEEDED')
        self.used_bytes+=len(raw)
        return raw

class FrozenCorpusBroker:
    """List, literal occurrences, AST metadata, and complete source-line windows."""
    def __init__(self,files,budget=None):
        self.files=dict(files);self.budget=budget or RetrievalBudget()
        self.symbols={};self.covered=set();self.seen=set();self.events=[];self.cursors={}
        for path,text in self.files.items():
            if path.endswith('.py'):
                tree=ast.parse(text)
                self.symbols[path]=[{'path':path,'name':n.name,'type':type(n).__name__,'start':n.lineno,'end':n.end_lineno}
                    for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]

    @staticmethod
    def _source(rows):
        if not rows:return []
        return [{'path':rows[0]['path'],'start':rows[0]['line'],'end':rows[-1]['line'],
                 'text':'\n'.join(str(r['line'])+'| '+r['text'] for r in rows)}]

    def retrieve(self,request):
        if self.budget.calls>=self.budget.max_calls:
            raise ValueError('TOOL_CALL_BUDGET_EXHAUSTED')
        self.budget.calls+=1
        key=wire(request).decode();op=request.get('op');rows=[];cursor=None;formatter=None;more=False
        status='OK';reason='';valid=True
        try:
            if set(request)!={'op','path','query','start','end','offset'}:raise ValueError('INVALID_REQUEST_FIELDS')
            path,query,start,end,offset=(request[k] for k in ('path','query','start','end','offset'))
            if (not isinstance(path,str) or not isinstance(query,str) or len(path)>250 or len(query)>200
                    or any(type(x) is not int for x in (start,end,offset)) or offset<0 or offset>10000):raise ValueError('INVALID_ARGUMENTS')
            if key in self.seen:raise ValueError('ALREADY_DELIVERED_REQUEST_USE_TRANSCRIPT_OR_REFINE')
            chosen=[p for p in sorted(self.files) if path.lower() in p.lower()]
            if op=='list':
                hits=chosen;rows=hits[offset:offset+80];more=len(hits)>offset+len(rows);cursor={'offset':offset}
            elif op in {'search','references'}:
                if not query.strip():raise ValueError('NONEMPTY_LITERAL_QUERY_REQUIRED')
                hits=[{'path':p,'line':i+1,'text':line} for p in chosen for i,line in enumerate(self.files[p].splitlines()) if query.lower() in line.lower()]
                rows=hits[offset:offset+40];more=len(hits)>offset+len(rows);cursor={'offset':offset}
                if not rows:status='EMPTY_MATCH'
            elif op=='symbols':
                hits=[r for p in chosen for r in self.symbols.get(p,[]) if query.lower() in r['name'].lower()]
                rows=hits[offset:offset+60];more=len(hits)>offset+len(rows);cursor={'offset':offset}
                if not rows:status='EMPTY_MATCH'
            elif op in {'read','inspect'}:
                if path not in self.files:raise ValueError('EXACT_ALLOWLISTED_FILE_REQUIRED')
                if op=='inspect':
                    hits=[r for r in self.symbols.get(path,[]) if r['name']==query and (start==0 or r['start']==start)]
                    if len(hits)!=1:raise ValueError('EXACT_UNIQUE_AST_SYMBOL_REQUIRED')
                    start=hits[0]['start'];end=min(hits[0]['end'],start+99);more=end<hits[0]['end']
                if start<1 or end<start or end-start>=100:raise ValueError('READ_WINDOW_MUST_BE_1_TO_100_LINES')
                lines=self.files[path].splitlines()
                rows=[{'path':path,'line':i+1,'text':lines[i]} for i in range(start-1,min(end,len(lines)))]
                cursor={'path':path,'line':start};formatter=self._source
                if not rows:status='END_OF_FILE'
            else:raise ValueError('UNKNOWN_OPERATION')
        except (KeyError,TypeError,ValueError) as error:
            status='REJECTED';reason=str(error);rows=[];valid=False
        reply=fit_rows(rows,self.budget.per_reply,self.budget.max_bytes-self.budget.used_bytes,
                       cursor,formatter=formatter,truncated=more,status=status,reason=reason)
        raw=self.budget.charge(reply);novel=0
        delivered=[] if not reply else reply.get('result',[])
        if op in {'read','inspect'} and delivered:
            delivered_lines={(r['path'],i) for r in delivered for i in range(r['start'],r['end']+1)}
        elif op in {'search','references'}:
            delivered_lines={(r['path'],r['line']) for r in delivered}
        else:delivered_lines=set()
        novel=len(delivered_lines-self.covered);self.covered|=delivered_lines
        if valid:self.seen.add(key)
        if op in {'read','inspect'}:
            for old,c in list(self.cursors.items()):
                if request.get('path')==c['path'] and request.get('start')==c['line']:self.cursors.pop(old)
            if reply and reply.get('truncated') and reply.get('cursor'):self.cursors[key]=reply['cursor']
        event={'request':request,'reply':reply,'wire_utf8':raw.decode(),'reply_bytes':len(raw),
               'new_source_lines':novel,'valid_request':valid,'status':status}
        if reply is None or reply=={}:event['delivery_reason']='REPLY_METADATA_DOES_NOT_FIT_REMAINING_BYTES'
        self.events.append(event)
        return event

    def evidence_present(self,evidence):
        return bool(evidence) and all(type(e.get('start')) is int and type(e.get('end')) is int
            and 1<=e['start']<=e['end'] and e['end']-e['start']<100
            and all((e.get('path'),i) in self.covered for i in range(e['start'],e['end']+1)) for e in evidence)

    def no_information_gain(self):
        recent=self.events[-2:]
        return (len(recent)==2 and not self.cursors and all(e['valid_request'] and e['status']=='EMPTY_MATCH'
            and e['request']['op'] in {'search','references'} for e in recent)
            and wire(recent[0]['request'])!=wire(recent[1]['request']))

    def feedback(self,value):
        reply=fit_rows([value],self.budget.per_reply,self.budget.max_bytes-self.budget.used_bytes,status='CONTROL')
        raw=self.budget.charge(reply)
        return {'reply':reply,'wire_utf8':raw.decode(),'reply_bytes':len(raw),'kind':'CONTROL'}

class CompletionLedger:
    """Merge model-declared requirements; never substitute an oracle/planner."""
    def __init__(self):self.requirements={}

    def update(self,requirements,broker):
        for r in requirements:
            r=dict(r);old=self.requirements.get(r['id'])
            if old and old['critical']:r['critical']=True
            if r.get('state') in {'RESOLVED','NOT_REQUIRED'} and not broker.evidence_present(r.get('evidence',[])):
                r['state']='OPEN';r['explanation']='Cited source ranges were not delivered; retrieve evidence before closing.'
            self.requirements[r['id']]=r
        return list(self.requirements.values())
