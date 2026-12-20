"""Offline contract tests; synthetic fixtures are not live defect evidence."""
import json
import tempfile
import unittest
from pathlib import Path
from benchmark.hud_compose import (compose,coverage,identify_manifest,run_and_shrink,
    shrink_failure,validate_regression,verify_regression)


class ManifestRegressions(unittest.TestCase):
    def setUp(self):
        self.scenarios=[{'id':f'S{i:02d}','fixture':'form.html','steps':['x']} for i in range(1,9)]
        self.manifest=compose(self.scenarios,5,42)

    def rows(self,manifest=None):
        m=manifest or self.manifest
        return [{'case_id':cid,'manifest_hash':m['manifest_hash'],'status':'pass'} for cid in m['expected_case_ids']]

    def test_determinism_and_contract_hash(self):
        self.assertEqual(self.manifest,compose(self.scenarios,5,42))
        self.assertNotEqual(self.manifest['manifest_id'],compose(self.scenarios,5,43)['manifest_id'])
        altered=json.loads(json.dumps(self.scenarios));altered[0]['steps']=['changed']
        self.assertNotEqual(self.manifest['scenario_hash'],compose(altered,5,42)['scenario_hash'])

    def test_missing_case_keeps_denominator(self):
        result=coverage(self.manifest,self.rows()[:-1])
        self.assertFalse(result['passed']);self.assertEqual(result['planned'],5)
        self.assertEqual(result['counts']['missing'],1)
        self.assertTrue(coverage(self.manifest,self.rows())['passed'])

    def test_unknown_blocked_failure_never_pass(self):
        for status in ('unknown','blocked','fail','missing'):
            rows=self.rows();rows[0]['status']=status
            self.assertFalse(coverage(self.manifest,rows)['passed'])

    def test_duplicate_foreign_and_tampered_rejected(self):
        for rows in (self.rows()+self.rows()[:1],self.rows()+[{'case_id':'other','manifest_hash':'x','status':'pass'}]):
            with self.assertRaises(ValueError):coverage(self.manifest,rows)
        forged=dict(self.manifest,expected_case_ids=[])
        with self.assertRaises(ValueError):coverage(forged,[])
        rows=self.rows();rows[0]['manifest_hash']='0'*64
        with self.assertRaises(ValueError):coverage(self.manifest,rows)

    def test_sample_gets_own_identity_and_denominator(self):
        sample=identify_manifest(dict(self.manifest,sessions=self.manifest['sessions'][:2],sample_count=2))
        self.assertNotEqual(sample['manifest_id'],self.manifest['manifest_id'])
        self.assertEqual(coverage(sample,self.rows(sample))['planned'],2)

    def test_id_only_fixtures_and_changed_failure_not_closed(self):
        for path in Path(__file__).parent.glob('synthetic-*.json'):
            data=validate_regression(json.loads(path.read_text(encoding='utf-8')))
            for response,status in ((data['failure_code'],'reproduced'),('DIFFERENT','changed_failure'),('','not_reproduced')):
                verdict=verify_regression(data,lambda c,s:response)
                self.assertEqual(verdict['status'],status);self.assertFalse(verdict['verified_closed'])

    def test_invalid_chain_rejected_before_replay(self):
        calls=[]
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):shrink_failure(['private prompt'],lambda c,s:calls.append(c),1,Path(folder))
        self.assertEqual(calls,[])

    def test_shrink_keeps_failure_and_atomic_id_only_result(self):
        with tempfile.TemporaryDirectory() as folder:
            replay=lambda c,s:'STALE_TARGET' if 'P1' in c and 'S13' in c else ''
            result=run_and_shrink(['S01','P1','S13','G01'],replay,101,Path(folder))
            self.assertEqual(result['minimal_chain'],['P1','S13'])
            data=json.loads((Path(folder)/'chain-101.json').read_text())
            validate_regression(data)
            self.assertEqual(data['failure_code'],'STALE_TARGET')
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_changed_failure_between_initial_run_and_shrink_rejected(self):
        answers=iter(['FIRST','SECOND'])
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):run_and_shrink(['S01','P1'],lambda c,s:next(answers),1,Path(folder))
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_free_text_failure_code_never_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):shrink_failure(['S01'],lambda c,s:'secret text',1,Path(folder))
            self.assertEqual(list(Path(folder).iterdir()),[])

if __name__=='__main__':unittest.main()
