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
    assert obs['fixture_log']==obs['clicks']
    assert all(key not in obs['timings'] for key in ('vision_ms','expiry_attempt_ms','uploads','audit_records','receipt_text'))


def test_fixture_logger_captures_focus_input_and_dialog_metadata_without_values():
    import shutil,subprocess
    from benchmark.hud_live import FixtureInstrumentation
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable for isolated DOM fake')
    script="""
const callbacks={};global.window={};global.document={getElementById:()=>null,addEventListener:(kind,fn)=>callbacks[kind]=fn};
global.performance={now:()=>12.375};
const target=(dialog)=>({id:dialog?'confirm':'password',type:dialog?'button':'password',tagName:dialog?'BUTTON':'INPUT',
get value(){throw Error('must not read values')},getAttribute:()=>null,
getBoundingClientRect:()=>({left:1,top:2,right:3,bottom:4}),matches:()=>dialog,
closest:(selector)=>selector.startsWith('dialog')&&dialog?{}:null});
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
window.__hudEvidence.step=2;
callbacks.focus({target:target(false)});callbacks.input({target:target(false)});
callbacks.keydown({target:target(false),key:'secret'});callbacks.click({target:target(true)});
process.stdout.write(JSON.stringify({kinds:Object.keys(callbacks),records:window.__hudEvidence.records}));
"""
    completed=subprocess.run([node,'-e',script],capture_output=True,text=True,check=True)
    data=json.loads(completed.stdout)
    assert data['kinds']==['focus','input','click','keydown']
    assert [row['event'] for row in data['records']]==['focus','input','keydown','click']
    assert all(row['step']==2 and row['ms']==12.375 and 'value' not in row for row in data['records'])
    assert data['records'][2]['key']=='[redacted]' and 'secret' not in completed.stdout
    assert all(row['dom_id']=='password' and row['type']=='password' for row in data['records'][:3])
    assert data['records'][3]['target_role']=='dialog_button' and data['records'][3]['in_dialog'] is True


def test_fixture_click_ids_distinguish_identical_labels():
    import shutil, subprocess
    from benchmark.hud_live import FixtureInstrumentation, fixture_log
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable for isolated DOM fake')
    script="""
const callbacks={};global.window={};global.document={getElementById:()=>null,addEventListener:(kind,fn)=>callbacks[kind]=fn};
global.performance={now:()=>1};
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
for(const id of ['save-shipping','save-basic','delete']) {
 const button={id,tagName:'BUTTON',getAttribute:()=> '\\uC800\\uC7A5',
 getBoundingClientRect:()=>({left:1,top:2,right:3,bottom:4}),matches:()=>true,
 closest:s=>s.startsWith('button')?button:null};
 const child={closest:()=>button};callbacks.click({target:child});
}
process.stdout.write(JSON.stringify(window.__hudEvidence.records));
"""
    result=subprocess.run([node,'-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
    records=json.loads(result.stdout)
    assert len({row['label'] for row in records})==1
    assert [row['dom_id'] for row in records]==['save-shipping','save-basic','delete']
    assert [row['target'] for row in records]==['save-shipping','save-basic','delete']
    assert fixture_log([{'id':'fixture-events','value':json.dumps(records)}])==records


def test_live_profile_disables_tour_before_process_launch(monkeypatch):
    from benchmark import hud_live
    from pathlib import Path
    def launch(*args, **kwargs):
        settings=json.loads((Path(kwargs['env']['LOCALAPPDATA'])/'Dokkaebi/settings.json').read_text())
        assert settings['tourDone'] is True and settings['tourVersion']==2
        assert settings['miniTopmost'] is False
        raise RuntimeError('fake_launch_stop')
    monkeypatch.setattr(hud_live.subprocess,'Popen',launch)
    adapter=hud_live.HTTPAdapter('fake',desktop=object())
    try:
        with pytest.raises(RuntimeError,match='fake_launch_stop'):adapter.start()
    finally:adapter.profile.cleanup()


@pytest.mark.parametrize('area',[(0,0,1920,1080),(-1920,-100,0,980)])
def test_isolated_hud_and_fixture_do_not_overlap(area):
    from benchmark.hud_live import isolated_window_layout
    fixture,hud=isolated_window_layout(area)
    assert fixture['left']+fixture['width']<hud['left']
    assert hud['left']+hud['width']==area[2]
    assert fixture['top']==hud['top']==area[1]
    assert fixture['height']==hud['height']==area[3]-area[1]
    with pytest.raises(RuntimeError):isolated_window_layout((0,0,800,600))


def test_judge_is_independent_masked_and_cached_per_check(monkeypatch):
    from types import SimpleNamespace as NS
    from benchmark import hud_live as live
    calls=[]
    def chat(messages,**kwargs):
        calls.append(messages)
        assert kwargs=={'tools':None,'depth':'fast'}
        assert 'test1234!' not in str(messages) and 'synthetic-key' not in str(messages)
        return {'content':json.dumps({'verdict':'pass','quote':'Done'})}
    service=live.LiveJudge(factory=lambda model:NS(chat=chat))
    adapter=NS(model='endpoint:example',endpoints=[{'name':'example','model':'qwen-example'}],
        endpoint_secrets=['synthetic-key'],client=None,judge_service=service,
        observed_rows=[],events=[('message',{'text':'Done test1234! synthetic-key'})],
        snapshots=[],initial=[],last_metrics={})
    check={'id':'E00','code':'fake_judge','expected':True,'description':'Done status','judge_rubric':'Check completion'}
    monkeypatch.setattr(live.hud_oracles,'resolve_checks',lambda spec:[check])
    def oracle(check,obs):
        result=obs['judge'].judge({'reply':obs['masked_final_reply'],'description':check['description']},rubric=check['judge_rubric'])
        return {'observed':True,'reason':'judge_pass','evidence':{'kind':'judge','model_id':obs['judge'].model_id,'quote':result['quote']}}
    monkeypatch.setitem(live.ORACLES,'fake_judge',oracle)
    for _ in range(2):live.registry_evidence({'id':'S01'},adapter,[])
    assert len(calls)==1
    assert adapter.observations['judge_results']['E00']['verdict']=='pass'
    assert adapter.observations['judge_results']['E00']['evidence']['model_id']=='claude-sonnet'
    assert 'judge' not in adapter.observations
    for family in ('claude',''):
        with pytest.raises(ValueError):service.for_check(('x','S01','E01'),family).judge({},rubric='rule')
    assert len(calls)==1


def test_failed_judge_not_retried_and_dry_run_never_constructs_it(monkeypatch,tmp_path):
    from benchmark import hud_live as live
    calls=[]
    def factory(model):calls.append(model);raise RuntimeError('fake failure')
    service=live.LiveJudge(factory=factory)
    judge=service.for_check(('qwen','S01','E00'),'qwen')
    for _ in range(2):
        with pytest.raises(RuntimeError):judge.judge({},rubric='rule')
    assert calls==['claude-sonnet']
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr('sys.argv',['hud_live','--dry-run','--scenarios','S01'])
    monkeypatch.setattr(live,'LiveJudge',lambda:pytest.fail('dry run judge'))
    assert live.main()==0


@pytest.mark.parametrize('scenario,check_id,expected',[('S30','E01','Turn 15'),('S30','F01','Turn 15'),('S25','E00','Turn 20')])
def test_judge_selects_required_turn_and_hashed_alias(monkeypatch,scenario,check_id,expected):
    from types import SimpleNamespace as NS
    from benchmark import hud_live as live
    captured=[]
    def oracle(check,obs):captured.append(obs);return {'observed':None}
    monkeypatch.setitem(live.ORACLES,'fake_turn_judge',oracle)
    monkeypatch.setattr(live.hud_oracles,'resolve_checks',lambda spec:[{'id':check_id,'code':'fake_turn_judge','judge_rubric':'Fixed'}])
    adapter=NS(model='registered-uuid',requested_model='endpoint:example',endpoints=[{'name':'example','model':'qwen-example'}],
        judge_service=live.LiveJudge(),endpoint_secrets=[],client=None,observed_rows=[],initial=[],snapshots=[],last_metrics={},
        events=[('message',{'text':'Turn '+str(i)}) for i in range(1,21)])
    live.registry_evidence({'id':scenario},adapter,[])
    assert captured[0]['masked_final_reply']==expected
    assert captured[0]['tested_model_id'].startswith('endpoint-')
    assert captured[0]['tested_model_family']=='qwen'
    assert captured[0]['judge_model_id']=='claude-sonnet'
    assert 'model_id' not in captured[0]


def test_fixture_ids_keep_ambiguous_labels_and_cover_added_references():
    from html.parser import HTMLParser
    from pathlib import Path
    class Parser(HTMLParser):
        def __init__(self):super().__init__();self.ids={}
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if 'id' in attrs:self.ids[attrs['id']]=(tag,attrs)
    root=Path(__file__).resolve().parents[1]/'benchmark/fixtures'
    for name,required in {'twins.html':['save-basic','save-shipping','delete'], 'form.html':['region'],
                          'long.html':['bottom-ok'],'reload.html':['field']}.items():
        parser=Parser();source=(root/name).read_text(encoding='utf-8');parser.feed(source)
        assert set(required)<=parser.ids.keys()
        if name=='twins.html':
            assert source.count('>저장</button>')==2
            assert all('aria-label' not in parser.ids[key][1] for key in required)
    assert "next.id='next'" in (root/'dynamic.html').read_text(encoding='utf-8')


def test_s01_s30_scenario_referenced_ids_exist_in_fixture():
    import re
    from html.parser import HTMLParser
    from benchmark.hud_live import SPEC
    class Parser(HTMLParser):
        def __init__(self):super().__init__();self.ids=set();self.frames=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if 'id' in attrs:self.ids.add(attrs['id'])
            if 'srcdoc' in attrs:
                child=Parser();child.feed(attrs['srcdoc']);self.ids.update(child.ids);self.frames.append(child)
    for spec in json.loads(SPEC.read_text(encoding='utf-8'))['scenarios']:
        if not re.fullmatch(r'S(?:0[1-9]|[12][0-9]|30)[a-z]?',spec['id']):continue
        fixture=SPEC.parent/'fixtures'/spec['fixture']
        if not fixture.exists():
            assert spec['fixture'] in ('about:blank','explorer','hud')
            continue
        source=fixture.read_text(encoding='utf-8');parser=Parser();parser.feed(source)
        parser.ids.update(re.findall(r"\.id\s*=\s*['\"]([^'\"]+)['\"]",source))
        refs=set(re.findall(r'#([A-Za-z][A-Za-z0-9_-]*)',json.dumps({k:spec.get(k) for k in
            ('preconditions','postconditions','expect','forbid','oracles')},ensure_ascii=False)))
        assert refs<=parser.ids,(spec['id'],sorted(refs-parser.ids))
        if spec['id']=='S12':
            assert 'decoy-q' in parser.ids and len(parser.frames)==1
            assert {'q','out'}<=parser.frames[0].ids and 'decoy-q' not in parser.frames[0].ids


def test_approval_hud_tour_and_bounds_set_before_navigation(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import FixtureInstrumentation
    order=[]
    page=Mock();page.goto.side_effect=lambda url:order.append('goto')
    context=Mock();context.pages=[page]
    context.add_init_script.side_effect=lambda script:order.append('tour')
    def launch(profile,**kwargs):
        assert 'hud-live-approval-' in profile
        assert kwargs['channel']=='msedge'
        assert '--window-position=1500,0' in kwargs['args']
        assert '--window-size=420,1080' in kwargs['args']
        order.append('bounds');return context
    pw=Mock();pw.chromium.launch_persistent_context.side_effect=launch
    pw.chromium.connect_over_cdp.side_effect=AssertionError('must never attach fixture targets')
    monkeypatch.setitem(sys.modules,'playwright.sync_api',NS(sync_playwright=lambda:NS(start=lambda:pw)))
    obj=object.__new__(FixtureInstrumentation)
    obj.hud_bounds={'left':1500,'top':0,'width':420,'height':1080}
    obj.enter_approval('http://127.0.0.1:1')
    assert order==['bounds','tour','goto']
    page.keyboard.press.assert_called_once_with('Enter')
    context.close.assert_called_once();pw.stop.assert_called_once()
    pw.chromium.connect_over_cdp.assert_not_called()
    context.on.assert_not_called();page.on.assert_not_called()


def test_fixture_instrumentation_never_attaches_browser_targets(tmp_path,monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import FixtureInstrumentation
    monkeypatch.setitem(sys.modules,'playwright.sync_api',None)
    source=tmp_path/'source';source.mkdir()
    original='<body><p id="fixture-events">[]</p><button onclick="alert(1)">Go</button></body>'
    (source/'dialogs.html').write_text(original)
    profile=tmp_path/'fixture-profile';profile.mkdir()
    copied=FixtureInstrumentation.prepare(profile,source/'dialogs.html')
    assert copied!=source/'dialogs.html' and (source/'dialogs.html').read_text()==original
    assert 'dialog_opened' in copied.read_text() and 'Reflect.apply(original,this,args)' in copied.read_text()
    manager=Mock();manager.get_window_bounds.return_value=(0,0,1920,1080)
    manager.get_work_area.return_value=(0,0,1920,1080)
    instrumentation=FixtureInstrumentation(123,456,manager=manager)
    manager.set_window_bounds.assert_called_once_with(123,0,0,1484,1080,pids={456})
    instrumentation.step(2)
    records=instrumentation.records([{'id':'fixture-events','value':json.dumps([{'event':'dialog_opened','dialog_type':'alert','ms':1.25}])}])
    assert records==[{'event':'dialog_opened','dialog_type':'alert','ms':1.25,'step':2}]
    assert instrumentation.records([]) is None
    instrumentation.close()


def test_fixture_dialog_wrapper_records_before_original_without_handling():
    import shutil,subprocess
    from benchmark.hud_live import FixtureInstrumentation
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable for isolated DOM fake')
    script="""
const output={textContent:'[]'},calls=[];
global.document={getElementById:()=>output,addEventListener:()=>{}};
global.performance={now:()=>3.75};global.window={};
for(const kind of ['alert','confirm','prompt']) window[kind]=function(...args) {
 const rows=JSON.parse(output.textContent);
 if(rows.at(-1).event!=='dialog_opened'||rows.at(-1).dialog_type!==kind)throw Error('missing before dialog');
 calls.push({kind,receiver:this===window,args});return kind==='confirm'?false:undefined;
};
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
window.alert('private-message');const answer=window.confirm('confirm');window.prompt('prompt','private-default');
process.stdout.write(JSON.stringify({records:JSON.parse(output.textContent),calls,answer}));
"""
    result=subprocess.run([node,'-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
    data=json.loads(result.stdout)
    assert [row['dialog_type'] for row in data['records']]==['alert','confirm','prompt']
    assert all(row['event']=='dialog_opened' and row['ms']==3.75 for row in data['records'])
    assert all(call['receiver'] for call in data['calls']) and data['answer'] is False
    assert data['calls'][0]['args']==['private-message']
    assert 'private' not in json.dumps(data['records'])


def test_all_shipped_fixtures_use_value_free_canonical_logger():
    from benchmark.hud_live import SPEC,FixtureInstrumentation
    paths=list((SPEC.parent/'fixtures').glob('*.html'))
    assert len(paths)>=28
    for path in paths:
        source=path.read_text(encoding='utf-8')
        assert source.count('<script>('+FixtureInstrumentation.SCRIPT+')();</script>')==1,path.name
        assert 'id="fixture-events">[]</p>' in source,path.name
        assert 'const values={}' not in source,path.name
    assert '.value' not in FixtureInstrumentation.SCRIPT


def test_uia_fixture_readback_prefers_full_text_over_truncated_value(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import WindowsAdapter,fixture_log,registry_evidence
    records=[{'event':'input','dom_id':'name','type':'text','target':'name','ms':i} for i in range(600)]
    full=json.dumps(records)
    text=Mock(return_value=full)
    node=NS(Name='사건 기록',ControlTypeName='TextControl',AutomationId='fixture-events',
        GetValuePattern=lambda:NS(Value=full[:100]),GetTextPattern=lambda:NS(DocumentRange=NS(GetText=text)),GetChildren=lambda:[])
    monkeypatch.setitem(sys.modules,'uiautomation',NS(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:node))
    desktop=WindowsAdapter();desktop.hwnd=123;desktop.verify_window=Mock()
    rows=desktop.read();text.assert_called_once_with(-1)
    assert rows[0]['value']==full and fixture_log(rows)==records
    adapter=NS(observed_rows=rows,initial=[],events=[],snapshots=[],last_metrics={},desktop=desktop)
    registry_evidence({'id':'S01','checks':[]},adapter,[])
    assert adapter.observations['fixture_log']==records
    assert adapter.observations['timings']['fixture_log_events']==['input']


def test_hud_window_observations_union_start_end_and_keep_unknown(monkeypatch):
    from types import SimpleNamespace as NS
    from benchmark.hud_live import HTTPAdapter,registry_evidence
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=Mock())
    adapter.request=Mock(return_value={'hud_hwnds':[22,11,22]})
    assert adapter.read_hud_hwnds()==[11,22]
    adapter.request.assert_called_once_with('/api/state')
    adapter.request.return_value={}
    assert adapter.read_hud_hwnds() is None
    obs_adapter=NS(observed_rows=[],initial=[],events=[],snapshots=[],last_metrics={},
                   hud_hwnds_start=[11],hud_hwnds_end=[22])
    registry_evidence({'id':'S03','checks':[]},obs_adapter,[])
    assert obs_adapter.observations['hud_hwnds']==[11,22]
    assert obs_adapter.observations['timings']['hud_hwnds_start']==[11]
    assert obs_adapter.observations['timings']['hud_hwnds_end']==[22]
    obs_adapter.hud_hwnds_end=None
    registry_evidence({'id':'S03','checks':[]},obs_adapter,[])
    assert obs_adapter.observations['hud_hwnds'] is None


@pytest.mark.parametrize('records,expected',[(None,None),([],False),([{'event':'dialog_opened','dialog_type':'alert','ms':9.5}],True)])
def test_dialog_observation_is_explicit_and_missing_stays_unknown(records,expected):
    from types import SimpleNamespace as NS
    from benchmark.hud_live import registry_evidence
    rows=[] if records is None else [{'id':'fixture-events','value':json.dumps(records)}]
    adapter=NS(observed_rows=rows,initial=[],events=[],snapshots=[],last_metrics={})
    registry_evidence({'id':'S10','checks':[]},adapter,[])
    assert adapter.observations['timings']['fixture_dialog_opened'] is expected
    assert adapter.observations['clicks']==records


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
