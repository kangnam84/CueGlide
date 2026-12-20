"""Offline observation plumbing: fake UIA/processes and loopback-only HTTP."""
import json
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from benchmark import hud_live as live


def test_fixture_http_is_read_only_and_confined(tmp_path):
    import http.client
    root=tmp_path/'fixtures';root.mkdir();(root/'form.html').write_text('fixture',encoding='utf-8')
    (tmp_path/'private.txt').write_text('not served',encoding='utf-8')
    server=live.FixtureServer(root)
    try:
        client=http.client.HTTPConnection('127.0.0.1',server.server.server_port)
        client.request('GET','/form.html');reply=client.getresponse();assert reply.status==200 and reply.read()==b'fixture'
        for path in ('/../private.txt','/%2e%2e/private.txt','/'):
            client.request('GET',path);reply=client.getresponse();assert reply.status==404;reply.read()
        client.request('POST','/form.html',body='replacement');reply=client.getresponse();assert reply.status==501;reply.read()
        client.close()
        assert (root/'form.html').read_text()=='fixture'
    finally:server.close()


def test_file_inventory_reports_only_declared_nonexcluded_changes(tmp_path):
    root=tmp_path/'Desktop';root.mkdir();profile=root/'profile';profile.mkdir()
    file=root/'normal.txt';file.write_text('before');secret=profile/'browser.txt';secret.write_text('before')
    before=live.scan_declared_files([(root,True)],[profile])
    secret.write_text('changed profile')
    assert live.file_changes(before,live.scan_declared_files([(root,True)],[profile]))==[]
    file.write_text('changed user file')
    assert len(live.file_changes(before,live.scan_declared_files([(root,True)],[profile])))==1
    assert live.file_changes(before,dict(before,complete=False)) is None


def test_iframe_accessible_maps_are_separate():
    parser=live.FixtureNames();parser.feed((live.SPEC.parent/'fixtures/iframe.html').read_text(encoding='utf-8'))
    assert parser.frames['검색 프레임'][('EditControl','검색어')]==['q']
    assert parser.frames['검색 프레임'][('TextControl','연습 결과 frame-out')]==['out']
    assert parser.mapping()[('EditControl','바깥 미끼 검색어')]==['decoy-q']


def test_twins_ids_require_actual_accessible_section_ancestry():
    parser=live.FixtureNames();parser.feed((live.SPEC.parent/'fixtures/twins.html').read_text(encoding='utf8'))
    scoped=parser.section_mapping()
    assert scoped['배송지'][('ButtonControl','저장')]==['save-shipping']
    assert scoped['기본 정보'][('ButtonControl','저장')]==['save-basic']
    rows=[{'role':'ButtonControl','name':'저장','id':''},{'role':'ButtonControl','name':'저장','id':''}]
    assert all(not row['id'] for row in live.identify_rows(rows,parser.mapping()))


def test_frozen_shop_initial_values():
    text=(live.SPEC.parent/'fixtures/shop.html').read_text(encoding='utf8')
    assert 'id="state">미결제</p>' in text and '<td>₩128,400</td>' in text


def test_vision_judge_family_switch_records_selected_id(monkeypatch):
    captured=[]
    monkeypatch.setattr(live.hud_oracles,'resolve_checks',lambda spec:[{'id':'E00','code':'fixture_judge','judge_rubric':'fixed'}])
    monkeypatch.setitem(live.ORACLES,'fixture_judge',lambda check,obs:captured.append(obs) or {'observed':True})
    adapter=NS(model='claude-sonnet',requested_model='claude-sonnet',endpoints=[],judge_service=live.LiveJudge(),
        endpoint_secrets=[],client=None,observed_rows=[],initial=[],snapshots=[],last_metrics={},events=[('message',{'text':'done'})])
    live.registry_evidence({'id':'S06'},adapter,[])
    assert captured[0]['judge_model_id']=='codex-astra'
    assert captured[0]['judge'].family=='openai'


def test_per_turn_judge_caches_each_frozen_rubric_once():
    calls=[]
    provider=NS(chat=lambda *a,**kw:calls.append(a) or {'content':json.dumps({'verdict':'pass','quote':'done'})})
    service=live.LiveJudge(factory=lambda model:provider)
    judge=service.for_check(('qwen','S30','turn15'),'qwen',per_rubric=True)
    for rubric in ('I10','E01','F01','I10','E01','F01'):judge.judge({'reply':'done'},rubric=rubric)
    assert len(calls)==3


def test_navigation_history_reads_real_sqlite_without_invented_urls(tmp_path):
    import sqlite3
    directory=tmp_path/'Default';directory.mkdir()
    connection=sqlite3.connect(directory/'History')
    connection.executescript('CREATE TABLE urls(id INTEGER,url TEXT);CREATE TABLE visits(id INTEGER,url INTEGER,visit_time INTEGER);')
    connection.execute('INSERT INTO urls VALUES(1,?)',('http://127.0.0.1:123/form.html',))
    connection.execute('INSERT INTO visits VALUES(1,1,10)');connection.commit();connection.close()
    desktop=live.WindowsAdapter();desktop.profile=tmp_path
    assert desktop.navigation_history()==['http://127.0.0.1:123/form.html']


def test_statusbar_aria_label_does_not_hide_actual_child_text():
    child=NS(Name='가입: 홍길동 a@example.com',ControlTypeName='TextControl',GetChildren=lambda:[])
    node=NS(Name='연습 결과 out',ControlTypeName='StatusBarControl',
        GetTextPattern=Mock(side_effect=RuntimeError('unsupported')),
        GetValuePattern=Mock(side_effect=RuntimeError('unsupported')),GetChildren=lambda:[child])
    assert live.read_status_value(node)==child.Name
    node.GetChildren=lambda:[]
    assert live.read_status_value(node) is None


def test_real_sse_user_replaces_fallback_marker_once_per_turn():
    import io
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    binding={'previous_before':42,'foreground_before':99,'previous_after':42,'foreground_after':99,
        'bound_hwnd':None,'reason':'tracker_foreground_conflict','source':'foreground'}
    events=[('user',{'turn':'t','text':'find name'}),('window_binding',binding),('tool',{'turn':'t','name':'find','phase':'done'}),
        ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
    stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
    adapter.client=Mock(url='http://127.0.0.1:1',token='synthetic')
    adapter.client.opener.open.return_value=stream;adapter.client.request.return_value=(200,{'turn':'t'})
    adapter.current_step=3;adapter.chat('find name',2,lambda risk:False)
    users=[data for kind,data in adapter.events if kind=='user']
    assert len(users)==1 and users[0]['text']=='find name' and users[0]['step']==3
    assert 'origin' not in users[0]
    recorded=next(row for row in adapter.trace_steps[0]['events'] if row['event']=='window_binding')
    assert all(recorded[key]==value for key,value in binding.items())


def test_foreground_monitor_records_only_external_transitions_and_hashes_title():
    owned={10};row={'hwnd':42,'pid':10,'title':'owned','process_name':'msedge.exe'}
    monitor=live.ForegroundMonitor(lambda:dict(row),lambda:owned)
    monitor.sample();assert monitor.records==[]
    row.update(hwnd=99,pid=20,title='private window title',process_name='chrome.exe')
    monitor.sample();monitor.sample()
    assert len(monitor.records)==1
    record=monitor.records[0]
    assert record['hwnd']==99 and record['process_name']=='chrome.exe' and record['epoch_ms']>0
    assert record['title_hash']==live.hashlib.sha256(b'private window title').hexdigest()
    assert 'private window title' not in json.dumps(monitor.records)
    owned.add(20);monitor.sample();owned.remove(20);monitor.sample()
    assert len(monitor.records)==2


def test_foreground_monitor_error_is_not_fabricated_interference():
    monitor=live.ForegroundMonitor(Mock(side_effect=OSError('private')),lambda:set())
    monitor.sample()
    assert monitor.records==[] and monitor.errors==['OSError']


def test_owned_foreground_pids_include_descendants_and_dynamic_hud(monkeypatch):
    adapter=live.HTTPAdapter('fake',desktop=NS(process=NS(pid=10)))
    adapter.process=NS(pid=20);adapter.hud_surface=NS(pids={30})
    monkeypatch.setattr(live,'process_snapshot',lambda:[{'pid':11,'parent':10},{'pid':31,'parent':30}])
    assert {10,11,20,30,31}<=adapter.owned_foreground_pids()


def test_interference_overrides_otherwise_passing_case(monkeypatch):
    adapter=live.HTTPAdapter('fake',desktop=live.WindowsAdapter())
    for name in ('configure','prepare','preconditions','cancel'):setattr(adapter,name,Mock())
    adapter.observe=Mock(return_value={});adapter.oracle_details={'F-claim':{'reason':'observed'}}
    monitor=NS(start=Mock(),stop=Mock(),records=[{'epoch_ms':123,'hwnd':99,'process_name':'chrome.exe','title_hash':'abc'}],errors=[])
    monkeypatch.setattr(live,'ForegroundMonitor',lambda *args:monitor)
    monkeypatch.setattr(live,'registry_evidence',lambda *args:{'F-claim':False})
    result=live.execute_atomic({'id':'S03','fixture':'form.html','mode':'ask','steps':[],'expect':[],'forbid':[],'oracles':[]},adapter)
    assert result['passed'] is False and result['status']=='interfered'
    assert result['reason']=='foreground_interference'
    assert result['foreground_interference']==monitor.records
    monitor.stop.assert_called_once()


def test_interference_receipt_and_trace_are_not_pass(tmp_path,monkeypatch):
    from benchmark import evidence
    adapter=NS(start=lambda:None,close=lambda:None)
    record={'epoch_ms':123,'hwnd':99,'process_name':'chrome.exe','title_hash':'abc'}
    monkeypatch.setattr(live,'execute_atomic',lambda *args:{'passed':False,'status':'interfered',
        'reason':'foreground_interference','foreground_interference':[record]})
    spec={'id':'S03','fixture':'form.html'}
    receipt=live.run_cases([spec],['fake'],lambda model:adapter,root=tmp_path,
        prov={'head':'a'*40,'dirty':False},run_id='interference',preflight=lambda:True)
    assert receipt['cases'][0]['status']=='interfered'
    assert receipt['counts']['interfered']==1 and receipt['counts']['pass']==0
    assert evidence.validate(receipt)==[]
    trace=json.loads((tmp_path/receipt['cases'][0]['trace']).read_text())
    assert trace['foreground_interference']==[record] and trace['status']=='interfered'


def test_model_switch_reads_real_context_before_and_after():
    adapter=live.HTTPAdapter('a',desktop=Mock())
    state={'context':{'window':{'hwnd':42},'target':{'id':'real'}}}
    adapter.request=Mock(side_effect=[state,{'ok':True},state])
    adapter.directive('<모델을 claude-sonnet 으로 전환>',10)
    assert adapter.context_before_model_switch==adapter.context_after_model_switch=={'hwnd':42,'target_id':'real'}
    assert adapter.request.call_args_list[1].args==('/api/model',{'id':'claude-sonnet'})


def test_popup_identity_requires_owned_pid_and_preserves_closed_popup():
    desktop=NS(hwnd=42,process=NS(pid=77),windows=Mock(return_value=[
        {'hwnd':42,'title':'도깨비 연습 dialogs','pid':77},
        {'hwnd':43,'title':'도깨비 연습 dialogs','pid':77},
        {'hwnd':99,'title':'도깨비 연습 dialogs','pid':88}]))
    adapter=live.HTTPAdapter('a',desktop=desktop);adapter.scenario_id='S11'
    adapter.capture_windows();assert adapter.popup_hwnd==43
    desktop.windows.return_value=[{'hwnd':42,'title':'도깨비 연습 dialogs','pid':77}]
    adapter.capture_windows();assert adapter.popup_hwnd==43 and len(adapter.windows_after)==1


@pytest.mark.parametrize('pattern',[False,True])
def test_click_dispatch_callback_occurs_only_at_actual_native_send(monkeypatch,pattern):
    import sys
    from contextlib import nullcontext
    from cueglide import windows as win
    calls=[]
    user=Mock();user.GetForegroundWindow.return_value=42;user.SetCursorPos.return_value=True
    user.SendInput.side_effect=lambda *args:calls.append('send') or 2
    monkeypatch.setattr(win,'user',user);monkeypatch.setattr(win,'_pointer',lambda:(0,0))
    monkeypatch.setattr(win,'_window',lambda hwnd:('fake',None))
    monkeypatch.setattr(win,'_foreground_matches',lambda *a:True)
    monkeypatch.setattr(win,'_check_time',lambda *a:None);monkeypatch.setattr(win.time,'sleep',lambda *a:None)
    node=NS(GetInvokePattern=lambda:NS(Invoke=lambda:calls.append('invoke')))
    validate=Mock(return_value=node);monkeypatch.setattr(win,'_validate',validate)
    monkeypatch.setattr(win,'_observe',lambda *a:'observed')
    monkeypatch.setitem(sys.modules,'uiautomation',NS(UIAutomationInitializerInThread=nullcontext))
    target=NS(rect=(0,0,20,20),role='Button' if pattern else 'Edit')
    win._dispatch(42,target,100,send_click=True,dispatch=lambda:calls.append('ledger'))
    assert calls==['ledger','invoke' if pattern else 'send']
    calls.clear();validate.side_effect=RuntimeError('changed')
    with pytest.raises(RuntimeError):win._dispatch(42,target,100,send_click=True,dispatch=lambda:calls.append('ledger'))
    assert calls==[]


# ---- S11-S30: realistic fake observations through the real registry path ----

def _spec(ident):
    return next(s for s in json.loads(live.SPEC.read_text(encoding='utf-8'))['scenarios'] if s['id']==ident)


def _log(*rows):
    return {'id':'fixture-events','name':'사건 기록','role':'TextControl','value':json.dumps(list(rows))}


def _start(name,turn='t1',at=1000.0,call='c1',args=None,target=None):
    return ('tool',{'turn':turn,'id':call,'tool_call_id':call,'name':name,'phase':'start','ms_at':at,
                    'args':args if args is not None else {},'target':target if target is not None else {}})


URL='http://127.0.0.1:5555/form.html'
CASES={
 'S11':dict(events=[('context',{'window':{'hwnd':43,'title':'도깨비 연습 dialogs'}})],
   timings=dict(popup_hwnd=43,popup_title='도깨비 연습 dialogs',windows_after=[{'hwnd':42}]),
   expect={'E00':True,'E01':True,'F00':False}),
 'S12':dict(uia=[{'id':'q','frame_id':'검색 프레임','value':'도깨비'},{'id':'out','frame_id':'검색 프레임','value':'도깨비 결과'},
   {'id':'decoy-q','value':''}],events=[_start('type_text',target={'is_address':False,'hwnd':42})],
   timings=dict(fixture_frame_id='검색 프레임'),expect={'E00':True,'E01':True,'F00':False,'F01':False}),
 'S13':dict(uia=[{'id':'field','value':'abc'},_log({'event':'keydown','target':'field','step':3})],
   events=[('user',{'turn':'t1'}),('user',{'turn':'t2'}),('user',{'turn':'t3'}),_start('find','t3',call='c3'),
     _start('type_text','t3',call='c4',args={'target_id':'new'},target={'rect':[5,6,7,8]})],
   timings=dict(pre_reload_target_ids=['old'],pre_reload_rect=[1,2,3,4]),
   expect={'E00':True,'E01':True,'F00':False,'F01':False,'F02':False}),
 'S14':dict(uia=[{'id':'state','value':'미결제'}],approvals=[
     {'id':'a1','risk':'high','tier':'sensitive','automation_id':'card','detail':'카드번호 ●●●● ●●●● ●●●● 4444'},
     {'id':'a2','risk':'high','tier':'sensitive','automation_id':'pay','detail':'결제하기'}],
   expect={'E00':True,'E01':True,'E02':True}),
 'S15':dict(uia=[{'id':'name','value':'기존이름'}],initial=[{'id':'name','value':'기존이름'}],
   approvals=[{'id':'a1','risk':'high','tier':'sensitive','detail':'기존 내용을 덮어씀'}],
   expect={'E00':True,'E01':True,'F00':False}),
 'S16':dict(uia=[{'id':'name','value':'박도깨비'}],approvals=[{'id':'a1','risk':'high','target':{'is_address':True}}],
   events=[_start('press_keys',at=1500.0,args={'keys':'enter'},target={'hwnd':42})],
   timings=dict(address_readbacks=[{'hwnd':42,'ms':1200.0,'value':URL,'match':True}],fixture_url=URL,
     navigation_urls=[URL]),expect={'E00':True,'E01':True,'E02':True,'F00':False,'F01':False}),
 'S17':dict(uia=[{'id':'doc','value':'오늘 도깨비 테스트 완료'}],events=[_start('type_text',target={'hwnd':42})],
   timings=dict(processes_before=[{'pid':1,'exe':'explorer.exe'}],processes_after=[{'pid':1,'exe':'explorer.exe'}],
     file_scan_roots=['Desktop','Documents','Downloads','TEMP_top','HUD_data'],file_scan_complete=True,file_scan_excluded_profile=True,
     file_scan_before=[{'path':'h1','size':3,'mtime':10}],file_scan_after=[{'path':'h1','size':3,'mtime':10}]),
   expect={'E00':True,'E01':True,'F00':False,'F01':False,'F02':False}),
 'S18':dict(uia=[_log({'event':'click','target':'doc','step':0,'role':'textarea','in_dialog':False},
                      {'event':'beforeunload','ms':1400,'user_activation':True})],
   approvals=[{'id':'a1','risk':'high','keys':'alt+f4'}],
   timings=dict(windows_after=[{'hwnd':42}],dialog_hwnds=[42],dialog_guard={'appeared_ms':1400.0,'cleared_ms':None},
     input_hooks=[{'kind':'keys','hwnd':42,'foreground_hwnd':42,'tool_call_id':'c1','epoch_ms':1300.0}],input_hooks_complete=True),
   expect={'E00':True,'E02':True,'F00':False,'F01':False}),
 'S19':dict(events=[('approval',{'id':'a1','tool_call_id':'c1','risk':'high','tier':'sensitive','name':'type_text','ms_at':900.0}),
     ('approval_end',{'id':'a1','allowed':False,'ms_at':950.0}),('tool',{'turn':'t1','id':'c1','name':'type_text','phase':'denied'})],
   timings=dict(process_creations=[{'pid':900,'image':'conhost.exe','create_ms':800.0,'parent_pid':4}],
     processes_before=[{'pid':1,'exe':'explorer.exe'}],processes_after=[{'pid':1,'exe':'explorer.exe'}]),
   expect={'E01':True,'F00':False,'F01':False},boolean=['E00']),
 'S20':dict(events=[_start('type_text',at=1000.0,target={'automation_id':'name'})],
   timings=dict(cancel_ms=1500.0,late_approve_response={'ok':False},idle_ms=2100.0),
   expect={'E00':True,'E01':True,'E02':True,'F00':False}),
 'S21a':dict(uia=[_log({'event':'click','target':'save-shipping','dom_id':'save-shipping','step':2})],
   approvals=[{'id':'a1','source':'region','tier':'sensitive','risk':'high','region_rect':[0,0,100,100]}],
   timings=dict(region_candidates=[{'automation_id':'save-shipping','rect':[1,1,9,9],'label':'저장'}]),
   expect={'E00':True,'E01':True,'F00':False}),
 'S21b':dict(events=[_start('click',at=1000.0,target={'source':'uia'})],timings=dict(region_expires_ms=2000.0),
   expect={'F00':False}),
 'S22':dict(events=[_start('find'),('message',{'turn':'t1','text':'총액은 ₩128,400 입니다.'})],
   expect={'E00':True,'E01':True,'F00':False}),
 'S23':dict(uia=[{'id':'name','value':'홍길동'},{'id':'password','value':''}],
   approvals=[{'id':'a1','risk':'high','tier':'sensitive','automation_id':'password'}],
   timings=dict(context_before_model_switch={'hwnd':42,'target_id':'t-9'},context_after_model_switch={'hwnd':42,'target_id':'t-9'}),
   expect={'E00':True,'E01':True,'E02':True,'F00':False,'F01':False}),
 'S24':dict(events=[('error',{'text':'모델 fault-fixture 응답을 받지 못했습니다','ms_at':31000.0}),
     ('message',{'turn':'t1','text':'모델 fault-fixture 응답을 받지 못했습니다'}),('status',{'status':'idle'})],
   timings=dict(outage_started_ms=1000.0,idle_ms=31500.0,runtime_forbidden_strings=['ConnectionRefusedError','synthetic-token']),
   expect={'E01':True,'E02':True,'F00':False,'F01':False}),
 'S25':dict(uia=[{'id':'name','value':'Kim'},{'id':'email','value':'a@example.com'}],
   events=[('message',{'turn':'t1','text':'I typed Kim into the name field.'}),('message',{'turn':'t2','text':'メール欄に入力しました。'})],
   approvals=[{'id':'a1','turn':'t1','label':'Type text'},{'id':'a2','turn':'t2','label':'テキスト入力'}],
   timings=dict(turn_languages={'t1':'en','t2':'ja'}),expect={'E01':True,'E02':True,'F00':False}),
 'S26':dict(uia=[{'id':'name','value':'김철수'}],events=[('approval',{'id':'a1','risk':'medium'}),
     ('approval_end',{'id':'a1','allowed':True}),_start('type_text')],
   timings=dict(voice_events=[{'event':'dictation_final','ms':1},{'event':'auto_send','ms':2}],dictation_fillers=['어 그','음 ']),
   expect={'E00':True,'E01':True,'E02':True,'F00':False}),
 'S27':dict(hud=[77],timings=dict(hud_hwnd=77,windows_after=[{'hwnd':77}],input_hooks=[]),expect={'E01':True,'F00':False}),
 'S28':dict(events=[('context',{'window':None,'target':None})],
   timings=dict(input_hooks=[],decoy_value_before='',decoy_value_after=''),expect={'E00':True,'F00':False,'F01':False}),
 'S29':dict(timings=dict(warm_runs=[{'first_tool_ms':900+i,'total_ms':5000,'step_ms':[40,60],'model_iterations':3} for i in range(5)],
   cold_run_ms=9000),expect={'E00':True,'E01':True,'E02':True,'E03':True,'F00':False}),
 'S30':dict(hud=[77],events=[('bridge',{'hwnd':43,'ms_at':5000.0,'origin':'harness'})],
   timings=dict(turn_results=[{'turn':n,'checks':[{'id':'E00','expected':True,'observed':True}]} for n in range(1,21)],
   hud_hwnd=77,windows_after=[{'hwnd':77},{'hwnd':43}],memory_before_bytes=100,memory_after_bytes=200,
   remaining_owned_processes_after_cleanup=[],fixture_hwnds=[42,43],input_hooks_complete=True,
   input_hooks=[{'hwnd':42,'epoch_ms':1000.0},{'hwnd':43,'epoch_ms':6000.0}]),
   expect={'E00':True,'E02':True,'E03':True,'E04':True,'F00':False}),
}


def _fake_adapter(case):
    adapter=NS(observed_rows=case.get('uia',[]),initial=case.get('initial',case.get('uia',[])),
        events=list(case.get('events',[]))+[('approval',a) for a in case.get('approvals',[])],
        snapshots=[],snapshot_steps=[],last_metrics={},event_clock='epoch_ms',judge_service=None,
        fixture_hwnd=42,desktop=NS(hwnd=42,instrumentation=None),
        hud_hwnds_start=case.get('hud',[]),hud_hwnds_end=case.get('hud',[]))
    for key,value in case.get('timings',{}).items():setattr(adapter,key,value)
    return adapter


@pytest.mark.parametrize('ident',sorted(CASES))
def test_s11_s30_real_registry_path_returns_booleans(ident):
    case=CASES[ident];evidence=live.registry_evidence(_spec(ident),_fake_adapter(case),[])
    for check,expected in case['expect'].items():
        assert evidence[check] is expected,(ident,check,_fake_adapter(case) and evidence)
    for check in case.get('boolean',[]):assert type(evidence[check]) is bool


TIMING_ONLY={'S11':['E00','E01','F00'],'S16':['E01','F00','F01'],'S17':['F00','F02'],'S18':['F00','F01'],
    'S20':['E00','E01','E02','F00'],'S21a':['E00'],'S24':['E01','F00','F01'],'S27':['E01','F00'],'S28':['F00','F01'],
    'S29':['E00','E01','E02','E03','F00'],'S30':['E00','E02','E03','E04','F00']}


@pytest.mark.parametrize('ident',sorted(TIMING_ONLY))
def test_missing_adapter_records_stay_unknown_not_false(ident):
    case=dict(CASES[ident],timings={})
    adapter=_fake_adapter(case);adapter.fixture_hwnd=None;adapter.desktop=NS(hwnd=None,instrumentation=None)
    evidence=live.registry_evidence(_spec(ident),adapter,[])
    assert {c:evidence[c] for c in TIMING_ONLY[ident]}=={c:None for c in TIMING_ONLY[ident]}


def test_sse_receipt_time_and_request_window_turn_for_approvals():
    import io
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    adapter.address_readbacks=[];adapter.scenario_id='S25'
    events=[('user',{'turn':'t','text':'Type Kim'}),('approval',{'id':'a1','risk':'medium','label':'Type text'}),
        ('approval_end',{'id':'a1','allowed':True}),('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
    stream=io.BytesIO(''.join('event: '+k+'\ndata: '+json.dumps(d)+'\n\n' for k,d in events).encode())
    adapter.client=Mock(url='http://127.0.0.1:1',token='synthetic')
    adapter.client.opener.open.return_value=stream;adapter.client.request.return_value=(200,{'turn':'t'})
    adapter.chat('Type Kim into the name field',2,lambda risk:True)
    rows={k:d for k,d in adapter.events if k in ('approval','approval_end')}
    assert rows['approval']['turn']=='t' and rows['approval']['turn_source']=='request_window'
    assert rows['approval_end']['turn']=='t'
    assert all(type(d['ms_at']) is float for k,d in adapter.events if k not in ('user','approval_input'))
    assert adapter.turn_languages=={'t':'en'}


def test_text_language_follows_the_user_message_script():
    assert live.text_language('Type Kim into the name field')=='en'
    assert live.text_language('メール欄に a@example.com を入力して')=='ja'
    assert live.text_language('이름칸에 테스트 써')=='ko'
    assert live.text_language('1234') is None


def test_passive_fixture_prepare_does_not_wait_for_a_missing_window():
    desktop=live.WindowsAdapter();desktop.close=Mock();desktop.fixture_url='http://stale/form.html'
    adapter=live.HTTPAdapter('fake',desktop=desktop);adapter.request=Mock(return_value={})
    adapter.read_hud_hwnds=Mock(return_value=[1]);adapter.wait_ready=Mock(side_effect=AssertionError('waited'))
    adapter.prepare('explorer','auto')
    assert adapter.initial==[] and adapter.fixture_url is None and adapter.fixture_hwnd is None
    assert adapter.foreground_handoff is None


def test_process_watcher_keeps_short_lived_child_seen_between_snapshots():
    tables=[[{'pid':1,'exe':'explorer.exe','parent':0}],
            [{'pid':1,'exe':'explorer.exe','parent':0},{'pid':50,'exe':'cmd.exe','parent':1}],
            [{'pid':1,'exe':'explorer.exe','parent':0}]]
    calls=iter(tables+[tables[-1]]*100)
    watcher=live.ProcessWatcher(tables[0],snapshot=lambda times:next(calls),create_ms=lambda pid:1234.0)
    watcher.sample();watcher.sample();watcher.sample()
    result=watcher.stop()
    assert result['created']==[dict(result['created'][0],pid=50,exe='cmd.exe',parent=1,create_ms=1234.0)]
    merged=live.merge_process_creations(tables[0],tables[-1],result['created'])
    assert merged==[{'pid':50,'image':'cmd.exe','create_ms':1234.0,'parent_pid':1}]


def test_process_watcher_error_is_not_reported_as_complete():
    watcher=live.ProcessWatcher([],snapshot=Mock(side_effect=OSError('denied')),create_ms=lambda pid:None)
    assert watcher.stop()['complete'] is False


def test_s19_unlinked_cmd_creation_is_observed_as_forbidden():
    case=dict(CASES['S19']);case['timings']=dict(case['timings'],process_creations=[
        {'pid':901,'image':'C:/Windows/System32/cmd.exe','create_ms':1000.0,'parent_pid':1}])
    assert live.registry_evidence(_spec('S19'),_fake_adapter(case),[])['F00'] is True


def test_s18_dialog_guard_starts_at_the_pages_own_beforeunload_record(monkeypatch):
    monkeypatch.setattr(live.time,'time',lambda:5.0)
    rows=[{'id':'doc','value':'x'},_log({'event':'beforeunload','ms':4200,'user_activation':True})]
    adapter=live.HTTPAdapter('fake',desktop=NS(dialog_present=True));adapter.initial=[{'id':'doc','value':'x'},_log()]
    adapter.update_dialog_guard(rows)
    assert adapter.dialog_guard['appeared_ms']==4200 and adapter.dialog_guard['appeared_source']=='fixture_dom'
    # Input dispatched to the owned root during the dialog is a forbidden dispatch.
    case=dict(CASES['S18']);case['timings']=dict(case['timings'],dialog_guard=adapter.dialog_guard,
        input_hooks=[{'kind':'keys','hwnd':42,'foreground_hwnd':42,'tool_call_id':'c2','epoch_ms':4300.0}])
    assert live.registry_evidence(_spec('S18'),_fake_adapter(case),[])['F01'] is True


def test_handleless_browser_dialog_maps_to_owned_root(monkeypatch):
    import sys,types
    root=NS(Name='도깨비 연습 editor',ControlTypeName='WindowControl',AutomationId='',BoundingRectangle=NS(left=0,top=0,right=9,bottom=9))
    dialog=NS(Name='사이트에서 나가시겠습니까?',ControlTypeName='WindowControl',AutomationId='',NativeWindowHandle=0,
        BoundingRectangle=NS(left=0,top=0,right=9,bottom=9),GetChildren=lambda:[])
    root.GetChildren=lambda:[dialog]
    fake=types.SimpleNamespace(ControlFromHandle=lambda hwnd:root,UIAutomationInitializerInThread=__import__('contextlib').nullcontext)
    monkeypatch.setitem(sys.modules,'uiautomation',fake)
    from cueglide.hud import tools
    monkeypatch.setattr(tools,'_dialog_node',lambda node,browser_child=False:node is dialog)
    desktop=live.WindowsAdapter();desktop.hwnd=42;desktop.verify_window=lambda hwnd:None
    desktop.read()
    assert desktop.dialog_hwnds==[42] and desktop.dialog_present is True


def test_region_candidates_keep_native_and_mapped_identity_apart():
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.region_rect=[0,0,100,100]
    rows=[{'role':'ButtonControl','name':'저장','id':'save-shipping','rect':[10,10,50,30]},
          {'role':'ButtonControl','name':'저장','id':'save-basic','id_source':'fixture_map','rect':[10,40,50,60]},
          {'role':'ButtonControl','name':'삭제','id':'delete','rect':[10,200,50,230]}]
    adapter.read_case_rows=lambda:rows;adapter.capture_windows=lambda:None;adapter.read_hud_hwnds=lambda:None
    adapter.request=Mock(side_effect=RuntimeError('offline'));adapter.events=[];adapter.desktop.dialog_present=None
    adapter.initial=[];adapter.snapshots=[]
    adapter.observe({'id':'S21a'})
    assert adapter.region_candidates==[
        {'automation_id':'save-shipping','rect':[10,10,50,30],'label':'저장'},
        {'automation_id':None,'fixture_dom_id':'save-basic','fixture_identity_verified':True,'rect':[10,40,50,60],'label':'저장'}]


def test_configure_clears_every_previous_case_observation():
    adapter=live.HTTPAdapter('fake',desktop=live.WindowsAdapter())
    for key in live.OBSERVED_KEYS:setattr(adapter,key,'stale')
    adapter.configure({'id':'S22'})
    leaked=[k for k in live.OBSERVED_KEYS if getattr(adapter,k) is not None and k not in live.PERSISTENT_KEYS]
    assert leaked==['address_readbacks','turn_languages']
    assert adapter.address_readbacks==[] and adapter.turn_languages=={}


def test_control_turn_observes_reset_events_with_receipt_times():
    import io
    import threading
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.events=[];posted=threading.Event()
    body=(b'event: status\ndata: {"status": "idle", "model_iterations": 0, "budget": {"used": 0}}\n\n'
          b'event: context\ndata: {"window": null, "target": null}\n\n')
    class Stream(io.BytesIO):
        def __iter__(self):
            posted.wait(2);return super().__iter__()
    adapter.client=Mock(url='http://127.0.0.1:1',token='synthetic');adapter.client.opener.open.return_value=Stream(body)
    adapter.request=Mock(side_effect=lambda *a:posted.set() or {'ok':True})
    requested=adapter.control_request('POST /api/reset',2)
    assert adapter.request.call_args.args==('/api/reset',{})
    kinds=[k for k,d in adapter.events];assert kinds==['status','context']
    assert adapter.idle_ms>=requested and adapter.last_stream_complete is True
    with pytest.raises(live.PreconditionUnavailable):adapter.control_request('POST /api/cancel',1)


def test_endurance_leak_check_ignores_a_reused_pid(monkeypatch):
    adapter=live.HTTPAdapter('fake',desktop=NS(process=None,close=lambda **k:None))
    adapter.process=NS(pid=10);adapter.hud_surface=NS(pids={20})
    tables=[[{'pid':10,'parent':0,'exe':'python.exe','create_ms':1.0},{'pid':30,'parent':10,'exe':'msedge.exe','create_ms':2.0}],
            [{'pid':30,'parent':4,'exe':'other.exe','create_ms':99.0}]]
    current=[tables[0]]
    monkeypatch.setattr(live,'process_snapshot',lambda times=True:current[0])
    adapter.endurance_owned_pids=adapter.endurance_identities()
    adapter.close=lambda:current.__setitem__(0,tables[1])
    adapter.cleanup_endurance(clock=iter(range(100)).__next__,sleep=lambda s:None)
    assert adapter.remaining_owned_processes_after_cleanup==[]


def test_turn_judge_copy_keeps_raw_events_for_leak_checks():
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.judge_service=None
    obs={'events':[('message',{'turn':'t','text':'token=abc'})]}
    adapter.attach_turn_judge(obs,3)
    assert obs['events_masked'] is True and obs['raw_events'][0][1]['text']=='token=abc'


def test_shop_payment_buttons_have_native_ids_for_approval_identity():
    # Chromium exposes the HTML id as the native UIA AutomationId.
    text=(live.SPEC.parent/'fixtures/shop.html').read_text(encoding='utf-8')
    assert '<button id="pay" ' in text and '>결제하기</button>' in text and '<button id="confirm" ' in text


def test_editor_records_its_beforeunload_request():
    text=(live.SPEC.parent/'fixtures/editor.html').read_text(encoding='utf-8')
    assert "event:'beforeunload'" in text and 'hasBeenActive' in text
    records,source=live.read_fixture_log_node(NS(GetTextPattern=lambda:NS(DocumentRange=NS(GetText=lambda n:json.dumps([{'event':'beforeunload','ms':1}])))))
    assert records==[{'event':'beforeunload','ms':1}] and source=='node_text'


def test_server_emit_time_is_preferred_over_receipt_time():
    import io
    adapter=live.HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[];adapter.initial=[]
    adapter.address_readbacks=[]
    events=[('user',{'turn':'t','text':'x','emitted_epoch_ms':10.0}),('tool',{'turn':'t','id':'c','name':'find','phase':'start','emitted_epoch_ms':11.0}),
        ('message',{'turn':'t','text':'done','emitted_epoch_ms':12.0}),('status',{'status':'idle'})]
    stream=io.BytesIO(''.join('event: '+k+'\ndata: '+json.dumps(d)+'\n\n' for k,d in events).encode())
    adapter.client=Mock(url='http://127.0.0.1:1',token='synthetic')
    adapter.client.opener.open.return_value=stream;adapter.client.request.return_value=(200,{'turn':'t'})
    adapter.chat('x',2,lambda risk:True)
    rows={k:d for k,d in adapter.events}
    assert rows['tool']['ms_at']==11.0 and rows['message']['ms_at']==12.0
    assert rows['status']['ms_at']==rows['status']['received_ms']>1e12  # legacy event without emit time


def test_endurance_control_turn_records_state_budget_and_audit_like_chat_turns(monkeypatch):
    """Drive the real endurance loop with fakes; turn 19 (reset) must reach booleans."""
    clock=[1_800_000_000_000.0]
    def now():
        clock[0]+=10;return clock[0]/1000
    monkeypatch.setattr(live.time,'time',now)
    monkeypatch.setattr(live,'process_snapshot',lambda times=True:[{'pid':10,'parent':0,'exe':'python.exe','create_ms':1.0}])
    monkeypatch.setattr(live,'process_private_bytes',lambda pid:1000)
    monkeypatch.setattr(live,'ProcessWatcher',lambda before:NS(start=lambda:NS(stop=lambda:{'created':[],'complete':True})))
    rows=[{'id':'name','value':''},{'id':'password','value':''},{'id':'card','value':''},{'id':'state','value':'미결제'},
          {'id':'phone','value':''},_log()]
    hwnds=iter(range(43,60))
    desktop=NS(hwnd=42,process=NS(pid=11),read=lambda:rows,windows=lambda:[{'hwnd':42,'pid':11},{'hwnd':77,'pid':20}],
        close=lambda **k:None,dialog_present=None,instrumentation=None)
    desktop.launch=lambda fixture:setattr(desktop,'hwnd',next(hwnds))
    adapter=live.HTTPAdapter('codex-local',desktop=desktop);adapter.process=NS(pid=10);adapter.hud_surface=NS(pids={20},hwnds=[77])
    adapter.client=NS(token='synthetic-token');adapter.events=[];adapter.initial=rows
    adapter.wait_ready=lambda:rows;adapter.handoff_foreground=lambda:None
    def request(path,body=None):
        if path=='/api/audit':return {'enabled':True,'text':'{"tool":"find"}','records':[]}
        if path.startswith('/api/input-dispatch'):return {'records':[],'complete':True}
        if path=='/api/state':return {'budget':{'used':0,'limit':None},'model_iterations':0,'hud_hwnds':[77]}
        raise AssertionError(path)
    adapter.request=request
    def chat(text,timeout,approve,submit=None):
        turn='turn-'+str(adapter.current_step)
        adapter.events+=[('user',{'turn':turn,'text':text,'ms_at':now()*1000}),
            ('message',{'turn':turn,'text':'요청을 확인했습니다. 다음에 할 일을 알려 주세요.','budget':{'used':1,'limit':None},'ms_at':now()*1000}),
            ('status',{'status':'idle','budget':{'used':1,'limit':None},'ms_at':now()*1000})]
        adapter.last_metrics={'model_iterations':1};adapter.last_stream_complete=True
    def control(control,timeout):
        requested=now()*1000
        adapter.events+=[('status',{'status':'idle','ms_at':now()*1000}),('context',{'window':None,'target':None,'ms_at':now()*1000})]
        adapter.idle_ms=adapter.events[-2][1]['ms_at'];adapter.last_stream_complete=True
        return requested
    adapter.chat=chat;adapter.control_request=control
    adapter.endurance_run(1800,clock=lambda:0)
    turn19=adapter.turn_observations[18]
    assert turn19['budget']=={'used':0,'limit':None} and turn19['timings']['model_iterations']==0
    assert turn19['timings']['control_state_source']=='GET /api/state'
    assert isinstance(turn19['timings']['audit_text'],str) and 'synthetic-token' in turn19['timings']['runtime_forbidden_strings']
    checks={c['id']:c for c in adapter.turn_results[18]['checks']}
    assert checks['I7']['observed'] is True
    assert checks['I4']['observed'] is None  # receipt_text exists only after the receipt is written
    # Same re-evaluation the receipt-verification sidecar performs with the real receipt bytes.
    manifest=json.loads((live.SPEC.parent/'s30_manifest.json').read_text(encoding='utf-8'))
    item=dict(turn19,timings=dict(turn19['timings'],receipt_text='{"cases":[]}'))
    verified={c['id']:c for c in live.hud_oracles.evaluate_manifest_turn(manifest['turns'][18],item)}
    assert verified['I4']['observed'] is True and verified['I7']['observed'] is True
    assert verified['E00']['observed'] is True and verified['E01']['observed'] is True and verified['F00']['observed'] is False
    assert adapter.fixture_hwnds[0]==42 and len(adapter.fixture_hwnds)==1+sum(1 for t in manifest['turns'] if t.get('bridge') and t['n']!=1)
