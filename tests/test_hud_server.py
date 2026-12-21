import http.client
import json
import threading
import time
import pytest
from cueglide.hud.server import HUDServer


@pytest.fixture(autouse=True)
def isolated_model_storage(tmp_path, monkeypatch):
    """Never read credentials or refresh a catalogue in the real user profile."""
    from cueglide.hud import models
    home = tmp_path / 'model-home'
    home.mkdir()
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local-app-data'))
    monkeypatch.setattr(models, '_home', lambda: home)
    monkeypatch.setattr(models, '_catalog_cache', {})
    monkeypatch.setattr(models, '_registry_cache', {})
    monkeypatch.setattr(models, '_gemini_key', lambda: '')
    monkeypatch.delenv('DOKKAEBI_GEMINI_KEY', raising=False)
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)


def test_model_catalogue_storage_is_temporary(tmp_path, monkeypatch):
    from cueglide.hud import models
    assert models._home().is_relative_to(tmp_path)
    assert models._catalog_cache == {} and models._registry_cache == {}
    monkeypatch.setenv('DOKKAEBI_GEMINI_KEY', 'synthetic-key-not-to-use')
    assert models._gemini_key() == ''


def test_windows_snapshot_collects_final_target_elements_in_one_walk(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import Mock
    if sys.platform!='win32':pytest.skip('Windows structures')
    from cueglide import windows
    button=SimpleNamespace(IsPassword=False,ControlTypeName='ButtonControl',
        GetNextSiblingControl=Mock(return_value=None),GetFirstChildControl=Mock(return_value=None))
    combo=SimpleNamespace(IsPassword=False,ControlTypeName='ComboBoxControl',
        GetNextSiblingControl=Mock(return_value=button),GetFirstChildControl=Mock(return_value=None))
    root=SimpleNamespace(NativeWindowHandle=123,GetFirstChildControl=Mock(return_value=combo))
    auto=SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=Mock(return_value=root))
    monkeypatch.setitem(sys.modules,'uiautomation',auto)
    monkeypatch.setattr(windows,'_window',lambda hwnd:('identity',None))
    targets=[windows.ComboTarget('combo-key','Choice','ComboBox',(0,0,10,10),None,('Existing',)),
             windows.Target('button-key','Go','Button',(10,0,20,10))]
    target=Mock(side_effect=lambda node,*args,**kwargs:targets[0] if node is combo else targets[1])
    monkeypatch.setattr(windows,'_target',target)
    monkeypatch.setattr(windows,'_combo_aliases',lambda node,deadline:('New option',))
    elements={}
    returned=windows.snapshot(123,page=True,elements=elements)
    assert set(elements)=={item.key for item in returned}
    assert elements=={'combo-key':combo,'button-key':button}
    assert returned[0] is not targets[0] and returned[0].aliases==('Existing','New option')
    assert target.call_count==2
    root.GetFirstChildControl.assert_called_once()
    combo.GetFirstChildControl.assert_called_once()
    button.GetFirstChildControl.assert_called_once()
    assert windows.snapshot(123,page=True)==returned


@pytest.mark.parametrize('fallback', ['scroll', 'focus', 'legacy'])
def test_offscreen_document_target_scrolls_and_reverifies(monkeypatch, fallback):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    if sys.platform!='win32':pytest.skip('Windows structures')
    from cueglide import windows as win
    monkeypatch.setattr(win,'user',NS(MonitorFromPoint=lambda *args:1))
    document=NS(ControlTypeName='DocumentControl')
    node=NS(ControlTypeName='ButtonControl',IsPassword=False,IsOffscreen=True,
        IsEnabled=True,Name='Confirm',GetRuntimeId=lambda:[1,2],
        BoundingRectangle=win.w.RECT(0,1200,100,1240),GetParentControl=lambda:document)
    window=((7,8,'Fixture',(0,0,800,600),96),win.w.RECT(0,0,800,600))
    assert win._target(node,window,page=False) is None
    target=win._target(node,window,page=True)
    assert target.offscreen and target.runtime_id==(1,2)
    def reveal():
        node.IsOffscreen=False
        node.BoundingRectangle=win.w.RECT(0,100,100,140)
    node.GetScrollItemPattern=lambda:NS(ScrollIntoView=reveal) if fallback=='scroll' else None
    node.SetFocus=Mock(side_effect=reveal if fallback=='focus' else RuntimeError('not supported'))
    node.GetLegacyIAccessiblePattern=lambda:NS(Select=lambda flags:reveal())
    assert win.scroll_into_view(target,element=node)==(0,100,100,140)
    visible=win._target(node,window,page=True)
    assert not getattr(visible,'offscreen',False) and visible.key==target.key
    if fallback=='scroll':node.SetFocus.assert_not_called()
    node.IsOffscreen=True;node.IsEnabled=False
    assert win._target(node,window,page=True) is None
    with pytest.raises(RuntimeError):win.scroll_into_view(target,element=node)
    node.IsEnabled=True;node.IsPassword=True
    assert win._target(node,window,page=True) is None
    node.IsPassword=False;node.GetParentControl=lambda:NS(ControlTypeName='WindowControl')
    assert win._target(node,window,page=True) is None


def test_offscreen_scroll_rejects_missing_stale_or_unrevealed_node(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    if sys.platform!='win32':pytest.skip('Windows structures')
    from cueglide import windows as win
    target=win.ComboTarget('key','Confirm','Button',(0,0,0,0),offscreen=True,runtime_id=(1,))
    with pytest.raises(RuntimeError):win.scroll_into_view(target)
    node=NS(GetRuntimeId=lambda:[2],IsEnabled=True)
    with pytest.raises(RuntimeError):win.scroll_into_view(target,element=node)
    node.GetRuntimeId=lambda:[1]
    node.GetParentControl=lambda:NS(ControlTypeName='DocumentControl')
    node.GetScrollItemPattern=lambda:NS(ScrollIntoView=lambda:None)
    node.IsOffscreen=True;node.BoundingRectangle=win.w.RECT(0,0,0,0)
    with pytest.raises(RuntimeError,match='scroll_not_visible'):win.scroll_into_view(target,element=node)


class FakeAgent:
    mode = 'ask'
    def __init__(self):
        self.started = threading.Event()
        self.done = threading.Event()
    def state(self):
        return dict(mode=self.mode, status='idle', context={}, model=None, history=[])
    def chat(self, text):
        self.started.set()
        self.done.wait(5)
    def cancel(self):
        self.done.set()
    def approve(self, id, allow, scope="once"):
        return allow
    def reset(self):
        pass


@pytest.fixture
def server(tmp_path):
    from cueglide.hud.policy import Policy
    s = HUDServer(agent=FakeAgent(), policy=Policy(force_ask=False, allow_auto=True, audit=False), settings_path=tmp_path / "settings.json")
    s.refresh_models = lambda: []  # No real model discovery in HTTP unit tests.
    thread = threading.Thread(target=s.serve_forever, daemon=True)
    thread.start()
    yield s
    s.shutdown()
    s.server_close()
    thread.join(2)


def request(s, path, data=None, token=True, **headers):
    c = http.client.HTTPConnection('127.0.0.1', s.server_port, timeout=3)
    if token:
        headers['X-Dokkaebi-Token'] = s.token
    c.request('GET' if data is None else 'POST', path,
              None if data is None else json.dumps(data), headers)
    r = c.getresponse()
    result = r.status, json.loads(r.read())
    c.close()
    return result


def api(s, method, path, data=None):
    c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=3)
    c.request(method,path,None if data is None else json.dumps(data),{'X-Dokkaebi-Token':s.token})
    response=c.getresponse(); raw=response.read()
    result=response.status,json.loads(raw) if raw else None
    c.close(); return result


def test_endpoints_keys_validation_and_crud(server,monkeypatch):
    from cueglide.hud.secrets_store import MemorySecretsStore
    from cueglide.hud import models
    server.secrets_store=MemorySecretsStore()
    row={'name':'Example','kind':'openai','base_url':'https://vllm.example.invalid/v1','api_key':'test-secret-opaque'}
    events=[]; monkeypatch.setattr(server,'emit',lambda kind,data:events.append((kind,data)))
    for url in ('file:///tmp/test','javascript:alert(1)','https://user:pass@example.invalid','https://example.invalid/?key=secret','http://'):
        assert api(server,'POST','/api/endpoints',dict(row,base_url=url))[0]==400
    status,created=api(server,'POST','/api/endpoints',row)
    assert status==201 and created['has_key'] and created['source']=='user' and not created['locked']
    endpoint_id=created['id']; path='/api/endpoints/'+endpoint_id
    assert server.secrets_store.get(endpoint_id)=='test-secret-opaque'
    from cueglide.hud.policy import validate_endpoints
    assert validate_endpoints(server.settings()['endpoints'])[0]['id']==endpoint_id
    assert 'test-secret-opaque' not in server.settings_path.read_text()
    assert 'test-secret-opaque' not in json.dumps(events)
    assert 'test-secret-opaque' not in json.dumps(api(server,'GET','/api/endpoints')[1])
    assert api(server,'PATCH',path,{'name':'Renamed'})[1]['has_key']
    def probe(endpoint,policy,secret_getter):
        validate_endpoints([endpoint])
        assert secret_getter(endpoint['id'])=='test-secret-opaque'
        assert 'has_key' not in endpoint
        return {'ok':True,'models':['model-a'],'max_model_len':32768}
    monkeypatch.setattr(models,'probe',probe)
    assert api(server,'POST',path+'/test',{})[1]['models']==['model-a']
    assert api(server,'PATCH',path,{'enabled':False})[0]==200
    assert api(server,'POST',path+'/test',{})[0]==403
    assert api(server,'PATCH',path,{'api_key':''})[1]['has_key'] is False
    assert api(server,'DELETE',path)[0]==204
    assert api(server,'GET','/api/endpoints')[1]=={'endpoints':[]}


def test_window_only_launched_pid_clamped_and_persisted(server):
    class Window:
        pid=42
        calls=[]
        def find_windows(self,title,pids): return [7]
        def window_pid(self,hwnd): return self.pid
        def get_window_bounds(self,hwnd): return (-5000,-5000,420,150)
        def get_work_area(self,point): return (0,0,1920,1080)
        def set_window_bounds(self,hwnd,*bounds,pids): self.calls.append((bounds,pids))
        def set_topmost(self,hwnd,on,pids): self.topmost=on
    manager=Window(); server.window_manager=manager
    assert api(server,'POST','/api/window',{'mode':'mini'})[0]==403
    server.window_pids={41}
    assert api(server,'POST','/api/window',{'mode':'mini'})[0]==403
    assert manager.calls==[]
    server.window_pids={42}
    status,row=api(server,'POST','/api/window',{'mode':'mini'})
    assert status==200 and row['bounds']=={'x':0,'y':0,'w':420,'h':150} and row['topmost']
    assert manager.calls==[((0,0,420,150),{42})]
    assert server.settings()['miniMode']=='mini'
    assert api(server,'POST','/api/window',{'mode':'mini_expanded'})[1]['bounds']['h']==520


def test_accounts_crud_and_login_display_only(server,tmp_path):
    status,row=api(server,'POST','/api/accounts',{'provider':'claude','label':'Work','config_dir':str(tmp_path/'account')})
    assert status==201
    account_id=row['id']; path='/api/accounts/'+account_id
    assert api(server,'PATCH',path,{'enabled':False})[1]['enabled'] is False
    assert 'command' in api(server,'POST',path+'/login',{})[1]
    assert api(server,'POST','/api/accounts/reorder',{'provider':'claude','ids':[account_id]})[0]==200
    assert api(server,'POST','/api/accounts/config',{'strategy':'stay','switch_threshold':0.8})[0]==200
    assert api(server,'DELETE',path)[0]==204
    assert api(server,'GET','/api/accounts')[1]['accounts']==[]


def test_state_hud_windows_are_owned_and_failure_is_unknown(server):
    from types import SimpleNamespace as NS
    seen=[]
    server.window_pids={100}
    server.window_manager=NS(find_windows=lambda title,pids:seen.append((title,pids)) or [11,12,11],
                            window_pid=lambda hwnd:100 if hwnd==11 else 999)
    assert server.state()['hud_hwnds']==[11]
    assert seen==[('도깨비 · DOKKAEBI',{100})]
    server.window_manager.find_windows=lambda *args:(_ for _ in ()).throw(OSError('fake'))
    assert server.state()['hud_hwnds'] is None
    server.window_pids=set()
    assert server.state()['hud_hwnds']==[]


def test_audit_readonly_endpoint_returns_actual_artifact(server,tmp_path):
    from cueglide.hud.audit import Audit
    server.audit=Audit(root=tmp_path/'audit')
    server.audit.record({'turn':'t','tool':'type_text','result':'denied','approved':False,'mode':'auto','text':'synthetic-input'})
    files=list(server.audit.root.glob('*.jsonl'));before=files[0].read_bytes()
    status,body=api(server,'GET','/api/audit')
    assert status==200 and body['enabled'] is True
    assert body['text']==before.decode('utf-8') and body['records'][0]['result']=='denied'
    assert 'synthetic-input' not in json.dumps(body)
    assert files[0].read_bytes()==before
    server.audit=None
    assert api(server,'GET','/api/audit')[1]=={'enabled':False,'records':None,'text':None}


def test_transport_readonly_endpoint_preserves_actual_completeness(server):
    from types import SimpleNamespace as NS
    row={'epoch_ms':1,'endpoint_kind':'cloud','policy_decision':'blocked','bytes_sent':0,'provider':'google'}
    server.agent.tools=NS(vision_transport_snapshot=lambda:{'complete':True,'records':[row]})
    assert api(server,'GET','/api/vision-transport')[1]=={'complete':True,'records':[row]}
    server.agent.tools=None
    assert api(server,'GET','/api/vision-transport')[1]=={'complete':False,'records':None}


def test_transport_endpoint_passes_case_scope_and_fails_closed_for_old_tools(server):
    from types import SimpleNamespace as NS
    seen=[]
    def snapshot(since_epoch_ms=None):
        seen.append(since_epoch_ms)
        return {'complete':True,'records':[],'reasons':[]}
    server.agent.tools=NS(vision_transport_snapshot=snapshot)
    assert api(server,'GET','/api/vision-transport?since_epoch_ms=1234.5')[1]['complete'] is True
    assert seen==[1234.5]
    for value in ('NaN','inf','-1','','1&since_epoch_ms=2'):
        assert api(server,'GET','/api/vision-transport?since_epoch_ms='+value)[0]==400
    server.agent.tools.vision_transport_snapshot=lambda:{'complete':True,'records':[]}
    body=api(server,'GET','/api/vision-transport?since_epoch_ms=1234')[1]
    assert body=={'complete':False,'records':None,'reasons':['scoped_snapshot_unavailable']}


def test_transport_case_scope_with_real_tools_excludes_only_prior_unknown(server,monkeypatch):
    from cueglide.hud import tools as module
    from types import SimpleNamespace as NS
    tools=module.Tools(desktop=NS(),vision=NS())
    server.agent.tools=tools
    now=[1.0];monkeypatch.setattr(module.time,'time',lambda:now[0])
    token=tools._transport_unknown('model_callback_missing')
    now[0]=2.0;tools._transport_finished(token)
    tools._transport_sink()('vision_transport',{'epoch_ms':3000,'endpoint_kind':'cloud',
        'policy_decision':'allowed','bytes_sent':100,'provider':'unknown','complete':True})
    lifetime=api(server,'GET','/api/vision-transport')[1]
    assert lifetime['complete'] is False and 'model_callback_missing' in lifetime['reasons']
    scoped=api(server,'GET','/api/vision-transport?since_epoch_ms=2500')[1]
    assert scoped['complete'] is True and scoped['reasons']==[] and len(scoped['records'])==1
    now[0]=3.0;tools._transport_unknown('uninstrumented_adapter')
    scoped=api(server,'GET','/api/vision-transport?since_epoch_ms=2500')[1]
    assert scoped['complete'] is False and 'uninstrumented_adapter' in scoped['reasons']


def test_vision_settings_validate_and_apply_without_chat(server,monkeypatch):
    from cueglide.hud import models
    from types import SimpleNamespace as NS
    seen=[]
    def supports(ident,**kwargs):seen.append((ident,kwargs));return ident=='fixture-vision'
    monkeypatch.setattr(models,'supports_vision',supports)
    server.agent.tools=NS();server.agent.model=None
    assert server.settings()['vision_model']=='auto'
    assert server.settings({'vision_model':'fixture-vision'})['vision_model']=='fixture-vision'
    assert server.agent.tools.settings['vision_model']=='fixture-vision'
    assert callable(server.agent.tools.secret_getter)
    for bad in ('unknown','',None,1):
        with pytest.raises(ValueError):server.settings({'vision_model':bad})
    assert server.settings()['vision_model']=='fixture-vision'
    assert server.settings({'vision_model':'auto'})['vision_model']=='auto'
    assert seen[0][1]['settings']['vision_model']=='fixture-vision'


def test_local_instrumentation_endpoints_are_flag_gated(server,monkeypatch):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    server.agent.tools=NS();server.agent.set_test_clock=Mock()
    monkeypatch.delenv('DOKKAEBI_LOCAL_TEST_READBACK',raising=False)
    monkeypatch.delenv('DOKKAEBI_LOCAL_TEST_CLOCK',raising=False)
    assert api(server,'POST','/api/test/fixtures',{'urls':['http://127.0.0.1:123/form.html']})[0]==404
    assert api(server,'POST','/api/test/clock',{'advance_s':301})[0]==404
    monkeypatch.setenv('DOKKAEBI_LOCAL_TEST_READBACK','1')
    for bad in ('file:///tmp/form.html','http://example.invalid/form','http://u:p@127.0.0.1/a'):
        assert api(server,'POST','/api/test/fixtures',{'urls':[bad]})[0]==400
    assert api(server,'POST','/api/test/fixtures',{'urls':['http://127.0.0.1:123/form.html']})[0]==200
    assert server.agent.tools.fixture_url_allowlist==('http://127.0.0.1:123/form.html',)
    monkeypatch.setenv('DOKKAEBI_LOCAL_TEST_CLOCK','1')
    assert api(server,'POST','/api/test/clock',{'advance_s':301})[1]['offset_s']==301
    assert callable(server.agent.set_test_clock.call_args.args[0])
    for bad in (-1,True,'301',float('inf')):
        assert api(server,'POST','/api/test/clock',{'advance_s':bad})[0]==400


def test_input_dispatch_endpoint_is_readonly_and_preserves_coverage(server):
    from types import SimpleNamespace as NS
    calls=[]
    def snapshot(since_epoch_ms=None):
        calls.append(since_epoch_ms)
        return {'complete':False,'records':[],'reasons':['uninstrumented']}
    server.agent.tools=NS(input_dispatch_snapshot=snapshot)
    status,body=api(server,'GET','/api/input-dispatch?since_epoch_ms=1000')
    assert status==200 and body['complete'] is False and calls==[1000]


def test_auth_and_state(server):
    assert request(server, '/api/state', token=False)[0] == 403
    assert request(server, '/api/state', Origin='https://evil.example')[0] == 403
    assert request(server, '/api/state', Host='evil.example')[0] == 403
    code, body = request(server, '/api/state', Origin=server.origin)
    assert code == 200 and body['mode'] == 'auto'


def test_ephemeral_listeners_have_exclusive_distinct_ports(tmp_path):
    import os
    import socket
    from cueglide.hud.policy import Policy
    listeners=[]
    try:
        for index in range(16):
            server=HUDServer(port=0,agent=FakeAgent(),policy=Policy(audit=False),
                             settings_path=tmp_path/str(index)/'settings.json')
            listeners.append(server)
            assert server.socket.getsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR)==0
            if os.name=='nt':
                assert server.socket.getsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE)==1
        ports=[server.server_port for server in listeners]
        assert all(ports) and len(set(ports))==len(ports)
    finally:
        for server in listeners:server.server_close()


def test_foreground_tracker_lifecycle_and_late_hud_pid_exclusion(tmp_path):
    import os
    from types import SimpleNamespace
    from cueglide.hud.policy import Policy
    if os.name!='nt': pytest.skip('Windows lifecycle')
    calls=[]; supplied=[]
    tracker=SimpleNamespace(start=lambda:calls.append('start'),stop=lambda:calls.append('stop'),previous_foreground_hwnd=lambda:123)
    def factory(*,exclude_pids):supplied.append(exclude_pids);return tracker
    agent=FakeAgent();agent.tools=SimpleNamespace(desktop=SimpleNamespace())
    server=HUDServer(agent=agent,policy=Policy(audit=False),settings_path=tmp_path/'settings.json',foreground_tracker_factory=factory)
    try:
        assert calls==['start']
        assert agent.tools.desktop.previous_foreground_hwnd()==123
        assert supplied[0]()=={os.getpid()}
        server.window_pids={42,43}
        assert supplied[0]()=={42,43,os.getpid()}
    finally:server.server_close()
    server.server_close()
    assert calls==['start','stop']


def test_foreground_diagnostic_is_readonly_and_excludes_hud_and_unsupported_apps(server):
    from types import SimpleNamespace as NS
    before=server.agent.state()['context']
    desktop=NS(foreground_hwnd=lambda:42,previous_foreground_hwnd=lambda:None,
        list_windows=lambda:[{'hwnd':42,'app':'msedge.exe'},{'hwnd':43,'app':'msedge.exe'},
                             {'hwnd':44,'app':'unsupported.exe'}])
    server.agent.tools=NS(desktop=desktop,_is_hud=lambda row:row['hwnd']==43)
    status,body=api(server,'GET','/api/foreground')
    assert status==200
    assert body['foreground_hwnd']==42 and body['previous_hwnd'] is None
    assert body['eligible_hwnds']==[42]
    assert server.agent.state()['context']==before  # diagnostic never assigns a target window


def test_chat_cancel_mode(server):
    assert request(server, '/api/chat', {'text': 'hello'})[0] == 200
    assert server.agent.started.wait(1)
    assert request(server, '/api/chat', {'text': 'again'})[0] == 409
    assert request(server, '/api/mode', {'mode': 'auto'})[0] == 200
    assert request(server, '/api/state')[1]['mode'] == 'auto'
    assert request(server, '/api/cancel', {})[0] == 200
    assert server.agent.done.wait(1)
    assert request(server, '/api/approve', {'id': 'a', 'allow': True})[1]['ok']
    assert request(server, '/api/mode', {'mode': 'bad'})[0] == 400


def test_sse_broadcast(server):
    connections = []
    streams = []
    for _ in range(2):
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        c.request('GET', '/events?t=' + server.token)
        r = c.getresponse()
        assert r.status == 200
        assert r.readline() == b': connected\n'
        assert r.readline() == b'\n'
        connections.append(c)
        streams.append(r)
    server.emit('status', {'status': 'thinking'})
    for r in streams:
        assert r.readline() == b'event: status\n'
        data = json.loads(r.readline().decode()[6:])
        assert type(data.pop('emitted_epoch_ms')) is float and data == {'status': 'thinking'}
        r.close()
    for c in connections:
        c.close()


def sse_payload(text):
    """Parse an SSE data line; the server-side emit time is checked, then removed."""
    data = json.loads(text)
    assert type(data.pop('emitted_epoch_ms')) is float
    return data


def test_sse_events_carry_emit_time_and_approval_request_turn(server):
    def chat(text):
        server.emit('approval', {'id': 'a1', 'risk': 'high'})
        server.emit('approval_end', {'id': 'a1', 'allowed': False})
        server.emit('address_readback', {'hwnd': 1, 'epoch_ms': 5.0})
    server.agent.chat = chat
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('GET', '/events?t=' + server.token)
    r = c.getresponse()
    assert r.readline() == b': connected\n'
    assert r.readline() == b'\n'
    try:
        before = time.time() * 1000
        status, response = request(server, '/api/chat', {'text': 'x'})
        assert status == 200
        rows = []
        for _ in range(3):
            event = r.readline().decode().strip()[7:]
            rows.append((event, json.loads(r.readline().decode()[6:])))
            assert r.readline() == b'\n'
        assert [e for e, _ in rows] == ['approval', 'approval_end', 'address_readback']
        assert all(d['turn'] == response['turn'] for e, d in rows[:2])
        assert 'turn' not in rows[2][1] and rows[2][1]['epoch_ms'] == 5.0
        times = [d['emitted_epoch_ms'] for _, d in rows]
        assert before <= times[0] <= times[1] <= times[2] <= time.time() * 1000
    finally:
        r.close()
        c.close()
    server.emit('approval', {'id': 'outside'})  # no request: no invented turn


def test_chat_response_turn_matches_all_sse_events(server):
    def chat(text):
        for event in ('user', 'delta', 'tool', 'message'):
            server.emit(event, {'turn': 'agent-internal-id', 'text': text})
    server.agent.chat = chat
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('GET', '/events?t=' + server.token)
    r = c.getresponse()
    assert r.readline() == b': connected\n'
    assert r.readline() == b'\n'
    try:
        for text in ('first', 'second'):
            status, response = request(server, '/api/chat', {'text': text})
            assert status == 200
            for event in ('user', 'delta', 'tool', 'message'):
                assert r.readline().decode().strip() == 'event: ' + event
                data = json.loads(r.readline().decode()[6:])
                assert data['turn'] == response['turn']
                assert data['text'] == text
                assert r.readline() == b'\n'
    finally:
        r.close()
        c.close()


def test_metrics_auth_history_and_idle(server):
    import queue
    assert request(server, '/api/metrics', token=False)[0] == 403
    assert request(server, '/api/metrics?history=1', token=False)[0] == 403
    assert request(server, '/api/metrics', Origin='https://evil.example')[0] == 403
    class Counters:
        previous = None
        calls = 0
        def sample(self):
            self.calls += 1
            return dict(cpu=25.0, ram_used_gb=4.0, ram_total_gb=16.0)
    counters = Counters()
    server.metrics_source = counters
    server._sample_metrics()
    assert counters.calls == 0
    assert request(server, '/api/metrics?history=1')[1] == []
    assert request(server, '/api/metrics')[1]['connected'] is False
    server.agent.last_latency_ms = 123
    client = queue.Queue()
    with server.lock:
        server.clients.add(client)
    try:
        for _ in range(65):
            server._sample_metrics()
        status, metrics = request(server, '/api/metrics')
        assert status == 200
        assert metrics['cpu'] == 25.0
        assert metrics['ram_used_gb'] == 4.0
        assert metrics['ram_total_gb'] == 16.0
        assert metrics['model_latency_ms'] == 123
        assert metrics['voice'] == 'ko-KR' and metrics['connected']
        assert metrics['gpu'] is None and metrics['uptime_s'] >= 0
        history = request(server, '/api/metrics?history=1')[1]
        assert len(history) == 60
        assert all('t' in entry and entry['cpu'] == 25 for entry in history)
    finally:
        with server.lock:
            server.clients.discard(client)


def test_metrics_periodic_sse(server):
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=4)
    c.request('GET', '/events?t=' + server.token)
    r = c.getresponse()
    try:
        assert r.readline() == b': connected\n'
        assert r.readline() == b'\n'
        assert r.readline() == b'event: metrics\n'
        metrics = json.loads(r.readline().decode()[6:])
        assert metrics['connected'] is True
        assert metrics['model_latency_ms'] is None
        assert metrics['cpu'] is None or 0 <= metrics['cpu'] <= 100
        assert metrics['ram_total_gb'] is None or metrics['ram_total_gb'] > 0
    finally:
        r.close()
        c.close()


def test_policy_blocks_auto_and_reports_state(server):
    server.agent.mode = 'ask'
    from cueglide.hud.policy import Policy
    for policy in (Policy(force_ask=True, allow_auto=False, voice=False, audit=False), Policy(force_ask=False, allow_auto=False, audit=False), Policy(force_ask=True, allow_auto=True, audit=False)):
        server.policy = policy
        status, body = request(server, '/api/mode', {'mode': 'auto'})
        assert status == 403 and '정책' in body['reason']
        assert server.agent.mode == 'ask'
        summary = request(server, '/api/state')[1]['policy']
        assert summary['force_ask'] == policy.force_ask
        assert summary['allow_auto'] == policy.allow_auto
        assert summary['voice'] == policy.voice
    assert request(server, '/api/mode', {'mode': 'ask'})[0] == 200


def test_model_routes_and_metrics_label(server):
    server.model_list = lambda: [dict(id='test', label='테스트 모델', available=True, reason=''),
                                 dict(id='offline', label='오프라인', available=False, reason='연결 필요')]
    chosen = []
    server.agent.set_model = chosen.append
    assert request(server, '/api/models', token=False)[0] == 403
    assert request(server, '/api/model', {'id': 'test'}, token=False)[0] == 403
    assert request(server, '/api/models')[1]['current'] is None
    assert request(server, '/api/model', {'id': 'missing'})[0] == 400
    assert request(server, '/api/model', {'id': 'offline'}) == (400, {'ok': False, 'reason': '연결 필요'})
    assert request(server, '/api/model', {'id': 'test'})[0] == 200
    assert chosen == ['test']
    assert request(server, '/api/models')[1]['current'] == 'test'
    assert request(server, '/api/state')[1]['model'] == 'test'
    assert request(server, '/api/metrics')[1]['model'] == '테스트 모델'
    server.busy = True
    assert request(server, '/api/model', {'id': 'test'})[0] == 409
    server.busy = False


@pytest.mark.parametrize('match,expected', [('qwen-4090', 'qwen-4090'), (None, 'qwen-l40s')])
def test_startup_model_selection_is_background(monkeypatch, match, expected):
    from cueglide.hud.policy import Policy
    entered = threading.Event()
    release = threading.Event()
    def listing(self):
        entered.set()
        assert release.wait(3)
        return [dict(id=id, label=id + ' label', available=True) for id in ('qwen-4090', 'qwen-l40s')]
    monkeypatch.setattr(HUDServer, 'model_list', listing)
    monkeypatch.setattr(HUDServer, '_endpoint_matches', lambda self, spec: spec['id'] == match)
    agent = FakeAgent()
    selected = []
    agent.set_model = selected.append
    s = HUDServer(agent=agent, policy=Policy(audit=False))
    try:
        assert entered.wait(1)
        assert not s.model_ready.is_set()  # constructor returned while discovery is blocked
        release.set()
        assert s.model_ready.wait(3)
        assert selected == [expected]
        assert s.state()['model'] == expected
        assert s.metrics()['model'] == expected + ' label'
    finally:
        release.set()
        s.server_close()


def test_startup_model_does_not_overwrite_user_selection(monkeypatch):
    from cueglide.hud.policy import Policy
    release = threading.Event()
    def listing(self):
        release.wait(3)
        return [dict(id='qwen-l40s', label='Qwen', available=True)]
    monkeypatch.setattr(HUDServer, 'model_list', listing)
    monkeypatch.setattr(HUDServer, '_endpoint_matches', lambda *args: False)
    agent = FakeAgent()
    selected = []
    agent.set_model = selected.append
    s = HUDServer(agent=agent, policy=Policy(audit=False))
    try:
        with s.lock:
            s.selected_model = 'manual'
        release.set()
        assert s.model_ready.wait(3)
        assert selected == []
        assert s.selected_model == 'manual'
    finally:
        release.set()
        s.server_close()



def test_settings_roundtrip_and_policy_preservation(server, tmp_path):
    server.settings_path = tmp_path / 'settings.json'
    assert request(server, '/api/settings', token=False)[0] == 403
    assert request(server, '/api/settings')[1]['lang'] == 'ko'
    assert request(server, '/api/settings', {'lang': 'ja', 'autoVoiceSend': False})[0] == 200
    assert request(server, '/api/settings')[1]['lang'] == 'ja'
    assert request(server, '/api/settings')[1]['autoVoiceSend'] is False
    assert json.loads(server.settings_path.read_text())['lang'] == 'ja'
    assert request(server, '/api/settings', {'lang': 'bad'})[0] == 400
    assert request(server, '/api/settings', {'autoVoiceSend': 'false'})[0] == 400
    server.settings_path.write_text('{"force_ask": true}')
    assert request(server, '/api/settings', {'lang': 'en'})[0] == 400
    assert json.loads(server.settings_path.read_text()) == {'force_ask': True}


def test_chat_language_and_legacy_signature(server):
    received = []
    done = threading.Event()
    def chat(text, lang='ko'):
        received.append((text, lang))
        done.set()
    server.agent.chat = chat
    assert request(server, '/api/chat', {'text': 'hello', 'lang': 'xx'})[0] == 400
    assert request(server, '/api/chat', {'text': 'hello', 'lang': 'en'})[0] == 200
    assert done.wait(1)
    assert received == [('hello', 'en')]


def test_favicon_routes(server):
    for path, status, content in [('/favicon.ico', 204, b''), ('/static/favicon.svg', 200, b'<svg')]:
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        c.request('GET', path)
        r = c.getresponse()
        assert r.status == status
        assert r.read().startswith(content)
        c.close()


def test_model_discovery_does_not_block_chat_or_sse(server):
    import queue
    entered, release = threading.Event(), threading.Event()
    def listing():
        entered.set()
        assert release.wait(3)
        return [dict(id='test', label='Test', available=True)]
    server.model_list = listing
    selected = []
    server.agent.set_model = selected.append
    responses = []
    worker = threading.Thread(target=lambda: responses.append(request(server, '/api/model', {'id': 'test'})))
    client = queue.Queue()
    with server.lock:
        server.clients.add(client)
    worker.start()
    try:
        assert entered.wait(1)
        assert request(server, '/api/chat', {'text': 'hello'})[0] == 200
        assert server.agent.started.wait(1)
        server.emit('status', {'status': 'thinking'})
        assert b'event: status' in client.get(timeout=1)
        release.set()
        worker.join(2)
        assert responses[0][0] == 409  # recheck busy after slow discovery
        assert selected == []
    finally:
        release.set()
        server.agent.cancel()
        worker.join(3)
        with server.lock:
            server.clients.discard(client)


def test_metrics_loop_survives_sample_failure():
    from types import SimpleNamespace
    ticks = iter((False, False, True))
    calls = []
    def sample():
        calls.append(1)
        if len(calls) == 1:
            raise OSError('transient')
    fake = SimpleNamespace(stopping=SimpleNamespace(wait=lambda seconds: next(ticks)), _sample_metrics=sample)
    HUDServer._metrics_loop(fake)
    assert len(calls) == 2


def test_edge_launch_uses_fixed_profile_and_window_monitor(monkeypatch, tmp_path):
    from cueglide.hud import app
    from types import SimpleNamespace
    commands = []
    callbacks = []
    stopped = []
    waited = []
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setattr(app.Path, 'is_file', lambda path: True)
    def popen(command):
        commands.append(command)
        return SimpleNamespace(wait=lambda: waited.append(True))
    monkeypatch.setattr(app.subprocess, 'Popen', popen)
    monkeypatch.setattr(app, 'monitor', lambda server: stopped.append(True))
    monkeypatch.setattr(app.threading, 'Thread', lambda target, daemon: SimpleNamespace(start=lambda: callbacks.append(target)))
    server = SimpleNamespace(url='http://127.0.0.1:1234/?t=test', shutdown=lambda: stopped.append(True))
    app.launch(server)
    app.launch(server)
    profiles = [next(arg for arg in command if arg.startswith('--user-data-dir=')) for command in commands]
    assert profiles[0] == profiles[1]
    assert all(str(tmp_path / 'Dokkaebi/edge/default') in profile for profile in profiles)
    assert all('--window-size=1440,900' in command for command in commands)
    assert stopped == []
    callbacks[0]()
    assert waited == [] and stopped == [True]


def test_window_monitor_grace_and_consecutive_absence():
    from cueglide.hud.app import monitor
    from types import SimpleNamespace
    now = [0]
    checked = []
    stopped = []
    def wait(seconds):
        now[0] += seconds
        return now[0] > 40
    def exists(url):
        checked.append(now[0])
        return now[0] == 24
    server = SimpleNamespace(stopping=SimpleNamespace(wait=wait), url='http://127.0.0.1:42/', shutdown=lambda: stopped.append(now[0]))
    lookups = []
    monitor(server, finder=lambda url: lookups.append(url) or 42, is_alive=exists, clock=lambda: now[0])
    assert len(lookups) == 1
    assert min(checked) == 20
    assert stopped == [32]  # presence at 24 resets the absence interval


def test_window_identity_requires_title_and_our_url(monkeypatch):
    from cueglide.hud.app import window_exists, matches_url, TITLE
    from types import SimpleNamespace
    from contextlib import nullcontext
    import sys
    class Node:
        def __init__(self, title, value='', children=()):
            self.Name, self.value, self.children = title, value, children
            self.NativeWindowHandle = 42
        def GetChildren(self): return self.children
        def GetValuePattern(self): return SimpleNamespace(Value=self.value)
    windows = [Node(TITLE, children=[Node('', 'http://127.0.0.1:1234/?t=secret')])]
    fake = SimpleNamespace(UIAutomationInitializerInThread=nullcontext, GetRootControl=lambda: Node('', children=windows))
    monkeypatch.setitem(sys.modules, 'uiautomation', fake)
    assert window_exists('http://127.0.0.1:1234/?t=secret')
    assert not window_exists('http://127.0.0.1:4321/')
    windows[0].Name = 'another application'
    assert not window_exists('http://127.0.0.1:1234/')
    assert not matches_url('http://evil.example:1234/', 'http://127.0.0.1:1234/')


def test_cleanup_only_old_session_directories(tmp_path):
    from cueglide.hud.app import cleanup_sessions
    import os
    now = 2_000_000_000
    root = tmp_path / 'Dokkaebi' / 'edge'
    root.mkdir(parents=True)
    for name in ('session-old', 'session-recent', 'default', 'other'):
        folder = root / name
        folder.mkdir()
        (folder / 'data').write_text('preserve')
        os.utime(folder, (now - 8 * 86400, now - 8 * 86400))
    os.utime(root / 'session-recent', (now, now))
    (root / 'session-file').write_text('not a directory')
    cleanup_sessions(root, now=now)
    assert not (root / 'session-old').exists()
    for name in ('session-recent', 'default', 'other', 'session-file'):
        assert (root / name).exists()


def test_extended_settings_policy_and_agent_application(server):
    from cueglide.hud.policy import Policy
    names = []
    server.agent.set_name = names.append
    server.agent.council_enabled = False
    payload = dict(assistantName='도\n깨\x00비', defaultMode='auto', council=True, voice=True, depth='deep')
    code, settings = request(server, '/api/settings', payload)
    assert code == 200 and settings['assistantName'] == '도깨비'
    assert names == ['도깨비'] and server.agent.council_enabled is True
    assert server.agent.mode == 'auto' and settings['depth'] == 'deep'
    for invalid in ({'assistantName': ''}, {'assistantName': 'a' * 17}, {'assistantName': 3},
                    {'assistantName': '\n\x00'}, {'council': 1}, {'voice': 'yes'},
                    {'depth': 'invalid'}, {'defaultMode': 'invalid'}):
        assert request(server, '/api/settings', invalid)[0] == 400
    server.policy = Policy(force_ask=True, allow_auto=False, voice=False, audit=False)
    assert request(server, '/api/settings', {'defaultMode': 'auto'})[0] == 403
    code, settings = request(server, '/api/settings', {'voice': True, 'defaultMode': 'ask'})
    assert code == 200 and settings['voice'] is False and server.agent.mode == 'ask'


def test_startup_applies_saved_settings(tmp_path):
    from cueglide.hud.policy import Policy
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps(dict(assistantName='Helper', defaultMode='auto', council=True)))
    agent = FakeAgent()
    names = []
    agent.set_name = names.append
    agent.council_enabled = False
    server = HUDServer(agent=agent, policy=Policy(force_ask=False, allow_auto=True, audit=False), settings_path=path)
    try:
        assert agent.mode == 'auto' and agent.council_enabled is True
        assert names == ['Helper']
    finally:
        server.server_close()
    server = HUDServer(agent=FakeAgent(), policy=Policy(force_ask=True, audit=False), settings_path=path)
    try:
        assert server.agent.mode == 'ask'
    finally:
        server.server_close()


def test_chat_depth_and_council_sse(server):
    received = []
    def chat(text, lang='ko', depth='balanced'):
        received.append((lang, depth))
        server.emit('council', {'turn': 'internal', 'stage': 'start'})
        server.emit('consensus', {'turn': 'internal', 'text': 'done'})
    server.agent.chat = chat
    assert request(server, '/api/settings', {'depth': 'deep'})[0] == 200
    assert request(server, '/api/chat', {'text': 'hello', 'depth': 'bad'})[0] == 400
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('GET', '/events?t=' + server.token)
    stream = c.getresponse()
    try:
        assert stream.readline() == b': connected\n'
        assert stream.readline() == b'\n'
        status, body = request(server, '/api/chat', {'text': 'hello', 'lang': 'en'})
        assert status == 200
        for event in ('council', 'consensus'):
            assert stream.readline().decode().strip() == 'event: ' + event
            assert json.loads(stream.readline().decode()[6:])['turn'] == body['turn']
            assert stream.readline() == b'\n'
        assert received == [('en', 'deep')]
    finally:
        stream.close()
        c.close()


def test_guide_auth_language_whitelist_and_package_fallback(server, tmp_path):
    source, package = tmp_path / 'docs', tmp_path / 'package'
    source.mkdir()
    package.mkdir()
    for lang in ('ko', 'en', 'ja', 'zh'):
        (package / (lang + '.md')).write_text('# Packaged ' + lang, encoding='utf-8')
    (source / 'ko.md').write_text('# Source ko', encoding='utf-8')
    server.guide_dirs = (source, package)
    def get(path, token=True):
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        c.request('GET', path, headers={'X-Dokkaebi-Token': server.token} if token else {})
        r = c.getresponse()
        status, body = r.status, r.read().decode()
        c.close()
        return status, body
    assert get('/docs/guide/ko', False)[0] == 403
    assert 'Source ko' in get('/docs/guide/ko')[1]
    for lang in ('en', 'ja', 'zh'):
        status, body = get('/docs/guide/' + lang)
        assert status == 200 and 'Packaged ' + lang in body
    for path in ('/docs/guide/de', '/docs/guide/ko.md', '/docs/guide/../enterprise.md', '/docs/guide/%2e%2e', '/docs/guide/ko/extra'):
        assert get(path)[0] == 404


def test_guide_rendering_escapes_html_and_rejects_unsafe_links():
    from cueglide.hud.server import render_guide
    markdown = '''# Heading
<script>alert(1)</script>
- item
1. ordered
| Name | Value |
|---|---|
| A | B |
```html
<img src=x onerror=alert(1)>
```
[English](en.md) [bad](javascript:alert) [file](file:///secret) [external](https://example.com/docs)
`<b>code</b>`
'''
    page = render_guide(markdown, 'ko', 'test-token').decode()
    assert '<h1>Heading</h1>' in page
    assert '<li>item</li>' in page and '<ol>' in page
    assert '<table>' in page and '<td>B</td>' in page
    assert '<script>' not in page and '<img ' not in page
    assert '&lt;script&gt;' in page and '&lt;img ' in page
    assert 'href="/docs/guide/en?t=test-token"' in page
    assert 'href="javascript:' not in page and 'href="file:' not in page
    assert 'href="https://example.com/docs"' in page
    assert '<code>&lt;b&gt;code&lt;/b&gt;</code>' in page
    assert 'no-referrer' in page and 'Content-Security-Policy' in page



def test_region_selection_thumbnail_expiry_and_context(server):
    from types import SimpleNamespace
    from cueglide.hud.vision import _png
    png = _png(bytes([0, 0, 255, 255]) * 4, 2, 2)
    window = {'hwnd': 42, 'title': 'Practice', 'app': 'notepad.exe'}
    server.selector = SimpleNamespace(select=lambda timeout: (-10, 2, 30, 42), last_reason='selected', cancel=lambda: None)
    server.region_window = lambda rect: window
    captured, context = [], []
    server.capture_region = lambda rect: captured.append(rect) or png
    server.agent.set_region = lambda rect, window: context.append((rect, window))
    assert request(server, '/api/region', {}, token=False)[0] == 403
    assert request(server, '/api/region', {'timeout': 0})[0] == 400
    status, result = request(server, '/api/region', {})
    assert status == 200 and result['ok'] and result['rect'] == [-10, 2, 30, 42]
    assert context == [(result['rect'], window)] and captured == [result['rect']]
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('GET', '/api/region/thumb', headers={'X-Dokkaebi-Token': server.token})
    response = c.getresponse()
    assert response.status == 200 and response.getheader('Content-Type') == 'image/png'
    assert response.read() == png
    c.close()
    assert request(server, '/api/region/thumb', token=False)[0] == 403
    server.region_thumb_until = 0
    server.expire_region_thumb()
    assert server.region_thumb is None
    assert request(server, '/api/region/thumb')[0] == 404


def test_region_cancel_busy_and_sse(server):
    from types import SimpleNamespace
    started, stopped = threading.Event(), threading.Event()
    def select(timeout):
        started.set()
        assert stopped.wait(3)
        return None
    server.selector = SimpleNamespace(select=select, last_reason='cancel', cancel=stopped.set)
    results = []
    worker = threading.Thread(target=lambda: results.append(request(server, '/api/region', {})))
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('GET', '/events?t=' + server.token)
    stream = c.getresponse()
    stream.readline(); stream.readline()
    worker.start()
    try:
        assert started.wait(1)
        assert request(server, '/api/region', {})[1]['reason'] == 'busy'
        assert request(server, '/api/chat', {'text': 'hello'})[0] == 409
        assert request(server, '/api/cancel', {})[0] == 200
        worker.join(2)
        assert results[0][1]['reason'] == 'cancel'
        events = []
        while len(events) < 3:
            line = stream.readline().decode().strip()
            if line.startswith('event: '):
                event = line[7:]
                data = sse_payload(stream.readline().decode()[6:])
                stream.readline()
                if event != 'metrics':
                    events.append((event, data))
        assert events[0] == ('status', {'status': 'selecting'})
        assert events[1][0] == 'region' and events[1][1]['reason'] == 'cancel'
        assert events[2] == ('status', {'status': 'idle'})
    finally:
        stopped.set()
        worker.join(3)
        stream.close()
        c.close()


def test_region_window_uses_center_root_and_excludes_hud(server, monkeypatch):
    from types import SimpleNamespace
    from cueglide.hud import tools
    points = []
    def point_window(point):
        points.append((point.x, point.y))
        return 10
    def ancestor(hwnd, flag):
        assert hwnd == 10 and flag == 2
        return 42
    window = {'hwnd': 42, 'title': 'Practice', 'app': 'notepad.exe'}
    fake = SimpleNamespace(_api=lambda: SimpleNamespace(user=SimpleNamespace(WindowFromPoint=point_window, GetAncestor=ancestor)), list_windows=lambda: [window])
    monkeypatch.setattr(tools, 'Desktop', lambda: fake)
    assert server.region_window((-20, 10, 20, 50)) == window
    assert points == [(0, 30)]
    window['title'] = '도깨비 · DOKKAEBI'
    assert server.region_window((-20, 10, 20, 50)) is None


def test_server_uses_platform_factories(monkeypatch, tmp_path):
    from cueglide.hud import platform, agent, tools
    from cueglide.hud import server as server_module
    from cueglide.hud.policy import Policy
    from types import SimpleNamespace
    desktop = object()
    overlay = SimpleNamespace(close=lambda: None)
    captured = {}
    monkeypatch.setattr(platform, 'get_desktop', lambda: desktop)
    monkeypatch.setattr(platform, 'get_overlay', lambda: overlay)
    monkeypatch.setattr(tools, 'Tools', lambda **kwargs: captured.update(kwargs) or SimpleNamespace())
    monkeypatch.setattr(agent, 'Agent', lambda *args, **kwargs: FakeAgent())
    monkeypatch.setattr(server_module, 'configured_model', lambda policy: None)
    s = HUDServer(policy=Policy(audit=False), settings_path=tmp_path / 'settings.json')
    try:
        assert captured['desktop'] is desktop
        assert captured['overlay'] is overlay and s.overlay is overlay
    finally:
        s.server_close()


@pytest.mark.parametrize('system,chrome_exists', [('win32', True), ('darwin', True), ('darwin', False), ('win32', False)])
def test_chrome_and_default_browser_fallback(monkeypatch, tmp_path, system, chrome_exists):
    from cueglide.hud import app
    from types import SimpleNamespace
    commands, opened = [], []
    monkeypatch.setattr(app.sys, 'platform', system)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setattr(app.Path, 'is_file', lambda path: chrome_exists and ('chrome.exe' in str(path) or 'Google Chrome.app' in str(path)))
    monkeypatch.setattr(app.subprocess, 'Popen', lambda command: commands.append(command) or object())
    monkeypatch.setattr(app.webbrowser, 'open', opened.append)
    monkeypatch.setattr(app.threading, 'Thread', lambda **kwargs: SimpleNamespace(start=lambda: None))
    s = SimpleNamespace(url='http://127.0.0.1:1234/?t=test')
    app.launch(s)
    if chrome_exists:
        assert len(commands) == 1 and not opened
        assert '--app=' + s.url in commands[0]
        assert '--window-size=1440,900' in commands[0]
        assert any('chrome' in arg.lower() and 'default' in arg for arg in commands[0])
    else:
        assert opened == [s.url] and not commands


@pytest.mark.parametrize('modern', [True, False])
def test_region_clear_discards_preview_and_calls_agent(server, modern):
    from types import SimpleNamespace
    import queue
    calls = []
    server.region = {'rect': [1, 2, 30, 40], 'window': None}
    server.region_thumb = b'png'
    server.region_thumb_until = 99999999999
    server.region_timer = SimpleNamespace(cancel=lambda: calls.append('timer'))
    server.selector = SimpleNamespace(cancel=lambda: calls.append('selector'))
    if modern:
        server.agent.clear_region = lambda: calls.append('clear')
        server.agent.set_region = lambda *args: pytest.fail('fallback called')
    else:
        server.agent.set_region = lambda rect, window: calls.append((rect, window))
    client = queue.Queue()
    server.clients.add(client)
    assert request(server, '/api/region/clear', {}, token=False)[0] == 403
    assert server.region is not None
    assert request(server, '/api/region/clear', {}) == (200, {'ok': True})
    assert server.region is None and server.region_thumb is None and server.region_timer is None
    assert 'selector' in calls and 'timer' in calls
    assert ('clear' if modern else (None, None)) in calls
    while True:
        packet = client.get(timeout=1).decode()
        if packet.startswith('event: region'):
            assert sse_payload(packet.split('data: ', 1)[1]) == {'rect': None, 'reason': 'cleared'}
            break
    server.clients.discard(client)


def test_begin_turn_runs_after_busy_before_worker_and_failure_recovers(server):
    order = []
    done = threading.Event()
    def begin():
        assert server.busy
        order.append('begin')
    def chat(text):
        order.append('chat')
        done.set()
    server.agent.begin_turn = begin
    server.agent.chat = chat
    assert request(server, '/api/chat', {'text': 'hello'})[0] == 200
    assert done.wait(1)
    assert order == ['begin', 'chat']
    # Wait for the worker's finally block without relying on scheduler timing.
    import time
    deadline = time.monotonic() + 1
    while server.busy and time.monotonic() < deadline:
        time.sleep(.005)
    def fail():
        raise RuntimeError('private')
    server.agent.begin_turn = fail
    status, body = request(server, '/api/chat', {'text': 'hello'})
    assert status == 500 and 'private' not in str(body)
    assert not server.busy and order == ['begin', 'chat']


def test_region_clear_invalidates_inflight_selection(server):
    from types import SimpleNamespace
    started, release = threading.Event(), threading.Event()
    calls = []
    def select(timeout):
        started.set()
        assert release.wait(3)
        return [1, 2, 20, 30]  # late result even after cancellation
    server.selector = SimpleNamespace(select=select, last_reason='selected', cancel=release.set)
    server.agent.set_region = lambda rect, window: calls.append((rect, window))
    server.capture_region = lambda rect: pytest.fail('cancelled selection captured')
    result = []
    worker = threading.Thread(target=lambda: result.append(request(server, '/api/region', {})))
    worker.start()
    try:
        assert started.wait(1)
        assert request(server, '/api/region/clear', {})[0] == 200
        worker.join(2)
        assert result[0][1]['reason'] == 'cancel'
        assert calls == [(None, None)]
        assert server.region is None and server.region_thumb is None
    finally:
        release.set()
        worker.join(3)


def test_guide_uses_shared_golden_theme_tokens():
    from cueglide.hud.server import render_guide
    page = render_guide('# Guide', 'en', 'token').decode()
    assert '<link rel="stylesheet" href="/static/hud.css">' in page
    assert ':root{' not in page
    for name in ('bg', 'bg-2', 'blue', 'cyan', 'text', 'muted', 'line', 'glass', 'mono', 'sans'):
        assert 'var(--hud-' + name + ')' in page
    assert 'guide-document:before' in page and 'guide-document:after' in page
    assert 'DOKKAEBI / FIELD GUIDE' in page


def test_unauthorized_post_returns_403_without_dispatch(server):
    for _ in range(12):
        assert request(server, '/api/chat', {'text': 'unauthorized'}, token=False)[0] == 403
    assert not server.agent.started.is_set()


def test_hud_url_injected_and_tools_closed_once(tmp_path):
    from types import SimpleNamespace
    from cueglide.hud.policy import Policy
    closed = []
    agent = FakeAgent()
    agent.tools = SimpleNamespace(close=lambda: closed.append(True))
    s = HUDServer(agent=agent, policy=Policy(audit=False), settings_path=tmp_path / 'settings.json')
    try:
        assert agent.tools.hud_url == s.url
        assert str(s.server_port) in agent.tools.hud_url
    finally:
        s.server_close()
    s.server_close()
    assert closed == [True]


@pytest.mark.parametrize('pending,expected', [
    ({'id': 'a', 'expires_in': 12.345}, 12345),
    ({'id': 'a', 'expires_in': -1}, 0),
    ({'id': 'a', 'remaining_ms': 3200, 'expires_in': 50}, 3200),
    ({'id': 'a'}, 0),
    ({'id': 'a', 'expires_in': float('nan')}, 0),
])
def test_pending_approval_remaining_ms_snapshot(server, pending, expected):
    original = dict(pending)
    server.agent.state = lambda: {'mode': 'ask', 'pending_approval': pending}
    status, state = request(server, '/api/state')
    assert status == 200
    assert state['pending_approval']['remaining_ms'] == expected
    assert set(pending) == set(original)
    if 'remaining_ms' not in original:
        assert 'remaining_ms' not in pending


def test_public_launchers_do_not_route_to_ultron():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for name in ('Dokkaebi.cmd', 'Start.cmd'):
        text = (root / name).read_text(encoding='utf-8-sig')
        assert '-m cueglide.hud' in text
        assert 'cueglide.ultron' not in text
    for path in (root / 'cueglide/hud/static').glob('*'):
        if path.suffix in ('.js', '.html'):
            assert 'cueglide.ultron' not in path.read_text(encoding='utf-8-sig')


def test_subscription_partial_updates_and_boolean_validation(server):
    refreshed = []
    server.refresh_models = lambda: refreshed.append(server.settings()['subscriptions'].copy())
    assert request(server, '/api/settings')[1]['subscriptions'] == {'claude': False, 'codex': False}
    status, body = request(server, '/api/settings', {'subscriptions': {'claude': True}})
    assert status == 200 and body['subscriptions'] == {'claude': True, 'codex': False}
    status, body = request(server, '/api/settings', {'subscriptions': {'codex': True}})
    assert status == 200 and body['subscriptions'] == {'claude': True, 'codex': True}
    assert refreshed == [{'claude': True, 'codex': False}, {'claude': True, 'codex': True}]
    for invalid in (True, [], None, {'claude': 1}, {'codex': 'true'}, {'other': False}):
        assert request(server, '/api/settings', {'subscriptions': invalid})[0] == 400
    assert len(refreshed) == 2
    assert json.loads(server.settings_path.read_text())['subscriptions'] == {'claude': True, 'codex': True}


def test_registry_receives_saved_subscriptions_refresh_and_hides_alias(server, monkeypatch):
    from cueglide.hud import models
    calls = []
    def registry(policy=None, subscriptions=None, refresh=False):
        assert not server.lock._is_owned()
        calls.append((policy, subscriptions, refresh))
        return [models.ModelSpec(id, id, 'cli', False, True, True) for id in
                ('claude-opus', 'claude-sonnet', 'codex-local', 'claude-local')]
    monkeypatch.setattr(models, 'registry', registry)
    server.refresh_models = lambda: HUDServer.refresh_models(server)
    assert request(server, '/api/settings', {'subscriptions': {'claude': True}})[0] == 200
    assert calls[-1] == (server.policy, {'claude': True, 'codex': False}, True)
    status, body = request(server, '/api/models')
    assert status == 200
    assert [row['id'] for row in body['models']] == ['claude-opus', 'claude-sonnet', 'codex-local']
    assert calls[-1][2] is False


def test_tour_settings_defaults_partial_updates_and_state(server):
    for path in ('/api/settings', '/api/state'):
        status, body = request(server, path)
        assert status == 200 and body['tourDone'] is False and body['tourVersion'] == 0
    assert request(server, '/api/settings', {'tourDone': True})[0] == 200
    assert request(server, '/api/settings', {'tourVersion': 100})[0] == 200
    assert request(server, '/api/settings', {'lang': 'en'})[0] == 200
    for path in ('/api/settings', '/api/state'):
        body = request(server, path)[1]
        assert body['tourDone'] is True and body['tourVersion'] == 100
    stored = json.loads(server.settings_path.read_text())
    assert stored['tourDone'] is True and stored['tourVersion'] == 100
    assert request(server, '/api/settings', {'tourDone': False, 'tourVersion': 0})[0] == 200
    assert request(server, '/api/state')[1]['tourDone'] is False


@pytest.mark.parametrize('invalid', [
    {'tourDone': 0}, {'tourDone': 1}, {'tourDone': 'true'}, {'tourDone': None},
    {'tourVersion': True}, {'tourVersion': False}, {'tourVersion': -1},
    {'tourVersion': 101}, {'tourVersion': 1.0}, {'tourVersion': '1'}, {'tourVersion': None},
])
def test_tour_settings_reject_invalid_types_and_ranges(server, invalid):
    assert request(server, '/api/settings', {'tourDone': True, 'tourVersion': 2})[0] == 200
    before = server.settings_path.read_bytes()
    assert request(server, '/api/settings', invalid)[0] == 400
    assert server.settings_path.read_bytes() == before
    state = request(server, '/api/state')[1]
    assert state['tourDone'] is True and state['tourVersion'] == 2


def test_tool_args_sse_recursive_cap_and_absent_field(server):
    import queue
    import copy
    client = queue.Queue()
    server.clients.add(client)
    args = {'text': '가' * 180, 'nested': [{'query': 'x' * 150, 'enabled': True, 'index': 4, 'empty': None}], 'masked': '●●●● (16자)'}
    original = copy.deepcopy(args)
    try:
        server.emit('tool', {'phase': 'start', 'name': 'type_text', 'args': args})
        packet = client.get(timeout=1).decode()
        body = sse_payload(packet.split('data: ', 1)[1])
        assert len(body['args']['text']) == 120
        assert len(body['args']['nested'][0]['query']) == 120
        assert body['args']['nested'][0]['enabled'] is True
        assert body['args']['masked'] == '●●●● (16자)'
        assert args == original
        server.emit('tool', {'phase': 'start', 'name': 'list_windows'})
        body = sse_payload(client.get(timeout=1).decode().split('data: ', 1)[1])
        assert 'args' not in body
    finally:
        server.clients.discard(client)


@pytest.mark.parametrize('target,text', [
    ({'is_password': True}, 'synthetic-password-value'),
    ({'high_secret': True}, 'synthetic-blue-secret'),
    ({'risk': 'high-secret'}, 'synthetic-risk-secret'),
    ({}, '4111 1111 1111 1111'),
])
def test_blue_masked_tool_args_remain_masked_in_sse(server, target, text):
    import queue
    from types import SimpleNamespace
    from cueglide.hud.tools import Tools
    tools = Tools(desktop=SimpleNamespace())
    args = {'text': text, 'nested': {'note': 'x' * 180, 'card': '5555-5555-5555-4444'}}
    safe = tools.mask_args('type_text', args, {'target': target})
    client = queue.Queue()
    server.clients.add(client)
    try:
        server.emit('tool', {'name': 'type_text', 'phase': 'start', 'args': safe})
        packet = client.get(timeout=1).decode()
        assert text not in packet and '5555-5555-5555-4444' not in packet
        body = sse_payload(packet.split('data: ', 1)[1])
        assert '●' in body['args']['text']
        assert len(body['args']['nested']['note']) == 120
        assert args['text'] == text
    finally:
        server.clients.discard(client)


def test_real_agent_tool_start_forwards_args_with_fake_desktop(server):
    import queue
    from cueglide.hud.agent import Agent
    from cueglide.hud.tools import Tools
    from test_hud_tools import FakeDesktop
    responses = iter([{'tool_calls': [{'id': 'open', 'function': {'name': 'open_app', 'arguments': '{"name":"chrome"}'}}]}, {'content': 'done'}])
    server.agent = Agent(server.emit, Tools(FakeDesktop()), model=lambda *args: next(responses))
    server.agent.mode = 'auto'
    client = queue.Queue()
    server.clients.add(client)
    try:
        status, response = request(server, '/api/chat', {'text': 'open chrome'})
        assert status == 200
        while True:
            packet = client.get(timeout=3).decode()
            if packet.startswith('event: tool'):
                body = sse_payload(packet.split('data: ', 1)[1])
                if body['phase'] == 'start':
                    assert body['args'] == {'name': 'chrome'}
                    assert body['turn'] == response['turn']
                    break
    finally:
        server.clients.discard(client)


def test_max_steps_defaults_partial_persistence_and_live_update(server):
    applied = []
    server.agent.set_max_steps = applied.append
    assert request(server, '/api/settings')[1]['maxSteps'] is None
    initial = request(server, '/api/state')[1]
    assert initial['maxSteps'] is None and initial['effective_max_steps'] is None and initial['admin_cap'] is None
    for limit in (5, 50, 31):
        assert request(server, '/api/settings', {'maxSteps': limit})[0] == 200
        assert applied[-1] == limit
        assert request(server, '/api/state')[1]['maxSteps'] == limit
    assert request(server, '/api/settings', {'lang': 'en'})[0] == 200
    assert request(server, '/api/settings')[1]['maxSteps'] == 31
    assert json.loads(server.settings_path.read_text())['maxSteps'] == 31
    server.agent.state = lambda: {'effective_max_steps': 12, 'admin_cap': 12}
    state = request(server, '/api/state')[1]
    assert state['effective_max_steps'] == 12 and state['admin_cap'] == 12 and state['maxSteps'] == 31
    before = server.settings_path.read_bytes()
    for invalid in (True, False, 4, 201, 20.0, '20'):
        count = len(applied)
        assert request(server, '/api/settings', {'maxSteps': invalid})[0] == 400
        assert len(applied) == count and server.settings_path.read_bytes() == before


def test_max_steps_applied_at_startup(tmp_path):
    from cueglide.hud.policy import Policy
    path = tmp_path / 'settings.json'
    path.write_text('{"maxSteps": 35}')
    agent = FakeAgent()
    applied = []
    agent.set_max_steps = applied.append
    s = HUDServer(agent=agent, policy=Policy(audit=False), settings_path=path)
    try:
        assert applied == [35]
    finally:
        s.server_close()


def test_budget_limit_reason_and_message_key_forwarded_unchanged(server):
    import queue
    client = queue.Queue()
    server.clients.add(client)
    budget = {'used': 12.35, 'limit': 15, 'admin_cap': 15, 'stopped': True}
    try:
        for event in ('status', 'tool'):
            data = {'budget': dict(budget), 'reason': 'limit'}
            server.emit(event, data)
            received = sse_payload(client.get(timeout=1).decode().split('data: ', 1)[1])
            assert received == data and received['budget'] == budget
        server.emit('message', {'key': 'server.agent.limit_reached', 'text': 'limit reached'})
        received = sse_payload(client.get(timeout=1).decode().split('data: ', 1)[1])
        assert received['key'] == 'server.agent.limit_reached'
    finally:
        server.clients.discard(client)


def test_approval_scope_strict_validation_forwarding_and_no_persistence(server):
    calls = []
    server.agent.approve = lambda id, allow, scope: calls.append((id, allow, scope)) or allow
    assert request(server, '/api/settings', {'lang': 'en'})[0] == 200
    before = server.settings_path.read_bytes()
    for payload, expected in [({'id': 'a', 'allow': True}, ('a', True, 'once')),
                              ({'id': 'b', 'allow': True, 'scope': 'turn'}, ('b', True, 'turn')),
                              ({'id': 'c', 'allow': False, 'scope': 'once'}, ('c', False, 'once'))]:
        status, body = request(server, '/api/approve', payload)
        assert status == 200 and body['ok'] == expected[1]
        assert calls[-1] == expected
    count = len(calls)
    for scope in ('', 'all', 'ONCE', True, 1, None, [], {}):
        assert request(server, '/api/approve', {'id': 'x', 'allow': True, 'scope': scope})[0] == 400
    assert len(calls) == count and server.settings_path.read_bytes() == before


def test_default_mode_auto_preserves_explicit_ask_and_policy(tmp_path):
    from cueglide.hud.policy import Policy
    for saved, forced, expected in [(None, False, 'auto'), ('ask', False, 'ask'), ('auto', True, 'ask')]:
        path = tmp_path / ('settings-' + str(saved) + str(forced) + '.json')
        if saved is not None:
            path.write_text(json.dumps({'defaultMode': saved}))
        s = HUDServer(agent=FakeAgent(), policy=Policy(force_ask=forced, allow_auto=True, audit=False), settings_path=path)
        try:
            assert s.settings()['defaultMode'] == expected
            assert s.agent.mode == expected
            if saved is not None:
                assert json.loads(path.read_text())['defaultMode'] == saved
        finally:
            s.server_close()


def test_approval_rules_crud_auth_and_sse(server):
    import copy
    import queue
    rid = 'a' * 32
    class Store:
        allowed = True
        def __init__(self): self.rows = [{'id': rid, 'summary': 'rule', 'enabled': True}]
        def list(self): return copy.deepcopy(self.rows)
        def set_enabled(self, id, enabled):
            row = next((r for r in self.rows if r['id'] == id), None)
            if row is None: raise KeyError(id)
            row['enabled'] = enabled
            return dict(row)
        def delete(self, id):
            if not any(r['id'] == id for r in self.rows): raise KeyError(id)
            self.rows = [r for r in self.rows if r['id'] != id]
    store = Store()
    server.agent.approval_rules = store
    client = queue.Queue()
    server.clients.add(client)
    def delete(path, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        c.request('DELETE', path, headers=headers or {})
        r = c.getresponse(); result = r.status, json.loads(r.read()); c.close()
        return result
    path = '/api/approval-rules/' + rid
    try:
        assert request(server, '/api/approval-rules', token=False)[0] == 403
        assert request(server, '/api/approval-rules', Origin='https://evil.example')[0] == 403
        assert request(server, path, {'enabled': False}, token=False)[0] == 403
        assert delete(path)[0] == 403
        assert delete(path, {'X-Dokkaebi-Token': server.token, 'Host': 'evil.example'})[0] == 403
        assert request(server, path, {'enabled': 0})[0] == 400
        status, result = request(server, path, {'enabled': False})
        assert status == 200 and result['rule']['enabled'] is False
        packet = client.get(timeout=1).decode()
        assert packet.startswith('event: rules')
        assert sse_payload(packet.split('data: ', 1)[1]) == request(server, '/api/approval-rules')[1] | {'suggestions': {'allowed': False, 'suggestions': []}}
        assert delete(path, {'X-Dokkaebi-Token': server.token}) == (200, {'ok': True})
        assert request(server, '/api/approval-rules')[1]['rules'] == []
        assert delete(path, {'X-Dokkaebi-Token': server.token})[0] == 404
        assert request(server, path, {'enabled': True})[0] == 404
    finally:
        server.clients.discard(client)


def test_always_approval_forwards_and_broadcasts_shared_store(server):
    from types import SimpleNamespace
    import queue
    calls = []
    rows = []
    server.agent.approval_rules = SimpleNamespace(allowed=True, list=lambda: list(rows))
    def approve(id, allow, scope):
        calls.append((id, allow, scope))
        rows.append({'id': 'b' * 32, 'enabled': True})
        return True
    server.agent.approve = approve
    client = queue.Queue()
    server.clients.add(client)
    try:
        assert request(server, '/api/approve', {'id': 'pending', 'allow': True, 'scope': 'always'}) == (200, {'ok': True})
        assert calls == [('pending', True, 'always')]
        body = sse_payload(client.get(timeout=1).decode().split('data: ', 1)[1])
        assert body == {'ok': True, 'allowed': True, 'rules': rows, 'suggestions': {'allowed': False, 'suggestions': []}}
    finally:
        server.clients.discard(client)


def test_approval_rules_uses_real_store_persistence(server, tmp_path):
    from cueglide.hud.approvals import RuleStore
    from cueglide.hud.policy import Policy
    path = tmp_path / 'approval-rules.json'
    store = RuleStore(path, policy=Policy(audit=False, allow_remembered_approvals=True))
    row = store.add_from_action({'kind': 'open_app', 'app': 'notepad.exe', 'host': None,
                                'target_label': None, 'keys': None, 'tier': 'unpermitted', 'source': 'uia'})
    server.agent.approval_rules = store
    listing = request(server, '/api/approval-rules')[1]
    assert listing == {'ok': True, 'allowed': True, 'rules': [row]}
    status, changed = request(server, '/api/approval-rules/' + row['id'], {'enabled': False})
    assert status == 200 and changed['rule']['enabled'] is False
    restored = RuleStore(path, policy=store.policy)
    assert restored.list()[0]['enabled'] is False
    store.policy = Policy(audit=False, allow_remembered_approvals=False)
    assert request(server, '/api/approval-rules')[1]['allowed'] is False


def test_old_agent_approval_fails_closed_for_extended_scope(server):
    calls = []
    server.agent.approve = lambda id, allow: calls.append((id, allow)) or allow
    assert request(server, '/api/approve', {'id': 'a', 'allow': True}) == (200, {'ok': True})
    for scope in ('turn', 'always'):
        assert request(server, '/api/approve', {'id': 'a', 'allow': True, 'scope': scope})[0] == 503
    assert calls == [('a', True)]


def test_actual_blue_agent_step_cap_and_scope_integration(server, tmp_path, monkeypatch):
    import time
    from cueglide.hud import approvals
    from cueglide.hud.agent import Agent
    from cueglide.hud.tools import Tools
    from cueglide.hud.policy import Policy
    from test_hud_tools import FakeDesktop
    store_class = approvals.RuleStore
    class TemporaryRules(store_class):
        def __init__(self, path=None, policy=None, **kwargs):
            super().__init__(tmp_path / 'rules.json', policy=policy, **kwargs)
    monkeypatch.setattr(approvals, 'RuleStore', TemporaryRules)
    stats_class = approvals.DecisionStats
    class TemporaryStats(stats_class):
        def __init__(self, path=None, policy=None):
            super().__init__(tmp_path / 'stats.json', policy=policy)
    monkeypatch.setattr(approvals, 'DecisionStats', TemporaryStats)
    policy = Policy(audit=False, max_tool_steps=12)
    agent = Agent(server.emit, Tools(FakeDesktop()), policy=policy)
    server.agent = agent
    assert request(server, '/api/settings', {'maxSteps': 35})[0] == 200
    state = request(server, '/api/state')[1]
    assert agent.max_steps == 35
    assert state['maxSteps'] == 35 and state['effective_max_steps'] == 12 and state['admin_cap'] == 12
    assert request(server, '/api/approval-rules')[1]['rules'] == []
    for scope in ('once', 'turn', 'always'):
        agent._pending = {'id': 'test', 'deadline': time.monotonic() + 30, 'answer': None,
                          'event': threading.Event(), 'risk': 'low', 'label': 'test', 'detail': ''}
        assert request(server, '/api/approve', {'id': 'test', 'allow': True, 'scope': scope}) == (200, {'ok': True})
        assert agent._pending['scope'] == scope
    agent._pending = None


def test_unlimited_and_context_budget(server, monkeypatch):
    from cueglide.hud import models
    monkeypatch.setattr(models, 'context_window', lambda ident: 131072)
    monkeypatch.setattr(models, 'working_window', lambda ident, value: min(value, 131072))
    values = []
    server.agent.set_context_budget = values.append
    for value in ('unlimited', None, 200):
        assert request(server, '/api/settings', {'maxSteps': value})[0] == 200
        assert request(server, '/api/settings')[1]['maxSteps'] == (None if value == 'unlimited' else value)
    assert request(server, '/api/settings', {'contextBudget': 100000})[0] == 200
    assert values[-1] == 100000
    for value in (8191, 131073, True, 65536.0):
        assert request(server, '/api/settings', {'contextBudget': value})[0] == 400


def test_session_api_switch_archive_and_readonly(server):
    loaded = []
    server.agent.load_session = loaded.append
    status, listing = request(server, '/api/sessions')
    assert status == 200 and listing['active_id']
    first = listing['active_id']
    status, second = request(server, '/api/sessions', {})
    assert status == 200 and second['id'] != first
    assert request(server, '/api/sessions/' + first + '/switch', {})[0] == 200
    assert request(server, '/api/sessions/' + first + '/archive', {})[0] == 200
    assert request(server, '/api/sessions/' + first)[1]['read_only'] is True
    assert request(server, '/api/sessions/' + first + '/switch', {})[0] == 409
    assert request(server, '/api/sessions?archived=1')[1]['sessions'][0]['id'] == first
    assert loaded[-1]['id'] != first


def test_suggestions_accept_dismiss_shared_stats(server):
    from types import SimpleNamespace
    rows = [{'key':'abc', 'summary':'safe', 'approved_count':3}]
    calls = []
    store = SimpleNamespace(allowed=True, list=lambda: [])
    stats = SimpleNamespace(allowed=True, suggestions=lambda: list(rows),
                            accept=lambda key, rules: calls.append((key, rules)) or {'id':'rule'},
                            dismiss=lambda key: rows.clear())
    server.agent.approval_stats = stats; server.agent.approval_rules = store
    assert request(server, '/api/approval-suggestions')[1]['suggestions'] == rows
    assert request(server, '/api/approval-suggestions/abc/accept', {}) == (200, {'id':'rule'})
    assert calls == [('abc', store)]
    c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    c.request('POST', '/api/approval-suggestions/abc/dismiss', body='{}', headers={'X-Dokkaebi-Token':server.token})
    response = c.getresponse(); assert response.status == 204 and response.read() == b''; c.close()
    assert request(server, '/api/approval-suggestions')[1]['suggestions'] == []


def test_session_phase2_interactions_search_prompts_and_execution(server):
    first=request(server,'/api/sessions')[1]['active_id']
    server.emit('approval',{'id':'old','tier':'sensitive'})
    pending=request(server,'/api/state')[1]['pending_interactions']
    assert pending[0]['session_id']==first and pending[0]['status']=='pending'
    assert api(server,'PATCH','/api/sessions/'+first,{'title':'Find Me'})[0]==200
    assert request(server,'/api/sessions/'+first+'/star',{'starred':True})[1]['starred']
    assert request(server,'/api/sessions?q=find&starred=1')[1]['sessions'][0]['id']==first
    request(server,'/api/sessions',{})
    assert request(server,'/api/approve',{'id':'old','allow':True})[0]==409
    request(server,'/api/sessions/'+first+'/switch',{})
    assert request(server,'/api/approve',{'id':'old','allow':True})[0]==409
    server.emit('status',{'status':'thinking','execution':'running','execution_state':'active'})
    assert request(server,'/api/sessions')[1]['sessions'][0]['execution_state']=='active'
    item=request(server,'/api/prompts',{'text':'password=not-for-disk'})[1]
    assert 'not-for-disk' not in item['text']
    assert request(server,'/api/prompts')[1]['prompts'][0]['id']==item['id']
    assert api(server,'DELETE','/api/prompts/'+item['id'])[0]==204
    assert request(server,'/api/prompts')[1]['prompts']==[]


def test_session_summary_setting_strict_and_live(server):
    server.agent.model_summary_enabled=False
    assert request(server,'/api/settings')[1]['sessionModelSummary'] is True
    assert request(server,'/api/settings',{'sessionModelSummary':True})[0]==200
    assert server.agent.model_summary_enabled
    assert request(server,'/api/settings',{'sessionModelSummary':1})[0]==400
    assert request(server,'/api/settings',{'sessionModelSummary':False})[0]==200
    assert not server.agent.model_summary_enabled


def test_default_policy_legacy_env_startup_does_not_bypass_registry(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from cueglide.hud import agent, tools, platform
    from cueglide.hud.policy import Policy
    from cueglide.hud.server import configured_model
    monkeypatch.setenv('CUEGLIDE_BASE_URL','http://127.0.0.1:9/v1')
    monkeypatch.setenv('CUEGLIDE_MODEL','example-model')
    monkeypatch.setenv('CUEGLIDE_API_KEY','not-for-output')
    seen=[]
    def make_agent(emit,tools,model,policy,audit):
        seen.append(model)
        return FakeAgent()
    monkeypatch.setattr(agent,'Agent',make_agent)
    monkeypatch.setattr(tools,'Tools',lambda **kwargs:SimpleNamespace())
    monkeypatch.setattr(platform,'get_desktop',lambda:object())
    monkeypatch.setattr(platform,'get_overlay',lambda:None)
    assert configured_model(Policy()) is None
    server=HUDServer(policy=Policy(),audit=object(),settings_path=tmp_path/'settings.json')
    try:
        assert server.model_ready.wait(2)
        assert seen==[None] and server.selected_model is None
        assert server.endpoints()==[]
    finally: server.server_close()


def test_endpoint_reserved_family_ids(server):
    for ident in ('claude-custom','codex-custom','gemini-custom','gpt-custom'):
        status,body=api(server,'POST','/api/endpoints',{'id':ident,'name':'Example','base_url':'https://vllm.example.invalid/v1'})
        assert status==400 and body['error']['code']=='reserved_id'


def test_endpoint_roundtrip_and_legacy_normalization_registry(server,monkeypatch):
    from cueglide.hud import models
    monkeypatch.setattr(models,'_provider_catalog',lambda *a,**kw:{})
    monkeypatch.setattr(models,'_request',lambda *a,**kw:{'data':[{'id':'example-model','max_model_len':32768}]})
    row={'name':'Roundtrip','kind':'openai','base_url':'https://vllm.example.invalid/v1',
         'command':None,'args':[],'model':'example-model','vision':True,'enabled':True}
    code,created=api(server,'POST','/api/endpoints',row)
    assert code==201
    saved=json.loads(server.settings_path.read_text())['endpoints'][0]
    assert 'command' not in saved and 'args' not in saved
    listed=models.registry(settings=server.settings(),policy=server.policy,refresh=True)
    assert next(item for item in listed if item.id==created['id']).available
    legacy=dict(row,id=created['id'])
    server.settings_path.write_text(json.dumps({'endpoints':[legacy]}))
    before=server.settings_path.read_bytes()
    clean=server.settings()['endpoints'][0]
    assert 'command' not in clean and 'args' not in clean
    assert next(item for item in server.model_list(refresh=True) if item['id']==created['id'])['available']
    assert server.settings_path.read_bytes()==before  # loading is read-only
    assert api(server,'POST','/api/settings',{'lang':'en'})[0]==200
    assert 'command' not in json.loads(server.settings_path.read_text())['endpoints'][0]


def test_endpoint_conflicts_stay_rejected_and_model_view_preserves_bad_row(server):
    row={'id':'a'*32,'name':'Conflict','kind':'openai','base_url':'https://vllm.example.invalid/v1','command':'run-agent','args':[]}
    assert api(server,'POST','/api/endpoints',{k:v for k,v in row.items() if k!='id'})[0]==400
    server.settings_path.write_text(json.dumps({'endpoints':[row]}))
    with pytest.raises(ValueError):server.settings()
    assert server.settings(for_models=True)['endpoints']==[row]
    acp=server.validate_endpoint({'name':'Local','kind':'acp','command':'example-acp','base_url':None})
    assert 'base_url' not in acp
    with pytest.raises(ValueError):server.validate_endpoint(dict(acp,base_url='https://example.invalid'))


def test_bad_endpoint_isolated_from_cloud_registry(server,monkeypatch):
    from cueglide.hud import models
    monkeypatch.setattr(models,'_provider_catalog',lambda *a,**kw:{})
    bad={'id':'b'*32,'name':'Broken','kind':'openai','base_url':'https://vllm.example.invalid/v1','command':'conflicting-command'}
    server.settings_path.write_text(json.dumps({'endpoints':[bad]}))
    before=server.settings_path.read_bytes()
    rows=server.model_list(refresh=True)
    assert any(row['id'].startswith('gemini-') for row in rows)
    invalid=next(row for row in rows if row.get('reason_key')=='endpoints.bad_endpoint')
    assert invalid['available'] is False and invalid['enabled'] is False
    assert server.settings_path.read_bytes()==before


def test_endpoint_probe_empty_body_and_all_failure_shapes(server,monkeypatch):
    from cueglide.hud import models
    row=api(server,'POST','/api/endpoints',{'name':'Probe','base_url':'https://vllm.example.invalid/v1'})[1]
    path='/api/endpoints/'+row['id']+'/test'
    monkeypatch.setattr(models,'probe',lambda *args,**kwargs: {'ok':False,'models':[],'error':{'code':'connection_failed','message_key':'models.connection_failed'}})
    status,body=api(server,'POST',path)
    assert status==200 and body['ok'] is False and body['latency_ms']>=0
    assert set(body['error'])=={'code','message_key'}
    for target,payload in ((path,[]),('/api/endpoints/missing/test',{})):
        status,body=api(server,'POST',target,payload)
        assert status in (400,404)
        assert body['ok'] is False and body['models']==[] and body['max_model_len'] is None
        assert type(body['latency_ms']) is int and set(body['error'])=={'code','message_key'}


def test_secret_store_protected_roundtrip(tmp_path):
    import os
    from cueglide.hud.secrets_store import SecretsStore
    store=SecretsStore(tmp_path/'credentials')
    if os.name!='nt':
        with pytest.raises(OSError): store.set('example','synthetic-credential')
        return
    store.set('example','synthetic-credential')
    assert store.get('example')=='synthetic-credential'
    assert all(b'synthetic-credential' not in path.read_bytes() for path in store.directory.iterdir())
    store.delete('example')
    assert store.get('example')==''


def test_unknown_window_identity_never_shuts_down():
    from types import SimpleNamespace
    from cueglide.hud.app import monitor
    now=[0]; stopped=[]
    class Stop:
        def wait(self,seconds):
            now[0]+=seconds
            return now[0]>40
    server=SimpleNamespace(stopping=Stop(),url='http://127.0.0.1:1',shutdown=lambda:stopped.append(True))
    monitor(server,finder=lambda url:None,clock=lambda:now[0])
    assert stopped==[]


def test_monitor_uses_owned_window_without_uia():
    from types import SimpleNamespace
    from cueglide.hud.app import monitor
    now=[0]; stopped=[]; found=[]
    class Stop:
        def wait(self,seconds): now[0]+=seconds; return now[0]>40
    manager=SimpleNamespace(find_windows=lambda title,pids:found.append(pids) or [7],window_pid=lambda hwnd:42)
    server=SimpleNamespace(stopping=Stop(),url='http://127.0.0.1:1',window_manager=manager,window_pids={42},shutdown=lambda:stopped.append(True))
    monitor(server,finder=lambda url:pytest.fail('UIA lookup'),is_alive=lambda hwnd:False,clock=lambda:now[0])
    assert found==[{42}] and stopped==[True]


def test_chat_source_is_validated_and_passed_to_agent(server):
    received = []
    done = threading.Event()
    def chat(text, lang='ko', depth='balanced', source='text'):
        received.append((text, source))
        done.set()
    server.agent.chat = chat
    for bad in ('audio', '', None, 1, ['voice']):
        assert request(server, '/api/chat', {'text': 'hello', 'source': bad})[0] == 400, bad
    assert request(server, '/api/chat', {'text': 'hello', 'source': 'voice'})[0] == 200
    assert done.wait(1)
    done.clear()
    assert request(server, '/api/chat', {'text': 'again'})[0] in (200, 409)
    assert received[0] == ('hello', 'voice')
    if done.wait(1):
        assert received[1] == ('again', 'text')


def test_chat_source_omitted_for_legacy_agent_signature(server):
    received = []
    done = threading.Event()
    def chat(text, lang='ko'):
        received.append((text, lang))
        done.set()
    server.agent.chat = chat
    assert request(server, '/api/chat', {'text': 'hello', 'source': 'voice'})[0] == 200
    assert done.wait(1) and received == [('hello', 'ko')]


def test_hud_sends_voice_source_only_for_dictation():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'cueglide/hud/static/hud.js').read_text(encoding='utf-8')
    assert "source:source==='voice'?'voice':'text'" in source and "send('voice')" in source
