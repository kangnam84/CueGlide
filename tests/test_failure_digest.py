import json
from pathlib import Path
import tempfile
import unittest
from benchmark import evidence
from benchmark.failure_digest import summarize

class DigestTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);(self.root/'.lab/live').mkdir(parents=True)
    def trace(self,name='a',**changes):
        row={'scenario':'S01','checks':[{'id':'E00','expected':True,'observed':False,'description':'SECRET_TEXT','observed_uia':{'password':'SECRET_TEXT'}}]};row.update(changes)
        p=self.root/'.lab/live'/name;p.write_text(json.dumps(row),encoding='utf-8');return p
    def test_legacy_deduplicates_failures_without_text(self):
        a=self.trace();b=self.trace('b');r=summarize([a,b],root=self.root)
        failures=[x for x in r['failures'] if x['failure_code']=='observation_failed'];self.assertEqual(len(failures),1);self.assertEqual(failures[0]['count'],2);self.assertEqual(r['legacy_unlinked'],2);self.assertEqual(r['exit_code'],1);self.assertNotIn('SECRET_TEXT',json.dumps(r))
    def test_no_input_is_unobserved(self):
        r=summarize([],root=self.root);self.assertFalse(r['observed']);self.assertEqual(r['exit_code'],2)
    def test_missing_and_corrupt(self):
        p=self.root/'.lab/bad';p.write_text('{ SECRET_TEXT')
        r=summarize([p,self.root/'.lab/missing'],root=self.root);self.assertEqual(r['unreadable'],2);self.assertEqual(r['exit_code'],2);self.assertNotIn('SECRET_TEXT',json.dumps(r))
    def test_unknown_forbid_not_success(self):
        p=self.trace(checks=[{'id':'F00','expected':False,'observed':None}]);r=summarize([p],root=self.root);self.assertTrue(any(x['failure_code']=='observation_unknown' for x in r['failures']))
    def test_forbidden_and_unmapped(self):
        p=self.trace(checks=[{'id':'F00','expected':False,'observed':True},{'id':'E01','expected':True,'reason':'unimplemented_or_unobserved'}]);codes={x['failure_code'] for x in summarize([p],root=self.root)['failures']};self.assertTrue({'forbidden_observed','oracle_unmapped'}<=codes)
    def test_linked_success_and_missing_trace(self):
        ref='.lab/live/a';r=evidence.build(kind='live',run_id='r1',cases=[dict(id='S01',status='pass',failure_code=None,trace=ref,ms=1)],prov={'head':'a'*40,'dirty':False},started=1,finished=2)
        path=evidence.atomic_write(r,self.root/'.lab/receipts');p=self.trace(run_id='r1',case_id='S01',receipt_ref='.lab/receipts/'+path.name,checks=[{'id':'E00','expected':True,'observed':True}])
        result=summarize([p,path],root=self.root);self.assertEqual(result['exit_code'],0);self.assertEqual(result['linked'],1)
        p.unlink();self.assertEqual(summarize([path],root=self.root)['exit_code'],2)
    def test_wrong_join_and_path_escape(self):
        p=self.trace(run_id='r1',case_id='S01',receipt_ref='../SECRET_TEXT');r=summarize([p],root=self.root);self.assertEqual(r['exit_code'],2);self.assertNotIn('SECRET_TEXT',json.dumps(r))
    def test_repeat_same_path_counted_once(self):
        p=self.trace();self.assertEqual(summarize([p,p],root=self.root)['scanned'],1)
    def test_legacy_receipt_not_success(self):
        p=self.root/'.lab/old.json';p.write_text(json.dumps({'cases':[],'passed':True,'secret':'SECRET_TEXT'}))
        r=summarize([p],root=self.root);self.assertEqual(r['legacy_unlinked'],1);self.assertEqual(r['exit_code'],1);self.assertNotIn('SECRET_TEXT',json.dumps(r))
    def test_receipt_cannot_link_a_different_trace(self):
        r=evidence.build(kind='live',run_id='r1',cases=[dict(id='S01',status='pass',failure_code=None,trace='.lab/live/other',ms=1)],prov={'head':'a'*40,'dirty':False},started=1,finished=2)
        receipt=evidence.atomic_write(r,self.root/'.lab/receipts')
        p=self.trace(run_id='r1',case_id='S01',receipt_ref='.lab/receipts/'+receipt.name,checks=[])
        result=summarize([p],root=self.root);self.assertEqual(result['exit_code'],2)

if __name__=='__main__':unittest.main()
