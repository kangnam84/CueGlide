"""Hermetic model tests: synthetic hosts, fake transports, no user config."""
import io
import json
import threading
from types import SimpleNamespace
import pytest
from cueglide.hud import models as m
from cueglide.hud import acp
from cueglide.hud.policy import Policy

_real_provider_catalog = m._provider_catalog


def endpoint(**updates):
    return dict({'id':'test-server','name':'Test server','kind':'openai',
                 'base_url':'https://vllm.example.invalid/v1','model':'qwen-test',
                 'vision':True,'enabled':True},**updates)


def settings(**updates):
    return dict({'endpoints':[endpoint()],'subscriptions':{'claude':False,'codex':False}},**updates)


@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(m,'_home',lambda:tmp_path)
    monkeypatch.setattr(m,'_catalog_cache',{})
    monkeypatch.setattr(m,'_catalog_credentials',{})
    monkeypatch.setattr(m,'_context_windows',{})
    monkeypatch.setattr(m,'_http_pool',{})
    monkeypatch.delenv('DOKKAEBI_ALLOW_CLAUDE_CLI',raising=False)
    monkeypatch.delenv('DOKKAEBI_GEMINI_KEY',raising=False)
    monkeypatch.setattr(m,'_provider_catalog',lambda provider,policy=None:{
        f:{'id':('claude-'+f+'-5-5' if provider=='claude' else 'gpt-6.3-'+f), 'context_window':32768}
        for f,r in m.FAMILY_RANK.get(provider,{}).items() if r>0} if provider!='gemini' else {})


def test_empty_registry_has_no_private_endpoint():
    rows=m.registry(settings={})
    assert [r.id for r in rows]==['gemini-hydrogen']
    assert not rows[0].available
    assert m.DEFAULT_HOSTS==() and m.allowed_hosts(Policy())==()


def test_registered_registry_context_and_no_key(monkeypatch):
    seen=[]
    def request(url,key,*args):
        seen.append((url,key));return {'data':[{'id':'qwen-test','max_model_len':65536}]}
    monkeypatch.setattr(m,'_request',request)
    rows=m.registry(settings=settings(),secret_getter=lambda _: 'fixture-key')
    assert rows[0].id=='test-server' and rows[0].available
    assert rows[0].context_window==65536
    assert 'fixture-key' not in repr(rows)


@pytest.mark.parametrize('url',['file:///tmp/a','javascript:alert(1)','https://user:pass@example.invalid','https://example.invalid/?key=x'])
def test_bad_endpoint_url(url):
    assert not m.probe(endpoint(base_url=url))['ok']


def test_disabled_never_calls(monkeypatch):
    monkeypatch.setattr(m,'_request',lambda *a:pytest.fail('network'))
    with pytest.raises(m.ModelError) as e:
        m.get('test-server',settings=settings(endpoints=[endpoint(enabled=False)])).chat([])
    assert e.value.code=='disabled'
    with pytest.raises(m.ModelError): m.get('not-registered',settings={})


def test_explicit_policy_and_empty_policy_endpoints():
    p=Policy(allowed_model_hosts=('allowed.example.invalid',))
    effective=m._effective_policy(p,settings())
    with pytest.raises(m.ModelError): m._check_host(endpoint()['base_url'],effective)
    assert m.endpoints(settings(),Policy(endpoints=(),endpoints_configured=True))==[]
    assert m.trusted_vision_hosts(m._effective_policy(None,settings()))=={'vllm.example.invalid'}


def test_probe_response_shape_and_key_echo(monkeypatch):
    row=dict(endpoint(),has_key=True,source='user',locked=False,command=None,args=[])
    monkeypatch.setattr(m,'_request',lambda *a:{'data':[{'id':'fixture-key','max_model_len':4096}]})
    result=m.probe(row,secret_getter=lambda _: 'fixture-key')
    assert not result['ok'] and 'fixture-key' not in json.dumps(result)


@pytest.mark.parametrize('depth,thinking,tokens',[('fast',False,1024),('balanced',False,4096),('deep',True,12000)])
def test_registered_qwen_options(monkeypatch,depth,thinking,tokens):
    seen=[]
    monkeypatch.setattr(m,'_request',lambda *a:seen.append(a[2]) or {'choices':[{'message':{'content':'ok','reasoning_content':'private fixture'}}]})
    result=m.get('test-server',settings=settings()).chat([],depth=depth)
    assert seen[0]['temperature']==0
    assert seen[0]['max_tokens']==tokens
    assert seen[0]['chat_template_kwargs']['enable_thinking'] is thinking
    assert result['content']=='ok' and result['_reasoning']=='private fixture'


def test_vision_trust_and_subscription_block(monkeypatch):
    p=Policy(trusted_vision_hosts=(),cloud_vision=False)
    monkeypatch.setattr(m,'_request',lambda *a:pytest.fail('sent'))
    with pytest.raises(m.ModelError): m.get('test-server',p,settings()).vision([])
    with pytest.raises(m.ModelError): m.get('claude-sonnet',settings=settings()).vision([])


def test_http_reuse_redirect_and_error(monkeypatch):
    instances=[]
    class Response:
        status=200;will_close=False
        def __init__(self):self.body=b'{"choices":[]}'
        def read(self,n=None):
            result=self.body if n is None else self.body[:n];self.body=self.body[len(result):];return result
    class Connection:
        sock=None
        def __init__(self,*a,**kw):instances.append(self);self.closed=False
        def request(self,*a,**kw):pass
        def getresponse(self):return Response()
        def close(self):self.closed=True
    monkeypatch.setattr(m.http.client,'HTTPSConnection',Connection)
    policy=m._effective_policy(None,settings())
    for _ in range(2):m._request(endpoint()['base_url'],'',{},policy=policy)
    assert len(instances)==1
    Response.status=302
    with pytest.raises(m.ModelError,match='리다이렉트'):m._request(endpoint()['base_url'],'',{},policy=policy)
    assert instances[0].closed


@pytest.mark.parametrize('code,expected',[(401,'auth'),(403,'auth'),(402,'spend'),(429,'spend'),(502,'unavailable')])
def test_error_codes(code,expected):
    with pytest.raises(m.ModelError) as err:m._http_failure(code)
    assert err.value.code==expected


@pytest.mark.parametrize('value',['context_length_exceeded','maximum context length is 2048','prompt is too long','input token count (200) exceeds maximum allowed (100)'])
def test_context_error(value):
    with pytest.raises(m.ContextExceeded) as err:m._raise_context_error(value+' fixture-secret')
    assert err.value.code=='context_exceeded' and 'fixture-secret' not in str(err.value)


def test_context_budget_estimate():
    m._remember_window('test-server',600000,'provider')
    assert m.context_window('test-server')==600000
    assert m.working_window('test-server')==65536
    assert m.working_window('test-server',10000)==10000
    assert m.context_window('unknown')==32768
    assert m.estimate_tokens([])==0
    assert m.estimate_tokens([{'role':'user','content':'hello 안녕'}])>0
    assert m.estimate_tokens([{'type':'image_url','image_url':'data:image/png;base64,'+'x'*100000}])==4100


def test_cancel_drops_late_response(monkeypatch):
    cancel=threading.Event();release=threading.Event()
    def slow(*a,**kw):release.wait(2);return {'content':'late'}
    model=m.get('test-server',settings=settings());monkeypatch.setattr(model,'_chat',slow)
    threading.Timer(.05,cancel.set).start()
    try:
        with pytest.raises(m.ModelCancelled):model.chat([],cancel=cancel)
    finally:release.set()


@pytest.mark.parametrize('code',['auth','spend','context_exceeded','model_error'])
def test_no_fallback_on_permanent_errors(monkeypatch,code):
    calls=[];events=[]
    def chat(self,*a,**kw):calls.append(self.id);raise m.ModelError('fixture',code=code)
    monkeypatch.setattr(m.Model,'_chat',chat)
    with pytest.raises(m.ModelError):m.get('test-server',settings=settings(subscriptions={'claude':True}),emit=lambda *a:events.append(a)).chat([])
    assert calls==['test-server'] and not events


def test_enabled_fallback_once(monkeypatch):
    calls=[];events=[];monkeypatch.setattr(m,'_claude',lambda:'fake')
    def chat(self,*a,**kw):
        calls.append(self.id)
        if self.id=='test-server':raise m.ModelError('fixture',code='timeout')
        return {'content':'ok'}
    monkeypatch.setattr(m.Model,'_chat',chat)
    model=m.get('test-server',settings=settings(subscriptions={'claude':True}),emit=lambda *a:events.append(a),session_id='fixture')
    assert model.chat([])['content']=='ok'
    assert calls==['test-server','claude-sonnet']
    assert events[0][0]=='fallback' and events[0][1]['session_id']=='fixture'


def test_oversize_fallback_and_no_optin(monkeypatch):
    calls=[];events=[];monkeypatch.setattr(m,'_claude',lambda:'fake')
    def chat(self,*a,**kw):calls.append(self.id);raise m.ModelError('fixture',code='unavailable')
    monkeypatch.setattr(m.Model,'_chat',chat)
    with pytest.raises(m.ContextExceeded):m.get('test-server',settings=settings(subscriptions={'claude':True},contextBudget=8192),emit=lambda *a:events.append(a)).chat([])
    with pytest.raises(m.ModelError):m.get('test-server',settings=settings(),emit=lambda *a:events.append(a)).chat([])
    assert calls==['test-server','test-server'] and not events


def test_newest_families_and_migration(monkeypatch):
    monkeypatch.setattr(m,'_claude',lambda:'fake');monkeypatch.setattr(m,'_codex',lambda:['fake'])
    rows=m.registry(settings={'subscriptions':{'claude':True,'codex':True}})
    ids={r.id for r in rows}
    assert {'claude-sonnet','claude-opus','claude-fable','codex-sol','codex-astra'}<=ids
    assert 'claude-haiku' not in ids and 'codex-local' not in ids and 'gemini-lite' not in ids
    assert m.get('codex-local',settings={}).id=='codex-astra'
    assert m.get('gpt-6.2-sol',settings={}).id=='codex-sol'
    assert m.get('gemini-lite',settings={}).id=='gemini-hydrogen'


def test_catalog_ttl_and_last_good(monkeypatch):
    clock=[100000];calls=[]
    monkeypatch.setattr(m.time,'time',lambda:clock[0])
    def fetch(*a):calls.append(1);return {'astra':{'id':'gpt-6.3-astra','context_window':32768}}
    monkeypatch.setattr(m,'_provider_catalog',fetch)
    assert m._catalog('codex')['astra']['id']=='gpt-6.3-astra'
    clock[0]+=60;m._catalog('codex');assert len(calls)==1
    monkeypatch.setattr(m,'_provider_catalog',lambda *a:(_ for _ in ()).throw(OSError()))
    clock[0]+=86400
    assert m._catalog('codex')['astra']['id']=='gpt-6.3-astra'


@pytest.mark.parametrize('provider',['claude','codex'])
def test_environment_scrub_and_account(monkeypatch,provider):
    for key in ('CLAUDECODE','CLAUDE_CONFIG_DIR','ANTHROPIC_AUTH_TOKEN','CODEX_HOME','CODEX_THREAD_ID','OPENAI_API_KEY','BB_THREAD_TOKEN'):monkeypatch.setenv(key,'fixture')
    env=m._subscription_env(provider,{'config_dir':'explicit-account'})
    target='CLAUDE_CONFIG_DIR' if provider=='claude' else 'CODEX_HOME'
    assert env[target]=='explicit-account'
    assert all(k not in env for k in ('CLAUDECODE','ANTHROPIC_AUTH_TOKEN','CODEX_THREAD_ID','OPENAI_API_KEY','BB_THREAD_TOKEN'))


@pytest.mark.parametrize('id,expected',[('claude-sonnet','sonnet'),('claude-opus','opus'),('claude-fable','fable'),('codex-sol','gpt-6.3-sol'),('codex-astra','gpt-6.3-astra')])
def test_subscription_cli_model(monkeypatch,id,expected):
    monkeypatch.setattr(m,'_claude',lambda:'fake');monkeypatch.setattr(m,'_codex',lambda:['fake'])
    def run(args,**kwargs):
        assert args[args.index('--model')+1]==expected
        text='{"say":"ok","tool_calls":[]}'
        output={'result':text} if id.startswith('claude') else {'type':'item.completed','item':{'type':'agent_message','text':text}}
        return SimpleNamespace(returncode=0,stdout=json.dumps(output))
    monkeypatch.setattr(m.subprocess,'run',run)
    assert m.get(id,settings={'subscriptions':{'claude':True,'codex':True}}).chat([])['content']=='ok'


def test_account_failover_once(monkeypatch):
    records=[];calls=[]
    class Pool:
        def has_accounts(self,p):return True
        def select(self,p,s):return {'id':'one','config_dir':'one'}
        def record(self,*a):records.append(a)
        def failover(self,p,s,a):return {'id':'two','config_dir':'two'}
    def once(*args):
        account=args[-1];calls.append(account['id'])
        err=m.ModelError('limit',code='spend');err.account_outcome='rate_limited';raise err
    monkeypatch.setattr(m,'_subscription_chat_once',once)
    with pytest.raises(m.ModelError):m._subscription_chat('claude-sonnet',[],None,'balanced',{'subscriptions':{'claude':True}},Pool(),'session')
    assert calls==['one','two'] and records==[('one','rate_limited'),('two','rate_limited')]


def test_account_auth_no_failover(monkeypatch):
    class Pool:
        def has_accounts(self,p):return True
        def select(self,p,s):return {'id':'one'}
        def record(self,*a):assert a==('one','auth_error')
        def failover(self,*a):pytest.fail('auth failover')
    monkeypatch.setattr(m,'_subscription_chat_once',lambda *a:(_ for _ in ()).throw(m.ModelError('auth',code='auth')))
    with pytest.raises(m.ModelError):m._subscription_chat('claude-sonnet',[],None,'balanced',{'subscriptions':{'claude':True}},Pool())


def test_budget_reservation_release(monkeypatch,tmp_path):
    monkeypatch.setattr(m,'_request',lambda *a:(_ for _ in ()).throw(m.ModelError('timeout',code='timeout')))
    with pytest.raises(m.ModelError):m._paid_request('fake','',{},'gemini-4-hydrogen')
    saved=json.loads((tmp_path/'usage.json').read_text())
    assert not saved['pending'] and saved['usd']>0
    (tmp_path/'usage.json').write_text('{"usd":100}')
    with pytest.raises(m.ModelError) as err:m._paid_request('fake','',{},'gemini-4-hydrogen')
    assert err.value.code=='spend'


class RecordingIO(io.StringIO):
    def close(self):pass


def fake_acp(extra=None):
    messages=[{'id':1,'result':{'protocolVersion':1}}, {'id':2,'result':{'sessionId':'fake'}}]
    messages += [extra] if extra else [{'method':'session/update','params':{'update':{'sessionUpdate':'agent_message_chunk','content':{'type':'text','text':'hello'}}}}]
    messages += [{'id':3,'result':{'stopReason':'end_turn'}}]
    process=SimpleNamespace(stdin=RecordingIO(),stdout=RecordingIO('\n'.join(json.dumps(r) for r in messages)+'\n'),dead=False)
    process.poll=lambda:0 if process.dead else None
    process.kill=lambda:setattr(process,'dead',True)
    process.wait=lambda timeout:0
    return process


def test_acp_text_and_capabilities():
    process=fake_acp()
    assert acp.chat('registered-agent',[],'hello',env={},popen=lambda *a,**kw:process)=='hello'
    sent=[json.loads(line) for line in process.stdin.getvalue().splitlines()]
    assert [r['method'] for r in sent]==['initialize','session/new','session/prompt']
    assert sent[0]['params']['clientCapabilities']['terminal'] is False
    assert sent[1]['params']['mcpServers']==[] and process.dead


def test_acp_permission_denied():
    process=fake_acp({'id':9,'method':'session/request_permission','params':{}})
    with pytest.raises(acp.ACPError):acp.chat('registered-agent',[],'hello',env={},popen=lambda *a,**kw:process)
    assert json.loads(process.stdin.getvalue().splitlines()[-1])['result']['outcome']['outcome']=='cancelled'
    assert process.dead


def test_acp_tools_denied_and_precancel():
    process=fake_acp({'method':'session/update','params':{'update':{'sessionUpdate':'tool_call'}}})
    with pytest.raises(acp.ACPError):acp.chat('registered-agent',[],'hello',env={},popen=lambda *a,**kw:process)
    event=threading.Event();event.set()
    with pytest.raises(acp.ACPError):acp.chat('registered-agent',[],'hello',env={},cancel=event,popen=lambda *a,**kw:pytest.fail('spawn'))


def test_acp_requires_registration(monkeypatch):
    monkeypatch.setattr(acp,'chat',lambda *a,**kw:pytest.fail('spawn'))
    with pytest.raises(m.ModelError):m.get('unregistered-acp',settings={})
    row={'id':'agent','name':'Agent','kind':'acp','command':'agent','enabled':False,'vision':False}
    with pytest.raises(m.ModelError):m.get('agent',settings={'endpoints':[row]}).chat([])


def test_response_reasoning_private():
    reply=m._response('<think>private fixture</think>answer',[])
    assert reply['content']=='answer' and reply['_reasoning']=='private fixture'


def test_actual_fake_http_server_probe_and_chat():
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*a):pass
        def reply(self,data):
            body=json.dumps(data).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):self.reply({'data':[{'id':'qwen-fake','max_model_len':64000}]})
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.reply({'choices':[{'message':{'content':'hello'}}]})
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    row=endpoint(base_url='http://127.0.0.1:'+str(server.server_port)+'/v1',model='')
    try:
        result=m.probe(row)
        assert result['ok'] and result['max_model_len']==64000 and result['models']==['qwen-fake']
        assert m.get(row['id'],settings={'endpoints':[row]}).chat([])['content']=='hello'
    finally:
        for idle in m._http_pool.values():
            for connection in idle:connection.close()
        server.shutdown();server.server_close();thread.join(2)


def test_acp_timeout_and_inflight_cancel():
    import sys
    # This subprocess is a test fixture, not an external agent or desktop tool.
    command='import time; time.sleep(10)'
    with pytest.raises(acp.ACPError) as err:
        acp.chat(sys.executable,['-c',command],'hello',env=dict(m.os.environ),timeout=.05)
    assert err.value.code=='timeout'
    event=threading.Event();threading.Timer(.05,event.set).start()
    with pytest.raises(acp.ACPError) as err:
        acp.chat(sys.executable,['-c',command],'hello',env=dict(m.os.environ),cancel=event,timeout=2)
    assert err.value.code=='cancelled'


def test_groups_labels_versions_and_hidden_families(monkeypatch):
    monkeypatch.setattr(m,'_request',lambda *a:{'data':[{'id':'qwen-fake'}]})
    monkeypatch.setattr(m,'_claude',lambda:'fake');monkeypatch.setattr(m,'_codex',lambda:['fake'])
    rows=m.registry(settings=settings(subscriptions={'claude':True,'codex':True}))
    by_id={r.id:r for r in rows}
    assert by_id['test-server'].kind=='openai'
    assert by_id['claude-sonnet'].label=='Claude Sonnet 5.5 · 구독'
    assert by_id['claude-fable'].kind=='subscription'
    assert by_id['codex-astra'].label=='GPT-6.3 Astra · 구독'
    assert by_id['gemini-hydrogen'].kind=='cloud' and not by_id['gemini-hydrogen'].available
    assert not any(x in by_id for x in ('claude-haiku','codex-luna','gemini-lite','codex-local'))


def test_reserved_endpoint_names_rejected():
    assert m.endpoints({'endpoints':[endpoint(id='claude-sonnet')]})==[]


def test_claude_unknown_version_has_no_stale_number(monkeypatch):
    monkeypatch.setattr(m,'_provider_catalog',lambda *a:(_ for _ in ()).throw(OSError()))
    assert m._family_label('claude','sonnet')=='Claude Sonnet · 구독'


def test_rank_unknown_is_hidden_and_latest_numeric(monkeypatch,tmp_path):
    # Exercise actual catalogue parser against an isolated provider metadata file.
    import importlib
    original=importlib.util.spec_from_file_location('model_catalog_fixture',m.__file__)
    module=importlib.util.module_from_spec(original)
    import sys
    sys.modules[original.name]=module
    try:
        original.loader.exec_module(module)
        monkeypatch.setenv('DOKKAEBI_CODEX_HOME',str(tmp_path))
        (tmp_path/'models_cache.json').write_text(json.dumps({'models':[
            {'slug':'gpt-6.2-astra','visibility':'list'},{'slug':'gpt-6.10-astra','visibility':'list'},
            {'slug':'gpt-99-unknown','visibility':'list'},{'slug':'gpt-99-luna','visibility':'list'}]}))
        rows=module._provider_catalog('codex')
        assert list(rows)==['astra'] and rows['astra']['id']=='gpt-6.10-astra'
    finally:sys.modules.pop(original.name,None)


def test_legacy_normalizer_and_no_input_mutation():
    row=endpoint(command=None,args=[])
    healed=m.endpoints({'endpoints':[row]})
    assert len(healed)==1 and 'command' not in healed[0] and 'args' not in healed[0]
    assert row['command'] is None and row['args']==[]
    agent={'id':'agent','name':'Agent','kind':'acp','command':'fake','args':[], 'base_url':None}
    assert 'base_url' not in m.endpoints({'endpoints':[agent]})[0]


@pytest.mark.parametrize('conflict',[{'command':'run-me'},{'args':['--execute']},{'command':''},{'args':None}])
def test_nonempty_or_unknown_legacy_conflicts_stay_invalid(conflict):
    assert m.endpoints({'endpoints':[endpoint(**conflict)]})==[]


def test_bad_user_row_isolated_from_all_families(monkeypatch):
    monkeypatch.setattr(m,'_claude',lambda:'fake');monkeypatch.setattr(m,'_codex',lambda:['fake'])
    monkeypatch.setattr(m,'_request',lambda *a:{'data':[{'id':'qwen-test'}]})
    config=settings(endpoints=[endpoint(command='conflict'),endpoint(id='good',command=None,args=[])],
                    subscriptions={'claude':True,'codex':True})
    rows=m.registry(settings=config)
    bad=next(row for row in rows if not row.enabled)
    assert not bad.available and bad.reason_key=='endpoints.bad_endpoint'
    assert {'good','gemini-hydrogen','claude-sonnet','codex-astra'}<={row.id for row in rows}
    assert m._effective_policy(None,config).allowed_model_hosts==('vllm.example.invalid',)


def test_bad_admin_row_raises():
    policy=Policy(endpoints=(endpoint(command='conflict'),),endpoints_configured=True)
    with pytest.raises(m.ModelError) as error:m.registry(policy=policy,settings={})
    assert error.value.code=='bad_endpoint'


def test_duplicate_user_row_isolated():
    rows,invalid=m._endpoint_rows({'endpoints':[endpoint(),endpoint()]})
    assert len(rows)==1 and len(invalid)==1 and not invalid[0].enabled


def test_gemini_native_and_compat_headers(monkeypatch):
    sent=[]
    class Response:
        status=200;will_close=False
        def __init__(self):self.body=io.BytesIO(b'{}')
        def read(self,n=-1):return self.body.read(n)
    class Connection:
        sock=None
        def __init__(self,*a,**kw):pass
        def request(self,method,path,**kw):sent.append((method,path,kw['headers']))
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(m.http.client,'HTTPSConnection',Connection)
    policy=Policy(allowed_model_hosts=('generativelanguage.googleapis.com',))
    base='https://generativelanguage.googleapis.com/v1beta/'
    m._request(base+'models?pageSize=1000','fixture-key',policy=policy)
    m._request(base+'openai/chat/completions','fixture-key',{},policy=policy)
    assert sent[0][2]['x-goog-api-key']=='fixture-key' and 'Authorization' not in sent[0][2]
    assert sent[1][2]['Authorization']=='Bearer fixture-key' and 'x-goog-api-key' not in sent[1][2]
    assert 'fixture-key' not in sent[0][1] and 'fixture-key' not in sent[1][1]


def test_gemini_catalog_paging_rank_prices_and_refresh(monkeypatch):
    from urllib.parse import urlsplit,parse_qs
    monkeypatch.setattr(m,'_gemini_key',lambda:'fixture-key')
    monkeypatch.setattr(m,'_provider_catalog',_real_provider_catalog)
    calls=[]
    def request(url,*args):
        query=parse_qs(urlsplit(url).query);calls.append(query)
        assert query['pageSize']==['1000']
        names=['hydrogen','carbon','argon','neon','helium','flash-lite','unknown']
        if 'pageToken' in query:return {'models':[]}
        return {'models':[{'name':'models/gemini-4-'+name,'supportedGenerationMethods':['generateContent']} for name in names],
                'nextPageToken':'fixture-next'}
    monkeypatch.setattr(m,'_request',request)
    monkeypatch.setattr(m,'_catalog_cache',{'gemini':{'attempted':m.time.time(),'models':{}}})
    rows=m.registry(settings={},refresh=True)
    by_id={r.id:r for r in rows}
    assert len(calls)==2 and calls[1]['pageToken']==['fixture-next']
    assert by_id['gemini-hydrogen'].available and by_id['gemini-carbon'].available
    assert by_id['gemini-hydrogen'].label=='Gemini 4 Hydrogen · 클라우드'
    for family in ('argon','neon','helium'):
        assert not by_id['gemini-'+family].available
        assert by_id['gemini-'+family].reason=='최신 모델 단가 검증 필요'
    assert 'gemini-flash-lite' not in by_id and 'gemini-unknown' not in by_id
    monkeypatch.setattr(m,'PRICES',{})
    assert all(not r.available and r.reason=='최신 모델 단가 검증 필요' for r in m.registry(settings={}))
    with pytest.raises(m.ModelError) as error:m._config('gemini-hydrogen')
    assert error.value.code=='spend'


@pytest.mark.parametrize('empty',[{},[],None])
def test_catalog_rejects_empty_success_and_retries(monkeypatch,caplog,empty):
    clock=[1000];calls=[]
    monkeypatch.setattr(m.time,'time',lambda:clock[0])
    def fetch(*args):calls.append(1);return empty
    monkeypatch.setattr(m,'_provider_catalog',fetch)
    assert m._catalog('codex')=={}
    assert m._catalog_cache['codex']['error_code']=='empty_catalog'
    assert 'updated' not in m._catalog_cache['codex']
    clock[0]+=59
    assert m._catalog('codex')=={} and len(calls)==1
    clock[0]+=1
    assert m._catalog('codex')=={} and len(calls)==2
    assert 'code=empty_catalog' in caplog.text


def test_catalog_failure_preserves_good_then_retries_and_key_change(monkeypatch,caplog,tmp_path):
    clock=[1000];key=['fixture-key-one'];calls=[]
    monkeypatch.setattr(m.time,'time',lambda:clock[0])
    monkeypatch.setattr(m,'_gemini_key',lambda:key[0])
    good={'hydrogen':{'id':'gemini-4-hydrogen'}}
    def fetch(*args):
        calls.append(1)
        if len(calls)==2:raise m.ModelError('sensitive-provider-body fixture-key-one',code='auth')
        return good
    monkeypatch.setattr(m,'_provider_catalog',fetch)
    assert m._catalog('gemini')==good
    clock[0]+=86400
    assert m._catalog('gemini')==good
    assert m._catalog_cache['gemini']['updated']==1000
    assert m._catalog_cache['gemini']['error_code']=='auth'
    assert m._catalog('gemini')==good and len(calls)==2
    key[0]='fixture-key-two'
    assert m._catalog('gemini')==good and len(calls)==3
    assert 'error_code' not in m._catalog_cache['gemini']
    persisted=(tmp_path/'model-catalog.json').read_text()
    assert 'fixture-key' not in persisted+caplog.text
    assert 'sensitive-provider-body' not in persisted+caplog.text
    assert 'code=auth' in caplog.text


@pytest.mark.parametrize('empty',[{},[]])
def test_server_model_list_registered_endpoint_repairs_empty_gemini_cache(monkeypatch,tmp_path,empty):
    from cueglide.hud.server import HUDServer
    monkeypatch.setattr(m,'_gemini_key',lambda:'fixture-key')
    monkeypatch.setattr(m,'_provider_catalog',_real_provider_catalog)
    # Reproduce the real HUD method and kwargs without starting desktop workers.
    server=object.__new__(HUDServer)
    server.lock=threading.RLock()
    server.policy=Policy(audit=False)
    server.settings_path=tmp_path/'settings.json'
    server.settings_path.write_text(json.dumps(settings()),encoding='utf-8')
    server.secrets_store=SimpleNamespace(get=lambda _:None)
    before=server.settings_path.read_bytes()
    (tmp_path/'model-catalog.json').write_text(json.dumps({'gemini':{
        'updated':m.time.time(),'attempted':m.time.time(),'models':empty}}))
    seen=[]
    def request(url,key,payload=None,timeout=3,policy=None):
        m._check_host(url,policy)
        seen.append(url)
        if 'generativelanguage.googleapis.com' in url:
            return {'models':[{'name':'models/gemini-4-'+family,
                              'supportedGenerationMethods':['generateContent']}
                             for family in ('hydrogen','carbon')]}
        return {'data':[{'id':'qwen-test'}]}
    monkeypatch.setattr(m,'_request',request)
    rows={r['id']:r for r in server.model_list()}
    assert rows['gemini-hydrogen']['available'] and rows['gemini-carbon']['available']
    assert rows['test-server']['available']
    assert any('pageSize=1000' in url for url in seen)
    assert server.settings_path.read_bytes()==before
    assert isinstance(json.loads((tmp_path/'model-catalog.json').read_text())['gemini']['models'],dict)


def test_gemini_explicit_admin_hosts_are_not_extended(monkeypatch):
    monkeypatch.setattr(m,'_gemini_key',lambda:'fixture-key')
    monkeypatch.setattr(m,'_provider_catalog',_real_provider_catalog)
    policy=Policy(allowed_model_hosts=('vllm.example.invalid',))
    def request(url,key,payload=None,timeout=3,policy=None):
        m._check_host(url,policy)
        return {'data':[{'id':'qwen-test'}]}
    monkeypatch.setattr(m,'_request',request)
    rows=m.registry(policy=policy,settings=settings())
    assert not next(r for r in rows if r.id=='gemini-hydrogen').available
    assert m._catalog_cache['gemini']['error_code']=='host_not_allowed'

@pytest.mark.parametrize('failure',[None,'send','receive'])
def test_vision_transport_http_ledger(monkeypatch,failure):
    events=[]; bodies=[]
    class Response:
        status=200;will_close=True
        def __init__(self):self.body=io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')
        def read(self,n=-1):return self.body.read(n)
    class Connection:
        sock=None
        def __init__(self,*a,**kw):pass
        def request(self,*a,**kw):
            bodies.append(kw['body'])
            if failure=='send':raise OSError('synthetic partial failure')
        def getresponse(self):
            if failure=='receive':raise OSError('synthetic response failure')
            return Response()
        def close(self):pass
    monkeypatch.setattr(m.http.client,'HTTPSConnection',Connection)
    model=m.get('test-server',settings=settings())
    messages=[{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,FAKE'}}]}]
    emit=lambda kind,row:events.append((kind,row))
    if failure:
        with pytest.raises(m.ModelError):model.vision(messages,emit=emit)
    else:assert model.vision(messages,emit=emit)=='ok'
    assert len(events)==1 and events[0][0]=='vision_transport'
    row=events[0][1]
    assert row['policy_decision']=='allowed'
    assert row['bytes_sent']==(0 if failure=='send' else len(bodies[0]))
    assert row['complete']==(failure!='send')
    assert row['endpoint_kind']=='cloud' and isinstance(row['epoch_ms'],int)
    assert 'example.invalid' not in json.dumps(row) and 'FAKE' not in json.dumps(row)


def test_vision_transport_policy_block_and_precancel(monkeypatch):
    events=[]
    model=m.get('test-server',settings=settings(),policy=Policy(trusted_vision_hosts=()))
    monkeypatch.setattr(m.http.client,'HTTPSConnection',lambda *a,**kw:pytest.fail('transport called'))
    emit=lambda kind,row:events.append(row)
    with pytest.raises(m.ModelError):model.vision([],emit=emit)
    assert len(events)==1 and events[0]['policy_decision']=='blocked'
    assert events[0]['bytes_sent']==0 and events[0]['complete'] is True
    event=threading.Event();event.set()
    with pytest.raises(m.ModelCancelled):model.vision([],cancel=event,emit=emit)
    assert len(events)==1

@pytest.mark.parametrize('selected,chat,expected',[
 ('test-server','claude-sonnet','test-server'),('auto','test-server','test-server'),
 ('auto','claude-sonnet',None),('auto','codex-astra',None),
 ('claude-sonnet','test-server','test-server'),('unknown','claude-sonnet',None),
 ('gemini-hydrogen','claude-sonnet','gemini-hydrogen')])
def test_resolve_independent_vision_model(monkeypatch,selected,chat,expected):
    monkeypatch.setattr(m,'_request',lambda *a,**kw:pytest.fail('network discovery'))
    config=settings(vision_model=selected)
    getter=lambda _: 'fixture-key'
    policy=Policy()
    current=m.get(chat,policy=policy,settings=config,secret_getter=getter,session_id='session')
    resolved=m.resolve_vision_model(config,chat_model=current)
    assert (resolved.id if resolved else None)==expected
    if resolved:
        assert resolved.policy is policy and resolved.secret_getter is getter
        assert resolved.session_id=='session'
    assert current.id==chat and config['vision_model']==selected


def test_vision_capability_filters_and_policy_override(monkeypatch):
    config=settings(endpoints=[endpoint(enabled=False)])
    assert not m.supports_vision('test-server',config)
    assert not m.supports_vision('gemini-unknown',config)
    assert not m.supports_vision('claude-opus',config)
    assert m.resolve_vision_model(config,chat_model='test-server') is None
    assert not m.supports_vision('test-server',settings(),Policy(endpoints_configured=True,endpoints=()))
    monkeypatch.setattr(m,'_request',lambda *a,**kw:{'data':[{'id':'qwen-test'}]})
    rows=m.vision_models(settings=settings())
    assert {r.id for r in rows}=={'test-server','gemini-hydrogen'}
    assert all(r.vision and r.enabled for r in rows)

@pytest.mark.parametrize('name,override,expected',[
 ('qwen-test',None,True),('qwen-test',False,False),
 ('other-test',None,False),('other-test',True,True)])
def test_model_vision_grounding_schema_contract(monkeypatch,name,override,expected):
    from cueglide.hud.vision import GROUNDING_SYSTEM,GROUNDING_SCHEMA
    sent=[]
    def request(url,key,payload,*a):
        sent.append(payload)
        return {'choices':[{'message':{'content':'{"control_box":[],"visible_text":"","absent":true}'}}]}
    monkeypatch.setattr(m,'_request',request)
    model=m.get('test-server',settings=settings(endpoints=[endpoint(model=name)]))
    messages=[{'role':'system','content':GROUNDING_SYSTEM},
              {'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,FAKE'}}]}]
    reply=model.vision(messages,structured_grounding=override)
    assert json.loads(reply)['absent'] is True
    assert len(sent)==1
    payload=sent[0]
    assert payload['temperature']==0
    assert ('response_format' in payload)==expected
    if expected:
        assert payload['response_format']=={'type':'json_schema','json_schema':{
            'name':'box','strict':True,'schema':GROUNDING_SCHEMA}}
        assert payload['max_tokens']==128
    if name.startswith('qwen'):assert payload['chat_template_kwargs']['enable_thinking'] is False
    sent.clear()
    model.vision([{'role':'user','content':'Describe this screen.'}])
    assert 'response_format' not in sent[0]  # look remains free-form


def test_grounding_schema_failure_has_no_retry(monkeypatch):
    from cueglide.hud.vision import GROUNDING_SYSTEM
    calls=[]
    def request(*args):
        calls.append(1)
        raise m.ModelError('Unsupported response format')
    monkeypatch.setattr(m,'_request',request)
    model=m.get('test-server',settings=settings())
    with pytest.raises(m.ModelError):model.vision([{'role':'system','content':GROUNDING_SYSTEM}])
    assert len(calls)==1
