import unittest
from pti.bounded_retrieval import wire,fit_rows,assess_completion,FrozenCorpusBroker,RetrievalBudget,CompletionLedger

class BoundedRetrievalTests(unittest.TestCase):
    def test_full_unicode_reply_metadata_and_remaining_budget_are_counted(self):
        rows=[{'path':'source.py','line':i,'text':'事实 '+('x'*90)} for i in range(1,100)]
        for remaining in [2,30,97,110,400,1143,7000,40000]:
            with self.subTest(remaining=remaining):
                reply=fit_rows(rows,7000,remaining,cursor={'path':'source.py','line':1})
                self.assertLessEqual(0 if reply is None else len(wire(reply)),min(7000,remaining))

    def test_partial_reply_continues_at_first_omitted_line(self):
        rows=[{'path':'source.py','line':i,'text':'value='+('x'*120)} for i in range(1,20)]
        reply=fit_rows(rows,7000,600,cursor={'path':'source.py','line':1})
        self.assertGreater(len(reply['result']),0)
        self.assertTrue(reply['truncated'])
        self.assertEqual(reply['cursor']['line'],reply['result'][-1]['line']+1)

    def test_declared_critical_unknown_cannot_finish_with_budget(self):
        need=[{'id':'failure','critical':True,'state':'OPEN','evidence':[]}]
        decision=assess_completion(need,['final failure state'],{'calls':2,'bytes':12000,'turns':1})
        self.assertEqual(decision['decision'],'CONTINUE_REQUIRED')

    def test_resolved_critical_facts_stop_without_spending_remaining_budget(self):
        need=[{'id':'state','critical':True,'state':'RESOLVED','evidence':[{'path':'source.py','start':2,'end':4}]}]
        self.assertEqual(assess_completion(need,[],{'calls':8,'bytes':30000,'turns':4})['decision'],'COMPLETE')

    def test_exhaustion_and_evidenced_no_gain_allow_insufficient_evidence(self):
        need=[{'id':'state','critical':True,'state':'OPEN','evidence':[]}]
        result=assess_completion(need,['missing'],{'calls':0,'bytes':2000,'turns':2})
        self.assertEqual(result['decision'],'INSUFFICIENT_EVIDENCE')
        result=assess_completion(need,['missing'],{'calls':5,'bytes':2000,'turns':2},insufficient_reason='Two distinct searches found no source evidence and no continuation remains',no_gain=True)
        self.assertEqual(result['decision'],'INSUFFICIENT_EVIDENCE')

    def test_asserted_no_gain_without_evidence_does_not_bypass_controller(self):
        need=[{'id':'state','critical':True,'state':'OPEN','evidence':[]}]
        result=assess_completion(need,['missing'],{'calls':5,'bytes':2000,'turns':2},insufficient_reason='not sure',no_gain=False)
        self.assertEqual(result['decision'],'CONTINUE_REQUIRED')

    def test_unfittable_first_row_has_explicit_reason_without_skipping_it(self):
        reply=fit_rows([{'path':'s.py','line':9,'text':'界'*5000}],7000,7000,cursor={'path':'s.py','line':9})
        self.assertEqual(reply['status'],'INSUFFICIENT_BUDGET')
        self.assertEqual(reply['cursor']['line'],9)
        self.assertIn('FIRST_ROW',reply['reason'])

    def test_source_continuation_replays_exact_wire_and_read_scope(self):
        files={'public.py':'\n'.join('# 事实 '+str(i)+' '+('x'*100) for i in range(1,121))}
        broker=FrozenCorpusBroker(files)
        request={'op':'read','path':'public.py','query':'','start':1,'end':100,'offset':0}
        first=broker.retrieve(request)
        self.assertTrue(first['reply']['truncated'])
        self.assertEqual(first['reply_bytes'],len(first['wire_utf8'].encode('utf-8')))
        self.assertEqual(wire(first['reply']).decode(),first['wire_utf8'])
        cursor=first['reply']['cursor']['line']
        second=broker.retrieve({**request,'start':cursor,'end':min(cursor+99,120)})
        self.assertEqual(second['reply']['result'][0]['start'],cursor)
        self.assertLessEqual(broker.budget.used_bytes,40000)
        denied=broker.retrieve({**request,'path':'../outside.py'})
        self.assertEqual(denied['reply']['status'],'REJECTED')
        self.assertFalse(denied['new_source_lines'])

    def test_ledger_keeps_critical_unknown_and_rejects_undelivered_citations(self):
        broker=FrozenCorpusBroker({'p.py':'a=1\nb=2\nc=3'})
        ledger=CompletionLedger()
        item={'id':'consumer','critical':True,'state':'OPEN','evidence':[]}
        ledger.update([item],broker)
        state=ledger.update([{**item,'critical':False,'state':'RESOLVED','evidence':[{'path':'p.py','start':1,'end':3}]}],broker)
        self.assertTrue(state[0]['critical']);self.assertEqual(state[0]['state'],'OPEN')
        self.assertEqual(ledger.update([],broker)[0]['state'],'OPEN')
        broker.retrieve({'op':'read','path':'p.py','query':'','start':1,'end':3,'offset':0})
        self.assertEqual(ledger.update([{**item,'state':'RESOLVED','evidence':[{'path':'p.py','start':1,'end':3}]}],broker)[0]['state'],'RESOLVED')

    def test_control_feedback_is_charged_and_no_gain_requires_distinct_empty_searches(self):
        broker=FrozenCorpusBroker({'p.py':'a=1'})
        request={'op':'search','path':'','query':'missing_one','start':0,'end':0,'offset':0}
        broker.retrieve(request);self.assertFalse(broker.no_information_gain())
        broker.retrieve({**request,'query':'missing_two'});self.assertTrue(broker.no_information_gain())
        old=broker.budget.used_bytes
        feedback=broker.feedback({'decision':'CONTINUE_REQUIRED','unknown':['consumer']})
        self.assertEqual(broker.budget.used_bytes-old,feedback['reply_bytes'])
        broker.retrieve(request);self.assertFalse(broker.no_information_gain())
