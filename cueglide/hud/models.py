"""HUD model adapters. No credentials are included in errors or registry output."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.error
from urllib.parse import urlsplit
import threading
import time
import http.client
import math
import hashlib
import logging
from datetime import datetime, timezone
from types import SimpleNamespace


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    kind: str
    vision: bool
    tools: bool
    available: bool
    reason: str = ''
    depths: tuple[str, ...] = ('fast', 'balanced', 'deep')
    context_window: int = 32768
    context_window_source: str = 'conservative_fallback'
    enabled: bool = True
    reason_key: str = ''


class ModelError(RuntimeError):
    code = 'model_error'

    def __init__(self, message, code=None):
        super().__init__(message)
        if code is not None:
            self.code = code


class ContextExceeded(ModelError):
    code = 'context_exceeded'

    def __init__(self):
        super().__init__('모델의 대화 길이 한도를 초과했습니다. 새 세션으로 이어가세요.')


_context_windows = {}


def context_window(model_id):
    """No I/O: provider-discovered limit or conservative operational fallback."""
    return _context_windows.get(model_id, (32768, 'conservative_fallback'))[0]


def working_window(model_id, context_budget=65536):
    """Caller resolves settings/admin precedence and supplies effective budget."""
    if type(context_budget) is not int or context_budget < 1:
        context_budget = 65536
    return min(context_window(model_id), context_budget)


def _remember_window(model_id, value, source):
    if type(value) is int and 1024 <= value <= 10000000:
        _context_windows[model_id] = (value, source)


def estimate_tokens(messages):
    """Cheap estimate, not a tokenizer: ASCII/3 + 2/non-ASCII + framing.

    Image blocks reserve 4096 tokens without reading their base64 contents.
    No bounded error guarantee; include system/tool schemas in input if desired.
    """
    def count(value):
        if isinstance(value, str):
            if value.lstrip().lower().startswith('data:image/'):
                return 4096
            non_ascii = sum(ord(ch) > 127 for ch in value)
            return math.ceil((len(value) - non_ascii) / 3) + non_ascii * 2
        if isinstance(value, dict):
            if value.get('type') in ('image', 'image_url', 'input_image'):
                return 4096
            return 8 + sum(count(k) + count(v) for k, v in value.items()
                           if k not in ('_reasoning', 'reasoning', 'reasoning_content'))
        if isinstance(value, (list, tuple)):
            return sum(count(item) + 4 for item in value)
        return 1 if value is not None else 0
    return count(messages)


def _raise_context_error(value):
    """Inspect error-channel data only; never expose provider text/credentials."""
    if isinstance(value, bytes):
        value = value[:65536].decode('utf-8', errors='replace')
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    text = str(value)[:65536].lower()
    markers = ('context_length_exceeded', 'context_window_exceeded',
               'maximum context length', 'context length exceeded',
               'context window exceeded', 'exceeds the context window',
               'exceeds model context', 'prompt is too long', 'prompt too long',
               'input token count exceeds',
               'too many tokens in the input')
    if (any(marker in text for marker in markers)
            or re.search(r'input token count.{0,100}exceeds.{0,100}(maximum|limit)', text)):
        raise ContextExceeded()


def _http_failure(status, body=b''):
    if status in (400, 413, 422):
        _raise_context_error(body)
    if status in (401, 403):
        raise ModelError('모델 인증 또는 접근 권한을 확인하세요.', code='auth')
    if status in (402, 429):
        raise ModelError('모델 사용량 또는 지출 한도를 확인하세요.', code='spend')
    raise ModelError('모델 서버 HTTP ' + str(status),
                     code='unavailable' if status in (500, 502, 503, 504) else 'model_error')


DEFAULT_HOSTS = ()  # No built-in private endpoints.
CP_HOSTS = frozenset()


def _settings(settings=None):
    if isinstance(settings, dict):
        return settings
    try:
        value = json.loads((_home() / 'settings.json').read_text(encoding='utf-8-sig'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def normalize_endpoint(row):
    """Copy and heal only known empty legacy transport fields; never mutate input."""
    if not isinstance(row, dict):
        raise ValueError('endpoint must be an object')
    row = dict(row)
    if row.get('kind') == 'openai':
        if 'command' in row and row['command'] is None:
            del row['command']
        if 'args' in row and row['args'] == []:
            del row['args']
    elif row.get('kind') == 'acp' and 'base_url' in row and row['base_url'] is None:
        del row['base_url']
    return row


def _endpoint_rows(settings=None, policy=None):
    from .policy import validate_endpoints
    configured = getattr(policy, 'endpoints_configured', False)
    admin = getattr(policy, 'endpoints', ())
    is_admin = bool(configured or admin)
    rows = admin if is_admin else _settings(settings).get('endpoints', [])
    def validate(rows):
        validated = list(validate_endpoints(rows))
        if any(row['id'].startswith(('claude-', 'codex-', 'gemini-', 'gpt-')) for row in validated):
            raise ValueError('reserved model family ID')
        return validated
    if is_admin:
        try:
            return validate([normalize_endpoint(row) for row in rows]), []
        except (ValueError, TypeError, AttributeError):
            raise ModelError('등록된 관리자 모델 설정을 확인하세요.', code='bad_endpoint') from None
    if not isinstance(rows, list):
        rows = [None]
    valid, invalid, seen = [], [], set()
    for index, raw in enumerate(rows):
        try:
            if index >= 100:
                raise ValueError('too many endpoints')
            row = validate([normalize_endpoint(raw)])[0]
            if row['id'] in seen:
                raise ValueError('duplicate endpoint ID')
            seen.add(row['id'])
            valid.append(row)
        except (ValueError, TypeError, AttributeError):
            invalid.append(ModelSpec('invalid-endpoint-'+str(index),
                '잘못된 모델 설정 ('+str(index+1)+')', 'openai', False, False, False,
                '모델 설정을 수정하거나 삭제하세요.', enabled=False, reason_key='endpoints.bad_endpoint'))
    return valid, invalid


def endpoints(settings=None, policy=None):
    """Only validated rows can participate in host policy or model execution."""
    return _endpoint_rows(settings, policy)[0]


def _endpoint(id, settings=None, policy=None):
    return next((row for row in endpoints(settings, policy) if row['id'] == id), None)


def _effective_policy(policy=None, settings=None, cloud=False):
    from .policy import model_hosts_for
    rows = endpoints(settings, policy)
    base = SimpleNamespace(allowed_model_hosts=getattr(policy, 'allowed_model_hosts', None),
                           endpoints=tuple(rows), endpoints_configured=True)
    hosts = list(model_hosts_for(base, rows))
    if cloud and getattr(base, 'allowed_model_hosts', None) is None:
        hosts.append('generativelanguage.googleapis.com')
    trusted = getattr(policy, 'trusted_vision_hosts', None)
    if trusted is None:
        trusted = tuple(urlsplit(e['base_url']).hostname for e in rows
                        if e['kind']=='openai' and e['enabled'] and e['vision'])
    return SimpleNamespace(allowed_model_hosts=tuple(hosts), trusted_vision_hosts=trusted,
                           cloud_vision=getattr(policy, 'cloud_vision', False),
                           endpoints=tuple(rows), endpoints_configured=True)


def _has_image(value):
    """Recognize OpenAI image blocks, including nested conversation content."""
    if isinstance(value, dict):
        if value.get('type') in ('image', 'image_url', 'input_image'):
            return True
        if any(key in value for key in ('image_url', 'image', 'image_data')):
            return True
        return any(_has_image(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_image(item) for item in value)
    return isinstance(value, str) and value.lstrip().lower().startswith('data:image/')


def trusted_vision_hosts(policy=None):
    """None/missing means CP defaults; an explicit empty list trusts no host."""
    hosts = getattr(policy, 'trusted_vision_hosts', None)
    return set(_effective_policy(policy).trusted_vision_hosts if hosts is None else hosts)


def _check_vision(url, policy, required):
    if (required and urlsplit(url).hostname not in trusted_vision_hosts(policy)
            and not getattr(policy, 'cloud_vision', False)):
        raise ModelError('정책에서 클라우드 이미지 전송을 허용하지 않았습니다. CP 모델을 선택하세요.')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ModelError('모델 서버 리다이렉트 차단')


class ModelCancelled(ModelError):
    pass


def _allowed_hosts(policy=None):
    return tuple(_effective_policy(policy).allowed_model_hosts)


allowed_hosts = _allowed_hosts


def _check_host(url, policy=None):
    allowed = _allowed_hosts(policy)
    if 'none' in allowed:
        raise ModelError('정책에서 허용하지 않은 모델 호스트', code='host_not_allowed')
    try:
        parsed = urlsplit(url)
        valid = (parsed.scheme in ('http', 'https') and parsed.hostname in allowed
                 and not parsed.username and not parsed.password
                 and not parsed.fragment)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ModelError('정책에서 허용하지 않은 모델 호스트', code='host_not_allowed')


def _auth_headers(url, key):
    """Native Google catalogue auth differs from OpenAI-compatible chat."""
    parsed = urlsplit(url)
    native = (parsed.hostname == 'generativelanguage.googleapis.com'
              and parsed.path == '/v1beta/models')
    return {'Content-Type': 'application/json',
            ('x-goog-api-key' if native else 'Authorization'): key if native else 'Bearer ' + key}


def _request_baseline(url, key, payload=None, timeout=3, policy=None):
    """Reference transport retained for controlled benchmarks."""
    _check_host(url, policy)
    _check_vision(url, policy, _has_image(payload))
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=_auth_headers(url, key))
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            return json.load(response)
    except ModelError:
        raise
    except urllib.error.HTTPError as exc:
        _http_failure(exc.code, exc.read(65536))
    except Exception:
        raise ModelError('모델 서버 연결 또는 인증 실패') from None


def _request(url, key, payload=None, timeout=3, policy=None):
    return _request_keepalive(url, key, payload, timeout, policy)


_http_pool = {}
_http_pool_lock = threading.Lock()
_vision_transport = threading.local()


def _vision_record(url, decision, sent=0, complete=True):
    from .vision import transport_record
    row = transport_record(url, decision, sent)
    row['complete'] = complete
    callback = getattr(_vision_transport, 'emit', None)
    if callback is not None:
        try: callback('vision_transport', row)
        except Exception: pass


def _request_keepalive(url, key, payload=None, timeout=3, policy=None, metrics=None):
    tracked = _has_image(payload) or (getattr(_vision_transport, 'active', False)
                                      and isinstance(payload, dict) and 'messages' in payload)
    try:
        _check_host(url, policy)
        _check_vision(url, policy, _has_image(payload))
    except ModelError:
        if tracked: _vision_record(url, 'blocked')
        raise
    data = None if payload is None else json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    parsed = urlsplit(url)
    host = (parsed.scheme, parsed.hostname, parsed.port)
    started = time.perf_counter()
    with _http_pool_lock:
        idle = _http_pool.setdefault(host, [])
        conn = idle.pop() if idle else None
    reused = conn is not None
    if conn is None:
        connection = http.client.HTTPSConnection if parsed.scheme == 'https' else http.client.HTTPConnection
        conn = connection(parsed.hostname, parsed.port, timeout=timeout)
    conn.timeout = timeout
    if conn.sock is not None:
        conn.sock.settimeout(timeout)
    sent = 0
    complete = False
    try:
        # http.client never follows redirects. Never retry a potentially billed POST.
        conn.request('GET' if data is None else 'POST', parsed.path + ('?' + parsed.query if parsed.query else ''),
                     body=data, headers=dict(_auth_headers(url, key), Connection='keep-alive'))
        sent = len(data or b'')
        complete = True
        response = conn.getresponse()
        first = response.read(1)
        ttfb = time.perf_counter() - started
        body = first + response.read()
        if 300 <= response.status < 400:
            raise ModelError('모델 서버 리다이렉트 차단')
        if response.status >= 400:
            _http_failure(response.status, body)
        result = json.loads(body)
        if metrics is not None:
            metrics.update(request_bytes=len(data or b''), ttfb_s=ttfb,
                           total_s=time.perf_counter()-started, reused=reused,
                           prompt_tokens=result.get('usage', {}).get('prompt_tokens'))
        if not response.will_close:
            with _http_pool_lock:
                idle = _http_pool.setdefault(host, [])
                if len(idle) < 4:
                    idle.append(conn)
                    conn = None
        return result
    except ModelError:
        raise
    except urllib.error.HTTPError as exc:
        raise ModelError('모델 서버 HTTP ' + str(exc.code)) from None
    except TimeoutError:
        raise ModelError('모델 응답 시간 초과', code='timeout') from None
    except (OSError, http.client.HTTPException):
        raise ModelError('모델 서버 연결 실패', code='unavailable') from None
    except Exception:
        raise ModelError('모델 서버 응답 형식 오류') from None
    finally:
        if tracked: _vision_record(url, 'allowed', sent, complete)
        if conn is not None:
            conn.close()


def _home():
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Dokkaebi'


def _gemini_key():
    key = os.environ.get('DOKKAEBI_GEMINI_KEY', '').strip()
    if key:
        return key
    try:
        for line in (_home() / 'secrets.env').read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('GEMINI_API_KEY='):
                return line.split('=', 1)[1].strip().strip('\"\'')
    except OSError:
        pass
    return ''


# Unknown prices fail closed, never silently use an older model's rate.
PRICES = {'gemini-4-hydrogen': (1.50, 7.50), 'gemini-4-carbon': (4.00, 20.00)}


def _probe_raw(endpoint, policy=None, secret_getter=None):
    if endpoint['kind'] != 'openai' or not endpoint['enabled']:
        raise ModelError('사용 가능한 OpenAI endpoint가 필요합니다.', code='disabled')
    key = secret_getter(endpoint['id']) if secret_getter else ''
    result = _request(endpoint['base_url'].rstrip('/')+'/models', key or '', None, 3, policy)
    rows = result.get('data', [])
    if key and key in json.dumps(rows):
        raise ModelError('모델 목록 응답을 안전하게 표시할 수 없습니다.')
    if not isinstance(rows, list) or not rows:
        raise ModelError('모델 목록이 비어 있습니다.', code='unavailable')
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not 1<=len(row['id'])<=256:
            raise ModelError('모델 목록 형식 오류')
    return rows


def probe(endpoint, policy=None, secret_getter=None):
    from .policy import validate_endpoints
    start = time.monotonic()
    try:
        clean=normalize_endpoint({k:v for k,v in endpoint.items() if k not in ('has_key','source','locked')})
        row = validate_endpoints([clean])[0]
        effective = _effective_policy(policy, {'endpoints':[row]})
        rows = _probe_raw(row,effective,secret_getter)
        chosen = next((r for r in rows if r['id']==row.get('model')),rows[0])
        _remember_window(row['id'],chosen.get('max_model_len'),'provider_models_max_model_len')
        length=chosen.get('max_model_len')
        length=length if type(length) is int and 1024<=length<=10000000 else None
        return {'ok':True,'models':[r['id'] for r in rows], 'max_model_len':length,
                'latency_ms':round((time.monotonic()-start)*1000),'error':None}
    except (ModelError,ValueError,TypeError):
        return {'ok':False,'models':[],'max_model_len':None,
                'latency_ms':round((time.monotonic()-start)*1000),
                'error':{'code':'connection_failed','message_key':'models.connection_failed'}}


def _config(id, policy=None, settings=None, secret_getter=None):
    id = resolve_id(id)
    row = _endpoint(id, settings, policy)
    if row is not None:
        if not row['enabled'] or row['kind'] != 'openai':
            raise ModelError('사용 중지 또는 HTTP 미지원 모델입니다.', code='disabled')
        effective = _effective_policy(policy,settings)
        name = row.get('model')
        if not name:
            found = _probe_raw(row,effective,secret_getter)
            name = found[0]['id']
            _remember_window(id,found[0].get('max_model_len'),'provider_models_max_model_len')
        return row['base_url'].rstrip('/'), (secret_getter(id) if secret_getter else '') or '', name
    if id.startswith('gemini-'):
        key = _gemini_key()
        if not key: raise ModelError('유효한 Gemini API 키 필요', code='auth')
        family = id.removeprefix('gemini-')
        entry = _catalog('gemini',policy).get(family)
        if not entry: raise ModelError('모델 목록 확인 필요', code='unavailable')
        if entry['id'] not in PRICES: raise ModelError('최신 모델 단가 검증 필요', code='spend')
        return 'https://generativelanguage.googleapis.com/v1beta/openai',key,entry['id']
    raise ModelError('등록된 모델 주소가 없습니다.',code='unavailable')


config_for = _config


def _claude():
    native = Path(os.environ.get('APPDATA', '')) / 'npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
    return str(native) if native.exists() else shutil.which('claude')


# Rank 0 is hidden. Unknown families remain hidden until added here.
FAMILY_RANK = {'claude':{'haiku':0,'sonnet':1,'opus':2,'fable':3},
               'codex':{'luna':0,'terra':0,'reserve':0,'auto-review':0,'sol':1,'astra':2},
               'gemini':{'flash-lite':0,'hydrogen':1,'helium':1,'argon':2,'neon':2,'carbon':3}}
SUBSCRIPTION_MODELS = {f'{provider}-{family}':
    (('Claude ' if provider=='claude' else 'GPT ')+family.title()+' · 구독',provider,family)
    for provider in ('claude','codex') for family,rank in FAMILY_RANK[provider].items() if rank>0}


def resolve_id(id):
    aliases={'codex-local':'codex-astra','gemini-lite':'gemini-hydrogen'}
    if id in aliases: return aliases[id]
    if id in SUBSCRIPTION_MODELS or id=='claude-local': return id
    for provider,families in FAMILY_RANK.items():
        prefixes={'claude':('claude-',),'codex':('gpt-','codex-'),'gemini':('gemini-',)}
        if not id.startswith(prefixes[provider]): continue
        for family,rank in families.items():
            if rank>0 and re.search(r'(?:^|-)'+re.escape(family)+r'(?:-|$)',id):
                return provider+'-'+family
    return id


_catalog_cache = {}
_catalog_lock = threading.RLock()
_catalog_credentials = {}  # In-memory fingerprints only; never persisted or logged.
_catalog_logger = logging.getLogger(__name__)
_CATALOG_RETRY_SECONDS = 60


def _version(name):
    return tuple(int(x) for x in re.findall(r'\d+',name))


def _provider_catalog(provider, policy=None):
    rows=[]
    if provider=='codex':
        root=Path(os.environ.get('DOKKAEBI_CODEX_HOME',Path.home()/'.codex'))
        rows=json.loads((root/'models_cache.json').read_text(encoding='utf-8'))['models']
        rows=[dict(r,id=r.get('slug',r.get('id',''))) for r in rows if r.get('visibility')!='hide']
    elif provider=='claude':
        root=Path(os.environ.get('DOKKAEBI_CLAUDE_CONFIG_DIR',Path.home()/'.claude'))
        def collect(value):
            if isinstance(value,dict):
                if isinstance(value.get('id'),str) and value['id'].startswith('claude-'): rows.append(value)
                for item in value.values():
                    if isinstance(item,(dict,list)): collect(item)
            elif isinstance(value,list):
                for item in value: collect(item)
        for path in (root/'cache/model-catalog').glob('*.json'):
            try: collect(json.loads(path.read_text(encoding='utf-8')).get('catalog',{}))
            except (ValueError,OSError): pass
    else:
        key=_gemini_key()
        if not key: raise ModelError('유효한 Gemini API 키 필요',code='auth')
        result=_request('https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000',key,None,3,_effective_policy(policy,cloud=True))
        all_rows=list(result.get('models',[]))
        for _ in range(20):
            token=result.get('nextPageToken')
            if not token: break
            from urllib.parse import urlencode
            result=_request('https://generativelanguage.googleapis.com/v1beta/models?'+urlencode({'pageSize':1000,'pageToken':token}),key,None,3,_effective_policy(policy,cloud=True))
            all_rows.extend(result.get('models',[]))
        if result.get('nextPageToken'): raise ModelError('모델 목록 페이지 한도 초과')
        rows=[dict(r,id=r['name'].removeprefix('models/')) for r in all_rows if 'generateContent' in r.get('supportedGenerationMethods',[])]
    chosen={}
    for row in rows:
        name=row.get('id','')
        for family,rank in FAMILY_RANK[provider].items():
            if rank<=0 or not re.search(r'(?:^|-)'+re.escape(family)+r'(?:-|$)',name): continue
            if family not in chosen or _version(name)>_version(chosen[family]['id']):
                chosen[family]={'id':name,'context_window':row.get('context_window',row.get('inputTokenLimit'))}
    if not chosen: raise ModelError('모델 카탈로그 확인 필요')
    return chosen


def _valid_catalog(value):
    return (isinstance(value, dict) and bool(value)
            and all(isinstance(family, str) and isinstance(row, dict)
                    and isinstance(row.get('id'), str) and bool(row['id'])
                    for family, row in value.items()))


def _catalog(provider,policy=None,refresh=False):
    with _catalog_lock:
        if not _catalog_cache:
            try:
                saved=json.loads((_home()/'model-catalog.json').read_text(encoding='utf-8'))
                if isinstance(saved,dict): _catalog_cache.update(saved)
            except (OSError,ValueError): pass
        entry=_catalog_cache.get(provider,{})
        if not isinstance(entry,dict): entry={}
        good=entry.get('models',{})
        if not _valid_catalog(good): good={}
        now=time.time()
        key_changed=False
        if provider=='gemini':
            fingerprint=hashlib.sha256(_gemini_key().encode()).digest()
            key_changed=_catalog_credentials.get(provider)!=fingerprint
            _catalog_credentials[provider]=fingerprint
        attempted=entry.get('attempted',0)
        if not isinstance(attempted,(int,float)) or not math.isfinite(attempted): attempted=0
        failed=bool(entry.get('error_code'))
        retry_after=_CATALOG_RETRY_SECONDS if failed else 86400
        # Legacy empty "success" records must be repaired immediately.
        if refresh or key_changed or (not good and not failed) or now-attempted>=retry_after:
            try:
                models=_provider_catalog(provider,policy)
                if not _valid_catalog(models):
                    raise ModelError('모델 목록 확인 필요',code='empty_catalog')
                entry={'updated':now,'attempted':now,'models':models}
            except (OSError,ValueError,KeyError,TypeError,ModelError) as exc:
                code=getattr(exc,'code','invalid_catalog')
                if code not in {'auth','spend','timeout','unavailable','empty_catalog','invalid_catalog','host_not_allowed'}:
                    code='catalog_failed'
                entry=dict(entry,attempted=now,models=good,error_code=code)
                if not good: entry.pop('updated',None)
                # Never include exception text, URLs, keys, or response bodies.
                _catalog_logger.warning('model_catalog_refresh_failed provider=%s code=%s',
                                        provider if provider in FAMILY_RANK else 'unknown',code)
            _catalog_cache[provider]=entry
            try:
                _home().mkdir(parents=True,exist_ok=True)
                path=_home()/'model-catalog.json';tmp=path.with_suffix('.tmp')
                tmp.write_text(json.dumps(_catalog_cache),encoding='utf-8');os.replace(tmp,path)
            except OSError: pass
        return entry.get('models',{}) if _valid_catalog(entry.get('models')) else {}


def _family_label(provider,family):
    entry=_catalog(provider).get(family,{})
    name=entry.get('id','')
    if provider=='claude':
        match=re.search(r'claude-'+family+r'-(\d+)(?:-(\d+))?',name)
        version=(' '+'.'.join(v for v in match.groups() if v)) if match else ''
        return 'Claude '+family.title()+version+' · 구독'
    if provider=='codex' and name:
        match=re.search(r'gpt-([\d.]+)',name)
        return ('GPT-'+match.group(1)+' ' if match else 'GPT ')+family.title()+' · 구독'
    return ('GPT ' if provider=='codex' else 'Gemini ')+family.title()+(' · 구독' if provider=='codex' else ' · 클라우드')

SUBSCRIPTION_CONSENT = '대화와 도구 설명이 선택한 구독 서비스에 전송되며 구독 사용량이 차감됩니다. 실제 동작은 도깨비 승인 정책을 따릅니다.'


def _subscriptions(settings=None):
    if settings is None:
        try:
            settings = json.loads((_home() / 'settings.json').read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            settings = {}
    raw = settings.get('subscriptions', {}) if isinstance(settings, dict) else {}
    return {name: isinstance(raw, dict) and raw.get(name) is True for name in ('claude', 'codex')}


def _codex():
    script = Path(os.environ.get('APPDATA', '')) / 'npm/node_modules/@openai/codex/bin/codex.js'
    node = shutil.which('node')
    if script.exists() and node:
        return [node, str(script)]
    native = shutil.which('codex.exe')
    return [native] if native else None


def _action_response(text, tools):
    value = json.loads(text)
    if not isinstance(value, dict) or not isinstance(value.get('say', ''), str):
        raise ValueError()
    calls = []
    allowed = {t['function']['name'] for t in tools or []}
    for i, call in enumerate(value.get('tool_calls', [])):
        if call['name'] not in allowed or not isinstance(call['arguments'], dict):
            raise ValueError()
        calls.append({'id': 'subscription_' + str(i), 'type': 'function',
                      'function': {'name': call['name'], 'arguments': json.dumps(call['arguments'])}})
    return _response(value.get('say', ''), calls)


def _subscription_env(provider, account=None):
    """Do not pass the hosting agent's credentials, proxy or session identity."""
    inherited = dict(os.environ)
    env = {key: value for key, value in inherited.items()
           if key.upper() != 'CLAUDECODE'
           and not key.upper().startswith(('CLAUDE_', 'ANTHROPIC_', 'CODEX_', 'OPENAI_', 'BB_'))}
    overrides = {'claude': ('DOKKAEBI_CLAUDE_CONFIG_DIR', 'CLAUDE_CONFIG_DIR'),
                 'codex': ('DOKKAEBI_CODEX_HOME', 'CODEX_HOME')}
    source, target = overrides[provider]
    if inherited.get(source, '').strip():
        env[target] = inherited[source]
    if account and account.get('config_dir'):
        env[target] = account['config_dir']
    return env


def _cli_failure(text):
    _raise_context_error(text)
    lowered=str(text).lower()
    if any(token in lowered for token in ('rate_limit','rate limit','too many requests')):
        error=ModelError('구독 요청 한도입니다. 사용량을 확인하세요.',code='spend');error.account_outcome='rate_limited';raise error
    if any(token in lowered for token in ('quota','usage limit','exhausted','credit balance')):
        error=ModelError('구독 사용량 한도입니다. 사용량을 확인하세요.',code='spend');error.account_outcome='exhausted';raise error
    if any(token in lowered for token in ('401','403','unauthorized','authentication','not logged','login required','invalid bearer')):
        raise ModelError('CLI 로그인이 필요합니다. 터미널에서 로그인하세요.',code='auth')


def _subscription_chat(id,messages,tools,depth,settings,pool=None,session_id=None,cancel=None):
    provider='claude' if id=='claude-local' else SUBSCRIPTION_MODELS[id][1]
    if not _subscriptions(settings)[provider] and not (provider=='claude' and os.environ.get('DOKKAEBI_ALLOW_CLAUDE_CLI')=='1'):
        raise ModelError('설정에서 구독 연결에 동의하세요.',code='disabled')
    account=None
    if pool is not None and pool.has_accounts(provider):
        account=pool.select(provider,session_id)
        if account is None: raise ModelError('사용 가능한 구독 계정이 없습니다.',code='spend')
    for attempt in range(2):
        if cancel is not None and cancel.is_set(): raise ModelCancelled('모델 요청 취소됨')
        try:
            result=_subscription_chat_once(id,messages,tools,depth,settings,account)
            if account is not None: pool.record(account['id'],'ok')
            return result
        except ModelError as error:
            outcome=getattr(error,'account_outcome','auth_error' if error.code=='auth' else 'server_error')
            if account is not None:
                pool.record(account['id'],outcome)
                if attempt==0 and outcome in ('rate_limited','exhausted') and not (cancel is not None and cancel.is_set()):
                    next_account=pool.failover(provider,session_id,account)
                    if next_account is not None and next_account['id']!=account['id']:
                        account=next_account
                        continue
            raise


def _subscription_chat_once(id, messages, tools, depth, settings, account=None):
    legacy = id == 'claude-local'
    provider = 'claude' if legacy else SUBSCRIPTION_MODELS[id][1]
    enabled = _subscriptions(settings)[provider]
    if provider == 'claude' and os.environ.get('DOKKAEBI_ALLOW_CLAUDE_CLI') == '1':
        enabled = True
    if not enabled:
        raise ModelError('설정에서 구독 연결 안내에 동의하고 활성화하세요.')
    command = [_claude()] if provider == 'claude' else _codex()
    if not command or not command[0]:
        raise ModelError(provider + ' CLI 설치가 필요합니다. 설치 후 다시 선택하세요.')
    prompt = ('Return only JSON {"say":string,"tool_calls":[{"name":string,"arguments":object}]}. '
              'Never execute tools; only propose actions from these schemas: ' + json.dumps(tools or [])
              + '\nMessages: ' + json.dumps(messages, ensure_ascii=False))
    env = _subscription_env(provider, account)
    try:
        with tempfile.TemporaryDirectory(prefix='dokkaebi-subscription-') as cwd:
            if provider == 'claude':
                model = ('opus' if depth == 'deep' else 'sonnet') if legacy else SUBSCRIPTION_MODELS[id][2]
                args = command + ['-p', '--output-format', 'json', '--model', model, '--max-turns', '1',
                                  '--tools', '', '--strict-mcp-config', '--setting-sources', '', '--disable-slash-commands']
            else:
                entry=_catalog('codex').get(SUBSCRIPTION_MODELS[id][2])
                if not entry: raise ModelError('Codex 모델 카탈로그를 갱신하세요.')
                args = command + ['-a', 'never', 'exec', '--model', entry['id'], '--sandbox', 'read-only', '--skip-git-repo-check',
                                  '--ephemeral', '--ignore-user-config', '--no-subagents', '--json',
                                  '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="' + {'fast':'low','balanced':'medium','deep':'high'}[depth] + '"']
                for feature in ('shell_tool', 'unified_exec', 'apps', 'browser_use', 'browser_use_external',
                                'computer_use', 'hooks', 'multi_agent', 'multi_agent_v2', 'code_mode', 'code_mode_host'):
                    args += ['--disable', feature]
            proc = subprocess.run(args, input=prompt, text=True, encoding='utf-8', capture_output=True,
                                  timeout=90, cwd=cwd, env=env)
        if proc.returncode:
            _cli_failure(proc.stdout+' '+getattr(proc,'stderr',''))
            raise ModelError(provider + ' 구독 호출 실패. 터미널에서 ' + provider + ' login으로 로그인 상태와 구독 한도를 확인하세요.')
        if provider == 'claude':
            outer = json.loads(proc.stdout)
            if outer.get('is_error'):
                _cli_failure(outer.get('result', outer.get('error', '')))
                raise ModelError('Claude 인증 또는 구독 한도를 확인하고 다시 시도하세요.')
            text = outer['result']
            for name in outer.get('modelUsage', {}):
                family=SUBSCRIPTION_MODELS.get(id,('', '', 'sonnet'))[2]
                if re.fullmatch(r'claude-'+family+r'-[0-9-]+',name):
                    with _catalog_lock:
                        entry=_catalog_cache.setdefault('claude',{'models':{}})
                        entry.setdefault('models',{})[family]={'id':name,'context_window':None}
                        entry['updated']=time.time()
                        _registry_cache.clear()
        else:
            text = None
            for line in proc.stdout.splitlines():
                event = json.loads(line)
                if event.get('type') in ('error', 'turn.failed'):
                    _cli_failure(event.get('error', event.get('message', '')))
                    raise ModelError('Codex 로그인 또는 구독 한도를 확인하고 다시 시도하세요.')
                item = event.get('item', {})
                if item.get('type') in ('command_execution', 'mcp_tool_call', 'web_search', 'file_change'):
                    raise ModelError('Codex가 직접 도구 실행을 시도하여 응답을 차단했습니다. CP 모델을 선택하세요.')
                if event.get('type') == 'item.completed' and item.get('type') == 'agent_message':
                    text = item.get('text')
            if text is None:
                raise ValueError()
        return _action_response(text, tools)
    except ModelError:
        raise
    except subprocess.TimeoutExpired:
        raise ModelError(provider + ' 응답이 90초를 초과했습니다. 잠시 후 다시 시도하거나 CP 모델을 선택하세요.') from None
    except Exception:
        raise ModelError(provider + ' 응답 형식 또는 실행 오류. CLI 로그인 상태를 확인하고 다시 시도하세요.') from None


def _response(content, calls, reasoning=''):
    """Private metadata must never be emitted to SSE, history or user logs."""
    hidden = [reasoning] if isinstance(reasoning, str) and reasoning else []
    if isinstance(content, str):
        def remove(match):
            hidden.append(match.group(1))
            return ''
        content = re.sub(r'<think>(.*?)</think>', remove, content, flags=re.S)
        # Truncated reasoning blocks must not leak into display content.
        if '<think>' in content:
            content, tail = content.split('<think>', 1)
            hidden.append(tail)
        content = content.strip()
    return {'content': content, 'tool_calls': calls, '_reasoning': '\n'.join(hidden)}


class Model:
    def __init__(self, id, policy=None, settings=None, emit=None, session_id=None, secret_getter=None, pool=None):
        self.id = id
        self.policy = policy
        self.settings = settings
        self.emit = emit
        self.session_id = session_id
        self.last_model_id = id
        self.secret_getter = secret_getter
        self.pool = pool

    @property
    def context_window(self):
        return context_window(self.id)

    @property
    def working_window(self):
        settings = self.settings if isinstance(self.settings, dict) else {}
        return working_window(self.id, settings.get('contextBudget', 65536))

    estimate_tokens = staticmethod(estimate_tokens)

    def __call__(self, messages, tools=None, cancel=None, depth="balanced"):
        return self.chat(messages, tools, cancel, depth)

    def chat(self, messages, tools=None, cancel=None, depth="balanced"):
        return self._run(messages, tools, False, cancel, depth)

    def _run(self, messages, tools, vision, cancel, depth="balanced"):
        if depth not in ("fast", "balanced", "deep"):
            raise ModelError("지원하지 않는 생각 깊이")
        session_id = self.session_id
        if cancel is None:
            return self._routed_chat(messages, tools, vision, depth, cancel, session_id)
        if cancel.is_set():
            raise ModelCancelled('모델 요청 취소됨')
        done = threading.Event()
        result = []
        errors = []
        def work():
            try:
                if not cancel.is_set():
                    result.append(self._routed_chat(messages, tools, vision, depth, cancel, session_id))
            except Exception as exc:
                errors.append(exc)
            finally:
                done.set()
        threading.Thread(target=work, daemon=True).start()
        while not done.wait(0.05):
            if cancel.is_set():
                raise ModelCancelled('모델 요청 취소됨')
        if cancel.is_set():
            raise ModelCancelled('모델 요청 취소됨')
        if errors:
            raise errors[0]
        return result[0]

    def _routed_chat(self, messages, tools, vision, depth, cancel, session_id):
        def check_cancel():
            if (cancel is not None and cancel.is_set()) or self.session_id != session_id:
                raise ModelCancelled('모델 요청 취소됨')
        check_cancel()
        try:
            result = self._chat(messages, tools, vision, depth, cancel=cancel)
            check_cancel()
            self.last_model_id = self.id
            return result
        except ModelError as error:
            check_cancel()
            if (not (_endpoint(self.id,self.settings,self.policy) or {}).get('kind')=='openai' or error.code not in ('timeout', 'unavailable')
                    or vision or _has_image(messages) or not callable(self.emit)):
                raise
            settings = self.settings
            if settings is None:
                try:
                    settings = json.loads((_home() / 'settings.json').read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    settings = {}
            enabled = _subscriptions(settings)
            candidate = None
            for model_id in ('claude-sonnet', 'claude-opus', 'codex-astra'):
                provider = SUBSCRIPTION_MODELS[model_id][1]
                if enabled[provider] and (_claude() if provider == 'claude' else _codex()):
                    candidate = model_id
                    break
            if candidate is None:
                raise
            budget = settings.get('contextBudget', 65536) if isinstance(settings, dict) else 65536
            limit = working_window(candidate, budget)
            # Include schema, adapter framing, and conservative CLI output headroom.
            used = estimate_tokens(messages) + estimate_tokens(tools or []) + 512 + 16384
            if used > limit:
                too_large = ContextExceeded()
                too_large.model_id = candidate
                too_large.estimated_tokens = used
                too_large.working_window = limit
                raise too_large from None
            check_cancel()
            event = {'from_model': self.id, 'to_model': candidate, 'reason': error.code,
                     'session_id': session_id, 'created': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')}
            self.emit('fallback', event)
            check_cancel()
            # Deliberately bypass routing: no second fallback or provider retry.
            result = Model(candidate, self.policy, settings, pool=self.pool, session_id=session_id)._chat(messages, tools, False, depth, cancel=cancel)
            check_cancel()
            self.last_model_id = candidate
            return result

    def vision(self, messages, cancel=None, emit=None, structured_grounding=None):
        if self.id == 'claude-local' or self.id in SUBSCRIPTION_MODELS:
            raise ModelError('구독 CLI 비전 미지원. CP 모델을 선택하세요.')
        import copy
        request_model = copy.copy(self)
        request_model._vision_emit = emit if emit is not None else self.emit
        request_model._structured_grounding = structured_grounding
        return request_model._run(messages, None, True, cancel)['content'] or ''

    def _chat(self, messages, tools, vision, depth="balanced", cancel=None):
        previous = (getattr(_vision_transport, 'emit', None), getattr(_vision_transport, 'active', False))
        _vision_transport.emit = getattr(self, '_vision_emit', self.emit)
        _vision_transport.active = vision
        try:
            return self._chat_impl(messages, tools, vision, depth, cancel)
        finally:
            _vision_transport.emit, _vision_transport.active = previous

    def _chat_impl(self, messages, tools, vision, depth="balanced", cancel=None):
        if self.id == 'claude-local' or self.id in SUBSCRIPTION_MODELS:
            if vision or _has_image(messages):
                raise ModelError('구독 CLI 비전 미지원. CP 모델을 선택하세요.')
            return _subscription_chat(self.id, messages, tools, depth, self.settings, self.pool, self.session_id,cancel)
        row = _endpoint(self.id,self.settings,self.policy)
        if row is not None and not row['enabled']:
            raise ModelError('사용 중지된 모델입니다.',code='disabled')
        if row is not None and (vision or _has_image(messages)) and not row['vision']:
            raise ModelError('등록 설정에서 비전을 지원하지 않습니다.')
        if row is not None and row['kind']=='acp':
            if vision or _has_image(messages): raise ModelError('ACP 비전 미지원')
            from .acp import chat as acp_chat, ACPError
            try:
                content=acp_chat(row['command'],row.get('args',[]),
                    'Text replies only. Do not run tools. Conversation: '+json.dumps(messages,ensure_ascii=False),
                    env=_subscription_env('codex'),cancel=cancel)
                return _response(content,[])
            except ACPError as exc: raise ModelError(str(exc),code=exc.code) from None
        policy=_effective_policy(self.policy,self.settings,cloud=self.id.startswith('gemini-'))
        base, key, name = _config(self.id, self.policy,self.settings,self.secret_getter)
        try:
            _check_vision(base, policy, vision or _has_image(messages))
        except ModelError:
            if vision or _has_image(messages): _vision_record(base, 'blocked')
            raise
        payload = {'model': name, 'messages': messages, 'max_tokens': {'fast': 1024, 'balanced': 4096, 'deep': 12000}[depth]}
        if tools:
            payload['tools'] = tools
        if row is not None and 'qwen' in name.lower():
            payload['temperature'] = 0
            payload['chat_template_kwargs'] = {'enable_thinking': depth == 'deep' and not (vision or _has_image(messages))}
        if vision:
            from .vision import GROUNDING_SYSTEM, GROUNDING_SCHEMA
            grounding = bool(messages and messages[0].get('role') == 'system'
                             and messages[0].get('content') == GROUNDING_SYSTEM)
            supported = getattr(self, '_structured_grounding', None)
            if supported is None:
                supported = row is not None and 'qwen' in name.lower()
            if grounding:
                payload['temperature'] = 0
                if supported:
                    payload['max_tokens'] = 128
                    payload['response_format'] = {'type': 'json_schema', 'json_schema': {
                        'name': 'box', 'strict': True, 'schema': GROUNDING_SCHEMA}}
            # Unknown endpoints retain labeled-JSON prompting and the strict
            # vision parser. No paid retry or coordinate-only fallback.
        if self.id.startswith('gemini-'):
            payload['reasoning_effort'] = {'fast': 'low', 'balanced': 'medium', 'deep': 'high'}[depth]
        if self.id.startswith('gemini-'):
            result = _paid_request(base, key, payload, name, policy)
        else:
            result = _request(base + '/chat/completions', key, payload, 90, policy)
        try:
            msg = result['choices'][0]['message']
            return _response(msg.get('content'), msg.get('tool_calls') or [], msg.get('reasoning_content') or msg.get('reasoning') or '')
        except Exception:
            raise ModelError('모델 응답 형식 오류') from None


def _pid_alive(pid):
    if type(pid) is not int or pid <= 0:
        return True  # Unknown ownership fails closed.
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87  # Access denied is not death.
        try:
            code = wintypes.DWORD()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _acquire_usage_lock(lock):
    def create():
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'pid': os.getpid(), 'created': time.time()}, stream)
    try:
        create()
        return
    except FileExistsError:
        pass
    guard = lock.with_suffix('.recovery')
    try:
        fd = os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ModelError('예산 락 복구 중') from None
    os.close(fd)
    try:
        owner = json.loads(lock.read_text(encoding='utf-8'))
        if time.time() - float(owner['created']) <= 30 or _pid_alive(owner['pid']):
            raise ModelError('예산 기록 사용 중')
        lock.unlink()
        try:
            create()
        except FileExistsError:
            raise ModelError('예산 기록 사용 중') from None
    except (OSError, ValueError, KeyError, TypeError):
        raise ModelError('예산 락 소유자 확인 필요') from None
    finally:
        guard.unlink(missing_ok=True)


def _paid_request(base, key, payload, name, policy=None):
    folder = _home()
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / 'usage.lock'
    _acquire_usage_lock(lock)
    path = folder / 'usage.json'
    def save(value):
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value), encoding='utf-8')
        os.replace(tmp, path)
    reserved = None
    settled = False
    try:
        state = json.loads(path.read_text()) if path.exists() else {'usd': 0.0}
        spent = float(state['usd'])
        if not 0 <= spent < 100:
            raise ModelError('100달러 예산 도달 또는 미확정 비용 확인 필요', code='spend')
        # Conservative full context reservation; no request may cross the cap.
        reserve = (1048576 * PRICES[name][0] + payload.get('max_tokens', 2048) * PRICES[name][1]) / 1000000
        if spent + reserve > 100:
            raise ModelError('남은 예산 부족', code='spend')
        reserved = spent + reserve
        save({'usd': reserved, 'pending': True})
        result = _request(base + '/chat/completions', key, payload, 90, policy)
        usage = result['usage']
        cost = (usage['prompt_tokens'] * PRICES[name][0] + usage['completion_tokens'] * PRICES[name][1]) / 1000000
        if cost < 0:
            raise ValueError()
        save({'usd': spent + cost, 'pending': False})
        settled = True
        return result
    except ModelError:
        raise
    except Exception:
        raise ModelError('예산 기록 검증 실패') from None
    finally:
        try:
            if reserved is not None and not settled:
                save({'usd': reserved, 'pending': False, 'estimated': True})
        finally:
            lock.unlink(missing_ok=True)


_registry_cache = {}
_registry_lock = threading.Lock()


def registry(policy=None, subscriptions=None, refresh=False, settings=None, secret_getter=None):
    settings=dict(_settings(settings))
    if subscriptions is not None: settings['subscriptions']=subscriptions
    rows, invalid = _endpoint_rows(settings, policy)
    result=list(invalid)
    for row in rows:
        reason=''
        if not row['enabled']: reason='사용 중지됨'
        elif row['kind']=='openai':
            response=probe(row,policy,secret_getter)
            if not response['ok']: reason='모델 서버 연결 실패. 주소와 인증을 확인하세요.'
        window,source=_context_windows.get(row['id'],(32768,'conservative_fallback'))
        result.append(ModelSpec(row['id'],row['name'],row['kind'],row['vision'] and row['kind']=='openai',
                    row['kind']=='openai',not reason,reason,context_window=window,context_window_source=source,enabled=row['enabled']))
    key=_gemini_key()
    catalog=_catalog('gemini',policy,refresh=refresh) if key else {}
    for family,rank in FAMILY_RANK['gemini'].items():
        if rank<=0 or (family!='hydrogen' and family not in catalog): continue
        entry=catalog.get(family,{})
        concrete=entry.get('id','')
        label=('Gemini '+concrete.removeprefix('gemini-').replace('-',' ').title() if concrete else 'Gemini 4 Hydrogen')+' · 클라우드'
        reason='유효한 Gemini API 키 필요' if not key else ('모델 목록 확인 필요' if not concrete else ('최신 모델 단가 검증 필요' if concrete not in PRICES else ''))
        id='gemini-'+family
        _remember_window(id,entry.get('context_window'),'provider_models_input_limit')
        result.append(ModelSpec(id,label,'cloud',True,True,not reason,reason,context_window=context_window(id),context_window_source=_context_windows.get(id,(32768,'conservative_fallback'))[1]))
    enabled=_subscriptions(settings)
    for id,(label,provider,family) in SUBSCRIPTION_MODELS.items():
        if not enabled[provider]: continue
        entries=_catalog(provider)
        installed=bool(_claude() if provider=='claude' else _codex())
        reason='' if installed else 'CLI 설치 후 로그인하세요.'
        if provider=='codex' and family not in entries: reason='Codex 모델 카탈로그를 갱신하세요.'
        _remember_window(id,entries.get(family,{}).get('context_window'),'cli_catalog')
        result.append(ModelSpec(id,_family_label(provider,family),'subscription',False,True,not reason,reason,
                                context_window=context_window(id),context_window_source=_context_windows.get(id,(32768,'conservative_fallback'))[1]))
    return result


def vision_models(policy=None, settings=None, secret_getter=None, refresh=False):
    """Picker capabilities; availability and cloud consent remain independent."""
    return [row for row in registry(policy=policy, settings=settings,
                                   secret_getter=secret_getter, refresh=refresh)
            if row.vision and row.enabled]


def supports_vision(model_id, settings=None, policy=None):
    """Network-free capability validation; does not imply cloud consent."""
    if not isinstance(model_id, str): return False
    model_id = resolve_id(model_id)
    row = _endpoint(model_id, settings, policy)
    if row is not None:
        return row['enabled'] and row['kind'] == 'openai' and row['vision']
    return (model_id.startswith('gemini-') and
            FAMILY_RANK['gemini'].get(model_id.removeprefix('gemini-'), 0) > 0)


def resolve_vision_model(settings, *, chat_model=None, policy=None,
                         secret_getter=None, emit=None, session_id=None, pool=None):
    """Resolve without discovery or sending images; transport still enforces policy.

    `chat_model` is the current Model object (or id). Without it, the optional
    transient settings['model'] id is used. Invalid selections follow capable
    chat, never an arbitrary other provider. No settings are mutated.
    """
    config = dict(_settings(settings))
    if policy is None: policy = getattr(chat_model, 'policy', None)
    def capable(model_id):
        return supports_vision(model_id, config, policy)
    chat_id = chat_model if isinstance(chat_model, str) else getattr(chat_model, 'id', config.get('model'))
    selected = config.get('vision_model', 'auto')
    chosen = selected if selected != 'auto' and capable(selected) else chat_id
    if not capable(chosen): return None
    return get(chosen, policy=policy, settings=config,
               secret_getter=secret_getter if secret_getter is not None else getattr(chat_model, 'secret_getter', None),
               emit=emit if emit is not None else getattr(chat_model, 'emit', None),
               session_id=session_id if session_id is not None else getattr(chat_model, 'session_id', None),
               pool=pool if pool is not None else getattr(chat_model, 'pool', None))


def get(id, policy=None, settings=None, emit=None, session_id=None, secret_getter=None, pool=None):
    id=resolve_id(id)
    if id not in SUBSCRIPTION_MODELS and id!='claude-local' and not (
            id.startswith('gemini-') and FAMILY_RANK['gemini'].get(id.removeprefix('gemini-'),0)>0) and _endpoint(id,settings,policy) is None:
        raise ModelError('등록된 모델을 선택하세요.')
    return Model(id,policy,settings,emit,session_id,secret_getter,pool)
