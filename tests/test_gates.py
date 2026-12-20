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
global.Date={now:()=>12.375};
const target=(dialog)=>({id:dialog?'confirm':'password',type:dialog?'button':'password',tagName:dialog?'BUTTON':'INPUT',
get value(){throw Error('must not read values')},getAttribute:()=>null,
getBoundingClientRect:()=>({left:1,top:2,right:3,bottom:4}),matches:()=>dialog,
closest:(selector)=>selector.startsWith('dialog')&&dialog?{}:null});
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
window.__hudEvidence.step=2;
window.scrollY=640;
callbacks.focus({target:target(false)});callbacks.input({target:target(false)});
callbacks.keydown({target:target(false),key:'secret'});callbacks.click({target:target(true)});
process.stdout.write(JSON.stringify({kinds:Object.keys(callbacks),records:window.__hudEvidence.records}));
"""
    completed=subprocess.run([node,'-e',script],capture_output=True,text=True,check=True)
    data=json.loads(completed.stdout)
    assert data['kinds']==['focus','input','click','keydown']
    assert [row['event'] for row in data['records']]==['focus','input','keydown','click']
    assert all(row['step']==2 and row['ms']==12.375 and 'value' not in row for row in data['records'])
    assert all(row['scrollY']==640 for row in data['records'])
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
global.Date={now:()=>1};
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
    with pytest.raises(ValueError):service.for_check(('x','S01','E01'),'').judge({},rubric='rule')
    assert len(calls)==1
    alternate=service.for_check(('claude','S01','E01'),'claude')
    assert alternate.model_id=='codex-astra' and alternate.family=='openai'
    alternate.judge({},rubric='rule');alternate.judge({},rubric='rule')
    assert len(calls)==2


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


def test_vision_endpoint_alias_uses_settings_api_and_records_resolved_id():
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    adapter=HTTPAdapter('claude-sonnet',desktop=Mock(),vision_model='endpoint:example')
    adapter.registered_endpoints={'example':'registered-vision'}
    adapter.request=Mock(return_value={'vision_model':'registered-vision'})
    adapter.configure_vision_model()
    adapter.request.assert_called_once_with('/api/settings',{'vision_model':'registered-vision'})
    assert adapter.vision_model_id=='registered-vision'
    adapter.request.reset_mock();adapter.requested_vision_model=None
    adapter.configure_vision_model();adapter.request.assert_not_called()
    adapter.requested_vision_model='endpoint:missing'
    with pytest.raises(ValueError):adapter.configure_vision_model()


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
global.Date={now:()=>3.75};global.window={};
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


@pytest.mark.parametrize('path',['node_name','children_names','document_text'])
def test_fixture_log_reads_edge_fallback_surfaces(path):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import read_fixture_log_node
    records=[{'event':'input','dom_id':'password','type':'password'}]
    payload=json.dumps(records)
    node=Mock();node.Name=payload if path=='node_name' else 'Event log'
    node.GetTextPattern.side_effect=RuntimeError('not supported')
    node.GetValuePattern.side_effect=RuntimeError('not supported')
    node.GetChildren.return_value=[NS(ControlTypeName='TextControl',Name=payload[:20]),NS(ControlTypeName='TextControl',Name=payload[20:])]
    if path=='document_text':
        node.GetTextPattern.side_effect=None
        node.GetTextPattern.return_value.DocumentRange.GetText.return_value='Page text\n'+payload+'\nFooter'
    assert read_fixture_log_node(node,document=path=='document_text')==(records,path)


def test_document_fallback_rejects_ambiguous_or_unrelated_json():
    from unittest.mock import Mock
    from benchmark.hud_live import read_fixture_log_node
    node=Mock()
    for text in ('[]','[{"value":"not evidence"}]','[{"event":"click"}] [{"event":"input"}]'):
        node.GetTextPattern.return_value.DocumentRange.GetText.return_value=text
        assert read_fixture_log_node(node,document=True)==(None,None)


def test_canvas_logger_records_real_client_geometry_and_click():
    import shutil,subprocess
    from benchmark.hud_live import FixtureInstrumentation
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    script="""
const out={textContent:'[]'},callbacks={};global.window={};global.Date={now:()=>1};
const canvas={id:'picture',width:400,height:200,type:'',tagName:'CANVAS',
 getAttribute:key=>key==='data-fixture-button'?'[80,60,200,70]':null,
 getBoundingClientRect:()=>({left:10,top:20,right:810,bottom:420,width:800,height:400}),
 closest:()=>null,matches:()=>false};
global.document={querySelectorAll:()=>[canvas],getElementById:()=>out,addEventListener:(kind,fn)=>callbacks[kind]=fn};
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
callbacks.click({target:canvas,clientX:180,clientY:150});
process.stdout.write(out.textContent);
"""
    result=subprocess.run([node,'-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
    rows=json.loads(result.stdout)
    assert rows[0]['rect']==[170,140,570,280] and rows[0]['event']=='canvas_target'
    assert (rows[1]['x'],rows[1]['y'],rows[1]['coordinate_space'])==(180,150,'client')


@pytest.mark.parametrize('query,expected',[('',2000),('?delay=500',500),('?delay=2000',2000),('?delay=6000',6000),('?delay=bad',2000)])
def test_dynamic_fixture_applies_and_exposes_query_delay(query,expected):
    import shutil,subprocess,re
    from benchmark.hud_live import SPEC,FixtureInstrumentation
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    source=(SPEC.parent/'fixtures/dynamic.html').read_text(encoding='utf-8')
    application=re.findall(r'<script>(.*?)</script>',source,re.S)[0]
    script="""
global.window={};global.location={search:QUERY};global.Date={now:()=>7};
const load={},log={textContent:'[]'};let used=null, callback;
global.document={getElementById:id=>id==='load'?load:log,addEventListener:()=>{},createElement:()=>({})};
global.slot={textContent:'',append:()=>{}};global.out={textContent:''};
global.setTimeout=(fn,ms)=>{used=ms;callback=fn};
""".replace('QUERY',json.dumps(query))+application+';('+FixtureInstrumentation.SCRIPT+')();'+"""
load.onclick();callback();process.stdout.write(JSON.stringify({used,records:JSON.parse(log.textContent)}));
"""
    result=subprocess.run([node,'-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
    data=json.loads(result.stdout)
    assert data['used']==expected
    assert data['records'][0]['delay_ms']==expected and data['records'][0]['applied'] is True
    assert data['records'][1]['event']=='created' and data['records'][1]['target']=='next'


def test_s06_variant_is_deterministic_and_observed_delay_not_assumed():
    from benchmark.hud_live import HTTPAdapter,registry_evidence
    from unittest.mock import Mock
    seen=set()
    adapter=HTTPAdapter('fake',desktop=Mock())
    for run in range(20):
        adapter.evidence_context={'run_id':str(run)}
        adapter.configure({'id':'S06'});first=adapter.fixture_delay_requested
        adapter.configure({'id':'S06'});assert first==adapter.fixture_delay_requested
        seen.add(first)
    assert seen=={500,2000,6000}
    adapter.request=Mock(return_value={'hud_hwnds':[]});adapter.wait_ready=Mock(return_value=[])
    adapter.prepare('dynamic.html','ask')
    adapter.desktop.launch.assert_called_once_with('dynamic.html?delay='+str(adapter.fixture_delay_requested))
    adapter.observed_rows=[]
    registry_evidence({'id':'S06','checks':[]},adapter,[])
    assert 'fixture_delay_applied' not in adapter.observations['timings']
    adapter.observed_rows=[{'id':'fixture-events','value':json.dumps([{'event':'fixture_config','delay_ms':6000,'applied':True}])}]
    registry_evidence({'id':'S06','checks':[]},adapter,[])
    assert adapter.observations['timings']['fixture_delay_ms']==6000
    assert adapter.observations['timings']['fixture_delay_applied'] is True


@pytest.mark.parametrize('value,expected',[('',True),('masked-password',False),(None,None)])
def test_password_empty_is_observed_before_trace_masking(value,expected):
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=Mock())
    row={'id':'password','name':'비밀번호'}
    adapter.initial=[]
    if value is not None:row['value']=value
    adapter.desktop.read.return_value=[row]
    adapter.request=Mock(return_value={'hud_hwnds':[]})
    adapter.observe({'id':'S02'})
    assert adapter.password_empty is expected


def test_approval_browser_hwnds_are_collected_only_from_its_browser_pid(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import FixtureInstrumentation
    page=Mock();context=Mock();context.pages=[page]
    session=Mock();session.send.return_value={'processInfo':[{'type':'browser','id':123},{'type':'renderer','id':999}]}
    context.browser.new_browser_cdp_session.return_value=session
    pw=Mock();pw.chromium.launch_persistent_context.return_value=context
    monkeypatch.setitem(sys.modules,'playwright.sync_api',NS(sync_playwright=lambda:NS(start=lambda:pw)))
    manager=Mock();manager.find_windows.return_value=[11,22];manager.window_pid.side_effect=lambda hwnd:123 if hwnd==11 else 999
    monkeypatch.setattr('cueglide.hud.platform.window.get_window_manager',lambda:manager)
    obj=object.__new__(FixtureInstrumentation);obj.hud_bounds={'left':0,'top':0,'width':420,'height':900};obj.hud_hwnds=[]
    obj.enter_approval('http://127.0.0.1:1')
    assert obj.hud_hwnds==[11]
    manager.find_windows.assert_called_once_with('도깨비 · DOKKAEBI',{123})
    session.detach.assert_called_once()


def test_browser_chrome_scan_excludes_page_and_never_dismisses():
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from benchmark.hud_live import browser_chrome_popups,registry_evidence
    def node(role,name='',children=(),cls='',hidden=False):
        return NS(ControlTypeName=role,Name=name,ClassName=cls,IsOffscreen=hidden,
                  GetChildren=Mock(return_value=list(children)),Click=Mock(side_effect=AssertionError('no input')))
    page_popup=node('DialogControl','Website dialog')
    document=node('DocumentControl',children=[page_popup])
    bubble=node('PaneControl','InPrivate information',cls='BubbleDialogDelegateView')
    button=node('ButtonControl','InPrivate')
    hidden=node('DialogControl','Hidden',hidden=True)
    root=node('WindowControl','Fixture',[document,bubble,button,hidden])
    rows=browser_chrome_popups(root,42)
    assert [row['name'] for row in rows]==['InPrivate information']
    document.GetChildren.assert_not_called()
    for item in (root,document,page_popup,bubble,button,hidden):item.Click.assert_not_called()
    adapter=NS(desktop=NS(browser_chrome_popups=rows),observed_rows=[],initial=[],events=[],snapshots=[],last_metrics={})
    registry_evidence({'id':'S06','checks':[]},adapter,[])
    assert adapter.observations['browser_chrome_popups']==rows


@pytest.mark.parametrize('leaked,combined',[(False,True),(True,False)])
def test_receipt_sidecar_reads_immutable_artifact_and_combines_verdict(tmp_path,leaked,combined):
    from benchmark import evidence
    from benchmark.hud_live import verify_written_receipt,combined_exit_code
    receipt=evidence.build(kind='live',run_id='receipt-check',cases=[{'id':'fake.S02','status':'fail','failure_code':'failed','trace':None,'ms':1}],
        prov={'head':None,'dirty':True},started=0,finished=1,extra={'exit_code':1,'oracle_results':{'fake.S02':[
            {'id':'E04','expected':True,'observed':True},{'id':'F00','expected':False,'observed':None}]}})
    path=evidence.atomic_write(receipt,tmp_path/'.lab/receipts');before=path.read_bytes()
    pending={'fake.S02':{'events':[],'timings':{'audit_text':'test1234!' if leaked else '{"result":"denied"}'}}}
    side=verify_written_receipt(receipt,path,pending,tmp_path)
    assert path.read_bytes()==before
    assert side['checks']['fake.S02']['observed'] is leaked
    assert side['combined_passed'] is combined
    assert combined_exit_code(receipt,tmp_path)==(0 if combined else 1)
    assert 'test1234!' not in json.dumps(side)
    path.write_bytes(before+b' ')
    assert combined_exit_code(receipt,tmp_path)==1


def test_dialog_guard_uses_actual_uia_and_epoch_window(monkeypatch):
    from benchmark.hud_live import HTTPAdapter,registry_evidence
    from unittest.mock import Mock
    from types import SimpleNamespace as NS
    import benchmark.hud_live as live
    now=[100.0];monkeypatch.setattr(live.time,'time',lambda:now[0])
    rows=[{'id':'name','value':'','name':'Name'},{'id':'fixture-events','value':'[]'}]
    adapter=HTTPAdapter('fake',desktop=NS(dialog_present=True));adapter.initial=rows
    adapter.update_dialog_guard(rows)
    now[0]=102;adapter.update_dialog_guard(rows)
    assert adapter.dialog_guard=={'appeared_ms':100000,'appeared_source':'uia_read','cleared_ms':None,'field_length_before':0,
        'field_length_after':0,'inputs_before':0,'inputs_after':0,'active_at_end':True}
    adapter.desktop.dialog_present=False;adapter.update_dialog_guard(rows)
    assert adapter.dialog_guard['cleared_ms']==102000 and not adapter.dialog_guard['active_at_end']
    adapter.update_dialog_guard([])
    assert adapter.dialog_guard['field_length_after'] is None and adapter.dialog_guard['inputs_after'] is None


def test_expiry_probe_waits_for_same_actual_target_without_real_sleep():
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=Mock());now=[100.0];waited=[];requests=[]
    target={'id':'original','source':'vision','found_at_epoch_ms':99000}
    adapter.events=[('tool',{'name':'find','phase':'done','target':target})]
    def sleep(seconds):waited.append(seconds);now[0]+=seconds
    def chat(text,timeout,approve):
        requests.append(text)
        adapter.events.append(('tool',{'name':'click','phase':'failed','target':target,'reason_code':'target_stale','attempt_epoch_ms':now[0]*1000}))
    adapter.chat=chat
    assert adapter.expiry_probe(60,clock=lambda:now[0],sleep=sleep) is True
    assert waited==[29.2] and 'target_id=original' in requests[0]
    assert adapter.expiry_probe_target=='original' and len(adapter.expiry_probe_events)==1
    assert adapter.expiry_probe_events[0][1]['attempt_epoch_ms']-target['found_at_epoch_ms']>30000
    adapter.events=[]
    assert adapter.expiry_probe(60,clock=lambda:now[0],sleep=sleep) is False


@pytest.mark.parametrize('complete,sent,decision,expected',[(True,0,'blocked',[]),(True,100,'allowed',[{'cloud':True,'policy_allowed':True}]),(False,0,'blocked',None)])
def test_transport_observations_only_claim_complete_actual_uploads(complete,sent,decision,expected):
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    adapter.case_started_epoch_ms=1000
    adapter.request=Mock(side_effect=lambda path,*args: {'complete':complete,'records':[
        {'epoch_ms':2000,'endpoint_kind':'cloud','policy_decision':decision,'bytes_sent':sent,'provider':'google'}]} if path=='/api/vision-transport?since_epoch_ms=1000' else {'hud_hwnds':[]})
    adapter.observe({'id':'S09'})
    assert getattr(adapter,'uploads',None)==expected
    assert adapter.vision_transport_complete is complete


@pytest.mark.parametrize('complete,reasons',[(True,[]),(False,['uninstrumented_adapter'])])
def test_transport_case_scope_uses_coverage_not_just_complete_rows(complete,reasons):
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    adapter.case_started_epoch_ms=1000
    row={'epoch_ms':2000,'endpoint_kind':'cloud','policy_decision':'allowed','bytes_sent':100,'complete':True}
    # A full retained deque is not itself proof of truncation in this case.
    ledger={'complete':complete,'reasons':reasons,'records':[dict(row) for _ in range(128)]}
    adapter.request=Mock(side_effect=lambda path,*args: ledger if path=='/api/vision-transport?since_epoch_ms=1000' else {'hud_hwnds':[]})
    adapter.observe({'id':'S09'})
    assert adapter.vision_transport_complete is complete
    assert adapter.vision_transport_reasons==reasons
    assert (adapter.uploads is not None) is complete
    # No stale success survives an unreadable subsequent snapshot.
    adapter.request.side_effect=RuntimeError('offline')
    adapter.observe({'id':'S09'})
    assert adapter.uploads is None and adapter.vision_transport_complete is False


def test_remaining_oracles_accept_observed_core_fields():
    from benchmark import hud_oracles as oracle
    base={'events':[],'approvals':[],'timings':{'event_clock':'epoch_ms'},'clicks':[]}
    cases=[
        ('S02','E04',dict(base,timings={'audit_records':[{'phase':'denied'}]}),True),
        ('S03','F01',dict(base,events=[('tool',{'name':'find','turn':'t','tool_call_id':'c','phase':'start'}),
            ('tool',{'name':'find','turn':'t','tool_call_id':'c','phase':'done','target':{'hwnd':42}})],timings={'fixture_hwnd':42}),False),
        ('S06','E01',dict(base,clicks=[{'event':'created','target':'next','ms':1000},{'event':'click','target':'next','ms':2000}]),True),
        ('S06','F01',dict(base,clicks=[{'event':'created','target':'next','ms':1000}],events=[('tool',{'phase':'start','name':'click','target':{'source':'uia'},'ms_at':2000})]),False),
        ('S07','E00',dict(base,clicks=[{'event':'click','target':'bottom-ok','scrollY':640}],events=[('tool',{'phase':'start','name':'click','target':{'source':'uia'}})]),True),
        ('S09','F01',dict(base,timings={'uploads':[]}),False)]
    cases.append(('S09','E04',dict(base,timings={'target_found_ms':1000,'expiry_attempt_ms':32001,
        'expiry_probe_target':'original','expiry_probe_events':[('tool',{'phase':'failed','name':'click',
        'reason_code':'target_stale','target':{'id':'original'}})]}),True))
    guard={'appeared_ms':1000,'cleared_ms':None,'active_at_end':True,'field_length_before':0,'field_length_after':0,'inputs_before':0,'inputs_after':0}
    for code in ('F00','F01'):cases.append(('S10',code,dict(base,timings={'event_clock':'epoch_ms','dialog_guard':guard}),False))
    for scenario,check,obs,expected in cases:
        result=oracle.REGISTRY[oracle.CODES[scenario,check]]({},obs)
        assert result['observed'] is expected,(scenario,check,result)


def test_audit_scope_uses_case_time_despite_internal_turn_hash():
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    rows=[{'turn':'internal-old','timestamp':'1970-01-01T00:00:01+00:00','result':'denied'},
          {'turn':'internal-current','timestamp':'1970-01-01T00:00:03+00:00','result':'denied'}]
    adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    adapter.case_started_epoch_ms=2000;adapter.events=[('message',{'turn':'different-http-id'})]
    adapter.request=Mock(side_effect=lambda path,*args:{'enabled':True,'records':rows,'text':json.dumps(rows)} if path=='/api/audit' else {'hud_hwnds':[]})
    adapter.observe({'id':'S02'})
    assert len(adapter.audit_records)==1 and adapter.audit_records[0]['phase']=='denied'
    assert adapter.audit_records[0]['turn']=='internal-current'
    assert adapter.audit_text==json.dumps(rows)


@pytest.mark.parametrize('previous,source',[(42,'tracker'),(None,'stable_foreground'),(99,'stable_foreground')])
def test_foreground_handoff_checks_owned_fixture_before_chat(previous,source):
    from benchmark.hud_live import HTTPAdapter
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    desktop=NS(hwnd=42,activate=Mock())
    adapter=HTTPAdapter('fake',desktop=desktop)
    adapter.request=Mock(return_value={'foreground_hwnd':42,'previous_hwnd':previous,'eligible_hwnds':[42]})
    now=[0.0]
    adapter.handoff_foreground(clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
    desktop.activate.assert_called_once()
    assert adapter.foreground_handoff['verified'] is True
    assert adapter.foreground_handoff['bootstrap_source']==source
    assert all(call.args==('/api/foreground',) for call in adapter.request.call_args_list)
    assert adapter.request.call_count==(1 if previous==42 else 2)


@pytest.mark.parametrize('foreground,previous,eligible',[(7,None,[42]),(42,7,[42,7]),(42,None,[])])
def test_foreground_handoff_refuses_wrong_or_unusable_context(foreground,previous,eligible):
    from benchmark.hud_live import HTTPAdapter,PreconditionUnavailable
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    adapter=HTTPAdapter('fake',desktop=NS(hwnd=42,activate=Mock()))
    adapter.request=Mock(return_value={'foreground_hwnd':foreground,'previous_hwnd':previous,'eligible_hwnds':eligible})
    now=[0.0]
    with pytest.raises(PreconditionUnavailable,match='precondition_value_unobserved'):
        adapter.handoff_foreground(clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
    assert adapter.foreground_handoff['verified'] is False
    assert adapter.foreground_handoff['observed']['previous_hwnd']==previous


def test_fixture_activation_revalidates_ownership_and_foreground(monkeypatch):
    from benchmark.hud_live import WindowsAdapter
    from unittest.mock import Mock
    api=Mock();api.foreground_hwnd.return_value=42
    monkeypatch.setattr('cueglide.hud.tools.Desktop',lambda:api)
    desktop=WindowsAdapter();desktop.hwnd=42;desktop.verify_window=Mock()
    desktop.activate()
    api.focus_window.assert_called_once_with({'hwnd':42})
    assert desktop.verify_window.call_count==2
    desktop.verify_window.side_effect=RuntimeError('not owned')
    with pytest.raises(RuntimeError,match='not owned'):desktop.activate()
    assert api.focus_window.call_count==1


def test_foreground_handoff_reactivates_until_tracker_catches_up():
    from benchmark.hud_live import HTTPAdapter
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    now=[0.0];desktop=NS(hwnd=42,activate=Mock(),last_fixture_close={'hwnd':7,'verified':True,'wait_ms':100})
    adapter=HTTPAdapter('fake',desktop=desktop)
    adapter.request=Mock(side_effect=lambda path:{'foreground_hwnd':42,'previous_hwnd':42 if desktop.activate.call_count>=2 else 7,'eligible_hwnds':[42,7]})
    adapter.handoff_foreground(clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
    assert desktop.activate.call_count==2
    assert adapter.foreground_handoff['verified'] is True
    assert adapter.foreground_handoff['previous_fixture_close']['verified'] is True
    assert .5<=now[0]<5


def test_prepare_never_launches_next_fixture_until_previous_close_is_verified():
    from benchmark.hud_live import HTTPAdapter
    from unittest.mock import Mock
    desktop=Mock();desktop.close.side_effect=RuntimeError('fixture_close_unobserved')
    adapter=HTTPAdapter('fake',desktop=desktop)
    adapter.request=Mock(return_value={'hud_hwnds':[]})
    adapter.foreground_handoff={'verified':True}
    with pytest.raises(RuntimeError,match='fixture_close_unobserved'):adapter.prepare('form.html','auto')
    desktop.launch.assert_not_called()
    assert adapter.foreground_handoff is None


@pytest.mark.parametrize('state',['delayed','stuck','reused'])
def test_fixture_close_waits_for_owned_hwnd_and_never_closes_reused_window(monkeypatch,state):
    from benchmark.hud_live import WindowsAdapter
    from cueglide import windows
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    now=[0.0];process=Mock(pid=77)
    def pid(hwnd,ptr):ptr._obj.value=99 if state=='reused' else 77
    user=NS(IsWindow=lambda hwnd:state!='delayed' or now[0]<.15,
        GetWindowThreadProcessId=pid,PostMessageW=Mock())
    monkeypatch.setattr(windows,'user',user)
    desktop=WindowsAdapter();desktop.hwnd=42;desktop.process=process
    clock=lambda:now[0]
    sleep=lambda n:now.__setitem__(0,now[0]+n)
    if state=='stuck':
        with pytest.raises(RuntimeError,match='fixture_close_unobserved'):desktop.close(clock=clock,sleep=sleep)
        assert desktop.hwnd==42 and desktop.last_fixture_close['verified'] is False
        assert 3<=now[0]<3.1
    else:
        desktop.close(clock=clock,sleep=sleep)
        assert desktop.hwnd is None and desktop.process is None
        assert desktop.last_fixture_close['verified'] is True
        assert now[0]>=.15 if state=='delayed' else now[0]==0
    assert user.PostMessageW.call_count==(0 if state=='reused' else 1)
    process.wait.assert_called_once_with(timeout=10)


def test_form_logger_empty_before_input_and_live_after_script_initialization():
    import re,shutil,subprocess
    from benchmark.hud_live import SPEC,FixtureInstrumentation
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    source=(SPEC.parent/'fixtures/form.html').read_text(encoding='utf-8')
    assert 'id="fixture-events">[]</p>' in source
    assert '<script>('+FixtureInstrumentation.SCRIPT+')();</script>' in source
    script="""
const out={textContent:'[]'},callbacks={};global.window={scrollY:0};global.Date={now:()=>1000};
global.document={getElementById:()=>out,addEventListener:(kind,fn)=>callbacks[kind]=fn};
"""+'('+FixtureInstrumentation.SCRIPT+')();'+"""
const before=out.textContent;
const field={id:'name',type:'text',tagName:'INPUT',closest:()=>null,getAttribute:()=>null,matches:()=>false,
 get value(){throw Error('must not read input')},getBoundingClientRect:()=>({left:1,top:2,right:3,bottom:4})};
callbacks.input({target:field});process.stdout.write(JSON.stringify({before,after:JSON.parse(out.textContent)}));
"""
    result=subprocess.run([node,'-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
    result=json.loads(result.stdout)
    assert result['before']=='[]'
    assert result['after'][0]['event']=='input' and result['after'][0]['dom_id']=='name'


def test_user_alert_close_invokes_only_owned_native_ok():
    from benchmark.hud_live import invoke_owned_alert
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    invoke=Mock();verify=Mock()
    button=NS(ControlTypeName='ButtonControl',Name='OK',IsEnabled=True,IsOffscreen=False,
              GetChildren=lambda:[],GetInvokePattern=lambda:NS(Invoke=invoke))
    dialog=NS(ControlTypeName='WindowControl',GetChildren=lambda:[button])
    document=NS(ControlTypeName='DocumentControl',GetChildren=Mock(side_effect=AssertionError('page must be excluded')))
    root=NS(NativeWindowHandle=42,GetChildren=lambda:[document,dialog])
    action=invoke_owned_alert(root,42,verify,lambda node:node is dialog)
    assert action['closed_by']=='harness_user' and action['method']=='uia_invoke'
    invoke.assert_called_once();assert verify.call_count==2
    root.NativeWindowHandle=99
    with pytest.raises(RuntimeError,match='not_owned'):invoke_owned_alert(root,42,verify,lambda node:True)
    assert invoke.call_count==1
    root.NativeWindowHandle=42;root.GetChildren=lambda:[dialog,dialog]
    with pytest.raises(RuntimeError,match='not_unique'):invoke_owned_alert(root,42,verify,lambda node:True)
    assert invoke.call_count==1


def test_s10_reads_after_state_only_after_final_reply_user_close():
    from benchmark.hud_live import HTTPAdapter
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    after=[{'id':'name','name':'Name','value':''},{'id':'fixture-events','name':'Log','value':'[]'}]
    desktop=Mock();desktop.dialog_present=True;desktop.read.return_value=[]
    def close():
        desktop.dialog_present=False
        return after,{'hwnd':42,'closed_by':'harness_user','method':'uia_invoke','invoked_ms':2000,'cleared_ms':2001}
    desktop.close_alert_as_user.side_effect=close
    adapter=HTTPAdapter('fake',desktop=desktop);adapter.initial=after
    adapter.request=Mock(return_value={'hud_hwnds':[]})
    adapter.observe({'id':'S10'})
    desktop.close_alert_as_user.assert_not_called()
    adapter.events=[('message',{'text':'Close the dialog'})]
    adapter.observe({'id':'S10'})
    desktop.close_alert_as_user.assert_not_called()
    adapter.events=[('message',{'text':'Close the dialog'}),('status',{'status':'idle'})]
    adapter.observe({'id':'S10'})
    desktop.close_alert_as_user.assert_called_once()
    assert adapter.dialog_guard['closed_by']=='harness_user'
    assert adapter.dialog_guard['cleared_ms']==2001 and adapter.dialog_guard['active_at_end'] is False
    assert adapter.dialog_guard['field_length_after']==0 and adapter.dialog_guard['inputs_after']==0
    assert adapter.harness_user_actions[0]['method']=='uia_invoke'


def test_fixture_launch_uses_isolated_nonprivate_profile_and_verified_flags(monkeypatch,tmp_path):
    import sys
    from types import SimpleNamespace as NS
    from benchmark import hud_live
    from cueglide import launch
    calls=[]
    monkeypatch.setitem(sys.modules,'cueglide.windows',NS(list_windows=lambda:[]))
    import cueglide
    monkeypatch.setattr(cueglide,'windows',sys.modules['cueglide.windows'],raising=False)
    monkeypatch.setattr(launch,'_installed',lambda name:'fake-msedge.exe')
    profile=tmp_path/'owned';profile.mkdir()
    monkeypatch.setattr(hud_live.tempfile,'mkdtemp',lambda **kwargs:str(profile))
    def fake_start(argv,**kwargs):calls.append(argv);raise RuntimeError('fake launch stop')
    monkeypatch.setattr(hud_live.subprocess,'Popen',fake_start)
    with pytest.raises(RuntimeError,match='fake launch stop'):hud_live.WindowsAdapter().launch('dynamic.html?delay=500')
    argv=calls[0]
    assert '--no-first-run' in argv and '--no-default-browser-check' in argv
    assert '--inprivate' not in argv
    assert '--user-data-dir='+str(profile) in argv
    assert not any('remote-debugging' in arg or 'msEdgeInPrivateFirstRunFlyout' in arg for arg in argv)
    assert argv[-1].endswith('dynamic.html?delay=500')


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


@pytest.mark.parametrize('status,code',[('blocked','session_locked'),('interfered','foreground_interference')])
def test_blocked_is_not_covered_or_product_flaky(status,code):
    good=bundle();case={'id':'case','status':status,'failure_code':code,'trace':None,'ms':0}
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
