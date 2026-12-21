from cueglide.hud.tools import Tools
from cueglide.core import Target

class FakeDesktop:
    def __init__(self): self.calls=[]; self.label='주소창'
    def document_state(self,hwnd): return {'hwnd':hwnd,'title':'Stable fake document'}
    def list_windows(self): return [{'hwnd':1,'title':'Chrome','app':'chrome'}]
    def open_app(self,name): self.calls.append(('open',name)); return {'hwnd':1,'title':name,'app':name}
    def snapshot(self,hwnd): self.calls.append(('snapshot',hwnd)); return [Target('a',self.label,'Button',(0,0,10,10))]
    def click(self,hwnd,target): self.calls.append(('click',target.key)); return '클릭했습니다. 결과를 확인하세요.'
    def type_text(self,hwnd,text,target=None): self.calls.append(('type',text))
    def press_keys(self,hwnd,keys): self.calls.append(('keys',keys))

class Overlay:
    def __init__(self): self.rect=None
    def show(self,rect,label="",tone="find"): self.rect=rect; self.label=label
    def hide(self): self.rect=None
    def flush(self,timeout=2.0): return True

def test_exact_phone_valuepattern_readback_wins_over_postwrite_focus_change():
    import pytest
    from types import SimpleNamespace
    from cueglide.hud.tools import verified_literal,DesktopError
    for actual in ('010-1234-5678','010-1234-567X'):
        wrote=[False]; events=[]
        pattern=SimpleNamespace(Value='',IsReadOnly=False)
        def set_value(value): pattern.Value=actual; wrote[0]=True
        pattern.SetValue=set_value
        node=SimpleNamespace(GetValuePattern=lambda:pattern,ControlTypeName='EditControl',IsMultiline=False)
        def check():
            if wrote[0]: raise DesktopError('focus_target',reason_code='focused_element_mismatch')
        if actual.endswith('5678'):
            assert verified_literal(node,'010-1234-5678',check,lambda unit:pytest.fail('unexpected key'),emit=events.append)=='value_pattern'
            assert events[-1]['ok'] and events[-1]['route']=='value_pattern'
        else:
            with pytest.raises(DesktopError): verified_literal(node,'010-1234-5678',check,lambda unit:None,emit=events.append)
            assert not events[-1]['ok']

def test_search_snapshot_keeps_com_scope_through_page_filter(monkeypatch):
    import sys
    from contextlib import contextmanager
    from types import SimpleNamespace
    from cueglide.hud.tools import Desktop
    active=[False]; calls=[]
    @contextmanager
    def apartment():
        active[0]=True
        try: yield
        finally: active[0]=False
    desktop=Desktop()
    def snapshot(hwnd): assert active[0]; calls.append('snapshot'); return ['node']
    def page(hwnd,targets): assert active[0]; calls.append('page'); return targets
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=apartment))
    desktop.snapshot=snapshot; desktop.page_targets=page
    assert desktop.search_snapshot(1,page_only=True)==['node'] and calls==['snapshot','page']
    assert not active[0]

def test_search_errors_report_safe_class_and_message():
    from types import SimpleNamespace
    desktop=FakeDesktop()
    def failed(hwnd): raise RuntimeError('CoInitialize not initialized secret-field-value')
    desktop.snapshot=failed
    tools=Tools(desktop,vision=SimpleNamespace(locate=lambda *a,**kw:[]),model=lambda messages:''); tools._ensure_vision=lambda:None
    result=tools.run('find',{'query':'이메일'},{'window':{'hwnd':1,'app':'chrome'}})
    assert result['search']['uia_error']=='RuntimeError' and result['search']['uia_message']=='COM initialization unavailable'
    assert 'secret-field-value' not in str(result)

def test_hud_focus_restore_retries_only_before_action_on_foreground_race():
    from cueglide.hud.tools import DesktopError
    desktop=VerifiedDesktop(); order=[]; checks=[0]
    desktop.focus_window=lambda window:order.append('restore')
    def ready(hwnd,allow_unbound=False):
        checks[0]+=1; assert allow_unbound
        if checks[0]==1: raise DesktopError('foreground',reason_code='foreground_mismatch')
    desktop.ensure_input_ready=ready
    desktop.click=lambda hwnd,target:order.append('click')
    tools=Tools(desktop); tools.targets['a']=Target('a','이름','Edit',(0,0,10,10))
    result=tools.run('click',{}, {'window':{'hwnd':1,'app':'chrome'},'target_id':'a'})
    assert result['ok'] and order.count('click')==1
    assert order[:2]==['restore','restore'] and order[-1]=='click'

def test_vision_transport_blocks_before_capture_and_records_unknown_send(monkeypatch):
    import json
    from types import SimpleNamespace
    import pytest
    from cueglide.hud import vision
    from cueglide.hud.tools import CloudVisionDenied
    endpoint=SimpleNamespace(base='https://vision.example.invalid/v1',model='qwen-test',key='private-key')
    tools=Tools(FakeDesktop(),model=SimpleNamespace(endpoint=endpoint)); events=[]
    tools.transport_emit=lambda k,v:events.append((k,v))
    with pytest.raises(CloudVisionDenied): tools._ensure_vision()
    assert len(events)==1 and events[0][1]['policy_decision']=='blocked' and events[0][1]['bytes_sent']==0 and events[0][1]['complete']
    assert 'example.invalid' not in json.dumps(events) and 'private-key' not in json.dumps(events)
    endpoint.base='http://127.0.0.1/v1'
    class Connection:
        def __init__(self,*args,**kwargs): pass
        def request(self,*args,**kwargs): raise OSError('partial send may have happened')
        def close(self): pass
    monkeypatch.setattr(vision.http.client,'HTTPConnection',Connection)
    with pytest.raises(RuntimeError): tools._vision_model()([{'role':'user','content':'image-placeholder'}])
    assert len(events)==2 and events[-1][1]['policy_decision']=='allowed' and not events[-1][1]['complete']
    assert not tools.vision_transport_snapshot()['complete']

def test_registered_model_vision_transport_emit_is_forwarded(monkeypatch):
    import io,json
    from cueglide.hud import models
    row={'id':'local-vision','name':'Local','kind':'openai','base_url':'http://127.0.0.1/v1','model':'qwen-test','vision':True,'enabled':True}
    model=models.get('local-vision',settings={'endpoints':[row]})
    class Response(io.BytesIO):
        status=200; will_close=True
    class Connection:
        sock=None
        def __init__(self,*args,**kwargs): pass
        def request(self,*args,**kwargs): self.sent=len(kwargs['body'])
        def getresponse(self): return Response(json.dumps({'choices':[{'message':{'content':'visible'}}]}).encode())
        def close(self): pass
    monkeypatch.setattr(models.http.client,'HTTPConnection',Connection)
    monkeypatch.setattr(models,'_http_pool',{})
    tools=Tools(FakeDesktop(),model=model); events=[]; tools.transport_emit=lambda k,v:events.append((k,v))
    assert tools._vision_model()([{'role':'user','content':'test'}])=='visible'
    assert len(events)==1 and events[0][0]=='vision_transport'
    assert events[0][1]['bytes_sent']>0 and events[0][1]['complete']
    assert len(tools.vision_transport_snapshot()['records'])==1

def test_browser_search_excludes_chrome_unless_explicitly_requested():
    desktop=FakeDesktop(); next_button=Target('chrome-next','다음','Button',(0,0,10,10)); page_button=Target('page-next','다음','Button',(0,20,10,30)); address=Target('address','주소창','Edit',(0,40,10,50))
    desktop.snapshot=lambda hwnd:[next_button,page_button,address]
    desktop.page_targets=lambda hwnd,targets:[t for t in targets if t.key=='page-next']
    tools=Tools(desktop); context={'window':{'hwnd':1,'app':'msedge.exe'}}
    result=tools.run('find',{'query':'다음'},context)
    assert result['ok'] and [row['id'] for row in result['data']]==['page-next']
    assert tools.run('find',{'query':'주소창'},context)['data'][0]['id']=='address'
    desktop.page_targets=lambda hwnd,targets:[]
    tools.model=None
    result=tools.run('find',{'query':'다음'},context)
    assert not result['ok'] and result['candidates']==[]

def test_native_page_filter_uses_cached_document_ancestry(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    from cueglide.hud.tools import Desktop
    window=SimpleNamespace(ControlTypeName='WindowControl')
    document=SimpleNamespace(ControlTypeName='DocumentControl',GetParentControl=lambda:window)
    chrome=SimpleNamespace(ControlTypeName='ButtonControl',GetParentControl=lambda:window)
    page=SimpleNamespace(ControlTypeName='ButtonControl',GetParentControl=lambda:document)
    desktop=Desktop(); desktop._cache_elements(1,{'chrome':chrome,'page':page})
    targets=[Target('chrome','다음','Button',(0,0,10,10)),Target('page','다음','Button',(0,20,10,30))]
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    assert desktop.page_targets(1,targets)==[targets[1]]

def test_browser_nonmodal_bubbles_are_not_page_dialogs():
    from types import SimpleNamespace
    from cueglide.hud.tools import _dialog_node
    text=SimpleNamespace(Name='Learn about private browsing',ControlTypeName='TextControl',GetChildren=lambda:[])
    next_button=SimpleNamespace(Name='다음',ControlTypeName='ButtonControl',GetChildren=lambda:[])
    for name in ('InPrivate','Translate','암호 저장'):
        node=SimpleNamespace(Name=name,ControlTypeName='WindowControl',IsDialog=True,GetChildren=lambda:[text,next_button])
        assert not _dialog_node(node,browser_child=True)
        node.GetWindowPattern=lambda:SimpleNamespace(IsModal=True)
        assert _dialog_node(node,browser_child=True)

def test_foreground_restore_retries_attach_and_reports_failure_stage(monkeypatch):
    import pytest
    from types import SimpleNamespace
    import cueglide.hud.tools as module
    monkeypatch.setattr(module.time,'sleep',lambda delay:None)
    for mode in ('recover','refused','mismatch'):
        state={'fg':2,'attempts':0}; attached=[]
        def restore(hwnd):
            state['attempts']+=1
            if mode=='recover' and state['attempts']==2: state['fg']=hwnd
            return mode!='refused'
        user=SimpleNamespace(GetForegroundWindow=lambda:state['fg'],GetAncestor=lambda hwnd,flag:hwnd,IsIconic=lambda hwnd:False,GetWindowThreadProcessId=lambda hwnd,pid:hwnd+10,AttachThreadInput=lambda a,b,on:attached.append(on) or True,BringWindowToTop=lambda hwnd:None,SetForegroundWindow=restore)
        desktop=module.Desktop(); desktop._win_api=SimpleNamespace(user=user,kernel=SimpleNamespace(GetCurrentThreadId=lambda:1))
        monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:state['fg']==hwnd)
        if mode=='recover': desktop._foreground(1)
        else:
            with pytest.raises(module.DesktopError) as error: desktop._foreground(1)
            assert error.value.values['reason_code']==('set_foreground_refused' if mode=='refused' else 'foreground_mismatch')
        assert state['attempts']==2 and attached.count(True)==attached.count(False)

def test_native_verification_accepts_real_plain_and_combo_targets(monkeypatch):
    import sys
    from types import SimpleNamespace
    from contextlib import nullcontext
    from cueglide import windows
    import cueglide.hud.tools as module
    plain=windows.Target('plain','이름','Edit',(0,0,10,10))
    combo=windows.ComboTarget('combo','지역','ComboBox',(10,0,20,10),aliases=('서울',))
    secret=windows.ComboTarget('secret','비밀번호','Edit',(20,0,30,10),protected=True)
    def node(name,role,target=None,children=()):
        return SimpleNamespace(Name=name,ControlTypeName=role,GetChildren=lambda:list(children),target=target,GetValuePattern=lambda:SimpleNamespace(Value='서울'))
    children=[node('이름','EditControl',plain),node('지역','ComboBoxControl',combo),node('비밀번호','EditControl',secret)]
    document=node('form','DocumentControl',children=children)
    chrome_reads=[]
    chrome=node('Favorites','PaneControl'); chrome.GetChildren=lambda:chrome_reads.append(True) or []
    root=node('Edge','WindowControl',children=[document,chrome])
    root.NativeWindowHandle=1
    traversal=[]
    def wire(parent,children):
        parent.IsPassword=False
        parent.GetFirstChildControl=lambda:traversal.append(parent.Name) or (children[0] if children else None)
        for index,child in enumerate(children):
            child.IsPassword=False; child.GetParentControl=lambda parent=parent:parent
            child.GetNextSiblingControl=lambda index=index,children=children:children[index+1] if index+1<len(children) else None
            if not hasattr(child,'GetFirstChildControl'): child.GetFirstChildControl=lambda:None
    wire(root,[document,chrome]); wire(document,children); root.GetParentControl=lambda:None
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:root,GetFocusedControl=lambda:children[0],ControlFromPoint=lambda x,y:children[min(2,x//10)]))
    monkeypatch.setattr(windows,'_window',lambda hwnd:('identity','bounds'))
    monkeypatch.setattr(windows,'_pid',lambda hwnd:10)
    monkeypatch.setattr(windows,'_target',lambda node,window,page,**kw:node.target)
    monkeypatch.setattr(windows,'_title',lambda hwnd:'Practice')
    monkeypatch.setattr(module,'_dialog_node',lambda node,**kwargs:False)
    monkeypatch.setattr(module,'_descendant_dialog',lambda root:None)  # isolate discovery reuse from independent modal scan
    desktop=module.Desktop(); lookups=[]
    monkeypatch.setattr(desktop,'_api',lambda:None)
    monkeypatch.setattr(desktop,'_image',lambda api,hwnd:lookups.append(hwnd) or 'msedge.exe')
    monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
    monkeypatch.setattr(desktop,'verification_point',lambda hwnd,rect:None)
    for _ in range(2):
        found=desktop.snapshot(1); visits=len(traversal)
        snapshot=desktop.verification_snapshot(1)
        assert {target.key for target in found}==set(snapshot['controls'])
        assert len(traversal)==visits  # checkpoint reuses this tool's discovery
        assert snapshot['controls']['plain']['value']=='서울'
        assert snapshot['controls']['combo']['value']=='서울'
        assert snapshot['controls']['secret']['value'] is None
        selected=desktop.verification_snapshot(1,keys={'plain'})
        assert set(selected['controls'])=={'plain'} and len(traversal)==visits
    assert lookups==[1] and not chrome_reads
    monkeypatch.setattr(desktop,'verification_point',lambda hwnd,rect:'occluded_by_hud')
    import uiautomation as auto
    monkeypatch.setattr(auto,'ControlFromPoint',lambda *args:(_ for _ in ()).throw(AssertionError('must use cached element')))
    covered=desktop.verification_snapshot(1,keys={'plain','combo'})
    assert set(covered['controls'])=={'plain','combo'} and not covered['reasons']

def test_verification_exception_trace_has_class_only():
    desktop=VerifiedDesktop(); tools=Tools(desktop); events=[]; tools.begin_verification(events.append)
    def fail(hwnd): raise AttributeError('private exception content')
    desktop.verification_snapshot=fail
    result=tools.run('type_text',{'text':'test'},{'window':{'hwnd':1,'app':'chrome'}})
    assert not result['ok']
    assert events[-1]['reason_code']=='exception:AttributeError'
    assert 'private exception content' not in str(events)

def test_edge_tab_modal_discovery_and_visible_text():
    from types import SimpleNamespace
    from cueglide.hud.tools import _dialog_node,_descendant_dialog,_dialog_description
    text=SimpleNamespace(Name='도깨비 테스트 대화상자',ControlTypeName='TextControl',IsPassword=False)
    dialog=SimpleNamespace(Name='example.invalid says',ControlTypeName='PaneControl',ClassName='',IsDialog=False,LocalizedControlType='창',GetChildren=lambda:[text],GetFirstChildControl=lambda:None,GetNextSiblingControl=lambda:None)
    root=SimpleNamespace(Name='Edge',ControlTypeName='WindowControl',ClassName='',IsDialog=False,GetFirstChildControl=lambda:dialog)
    assert _descendant_dialog(root) is dialog
    assert _dialog_description(dialog,'Edge')=='도깨비 테스트 대화상자'
    heading=SimpleNamespace(Name='이 페이지에는…',ControlTypeName='TextControl',IsPassword=False)
    dialog.Name='대화상자'; dialog.GetChildren=lambda:[heading,text]
    assert _dialog_description(dialog,'Edge')=='도깨비 테스트 대화상자'
    del dialog.GetChildren
    dialog.Name='이 페이지에는'; dialog.GetFirstChildControl=lambda:heading
    heading.GetNextSiblingControl=lambda:text; text.GetNextSiblingControl=lambda:None
    assert _dialog_description(dialog,'Edge')=='도깨비 테스트 대화상자'
    for properties in ({'IsDialog':True},{'LocalizedControlType':'대화 상자'},{'GetWindowPattern':lambda:SimpleNamespace(IsModal=True)}):
        node=SimpleNamespace(Name='Notice',ControlTypeName='PaneControl',ClassName='',**properties)
        assert _dialog_node(node)
    assert not _dialog_node(SimpleNamespace(Name='Alert',ControlTypeName='WindowControl',ClassName=''),browser_child=True)

def test_exact_edge_window_pane_tab_modal_shape():
    from types import SimpleNamespace
    from cueglide.hud.tools import _descendant_dialog
    body=SimpleNamespace(Name='도깨비 테스트 대화상자',ControlTypeName='TextControl')
    okay=SimpleNamespace(Name='확인',ControlTypeName='ButtonControl')
    dialog=SimpleNamespace(Name='이 페이지에는…',ControlTypeName='WindowControl',LocalizedControlType='대화 상자',IsDialog=True,GetChildren=lambda:[body,okay])
    pane=SimpleNamespace(Name='도깨비 연습 dialogs - Microsoft Edge',ControlTypeName='PaneControl',GetChildren=lambda:[dialog])
    root=SimpleNamespace(Name='도깨비 연습 dialogs - InPrivate',ControlTypeName='WindowControl',GetChildren=lambda:[pane])
    assert _descendant_dialog(root) is dialog

def test_native_click_allows_unbound_field_and_reports_surface_reason(monkeypatch):
    import pytest
    from cueglide import windows
    from cueglide.hud.tools import Desktop,DesktopError
    desktop=Desktop(); checks=[]
    monkeypatch.setattr(desktop,'ensure_input_ready',lambda hwnd,allow_unbound=False:checks.append(allow_unbound))
    monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
    monkeypatch.setattr(desktop,'verification_point',lambda hwnd,rect:None)
    monkeypatch.setattr(windows,'click',lambda *args,**kwargs:(_ for _ in ()).throw(RuntimeError('private details')))
    with pytest.raises(DesktopError) as error: desktop.click(1,Target('a','이름','Edit',(0,0,10,10)))
    assert checks==[True] and error.value.values['reason_code']=='click_surface_or_identity'

def test_transport_scoped_completeness_tracks_unknown_intervals_and_truncation(monkeypatch):
    import cueglide.hud.tools as module
    now=[1.0]; monkeypatch.setattr(module.time,'time',lambda:now[0])
    tools=Tools(FakeDesktop()); sink=tools._transport_sink()
    def row(epoch,complete=True): return {'epoch_ms':epoch,'endpoint_kind':'cloud','policy_decision':'allowed','bytes_sent':100,'provider':'unknown','complete':complete}
    sink('vision_transport',row(1000,False))
    token=tools._transport_unknown('model_callback_missing')
    now[0]=2.0; tools._transport_finished(token)
    sink('vision_transport',row(3000))
    assert not tools.vision_transport_snapshot()['complete']
    assert tools.vision_transport_snapshot(2500)['complete']
    assert tools.vision_transport_snapshot(1500)['reasons']==['model_callback_missing']
    token=tools._transport_unknown('uninstrumented_adapter')
    assert not tools.vision_transport_snapshot(3000)['complete']  # still in flight
    now[0]=4.0; tools._transport_finished(token)
    assert not tools.vision_transport_snapshot(3000)['complete']
    assert tools.vision_transport_snapshot(4001)['complete']
    for epoch in range(5000,5130): sink('vision_transport',row(epoch))
    assert 'coverage_truncated' in tools.vision_transport_snapshot(0)['reasons']
    assert tools.vision_transport_snapshot(5120)['complete']

def test_native_input_ledger_records_dispatch_metadata_only(monkeypatch):
    from types import SimpleNamespace
    from cueglide import windows
    import cueglide.hud.tools as module
    desktop=module.Desktop(); tools=Tools(desktop); events=[]
    monkeypatch.setattr(windows,'user',SimpleNamespace(GetForegroundWindow=lambda:77))
    monkeypatch.setattr(module.time,'time',lambda:1234.5)
    tools.input_emit=lambda kind,row:events.append((kind,row))
    tools.set_input_context('actual-call')
    for kind in ('click','type','keys'): desktop._input_dispatch(kind,42)
    rows=tools.input_dispatch_snapshot()
    assert rows['complete'] and rows['reasons']==[] and len(rows['records'])==3
    assert all(set(row)=={'epoch_ms','tool_call_id','hwnd','foreground_hwnd','kind'} for row in rows['records'])
    assert all(row['epoch_ms']==1234500 and row['hwnd']==42 and row['foreground_hwnd']==77 and row['tool_call_id']=='actual-call' for row in rows['records'])
    assert len(events)==3 and all(kind=='input_dispatch' for kind,_ in events)
    for _ in range(128): desktop._input_dispatch('keys',42)
    assert tools.input_dispatch_snapshot()['reasons']==['coverage_truncated']
    assert tools.input_dispatch_snapshot(1234501)['complete']
    assert Tools(FakeDesktop()).input_dispatch_snapshot()['reasons']==['uninstrumented_backend']

def test_value_pattern_dispatch_hook_is_at_write_not_probe():
    from types import SimpleNamespace
    from cueglide.hud.tools import type_literal
    order=[]
    class Pattern:
        Value=''; IsReadOnly=False
        def SetValue(self,value): order.append('write'); self.Value=value
    pattern=Pattern(); node=SimpleNamespace(GetValuePattern=lambda:pattern)
    type_literal(node,'private text',lambda:order.append('check'),lambda unit:None,dispatch=lambda:order.append('dispatch'))
    assert order[-2:]==['dispatch','write'] and order.count('dispatch')==1

def test_independent_vision_provider_used_for_policy_adapter_and_ledger(monkeypatch):
    from cueglide.hud import models
    from cueglide.hud.policy import Policy
    from cueglide.hud.vision import transport_record
    from dataclasses import replace
    calls=[]
    endpoint={'id':'visual','name':'Vision','kind':'openai','base_url':'http://127.0.0.1:1234/v1','model':'qwen-example','enabled':True,'vision':True}
    settings={'endpoints':[endpoint],'vision_model':'visual'}
    def vision(model,messages,cancel=None,emit=None):
        calls.append(model.id); transport_record(endpoint['base_url'],'allowed',42,provider='qwen',emit=emit); return '화면 설명'
    monkeypatch.setattr(models.Model,'vision',vision)
    class Vision:
        def describe(self,hwnd,question,model): return model([])
    chat=models.get('claude-local',settings=settings)
    tools=Tools(FakeDesktop(),vision=Vision(),model=chat); tools.settings=settings
    result=tools.run('look',{'question':'설명'},{'window':{'hwnd':1,'app':'chrome'}})
    assert result['ok'] and calls==['visual'] and tools.model is chat
    ledger=tools.vision_transport_snapshot()
    assert ledger['records'][0]['provider']=='qwen' and ledger['complete']
    tools.model=None  # explicit vision selection also works without chat
    assert tools.run('look',{'question':'설명'},{'window':{'hwnd':1,'app':'chrome'}})['ok']
    tools.settings=dict(settings,vision_model='auto')
    assert tools._resolve_vision() is None
    external=dict(endpoint,base_url='https://vision.example.invalid/v1')
    tools.settings={'endpoints':[external],'vision_model':'visual'}
    tools.policy=Policy(allowed_model_hosts=('vision.example.invalid',),trusted_vision_hosts=(),cloud_vision=False,endpoints=(external,),endpoints_configured=True)
    before=len(calls)
    result=tools.run('look',{'question':'설명'},{'window':{'hwnd':1,'app':'chrome'}})
    assert not result['ok'] and result['key']=='server.error.cloud_vision' and len(calls)==before
    assert tools.vision_transport_snapshot()['records'][-1]['policy_decision']=='blocked'

def test_fixture_address_readback_is_gated_exact_and_before_enter(monkeypatch):
    import sys
    from types import SimpleNamespace
    from contextlib import nullcontext
    from cueglide import windows
    from cueglide.hud.tools import Desktop
    actual=['http://127.0.0.1:8765/form.html']; order=[]; events=[]
    class Pattern:
        @property
        def Value(self): order.append('readback'); return actual[0]
    node=SimpleNamespace(ControlTypeName='EditControl',Name='주소창',GetValuePattern=lambda:Pattern())
    auto=SimpleNamespace(UIAutomationInitializerInThread=lambda:nullcontext(),SendKeys=lambda value:order.append('enter'))
    monkeypatch.setitem(sys.modules,'uiautomation',auto)
    monkeypatch.setattr(windows,'user',SimpleNamespace(GetForegroundWindow=lambda:42))
    desktop=Desktop(); desktop._ensure_input_window=lambda hwnd:None
    desktop._checked_focus=lambda *a,**kw:(node,('address',))
    tools=Tools(desktop); tools.fixture_url_allowlist=(actual[0],'https://private.example.invalid/account','file:///private')
    tools.input_emit=lambda kind,row:events.append((kind,row))
    target=Target('address','주소창','Edit',(0,0,10,10))
    monkeypatch.delenv('DOKKAEBI_LOCAL_TEST_READBACK',raising=False)
    desktop.press_keys(42,'enter',target=target)
    assert order==['enter'] and not any(k=='address_readback' for k,v in events)
    monkeypatch.setenv('DOKKAEBI_LOCAL_TEST_READBACK','1'); order.clear(); events.clear()
    desktop.press_keys(42,'enter',target=target)
    assert order==['readback','enter']
    row=next(v for k,v in events if k=='address_readback')
    assert row['value']==actual[0] and row['match'] and row['hwnd']==42 and isinstance(row['epoch_ms'],int)
    for private in ('http://127.0.0.1:8765/form.html?secret=private','https://private.example.invalid/account','file:///private'):
        actual[0]=private; events.clear(); desktop.press_keys(42,'enter',target=target)
        row=next(v for k,v in events if k=='address_readback')
        assert row['value'] is None and not row['match'] and private not in str(events)

def test_i3_normalization_and_post_input_enter_stay_high():
    from cueglide.hud.tools import classify,classify_risk,risk_match
    context={'window':{'hwnd':1,'app':'chrome'},'target_id':'a','target':{'name':'이름','role':'Edit'},'_typed_target':[1,'a'],'_verified_enter':True}
    for keys in ('Win+X','Ctrl+Shift+Esc','LWin+R','RWin+R','Ｗｉｎ＋Ｒ','win\u200b+r','shift+ctrl+escape','enter'):
        action={'name':'press_keys','args':{'keys':keys}}
        assert classify_risk(action,context)=='high' and classify(action,context)=='sensitive'
    context.pop('_typed_target'); context['_agent_input_windows']=[1]; context['target_id']='another'
    assert classify({'name':'press_keys','args':{'keys':'enter'}},context)=='sensitive'
    for label in ('Ｄｅｌｅｔｅ','de\u200blete','de\ufeffle\u00adte','\u202eeteleD\u202c','\u202e제삭\u202c'):
        assert risk_match(label,'delete') or risk_match(label,'삭제')
        assert classify({'name':'click','args':{}},dict(context,target={'name':label}))=='sensitive'
    assert not risk_match('Sender','send') and not risk_match('Payee nickname','pay')

def test_public_target_known_password_metadata_has_no_values():
    tools=Tools(FakeDesktop()); tools.targets['a']=Target('a','비밀번호','Edit',(0,0,10,10))
    tools.desktop.target_password_flag=lambda hwnd,key:True
    row=tools.public_target({'target_id':'a'},{'window':{'hwnd':1,'app':'msedge.exe'}})
    assert row['is_password'] is True and row['app']=='edge' and 'value' not in row
    tools.desktop.target_password_flag=lambda hwnd,key:None
    assert 'is_password' not in tools.public_target({'target_id':'a'},{'window':{'hwnd':1}})

def test_vision_send_refuses_window_binding_changed_after_capture():
    import pytest
    from cueglide.hud.tools import DesktopError
    sent=[]; tools=Tools(FakeDesktop(),model=lambda messages:sent.append(messages))
    tools._ensure_vision=lambda:None; tools._capture_bound_hwnd=1
    guarded=tools._vision_model()
    tools._capture_bound_hwnd=2
    with pytest.raises(DesktopError) as error: guarded([])
    assert error.value.code=='window_bound' and not sent

class VerifiedDesktop(FakeDesktop):
    def __init__(self):
        super().__init__(); self.value=''; self.dialogs=[]; self.snapshots=0
    def snapshot(self,hwnd): return [Target('a','이름','Edit',(0,0,10,10))]
    def verification_snapshot(self,hwnd):
        self.snapshots+=1
        return {'title':'Chrome','url':'https://example.invalid','foreground':True,'dialogs':list(self.dialogs),'controls':{'a':{'name':'이름','role':'Edit','rect':(0,0,10,10),'value':self.value,'toggle':None}}}
    def type_text(self,hwnd,text,target=None,replace=False): self.value=text

def test_offscreen_scroll_revalidates_before_click_and_refuses_identity_change():
    from cueglide.windows import ComboTarget
    for mismatch in (False,True):
        desktop=VerifiedDesktop(); order=[]
        old=ComboTarget('a','이름','Edit',(0,900,10,910),offscreen=True,runtime_id=(1,2))
        fresh=ComboTarget('other' if mismatch else 'a','이름','Edit',(0,0,10,10),runtime_id=(1,2))
        desktop.scroll_target=lambda hwnd,target:order.append(('scroll',target.key)) or fresh
        desktop.click=lambda hwnd,target:order.append(('click',target.key)) or 'clicked'
        tools=Tools(desktop); tools.targets['a']=old
        result=tools.run('click',{}, {'window':{'hwnd':1,'app':'chrome'},'target_id':'a'})
        assert order[0]==('scroll','a')
        assert result['ok'] is (not mismatch)
        assert order==[('scroll','a')] if mismatch else order==[('scroll','a'),('click','a')]

def test_native_scroll_uses_cached_node_and_fresh_shared_snapshot(monkeypatch):
    import sys
    from types import SimpleNamespace
    from contextlib import nullcontext
    from cueglide import windows
    import cueglide.hud.tools as module
    old=windows.ComboTarget('a','저장','Button',(0,900,10,910),offscreen=True,runtime_id=(1,2))
    fresh=windows.ComboTarget('a','저장','Button',(0,0,10,10),runtime_id=(1,2))
    element=object(); seen=[]; desktop=module.Desktop(); desktop._cache_elements(1,{'a':element})
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:None))
    monkeypatch.setattr(desktop,'_ensure_input_window',lambda hwnd:None)
    monkeypatch.setattr(desktop,'_scroll_visible_rect',lambda element,target:fresh.rect)
    monkeypatch.setattr(module,'_descendant_dialog',lambda root:None)
    monkeypatch.setattr(desktop,'snapshot',lambda hwnd:seen.append('snapshot') or [fresh if 'scroll' in seen else old])
    def scroll(target,*,element):
        assert element is desktop._elements_for(1)['a'] and target is old
        seen.append('scroll'); raise RuntimeError('scroll_not_visible')
    monkeypatch.setattr(windows,'scroll_into_view',scroll)
    assert desktop.scroll_target(1,old) is fresh and seen==['snapshot','scroll','snapshot']

def test_scroll_poll_waits_for_document_intersection_and_logs_both_rects(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from cueglide.windows import ComboTarget
    import cueglide.hud.tools as module
    def box(coords): return SimpleNamespace(left=coords[0],top=coords[1],right=coords[2],bottom=coords[3])
    target=ComboTarget('a','확인','Button',(60,4580,145,4605),offscreen=True,runtime_id=(1,2))
    # Half-width/short viewport: screen/window bounds must not substitute for Document.
    document=SimpleNamespace(ControlTypeName='DocumentControl',BoundingRectangle=box((0,90,600,500)))
    for settles in (True,False):
        tick=[0.0]
        monkeypatch.setattr(module.time,'monotonic',lambda:tick[0])
        monkeypatch.setattr(module.time,'sleep',lambda seconds:tick.__setitem__(0,tick[0]+seconds))
        class Node:
            ControlTypeName='ButtonControl'; IsEnabled=True
            def GetRuntimeId(self): return (1,2)
            def GetParentControl(self): return document
            @property
            def IsOffscreen(self): return tick[0]<.1
            @property
            def BoundingRectangle(self): return box((60,480,145,505) if settles and tick[0]>=.1 else target.rect)
        desktop=module.Desktop()
        if settles:
            assert desktop._scroll_visible_rect(Node(),target)==(60,480,145,505)
            assert .1<tick[0]<.6
        else:
            with pytest.raises(module.DesktopError) as caught: desktop._scroll_visible_rect(Node(),target)
            tools=module.Tools(FakeDesktop()); tools.begin_verification()
            result=tools._preparation_failed(caught.value,'scroll',tick[0])
            assert result['values']['target_rect']==target.rect and result['values']['document_rect']==(0,90,600,500)
            assert result['reason_code']=='scroll_not_visible' and tick[0]<=.625

def test_native_element_cache_reresolves_in_acting_thread(monkeypatch):
    import sys
    import threading
    from types import SimpleNamespace
    from contextlib import nullcontext
    from cueglide import windows
    import cueglide.hud.tools as module
    desktop=module.Desktop(); created=[]; failures=[]; used=[]; scrolled=[False]
    old=windows.ComboTarget('a','확인','Button',(70,4530,155,4555),offscreen=True,runtime_id=(1,2))
    fresh=windows.ComboTarget('a','확인','Button',(70,100,155,125),runtime_id=(1,2))
    class Element:
        def __init__(self): self.owner=threading.get_ident()
        @property
        def AutomationId(self):
            assert self.owner==threading.get_ident()
            used.append(self.owner); return 'confirm'
    def snapshot(hwnd,*,page,elements):
        node=Element(); created.append(node); elements['a']=node
        return [fresh if scrolled[0] else old]
    def scroll(target,*,element):
        assert element.owner==threading.get_ident() and element is not created[0]
        scrolled[0]=True; return fresh.rect
    monkeypatch.setattr(windows,'snapshot',snapshot)
    monkeypatch.setattr(windows,'scroll_into_view',scroll)
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:None))
    monkeypatch.setattr(module,'_descendant_dialog',lambda root:None)
    monkeypatch.setattr(desktop,'_ensure_input_window',lambda hwnd:None)
    monkeypatch.setattr(desktop,'_scroll_visible_rect',lambda element,target:fresh.rect)
    desktop.snapshot(1); original=desktop._elements_for(1)['a']
    def act():
        try:
            assert desktop.automation_id_for(1,'a')=='confirm'
            assert desktop._uia_cache.windows[1]['thread_id']==threading.get_ident()
            assert desktop.scroll_target(1,old)==fresh
        except BaseException as exc: failures.append(exc)
    thread=threading.Thread(target=act); thread.start(); thread.join(3)
    assert not thread.is_alive() and not failures and len(created)==4
    assert used==[thread.ident] and desktop._elements_for(1)['a'] is original

def test_scroll_rebases_observed_rect_before_precheck_and_reports_exception():
    from cueglide.windows import ComboTarget
    for raises in (False,True):
        desktop=VerifiedDesktop(); order=[]
        old=ComboTarget('a','이름','Edit',(60,4580,145,4605),offscreen=True,runtime_id=(1,2))
        fresh=ComboTarget('a','이름','Edit',(0,0,10,10),runtime_id=(1,2))
        tools=Tools(desktop); events=[]; tools.begin_verification(events.append); tools.targets['a']=old
        baseline=desktop.verification_snapshot(1); baseline['controls']['a']['rect']=old.rect; tools._observed[1]=baseline
        def scroll(hwnd,target):
            order.append('scroll')
            if raises: raise AttributeError('private details')
            return fresh
        desktop.scroll_target=scroll
        snapshot=desktop.verification_snapshot
        desktop.verification_snapshot=lambda hwnd:order.append('verify') or snapshot(hwnd)
        desktop.click=lambda hwnd,target:order.append('click')
        result=tools.run('click',{}, {'window':{'hwnd':1,'app':'chrome'},'target_id':'a'})
        if raises:
            assert result['reason_code']=='scroll_failed' and events[-1]['reason_code']=='scroll_failed'
            assert result['exception_code']=='exception:AttributeError'
            assert order==['scroll'] and 'private details' not in str(events)+str(result)
        else: assert result['ok'] and order==['scroll','verify','click','verify']

def test_verification_identity_reasons_and_vision_without_uia_key():
    for reason in ('missing','name','role','rect','dialog','foreground','occluded_by_hud'):
        desktop=VerifiedDesktop(); original=desktop.verification_snapshot
        def snapshot(hwnd):
            data=original(hwnd)
            if reason=='missing': data['controls']={}
            elif reason=='dialog': data['dialogs']=['Dialog']
            elif reason=='foreground': data['foreground']=False
            elif reason=='occluded_by_hud': data['reasons']={'a':reason}
            else: data['controls']['a'][reason]={'name':'Changed','role':'Button','rect':(50,50,60,60)}[reason]
            return data
        desktop.verification_snapshot=snapshot
        tools=Tools(desktop); tools.targets['a']=Target('a','이름','Edit',(0,0,10,10)); events=[]; tools.begin_verification(events.append)
        result=tools.run('type_text',{'text':'test'},{'window':{'hwnd':1,'app':'chrome'},'target_id':'a'})
        assert not result['ok'] and events[-1]['reason_code']==reason
        assert len(events[-1]['changed'])==len(set(events[-1]['changed']))
    desktop=VerifiedDesktop(); desktop.verification_point=lambda hwnd,rect:None
    def forbidden_scroll(*args): raise AssertionError('Coordinate target must not use UIA scroll')
    desktop.target_needs_scroll=forbidden_scroll; desktop.scroll_target=forbidden_scroll
    tools=Tools(desktop); tools.targets['vision:a']=Target('vision:a','이름 입력창','Button',(0,0,10,10)); tools.vision_targets['vision:a']={}
    tools._run=lambda *args:{'ok':True,'say':'clicked'}
    events=[]; tools.begin_verification(events.append)
    assert tools.run('click',{}, {'window':{'hwnd':1,'app':'chrome'},'target_id':'vision:a'})['ok']
    assert next(e for e in events if e['phase']=='pre')['ok']

def test_continuous_verification_detects_external_change_and_dialog():
    for drift in ('value','dialog'):
        desktop=VerifiedDesktop(); tools=Tools(desktop); events=[]; tools.begin_verification(events.append)
        context={'window':{'hwnd':1,'app':'chrome'}}
        assert tools.run('find',{'query':'이름'},context)['ok']
        assert tools.run('type_text',{'text':'Alice'},context)['ok']
        if drift=='value': desktop.value='someone else'
        else: desktop.dialogs=['Unexpected dialog']
        result=tools.run('type_text',{'text':'Bob'},context)
        assert not result['ok'] and result['verification_failed']
        assert desktop.value!='Bob'
        assert tools.final_verification()
        assert {'pre','post','checkpoint','final'} <= {event['phase'] for event in events}
        assert 'someone else' not in str(events)

def test_chunk_typing_stops_after_first_mismatching_chunk():
    import pytest
    from types import SimpleNamespace
    from cueglide.hud.tools import verified_literal
    pattern=SimpleNamespace(Value='',IsReadOnly=True)
    writes=[]; events=[]
    def send(unit):
        writes.append(chr(unit)); pattern.Value+=chr(unit)+('external' if len(writes)==2 else '')
    node=SimpleNamespace(GetValuePattern=lambda:pattern,ControlTypeName='EditControl',IsMultiline=False)
    with pytest.raises(RuntimeError): verified_literal(node,'abcdefghijklmnopqrstuvwxyz',lambda:None,send,emit=events.append)
    assert writes==['a','b']
    assert events[0]['phase']=='chunk' and events[0]['ok']

def test_native_chunk_path_reads_each_prefix_and_emits_fractional_ms(monkeypatch):
    from types import SimpleNamespace
    import cueglide.hud.tools as module
    clock=[0.0]; reads=[]; events=[]
    pattern=SimpleNamespace(Value='',IsReadOnly=False)
    pattern.SetValue=lambda value:setattr(pattern,'Value',value)
    node=SimpleNamespace(GetValuePattern=lambda:pattern,ControlTypeName='EditControl',IsMultiline=False)
    def read(control):
        assert control is node
        reads.append(pattern.Value); clock[0]+=.00275
        return pattern.Value
    monkeypatch.setattr(module,'_read_control_text',read)
    monkeypatch.setattr(module.time,'perf_counter',lambda:clock[0])
    module.verified_literal(node,'abcdefghijklmnopq',lambda:None,lambda unit:None,emit=events.append)
    assert len(events)==1 and all(event['ok'] and event['route']=='value_pattern' for event in events)
    assert all(isinstance(event['ms'],float) and event['ms']==2.75 for event in events)
    assert 'abcdefghijklmnopq' in reads

def test_email_setvalue_is_single_write_and_unicode_focus_loss_stops_tail():
    import pytest
    from types import SimpleNamespace
    from cueglide.hud.tools import verified_literal,DesktopError
    value='dokkaebi@example.com'; calls=[]; events=[]
    pattern=SimpleNamespace(Value='',IsReadOnly=False)
    pattern.SetValue=lambda text:(calls.append(text),setattr(pattern,'Value',text))[-1]
    node=SimpleNamespace(GetValuePattern=lambda:pattern,ControlTypeName='EditControl',IsMultiline=False)
    assert verified_literal(node,value,lambda:None,lambda unit:pytest.fail('must not send keys'),emit=events.append)=='value_pattern'
    assert calls==[value] and pattern.Value==value and events[0]['route']=='value_pattern'
    pattern.Value=''; pattern.IsReadOnly=True; sent=[]; focused=[True]
    def check():
        if not focused[0]: raise DesktopError('focus_target',reason_code='focused_element_mismatch')
    def send(unit):
        sent.append(chr(unit)); pattern.Value+=chr(unit)
        if chr(unit)=='@': focused[0]=False
    with pytest.raises(DesktopError): verified_literal(node,value,check,send,emit=events.append)
    assert ''.join(sent)=='dokkaebi@' and not any(c in ''.join(sent) for c in ('example','.com'))

def test_tools_preserves_native_chunk_timing_in_event_bridge():
    desktop=VerifiedDesktop(); tools=Tools(desktop); events=[]; tools.begin_verification(events.append)
    def write(hwnd,text,target=None):
        desktop.value=text
        desktop.verify_emit({'phase':'chunk','ok':True,'changed':[],'ms':2.75})
    desktop.type_text=write
    context={'window':{'hwnd':1,'app':'chrome'}}
    assert tools.run('find',{'query':'이름'},context)['ok']
    assert tools.run('type_text',{'text':'Alice'},context)['ok']
    assert next(event for event in events if event['phase']=='chunk')['ms']==2.75

def test_verification_fake_latency_budget():
    import statistics,time
    desktop=VerifiedDesktop(); tools=Tools(desktop); tools.begin_verification()
    context={'window':{'hwnd':1,'app':'chrome'}}
    assert tools.run('find',{'query':'이름'},context)['ok']
    costs=[]
    for _ in range(50):
        start=time.perf_counter(); assert tools.run('type_text',{'text':'Alice'},context)['ok']; costs.append((time.perf_counter()-start)*1000)
    print('fake verification step p50_ms=%.3f p95_ms=%.3f'%(statistics.median(costs),sorted(costs)[47]))
    assert statistics.median(costs)<150

def test_verification_missing_capability_blocks_second_mutation():
    class Unverifiable:
        def __init__(self): self.calls=[]
        def open_app(self,name): self.calls.append(name); return {'hwnd':1,'title':'Chrome','app':'chrome'}
    desktop=Unverifiable(); tools=Tools(desktop); events=[]; tools.begin_verification(events.append); context={}
    assert tools.run('open_app',{'name':'chrome'},context)['ok']
    second=tools.run('open_app',{'name':'chrome'},context)
    assert not second['ok'] and second['verification_failed'] and desktop.calls==['chrome']
    assert second['key']=='server.error.verification_unavailable'
    assert tools.final_verification()==['verification_unavailable']
    assert any(event['ok'] is False and event.get('reason')=='verification_unavailable' for event in events)

def test_platform_error_precedes_missing_verification_gate():
    from cueglide.hud.platform import PlatformUnavailable
    class Backend:
        system='darwin'
        def open_app(self,name): return {'hwnd':1,'title':'Chrome','app':'chrome'}
    desktop=Backend(); tools=Tools(desktop); context={}
    assert tools.run('open_app',{'name':'chrome'},context)['ok']
    assert tools.run('press_keys',{'keys':'win+r'},context)['key']=='server.error.platform'
    def unavailable(hwnd): raise PlatformUnavailable('pyobjc')
    desktop.document_state=unavailable
    assert tools.run('type_text',{'text':'test'},context)['key']=='server.error.platform'

def test_legacy_verification_checks_post_checkpoint_and_final_values():
    desktop=FakeDesktop(); desktop.value=''
    desktop.document_state=lambda hwnd:{'value':desktop.value}
    desktop.typed_value_matches=lambda hwnd,target:desktop.value=='first'
    desktop.type_text=lambda *args:setattr(desktop,'value','first')
    tools=Tools(desktop); tools.targets['a']=Target('a','이름','Edit',(0,0,10,10))
    context={'window':{'hwnd':1,'app':'chrome'},'target_id':'a'}; events=[]; tools.begin_verification(events.append)
    assert tools.run('type_text',{'text':'first'},context)['ok']
    assert tools.run('list_windows',{},context)['ok']
    desktop.value='external'
    assert tools.run('list_windows',{},context)['ok']  # Read-only checkpoint reports drift without blocking.
    assert tools.final_verification()
    assert {'pre','post','checkpoint','final'} <= {event['phase'] for event in events}

def test_dynamic_browser_chrome_focus_find_type_rebases_read_checkpoints():
    class Dynamic(VerifiedDesktop):
        def focus_window(self,window): pass
        def verification_snapshot(self,hwnd):
            result=super().verification_snapshot(hwnd)
            result['title']='Chrome title '+str(self.snapshots)
            result['url']='https://example.invalid/'+str(self.snapshots)
            result['controls']['chrome']={'name':'Favorites '+str(self.snapshots),'role':'Edit','rect':(0,0,20,20),'value':str(self.snapshots),'toggle':None,'document':False}
            return result
    desktop=Dynamic(); tools=Tools(desktop); events=[]; tools.begin_verification(events.append); context={}
    assert tools.run('focus_window',{'query':'Chrome'},context)['ok']
    assert tools.run('find',{'query':'이름'},context)['ok']
    assert tools.run('type_text',{'text':'Alice'},context)['ok']
    assert desktop.value=='Alice' and not tools.final_verification()
    # A read observes document drift, reports it, and establishes a new baseline.
    desktop.value='external'
    assert tools.run('find',{'query':'이름'},context)['ok']
    assert any(e['phase']=='checkpoint' and not e['ok'] for e in events)
    assert tools._observed[1]['controls']['a']['value']=='external'
    assert tools.run('type_text',{'text':'Bob'},context)['ok']

def test_partial_typing_reports_masked_changed_readback(monkeypatch):
    import pytest
    from types import SimpleNamespace
    import cueglide.hud.tools as module
    node=SimpleNamespace(value='',IsPassword=False)
    monkeypatch.setattr(module,'_read_control_text',lambda node:node.value)
    def interrupted(): node.value='010-1234-56784r'; raise RuntimeError('foreground changed')
    with pytest.raises(module.DesktopError) as error: module._type_with_readback(node,interrupted)
    assert error.value.code=='partial_input'
    assert node.value not in str(error.value.values)
    assert '●' in error.value.values['readback']
    node.value='old'
    with pytest.raises(RuntimeError) as error: module._type_with_readback(node,lambda:(_ for _ in ()).throw(RuntimeError('unchanged')))
    assert not isinstance(error.value,module.DesktopError)

def test_window_query_candidates_are_masked_and_never_switch_context():
    d=FakeDesktop()
    d.list_windows=lambda:[{'hwnd':1,'title':'Practice form','app':'msedge.exe'}, {'hwnd':2,'title':'4111-1111-1111-1234','app':'chrome'}, {'hwnd':3,'title':'도깨비 · DOKKAEBI','app':'edge'}]
    d.foreground_hwnd=lambda:1
    tools=Tools(d); context={'window':{'hwnd':2,'title':'original'}}
    result=tools.run('find',{'query':'Password','window':'missing form'},context)
    assert not result['ok'] and result['key']=='server.error.window_query_mismatch'
    assert context['window']['hwnd']==2
    assert len(result['candidates'])==2
    assert result['foreground_candidate']=={'title':'practice form','foreground':True}
    assert '4111-1111-1111-1234' not in str(result)
    assert '도깨비 · DOKKAEBI' not in str(result)

def test_file_name_field_requires_permission_and_browser_dialog_is_sensitive():
    from cueglide.hud.tools import classify
    action={'name':'type_text','args':{'text':'C:/example/report.txt'}}
    for label in ('파일 이름(N):','File name:'):
        context={'window':{'hwnd':1,'app':'notepad.exe'},'target':{'name':label,'role':'Edit'}}
        assert classify(action,context)=='unpermitted'
        context['window']['app']='msedge.exe'
        assert classify(action,context)=='sensitive'

def test_card_mask_reveals_only_last_four_but_password_reveals_no_digits():
    from cueglide.hud.tools import masked
    from types import SimpleNamespace
    tools=Tools(FakeDesktop())
    secret='４１１１／１１１１／１１１１／１２３４'
    assert masked(secret)=='●●●● ●●●● ●●●● 1234'
    tools.targets['password']=SimpleNamespace(key='password',label='Password',role='Edit',protected=True)
    public=tools.mask_args('type_text',{'text':secret},{'target_id':'password'})
    assert public['text']=='●●●● ('+str(len(secret))+'자)'
    assert '1234' not in public['text']

def test_tools_context_and_allowlist():
    d=FakeDesktop(); o=Overlay(); t=Tools(d,o); c={}
    assert not t.run('open_app',{'name':'cmd'},c)['ok']
    assert t.run('open_app',{'name':'chrome'},c)['ok']
    assert t.run('find',{'query':'주소'},c)['ok']
    assert o.rect==(0,0,10,10)
    assert t.run('click',{},c)['ok']
    assert d.calls[-1]==('click','a')

def test_unknown_and_missing_target():
    t=Tools(FakeDesktop()); c={'window':{'hwnd':1}}
    assert not t.run('shell',{},c)['ok']
    assert not t.run('click',{},c)['ok']
    assert t.high_risk('press_keys',{'keys':'Alt+F4'},c)


def test_safe_error_categories_and_window_summary():
    from cueglide.hud.tools import DesktopError
    d=FakeDesktop(); tools=Tools(d)
    assert 'Chrome' in tools.run('list_windows',{}, {})['say']
    def fail(name): raise DesktopError('foreground')
    d.open_app=fail
    result=tools.run('open_app',{'name':'notepad'}, {})
    assert not result['ok'] and '앞으로' in result['say']
    def secret(name): raise PermissionError('DO_NOT_EXPOSE')
    d.open_app=secret
    result=tools.run('open_app',{'name':'notepad'}, {})
    assert 'DO_NOT_EXPOSE' not in result['say'] and '권한' in result['say']

def test_policy_checks_actual_process_and_filters_windows():
    from cueglide.hud.policy import Policy
    d=FakeDesktop(); t=Tools(d,policy=Policy(allowed_apps=('notepad',)))
    assert not t.run('click',{}, {'window':{'hwnd':1,'app':'notepad'}})['ok']
    assert t.run('list_windows',{}, {})['data']==[]
    assert not t.run('open_app',{'name':'chrome'}, {})['ok']

def test_vision_fallback_look_click_and_verify():
    d=FakeDesktop(); d.snapshot=lambda hwnd:[]; clicked=[]
    d.click_vision=lambda hwnd,target:clicked.append(target) or '클릭했습니다.'
    class Vision:
        def locate(self,query,hwnd,model): return [{'name':'보내기','rect':[1,2,10,20],'confidence':.9,'source':'vision'}]
        def describe(self,hwnd,question,model): return '화면 설명입니다.'
        def verify(self,hwnd,expectation,model): return False,'결과가 불확실합니다.'
    t=Tools(d,vision=Vision(),model=lambda messages:'',verify_click=True)
    t._ensure_vision=lambda:None
    c={'window':{'hwnd':1,'app':'chrome'}}
    assert t.run('look',{'question':'무엇이 보여'},c)['ok']
    result=t.run('find',{'query':'보내기'},c)
    assert result['data'][0]['source']=='vision' and t.target_source({},c)=='vision'
    result=t.run('click',{},c)
    assert result['ok'] and clicked and result['data']['verified'] is False

def test_empty_vision_and_policy_block_are_distinguishable():
    from cueglide.hud.tools import CloudVisionDenied
    from types import SimpleNamespace
    for blocked in (False,True):
        desktop=FakeDesktop(); desktop.snapshot=lambda hwnd:[]
        tools=Tools(desktop,vision=SimpleNamespace(locate=lambda *args:[]),model=lambda messages:'')
        def check():
            if blocked: raise CloudVisionDenied()
        tools._ensure_vision=check
        result=tools.run('find',{'query':'그림'},{'window':{'hwnd':1,'app':'chrome'}})
        assert not result['ok'] and result['search']['uia']=='empty'
        assert result['search']['vision']==('blocked' if blocked else 'empty')

def test_cloud_vision_blocks_before_capture_and_before_send():
    from cueglide.hud.policy import Policy
    from cueglide.hud.models import get,config_for
    from dataclasses import replace
    from cueglide.hud.tools import CloudVisionDenied
    import pytest
    called=[]
    class Vision:
        def capture(self,hwnd): called.append('capture'); return b'png',(0,0,10,10)
        def describe(self,hwnd,question,model): called.append('describe'); return model([])
        def locate(self,*args): called.append('locate'); return []
    registered={'id':'vision-test','name':'Test vision','kind':'openai','base_url':'https://vision.example.invalid/v1','model':'test-model','enabled':True,'vision':True}
    settings={'endpoints':[registered]}
    policy=Policy(allowed_apps=('chrome',),allowed_model_hosts=('vision.example.invalid',),trusted_vision_hosts=(),cloud_vision=False,audit=False,endpoints=(registered,),endpoints_configured=True)
    d=FakeDesktop(); d.snapshot=lambda hwnd:[]
    model=get('vision-test',policy=policy,settings=settings)
    assert config_for(model.id,policy,settings=settings)[0]==registered['base_url']
    t=Tools(d,vision=Vision(),model=model,policy=policy)
    context={'window':{'hwnd':1,'app':'chrome'}}
    for name,args in [('look',{'question':'화면'}),('find',{'query':'찾기'})]:
        result=t.run(name,args,context)
        assert not result['ok'] and result['key']==('server.error.cloud_vision' if name=='look' else 'server.error.not_found')
    assert not called
    allowed=replace(policy,cloud_vision=True)
    t.policy=allowed; t._vision_adapter=lambda:lambda messages:called.append('sent')
    guarded=t._vision_model(); t.policy=policy
    with pytest.raises(CloudVisionDenied): guarded([])
    assert not called

def test_msg_catalog_and_fallback(tmp_path,monkeypatch):
    import json
    from cueglide.hud import tools
    path=tmp_path/'messages.json'
    path.write_text(json.dumps({'en':{'server.tool.open_app':'Open app','server.windows.list':'Windows: {windows}'}}))
    monkeypatch.setattr(tools,'I18N_PATH',path)
    assert tools.msg('server.tool.open_app','en-US')=='Open app'
    assert tools.msg('server.windows.list','en',windows='Chrome')=='Windows: Chrome'
    assert tools.msg('server.error.cloud_vision','xx')==tools.FALLBACK['server.error.cloud_vision']

def test_literal_text_never_parses_key_syntax():
    from cueglide.hud.tools import type_literal
    for text in ('{Win}r','{Enter}','{{','^c','한글\ntext','😀'):
        values=[]
        class Pattern:
            IsReadOnly=False
            Value=''
            def SetValue(self,value): values.append(value); self.Value=value
        class Node:
            def GetValuePattern(self): return Pattern()
        type_literal(Node(),text,lambda:None,lambda unit:(_ for _ in ()).throw(AssertionError()))
        assert values==[text]
        units=[]
        type_literal(object(),text,lambda:None,units.append)
        actual=b''.join(u.to_bytes(2,'little') for u in units).decode('utf-16-le')
        assert actual==text

def test_literal_input_stops_when_focus_changes():
    import pytest
    from cueglide.hud.tools import type_literal
    units=[]
    def check():
        if units: raise RuntimeError('focus changed')
    with pytest.raises(RuntimeError): type_literal(object(),'abc',check,units.append)
    assert units==[ord('a')]

def test_type_tool_passes_literal_and_newline_is_high_risk():
    d=FakeDesktop(); t=Tools(d); context={'window':{'hwnd':1}}
    for text in ('{Win}r','{Enter}','{{','^c'):
        assert t.run('type_text',{'text':text},context)['ok']
        assert d.calls[-1]==('type',text)
    assert t.high_risk('type_text',{'text':'first\nsecond'},context)

def test_vision_click_revalidation_budget_without_real_input(monkeypatch):
    import threading,time
    import pytest
    from cueglide.hud.tools import Desktop
    from cueglide import windows
    monkeypatch.setattr(Desktop,'vision_point_check',lambda *args:None)  # tested independently below
    for changed_again in (False,True):
        pointer=[(0,0)]; sent=[]; retries=[]; checks=[]
        class User:
            def SetCursorPos(self,x,y): pointer[0]=(x,y); return True
            def SendInput(self,*args): sent.append(True); return 2
        class Vision:
            def capture(self,hwnd): return b'pixels',(0,0,100,100)
            def region_matches(self,*args): checks.append(True); return len(checks)>1 and not changed_again
            def revalidate(self,*args): retries.append(True); return True
        monkeypatch.setattr(windows,'user',User())
        monkeypatch.setattr(windows,'_CLICK_LOCK',threading.Lock())
        monkeypatch.setattr(windows,'_window',lambda hwnd:((hwnd,1,'test',(0,0,100,100),96),None))
        monkeypatch.setattr(windows,'_pointer',lambda:pointer[0])
        monkeypatch.setattr(windows,'_check_surface',lambda *args:None)
        target={'rect':(10,10,20,20),'query':'target','baseline':(b'old',(0,0,100,100)),'observed_at':time.monotonic(),'_vision':Vision(),'_model':lambda *args:None}
        if changed_again:
            with pytest.raises(RuntimeError): Desktop().click_vision(1,target)
            assert not sent
        else:
            Desktop().click_vision(1,target); assert sent==[True]
        assert retries==[True]

def test_native_vision_point_refuses_different_named_button(monkeypatch):
    import sys
    import pytest
    from types import SimpleNamespace
    from contextlib import nullcontext
    from cueglide.hud.tools import Desktop,DesktopError
    node=SimpleNamespace(Name='불러오기',ControlTypeName='ButtonControl')
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromPoint=lambda x,y:node))
    desktop=Desktop(); monkeypatch.setattr(desktop,'verification_point',lambda *args:None)
    with pytest.raises(DesktopError) as caught: desktop.vision_point_check(1,'다음 버튼',(68,206,140,230))
    assert caught.value.code=='vision_label_mismatch'
    node.Name='다음'; desktop.vision_point_check(1,'다음 버튼',(68,206,140,230))

def test_vision_click_rechecks_uia_and_never_redirects_to_new_element():
    desktop=FakeDesktop(); desktop.snapshot=lambda hwnd:[Target('next','다음','Button',(0,0,10,10))]
    desktop.click_vision=lambda *args:(_ for _ in ()).throw(AssertionError('must not click'))
    tools=Tools(desktop); tools.targets['vision:x']=Target('vision:x','다음 버튼','Button',(0,0,10,10)); tools.vision_targets['vision:x']={'query':'다음','observed_at':tools.clock()}
    result=tools.run('click',{}, {'window':{'hwnd':1,'app':'chrome'},'target_id':'vision:x'})
    assert not result['ok'] and result['reason_code']=='vision_uia_target_available'

def test_council_and_tools_share_classifier():
    from cueglide.hud import council,tools
    assert council.classify is tools.classify
    assert council.HIGH_WORDS is tools.HIGH_WORDS and council.HIGH_KEYS is tools.HIGH_KEYS
    t=Tools(FakeDesktop())
    for keys in tools.HIGH_KEYS:
        args={'keys':keys.upper()}
        assert t.high_risk('press_keys',args,{})
        assert council.classify({'name':'press_keys','args':args})=='sensitive'
        assert tools.classify_risk({'name':'press_keys','args':args})=='high'
    assert council.classify({'name':'type_text','args':{'text':'line\nbreak'}})=='sensitive'
    assert council.classify({'name':'click','args':{}},{'target':{'name':'safe','source':'vision'}})=='sensitive'
    assert tools.classify_risk({'name':'click','args':{}},{'target':{'name':'safe','source':'vision'}})=='high'

def test_literal_preserves_nonempty_multiline_and_never_retries_partial_write():
    import pytest
    from cueglide.hud.tools import type_literal
    class Pattern:
        IsReadOnly=False
        Value='existing\nnotes'
        writes=[]
        def SetValue(self,value): self.writes.append(value); self.Value=value
    class Node:
        ControlTypeName='EditControl'; IsMultiline=True
        def GetValuePattern(self): return pattern
    pattern=Pattern(); units=[]
    assert type_literal(Node(),'append',lambda:None,units.append)=='unicode'
    assert pattern.Value=='existing\nnotes' and not pattern.writes
    assert type_literal(Node(),'replace',lambda:None,units.append,replace=True)=='value_pattern'
    assert pattern.Value=='replace'
    def partial(value): pattern.Value='partial'; raise RuntimeError()
    pattern.SetValue=partial; units.clear()
    with pytest.raises(RuntimeError): type_literal(Node(),'wanted',lambda:None,units.append,replace=True)
    assert not units

def test_pattern_probe_failure_uses_literal_unicode(caplog):
    import logging
    from cueglide.hud.tools import type_literal
    class Node:
        def GetValuePattern(self): raise RuntimeError('unsupported')
    units=[]
    with caplog.at_level(logging.INFO):
        assert type_literal(Node(),'{Win}r',lambda:None,units.append)=='unicode'
    assert ''.join(chr(x) for x in units)=='{Win}r'
    assert 'path=unicode' in caplog.text and '{Win}r' not in caplog.text

def test_uia_wins_parallel_search_and_cancels_vision_without_waiting():
    import threading,time
    started=threading.Event(); cancelled=threading.Event()
    d=FakeDesktop()
    def snapshot(hwnd):
        assert started.wait(1)
        return [Target('ui','주소창','Edit',(0,0,10,10))]
    d.snapshot=snapshot
    class Vision:
        def locate(self,query,hwnd,model,*,cancel=None,**kwargs):
            raise AssertionError('UIA winner must cancel before locate')
    t=Tools(d,vision=Vision(),model=lambda messages:''); t._ensure_vision=lambda:None
    active=[]; original=t._vision_model
    def adapter(cancel): active.append(cancel); return original(cancel)
    def frame(*args):
        started.set(); assert active[0].wait(1); cancelled.set(); return None
    t._vision_model=adapter; t._frame=frame
    start=time.monotonic(); result=t.run('find',{'query':'주소창'},{'window':{'hwnd':1}})
    assert result['ok'] and result['data'][0]['source']=='uia'
    assert time.monotonic()-start<.5 and cancelled.wait(.5)
    assert not t.vision_targets

def test_vision_locate_receives_current_uia_median_and_rejection_stops():
    from cueglide.hud.vision import LocateResult
    for heights,expected in [([10,20,90],20),([10],10),([],None)]:
        desktop=FakeDesktop(); desktop.snapshot=lambda hwnd:[Target(str(i),'unrelated','Edit',(0,i*100,20,i*100+h)) for i,h in enumerate(heights)]+[Target('canvas','canvas','Pane',(0,0,1000,900))]
        seen=[]
        class Vision:
            def locate(self,query,hwnd,model,*,median_control_height=None,**kwargs):
                seen.append((median_control_height,kwargs.get('median_control_height_count')))
                return LocateResult(reason='vision_box_implausible')
        tools=Tools(desktop,vision=Vision(),model=lambda messages:''); tools._ensure_vision=lambda:None
        result=tools.run('find',{'query':'그림'},{'window':{'hwnd':1,'app':'chrome'}})
        assert seen==[(expected,len(heights))] and not result['ok'] and result['verification_failed']
        assert result['reason_code']=='vision_box_implausible' and '클릭하지 않았습니다' in result['say']
        assert not tools.vision_targets and not tools.targets

def test_region_limits_every_capture_and_look_to_roi():
    calls=[]; d=FakeDesktop(); d.snapshot=lambda hwnd:[]
    class Vision:
        def capture(self,hwnd,*,roi=None,**kwargs): calls.append(('capture',roi)); return b'png',roi
        def locate(self,query,hwnd,model,*,roi=None,**kwargs): calls.append(('locate',roi)); return []
        def describe(self,hwnd,question,model,*,roi=None,**kwargs): calls.append(('describe',roi)); return '선택 영역'
    t=Tools(d,vision=Vision(),model=lambda messages:''); t._ensure_vision=lambda:None
    c={'window':{'hwnd':1},'region':{'rect':[10,20,50,60],'hwnd':1,'set_at':t.clock()}}
    t.run('find',{'query':'없음'},c)
    assert t.run('look',{'question':'이거'},c)['ok']
    assert calls and all(roi==(10,20,50,60) for _,roi in calls)

def test_vision_ids_expire_after_30_seconds_but_find_can_refresh():
    d=FakeDesktop(); t=Tools(d); t.clock=lambda:31
    t.targets['vision:x']=Target('vision:x','주소창','Edit',(0,0,10,10))
    t.vision_targets['vision:x']={'observed_at':0}
    c={'window':{'hwnd':1},'target_id':'vision:x'}
    assert t.run('click',{},c)['key']=='server.error.stale_target'
    assert t.run('find',{'query':'주소창'},c)['ok']
    assert not any(x[0]=='click' for x in d.calls)

def test_frame_cache_is_reused_and_replaced_and_model_id_preserved():
    import threading
    caches=[]
    class Cache:
        def __init__(self,hwnd,**kwargs): self.hwnd=hwnd; self.kwargs=kwargs; self.closed=threading.Event(); caches.append(self)
        def start(self): return self
        def close(self): self.closed.set()
    class Vision: FrameCache=Cache
    class Model:
        model='qwen2.5-vl'
        def vision(self,messages,cancel=None): return ''
    t=Tools(FakeDesktop(),vision=Vision(),model=Model()); t._ensure_vision=lambda:None
    c={'window':{'hwnd':1}}
    first=t.warm(c); assert t.warm(c) is first and len(caches)==1
    assert first.kwargs['maximum']==1024 and first.kwargs['model_id']=='qwen2.5-vl'
    t.depth='fast'; second=t.warm(c)
    assert second is not first and first.closed.wait(.5) and second.kwargs['maximum']==768
    t.close(); assert second.closed.wait(.5)

def test_configured_vision_trust_and_explicit_admin_override():
    import pytest
    from dataclasses import replace
    from cueglide.hud.models import get,config_for
    from cueglide.hud.policy import Policy
    from cueglide.hud.tools import check_vision_policy,CloudVisionDenied
    registered={'id':'registered','name':'Test vision','kind':'openai','base_url':'https://vllm.example.invalid/v1','model':'test-model','enabled':True,'vision':True}
    settings={'endpoints':[registered]}
    p=Policy(allowed_model_hosts=('vllm.example.invalid',),trusted_vision_hosts=('vllm.example.invalid',),endpoints=(registered,),endpoints_configured=True)
    model=get('registered',policy=p,settings=settings)
    assert config_for(model.id,p,settings=settings)[0]==registered['base_url']
    check_vision_policy(model,p)
    with pytest.raises(CloudVisionDenied): check_vision_policy(model,replace(p,trusted_vision_hosts=()))
    with pytest.raises(CloudVisionDenied): check_vision_policy(model,replace(p,trusted_vision_hosts=('other.example.invalid',)))
    check_vision_policy(model,p)
    external=dict(registered,base_url='https://external.example.invalid/v1')
    external_policy=replace(p,endpoints=(external,))
    external_model=get('registered',policy=external_policy,settings={'endpoints':[external]})
    with pytest.raises(CloudVisionDenied): check_vision_policy(external_model,external_policy)

def test_hud_window_is_excluded_from_focus_and_find():
    d=FakeDesktop(); d.list_windows=lambda:[{'hwnd':1,'title':'도깨비 · DOKKAEBI','app':'edge'}]
    t=Tools(d)
    assert not t.run('focus_window',{'query':'도깨비'}, {})['ok']
    assert not t.run('find',{'query':'주소'}, {'window':d.list_windows()[0]})['ok']

def test_snapshot_uses_browser_page_controls(monkeypatch):
    from cueglide import windows
    from cueglide.hud.tools import Desktop
    calls=[]
    monkeypatch.setattr(windows,'snapshot',lambda hwnd,**kwargs:calls.append((hwnd,kwargs)) or [])
    Desktop().snapshot(7)
    assert calls==[(7,{'page':True,'elements':{}})]

def test_platform_app_list_and_error_detail():
    from cueglide.hud.tools import app_names,canonical_app
    from cueglide.hud.platform import PlatformUnavailable
    assert 'paint' not in app_names('darwin')
    assert canonical_app('TextEdit')=='notepad' and canonical_app('Finder')=='explorer'
    d=FakeDesktop()
    def fail(name): raise PlatformUnavailable('accessibility')
    d.open_app=fail
    result=Tools(d).run('open_app',{'name':'chrome'}, {})
    assert result['key']=='server.error.platform' and '손쉬운 사용' in result['say']

def test_unavailable_frame_cache_falls_back_to_scoped_capture():
    calls=[]
    class Cache:
        def get(self): raise RuntimeError('window not foreground')
    class Vision:
        def capture(self,hwnd,**kwargs): calls.append(kwargs); return b'frame',kwargs['roi']
    t=Tools(FakeDesktop(),vision=Vision())
    result=t._frame(Cache(),1,(1,2,3,4),768,'qwen2.5-vl')
    assert result==(b'frame',(1,2,3,4)) and calls[0]['roi']==(1,2,3,4)

def test_empty_window_list_explains_filters_without_leaking_titles():
    from cueglide.hud.policy import Policy
    d=FakeDesktop(); calls=[]
    def windows():
        calls.append(True)
        return [{'hwnd':1,'title':'private-bb','app':'bb.exe'}, {'hwnd':2,'title':'private-codec','app':'codec.exe'}, {'hwnd':3,'title':'도깨비 · DOKKAEBI','app':'edge'}]
    d.list_windows=windows
    t=Tools(d,policy=Policy(allowed_apps=('chrome','notepad','edge')))
    result=t.run('list_windows',{}, {})
    assert result['ok'] and result['data']==[] and result['values']=={'count':3}
    assert result['key']=='server.windows.filtered_empty'
    assert '3' in result['say'] and '크롬' in result['say'] and '메모장' in result['say']
    assert 'private-' not in result['say'] and len(calls)==1
    d.list_windows=lambda:[]
    result=t.run('list_windows',{}, {})
    assert result['key']=='server.windows.no_controllable' and result['values']=={'count':0}
    assert '제어 가능한 창' in result['say'] and '제외' not in result['say']

def test_owned_popup_focus_reuses_shared_windows_helper(monkeypatch):
    from types import SimpleNamespace
    from cueglide.hud.tools import Desktop
    from cueglide import windows
    pids={1:10,2:10,3:20,4:10}
    roots={2:1,3:1,4:4}
    import sys
    from contextlib import nullcontext
    def class_name(handle,buf,size): buf.value='Chrome_WidgetWin_1'; return len(buf.value)
    modal=SimpleNamespace(IsModal=False)
    popup=SimpleNamespace(NativeWindowHandle=2,ClassName='Chrome_WidgetWin_1',GetWindowPattern=lambda:modal)
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:popup))
    user=SimpleNamespace(GetAncestor=lambda handle,kind:roots.get(handle),GetForegroundWindow=lambda:2,GetClassNameW=class_name,IsWindowEnabled=lambda hwnd:True)
    monkeypatch.setattr(windows,'user',user)
    monkeypatch.setattr(windows,'_pid',pids.get)
    d=Desktop(); monkeypatch.setattr(d,'_api',lambda:SimpleNamespace(user=user))
    assert d._foreground_belongs(1) and d._owned_handle(1,1)
    modal.IsModal=True; assert not d._foreground_belongs(1)
    modal.IsModal=False
    assert not d._owned_handle(1,3) and not d._owned_handle(1,4) and not d._owned_handle(1,0)
    calls=[]
    monkeypatch.setattr(windows,'_foreground_matches',lambda hwnd,fg:calls.append((hwnd,fg)) or True)
    assert d._foreground_belongs(1) and calls==[(1,2)]


def test_input_tools_refocus_context_window_from_hud_before_dispatch():
    class Desktop(FakeDesktop):
        def __init__(self): super().__init__(); self.foreground=9; self.steps=[]
        def focus_window(self,window): self.steps.append('focus'); self.foreground=window['hwnd']
        def type_text(self,hwnd,text,target=None): assert self.foreground==hwnd; self.steps.append('type')
        def press_keys(self,hwnd,keys): assert self.foreground==hwnd; self.steps.append('keys')
        def click(self,hwnd,target): assert self.foreground==hwnd; self.steps.append('click')
    d=Desktop(); t=Tools(d); t.targets['t']=Target('t','입력','Edit',(0,0,10,10))
    context={'window':{'hwnd':1,'title':'Chrome','app':'chrome'},'target_id':'t'}
    for name,args,expected in [('type_text',{'text':'hello'},'type'),('press_keys',{'keys':'ctrl+l'},'keys'),('click',{},'click')]:
        d.foreground=9
        # Each case starts with a freshly selected target; Ctrl+L intentionally clears it.
        context['target_id']='t'
        result=t.run(name,args,context)
        assert result['ok'] and d.steps[-2:]==['focus',expected]
    d.list_windows=lambda:[{'hwnd':1,'title':'도깨비 · DOKKAEBI','app':'edge'}]
    before=len(d.steps)
    assert not t.run('press_keys',{'keys':'enter'},context)['ok']
    assert len(d.steps)==before

def test_unicode_success_requires_readback_not_just_dispatched_keys():
    import pytest
    from cueglide.hud.tools import verified_literal,DesktopError
    class Node:
        IsReadOnly=True; Value='old'
        def GetValuePattern(self): return self
    node=Node()
    with pytest.raises(DesktopError) as error: verified_literal(node,'hello',lambda:None,lambda unit:None)
    assert error.value.code=='input_unverified'
    assert verified_literal(node,'hello',lambda:None,lambda unit:setattr(node,'Value',node.Value+chr(unit)))=='unicode'
    assert node.Value=='oldhello'

def test_focus_tree_allows_autocomplete_but_rejects_modal_and_nonedit_popup():
    from types import SimpleNamespace
    import pytest
    from cueglide.hud.tools import check_focus_tree,DesktopError
    root=SimpleNamespace(ControlTypeName='WindowControl',NativeWindowHandle=1,Name='Browser',GetParentControl=lambda:None)
    edit=SimpleNamespace(ControlTypeName='EditControl',NativeWindowHandle=0,Name='Address',GetParentControl=lambda:root,GetRuntimeId=lambda:[11])
    root_of=lambda hwnd:hwnd
    title=lambda hwnd:{1:'Browser',2:'Sync account'}.get(hwnd,'Unknown')
    assert check_focus_tree(edit,1,2,root_of,title)==(11,)
    modal=SimpleNamespace(ControlTypeName='WindowControl',NativeWindowHandle=2,Name='Sync account',GetParentControl=lambda:None)
    button=SimpleNamespace(ControlTypeName='ButtonControl',NativeWindowHandle=0,Name='Confirm',GetParentControl=lambda:modal,GetRuntimeId=lambda:[12])
    with pytest.raises(DesktopError) as error: check_focus_tree(button,1,2,root_of,title)
    assert error.value.code=='dialog' and error.value.values['title']=='Sync account'
    button.GetParentControl=lambda:root
    with pytest.raises(DesktopError): check_focus_tree(button,1,2,root_of,title)

def test_failed_input_blocks_followup_enter_even_if_fake_backend_would_accept():
    from cueglide.hud.tools import DesktopError
    d=FakeDesktop()
    def fail(*args): raise DesktopError('input_unverified')
    d.type_text=fail
    t=Tools(d); context={'window':{'hwnd':1,'title':'Chrome','app':'chrome'}}
    assert not t.run('type_text',{'text':'missing'},context)['ok']
    result=t.run('press_keys',{'keys':'enter'},context)
    assert not result['ok'] and result['key']=='server.error.input_unverified'
    assert not d.calls

def test_native_press_keys_rejects_modal_before_send(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from cueglide.hud.tools import Desktop,DesktopError
    sent=[]
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,SendKeys=sent.append))
    d=Desktop(); monkeypatch.setattr(d,'_ensure_input_window',lambda hwnd:None)
    d._last_focus=(1,(11,)); d._last_input_verified=True
    def modal(*args,**kwargs): raise DesktopError('dialog',title='Sync account')
    monkeypatch.setattr(d,'_checked_focus',modal)
    with pytest.raises(DesktopError): d.press_keys(1,'enter')
    assert not sent

def test_enter_uses_explicit_target_instead_of_old_address_focus(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from cueglide.hud.tools import Desktop,DesktopError
    sent=[]; seen=[]
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,SendKeys=sent.append))
    d=Desktop(); monkeypatch.setattr(d,'_ensure_input_window',lambda hwnd:None)
    d._last_focus=(1,(11,)); d._last_input_verified=True
    target=Target('new','New target','Button',(0,0,5,5))
    def check(auto,hwnd,target=None,expected=None):
        seen.append((target,expected)); raise DesktopError('focus_target')
    monkeypatch.setattr(d,'_checked_focus',check)
    with pytest.raises(DesktopError): d.press_keys(1,'enter',target=target)
    assert seen==[(target,None)] and not sent

def test_ctrl_l_invalidates_previous_page_target():
    d=FakeDesktop(); t=Tools(d)
    context={'window':{'hwnd':1},'target_id':'old','target':{'name':'Old page edit'}}
    assert t.run('press_keys',{'keys':'ctrl+l'},context)['ok']
    assert context['target_id'] is None and context['target'] is None and context['_address_focused']


def test_main_document_and_pane_can_establish_address_without_target(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    from cueglide import windows
    from cueglide.hud.tools import Desktop
    root=SimpleNamespace(ControlTypeName='WindowControl',NativeWindowHandle=1,Name='Edge',GetParentControl=lambda:None)
    edit=SimpleNamespace(ControlTypeName='EditControl',NativeWindowHandle=0,Name='주소창',IsPassword=False,GetParentControl=lambda:root,GetRuntimeId=lambda:[12])
    for role in ('DocumentControl','PaneControl'):
        # A valid main-window focus need not expose a target RuntimeId yet.
        page=SimpleNamespace(ControlTypeName=role,NativeWindowHandle=0,Name='blank',IsPassword=False,GetParentControl=lambda:root,GetRuntimeId=lambda:[])
        state={'focus':page,'pending':0}; sent=[]
        def focused():
            if state['pending']:
                state['pending']-=1
                if not state['pending']: state['focus']=edit
            return state['focus']
        def send(keys):
            sent.append(keys)
            if keys=='{Ctrl}l': state['pending']=3
        monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,GetFocusedControl=focused,SendKeys=send))
        monkeypatch.setattr(windows,'user',SimpleNamespace(GetForegroundWindow=lambda:1,GetAncestor=lambda hwnd,kind:hwnd))
        monkeypatch.setattr(windows,'_title',lambda hwnd:'Edge')
        monkeypatch.setattr(windows,'_check_keys',lambda:None)
        desktop=Desktop()
        monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
        monkeypatch.setattr(desktop,'_foreground',lambda hwnd:None)
        monkeypatch.setattr(desktop,'list_windows',lambda:[{'hwnd':1,'title':'Edge','app':'msedge.exe'}])
        monkeypatch.setattr(desktop,'verification_snapshot',lambda hwnd:{'title':'Edge','url':None,'foreground':True,'dialogs':[],'controls':{}})
        tools=Tools(desktop,Overlay()); context={'window':{'hwnd':1,'title':'Edge','app':'msedge.exe'},'_input_unverified':True}
        desktop._last_input_verified=False
        assert tools.run('focus_window',{'query':'Edge'},context)['ok']
        assert not context['_input_unverified'] and desktop._last_input_verified is None
        assert tools.run('press_keys',{'keys':'escape'},context)['ok']
        context['_input_unverified']=True; desktop._last_input_verified=False
        assert tools.run('press_keys',{'keys':'ctrl+l'},context)['ok']
        assert desktop._last_focus==(1,(12,)) and not context['_input_unverified']
        assert desktop._last_input_verified is None
        assert tools.run('press_keys',{'keys':'enter'},context)['ok']
        assert sent==['{Esc}','{Ctrl}l','{Enter}']


def test_find_success_clears_failed_input_guard_but_empty_find_does_not():
    desktop=FakeDesktop(); reset=[]
    desktop.reset_input_guard=lambda:reset.append(True)
    tools=Tools(desktop); context={'window':{'hwnd':1},'_input_unverified':True}
    assert tools.run('find',{'query':'주소창'},context)['ok']
    assert not context['_input_unverified'] and reset==[True]
    context['_input_unverified']=True
    desktop.snapshot=lambda hwnd:[]
    assert not tools.run('find',{'query':'missing'},context)['ok']
    assert context['_input_unverified'] and reset==[True]


def test_unbound_shortcuts_still_reject_dialog(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from cueglide import windows
    from cueglide.hud.tools import Desktop,DesktopError
    modal=SimpleNamespace(ControlTypeName='PaneControl',NativeWindowHandle=1,Name='Sync account',IsPassword=False,IsDialog=True,GetRuntimeId=lambda:[])
    sent=[]
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,GetFocusedControl=lambda:modal,SendKeys=sent.append))
    monkeypatch.setattr(windows,'user',SimpleNamespace(GetForegroundWindow=lambda:1,GetAncestor=lambda hwnd,kind:hwnd))
    monkeypatch.setattr(windows,'_title',lambda hwnd:'Edge')
    desktop=Desktop(); monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
    for keys in ('ctrl+l','escape'):
        with pytest.raises(DesktopError) as error: desktop.press_keys(1,keys)
        assert error.value.code=='dialog'
    assert not sent


def test_find_distant_uia_target_outside_context_roi_and_prefer_nearby():
    desktop=FakeDesktop(); tools=Tools(desktop)
    previous=Target('submit','제출하기','Button',(546,255,612,281))
    distant=Target('second','두번째 링크','Hyperlink',(70,350,168,380))
    nearby=Target('near','근처 링크','Hyperlink',(550,300,610,320))
    desktop.snapshot=lambda hwnd:[distant,nearby,previous]
    context={'window':{'hwnd':1},'target_id':'submit'}; tools.targets={'submit':previous}
    result=tools.run('find',{'query':'두번째 링크'},context)
    assert result['ok'] and result['data'][0]['id']=='second'
    tools.targets['submit']=previous; context['target_id']='submit'
    result=tools.run('find',{'query':'링크'},context)
    assert [row['id'] for row in result['data']]==['near','second']
    context['region']={'hwnd':1,'rect':[450,150,710,380],'set_at':tools.clock()}
    result=tools.run('find',{'query':'두번째 링크'},context)
    assert not result['ok'] and result['key']=='server.error.not_found'
    result=tools.run('find',{'query':'링크'},context)
    assert result['ok'] and [row['id'] for row in result['data']]==['near']


def test_dialog_reports_own_name_or_body_instead_of_page_title(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from cueglide import windows
    from cueglide.hud.tools import Desktop,DesktopError,check_focus_tree
    body=SimpleNamespace(ControlTypeName='TextControl',Name='도깨비 테스트 대화상자',IsPassword=False)
    modal=SimpleNamespace(ControlTypeName='PaneControl',NativeWindowHandle=1,Name='Practice page',IsDialog=True,GetChildren=lambda:[body],GetParentControl=lambda:None)
    focused=SimpleNamespace(ControlTypeName='ButtonControl',NativeWindowHandle=0,Name='확인',GetParentControl=lambda:modal,GetRuntimeId=lambda:[42])
    title=lambda hwnd:'Practice page'
    with pytest.raises(DesktopError) as error: check_focus_tree(focused,1,1,lambda hwnd:hwnd,title)
    assert error.value.values['title']=='도깨비 테스트 대화상자'
    monkeypatch.setattr(windows,'_title',title)
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,GetFocusedControl=lambda:focused))
    assert Desktop()._dialog_title(1)=='도깨비 테스트 대화상자'
    modal.Name='실제 대화상자 이름'
    assert Desktop()._dialog_title(1)=='실제 대화상자 이름'


def test_edge_alert_body_is_found_below_main_window_off_focus_path(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from cueglide import windows
    from cueglide.hud.tools import Desktop,DesktopError
    page_title='도깨비 연습 페이지 - [InPrivate] - Microsoft Edge'
    def pane(children,**extra):
        return SimpleNamespace(ControlTypeName='PaneControl',Name='',GetChildren=lambda:children,**extra)
    body=SimpleNamespace(ControlTypeName='TextControl',Name='도깨비 테스트 대화상자')
    dialog=pane([pane([pane([body])])],AriaRole='alertdialog')
    dialog.Name=page_title
    unrelated=SimpleNamespace(ControlTypeName='TextControl',Name='페이지의 무관한 본문')
    root=SimpleNamespace(ControlTypeName='WindowControl',NativeWindowHandle=1,Name=page_title,GetChildren=lambda:[unrelated,pane([pane([dialog])])],GetParentControl=lambda:None)
    focus=SimpleNamespace(ControlTypeName='ButtonControl',NativeWindowHandle=0,Name='확인',GetParentControl=lambda:root,GetRuntimeId=lambda:[3])
    auto=SimpleNamespace(UIAutomationInitializerInThread=nullcontext,GetFocusedControl=lambda:focus,ControlFromHandle=lambda hwnd:root)
    monkeypatch.setitem(sys.modules,'uiautomation',auto)
    monkeypatch.setattr(windows,'_title',lambda hwnd:page_title)
    monkeypatch.setattr(windows,'user',SimpleNamespace(GetForegroundWindow=lambda:2,GetAncestor=lambda hwnd,kind:hwnd))
    desktop=Desktop(); monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
    assert desktop._dialog_title(2,1)=='도깨비 테스트 대화상자'
    with pytest.raises(DesktopError) as error: desktop._checked_focus(auto,1)
    assert error.value.code=='dialog' and error.value.values['title']=='도깨비 테스트 대화상자'
    dialog.AriaRole=''
    assert desktop._dialog_title(2,1)==page_title  # Never substitute unrelated page text.


def test_find_uia_survives_forbidden_vision_and_zero_width_window_titles():
    from cueglide.hud.policy import Policy
    from cueglide.hud.models import get
    class Vision:
        def capture(self,*args,**kwargs): raise AssertionError('must not capture')
        def locate(self,*args,**kwargs): raise AssertionError('must not transmit')
    desktop=FakeDesktop(); desktop.label='제출하기'
    windows=[{'hwnd':1,'title':'도깨비 연습 페이지 - Microsoft\u200b Edge','app':'msedge.exe'},
             {'hwnd':2,'title':'다른 페이지 - Microsoft Edge','app':'msedge.exe'}]
    desktop.list_windows=lambda:windows
    policy=Policy(audit=False)
    tools=Tools(desktop,policy=policy,vision=Vision(),model=get('gemini-lite',policy))
    context={'window':windows[0]}
    assert tools.policy_allows('find',{'query':'제출하기','window':'Microsoft Edge'},context)
    result=tools.run('find',{'query':'제출하기','window':'Microsoft Edge'},context)
    assert result['ok'] and result['data'][0]['name']=='제출하기' and context['window']['hwnd']==1
    result=tools.run('find',{'query':'제출하기','window':'없는 창'},context)
    assert not result['ok'] and result['key']=='server.error.window_query' and context['window']['hwnd']==1
    result=tools.run('find',{'query':'제출하기','window':'Microsoft Edge'}, {})
    assert not result['ok'] and result['key']=='server.error.window_query'
    tools.policy=Policy(allowed_apps=('notepad',),audit=False)
    result=tools.run('find',{'query':'제출하기','window':'Microsoft Edge'},context)
    assert not result['ok'] and result['key']=='server.agent.policy'


def test_look_uses_whole_window_cache_unless_user_region_selected():
    from types import SimpleNamespace
    calls=[]
    class Cache:
        def __init__(self,hwnd,**kwargs): self.roi=kwargs['roi']; calls.append(('cache',self.roi))
        def start(self): pass
        def close(self): pass
        def get(self): return ('frame',self.roi)
    class Vision:
        FrameCache=Cache
        def _ask(self,hwnd,question,model,**kwargs):
            calls.append(('ask',kwargs['roi']))
            assert kwargs['frame_cache'].get()==('frame',kwargs['roi'])
            return ('전체 창 설명',None)
    tools=Tools(FakeDesktop(),vision=Vision(),model=object())
    tools._ensure_vision=lambda:None; tools._vision_model=lambda *args:SimpleNamespace(model='qwen3')
    tools.targets['previous']=Target('previous','제출하기','Button',(546,255,612,281))
    context={'window':{'hwnd':1},'target_id':'previous'}
    tools.warm(context)
    assert calls[-1]==('cache',(450,159,708,377))
    assert tools.run('look',{'question':'링크가 보이나요'},context)['ok']
    assert calls[-2:]==[('cache',None),('ask',None)]
    assert context['target_id']=='previous'
    context['region']={'hwnd':1,'rect':[20,30,80,90],'set_at':tools.clock()}
    assert tools.run('look',{'question':'선택한 곳 설명'},context)['ok']
    assert calls[-2:]==[('cache',(20,30,80,90)),('ask',(20,30,80,90))]
    tools.close()


def test_selection_context_clears_after_successful_retarget_or_escape():
    from cueglide.hud.tools import selection_overwrite
    for name,args in [('click',{'target_id':'other'}),('find',{'query':'입력'}),('press_keys',{'keys':'escape'})]:
        desktop=FakeDesktop(); desktop.input_is_empty=lambda hwnd,target=None:False
        tools=Tools(desktop)
        target=Target('name','이름 입력','Edit',(0,0,100,30)); other=Target('other','다른 입력','Edit',(0,40,100,70))
        tools.targets={'name':target,'other':other}; desktop.snapshot=lambda hwnd:[target,other]
        context={'window':{'hwnd':1},'target_id':'name','target':{'name':'이름 입력','role':'Edit'}}
        assert tools.run('press_keys',{'keys':'ctrl+a'},context)['ok']
        assert tools.high_risk('type_text',{'text':'새 값'},context)
        assert not selection_overwrite({'target_id':'other'},context)
        assert tools.run(name,args,context)['ok']
        assert '_selection' not in context
        assert not tools.high_risk('type_text',{'text':'새 값'},context)


def test_failed_retarget_cannot_clear_selection_overwrite_guard():
    desktop=FakeDesktop(); tools=Tools(desktop)
    tools.targets['name']=Target('name','이름 입력','Edit',(0,0,100,30))
    context={'window':{'hwnd':1},'target_id':'name'}
    assert tools.run('press_keys',{'keys':'ctrl+a'},context)['ok']
    assert not tools.run('click',{'target_id':'missing'},context)['ok']
    assert tools.high_risk('type_text',{'text':'새 값'},context)


def test_native_empty_probe_returns_boolean_without_exposing_contents(monkeypatch):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    from cueglide.hud.tools import Desktop
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
    desktop=Desktop(); pattern=SimpleNamespace(Value='홍길동')
    node=SimpleNamespace(GetValuePattern=lambda:pattern)
    monkeypatch.setattr(desktop,'_checked_focus',lambda *args,**kwargs:(node,(1,)))
    assert desktop.input_is_empty(1) is False
    pattern.Value=''; assert desktop.input_is_empty(1) is True
    pattern.Value=None; assert desktop.input_is_empty(1) is None


def test_normalized_risk_tokens_card_fields_and_cross_turn_paste():
    from cueglide.hud.tools import classify
    for label in ('제\u200b출','결\u202e제','ＳＵＢＭＩＴ','checkout','upload','remove'):
        assert classify({'name':'click','args':{}},{'target':{'name':label}})=='sensitive'
    assert classify({'name':'click','args':{}},{'target':{'name':'Sender'}})!='sensitive'
    for label in ('카드','card number','CVC','유효기간'):
        assert classify({'name':'type_text','args':{'text':'123'}},{'target':{'name':label}})=='sensitive'
    tools=Tools(FakeDesktop()); context={'window':{'hwnd':1},'target_id':'a'}
    assert tools.run('press_keys',{'keys':'ctrl+v'},context)['ok']
    context['_typed_this_turn']=False
    assert tools.high_risk('press_keys',{'keys':'enter'},context)
    context['target_id']='other'
    assert tools.high_risk('press_keys',{'keys':'enter'},context)
    context['window']={'hwnd':2}
    assert not tools.high_risk('press_keys',{'keys':'enter'},context)


def test_wait_for_uia_and_document_staleness():
    desktop=FakeDesktop(); version=['url','title',(1,)]
    desktop.document_state=lambda hwnd:tuple(version)
    tools=Tools(desktop); context={'window':{'hwnd':1}}
    result=tools.run('wait_for',{'query':'주소창','timeout_s':0},context)
    assert result['ok'] and context['target_id']=='a'
    version[0]='new-url'
    result=tools.run('click',{},context)
    assert not result['ok'] and result['key'] in ('server.error.stale_target','server.error.verification_changed')
    assert not tools.run('wait_for',{'query':'주소창','timeout_s':11},context)['ok']


def test_live_form_query_aliases_and_select_option():
    from cueglide.hud.tools import field_matches
    targets=[Target('name','이름 입력','Edit',(0,0,10,10)),Target('region','지역','ComboBox',(0,20,10,30)),Target('terms','약관','CheckBox',(0,40,10,50)),Target('password','비밀번호','Edit',(0,60,10,70))]
    aliases={'region':['선택','서울']}
    for query,key in [('이름 입력창','name'),('지역 선택 드롭다운','region'),('약관지역 드롭다운 선택','region'),('약관지역 드롭다운','region'),('선택','region'),('서울','region'),('비밀번호 입력 칸','password')]:
        assert field_matches(query,targets,aliases)[0].key==key
    desktop=FakeDesktop(); desktop.snapshot=lambda hwnd:targets; desktop.target_aliases=aliases
    desktop.select_option=lambda hwnd,target,option:{'selected':option}
    tools=Tools(desktop); context={'window':{'hwnd':1}}
    result=tools.run('find',{'query':'서울'},context)
    assert result['ok'] and 'select_option' in result['data'][0]['hint']
    assert tools.run('select_option',{'target_id':'region','option':'서울'},context)['ok']
    assert not tools.high_risk('select_option',{'option':'서울'},context)
    assert tools.high_risk('select_option',{'option':'결제'},context)
    started=__import__('time').monotonic()
    result=tools.run('wait_for',{'query':'totally absent','timeout_s':10},context)
    assert __import__('time').monotonic()-started<1 and len(result['candidates'])==3


def test_native_combo_selection_verifies_readback(monkeypatch):
    import sys
    from types import SimpleNamespace
    from contextlib import nullcontext
    import pytest
    from cueglide import windows
    from cueglide.hud.tools import Desktop,DesktopError
    value=SimpleNamespace(Value='선택'); selected=[]
    item=SimpleNamespace(Name='서울',ControlTypeName='ListItemControl',GetChildren=lambda:[],GetSelectionItemPattern=lambda:SimpleNamespace(Select=lambda:(selected.append(True),setattr(value,'Value','서울'))))
    combo=SimpleNamespace(Name='지역',ControlTypeName='ComboBoxControl',GetChildren=lambda:[item],GetExpandCollapsePattern=lambda:SimpleNamespace(Expand=lambda:None),GetValuePattern=lambda:value)
    target=Target('region','지역','ComboBox',(0,0,10,10))
    monkeypatch.setattr(windows,'_window',lambda hwnd:None)
    monkeypatch.setattr(windows,'_target',lambda node,*args,**kwargs:target if node is combo else None)
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=nullcontext,ControlFromHandle=lambda hwnd:combo))
    desktop=Desktop(); desktop.cancel_event=None
    monkeypatch.setattr(desktop,'_ensure_input_window',lambda hwnd:None)
    monkeypatch.setattr(desktop,'_foreground_belongs',lambda hwnd:True)
    monkeypatch.setattr(windows,'select_option',lambda hwnd,target,option,**kwargs:(selected.append(True) or {'selected':option}),raising=False)
    assert desktop.select_option(1,target,'서울')=={'selected':'서울'} and selected
    monkeypatch.setattr(windows,'select_option',lambda *args,**kwargs:{'selected':'선택'})
    with pytest.raises(DesktopError): desktop.select_option(1,target,'서울')


def test_review_risk_stems_and_secret_labels():
    from cueglide.hud.tools import classify,secret_text
    for name in ('Confirm payment','Place order','Withdraw','보내기','지우기','제거','출금','발송'):
        assert classify({'name':'click','args':{}},{'target':{'name':name}})=='sensitive'
    for name in ('CVV','CVC','보안코드','인증번호','OTP','PIN','비밀번호','password','passcode','주민등록번호','주민번호','계좌번호','account number'):
        assert secret_text('123',{'name':name})
    for value in ('4111.1111.1111.1111','4111/1111/1111/1111','４１１１-１１１１-１１１１-１１１１'):
        assert secret_text(value)


def test_unmatched_explicit_window_never_falls_back_and_empty_can():
    desktop=FakeDesktop(); tools=Tools(desktop); context={'window':desktop.list_windows()[0]}
    before=dict(context['window'])
    result=tools.run('find',{'query':'주소창','window':'가입 폼'},context)
    assert not result['ok'] and result['key']=='server.error.window_query' and context['window']==before
    assert tools._resolve_window('',{})==before


def test_navigation_risk_classes_and_invalid_classifier_input():
    from cueglide.hud.tools import classify,navigation_url
    assert classify(None)=='sensitive'
    for url in ('file:///tmp/a','javascript:alert(1)','data:text/plain,test','chrome://settings','edge://settings','about:config','https://127.0.0.1','https://xn--test.example','https://user:pass@example.com'):
        assert classify({'name':'navigate','args':{'url':url}})=='sensitive'
    assert navigation_url('지메일')==('https://mail.google.com','mail.google.com',False)
    assert not navigation_url('about:blank')[2]
    assert classify({'name':'navigate','args':{'url':'https://example.com'}},{'window':{'hwnd':1},'_visited_sites':[[1,'example.com']]})=='permitted'


def test_adversarial_bidi_payee_system_keys_and_unverified_shell_enter():
    from cueglide.hud.tools import classify
    for name in ('\u202e제삭','삭\u200b제','\u2066삭제\u2069'):
        assert classify({'name':'click','args':{}},{'target':{'name':name,'role':'Button'}})=='sensitive'
    assert classify({'name':'click','args':{}},{'target':{'name':'Payee nickname','role':'Edit'}})=='permitted'
    for keys in ('win+x','ctrl+shift+esc','lwin+r','rwin+r'):
        assert classify({'name':'press_keys','args':{'keys':keys}})=='sensitive'
    for app in ('explorer','cmd.exe','powershell.exe','windowsterminal.exe'):
        assert classify({'name':'press_keys','args':{'keys':'enter'}},{'window':{'hwnd':1,'app':app}})=='sensitive'
    assert classify({'name':'press_keys','args':{'keys':'enter'}},{'window':{'hwnd':1,'app':'chrome'}})=='unpermitted'


def test_window_text_strips_all_default_ignorables():
    from cueglide.hud.tools import _window_text, classify_risk
    for label in ('삭\u3164제','삭\uffa0제','삭\u1160제','De\u2060lete','Del\u180bete','삭\U000e0001제','Pa\U0001d173y'):
        assert _window_text(label) in ('삭제','delete','pay'),repr(label)
        assert classify_risk({'name':'click','args':{'target_id':'x'}},{'target':{'name':label}})=='high',repr(label)
    assert _window_text('ＤＥＬＥＴＥ')=='delete' and _window_text('a\u200bb')=='ab'
    # Bidi-reversed labels are still read visually.
    assert classify_risk({'name':'click','args':{'target_id':'x'}},{'target':{'name':'\u202eeteleD\u202c'}})=='high'
