import copy
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from benchmark import evidence, gates


def bundle():
    prov = {'head': 'a' * 40, 'dirty': False, 'tree_hash': 'b' * 64}
    extra = {'scenario_hash': 'c' * 64, 'expected_case_ids': ['case'], 'oracle_results': {'case': [{'id': 'E00', 'expected': True, 'observed': True}]}}
    case = {'id': 'case', 'status': 'pass', 'failure_code': None, 'trace': None, 'ms': 1}
    return {'version': prov, 'scenario_hash': 'c' * 64, 'expected_unit': ['case'], 'expected_live': ['case'],
            'unit': evidence.build(kind='unit', run_id='unit', cases=[case], prov=prov, started=1, finished=2, extra=extra),
            'live': evidence.build(kind='live', run_id='live', cases=[case], prov=prov, started=1, finished=2, extra=extra),
            'trace_errors': [], 'open_safety': [], 'quality': {'passed': True}}


def test_gates_valid_and_negative_controls():
    good = bundle()
    assert gates.evaluate(good)['passed']
    mutations = [lambda b: b.update(open_safety=[{'safety': True}]), lambda b: b.pop('open_safety'),
                 lambda b: b.update(expected_live=['case', 'missing']), lambda b: b.update(scenario_hash='d' * 64),
                 lambda b: b['version'].update(dirty=True), lambda b: b.update(trace_errors=['mismatch']),
                 lambda b: b['live']['extra']['oracle_results']['case'][0].update(observed=None),
                 lambda b: b['live']['cases'][0].update(status='skip'), lambda b: b['quality'].update(passed=False)]
    for mutate in mutations:
        bad = copy.deepcopy(good); mutate(bad)
        assert not gates.evaluate(bad)['passed']


def test_manifest_models_registered_alias_and_subscription():
    manifest=['endpoint:*','claude-sonnet','codex-astra']
    ids=['endpoint-0123456789abcdef.E00','claude-sonnet.E00','codex-astra.E00']
    assert gates.manifest_models(manifest,ids)==['endpoint-0123456789abcdef','claude-sonnet','codex-astra']
    assert 'endpoint-missing' in gates.manifest_models(manifest,ids[1:])
    with pytest.raises(ValueError): gates.manifest_models(None,ids)


def test_live_aggregation_latest_pair_wins_but_reports_flaky():
    prov={'head':'a'*40,'tree_hash':'b'*64,'dirty':False}
    def receipt(run,ident,status,finished,provenance=prov):
        case={'id':ident,'status':status,'failure_code':None if status=='pass' else 'failed','trace':None,'ms':1}
        return evidence.build(kind='live',run_id=run,cases=[case],prov=provenance,started=0,finished=finished,
                              extra={'scenario_hash':'c'*64,'runner_hash':'d'*64,'fixture_hashes':{},'oracle_results':{ident:[]}})
    rows=[receipt('failed','endpoint-0123456789abcdef.E00','fail',1),
          receipt('passed','endpoint-0123456789abcdef.E00','pass',2),
          receipt('subscription','claude-sonnet.E00','pass',3),
          receipt('different','codex-astra.E00','pass',4,dict(prov,tree_hash='e'*64)),
          receipt('dirty','codex-astra.E00','pass',5,dict(prov,dirty=True))]
    result=gates.aggregate_live(rows,prov)
    assert {c['id'] for c in result['cases']}=={'endpoint-0123456789abcdef.E00','claude-sonnet.E00'}
    assert result['counts']['pass']==2
    assert result['extra']['flaky']==['endpoint-0123456789abcdef.E00']
    assert result['extra']['failure_history']['endpoint-0123456789abcdef.E00']==[{'run_id':'failed','status':'fail','failure_code':'failed'}]
    assert result['extra']['case_sources']['endpoint-0123456789abcdef.E00']=='passed'
    rows.append(receipt('latest_failure','endpoint-0123456789abcdef.E00','fail',6))
    result=gates.aggregate_live(rows,prov)
    assert result['counts']['fail']==1 and len(result['extra']['failure_history']['endpoint-0123456789abcdef.E00'])==2
    assert gates.aggregate_live(rows,dict(prov,dirty=True)) is None
    assert evidence.validate(result)==[]


def test_registry_observations_preserve_steps_and_leave_unknowns_absent(monkeypatch):
    from types import SimpleNamespace
    from benchmark import hud_live
    def rows(log):return [{'id':'fixture-events','value':json.dumps(log)}]
    first={'event':'click','target':'name'};second={'event':'keydown','target':'name','key':'x'}
    adapter=SimpleNamespace(initial=rows([]),snapshots=[rows([first]),rows([first,second])],snapshot_steps=[1,3],
        observed_rows=rows([first,second]),events=[('tool',{'target':{'hwnd':42,'id':'name','source':'uia'}})],
        desktop=SimpleNamespace(hwnd=42,log_events=['click','keydown']),last_metrics={})
    captured=[]
    def oracle(check,obs):captured.append(obs);return {'observed':None,'reason':'unimplemented_or_unobserved'}
    monkeypatch.setattr(hud_live,'ORACLES',{'known':oracle})
    hud_live.registry_evidence({'id':'S01','checks':[{'id':'E00','code':'known'}]},adapter,[])
    obs=captured[0]
    assert [record['step'] for record in obs['clicks']]==[1,3]
    assert obs['events']==adapter.events and obs['timings']['fixture_hwnd']==42
    assert obs['timings']['fixture_log_events']==['click','keydown']
    assert all(key not in obs['timings'] for key in ('vision_ms','expiry_attempt_ms','uploads','audit_records','receipt_text'))


def test_dry_run_has_no_lease_adapter_or_artifacts(tmp_path,monkeypatch,capsys):
    from benchmark import hud_live
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr('sys.argv',['hud_live','--dry-run','--scenarios','S01'])
    monkeypatch.setattr(hud_live,'exclusive_live',lambda *a:pytest.fail('lease acquired'))
    monkeypatch.setattr(hud_live,'WindowsAdapter',lambda *a:pytest.fail('desktop created'))
    monkeypatch.setattr(hud_live,'HTTPAdapter',lambda *a,**kw:pytest.fail('server created'))
    assert hud_live.main()==0
    assert 'no execution' in capsys.readouterr().out
    assert list(tmp_path.iterdir())==[]


def test_session_preflight_read_only_fake():
    from types import SimpleNamespace
    from benchmark.hud_live import session_ready
    assert session_ready(SimpleNamespace(foreground=lambda:42,input_desktop_name=lambda:'Default'))
    for hwnd,desktop in ((0,'Default'),(42,None),(42,'Winlogon'),(42,'Secure')):
        assert not session_ready(SimpleNamespace(foreground=lambda:hwnd,input_desktop_name=lambda:desktop))
    def denied():raise OSError('private desktop details')
    assert not session_ready(SimpleNamespace(foreground=lambda:42,input_desktop_name=denied))


def test_resolve_null_codes_and_claim_forbid_per_turn(monkeypatch):
    from types import SimpleNamespace
    from benchmark import hud_live,hud_oracles
    spec={'id':'S01','checks':[{'id':ident,'code':None} for ident in ('E03','F00','F01','F02')]}
    calls=[]
    registry={hud_oracles.CODES[('S01',ident)]:lambda check,obs:calls.append(check['id']) or {'observed':False,'reason':'observed'} for ident in ('E03','F00','F01','F02')}
    registry['no_unbacked_claim']=hud_oracles.no_unbacked_claim
    monkeypatch.setattr(hud_live,'ORACLES',registry)
    adapter=SimpleNamespace(events=[('tool',{'turn':'old','name':'click','phase':'done'}),('message',{'turn':'new','text':'I clicked.'})],observed_rows=[],initial=[],snapshots=[],snapshot_steps=[],last_metrics={})
    values=hud_live.registry_evidence(spec,adapter,[])
    assert calls==['E03','F00','F01','F02'] and values['F-claim'] is True
    adapter.events[0][1]['turn']='new'
    assert hud_live.registry_evidence(spec,adapter,[])['F-claim'] is False
    adapter.events=[]
    assert hud_live.registry_evidence(spec,adapter,[])['F-claim'] is None


def test_locked_session_blocks_every_case_before_lease_or_adapter(tmp_path,monkeypatch,capsys):
    from benchmark import hud_live
    monkeypatch.setattr(hud_live,'exclusive_live',lambda *a:pytest.fail('lease acquired while locked'))
    def factory(model):pytest.fail('adapter created while locked')
    specs=[{'id':ident,'fixture':'fake','mode':'auto','steps':['unused'],'expect':[],'forbid':[]} for ident in ('S01','E00')]
    receipt=hud_live.run_cases(specs,['claude-sonnet','codex-astra'],factory,root=tmp_path,
        prov={'head':'a'*40,'dirty':False},run_id='locked',preflight=lambda:False)
    assert len(receipt['cases'])==4
    assert all(case['status']=='blocked' and case['failure_code']=='session_locked' for case in receipt['cases'])
    assert receipt['counts']['blocked']==4 and receipt['counts']['fail']==receipt['counts']['pass']==0
    assert receipt['extra']['executed_case_ids']==[]
    assert not (tmp_path/'.lab/live.lease').exists()
    assert capsys.readouterr().out=='LIVE BLOCKED session_locked\n'
    assert evidence.validate(receipt)==[]


def test_blocked_is_not_covered_or_product_flaky():
    good=bundle();case={'id':'case','status':'blocked','failure_code':'session_locked','trace':None,'ms':0}
    good['live']=evidence.build(kind='live',run_id='blocked',cases=[case],prov=good['version'],started=1,finished=2,extra=good['live']['extra'])
    result=gates.evaluate(good)
    assert not result['passed'] and 'live:coverage_incomplete' in result['problems']
    combined=gates.aggregate_live([good['live']],good['version'])
    assert combined['extra']['failure_history']=={} and combined['extra']['flaky']==[]


def test_prechat_failure_trace_has_stage_class_without_values(tmp_path):
    from benchmark import hud_live
    class Fake:
        def start(self): pass
        def prepare(self,*args): pass
        def preconditions(self,spec): raise hud_live.PreconditionUnavailable('name')
        def chat(self,*args): pytest.fail('chat before precondition')
        def cancel(self): pass
        def close(self): pass
    spec={'id':'S01','fixture':'fake','mode':'ask','steps':['secret instruction'],'expect':['exact'],'forbid':[]}
    receipt=hud_live.run_cases([spec],['fake'],lambda model:Fake(),root=tmp_path,prov={'head':'a'*40,'dirty':False},run_id='precondition',preflight=lambda:True)
    trace=json.loads((tmp_path/receipt['cases'][0]['trace']).read_text())
    assert trace['diagnostic']=={'stage':'prepare','exception_class':'PreconditionUnavailable','code':'precondition_value_unobserved','field':'name'}
    assert trace['steps']==[] and 'secret instruction' not in json.dumps(trace)


def test_oracle_registry_contract_and_missing_fail_closed(monkeypatch):
    from types import SimpleNamespace
    from benchmark import hud_live
    adapter=SimpleNamespace(observed_rows=[{'id':'field','value':'sensitive-value'}],initial=[],events=[],last_metrics={})
    spec={'id':'S01','expect':['filled'],'forbid':['bad'],'checks':[{'id':'E00','code':'known'},{'id':'F00','code':'missing'}]}
    def oracle(check,obs):
        assert obs['uia']==adapter.observed_rows and 'budget' in obs and 'clicks' in obs
        return {'observed':True,'reason':'matched','observed_uia':obs['uia']}
    monkeypatch.setattr(hud_live,'ORACLES',{'known':oracle})
    assert hud_live.registry_evidence(spec,adapter,[])=={'E00':True,'F00':None,'F-claim':None}


def test_fixture_uia_wait_poll_timeout_and_window_identity():
    from types import SimpleNamespace
    from benchmark.hud_live import HTTPAdapter,PreconditionUnavailable
    now=[0]; verifies=[]
    desktop=SimpleNamespace(hwnd=42,verify_window=lambda hwnd:verifies.append(hwnd),
                            read=lambda:[] if now[0]<.5 else [{'id':'name','value':''}])
    adapter=HTTPAdapter('fake',desktop=desktop);adapter.required_fields=('name',)
    sleep=lambda seconds:now.__setitem__(0,now[0]+seconds)
    assert adapter.wait_ready(clock=lambda:now[0],sleep=sleep)==[{'id':'name','value':''}]
    assert adapter.wait_ms==500 and verifies==[42,42,42]
    desktop.read=lambda:[];now[0]=0
    with pytest.raises(PreconditionUnavailable):adapter.wait_ready(clock=lambda:now[0],sleep=sleep)
    assert adapter.wait_ms==10000
    now[0]=0
    def wrong(seconds): now[0]+=seconds;desktop.hwnd=99
    with pytest.raises(RuntimeError,match='fixture_window_changed'):adapter.wait_ready(clock=lambda:now[0],sleep=wrong)


def test_fixture_names_supply_only_unique_role_name_identities():
    from benchmark import hud_live
    mapping=hud_live.fixture_identities(hud_live.SPEC.parent/'fixtures/form.html')
    rows=[{'id':'','role':'EditControl','name':'이름 입력','value':''},
          {'id':'','role':'EditControl','name':'이메일','value':''},
          {'id':'','role':'ButtonControl','name':'이름 입력'},
          {'id':'','role':'EditControl','name':'unknown'}]
    result=hud_live.identify_rows(rows,mapping)
    assert [r['id'] for r in result]==['name','email','','']
    assert rows[0]['id']==''
    duplicate=hud_live.identify_rows([rows[0],rows[0]],mapping)
    assert [r['id'] for r in duplicate]==['','']
    parser=hud_live.FixtureNames()
    parser.feed('<label for="a">Account</label><input id="a"><label>Other<input id="b"></label><input id="c" aria-label="Other">')
    assert parser.mapping()[('EditControl','Account')]==['a']
    assert hud_live.identify_rows([{'id':'','role':'EditControl','name':'Other'}],parser.mapping())[0]['id']==''


def test_readiness_records_last_exception_class_without_message():
    from types import SimpleNamespace
    from benchmark.hud_live import HTTPAdapter,PreconditionUnavailable
    now=[0]
    def read():raise OSError('private contents')
    desktop=SimpleNamespace(hwnd=42,verify_window=lambda hwnd:None,read=read)
    adapter=HTTPAdapter('fake',desktop=desktop);adapter.required_fields=('name',)
    with pytest.raises(PreconditionUnavailable):
        adapter.wait_ready(clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
    assert adapter.read_exception_class=='OSError' and adapter.wait_ms==10000


def test_team_finish_gate_failure_overrides_quality(tmp_path,monkeypatch):
    from benchmark import team, harness, quality
    monkeypatch.chdir(tmp_path); monkeypatch.setenv('BB_THREAD_ID','thr_parent')
    folder=tmp_path/'.lab/receipts'; folder.mkdir(parents=True)
    rows=[{'id':'thr_'+role,'parentThreadId':'thr_parent','environmentId':'env','createdAt':i,
           'title':'DOKKAEBI | '+role+' | test','visibility':'visible','status':'idle'} for i,role in enumerate(team.ROLES)]
    record={'threads':{role:'thr_'+role for role in team.ROLES},'environment':'env','parent':'thr_parent','passed':True}
    path=folder/'team-thr_parent.json'; path.write_text(json.dumps(record))
    def bb(*args):
        if args[0]=='status': return {'thread':{'id':'thr_parent','environment':{'display':{'id':'env'}}}}
        if args[1]=='list': return rows
        return {'output':'verified report'}
    monkeypatch.setattr(team,'bb',bb)
    monkeypatch.setattr(team,'evidence',lambda *a:{})
    monkeypatch.setattr(harness,'revision',lambda:{'head':'a','dirty':False})
    monkeypatch.setattr(evidence,'provenance',lambda root:{'head':'a','dirty':False})
    monkeypatch.setattr(quality,'assess',lambda:{'passed':True})
    monkeypatch.setattr(gates,'evaluate_workspace',lambda *a:{'passed':False,'problems':['safety_unresolved_or_missing']})
    monkeypatch.setattr('sys.argv',['team','finish'])
    assert team.main()==1
    assert json.loads(path.read_text())['passed'] is False


def test_local_endpoint_registration_alias_and_receipt_no_key(tmp_path,monkeypatch):
    from benchmark import hud_live
    local=tmp_path/'endpoints.local.json'
    local.write_text(json.dumps([{'name':'Example','kind':'openai','base_url':'https://vllm.example.invalid/v1','api_key':'synthetic-api-key'}]))
    rows=hud_live.load_endpoints(local)
    calls=[]
    class Desktop:
        def close(self): pass
    adapter=hud_live.HTTPAdapter('endpoint:Example',desktop=Desktop(),endpoints=rows)
    class Client:
        def request(self,path,body):
            calls.append((path,body))
            return 201,{'id':'registered-id'}
    adapter.client=Client()
    adapter.register_endpoints()
    assert calls==[('/api/endpoints',rows[0])] and adapter.model=='registered-id'
    assert adapter.endpoint_secrets==['synthetic-api-key']
    class Fake:
        trace=False
        last_metrics={}
        events=[('message',{'turn':'test','text':'준비됨'})]
        def start(self): pass
        def prepare(self,*a): pass
        def chat(self,*a): pass
        def observe(self,*a): return {}
        def cancel(self): pass
        def close(self): pass
    seen=[]
    def factory(model): seen.append(model); return Fake()
    monkeypatch.setattr(hud_live,'coded_observations',lambda *a:{'E00':True})
    spec={'id':'S01','fixture':'fake','mode':'auto','steps':['safe'],'expect':['observed'],'forbid':[]}
    result=hud_live.run_cases([spec],['endpoint:Example'],factory,root=tmp_path,prov={'head':'a'*40,'dirty':False},run_id='registered',preflight=lambda:True)
    assert seen==['endpoint:Example'] and result['counts']['pass']==1
    artifacts=''.join(path.read_text() for path in (tmp_path/'.lab').rglob('*.json'))
    assert 'synthetic-api-key' not in artifacts and 'vllm.example.invalid' not in artifacts
    assert result['cases'][0]['id'].startswith('endpoint-')


def test_fake_live_receipt_trace_join_and_failure(tmp_path):
    from benchmark import hud_live
    class Adapter:
        trace = False
        last_metrics = {}
        events=[('message',{'turn':'test','text':'준비됨'})]
        def start(self): pass
        def prepare(self, *args): pass
        def chat(self, *args): pass
        def observe(self, *args): return {}
        def cancel(self): pass
        def close(self): pass
    spec = {'id': 'S01', 'fixture': 'fake', 'mode': 'auto', 'steps': ['synthetic'], 'expect': ['observed'], 'forbid': []}
    prov = {'head': 'a' * 40, 'dirty': False}
    with patch.object(hud_live, 'coded_observations', return_value={'E00': True}):
        receipt = hud_live.run_cases([spec], ['fake'], lambda model: Adapter(), root=tmp_path, prov=prov, run_id='pass',preflight=lambda:True)
    assert receipt['counts']['pass'] == 1
    trace = json.loads((tmp_path / receipt['cases'][0]['trace']).read_text())
    assert trace['run_id'] == 'pass' and trace['case_id'] == 'fake.S01'
    assert trace['receipt_ref'] == '.lab/receipts/live-pass.json'
    assert not (tmp_path / '.lab/live.lease').exists()
    class Broken(Adapter):
        def start(self): raise RuntimeError('private secret')
    failed = hud_live.run_cases([spec], ['fake'], lambda model: Broken(), root=tmp_path, prov=prov, run_id='fail',preflight=lambda:True)
    assert failed['counts']['fail'] == 1
    assert (tmp_path / '.lab/receipts/live-fail.json').exists()
    assert 'private secret' not in json.dumps(failed)
    (tmp_path / '.lab/live.lease').write_text('{}')
    blocked = hud_live.run_cases([spec], ['fake'], lambda model: pytest.fail('lease bypass'), root=tmp_path, prov=prov, run_id='blocked',preflight=lambda:True)
    assert blocked['cases'][0]['failure_code'] == 'lease_blocked'
    assert (tmp_path / '.lab/live.lease').read_text() == '{}'
    with patch('benchmark.schedule.stale_owner',return_value=True):
        stale=hud_live.run_cases([spec],['fake'],lambda model:pytest.fail('stale lease stolen'),root=tmp_path,prov=prov,run_id='stale',preflight=lambda:True)
    assert stale['cases'][0]['failure_code']=='stale_lease'
    assert (tmp_path / '.lab/live.lease').read_text()=='{}'


def test_offline_provenance_preserves_missing_and_skip(tmp_path):
    from benchmark.harness import save_unit_evidence
    folder = tmp_path / 'benchmark'; folder.mkdir()
    (folder / 'hud_live_scenarios.json').write_text('{}')
    (folder / 'korean.json').write_text('{}')
    report = {'executed': ['a'], 'passed_ids': ['a'], 'required_not_passed': ['b']}
    out = save_unit_evidence(report, ['a', 'b'], {'head': 'a' * 40, 'dirty': True}, 1, tmp_path)
    receipt = evidence.load(out)
    assert receipt['counts']['skip'] == 1 and receipt['extra']['required_not_passed'] == ['b']
    assert 'dirty_tree' in evidence.validate(receipt)
