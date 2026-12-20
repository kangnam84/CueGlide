import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from benchmark import evidence as e

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def receipt(self,**kw):
        args=dict(kind='unit',run_id='run-1',cases=[dict(id='case-1',status='pass',failure_code=None,trace=None,ms=4)],prov={'head':'a'*40,'dirty':False},started=1,finished=2)
        args.update(kw);return e.build(**args)
    def resign(self,r):
        r['digest']=hashlib.sha256(json.dumps({k:v for k,v in r.items() if k!='digest'},sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest();return r
    def test_roundtrip_atomic_and_idempotent(self):
        r=self.receipt();p=e.atomic_write(r,self.root);self.assertEqual(e.load(p),r);self.assertEqual(e.atomic_write(r,self.root),p)
    def test_conflicting_write_preserves_original(self):
        r=self.receipt();p=e.atomic_write(r,self.root);other=self.receipt(finished=3)
        with self.assertRaises(FileExistsError):e.atomic_write(other,self.root)
        self.assertEqual(e.load(p),r);self.assertFalse(list(self.root.glob('*.lock')))
    def test_replace_failure_cleans_temp(self):
        with patch('benchmark.evidence.os.replace',side_effect=OSError('fixture')):
            with self.assertRaises(OSError):e.atomic_write(self.receipt(),self.root)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_digest_tampering(self):
        r=self.receipt();r['cases'][0]['status']='fail';self.assertIn('digest_mismatch',e.validate(r))
        p=self.root/'bad.json';p.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'digest_mismatch'):e.load(p)
    def test_duplicate_and_coverage(self):
        r=self.receipt();r['cases']*=2;self.resign(r)
        self.assertIn('duplicate_case',e.validate(r));self.assertIn('missing_cases',e.validate(r,expected_cases={'absent'}));self.assertIn('unexpected_cases',e.validate(r,expected_cases={'absent'}))
    def test_unknown_null_missing_not_pass(self):
        for status in ('unknown',None,False,[],{}):
            r=self.receipt();r['cases'][0]['status']=status;self.resign(r)
            self.assertIn('unknown_status',e.validate(r))
        r=self.receipt();del r['cases'][0]['status'];self.resign(r);self.assertIn('unknown_status',e.validate(r))
    def test_paths(self):
        for trace in ('../secret','.lab/../secret','/tmp/secret','C:/secret','.lab\\file','.lab//file','.lab/a:stream'):
            r=self.receipt();r['cases'][0]['trace']=trace;self.resign(r)
            self.assertIn('trace_outside_root',e.validate(r,root=self.root))
        r=self.receipt();r['cases'][0]['trace']='.lab/trace.json';self.resign(r)
        self.assertIn('trace_missing',e.validate(r,root=self.root))
        (self.root/'.lab').mkdir();(self.root/'.lab/trace.json').write_text('{}')
        self.assertNotIn('trace_missing',e.validate(r,root=self.root))
    def test_symlink_escape(self):
        (self.root/'.lab').mkdir();outside=self.root/'outside';outside.write_text('private')
        try:(self.root/'.lab/link').symlink_to(outside)
        except OSError:self.skipTest('symlink privilege unavailable')
        r=self.receipt();r['cases'][0]['trace']='.lab/link';self.resign(r)
        self.assertIn('trace_outside_root',e.validate(r,root=self.root))
    def test_legacy_not_clean_and_no_raw_secrets(self):
        p=self.root/'v1.json';p.write_text(json.dumps({'passed':True,'head':'b'*40,'secret':'DO_NOT_ECHO','command':'curl example'}))
        r=e.load(p);self.assertEqual(r['provenance'],{'head':None,'dirty':True});self.assertIn('legacy_v1',e.validate(r));self.assertIn('dirty_tree',e.validate(r));self.assertNotIn('DO_NOT_ECHO',json.dumps(r))
    def test_corrupt_and_duplicate_json_no_echo(self):
        for data in ('{"secret":"DO_NOT_ECHO",','{"schema":2,"schema":2}','NaN','[]'):
            p=self.root/'bad';p.write_text(data)
            with self.assertRaises(ValueError) as caught:e.load(p)
            self.assertNotIn('DO_NOT_ECHO',str(caught.exception))
    def test_builder_copies_inputs_and_rejects_filename_traversal(self):
        cases=[dict(id='a',status='skip',failure_code=None,trace=None,ms=None)]
        r=self.receipt(cases=cases);cases[0]['status']='pass';self.assertEqual(r['cases'][0]['status'],'skip')
        with self.assertRaises(ValueError):self.receipt(run_id='../escape')
    def test_invalid_time_counts_boolean_ms(self):
        for field,value in [('finished',0),('started',True),('counts',{'pass':True,'fail':0,'skip':0,'error':0})]:
            r=self.receipt();r[field]=value;self.resign(r);self.assertIn('bad_schema',e.validate(r))
        r=self.receipt();r['cases'][0]['ms']=True;self.resign(r);self.assertIn('bad_schema',e.validate(r))
    def test_provenance_git_and_content_changes(self):
        (self.root/'cueglide').mkdir();f=self.root/'cueglide/a.py';f.write_text('one')
        names=b'cueglide/a.py\0';dirty=b''
        def fake_git(root,*args):
            if args[0]=='rev-parse':return b'a'*40
            if args[0]=='status':return dirty
            return names
        with patch('benchmark.evidence._git',side_effect=fake_git):
            first=e.provenance(self.root);self.assertFalse(first['dirty']);self.assertEqual(e.validate(self.receipt(prov=first),root=self.root),[])
            f.write_text('two');dirty=b' M cueglide/a.py';second=e.provenance(self.root);self.assertTrue(second['dirty']);self.assertNotEqual(first['tree_hash'],second['tree_hash'])
            (self.root/'benchmark').mkdir();(self.root/'benchmark/new.py').write_text('new');names+=b'benchmark/new.py\0';self.assertNotEqual(second['tree_hash'],e.provenance(self.root)['tree_hash'])
            stale=self.receipt(prov={'head':'b'*40,'dirty':False});self.assertIn('stale_head',e.validate(stale,root=self.root))
    def test_symlink_detection_without_os_privilege(self):
        (self.root/'.lab').mkdir();target=self.root/'.lab/trace';target.write_text('fixture')
        r=self.receipt();r['cases'][0]['trace']='.lab/trace';self.resign(r)
        original=Path.is_symlink
        with patch.object(Path,'is_symlink',lambda p: p==target or original(p)):
            self.assertIn('trace_outside_root',e.validate(r,root=self.root))
    def test_malformed_kind_returns_codes(self):
        r=self.receipt();r['kind']=[];self.resign(r);self.assertIn('bad_schema',e.validate(r))
    def test_nonrepo_fails_closed(self):
        p=e.provenance(self.root);self.assertIsNone(p['head']);self.assertTrue(p['dirty'])
    def test_blocked_requires_code_and_never_counts_as_pass(self):
        case=dict(id='locked',status='blocked',failure_code='session_locked',trace=None,ms=None)
        r=self.receipt(cases=[case])
        self.assertEqual(e.validate(r),[])
        self.assertEqual(r['counts'],{'pass':0,'fail':0,'skip':0,'error':0,'blocked':1,'interfered':0})
        self.assertEqual(e.load(e.atomic_write(r,self.root)),r)
        for code in (None,'',False):
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.receipt(cases=[dict(case,failure_code=code)])
        missing=dict(case);del missing['failure_code']
        with self.assertRaises(ValueError):self.receipt(cases=[missing])
    def test_old_v2_counts_and_digest_remain_unchanged(self):
        old=self.receipt();del old['counts']['blocked'];self.resign(old)
        before=copy.deepcopy(old)
        self.assertEqual(e.validate(old),[])
        path=e.atomic_write(old,self.root)
        self.assertEqual(e.load(path),before)
        self.assertEqual(old,before)
        self.assertNotIn('blocked',e.load(path)['counts'])
        changed=copy.deepcopy(old);changed['counts']['blocked']=0
        self.assertIn('digest_mismatch',e.validate(changed))
    def test_blocked_count_cannot_be_omitted_when_nonzero(self):
        r=self.receipt(cases=[dict(id='locked',status='blocked',failure_code='session_locked',trace=None,ms=None)])
        del r['counts']['blocked'];self.resign(r)
        self.assertIn('bad_schema',e.validate(r))
    def test_interfered_is_reported_separately_not_pass(self):
        cases=[dict(id='valid',status='pass',failure_code=None,trace=None,ms=1),
               dict(id='invalidated',status='interfered',failure_code='foreground_interference',trace=None,ms=2)]
        r=self.receipt(cases=cases)
        self.assertEqual(e.validate(r,expected_cases={'valid','invalidated'}),[])
        self.assertEqual(r['counts']['pass'],1)
        self.assertEqual(r['counts']['interfered'],1)
        self.assertEqual(sum(r['counts'].values()),2)
        self.assertEqual(e.load(e.atomic_write(r,self.root)),r)
    def test_interfered_defaults_zero(self):
        self.assertEqual(self.receipt()['counts']['interfered'],0)
    def test_old_v2_without_interfered_preserves_digest(self):
        for remove_blocked in (False,True):
            with self.subTest(remove_blocked=remove_blocked):
                old=self.receipt(run_id='old-'+str(remove_blocked))
                del old['counts']['interfered']
                if remove_blocked:del old['counts']['blocked']
                self.resign(old);before=copy.deepcopy(old)
                self.assertEqual(e.validate(old),[])
                loaded=e.load(e.atomic_write(old,self.root))
                self.assertEqual(loaded,before)
                self.assertEqual(old,before)
                self.assertNotIn('interfered',loaded['counts'])
    def test_interfered_nonzero_count_cannot_be_hidden(self):
        r=self.receipt(cases=[dict(id='invalidated',status='interfered',failure_code='foreground_interference',trace=None,ms=None)])
        del r['counts']['interfered'];self.resign(r)
        self.assertIn('bad_schema',e.validate(r))

if __name__=='__main__':unittest.main()
