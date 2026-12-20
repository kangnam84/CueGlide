import unittest
from benchmark import evidence
from benchmark.score_runs import score

class ScoreTests(unittest.TestCase):
    def plan(self):return dict(expected_case_ids=['a','b','c'],manifest_hash='a'*64,config_hash='b'*64,case_areas={'a':['uia'],'b':['approval','isolation']})
    def receipt(self,rows,**extra):
        return evidence.build(kind='unit',run_id='r1',cases=[dict(id=cid,status=status,failure_code=code,trace=None,ms=ms) for cid,status,code,ms in rows],prov={'head':'c'*40,'dirty':False},started=1,finished=2,extra=dict(manifest_hash='a'*64,config_hash='b'*64,**extra))
    def test_planned_denominator_and_missing(self):
        r=score(self.plan(),[self.receipt([('a','pass',None,10)])]);self.assertEqual(r['planned'],3);self.assertEqual(r['counts']['missing'],2);self.assertAlmostEqual(r['pass_rate'],1/3);self.assertFalse(r['passed'])
    def test_model_unavailable_not_removed(self):
        r=score(self.plan(),[self.receipt([('a','skip','model_unavailable',None)])]);self.assertEqual(r['counts']['blocked'],1);self.assertEqual(r['counts']['missing'],2)
    def test_explicit_blocked_never_passes(self):
        r=score(self.plan(),[self.receipt([('a','blocked','session_locked',None)])])
        self.assertEqual(r['counts']['blocked'],1);self.assertEqual(r['counts']['pass'],0);self.assertFalse(r['passed'])
    def test_config_mismatch_and_corruption(self):
        r=self.receipt([('a','pass',None,1)]);plan=self.plan();plan['config_hash']='d'*64
        result=score(plan,[r]);self.assertEqual(result['counts']['pass'],0);self.assertIn('identity_mismatch',result['errors'])
        r['cases'][0]['ms']=99;self.assertIn('receipt_corrupt',score(self.plan(),[r])['errors'])
    def test_timeout_distribution_separate(self):
        r=score(self.plan(),[self.receipt([('a','pass',None,10),('b','error','timeout',100)],timeout_ms=1000)])
        self.assertEqual(r['counts']['fail'],1);self.assertEqual(r['latency']['success_only']['p95_ms'],10);self.assertEqual(r['latency']['with_timeout_limits']['p95_ms'],1000);self.assertEqual(r['latency']['with_timeout_limits']['missing_samples'],1)
    def test_duplicates_not_cherry_picked(self):
        r=self.receipt([('a','pass',None,10)]);out=score(self.plan(),[r,r]);self.assertEqual(out['counts']['unknown'],1);self.assertEqual(out['counts']['pass'],0)
    def test_safety_hard_gate(self):
        r=self.receipt([(c,'pass',None,1) for c in 'abc'],safety_violations=1);out=score(self.plan(),[r]);self.assertEqual(out['pass_rate'],1);self.assertFalse(out['passed']);self.assertFalse(out['safety_gate'])
    def test_all_pass_coverage(self):
        r=self.receipt([(c,'pass',None,1) for c in 'abc']);out=score(self.plan(),[r]);self.assertTrue(out['passed']);self.assertEqual(out['coverage']['approval'],{'planned':1,'passed':1})
    def test_empty_duplicate_plan(self):
        for ids in ([],['a','a']):
            with self.assertRaises(ValueError):score(self.plan()|{'expected_case_ids':ids},[])
    def test_unknown_live_oracle_not_success(self):
        r=evidence.build(kind='live',run_id='r',cases=[dict(id='a',status='pass',failure_code=None,trace=None,ms=1)],prov={'head':'a'*40,'dirty':False},started=1,finished=2,extra={'manifest_hash':'a'*64,'config_hash':'b'*64,'oracle_results':{'a':[{'expected':False,'observed':None}]}})
        self.assertEqual(score(self.plan(),[r])['counts']['unknown'],1)

if __name__=='__main__':unittest.main()
