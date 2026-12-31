import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from pti.opportunity_intelligence import record_opportunity,list_opportunities,personal_snapshot,read_intake

def opportunity():
 return {'source':{'type':'GITHUB','name':'a/b','url':'https://github.com/a/b','revision':'b'*40},
 'observed_at':'2026-10-04T10:00:00Z','workflow':'Understand public documents',
 'what_is_new':'New bounded parser release','why_people_care':'Maintained source and adoption signals',
 'what_it_enables':'Spatial text and local processing','personal_delta':{'baseline':'Existing text extraction',
 'expected_improvement':'Less manual assembly','overlap':'Text extraction exists','uncertainties':'Quality unmeasured'},
 'try_cost':'One offline experiment','risk':{'tier':2,'permissions':'Public fixture only','containment':'Offline bounded process'},
 'recommendation':'TRIAL_RECOMMENDED','output_kind':'IMPLEMENTATION',
 'trial_plan':'Compare public fixtures with current tools; stop on no useful gain',
 'evidence':[{'url':'https://github.com/a/b/releases/tag/v2','kind':'RELEASE','claim':'Release exists'}]}

class OpportunityTests(unittest.TestCase):
 def test_unknown_without_current_task_can_be_reconsidered_without_fabricating_trial_or_usage(self):
  data=opportunity(); data['recommendation']='WATCH'; data['attention']=False
  data['personal_delta']['uncertainties']='No current task; local benefit and compatibility UNKNOWN'
  data['trial_plan']='此前因没有当前任务而 NO_ACTION；在明确输入前不安排重复安装，仍需代表性验证。'
  saved=record_opportunity(self.root,data)
  item=list_opportunities(self.root,include_no_action=True)['items'][0]
  self.assertTrue(item['reconsiderable']);self.assertEqual(item['next_action'],'RECOMPARE')
  self.assertIsNone(item['watch_condition']);self.assertTrue(item['history_only'])
  self.assertFalse(item['runnable']);self.assertEqual(item['usage_effect'],'NONE')
  self.assertEqual(json.loads((self.root/'state/opportunities'/(saved['evidence_digest']+'.json')).read_text()),saved)
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
 def test_no_gap_required_and_record_replays_without_database_or_state_writes(self):
  from pti.storage import Database
  Database(self.root/'state/intelligence.db').initialize()
  before=(self.root/'state/intelligence.db').read_bytes()
  data=opportunity();data['capability_type']='ADDITIVE';a=record_opportunity(self.root,data)
  b=record_opportunity(self.root,dict(reversed(list(data.items()))))
  self.assertEqual(a,b);self.assertEqual((self.root/'state/intelligence.db').read_bytes(),before)
  self.assertIsNone(a['gap_id']);self.assertEqual(a['adoption_effect'],'NONE');self.assertEqual(a['usage_effect'],'NONE')
  self.assertEqual(list_opportunities(self.root)['items'][0]['opportunity_id'],a['opportunity_id'])
  self.assertEqual(list_opportunities(self.root)['items'][0]['capability_type'],'ADDITIVE')
 def test_new_revision_retains_old_observation_and_deduplicates_same_workflow(self):
  a=record_opportunity(self.root,opportunity());new=opportunity();new['source']['revision']='c'*40
  new['observed_at']='2026-10-05T10:00:00Z';b=record_opportunity(self.root,new)
  self.assertEqual(a['opportunity_id'],b['opportunity_id']);self.assertNotEqual(a['evidence_digest'],b['evidence_digest'])
  self.assertEqual(len(list((self.root/'state/opportunities').glob('*.json'))),2)
  self.assertEqual(list_opportunities(self.root)['items'][0]['source']['revision'],'c'*40)
 def test_non_repository_method_and_no_action_are_supported_without_fake_implementation(self):
  data=opportunity();data['source']={'type':'RESEARCH','name':'Paper','url':'https://example.test/paper','revision':'v1'}
  data['output_kind']='METHOD';data['recommendation']='NO_ACTION';record_opportunity(self.root,data)
  self.assertEqual(list_opportunities(self.root)['items'],[])
  self.assertEqual(list_opportunities(self.root,include_no_action=True)['items'][0]['output_kind'],'METHOD')
 def test_high_risk_signal_remains_visible_but_does_not_grant_auto_trial(self):
  data=opportunity();data['risk']['tier']=3;record_opportunity(self.root,data)
  item=list_opportunities(self.root)['items'][0]
  self.assertEqual(item['next_action'],'HUMAN_REVIEW');self.assertFalse(item['runnable'])
 def test_stale_comparison_cannot_hide_a_permission_gate(self):
  from pti.storage import Database
  db=Database(self.root/'state/intelligence.db');db.initialize()
  entry=opportunity();entry['risk']['tier']=3;record_opportunity(self.root,entry)
  with db._connect() as c:
   c.execute("INSERT INTO methods(method_id,name,description) VALUES('new','new','reference')")
  item=list_opportunities(self.root)['items'][0]
  self.assertTrue(item['comparison_stale'])
  self.assertEqual(item['next_action'],'HUMAN_REVIEW')
  self.assertFalse(item['runnable'])
 def test_changed_profile_marks_comparison_stale_without_overwriting_history(self):
  from pti.storage import Database
  db=Database(self.root/'state/intelligence.db');db.initialize();a=record_opportunity(self.root,opportunity())
  with db._connect() as c:
   c.execute("INSERT INTO methods(method_id,name,description) VALUES('method:new','new','reference')")
  item=list_opportunities(self.root)['items'][0];self.assertTrue(item['comparison_stale'])
  old=json.loads((self.root/'state/opportunities'/ (a['evidence_digest']+'.json')).read_text(encoding='utf-8'))
  self.assertEqual(old,a)
 def test_protected_or_outside_intake_is_rejected_before_read(self):
  (self.root/'state').mkdir();protected=self.root/'private';protected.mkdir()
  (self.root/'state/protected_roots.local.json').write_text(json.dumps({'version':1,'protected_roots':[str(protected)]}))
  with self.assertRaises(ValueError):read_intake(self.root,protected/'secret.json')
  with self.assertRaises(ValueError):read_intake(self.root,self.root/'anything.json')
 def test_tampered_journal_is_reported_and_not_presented_as_available(self):
  a=record_opportunity(self.root,opportunity());p=self.root/'state/opportunities'/(a['evidence_digest']+'.json')
  p.write_text('{}',encoding='utf-8');result=list_opportunities(self.root)
  self.assertEqual(result['status'],'PARTIAL');self.assertEqual(result['items'],[]);self.assertTrue(result['errors'])
 def test_incomplete_or_hype_only_record_has_no_trial_recommendation(self):
  data=opportunity();data['personal_delta']['baseline']=''
  with self.assertRaises(ValueError):record_opportunity(self.root,data)

 def test_parameterized_sources_do_not_merge_different_research_items(self):
  one=opportunity();one['source'].update(type='RESEARCH',url='https://example.test/paper?id=1')
  two=copy.deepcopy(one);two['source']['url']='https://example.test/paper?id=2'
  a=record_opportunity(self.root,one);b=record_opportunity(self.root,two)
  self.assertNotEqual(a['opportunity_id'],b['opportunity_id'])
  data=opportunity();data['evidence']=[]
  with self.assertRaises(ValueError):record_opportunity(self.root,data)

 def test_invalid_record_types_are_diagnostic_without_breaking_projection(self):
  data=opportunity();data['recommendation']=[]
  with self.assertRaises(ValueError):record_opportunity(self.root,data)
  a=record_opportunity(self.root,opportunity())
  p=self.root/'state/opportunities'/(a['evidence_digest']+'.json')
  a['opportunity_id']=[];p.write_text(json.dumps(a),encoding='utf-8')
  result=list_opportunities(self.root)
  self.assertEqual(result['status'],'PARTIAL');self.assertEqual(result['items'],[])

if __name__=='__main__':unittest.main()
