"""Injectable HUD tools; desktop dispatch is isolated here."""
import time
import threading
import queue
import inspect
from cueglide.core import matches

from . import platform as hud_platform
from .platform import PlatformUnavailable
_BASE_APPS={'chrome','edge','notepad','calculator','explorer','settings','paint'}
def app_names(system=None):
    caps=hud_platform.capabilities(system)
    return (_BASE_APPS-{'paint'} if caps.system=='darwin' else set(_BASE_APPS)) if caps.open_app else set()
APPS=app_names()
PARAMS = {'list_windows': {}, 'open_app': {'name':'string'}, 'focus_window': {'query':'string'}, 'find': {'query':'string','window':'string'}, 'highlight': {'target_id':'string'}, 'move_pointer': {'target_id':'string'}, 'click': {'target_id':'string'}, 'type_text': {'text':'string','target_id':'string'}, 'press_keys': {'keys':'string'}}
LABELS = dict(zip(PARAMS, ['창 목록 확인','앱 열기','창 선택','화면 대상 찾기','대상 강조','포인터 이동','대상 클릭','텍스트 입력','키 입력']))

PARAMS['look']={'question':'string'}
PARAMS['type_text']['replace']='string'
PARAMS['wait_for']={'query':'string','timeout_s':'number'}
PARAMS['look']['window']='string'
PARAMS['select_option']={'target_id':'string','option':'string'}
PARAMS['navigate']={'url':'string','window':'string'}
LABELS['navigate']='주소 열기'
LABELS['select_option']='옵션 선택'
LABELS['look']='화면 살펴보기'
LABELS['wait_for']='대상이 나타날 때까지 기다리기'

# Stable keys shared with the browser's translation catalog.
import json
import re
from pathlib import Path
I18N_PATH = Path(__file__).parent / 'i18n' / 'messages.json'
FALLBACK = {
    'server.error.ambiguous':'대상이 여러 개입니다. 먼저 구역이나 대상 이름으로 하나를 선택해 주세요.',
    'server.error.partial_input':'일부만 입력되었습니다. 현재 값: {readback}. 기존 내용을 덮어쓰는 승인을 받은 뒤 전체 선택 후 다시 입력하세요.',
    'server.agent.not_performed':'아직 실행하지 않았습니다. {reason}',
    'server.error.context_health':'대화 요약을 만들지 못해 원문을 유지했습니다. 새 세션을 열어 이어서 요청하세요.',
    'server.agent.stop_repeat':'같은 작업이 두 번 실패해 멈췄어요. {summary} 원인을 확인하고 다른 방법으로 요청하세요.',
    'server.agent.stop_no_progress':'같은 화면에서 같은 작업을 세 번 반복해 멈췄어요. {summary} 화면 상태를 확인하고 다음 작업을 알려주세요.',
    'server.agent.stop_watchdog':'모델 응답 시간이 초과되어 멈췄어요. {summary} 다른 모델로 전환하거나 다시 시도하세요.',
    'server.agent.stop_cancelled':'요청을 취소했어요. {summary} 필요하면 다음 작업을 요청하세요.',
    'server.agent.no_completed':'완료한 작업 없음',
    'server.agent.admin_cap':'관리자 정책 상한 {admin}',
    'server.agent.limit_reached':'이번 요청에서 작업 단계 {used}/{limit}개를 사용해 여기서 멈췄어요. 지금까지: {summary}. “계속”이라고 말하면 이어서 진행하고, 설정 › 작업 단계 한도에서 늘릴 수 있어요.',
    'server.error.model_failed':'{model} 응답을 받지 못했습니다. 다른 모델로 전환하거나 다시 시도하세요.',
    'server.agent.wait_loading':'화면이 로딩 중입니다. wait_for로 대상이 나타날 때까지 기다려 보세요.',
    **{'server.tool.'+name: label for name,label in LABELS.items()},
    'server.tool.unknown':'알 수 없는 작업',
    'server.tool.done':'{label}했습니다. 화면을 확인하세요.',
    'server.windows.list':'열린 창: {windows}. 원하는 창을 말씀해 주세요.',
    'server.windows.empty':'없음',
    'server.windows.no_controllable':'제어 가능한 창이 없습니다. 크롬 열어줘 또는 메모장 열어줘로 시작하세요.',
    'server.windows.filtered_empty':'제어 가능한 창이 없습니다. (제어 대상에서 제외된 창 {count}개) 크롬 열어줘 또는 메모장 열어줘로 시작하세요.',
    'server.error.foreground':'앱은 열었지만 앞으로 가져오지 못했습니다. 작업 표시줄에서 해당 창을 선택한 뒤 다시 요청하세요.',
    'server.error.window_missing':'앱 실행을 요청했지만 해당 앱의 창을 찾지 못했습니다. 실행 상태를 확인하세요.',
    'server.error.launch':'앱을 실행하지 못했습니다. 설치 상태와 실행 권한을 확인하세요.',
    'server.error.invalid':'도구 인자 또는 선택한 창·대상이 유효하지 않습니다. 창과 대상을 다시 찾아주세요.',
    'server.error.permission':'접근 권한이 없어 작업하지 못했습니다. 대상 앱의 권한을 확인하세요.',
    'server.error.os':'운영체제 작업에 실패했습니다. 앱 설치 상태와 접근 권한을 확인하세요.',
    'server.error.surface':'화면이나 포커스 상태를 검증하지 못했습니다. 대상 창을 앞으로 가져온 뒤 다시 찾아주세요.',
    'server.error.unexpected':'예상하지 못한 오류로 중단했습니다. 창과 대상을 다시 확인하세요.',
    'server.error.cloud_vision':'정책에 따라 클라우드로 화면 이미지를 보낼 수 없습니다. 허용된 로컬 비전 모델을 선택하세요.',
    'server.error.request':'요청을 처리하지 못했습니다. 모델 연결과 화면 상태를 확인하고 다시 요청하세요.',
    'server.error.audit_before':'감사 기록에 실패하여 실행을 차단했습니다. 관리자에게 확인을 요청하세요.',
    'server.error.audit_after':'작업 처리 후 감사 기록에 실패했습니다. 이미 실행된 작업의 결과를 확인하세요. 후속 작업을 중단합니다.',
    'server.error.not_found':'대상을 찾지 못했습니다. 다른 이름으로 찾아보세요.',
    'server.error.vision_box_implausible':'화면 인식 대상의 범위가 너무 커서 안전하게 특정하지 못했습니다. 클릭하지 않았습니다. 대상 이름이나 영역을 더 구체적으로 지정해 주세요.',
    'server.error.vision_label_mismatch':'화면 인식 위치의 실제 대상 이름이 요청과 다릅니다. 클릭하지 않았습니다. 대상을 다시 찾아주세요.',
    'server.error.input_unverified':'입력된 내용을 확인하지 못했습니다. 후속 키 입력을 중단했습니다. 입력칸과 대화상자를 직접 확인하세요.',
    'server.error.dialog':'예상치 못한 대화상자가 있습니다: {title}. 직접 확인하고 닫은 뒤 대상을 다시 선택하세요.',
    'server.error.find_first':'먼저 find(query="입력칸 또는 버튼 이름")로 대상을 찾고 click으로 선택한 뒤 다시 요청하세요.',
    'server.error.window_bound':'이번 요청의 대상 창과 다른 창은 읽거나 조작하지 않았습니다. 사용할 창을 명시해 주세요.',
    'server.error.window_query':'일치하는 창을 특정할 수 없습니다. list_windows로 목록을 확인하고 정확한 창 제목을 사용하세요.',
    'server.error.window_query_mismatch':'요청한 창 이름이 일치하지 않습니다. 이전 전경 창 제안을 확인하세요.',
    'server.agent.completed_input':'{target}에 “{text}” 입력을 완료했습니다.',
    'server.agent.completed_action':'{target} {action} 작업을 완료했습니다.',
    'server.agent.input_target':'입력칸',
    'server.agent.limit_summary':'{summary} 추가 작업은 실행 한도로 멈췄습니다. 화면에서 결과를 확인하거나 이어서 할 작업을 알려주세요.',
    'server.error.focus_target':'포커스가 직전 대상과 다릅니다. 입력칸을 다시 찾아 선택하세요.',
    'server.error.platform':'{say}',
    'server.approval.replace':'기존 내용을 덮어씀',
    'server.approval.selection':'선택 후 덮어쓰기 가능',
    'server.error.stale_target':'대상 위치가 30초 이상 지나 만료되었습니다. 다시 찾아주세요.',
    'server.error.region_expired':'선택 영역이 만료되었습니다. 영역을 다시 선택하세요.',
    'server.approval.region':'선택 영역 가운데 ({x}, {y})를 사용합니다.',
    'server.error.verify':'클릭 후 화면 확인은 실패했습니다. 직접 결과를 확인하세요.',
    'server.agent.busy':'이미 처리 중입니다.',
    'server.agent.switch_busy':'진행 중에는 모델을 바꿀 수 없습니다.',
    'server.agent.model_missing':'모델을 찾지 못했습니다.',
    'server.agent.model_unset':'모델 미설정입니다. 크롬 열어줘 또는 엣지 열어줘를 요청하거나 모델 연결을 설정해 주세요.',
    'server.agent.done':'작업을 확인했습니다. 다음 작업을 말씀해 주세요.',
    'server.agent.limit':'정책의 도구 실행 한도에 도달했습니다. 다음 작업을 새로 요청하세요.',
    'server.agent.policy':'관리자 정책에서 이 앱의 작업을 허용하지 않았습니다. 허용된 앱을 선택하세요.',
    'server.agent.repeat':'같은 작업이 두 번 실패하여 반복을 중단했습니다. 창 상태를 확인하거나 다른 방법을 요청하세요.',
    'server.agent.denied':'승인이 거절되었거나 만료되었습니다. 필요하면 다시 요청하세요.',
    'server.agent.action_denied':'승인이 거절되었거나 만료되어 {target} {action} 작업을 실행하지 않았습니다. 필요하면 다시 요청하세요.',
    'server.agent.action_failed':'{target} {action} 작업을 완료하지 못했습니다. {reason}',
    'server.agent.council_denied':'도우미 합의에서 이 작업을 거부했습니다. 요청을 구체화하거나 다른 방법을 선택하세요.',
    'server.agent.name_invalid':'이름은 제어 문자를 제외한 1~16자로 입력하세요.',
    'server.agent.cancelled':'작업을 중단했습니다. 다음 작업을 말씀해 주세요.',
    'server.approval.app':'앱: {app}',
    'server.approval.window':'창: {title}',
    'server.approval.target':'대상: {name} ({role})',
    'server.approval.text':'입력 내용: {text}',
    'server.approval.keys':'키: {keys}',
    'server.approval.ask':'이 작업을 허용하시겠습니까?',
    'server.approval.vision':'화면 인식 기반 · ',
    'server.vision.clicked':'화면 인식 위치를 한 번 클릭했습니다. 결과를 직접 확인하세요.',
}

def language(value):
    return value.lower().replace('_','-') if isinstance(value,str) and re.fullmatch(r'[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})?',value) else 'ko'

def _lookup(data,key):
    if not isinstance(data,dict): return None
    if key in data: return data[key]
    for part in key.split('.'):
        if not isinstance(data,dict): return None
        data=data.get(part)
    return data

def msg(key,lang='ko',**values):
    lang=language(lang); text=None
    try:
        data=json.loads(I18N_PATH.read_text(encoding='utf-8-sig'))
        for candidate in dict.fromkeys((lang,lang.split('-')[0],'ko')):
            text=_lookup(data.get(candidate,{}),key)
            if not isinstance(text,str):
                row=_lookup(data,key)
                text=row.get(candidate) if isinstance(row,dict) else row if candidate=='ko' else None
            if isinstance(text,str): break
    except (OSError,ValueError,TypeError,AttributeError): pass
    text=text if isinstance(text,str) else FALLBACK.get(key,key)
    try: return text.format(**values)
    except (KeyError,ValueError,IndexError): return FALLBACK.get(key,key).format(**values) if values else FALLBACK.get(key,key)

class CloudVisionDenied(PermissionError): pass

def _local_host(host):
    import ipaddress
    if host=='localhost': return False
    try:
        address=ipaddress.ip_address(host)
        return address.is_loopback or any(address in ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','fc00::/7'))
    except ValueError: return False

def model_host(model):
    from urllib.parse import urlsplit
    endpoint=getattr(model,'endpoint',None)
    if endpoint is not None: return (urlsplit(endpoint.base).hostname or '').lower().rstrip('.')
    from . import models
    if isinstance(model,models.Model):
        try:
            base,_,_=models.config_for(model.id,getattr(model,'policy',None),settings=getattr(model,'settings',None),secret_getter=getattr(model,'secret_getter',None))
            return (urlsplit(base).hostname or '').lower().rstrip('.')
        except Exception: return ''
    return ''

def check_vision_policy(model,policy):
    from .models import trusted_vision_hosts, allowed_hosts
    from . import models
    if isinstance(model,models.Model): policy=models._effective_policy(policy,getattr(model,'settings',None),cloud=model.id.startswith('gemini-'))
    try: host=model_host(model)
    except Exception: host=''
    trusted={h.lower().rstrip('.') for h in trusted_vision_hosts(policy)}
    if not (_local_host(host) or host in trusted) and not getattr(policy,'cloud_vision',False): raise CloudVisionDenied()
    if policy is not None and host not in {h.lower().rstrip('.') for h in allowed_hosts(policy)}: raise PermissionError()

# Shared classification: council imports this function and these immutable lists.
READ_TOOLS = ('list_windows','focus_window','find','highlight','look','wait_for')
REVERSIBLE_TOOLS = ('open_app','click','move_pointer','type_text','press_keys','select_option','navigate')
SITES={'지메일':'https://mail.google.com','네이버':'https://www.naver.com','유튜브':'https://www.youtube.com','구글':'https://www.google.com'}

def navigation_url(value):
    from urllib.parse import urlsplit
    import ipaddress
    value=SITES.get(value.strip(),value.strip())
    if any(c.isspace() or not c.isprintable() for c in value): raise ValueError()
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:',value): value='https://'+value
    parsed=urlsplit(value); host=(parsed.hostname or '').encode('idna').decode('ascii').lower()
    high=parsed.scheme not in ('http','https') and value!='about:blank'
    if parsed.scheme in ('http','https') and not host: raise ValueError()
    try: ipaddress.ip_address(host); high=True
    except ValueError: pass
    high=high or any(part.startswith('xn--') for part in host.split('.')) or parsed.username is not None or parsed.password is not None
    return value,host,high
HIGH_WORDS = ('보내기','지우기','제거','출금','발송','제출','주문','이체','송금','탈퇴','해지','업로드','구매','결제','삭제','전송','submit','checkout','upload','transfer','purchase','delete','remove','pay','buy','send','order','withdraw')
HIGH_KEYS = ('alt+f4','win+r','ctrl+alt+delete','ctrl+alt+del','win+l','shift+delete')
CARD_PATTERN=re.compile(r'(?<!\d)(?:\d[ .\-/]?){12,18}\d(?![ .\-/]?\d)')
SECRET_LABELS=('카드','card','결제','cvc','cvv','유효기간','보안코드','인증번호','otp','pin','비밀번호','password','passcode','주민등록번호','주민번호','계좌번호','account number')
PASSWORD_LABELS=('비밀번호','password','passcode','pin','otp','인증번호','보안코드')

def risk_match(text,word):
    raw=str(text); word=_window_text(word)
    visual=re.sub(r'\u202e([^\u202c]*)(?:\u202c|$)',lambda m:m.group(1)[::-1],raw)
    for text in {_window_text(raw),_window_text(visual)}:
        if word.isascii():
            if word in ('pay','order','withdraw','transfer','purchase','delete','remove'):
                if text in ('payee name','sender','sender name'): continue
                exclusion=r'(?!ees?\b)' if word=='pay' else ''
                if re.search(r'(?<![a-z0-9])'+re.escape(word)+exclusion+r'[a-z]*\b',text): return True
            elif re.search(r'(?<![a-z0-9])'+re.escape(word)+r'(?![a-z0-9])',text): return True
        elif word in text: return True
    return False

def secret_text(text,target=None):
    target=target or {}
    return bool(target.get('is_password') or target.get('protected') or target.get('high_secret') or target.get('risk')=='high-secret' or CARD_PATTERN.search(_window_text(text)) or any(risk_match(target.get('name',''),w) for w in SECRET_LABELS))

def masked(text,card=True):
    matches=list(CARD_PATTERN.finditer(_window_text(text))) if card else []
    if matches:
        digits=''.join(c for c in matches[-1].group() if c.isdigit())
        return '●●●● ●●●● ●●●● '+digits[-4:]
    return '●●●● ('+str(len(text))+'자)'

def file_name_target(context):
    target=context.get('target') or {}
    return bool(re.match(r'^(?:파일\s*이름|file\s*name|filename)(?:\b|\(|:|$)',_window_text(target.get('name',''))))
RISK_ORDER = {'read':0,'reversible':1,'irreversible':2,'high':3}


def selection_overwrite(args,context):
    selection=context.get('_selection') or {}
    return bool(selection and selection.get('hwnd')==(context.get('window') or {}).get('hwnd')
                and selection.get('target_id')==(args.get('target_id') or context.get('target_id'))
                and selection.get('empty') is not True)


def selection_key(keys):
    return keys=='ctrl+a' or ('shift' in keys.split('+') and keys.split('+')[-1] in ('home','end','left','right','up','down'))

def _risk_strings(value,depth=0):
    if depth>4: return
    if isinstance(value,str): yield value
    elif isinstance(value,dict):
        for child in value.values(): yield from _risk_strings(child,depth+1)
    elif isinstance(value,(list,tuple)):
        for child in value: yield from _risk_strings(child,depth+1)

def classify_risk(action,context=None,policy=None):
    action=action if isinstance(action,dict) else {}
    context=context if isinstance(context,dict) else {}
    name=action.get('name'); args=action.get('args')
    args=args if isinstance(args,dict) else {}
    declared=action.get('risk')
    if declared is None: declared='read'
    elif not isinstance(declared,str) or declared not in RISK_ORDER: declared='high'
    rule='read' if name in READ_TOOLS else 'reversible' if name in REVERSIBLE_TOOLS else 'irreversible'
    target=context.get('target'); target=target if isinstance(target,dict) else {}
    words=HIGH_WORDS+tuple(str(w).casefold() for w in (getattr(policy,'blocked_words',()) or ()))
    if name=='navigate':
        try:
            if navigation_url(args.get('url',''))[2]: rule='high'
        except ValueError: rule='high'
    if name in ('click','select_option') and any(risk_match(text,word) for text in list(_risk_strings(args))+list(_risk_strings(target.get('name'))) for word in words): rule='high'
    if name in ('click','select_option') and any(c in str(target.get('name','')) for c in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'): rule='high'
    if name in ('click','type_text') and (target.get('source') in ('vision','region') or context.get('region')): rule='high'
    if name=='type_text' and (args.get('password') or target.get('is_password') or any(c in str(args.get('text','')) for c in ('\n','\r'))): rule='high'
    if name=='type_text':
        if secret_text(str(args.get('text','')),target): rule='high'
        if file_name_target(context) and (canonical_app(str((context.get('window') or {}).get('app',''))) in ('chrome','edge') or context.get('_browser_file_dialog')): rule='high'
        text=str(args.get('text','')); window=context.get('window') or {}
        from cueglide.dokkaebi import is_address_label
        if str(args.get('replace','false')).lower()=='true' or selection_overwrite(args,context): rule='high'
        if context.get('_unknown_focus') or canonical_app(str(window.get('app','')))=='explorer' or context.get('_address_focused') or is_address_label(str(target.get('name',''))) or str(window.get('title','')).lower() in ('실행','run'): rule='high'
        if re.search(r'(?i)(?:^|\s)(?:cmd(?:\.exe)?|powershell(?:\.exe)?|pwsh|wsl|bash)(?:\s|$)|https?://[^\s]+\.exe(?:[?#\s]|$)',text): rule='high'
    keys=_window_text(args.get('keys','')).replace(' ','')
    if name=='press_keys':
        if any(k in keys.split('+') for k in ('win','lwin','rwin','windows')) or set(keys.split('+')) in ({'ctrl','shift','esc'},{'ctrl','shift','escape'}): rule='high'
        if (keys in ('enter','return','submit') or keys.endswith('+enter')) and (context.get('window') or {}).get('hwnd') in context.get('_agent_input_windows',[]): rule='high'
        if keys=='enter' and canonical_app(str((context.get('window') or {}).get('app',''))) in ('explorer','cmd.exe','cmd','powershell.exe','powershell','pwsh.exe','pwsh','wt.exe','windowsterminal.exe','terminal','bash','wsl'): rule='high'
        if keys=='ctrl+v': rule='high'  # Clipboard contents cannot be inspected safely.
        if keys=='enter' and context.get('_paste_target')==[(context.get('window') or {}).get('hwnd'),context.get('target_id')]: rule='high'
        if keys=='enter' and context.get('_typed_target')==[(context.get('window') or {}).get('hwnd'),context.get('target_id')]: rule='high'
        if keys in ('ctrl+w','ctrl+shift+delete') or (keys in ('delete','ctrl+d') and canonical_app(str((context.get('window') or {}).get('app','')))=='explorer'): rule='high'
    if name=='press_keys' and (keys in HIGH_KEYS or (context.get('_typed_this_turn') and (keys=='enter' or keys.endswith('+enter')))): rule='high'
    return max(declared,rule,key=RISK_ORDER.__getitem__)


def classify(action,context=None,policy=None):
    """Approval model v2; every existing high rule remains sensitive."""
    if not isinstance(action,dict): return 'sensitive'
    context=context or {}; name=action.get('name'); args=action.get('args') or {}
    if not isinstance(args,dict): return 'sensitive'
    if name=='type_text' and (str(args.get('replace','false')).lower()=='true' or selection_overwrite(args,context)):
        plain=dict(args,replace='false'); cleared=dict(context); cleared.pop('_selection',None)
        if classify_risk(dict(action,args=plain),cleared,policy)!='high': return 'unpermitted'
    risk=classify_risk(action,context,policy)
    if risk=='high': return 'sensitive'
    if name=='type_text' and file_name_target(context): return 'unpermitted'
    if name in READ_TOOLS: return 'permitted'
    if name=='navigate':
        try: host=navigation_url(args.get('url',''))[1]
        except ValueError: return 'sensitive'
        return 'permitted' if [(context.get('window') or {}).get('hwnd'),host] in context.get('_visited_sites',[]) else 'unpermitted'
    if name=='open_app':
        allowed=getattr(policy,'allowed_apps',None) or app_names()
        return 'permitted' if canonical_app(args.get('name','')) in {canonical_app(app) for app in allowed} else 'unpermitted'
    if name=='press_keys':
        return 'permitted' if args.get('keys','').lower().replace(' ','') in ('ctrl+l','tab','escape','ctrl+a','ctrl+c') else 'unpermitted'
    if name in ('click','type_text','select_option','move_pointer'):
        return 'permitted' if context.get('target_id') or context.get('target') or context.get('_address_focused') else 'sensitive'
    return 'unpermitted'

def canonical_app(value):
    value=value.casefold()
    return {'chrome.exe':'chrome','msedge.exe':'edge','notepad.exe':'notepad','explorer.exe':'explorer','calculatorapp.exe':'calculator','calculator.exe':'calculator','calc.exe':'calculator','systemsettings.exe':'settings','mspaint.exe':'paint','textedit':'notepad','com.apple.textedit':'notepad','finder':'explorer','com.apple.finder':'explorer'}.get(value,value)


# Unicode Default_Ignorable_Code_Point ranges (DerivedCoreProperties) that are
# not already format characters; they render invisibly and must not split words.
_DEFAULT_IGNORABLE=((0x034F,0x034F),(0x115F,0x1160),(0x17B4,0x17B5),(0x180B,0x180F),
                    (0x3164,0x3164),(0xFE00,0xFE0F),(0xFFA0,0xFFA0),(0xFFF0,0xFFF8),
                    (0x1BCA0,0x1BCA3),(0x1D173,0x1D17A),(0xE0000,0xE0FFF))


def _ignorable(c):
    import unicodedata
    if unicodedata.category(c)=='Cf': return True
    code=ord(c)
    return any(low<=code<=high for low,high in _DEFAULT_IGNORABLE)


def _window_text(value):
    import unicodedata
    strip=lambda text:''.join(c for c in text if not _ignorable(c))
    return ' '.join(strip(unicodedata.normalize('NFKC',strip(str(value)))).casefold().split())

def field_matches(query,targets,aliases=None):
    wants_combo=any(word in _window_text(query) for word in ('드롭다운','dropdown','combobox'))
    def clean(text):
        text=_window_text(text)
        return re.sub(r'(?:\s*(?:입력칸|입력란|필드|버튼|칸|창|선택|드롭다운|field|box|input|button|dropdown))+$','',text).strip() or text
    query=clean(query)
    if not query: return []
    ranked=[]
    for index,target in enumerate(targets):
        score=99
        for label in [target.label]+list(getattr(target,'aliases',()))+list((aliases or {}).get(target.key,())):
            label=clean(label)
            if not label: continue
            if query==label: rank=0
            elif label.startswith(query) or query.startswith(label): rank=1
            elif query in label or label in query or set(query.split())<=set(label.split()) or set(label.split())<=set(query.split()): rank=2
            else: continue
            score=min(score,rank)
        if score<99: ranked.append((-1 if wants_combo and target.role=='ComboBox' else score,index,target))
    return [row[2] for row in sorted(ranked,key=lambda row:row[:2])]

class DesktopError(RuntimeError):
    def __init__(self, code, **values): self.code=code; self.values=values

ERRORS = {
    'surface':'화면이나 포커스 상태를 검증하지 못했습니다.',
    'ambiguous':'대상을 하나로 선택해 주세요.',
    'partial_input':'일부만 입력되었습니다.',
    'window_query_mismatch':'요청한 창 이름이 이전 전경 창과 다릅니다.',
    'find_first':'먼저 find로 대상을 찾으세요.',
    'window_query':'창을 특정할 수 없습니다.',
    'input_unverified':'입력을 확인하지 못했습니다.',
    'dialog':'예상치 못한 대화상자입니다.',
    'focus_target':'포커스가 대상과 다릅니다.',
    'stale_target':'대상을 다시 찾아주세요.',
    'region_expired':'영역을 다시 선택하세요.',
    'foreground': '앱은 열었지만 앞으로 가져오지 못했습니다. 작업 표시줄에서 해당 창을 선택한 뒤 다시 요청하세요.',
    'window_missing': '앱 실행을 요청했지만 해당 앱의 창을 찾지 못했습니다. 실행 상태를 확인하세요.',
    'launch': '앱을 실행하지 못했습니다. 설치 상태와 실행 권한을 확인하세요.',
}

def _type_with_readback(node,action):
    before=_read_control_text(node)
    try: return action()
    except Exception:
        try: after=_read_control_text(node)
        except Exception: after=None
        if before is not None and after is not None and after!=before:
            raise DesktopError('partial_input',readback=masked(after,card=not bool(getattr(node,'IsPassword',False)))) from None
        raise

def type_literal(node, text, check, send_unicode, replace=False,chunk_check=None,chunk_before=None,route_emit=None,dispatch=None):
    """Select a literal-write route before writing; never retry a partial write."""
    import logging
    check(); pattern=None
    try:
        candidate=node.GetValuePattern() if hasattr(node,'GetValuePattern') else None
        if candidate is not None and not candidate.IsReadOnly:
            # Check readable value support too before committing to this route.
            current=candidate.Value
            role=getattr(node,'ControlTypeName','')
            from cueglide.dokkaebi import is_address_label
            singleline=role=='EditControl' and (getattr(node,'IsMultiline',None) is False or is_address_label(getattr(node,'Name','')))
            if isinstance(current,str) and (not current or replace or (singleline and '\n' not in current and '\r' not in current)): pattern=candidate
    except Exception:
        pattern=None  # Capability probing has not written anything.
    route='value_pattern' if pattern is not None else 'unicode'
    if route_emit: route_emit(route)
    logging.getLogger(__name__).info('type_text path=%s',route)
    if pattern is not None:
        if chunk_before: chunk_before()
        check()
        if dispatch: dispatch()
        try: result=pattern.SetValue(text)
        except Exception:
            if pattern.Value!=text: raise
            result=True
        if result is False and pattern.Value!=text: raise RuntimeError('Literal input verification failed')
        if chunk_check: chunk_check(text)
        elif pattern.Value!=text: raise RuntimeError('Literal input verification failed')
        return route
    for start,character in enumerate(text):
        if chunk_before: chunk_before()
        for offset in range(0,len(encoded:=character.encode('utf-16-le')),2):
            check(); send_unicode(int.from_bytes(encoded[offset:offset+2],'little')); check()
        if chunk_check: chunk_check(text[:start+1])
    return route

def _read_control_text(node):
    try:
        pattern=node.GetValuePattern()
        value=pattern.Value
        if isinstance(value,str): return value
    except Exception: pass
    try:
        value=node.GetTextPattern().DocumentRange.GetText(-1)
        if isinstance(value,str): return value
    except Exception: pass
    return None

def verified_literal(node,text,check,send_unicode,replace=False,emit=None,dispatch=None):
    before=_read_control_text(node)
    observed=before; insertion=None; base=None; selected_route=[None]
    verification_started=time.perf_counter()
    def unchanged():
        nonlocal verification_started
        verification_started=time.perf_counter()
        if _read_control_text(node)!=observed: raise DesktopError('input_unverified')
    def chunk(prefix):
        nonlocal observed,insertion,base,verification_started
        verification_started=time.perf_counter()
        if selected_route[0]!='value_pattern': check()
        actual=_read_control_text(node)
        deadline=time.monotonic()+.15
        while actual==observed and actual!=prefix and time.monotonic()<deadline:
            time.sleep(.005)
            if selected_route[0]!='value_pattern': check()
            actual=_read_control_text(node)
        if insertion is None and isinstance(actual,str):
            if actual==prefix: insertion=0; base=''
            elif isinstance(before,str):
                offset=actual.find(prefix)
                if offset>=0 and actual[:offset]+actual[offset+len(prefix):]==before: insertion=offset; base=before
        ok=insertion is not None and actual==base[:insertion]+prefix+base[insertion:]
        if emit: emit({'phase':'chunk','ok':ok,'changed':[] if ok else ['입력 필드'],'route':selected_route[0],'ms':round(max(0.0,(time.perf_counter()-verification_started)*1000),6)})
        if not ok: raise DesktopError('input_unverified')
        observed=actual
    try: route=type_literal(node,text,check,send_unicode,replace=replace,chunk_check=chunk,chunk_before=unchanged,route_emit=lambda route:selected_route.__setitem__(0,route),dispatch=dispatch)
    except Exception:
        if emit: emit({'phase':'chunk','ok':False,'changed':['입력 필드'],'route':selected_route[0],'ms':round(max(0.0,(time.perf_counter()-verification_started)*1000),6)})
        raise
    # UIA providers can update asynchronously; only observe, never resend.
    deadline=time.monotonic()+.5
    while True:
        if route!='value_pattern': check()
        after=_read_control_text(node)
        if route=='value_pattern':
            if after==text: return route
            raise DesktopError('input_unverified')
        normalize=lambda value:value.replace('\r\n','\n') if isinstance(value,str) else value
        actual=normalize(after); wanted=normalize(text); old=normalize(before)
        valid=isinstance(actual,str) and (actual==wanted if route=='value_pattern' else (not wanted or (wanted in actual and actual!=old)))
        if valid: return route
        if time.monotonic()>=deadline: raise DesktopError('input_unverified')
        time.sleep(.025)

def _dialog_node(node,browser_child=False):
    try:
        if node.GetWindowPattern().IsModal: return True
    except Exception: pass
    if str(getattr(node,'AriaRole','')).lower()=='alertdialog': return True
    name=_window_text(getattr(node,'Name',''))
    role=getattr(node,'ControlTypeName','')
    chrome_bubble=bool(re.fullmatch(r'inprivate(?: browsing)?|incognito|번역|translate|비밀번호 저장|암호 저장|save password|password manager',name,re.I))
    if chrome_bubble: return False
    if role=='WindowControl' and browser_child:
        # A nested browser Window is often a nonblocking toolbar flyout.
        # Only page-dialog content (or IsModal above) makes it blocking.
        text=False; button=False; pending=[node]
        for _ in range(4):
            children=[]
            for parent in pending[:32]:
                try: children.extend(parent.GetChildren()[:32])
                except Exception:
                    try:
                        child=parent.GetFirstChildControl()
                        for _ in range(32):
                            if not child: break
                            children.append(child); child=child.GetNextSiblingControl()
                    except Exception: pass
            for child in children:
                child_role=getattr(child,'ControlTypeName',''); label=_window_text(getattr(child,'Name',''))
                if child_role in ('TextControl','DocumentControl') and label: text=True
                if child_role=='ButtonControl' and label in ('확인','취소','ok','cancel','leave','stay','나가기','머무르기'): button=True
            pending=children
        if not (text and button): return False
    for getter in (lambda:getattr(node,'IsDialog',False),lambda:node.GetPropertyValue(30174)):
        try:
            if getter() in (True,1): return True
        except Exception: pass
    try:
        localized=_window_text(getattr(node,'LocalizedControlType',''))
        if any(word in localized for word in ('dialog','대화 상자','대화상자','ダイアログ','对话框')): return True
    except Exception: pass
    try:
        if bool(getattr(node,'IsDialog',False)): return True
        if str(getattr(node,'AriaRole','')).lower() in ('dialog','alertdialog'): return True
        if 'dialog' in str(getattr(node,'ClassName','')).lower(): return True
        localized=_window_text(getattr(node,'LocalizedControlType',''))
        if any(word in localized for word in ('dialog','대화 상자','대화상자','ダイアログ','对话框')): return True
    except Exception: pass
    role=getattr(node,'ControlTypeName','')
    if role not in ('WindowControl','PaneControl','GroupControl','CustomControl'): return False
    name=_window_text(getattr(node,'Name',''))
    if re.search(r'\bsays\b|의 메시지|からのメッセージ|显示|提示',name): return True
    if browser_child and role=='WindowControl' and re.search(r'이 페이지에는|이 페이지의 내용|alert|confirm|beforeunload',name): return True
    try: return bool(node.GetWindowPattern().IsModal)
    except Exception: return False


def _dialog_description(node,fallback):
    def clean(value): return ''.join(c for c in str(value) if c.isprintable())[:160]
    name=''
    try:
        name=clean(node.Name)
        generic=lambda value: bool(re.search(r'\bsays\b|의 메시지|이 페이지에는|이 페이지의 내용|からのメッセージ|显示|提示|^대화\s*상자$|^dialog$',value,re.I))
        if name and name!=clean(fallback) and not generic(name): return name
        # Only inspect this dialog's short text, never the surrounding page.
        pending=[node]; visited=[]
        for _ in range(5):
            children=[]
            for parent in pending[:12]:
                visited.append(parent)
                try: children.extend(parent.GetChildren()[:32])
                except Exception:
                    try:
                        child=parent.GetFirstChildControl()
                        for _ in range(32):
                            if not child: break
                            children.append(child); child=child.GetNextSiblingControl()
                    except Exception: pass
            for child in children[:64]:
                if getattr(child,'IsPassword',False): continue
                if getattr(child,'ControlTypeName','') not in ('TextControl','DocumentControl'): continue
                text=clean(getattr(child,'Name',''))
                if text and text!=clean(fallback) and not generic(text): return text
            pending=children[:32]
    except Exception: pass
    return name or clean(fallback)


def _descendant_dialog(root):
    """Bounded metadata-only search; page text is read only inside a dialog."""
    pending=[(root,0)]; retained=[]
    while pending and len(retained)<256:
        node,depth=pending.pop(0); retained.append(node)
        if _dialog_node(node,browser_child=node is not root): return node
        if depth>=4 or getattr(node,'IsPassword',False): continue
        if getattr(node,'ControlTypeName','') in ('TextControl','EditControl','ButtonControl','HyperlinkControl','ImageControl'): continue
        try:
            children=node.GetChildren()
            pending.extend((child,depth+1) for child in children)
        except Exception:
            child=node.GetFirstChildControl(); siblings=0
            while child and siblings<256:
                pending.append((child,depth+1)); child=child.GetNextSiblingControl(); siblings+=1
            if child: raise RuntimeError('modal_probe_incomplete')
    if pending: raise RuntimeError('modal_probe_incomplete')
    return None


def check_focus_tree(node,hwnd,foreground,root_window,window_title):
    """An owned popup is harmless only while focus stays in the original edit."""
    if node is None: raise DesktopError('focus_target')
    original=node; seen=set(); ancestors=[]
    for _ in range(50):
        if node is None or id(node) in seen: break
        seen.add(id(node)); ancestors.append(node); role=getattr(node,'ControlTypeName','')
        native=getattr(node,'NativeWindowHandle',0)
        title=''.join(c for c in str(getattr(node,'Name','')) if c.isprintable())[:160]
        dialog=_dialog_node(node)
        if role in ('WindowControl','PaneControl'):
            if role=='WindowControl' and native!=hwnd and title and title!=window_title(hwnd): dialog=True
        if dialog or (native and root_window(native)!=hwnd):
            raise DesktopError('dialog',title=_dialog_description(node,window_title(hwnd)) if dialog else title or window_title(native or foreground))
        if native==hwnd:
            if foreground!=hwnd and getattr(original,'ControlTypeName','') not in ('EditControl','ComboBoxControl'):
                raise DesktopError('dialog',title=window_title(foreground))
            return tuple(original.GetRuntimeId() or ())
        node=node.GetParentControl()
    raise DesktopError('focus_target')

class FrozenFrame:
    def __init__(self,hwnd,roi,frame): self.hwnd=hwnd; self.roi=roi; self.frame=frame
    def get(self): return self.frame

class SearchCancel:
    def __init__(self,parent=None): self.parent=parent; self.local=threading.Event()
    def set(self): self.local.set()
    def is_set(self): return self.local.is_set() or (self.parent is not None and self.parent.is_set())
    def wait(self,timeout=None):
        end=None if timeout is None else time.monotonic()+timeout
        while not self.is_set():
            if end is not None and time.monotonic()>=end: return False
            self.local.wait(.02 if end is None else min(.02,max(0,end-time.monotonic())))
        return True

def _supported(fn,*args,**kwargs):
    parameters=inspect.signature(fn).parameters
    if not any(p.kind==p.VAR_KEYWORD for p in parameters.values()): kwargs={k:v for k,v in kwargs.items() if k in parameters}
    return fn(*args,**kwargs)

def _inside(rect,roi):
    return roi is None or (roi[0]<=rect[0]<rect[2]<=roi[2] and roi[1]<=rect[1]<rect[3]<=roi[3])

class Desktop:
    def _test_address_readback(self,hwnd,node):
        """Local fixture observation only; never serialize an unlisted URL."""
        import os
        from cueglide.dokkaebi import is_address_label
        if os.environ.get('DOKKAEBI_LOCAL_TEST_READBACK')!='1': return
        callback=getattr(self,'address_readback_emit',None)
        if callback is None or getattr(node,'ControlTypeName','')!='EditControl' or not is_address_label(getattr(node,'Name','')): return
        try:
            value=node.GetValuePattern().Value
            if not isinstance(value,str): value=None
        except Exception: value=None
        callback(hwnd,int(time.time()*1000),value)
    def _input_dispatch(self,kind,hwnd):
        from cueglide import windows
        callback=getattr(self,'input_dispatch_emit',None)
        if callback is not None:
            callback({'epoch_ms':int(time.time()*1000),'hwnd':int(hwnd),'foreground_hwnd':int(windows.user.GetForegroundWindow()),'kind':kind})
    def __init__(self):
        self._uia_cache=threading.local()
    def _cache_elements(self,hwnd,elements):
        cache=getattr(self._uia_cache,'windows',{})
        cache[hwnd]={'thread_id':threading.get_ident(),'elements':elements}
        self._uia_cache.windows=cache
    def _elements_for(self,hwnd):
        entry=getattr(self._uia_cache,'windows',{}).get(hwnd)
        if entry is None or entry['thread_id']!=threading.get_ident():
            self.snapshot(hwnd)
            entry=getattr(self._uia_cache,'windows',{}).get(hwnd)
        if entry is None or entry['thread_id']!=threading.get_ident(): raise DesktopError('stale_target')
        return entry['elements']
    def foreground_hwnd(self): return self._api().user.GetForegroundWindow()
    def begin_verification_tool(self): self._verification_recent=None
    def verification_point(self,hwnd,rect):
        import ctypes as c
        from ctypes import wintypes as w
        from cueglide import windows
        bounds=w.RECT(); origin=w.POINT()
        if not windows.user.GetClientRect(c.c_void_p(hwnd),c.byref(bounds)) or not windows.user.ClientToScreen(c.c_void_p(hwnd),c.byref(origin)): return 'rect'
        if not _inside(rect,(origin.x,origin.y,origin.x+bounds.right,origin.y+bounds.bottom)): return 'rect'
        hit=windows.user.WindowFromPoint(windows._center(rect))
        root=windows.user.GetAncestor(hit,2) if hit else 0
        if root!=hwnd and hit!=hwnd:
            title=windows._title(root or hit) if hit else ''
            return 'occluded_by_hud' if title in getattr(self,'verification_hud_titles',{'도깨비 · DOKKAEBI'}) else 'occluded'
        return None
    def verification_snapshot(self,hwnd,keys=None):
        import uiautomation as auto
        from cueglide import windows
        from cueglide.dokkaebi import is_address_label
        with auto.UIAutomationInitializerInThread():
            window=windows._window(hwnd); controls={}; dialogs=[]; url=None
            process=(hwnd,windows._pid(hwnd))
            cached=getattr(self,'_verification_browser',None)
            if cached is None or cached[0]!=process:
                cached=(process,canonical_app(self._image(self._api(),hwnd)) in ('chrome','edge'))
                self._verification_browser=cached
            browser=cached[1]
            if keys is not None: self._elements_for(hwnd)
            discovered=getattr(self,'_verification_targets',{})
            if keys is None:
                recent=getattr(self,'_verification_recent',None)
                targets=recent[2] if recent and recent[0]==hwnd and time.monotonic()-recent[1]<.5 else self.snapshot(hwnd)
                self._verification_recent=None
                discovered[hwnd]={target.key:target for target in targets}; self._verification_targets=discovered
            else: targets=[discovered.get(hwnd,{})[key] for key in keys if key in discovered.get(hwnd,{})]
            focused=auto.GetFocusedControl()
            for _ in range(16):
                if not focused: break
                if _dialog_node(focused): dialogs.append(_dialog_description(focused,'대화상자'))
                try: focused=focused.GetParentControl()
                except Exception: break
            dialog=_descendant_dialog(auto.ControlFromHandle(hwnd))
            if dialog is not None: dialogs.append(_dialog_description(dialog,'대화상자'))
            dialogs=list(dict.fromkeys(dialogs))
            reasons={}
            elements=self._elements_for(hwnd)
            for target in targets:
                node=elements.get(target.key)
                reason=self.verification_point(hwnd,target.rect) if node is None else None
                if reason: reasons[target.key]=reason
                if node is None and reason is None: node=auto.ControlFromPoint(*((target.rect[0]+target.rect[2])//2,(target.rect[1]+target.rect[3])//2))
                matched=None
                for _ in range(8):
                    if not node: break
                    candidate=windows._target(node,window,page=True)
                    if candidate is not None and candidate.key==target.key: matched=candidate; break
                    node=node.GetParentControl()
                if matched is None and keys is not None:
                    reasons.setdefault(target.key,'missing'); continue
                actual=matched or target; in_document=not browser; ancestor=node if matched else None
                for _ in range(24):
                    if not ancestor: break
                    if getattr(ancestor,'ControlTypeName','')=='DocumentControl': in_document=True; break
                    ancestor=ancestor.GetParentControl()
                value=None if not matched or getattr(actual,'protected',False) or actual.role not in ('Edit','ComboBox','Document') else _read_control_text(node)
                controls[target.key]={'name':actual.label,'role':actual.role,'rect':actual.rect,'value':value,'toggle':getattr(actual,'toggle',None),'document':in_document}
                if is_address_label(actual.label): url=value
            return {'title':windows._title(hwnd),'url':url,'foreground':self._foreground_belongs(hwnd),'dialogs':dialogs,'controls':controls,'reasons':reasons}
    def navigate(self,url,window=None):
        window=window or self.open_app('edge'); hwnd=window['hwnd']
        self.focus_window(window)
        self.press_keys(hwnd,'ctrl+l'); self.type_text(hwnd,url); before=self.document_state(hwnd); self.press_keys(hwnd,'enter')
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if getattr(self,'cancel_event',None) is not None and self.cancel_event.is_set(): raise RuntimeError()
            after=self.document_state(hwnd)
            if after!=before: return {'window':window,'verified':True}
            time.sleep(.3)
        raise DesktopError('input_unverified')
    def document_state(self,hwnd):
        import uiautomation as auto
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            pending=[auto.ControlFromHandle(hwnd)]; retained=[]; documents=[]; address=None
            from cueglide.dokkaebi import is_address_label
            while pending and len(retained)<128:
                node=pending.pop(0); retained.append(node)
                role=getattr(node,'ControlTypeName','')
                if role=='DocumentControl': documents.append((node.Name,tuple(node.GetRuntimeId() or ())))
                if role=='EditControl' and is_address_label(getattr(node,'Name','')): address=_read_control_text(node)
                try: pending.extend(node.GetChildren()[:24])
                except Exception: pass
            return (windows._title(hwnd),address,tuple(documents))
    def _api(self):
        if getattr(self,'_win_api',None) is not None: return self._win_api
        import ctypes as c
        from ctypes import wintypes as w
        from cueglide import launch
        api=launch._Desktop()
        api.kernel.GetCurrentThreadId.restype=w.DWORD
        api.user.GetWindowThreadProcessId.restype=w.DWORD
        api.user.AttachThreadInput.argtypes=(w.DWORD,w.DWORD,w.BOOL)
        api.user.BringWindowToTop.argtypes=(w.HWND,)
        api.user.GetAncestor.argtypes=(w.HWND,w.UINT); api.user.GetAncestor.restype=w.HWND
        api.user.GetWindow.argtypes=(w.HWND,w.UINT); api.user.GetWindow.restype=w.HWND
        self._win_api=api
        return api
    def _image(self, api, hwnd):
        import ctypes as c
        from ctypes import wintypes as w
        from pathlib import PureWindowsPath
        pid=w.DWORD()
        api.user.GetWindowThreadProcessId(hwnd,c.byref(pid))
        handle=api.kernel.OpenProcess(0x1000,False,pid.value)
        if not handle: return ''
        try:
            image=c.create_unicode_buffer(32768); size=w.DWORD(len(image))
            if api.kernel.QueryFullProcessImageNameW(handle,0,image,c.byref(size)):
                return PureWindowsPath(image.value).name.lower()
            return ''
        finally: api.kernel.CloseHandle(handle)
    def list_windows(self):
        from cueglide import windows
        api=self._api()
        return [{'hwnd':h,'title':windows._title(h),'app':self._image(api,h)}
                for h in api.windows() if api.user.IsWindowVisible(h) and windows._title(h)]
    def _owned_handle(self,hwnd,candidate):
        from cueglide import windows
        return windows._foreground_matches(hwnd,candidate)
    def _foreground_belongs(self,hwnd):
        u=self._api().user; foreground=u.GetForegroundWindow()
        return self._owned_handle(hwnd,foreground) and u.GetForegroundWindow()==foreground
    def _ensure_input_window(self,hwnd):
        cancel=getattr(self,'cancel_event',None)
        if cancel is not None and cancel.is_set(): raise RuntimeError()
        if not self._foreground_belongs(hwnd): self._foreground(hwnd)
        if not self._foreground_belongs(hwnd) or (cancel is not None and cancel.is_set()): raise RuntimeError()
    def _dialog_title(self,foreground,hwnd=None):
        from cueglide import windows
        fallback=windows._title(foreground)[:160]
        try:
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                try:
                    node=auto.GetFocusedControl(); ancestors=[]
                    for _ in range(32):
                        if node is None: break
                        ancestors.append(node)
                        if _dialog_node(node):
                            description=_dialog_description(node,fallback)
                            if description!=fallback: return description
                        node=node.GetParentControl()
                except Exception: pass
                for handle in dict.fromkeys((hwnd or foreground,foreground)):
                    try: dialog=_descendant_dialog(auto.ControlFromHandle(handle))
                    except Exception: continue
                    if dialog is not None:
                        description=_dialog_description(dialog,fallback)
                        if description!=fallback: return description
                return fallback
        except Exception: return fallback
    def _foreground(self, hwnd):
        from ctypes import wintypes as w
        import ctypes as c
        api=self._api(); u=api.user
        from cueglide import windows
        foreground=u.GetForegroundWindow()
        if foreground and foreground!=hwnd and u.GetAncestor(foreground,3)==hwnd and windows._pid(foreground)==windows._pid(hwnd) and not self._foreground_belongs(hwnd):
            raise DesktopError('dialog',title=self._dialog_title(foreground,hwnd))
        if self._foreground_belongs(hwnd) and not u.IsIconic(hwnd): return
        if u.IsIconic(hwnd): u.ShowWindowAsync(hwnd,9)
        current=api.kernel.GetCurrentThreadId()
        accepted=False
        for attempt in range(2):
            attached=[]
            try:
                for handle in (u.GetForegroundWindow(),hwnd):
                    pid=w.DWORD(); tid=u.GetWindowThreadProcessId(handle,c.byref(pid))
                    if tid and tid!=current and tid not in attached and u.AttachThreadInput(current,tid,True): attached.append(tid)
                u.BringWindowToTop(hwnd); accepted=bool(u.SetForegroundWindow(hwnd))
            finally:
                for tid in reversed(attached): u.AttachThreadInput(current,tid,False)
            for _ in range(5):
                if self._foreground_belongs(hwnd): return
                if getattr(self,'cancel_event',None) is not None and self.cancel_event.is_set(): raise RuntimeError()
                time.sleep(.05)
        foreground=u.GetForegroundWindow()
        if foreground and foreground!=hwnd and u.GetAncestor(foreground,3)==hwnd and windows._pid(foreground)==windows._pid(hwnd):
            raise DesktopError('dialog',title=self._dialog_title(foreground,hwnd))
        raise DesktopError('foreground',reason_code='foreground_mismatch' if accepted else 'set_foreground_refused')
    def open_app(self, name):
        from cueglide import launch, windows
        if name not in APPS: raise ValueError()
        if name in ('chrome','edge'):
            hwnd=launch.open_browser(name)
            return {'hwnd':hwnd,'title':windows._title(hwnd),'app':{'chrome':'chrome.exe','edge':'msedge.exe'}[name]}
        import os, subprocess
        from pathlib import Path
        system=Path(os.environ.get('SystemRoot',r'C:\Windows'))
        paths={'notepad':system/'System32/notepad.exe','calculator':system/'System32/calc.exe','explorer':system/'explorer.exe','paint':system/'System32/mspaint.exe'}
        images={'notepad':{'notepad.exe'},'calculator':{'calculatorapp.exe','calculator.exe','calc.exe'},'explorer':{'explorer.exe'},'paint':{'mspaint.exe'},'settings':{'systemsettings.exe'}}[name]
        before={w['hwnd'] for w in self.list_windows()}
        try:
            if name=='settings': os.startfile('ms-settings:')
            else: subprocess.Popen([str(paths[name])],shell=False)
        except OSError as exc: raise DesktopError('launch') from exc
        deadline=time.monotonic()+10; start=time.monotonic(); found=[]
        while time.monotonic()<deadline:
            found=[w for w in self.list_windows() if w['app'] in images]
            new=[w for w in found if w['hwnd'] not in before]
            if new: found=new; break
            if found and time.monotonic()-start>=1: break
            time.sleep(.1)
        if not found: raise DesktopError('window_missing')
        window=found[0]; self._foreground(window['hwnd']); return window
    def focus_window(self, window): self._foreground(window['hwnd'])
    def snapshot(self, hwnd):
        from cueglide import windows
        elements={}; result=_supported(windows.snapshot,hwnd,page=True,elements=elements); self.target_aliases={t.key:list(getattr(t,'aliases',())) for t in result}
        self._cache_elements(hwnd,elements)
        self._verification_recent=(hwnd,time.monotonic(),result)
        discovered=getattr(self,'_verification_targets',{}); discovered[hwnd]={t.key:t for t in result}; self._verification_targets=discovered
        return result
    def sections_for(self,hwnd,targets):
        import uiautomation as auto
        result={}
        with auto.UIAutomationInitializerInThread():
            elements=self._elements_for(hwnd)
            for target in targets:
                node=elements.get(target.key); labels=[]
                for _ in range(8):
                    if node is None: break
                    try: node=node.GetParentControl()
                    except Exception: break
                    if node is None or getattr(node,'ControlTypeName','') in ('WindowControl','DocumentControl'): break
                    name=str(getattr(node,'Name','')).strip()
                    if name and name!=target.label and name not in labels: labels.append(name[:120])
                result[target.key]=labels
        return result
    def page_targets(self,hwnd,targets):
        import uiautomation as auto
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            elements=self._elements_for(hwnd)
            return [target for target in targets if elements.get(target.key) is not None and windows._document_descendant(elements[target.key])]
    def search_snapshot(self,hwnd,page_only=False):
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            targets=self.snapshot(hwnd)
            return self.page_targets(hwnd,targets) if page_only else targets
    def automation_id_for(self,hwnd,key):
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            node=self._elements_for(hwnd).get(key)
            return getattr(node,'AutomationId',None) if node is not None else None
    def target_needs_scroll(self,hwnd,target):
        if getattr(target,'offscreen',False): return True
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            node=self._elements_for(hwnd).get(target.key)
            if node is None: raise DesktopError('stale_target')
            return bool(getattr(node,'IsOffscreen',False)) or self.verification_point(hwnd,target.rect)=='rect'
    def _scroll_visible_rect(self,element,target):
        from math import isfinite
        deadline=time.monotonic()+.6; last=None; rect=None; document_rect=None
        def bounds(node):
            box=node.BoundingRectangle
            value=(box.left,box.top,box.right,box.bottom)
            return value if all(isfinite(v) for v in value) and value[2]>value[0] and value[3]>value[1] else None
        while True:
            cancel=getattr(self,'cancel_event',None)
            if cancel is not None and cancel.is_set(): raise DesktopError('surface',reason_code='scroll_cancelled')
            if tuple(element.GetRuntimeId())!=tuple(target.runtime_id) or not element.IsEnabled:
                raise DesktopError('stale_target',reason_code='scroll_target_unverified')
            rect=bounds(element); node=element; document_rect=None
            for _ in range(32):
                if node is None: break
                if getattr(node,'ControlTypeName','')=='DocumentControl': document_rect=bounds(node); break
                node=node.GetParentControl()
            visible=not element.IsOffscreen and rect is not None and document_rect is not None and max(rect[0],document_rect[0])<min(rect[2],document_rect[2]) and max(rect[1],document_rect[1])<min(rect[3],document_rect[3])
            if visible and last==(rect,document_rect): return rect
            last=(rect,document_rect) if visible else None
            if time.monotonic()>=deadline:
                raise DesktopError('surface',reason_code='scroll_not_visible',target_rect=rect,document_rect=document_rect)
            if cancel is not None: cancel.wait(.025)
            else: time.sleep(.025)
    def scroll_target(self,hwnd,target):
        import uiautomation as auto
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            self._ensure_input_window(hwnd)
            dialog=_descendant_dialog(auto.ControlFromHandle(hwnd))
            if dialog is not None: raise DesktopError('dialog',title=_dialog_description(dialog,'대화상자'),reason_code='dialog')
            # COM initialization may have ended since the previous call even on
            # this same thread. Resolve inside this acting apartment every time.
            resolved=next((item for item in self.snapshot(hwnd) if item.key==target.key),None)
            if resolved is None or resolved.label!=target.label or resolved.role!=target.role or tuple(getattr(resolved,'runtime_id',()))!=tuple(getattr(target,'runtime_id',())):
                raise DesktopError('stale_target',reason_code='scroll_target_unverified')
            element=self._elements_for(hwnd).get(target.key)
            try: rect=windows.scroll_into_view(resolved,element=element)
            except RuntimeError as exc:
                code=str(exc)
                if code in ('scroll_target_unverified','scroll_unavailable'):
                    raise DesktopError('surface',reason_code=code) from exc
                if code!='scroll_not_visible': raise
            rect=self._scroll_visible_rect(element,resolved)
            fresh=next((item for item in self.snapshot(hwnd) if item.key==target.key),None)
            if fresh is None or getattr(fresh,'offscreen',False) or fresh.label!=target.label or fresh.role!=target.role or tuple(fresh.rect)!=tuple(rect): raise DesktopError('stale_target')
            return fresh
    def select_option(self,hwnd,target,option):
        from cueglide import windows
        if getattr(self,'cancel_event',None) is not None and self.cancel_event.is_set(): raise RuntimeError()
        result=windows.select_option(hwnd,target,option,cancel_event=getattr(self,'cancel_event',None))
        if not isinstance(result,dict) or _window_text(result.get('selected',''))!=_window_text(option): raise DesktopError('input_unverified')
        return result
    def click(self, hwnd, target):
        try: self.ensure_input_ready(hwnd,allow_unbound=True)
        except DesktopError as exc:
            exc.values.setdefault('reason_code','dialog' if exc.code=='dialog' else 'focused_element_mismatch')
            raise
        from cueglide import windows
        try: return windows.click(hwnd,target,dispatch=lambda:self._input_dispatch('click',hwnd))
        except RuntimeError as exc:
            reason='foreground_mismatch' if not self._foreground_belongs(hwnd) else self.verification_point(hwnd,target.rect) or 'click_surface_or_identity'
            if reason=='click_surface_or_identity':
                known={'항목의 위치나 상태가 달라졌습니다. 다시 미리 보세요.':'click_identity_changed','항목의 상태를 읽지 못했습니다. 다시 미리 보세요.':'click_identity_unreadable','기본 동작이 일부 실행됐을 수 있습니다. 재시도하지 말고 화면을 확인하세요.':'click_partial_action'}
                reason=known.get(str(exc),reason)
            raise DesktopError('surface',reason_code=reason) from exc
    def vision_point_check(self,hwnd,query,rect):
        import uiautomation as auto
        from cueglide.core import Target
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            reason=self.verification_point(hwnd,rect)
            if reason: raise DesktopError('surface',reason_code=reason)
            node=auto.ControlFromPoint((rect[0]+rect[2])//2,(rect[1]+rect[3])//2)
            if node is None: raise DesktopError('surface',reason_code='vision_identity_unavailable')
            for _ in range(6):
                role=getattr(node,'ControlTypeName','')
                if role in ('DocumentControl','WindowControl'): break
                label=str(getattr(node,'Name','')).strip()
                if label and role in ('ButtonControl','EditControl','ComboBoxControl','CheckBoxControl','HyperlinkControl','TextControl'):
                    candidate=Target('point',label,role.removesuffix('Control'),rect)
                    if not field_matches(query,[candidate]): raise DesktopError('vision_label_mismatch',reason_code='vision_label_mismatch')
                    return
                node=node.GetParentControl()
                if node is None: break
    def click_vision(self, hwnd, target):
        import ctypes as c
        from cueglide import windows
        vision=target['_vision']; model=target['_model']
        baseline=target['baseline']; retried=False
        deadline=target.get('observed_at',0)+30
        cancel=target.get('_cancel')
        def check_live():
            windows._check_time(deadline)
            if cancel is not None and cancel.is_set(): raise RuntimeError()
        def validate(current):
            nonlocal baseline,retried
            check_live()
            if not vision.region_matches(baseline,current,target['rect']):
                if retried: raise RuntimeError()
                retried=True
                if not _supported(vision.revalidate,target['query'],hwnd,model,target['rect'],baseline,current,roi=target.get('roi'),cancel=cancel): raise RuntimeError()
            baseline=current
            check_live()
        check_live()
        if not windows._CLICK_LOCK.acquire(False): raise RuntimeError()
        try:
            identity=windows._window(hwnd)[0]
            rect=target['rect']; bounds=identity[3]
            if not (bounds[0]<=rect[0]<rect[2]<=bounds[2] and bounds[1]<=rect[1]<rect[3]<=bounds[3]): raise RuntimeError()
            point=windows._center(rect); origin=windows._pointer()
            windows._check_surface(hwnd,point)
            validate(_supported(vision.capture,hwnd,roi=target.get('roi'),maximum=target.get('maximum',1024),model_id=getattr(model,'model','qwen3')))
            if windows._pointer()!=origin or windows._window(hwnd)[0]!=identity: raise RuntimeError()
            windows._check_surface(hwnd,point); check_live()
            self.vision_point_check(hwnd,target['query'],rect)
            if not windows.user.SetCursorPos(point.x,point.y): raise RuntimeError()
            time.sleep(.08)
            validate(_supported(vision.capture,hwnd,roi=target.get('roi'),maximum=target.get('maximum',1024),model_id=getattr(model,'model','qwen3')))
            if windows._window(hwnd)[0]!=identity or windows._pointer()!=(point.x,point.y): raise RuntimeError()
            windows._check_surface(hwnd,point); check_live()
            self.vision_point_check(hwnd,target['query'],rect)
            events=(windows._Input*2)(windows._Input(mouse=windows._Mouse(flags=2)),windows._Input(mouse=windows._Mouse(flags=4)))
            self._input_dispatch('click',hwnd)
            if windows.user.SendInput(2,events,c.sizeof(windows._Input))!=2: raise RuntimeError()
            return msg('server.vision.clicked')
        finally: windows._CLICK_LOCK.release()
    def click_region(self,hwnd,target):
        import ctypes as c
        from cueglide import windows
        cancel=getattr(self,'cancel_event',None)
        def check():
            if cancel is not None and cancel.is_set(): raise RuntimeError()
        if not windows._CLICK_LOCK.acquire(False): raise RuntimeError()
        try:
            check(); identity=windows._window(hwnd)[0]; bounds=identity[3]
            if not _inside(target.rect,bounds): raise RuntimeError()
            point=windows._center(target.rect); origin=windows._pointer()
            windows._check_surface(hwnd,point); check()
            if windows._window(hwnd)[0]!=identity or windows._pointer()!=origin: raise RuntimeError()
            if not windows.user.SetCursorPos(point.x,point.y): raise RuntimeError()
            time.sleep(.08); check(); windows._check_surface(hwnd,point)
            if windows._window(hwnd)[0]!=identity or windows._pointer()!=(point.x,point.y): raise RuntimeError()
            events=(windows._Input*2)(windows._Input(mouse=windows._Mouse(flags=2)),windows._Input(mouse=windows._Mouse(flags=4)))
            self._input_dispatch('click',hwnd)
            if windows.user.SendInput(2,events,c.sizeof(windows._Input))!=2: raise RuntimeError()
            return msg('server.tool.done',label=msg('server.tool.click'))
        finally: windows._CLICK_LOCK.release()
    def move_pointer(self, hwnd, target):
        from cueglide import windows
        return windows.move(hwnd,target,deadline=time.monotonic()+2)
    def _checked_focus(self,auto,hwnd,target=None,expected=None,allow_unbound=False):
        from cueglide import windows
        if not self._foreground_belongs(hwnd): raise DesktopError('focus_target',reason_code='foreground_mismatch')
        node=auto.GetFocusedControl()
        try:
            identity=check_focus_tree(node,hwnd,windows.user.GetForegroundWindow(),lambda handle:windows.user.GetAncestor(handle,2),windows._title)
        except DesktopError as exc:
            if exc.code=='dialog' and exc.values.get('title') in (windows._title(hwnd),windows._title(windows.user.GetForegroundWindow())):
                exc.values['title']=self._dialog_title(windows.user.GetForegroundWindow(),hwnd)
            raise
        if (node.IsPassword and not allow_unbound) or (not identity and not (allow_unbound and windows.user.GetForegroundWindow()==hwnd)): raise DesktopError('focus_target',reason_code='focused_element_mismatch')
        if expected is not None:
            current=node; matched=False
            for _ in range(12):
                if current is None: break
                if tuple(current.GetRuntimeId() or ())==expected: matched=True; break
                current=current.GetParentControl()
            if not matched: raise DesktopError('focus_target',reason_code='focused_element_mismatch')
        elif target is not None:
            current=node; matched=False; window=windows._window(hwnd)
            for _ in range(12):
                if current is None: break
                candidate=windows._target(current,window,page=True)
                if candidate is not None and candidate.key==target.key: matched=True; break
                current=current.GetParentControl()
            if not matched: raise DesktopError('focus_target',reason_code='focused_element_mismatch')
        windows._check_keys()
        return node,identity
    def reset_input_guard(self):
        self._last_input_verified=None; self._last_focus=None
    def ensure_input_ready(self,hwnd,allow_unbound=False):
        import uiautomation as auto
        self._ensure_input_window(hwnd)
        with auto.UIAutomationInitializerInThread(): self._checked_focus(auto,hwnd,allow_unbound=allow_unbound)
    def focused_target_info(self,hwnd):
        import uiautomation as auto
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            if not self._foreground_belongs(hwnd): raise RuntimeError()
            node=auto.GetFocusedControl()
            return {'name':node.Name,'role':node.ControlTypeName.removesuffix('Control'),'is_password':bool(node.IsPassword)}
    def target_password_flag(self,hwnd,key):
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            node=self._elements_for(hwnd).get(key)
            return bool(node.IsPassword) if node is not None else None
    def input_is_empty(self,hwnd,target=None):
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            node,_=self._checked_focus(auto,hwnd,target=target)
            value=_read_control_text(node)
            return value=='' if isinstance(value,str) else None
    def typed_value_matches(self,hwnd,target):
        saved=getattr(self,'_verified_input',None)
        if target is None or saved is None or saved[:2]!=(hwnd,target.key): return False
        import uiautomation as auto
        from cueglide import windows
        with auto.UIAutomationInitializerInThread():
            pending=[auto.ControlFromHandle(hwnd)]; retained=[]; window=windows._window(hwnd)
            while pending and len(retained)<128:
                node=pending.pop(0); retained.append(node)
                candidate=windows._target(node,window,page=True)
                if candidate is not None and candidate.key==target.key: return _read_control_text(node)==saved[2]
                try: pending.extend(node.GetChildren()[:24])
                except Exception: pass
        return False
    def type_text(self, hwnd, text, target=None, replace=False):
        self._last_input_verified=False; self._last_focus=None
        self._ensure_input_window(hwnd)
        import uiautomation as auto
        import ctypes as c
        from ctypes import wintypes as w
        from cueglide import windows
        class Keyboard(c.Structure):
            _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
        class Payload(c.Union):
            _fields_=[('keyboard',Keyboard),('mouse',windows._Mouse)]
        class Input(c.Structure):
            _anonymous_=('payload',)
            _fields_=[('kind',w.DWORD),('payload',Payload)]
        with auto.UIAutomationInitializerInThread():
            node,identity=self._checked_focus(auto,hwnd,target=target)
            if node.ControlTypeName not in ('EditControl','ComboBoxControl'):
                try: writable_document=node.ControlTypeName=='DocumentControl' and node.GetValuePattern().IsReadOnly is False
                except Exception: writable_document=False
                if not writable_document: raise DesktopError('focus_target')
            self._last_input_verified=False
            def check():
                cancel=getattr(self,'cancel_event',None)
                if cancel is not None and cancel.is_set(): raise RuntimeError()
                self._checked_focus(auto,hwnd,expected=identity)
            def send_unicode(unit):
                events=(Input*2)(Input(kind=1,keyboard=Keyboard(scan=unit,flags=4)),Input(kind=1,keyboard=Keyboard(scan=unit,flags=6)))
                self._input_dispatch('type',hwnd)
                if windows.user.SendInput(2,events,c.sizeof(Input))!=2: raise RuntimeError()
            try: _type_with_readback(node,lambda:verified_literal(node,text,check,send_unicode,replace=replace,emit=getattr(self,'verify_emit',None),dispatch=lambda:self._input_dispatch('type',hwnd)))
            except Exception:
                self._verified_input=None
                raise
            self._verified_input=(hwnd,target.key,_read_control_text(node)) if target is not None else None
            self._last_focus=(hwnd,identity); self._last_input_verified=True
    def press_keys(self, hwnd, keys, target=None):
        self._ensure_input_window(hwnd)
        import uiautomation as auto
        from cueglide.dokkaebi import is_address_label
        allowed={'ctrl+l':'{Ctrl}l','enter':'{Enter}','tab':'{Tab}','escape':'{Esc}','ctrl+a':'{Ctrl}a','ctrl+c':'{Ctrl}c','ctrl+v':'{Ctrl}v','alt+f4':'{Alt}{F4}','win+r':'{Win}r'}
        keys=keys.lower()
        if keys not in allowed: raise ValueError()
        hud_platform.map_keys(keys,'win32')
        with auto.UIAutomationInitializerInThread():
            remembered=getattr(self,'_last_focus',None)
            expected=remembered[1] if target is None and remembered and remembered[0]==hwnd else None
            establish=keys in ('ctrl+l','escape','alt+f4','win+r')
            if not establish and expected is None and target is None: raise DesktopError('focus_target')
            if keys in ('enter','tab','ctrl+v') and getattr(self,'_last_input_verified',None) is False: raise DesktopError('input_unverified')
            node,identity=self._checked_focus(auto,hwnd,target=None if establish else target,expected=None if establish else expected,**({'allow_unbound':True} if keys in ('ctrl+l','escape') else {}))
            cancel=getattr(self,'cancel_event',None)
            if cancel is not None and cancel.is_set(): raise RuntimeError()
            if keys=='enter': self._test_address_readback(hwnd,node)
            self._input_dispatch('keys',hwnd)
            auto.SendKeys(allowed[keys])
            if keys=='ctrl+l':
                deadline=time.monotonic()+.5
                while True:
                    node,identity=self._checked_focus(auto,hwnd,allow_unbound=True)
                    if node.ControlTypeName=='EditControl' and identity and is_address_label(node.Name): break
                    if time.monotonic()>=deadline: raise DesktopError('focus_target')
                    cancel=getattr(self,'cancel_event',None)
                    if cancel is not None and cancel.is_set(): raise RuntimeError()
                    time.sleep(.025)
                self._last_focus=(hwnd,identity); self._last_input_verified=None
            elif keys not in ('ctrl+a','ctrl+c'):
                self._last_focus=None

class Tools:
    def __init__(self, desktop=None, overlay=None, policy=None, vision=None, model=None, verify_click=False):
        self.desktop=desktop or hud_platform.get_desktop(); self.overlay=overlay; self.targets={}
        if vision is None:
            try:
                from . import vision
            except ImportError: pass
        self.lang='ko'; self.cancel_event=None; self.depth='balanced'; self.clock=time.monotonic
        self.region_targets={}; self._cache=None; self._cache_key=None; self._cache_lock=threading.RLock(); self._jobs_lock=threading.Lock(); self._jobs=[]; self.hud_titles={'도깨비 · DOKKAEBI'}; self.hud_url=None
        self._uia_states={}; self._found_times={}
        from collections import deque
        self.transport_ledger=deque(maxlen=128); self.transport_emit=None
        self._transport_lock=threading.Lock(); self.transport_complete=True
        self._transport_issues={}; self._transport_lost_until=None
        self.input_ledger=deque(maxlen=128); self.input_emit=None; self._input_lock=threading.Lock(); self._input_local=threading.local(); self._input_lost_until=None
        native=getattr(self.desktop,'_inner',self.desktop)
        self._input_instrumented=isinstance(native,Desktop)
        self.fixture_url_allowlist=()
        if self._input_instrumented:
            native.input_dispatch_emit=self._record_input_dispatch
            native.address_readback_emit=self._record_address_readback
        self.verify_click=verify_click
        self.policy=policy; self.vision=vision; self.model=model; self.vision_targets={}
        self.settings=None; self._resolved_vision_key=None; self._resolved_vision=None; self._vision_resolve_lock=threading.Lock()
    def _resolve_vision(self):
        from . import models
        settings=self.settings if self.settings is not None else getattr(self.model,'settings',None)
        # Legacy injected desktop/model doubles have no settings registry.
        if settings is None and not isinstance(self.model,models.Model): return self.model
        settings=settings or {}
        key=(id(self.model),json.dumps(settings,sort_keys=True,default=str),repr(self.policy),id(getattr(self,'secret_getter',None)),id(getattr(self,'pool',None)))
        with self._vision_resolve_lock:
            if key!=self._resolved_vision_key:
                self._resolved_vision=models.resolve_vision_model(settings,chat_model=self.model,policy=self.policy,secret_getter=getattr(self,'secret_getter',None),pool=getattr(self,'pool',None))
                self._resolved_vision_key=key
            resolved=self._resolved_vision
            if resolved is not None: resolved.session_id=getattr(self.model,'session_id',getattr(self,'session_id',None))
            return resolved
    def _vision_configured(self):
        return self.model is not None or bool(self.settings and self.settings.get('vision_model') not in (None,'auto'))
    def set_input_context(self,tool_call_id):
        self._input_local.tool_call_id=tool_call_id
    def _record_address_readback(self,hwnd,epoch_ms,value):
        import os
        from urllib.parse import urlsplit
        if os.environ.get('DOKKAEBI_LOCAL_TEST_READBACK')!='1': return
        allowed=set()
        for url in list(self.fixture_url_allowlist)[:64]:
            if not isinstance(url,str) or len(url)>2048: continue
            try:
                parsed=urlsplit(url)
                if parsed.scheme=='http' and parsed.hostname=='127.0.0.1' and not parsed.username and not parsed.password: allowed.add(url)
            except ValueError: continue
        match=isinstance(value,str) and value in allowed
        if self.input_emit: self.input_emit('address_readback',{'hwnd':int(hwnd),'epoch_ms':epoch_ms,'value':value if match else None,'match':match})
    def _record_input_dispatch(self,row):
        safe={key:row[key] for key in ('epoch_ms','hwnd','foreground_hwnd','kind')}
        safe['tool_call_id']=getattr(self._input_local,'tool_call_id',None)
        with self._input_lock:
            if len(self.input_ledger)==self.input_ledger.maxlen:
                lost=self.input_ledger[0]['epoch_ms']; self._input_lost_until=max(self._input_lost_until or lost,lost)
            self.input_ledger.append(safe)
        if self.input_emit: self.input_emit('input_dispatch',dict(safe))
    def input_dispatch_snapshot(self,since_epoch_ms=None):
        import math
        if since_epoch_ms is not None and (isinstance(since_epoch_ms,bool) or not isinstance(since_epoch_ms,(int,float)) or not math.isfinite(since_epoch_ms) or since_epoch_ms<0): raise ValueError('Invalid input interval')
        with self._input_lock:
            reasons=[] if self._input_instrumented else ['uninstrumented_backend']
            if self._input_lost_until is not None and (since_epoch_ms is None or since_epoch_ms<=self._input_lost_until): reasons.append('coverage_truncated')
            return {'records':[dict(r) for r in self.input_ledger if since_epoch_ms is None or r['epoch_ms']>=since_epoch_ms],'complete':not reasons,'reasons':reasons,'scope':'lifetime' if since_epoch_ms is None else 'since','since_epoch_ms':since_epoch_ms}
    def configured_model_id(self):
        from . import models
        model=self.model
        if isinstance(model,models.Model) and isinstance(model.id,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}',model.id): return model.id
        endpoint=getattr(model,'endpoint',None)
        if endpoint is not None:
            from urllib.parse import urlsplit
            url=urlsplit(endpoint.base)
            value=endpoint.model
            if url.scheme in ('http','https') and url.hostname and not url.username and not url.password and isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}',value): return value
        return None
    def _transport_config(self):
        model=self._resolve_vision(); endpoint=getattr(model,'endpoint',None)
        if endpoint is not None: base,name=endpoint.base,endpoint.model
        else:
            from . import models
            try: base,_,name=models.config_for(model.id,self.policy,settings=getattr(model,'settings',None),secret_getter=getattr(model,'secret_getter',None))
            except Exception: base,name='',getattr(model,'id','')
        provider='qwen' if 'qwen' in str(name).lower() else 'google' if 'gemini' in str(name).lower() else 'anthropic' if 'claude' in str(name).lower() else 'openai' if re.search(r'gpt|^o[134]',str(name).lower()) else 'unknown'
        return base,provider
    def _transport_sink(self):
        emit=self.transport_emit
        def record(event,row):
            if event!='vision_transport': return
            safe={key:row[key] for key in ('epoch_ms','endpoint_kind','policy_decision','bytes_sent','provider')}
            if safe['endpoint_kind'] not in ('loopback','lan','cloud') or safe['policy_decision'] not in ('allowed','blocked') or safe['provider'] not in ('qwen','google','openai','anthropic','unknown'): raise ValueError()
            if type(safe['epoch_ms']) is not int or type(safe['bytes_sent']) is not int or safe['bytes_sent']<0: raise ValueError()
            if safe['policy_decision']=='blocked': safe['bytes_sent']=0
            safe['complete']=row.get('complete') is True if 'complete' in row else safe['policy_decision']=='blocked' or safe['bytes_sent']>0
            with self._transport_lock:
                if not safe['complete'] or len(self.transport_ledger)==self.transport_ledger.maxlen: self.transport_complete=False
                if len(self.transport_ledger)==self.transport_ledger.maxlen:
                    lost=self.transport_ledger[0]['epoch_ms']
                    self._transport_lost_until=max(self._transport_lost_until or lost,lost)
                self.transport_ledger.append(safe)
            if emit is not None: emit(event,dict(safe))
        return record
    def _transport_unknown(self,reason):
        token=object()
        with self._transport_lock:
            self._transport_issues[token]={'reason':reason,'start':time.time()*1000,'end':None}
        return token
    def _transport_finished(self,token,observed=False):
        with self._transport_lock:
            if observed: self._transport_issues.pop(token,None)
            else:
                self._transport_issues[token]['end']=time.time()*1000; self.transport_complete=False
            if len(self._transport_issues)>128:
                for key,value in list(self._transport_issues.items()):
                    if value['end'] is not None:
                        self._transport_lost_until=max(self._transport_lost_until or value['end'],value['end'])
                        del self._transport_issues[key]; break
    def vision_transport_snapshot(self,since_epoch_ms=None):
        import math
        if since_epoch_ms is not None and (isinstance(since_epoch_ms,bool) or not isinstance(since_epoch_ms,(int,float)) or not math.isfinite(since_epoch_ms) or since_epoch_ms<0): raise ValueError('Invalid transport interval')
        with self._transport_lock:
            rows=[dict(row) for row in self.transport_ledger if since_epoch_ms is None or row['epoch_ms']>=since_epoch_ms]
            reasons={issue['reason'] for issue in self._transport_issues.values() if since_epoch_ms is None or issue['end'] is None or issue['end']>=since_epoch_ms}
            if any(not row['complete'] for row in rows): reasons.add('incomplete_record')
            if self._transport_lost_until is not None and (since_epoch_ms is None or since_epoch_ms<=self._transport_lost_until): reasons.add('coverage_truncated')
            return {'records':rows,'complete':not reasons,'reasons':sorted(reasons),'scope':'lifetime' if since_epoch_ms is None else 'since','since_epoch_ms':since_epoch_ms}
    def _ensure_vision(self):
        model=self._resolve_vision()
        if model is None: raise RuntimeError('Vision model unavailable')
        try: check_vision_policy(model,self.policy)
        except (CloudVisionDenied,PermissionError):
            from .vision import transport_record
            base,provider=self._transport_config()
            transport_record(base,'blocked',provider=provider,emit=self._transport_sink())
            raise
    def _vision_model(self,cancel=None):
        self._ensure_vision()
        selected_model=self._resolve_vision()
        selected_window=getattr(self,'_capture_bound_hwnd',None)
        inner=_supported(self._vision_adapter,cancel=cancel)
        def guarded(messages):
            if cancel is not None and cancel.is_set(): raise RuntimeError()
            if getattr(self,'_capture_bound_hwnd',None)!=selected_window: raise DesktopError('window_bound',reason_code='window_bound_mismatch')
            self._ensure_vision()  # Last check immediately before handing image messages to the adapter.
            if self._resolve_vision() is not selected_model: raise RuntimeError()
            token=self._transport_unknown('uninstrumented_adapter') if not getattr(inner,'transport_instrumented',False) else None
            try: result=inner(messages)
            finally:
                if token is not None: self._transport_finished(token)
            if cancel is not None and cancel.is_set(): raise RuntimeError()
            return result
        configured=getattr(getattr(selected_model,'endpoint',None),'model',None) or getattr(selected_model,'model',None) or getattr(selected_model,'id','qwen3')
        from . import models
        if isinstance(selected_model,models.Model):
            try: configured=models.config_for(selected_model.id,self.policy,settings=getattr(selected_model,'settings',None),secret_getter=getattr(selected_model,'secret_getter',None))[2]
            except Exception: pass
        guarded.model=getattr(inner,'model',configured); guarded.model_id=guarded.model
        return guarded
    def _vision_adapter(self,cancel=None):
        selected_model=self._resolve_vision(); endpoint=getattr(selected_model,'endpoint',None)
        if endpoint is not None:
            if self.policy is not None:
                from urllib.parse import urlsplit
                host=(urlsplit(endpoint.base).hostname or '').lower().rstrip('.')
                from .models import _allowed_hosts
                if host not in {h.lower().rstrip('.') for h in _allowed_hosts(self.policy)}: raise PermissionError()
            from .vision import OpenAICompatVision
            adapter=OpenAICompatVision(endpoint.base,endpoint.model,endpoint.key,emit=self._transport_sink())
            adapter.transport_instrumented=True
            return adapter
        if hasattr(selected_model,'vision'):
            import inspect
            model=selected_model; sink=self._transport_sink()
            def invoke(messages):
                observed=[]; token=self._transport_unknown('model_callback_missing')
                def emit(kind,row):
                    sink(kind,row)
                    if kind=='vision_transport': observed.append(True)
                try: return _supported(model.vision,messages,cancel=cancel or self.cancel_event,emit=emit)
                finally:
                    self._transport_finished(token,observed=bool(observed))
            invoke.transport_instrumented='emit' in inspect.signature(model.vision).parameters
            return invoke
        return selected_model
    def _hide_overlay(self):
        if self.overlay:
            self.overlay.hide()
            if self.overlay.flush() is False: raise RuntimeError()
    def _capture(self,hwnd,**kwargs):
        self._check_bound(hwnd)
        self._hide_overlay()
        return _supported(self.vision.capture,hwnd,**kwargs)
    def _frame(self,cache,hwnd,roi,maximum,model_id):
        self._check_bound(hwnd)
        if cache is not None:
            try: return cache.get()
            except Exception: pass
        return self._capture(hwnd,roi=roi,maximum=maximum,model_id=model_id) if hasattr(self.vision,'capture') else None
    def close(self):
        with self._jobs_lock:
            for job in self._jobs: job.set()
        with self._cache_lock:
            cache,self._cache=self._cache,None; self._cache_key=None
        if cache is not None: threading.Thread(target=cache.close,daemon=True).start()
    def _region(self,context):
        region=context.get('region')
        if region and self.clock()-region.get('set_at',region.get('at',0))>=300:
            context['region']=None; context['target']=None; context['target_id']=None
            self.region_targets.clear(); self.targets.clear(); self.vision_targets.clear(); self.close(); return None
        return region
    def prepare_action(self,name,args,context):
        self._region(context)
        if name not in ('click','type_text','highlight','move_pointer'): return
        key=args.get('target_id') or context.get('target_id')
        metadata=self.vision_targets.get(key)
        if metadata: self._check_vision_age(metadata)
        if key in self.region_targets and not context.get('region'): raise DesktopError('region_expired')
        region=context.get('region')
        if name not in ('click','type_text') or not region or args.get('target_id'): return
        if key in self.region_targets and self.region_targets[key]['set_at']==region['set_at']: return
        hwnd=region.get('hwnd')
        if not hwnd: raise ValueError()
        rect=tuple(region['rect'])
        candidates=[t for t in self.desktop.snapshot(hwnd) if _inside(t.rect,rect)]
        if name=='type_text': candidates=[t for t in candidates if t.role in ('Edit','Document')]
        from cueglide.core import Target
        import uuid
        if candidates:
            x,y=(rect[0]+rect[2])/2,(rect[1]+rect[3])/2
            target=min(candidates,key=lambda t:((t.rect[0]+t.rect[2])/2-x)**2+((t.rect[1]+t.rect[3])/2-y)**2)
            coordinate=False
        else:
            target=Target('region:'+uuid.uuid4().hex,'선택 영역','Region',rect); coordinate=True
        self.targets[target.key]=target
        self.region_targets[target.key]={'set_at':region['set_at'],'coordinate':coordinate}
        context['target_id']=target.key
        context['target']={'name':target.label,'role':target.role,'source':'region'}
    def _check_vision_age(self,metadata):
        age=self.clock()-metadata.get('observed_at',0)
        if age>=30: raise DesktopError('stale_target',reason_code='target_stale',age_ms=int(age*1000),attempt_epoch_ms=int(time.time()*1000))
    def _validate_id(self,args,context):
        key=args.get('target_id') or context.get('target_id')
        if key in self._uia_states:
            hwnd,state=self._uia_states[key]
            if hwnd!=(context.get('window') or {}).get('hwnd') or self.desktop.document_state(hwnd)!=state: raise DesktopError('stale_target')
        if key in self.vision_targets: self._check_vision_age(self.vision_targets[key])
        if key in self.region_targets and self._region(context) is None: raise DesktopError('region_expired')
    def _roi(self,context):
        region=self._region(context)
        if region: return tuple(region['rect'])
        target=self.targets.get(context.get('target_id'))
        if target:
            l,t,r,b=target.rect; return (l-96,t-96,r+96,b+96)
        return None
    def warm(self,context):
        if self.vision is None or not hasattr(self.vision,'FrameCache') or not self._vision_configured(): return None
        self._ensure_vision()
        window=context.get('window') or {}; hwnd=window.get('hwnd')
        if not hwnd: return None
        roi=self._roi(context); maximum=768 if self.depth=='fast' else 1024
        model_id=getattr(self._vision_model(),'model','qwen3'); key=(hwnd,roi,maximum,model_id)
        with self._cache_lock:
            if self._cache_key!=key:
                old=self._cache
                self._cache=_supported(self.vision.FrameCache,hwnd,roi=roi,maximum=maximum,model_id=model_id,capture_fn=self._capture)
                self._cache_key=key
                if old is not None: threading.Thread(target=old.close,daemon=True).start()
            self._cache.start(); return self._cache
    @staticmethod
    def _search_error_message(exc):
        text=str(exc).lower()
        if 'coinitialize' in text or 'not initialized' in text: return 'COM initialization unavailable'
        if 'different thread' in text or 'marshalled' in text or 'apartment' in text: return 'COM thread affinity mismatch'
        if 'roi' in text or 'crop' in text: return 'Invalid capture region'
        if 'timeout' in text or 'timed out' in text: return 'Operation timed out'
        if 'element' in text and ('unavailable' in text or 'stale' in text): return 'UIA element unavailable'
        return 'Exception details redacted'
    def _search_snapshot(self,query,hwnd,context):
        browser=canonical_app((context.get('window') or {}).get('app','')) in ('chrome','edge')
        browser_ui=bool(re.search(r'주소\s*창|주소\s*표시줄|\b탭\b|뒤로|앞으로|새로\s*고침|즐겨찾기|address\s*bar|\btab\b|\bback\b|\bforward\b|\breload\b|\brefresh\b',query,re.I))
        if hasattr(self.desktop,'search_snapshot'): return self.desktop.search_snapshot(hwnd,page_only=browser and not browser_ui)
        targets=self.desktop.snapshot(hwnd)
        if browser and not browser_ui and hasattr(self.desktop,'page_targets'):
            targets=self.desktop.page_targets(hwnd,targets)
        return targets
    def _find_hybrid(self,query,hwnd,context):
        import copy
        context=copy.deepcopy(context)
        roi=self._roi(context); selected=self._region(context) is not None
        maximum=768 if self.depth=='fast' else 1024
        cancel=SearchCancel(self.cancel_event); results=queue.Queue()
        diagnostics={'uia':'pending','vision':'pending'}; self._find_diagnostics=diagnostics
        uia_ready=threading.Event(); geometry={'median':None,'count':0}
        with self._jobs_lock:
            self._jobs=[j for j in self._jobs if not j.is_set()]; self._jobs.append(cancel)
        def uia():
            try:
                from statistics import median
                from math import isfinite
                snapshot=self._search_snapshot(query,hwnd,context)
                heights=[t.rect[3]-t.rect[1] for t in snapshot if t.role in ('Button','Edit','ComboBox','CheckBox','RadioButton','Hyperlink') and isfinite(t.rect[3]-t.rect[1]) and t.rect[3]>t.rect[1]]
                geometry['median']=median(heights) if heights else None
                geometry['count']=len(heights)
                candidates=[t for t in snapshot if not selected or _inside(t.rect,roi)]
                result=field_matches(query,candidates,getattr(self.desktop,'target_aliases',None))
                if roi is not None: result.sort(key=lambda t:not _inside(t.rect,roi))
                results.put(('uia',result[:5],None))
            except Exception as exc:
                diagnostics['uia_error']=type(exc).__name__; diagnostics['uia_message']=self._search_error_message(exc)
                results.put(('uia',[],exc))
            finally: uia_ready.set()
        def visual():
            from .models import ModelError
            try:
                self._ensure_vision()
                if cancel.is_set(): return
                self._hide_overlay(); model=self._vision_model(cancel)
                cache=self.warm(context)
                before=self._frame(cache,hwnd,roi,maximum,model.model)
                supplied=FrozenFrame(hwnd,roi,before) if before is not None else None
                while not uia_ready.wait(.02):
                    if cancel.is_set(): return
                if cancel.is_set(): return
                rows=_supported(self.vision.locate,query,hwnd,model,cancel=cancel,frame_cache=supplied,roi=roi,maximum=maximum,median_control_height=geometry['median'],median_control_height_count=geometry['count'])
                if getattr(rows,'reason',None)=='vision_box_implausible':
                    diagnostics['vision']='rejected'; diagnostics['vision_reason']='vision_box_implausible'
                    results.put(('vision',[],None)); return
                if cancel.is_set(): return
                # A selected region never falls back to a full-window image.
                if not rows and roi is not None and not selected:
                    roi_full=None
                    before=self._capture(hwnd,roi=roi_full,maximum=maximum,model_id=model.model) if hasattr(self.vision,'capture') else None
                    rows=_supported(self.vision.locate,query,hwnd,model,cancel=cancel,roi=None,maximum=maximum,median_control_height=geometry['median'],median_control_height_count=geometry['count'])
                    if getattr(rows,'reason',None)=='vision_box_implausible':
                        diagnostics['vision']='rejected'; diagnostics['vision_reason']='vision_box_implausible'
                        results.put(('vision',[],None)); return
                    used_roi=None
                else: used_roi=roi
                if cancel.is_set(): return
                after=self._capture(hwnd,roi=used_roi,maximum=maximum,model_id=model.model) if hasattr(self.vision,'capture') else None
                valid=[]
                for row in (rows if isinstance(rows,list) else [rows] if rows else [])[:5]:
                    if not isinstance(row,dict) or not row.get('rect') or not _inside(row['rect'],roi if selected else None): continue
                    if before is not None and (not hasattr(self.vision,'revalidate') or not _supported(self.vision.revalidate,query,hwnd,model,row['rect'],before,after,roi=used_roi,cancel=cancel)): continue
                    valid.append(dict(row,hwnd=hwnd,baseline=after,query=query,roi=used_roi,maximum=maximum,observed_at=self.clock(),found_at_epoch_ms=int(time.time()*1000)))
                results.put(('vision',valid,None))
            except (CloudVisionDenied,PermissionError,ModelError) as exc:
                diagnostics['vision']='blocked' if isinstance(exc,(CloudVisionDenied,PermissionError)) else 'model_error'
                diagnostics['vision_error']=type(exc).__name__; diagnostics['vision_message']=self._search_error_message(exc)
                results.put(('vision',[],None))
            except Exception as exc:
                diagnostics['vision']='error'; diagnostics['vision_error']=type(exc).__name__; diagnostics['vision_message']=self._search_error_message(exc)
                results.put(('vision',[],exc))
        threading.Thread(target=uia,daemon=True,name='hud-uia-find').start()
        use_vision=self.vision is not None and self._vision_configured()
        if not use_vision: diagnostics['vision']='unavailable'
        if use_vision: threading.Thread(target=visual,daemon=True,name='hud-vision-find').start()
        uia_done=False; vision_done=not use_vision; visual_result=[]; visual_error=None
        deadline=time.monotonic()+35
        try:
            while time.monotonic()<deadline:
                if self.cancel_event is not None and self.cancel_event.is_set(): raise RuntimeError()
                try: source,rows,error=results.get(timeout=.02)
                except queue.Empty: continue
                if source=='uia':
                    diagnostics['uia']='matched' if rows else 'error' if error else 'empty'
                    uia_done=True
                    if rows: return rows,{}
                else:
                    vision_done=True; visual_result=rows; visual_error=error
                    if diagnostics['vision']=='pending': diagnostics['vision']='matched' if rows else 'empty'
                if uia_done and vision_done:
                    if visual_error is not None: raise visual_error
                    from cueglide.core import Target
                    found=[]; metadata={}
                    for row in visual_result:
                        import uuid
                        key='vision:'+uuid.uuid4().hex
                        found.append(Target(key,row.get('name',query),row.get('role','Button'),tuple(row['rect'])))
                        metadata[key]=row
                    return found,metadata
            raise RuntimeError()
        finally: cancel.set()

    def _is_hud(self,window):
        title=str(window.get('title','')).strip()
        return title in self.hud_titles or bool(self.hud_url and self.hud_url in title)
    def _windows(self):
        rows=[w for w in self.desktop.list_windows() if not self._is_hud(w)]
        try: foreground=self.desktop.foreground_hwnd()
        except (AttributeError,RuntimeError,OSError): foreground=None
        if any(w['hwnd']==foreground for w in rows): self._last_non_hud_foreground=foreground
        return rows
    def _check_bound(self,hwnd,context=None):
        bound=(context or {}).get('_bound_hwnd',getattr(self,'_capture_bound_hwnd',None))
        if bound is not None and hwnd!=bound: raise DesktopError('window_bound',reason_code='window_bound_mismatch')
    def _resolve_window(self,query,context):
        def checked(row):
            self._check_bound(row['hwnd'],context); return row
        query=_window_text(query)
        all_rows=self._windows()
        rows=[w for w in all_rows if query and query in _window_text(w['title']+' '+w.get('app','')+' '+canonical_app(w.get('app','')))]
        if not rows and not query:
            allowed={canonical_app(x) for x in self.policy.allowed_apps} if self.policy else app_names(getattr(self.desktop,'system',None))
            controllable=[w for w in all_rows if canonical_app(w.get('app','')) in allowed]
            current=next((w for w in controllable if w['hwnd']==(context.get('window') or {}).get('hwnd')),None)
            if current is not None: return checked(current)
            if len(controllable)==1: return checked(controllable[0])
        if len(rows)==1: return checked(rows[0])
        current=(context.get('window') or {}).get('hwnd')
        chosen=[w for w in rows if w['hwnd']==current]
        if len(chosen)==1: return checked(chosen[0])
        import difflib
        try: foreground=self.desktop.foreground_hwnd()
        except (AttributeError,RuntimeError,OSError): foreground=None
        ranked=sorted(all_rows,key=lambda w:difflib.SequenceMatcher(None,query,_window_text(w['title'])).ratio(),reverse=True)[:3]
        def public(w):
            title=self.mask_args('find',{'query':_window_text(w['title'])[:160]},context)['query']
            return {'title':title,'foreground':w['hwnd']==foreground or bool(w.get('foreground',False))}
        candidates=[public(w) for w in ranked]
        browsers=[w for w in all_rows if canonical_app(w.get('app','')) in ('chrome','edge') and (w['hwnd']==foreground or w.get('foreground',False))]
        try: previous=self.desktop.previous_foreground_hwnd()
        except (AttributeError,RuntimeError,OSError): previous=getattr(self,'_last_non_hud_foreground',None)
        suggested=[w for w in all_rows if w['hwnd']==previous]
        mismatch=bool(query and not rows and len(suggested)==1)
        raise DesktopError('window_query_mismatch' if mismatch else 'window_query',candidates=' · '.join(w['title'] for w in candidates),window_candidates=candidates,foreground_candidate=public(browsers[0]) if len(browsers)==1 else None,suggested=public(suggested[0]) if mismatch else None)
    def policy_allows(self,name,args,context):
        if self.policy is None: return True
        allowed={canonical_app(x) for x in self.policy.allowed_apps}
        if name=='navigate' and not context.get('window') and not args.get('window'): return 'edge' in allowed
        if name=='open_app': return canonical_app(args.get('name','')) in allowed
        if name=='list_windows': return True
        rows=self._windows()
        if name=='focus_window' or args.get('window'):
            query=args.get('query','') if name=='focus_window' else args['window']
            try: selected=self._resolve_window(query,context)
            except DesktopError: return True  # Resolution errors are not policy denials; run/preflight rejects them.
            return canonical_app(selected.get('app','')) in allowed
        hwnd=(context.get('window') or {}).get('hwnd')
        if hwnd is None: return True  # Missing context is resolved separately, never treated as an app ban.
        return any(w['hwnd']==hwnd and canonical_app(w.get('app','')) in allowed for w in rows)
    def preflight(self,name,args,context):
        """Validate known prerequisites without focusing, clicking, or typing."""
        try:
            if name not in ('open_app','list_windows') and (context.get('window') or {}).get('hwnd') is not None: self._check_bound(context['window']['hwnd'],context)
            if context.get('ambiguous') and name in ('click','type_text','select_option'): raise DesktopError('ambiguous')
            if name not in PARAMS or not isinstance(args,dict) or set(args)-set(PARAMS[name]) or any(not isinstance(v,str) and not (name=='wait_for' and k=='timeout_s' and type(v) in (int,float)) for k,v in args.items()): raise ValueError()
            if name=='focus_window' or args.get('window'):
                self._resolve_window(args.get('query','') if name=='focus_window' else args['window'],context)
            elif name not in ('open_app','list_windows','navigate') and not (context.get('window') or {}).get('hwnd'):
                raise DesktopError('window_query')
            if name=='navigate': navigation_url(args.get('url',''))
            if name in ('click','type_text','move_pointer','press_keys','select_option'):
                self._validate_id(args,context)
                target=self.targets.get(args.get('target_id') or context.get('target_id'))
                if args.get('target_id') and target is None: raise DesktopError('find_first')
                window=context.get('window') or {}
                remembered=getattr(self.desktop,'_last_focus',None)
                known=target is not None or (remembered and remembered[0]==window.get('hwnd'))
                if name=='press_keys':
                    keys=args.get('keys','').lower().replace(' ','')
                    if context.get('_input_unverified') and keys in ('enter','tab','ctrl+v'): raise DesktopError('input_unverified')
                    if keys not in ('ctrl+l','escape','alt+f4','win+r') and not known and not context.get('_address_focused'): raise DesktopError('find_first')
                elif not known and not context.get('region') and not (name=='type_text' and context.get('_address_focused')):
                    raise DesktopError('find_first')
            return None
        except DesktopError as exc:
            key='server.error.'+exc.code
            result={'ok':False,'say':msg(key,self.lang,**exc.values),'key':key,'data':None}
            result.update({k:exc.values[k] for k in ('reason_code','age_ms','attempt_epoch_ms') if k in exc.values})
            if exc.code in ('window_query','window_query_mismatch'): result.update(self._window_error_data(exc)); result['say']+=' '+exc.values.get('candidates','')
            if exc.code in ('find_first','focus_target'): result['next_action']='find(query="대상 이름"); click(target_id="반환된 id"); type_text 또는 press_keys'
            return result
        except (ValueError,TypeError,KeyError): return {'ok':False,'say':msg('server.error.invalid',self.lang),'key':'server.error.invalid','data':None}
    def target_source(self,args,context):
        key=args.get('target_id') or context.get('target_id')
        return 'region' if key in self.region_targets else 'vision' if key in self.vision_targets else 'uia'
    def public_target(self,args,context):
        from cueglide.dokkaebi import is_address_label
        key=args.get('target_id') or context.get('target_id'); target=self.targets.get(key)
        if target is None: return None
        label=self.mask_args('find',{'query':target.label},context)['query']
        hwnd=(context.get('window') or {}).get('hwnd'); automation_id=getattr(target,'automation_id',None)
        if automation_id is None and hasattr(self.desktop,'automation_id_for'):
            try: automation_id=self.desktop.automation_id_for(hwnd,key)
            except Exception: pass
        if isinstance(automation_id,str): automation_id=self.mask_args('find',{'query':automation_id},context)['query']
        known={}; app=(context.get('window') or {}).get('app')
        role=getattr(target,'role',None); rect=getattr(target,'rect',None)
        if isinstance(role,str): known['role']=role
        if isinstance(rect,(tuple,list)) and len(rect)==4: known['rect']=list(rect)
        if isinstance(app,str) and app: known['app']=canonical_app(app)
        password=getattr(target,'is_password',None)
        if password is None and self.target_source(args,context)=='uia' and hasattr(self.desktop,'target_password_flag'):
            try: password=self.desktop.target_password_flag(hwnd,key)
            except Exception: pass
        if isinstance(password,bool): known['is_password']=password
        return {'id':key,'label':label,'hwnd':hwnd,'source':self.target_source(args,context),'automation_id':automation_id,'is_address':is_address_label(target.label),**known,**({'found_at_epoch_ms':self._found_times[key]} if key in self._found_times else {})}
    def _window_error_data(self,exc):
        rows=exc.values.get('window_candidates',[])
        return {'candidates':[w['title'] for w in rows],'window_candidates':rows,'foreground_candidate':exc.values.get('foreground_candidate'),'suggested':exc.values.get('suggested'),'next_action':'Retry once with an exact candidate title only when it matches the requested task; otherwise ask the user. Do not silently switch windows.'}
    def is_secret(self,args,context):
        target=dict(context.get('target') or {})
        actual=self.targets.get(args.get('target_id') or context.get('target_id'))
        if actual is not None: target.update(name=actual.label,is_password=bool(target.get('is_password') or getattr(actual,'is_password',False) or getattr(actual,'protected',False)))
        if actual is None and hasattr(self.desktop,'focused_target_info'):
            try: target.update(self.desktop.focused_target_info((context.get('window') or {}).get('hwnd')))
            except Exception: return True  # Unidentified input must not expose its text in an approval.
        return secret_text(args.get('text',''),target)
    def password_secret(self,args,context):
        target=dict(context.get('target') or {}); actual=self.targets.get(args.get('target_id') or context.get('target_id'))
        return bool(target.get('is_password') or target.get('protected') or getattr(actual,'protected',False) or getattr(actual,'is_password',False) or any(risk_match(getattr(actual,'label',target.get('name','')),word) for word in PASSWORD_LABELS))
    def masked_input(self,args,context): return masked(args.get('text',''),card=not self.password_secret(args,context))
    def mask_args(self,name,args,context):
        secret=name=='type_text' and self.is_secret(args,context)
        def clean(value,key=''):
            if isinstance(value,str): return self.masked_input(args,context) if secret and key=='text' else re.sub(r'(?<=//)[^/@\s]+@','●●●●@',CARD_PATTERN.sub(lambda m:masked(m.group()),value))
            if isinstance(value,dict): return {k:clean(v,k) for k,v in value.items()}
            if isinstance(value,list): return [clean(v,key) for v in value]
            return value
        return clean(args)

    def schema(self):
        return [{'type':'function','function':{'name':n,'description':msg('server.tool.'+n,self.lang)+(' — Use for dropdown/list/select/ComboBox (드롭다운/목록/선택 상자). First find the ComboBox, then provide its target_id and option text. Reads back the selection.' if n=='select_option' else ''), 'parameters':{'type':'object','properties':{k:({'type':v,'enum':sorted(app_names(getattr(self.desktop,'system',None)))} if n=='open_app' and k=='name' else {'type':v}) for k,v in p.items()},'additionalProperties':False,'required':[k for k in p if k not in ('target_id','window','replace')]}}} for n,p in PARAMS.items()]
    def classify(self, name, args, context, _legacy=False):
        context=dict(context or {})
        actual=self.targets.get(args.get('target_id') or context.get('target_id'))
        target=dict(context.get('target') or {})
        if name=='type_text' and actual is None and hasattr(self.desktop,'focused_target_info'):
            try: target.update(self.desktop.focused_target_info((context.get('window') or {}).get('hwnd')))
            except Exception: context['_unknown_focus']=True
        if actual is not None:
            target.update(name=getattr(actual,'label',''),is_password=bool(target.get('is_password') or getattr(actual,'is_password',False) or getattr(actual,'protected',False)))
        if self.target_source(args,context) in ('vision','region'): target['source']=self.target_source(args,context)
        context['target']=target
        if name=='press_keys' and args.get('keys','').lower()=='enter' and hasattr(self.desktop,'typed_value_matches'):
            try: context['_verified_enter']=self.desktop.typed_value_matches((context.get('window') or {}).get('hwnd'),actual)
            except Exception: context['_verified_enter']=False
        return (classify_risk if _legacy else classify)({'name':name,'args':args},context,self.policy)
    def high_risk(self,name,args,context): return self.classify(name,args,context,_legacy=True)=='high'
    def _focus_for_input(self,window,allow_unbound=False):
        if self._is_hud(window): raise ValueError()
        if self.cancel_event is not None and self.cancel_event.is_set(): raise RuntimeError()
        if hasattr(self.desktop,'list_windows'):
            current=next((w for w in self.desktop.list_windows() if w['hwnd']==window['hwnd']),None)
            if current is None or self._is_hud(current): raise ValueError()
        if hasattr(self.desktop,'focus_window'): self.desktop.focus_window(window)
        if hasattr(self.desktop,'ensure_input_ready'):
            try: _supported(self.desktop.ensure_input_ready,window['hwnd'],allow_unbound=allow_unbound)
            except DesktopError as exc:
                if exc.values.get('reason_code')!='foreground_mismatch' or not hasattr(self.desktop,'focus_window'): raise
                if self.cancel_event is not None and self.cancel_event.is_set(): raise RuntimeError()
                self.desktop.focus_window(window)
                _supported(self.desktop.ensure_input_ready,window['hwnd'],allow_unbound=allow_unbound)
        if self.cancel_event is not None and self.cancel_event.is_set(): raise RuntimeError()
    def begin_verification(self,emit=None):
        self.verify_emit=emit; self._observed={}; self._touched={}; self.verification_ms=[]; self._legacy_states={}; self._legacy_written={}; self._unverified_mutations=0
    def _verify_event(self,phase,changed,started,reason_code=None,exception_code=None):
        elapsed=max(0,int((time.monotonic()-started)*1000)); self.verification_ms.append(elapsed)
        labels=list(dict.fromkeys(self.mask_args('find',{'query':str(label)}, {})['query'][:100] for label in changed))
        reason=reason_code or getattr(self,'_verification_reason',None); self._verification_reason=None
        if reason and reason not in ('missing','name','role','rect','occluded','occluded_by_hud','dialog','foreground','foreground_mismatch','set_foreground_refused','focused_element_mismatch','scroll_failed','scroll_target_unverified','scroll_unavailable','scroll_not_visible','scroll_cancelled','focus_failed') and not reason.startswith('exception:'): reason='exception:'+reason
        if self.verify_emit: self.verify_emit({'phase':phase,'ok':not changed,'changed':labels,'ms':elapsed,**({'reason_code':reason} if reason else {}),**({'exception_code':exception_code} if exception_code else {}),**({'reason':'verification_unavailable'} if 'verification_unavailable' in changed else {})})
        return labels
    def _preparation_failed(self,exc,stage,started):
        reason=getattr(exc,'values',{}).get('reason_code') or stage+'_failed'
        dialog=isinstance(exc,DesktopError) and exc.code=='dialog'
        if dialog: reason='dialog'
        title=self.mask_args('find',{'query':getattr(exc,'values',{}).get('title','대화상자')},{})['query'] if dialog else ''
        self._verify_event('pre',[title or ('스크롤 실패' if stage=='scroll' else '전경 복원 실패')],started,reason_code=reason,exception_code='exception:'+type(exc).__name__)
        geometry={key:exc.values[key] for key in ('target_rect','document_rect') if isinstance(exc,DesktopError) and key in exc.values}
        return {'ok':False,'key':'server.error.dialog' if dialog else 'server.error.surface','say':('예상치 못한 대화상자가 있습니다: '+title+'. 직접 닫은 뒤 다시 요청하세요.') if dialog else '대상을 스크롤하지 못했습니다. 다시 찾아주세요.' if stage=='scroll' else '대상 창의 전경과 포커스를 복원하지 못했습니다. 다시 확인해주세요.','reason_code':reason,'exception_code':'exception:'+type(exc).__name__,'values':geometry,'verification_failed':True}
    def _poll_click_followup(self,hwnd,context):
        query=context.get('_expected_followup'); deadline=time.monotonic()+1
        if not query: return
        while True:
            if self.cancel_event is not None and self.cancel_event.is_set(): return
            if hasattr(self.desktop,'verification_snapshot'):
                state=_supported(self.desktop.verification_snapshot,hwnd,keys=set())
                if state.get('dialogs'): return
            if field_matches(query,self._search_snapshot(query,hwnd,context)) or time.monotonic()>=deadline: return
            if self.cancel_event is not None: self.cancel_event.wait(.1)
            else: time.sleep(.1)
    @staticmethod
    def _verification_diff(before,after,keys):
        changed=[]
        for field in ('dialogs',):
            if before.get(field)!=after.get(field): changed.append({'title':'창 제목','url':'주소','dialogs':'대화상자'}[field])
        for key in keys:
            old=before.get('controls',{}).get(key); new=after.get('controls',{}).get(key)
            if old and old.get('document') is False: continue
            if old and (not new or any(old.get(field)!=new.get(field) for field in ('name','role','value','toggle')) or max(abs(a-b) for a,b in zip(old['rect'],new['rect']))>=16): changed.append(old['name'])
        return changed
    def final_verification(self):
        if not hasattr(self,'_observed'): self.begin_verification()
        started=time.monotonic(); changed=[]
        if not hasattr(self.desktop,'verification_snapshot'):
            if self._unverified_mutations: changed.append('verification_unavailable')
            for hwnd in self._legacy_states:
                changed.extend(self._legacy_check(hwnd))
            return self._verify_event('final',changed,started)
        for hwnd,keys in self._touched.items():
            try: changed.extend(self._verification_diff(self._observed[hwnd],_supported(self.desktop.verification_snapshot,hwnd,keys=keys),keys))
            except Exception as exc: self._verification_reason=type(exc).__name__[:80]; changed.append('창 상태 확인 실패')
        return self._verify_event('final',changed,started)
    def run(self,name,args,context):
        try:
            if name not in ('open_app','list_windows') and (context.get('window') or {}).get('hwnd') is not None: self._check_bound(context['window']['hwnd'],context)
            # Pure capability validation precedes verification; never execute an
            # action just to discover whether the backend supports it.
            if name=='press_keys' and isinstance(args,dict) and isinstance(args.get('keys'),str):
                hud_platform.map_keys(args['keys'],getattr(self.desktop,'system',None))
            result=self._verified_run(name,args,context)
            if name=='find': result['search']=dict(getattr(self,'_find_diagnostics',{}))
            return result
        except PlatformUnavailable as exc:
            say=msg('server.error.platform',self.lang,say=exc.say)
            if exc.say not in say: say+=' '+exc.say
            return {'ok':False,'say':say,'key':'server.error.platform','data':None}
        except DesktopError as exc:
            return {'ok':False,'say':msg('server.error.'+exc.code,self.lang,**exc.values),'key':'server.error.'+exc.code,'reason_code':exc.values.get('reason_code'),'data':None}
        except ValueError:
            return {'ok':False,'say':msg('server.error.invalid',self.lang),'key':'server.error.invalid','data':None}
    def _verified_run(self,name,args,context):
        if not hasattr(self,'_observed'): self.begin_verification()
        if not hasattr(self.desktop,'verification_snapshot'): return self._legacy_run(name,args,context)
        if hasattr(self.desktop,'begin_verification_tool'): self.desktop.begin_verification_tool()
        mutating=name not in READ_TOOLS
        hwnd=(context.get('window') or {}).get('hwnd'); key=args.get('target_id') or context.get('target_id')
        started=time.monotonic(); before=None
        if mutating and hwnd:
            old=self.targets.get(key)
            try:
                needs_scroll=old is not None and key not in self.vision_targets and key not in self.region_targets and name in ('click','type_text','select_option') and getattr(old,'offscreen',False)
            except PlatformUnavailable: raise
            except Exception as exc: return self._preparation_failed(exc,'scroll',started)
            try:
                if name in ('click','type_text','press_keys','select_option'): self._focus_for_input(context['window'],allow_unbound=needs_scroll or name in ('click','select_option') or name=='press_keys' and args.get('keys','').lower() in ('ctrl+l','escape'))
            except PlatformUnavailable: raise
            except Exception as exc: return self._preparation_failed(exc,'focus',started)
            try:
                if needs_scroll:
                    if not hasattr(self.desktop,'scroll_target'): raise DesktopError('stale_target')
                    fresh=self.desktop.scroll_target(hwnd,old)
                    if fresh.key!=old.key or fresh.label!=old.label or fresh.role!=old.role or getattr(fresh,'offscreen',False): raise DesktopError('stale_target')
                    self.targets[key]=fresh
                    prior=self._observed.get(hwnd,{}).get('controls',{}).get(key)
                    if prior is not None: prior['rect']=fresh.rect
            except PlatformUnavailable: raise
            except Exception as exc: return self._preparation_failed(exc,'scroll',started)
            try:
                self.desktop.verification_hud_titles=self.hud_titles
                before=_supported(self.desktop.verification_snapshot,hwnd,keys=self._touched.get(hwnd,set())|({key} if key else set()))
                changed=self._verification_diff(self._observed.get(hwnd,before),before,self._touched.get(hwnd,set())|({key} if key else set()))
                if key and key in self.targets:
                    expected=self.targets[key]; actual=before['controls'].get(key)
                    reason=before.get('reasons',{}).get(key)
                    if key in self.vision_targets or key in self.region_targets:
                        reason=self.desktop.verification_point(hwnd,expected.rect) if hasattr(self.desktop,'verification_point') else 'missing'
                    elif not reason:
                        if not actual: reason='missing'
                        elif actual['name']!=expected.label: reason='name'
                        elif actual['role']!=expected.role: reason='role'
                        elif max(abs(a-b) for a,b in zip(actual['rect'],expected.rect))>=16: reason='rect'
                    if not reason and name=='click' and hasattr(self.desktop,'verification_point'): reason=self.desktop.verification_point(hwnd,expected.rect)
                    if reason: changed.append(expected.label); self._verification_reason=reason
                if not before.get('foreground'): changed.append('전경 창'); self._verification_reason='foreground'
                if before.get('dialogs'): changed.extend(before['dialogs']); self._verification_reason='dialog'
            except PlatformUnavailable: raise
            except Exception as exc:
                self._verification_reason=getattr(exc,'values',{}).get('reason_code') or 'exception:'+type(exc).__name__[:80]; changed=['창 상태 확인 실패']
                if isinstance(exc,DesktopError) and exc.code=='dialog': before={'dialogs':[exc.values.get('title','대화상자')]}; self._verification_reason='dialog'
            failure_reason=getattr(self,'_verification_reason',None)
            if self._verify_event('pre',changed,started,reason_code=failure_reason):
                dialog_text=self.mask_args('find',{'query':' / '.join((before or {}).get('dialogs',[]))},{})['query']
                return {'ok':False,'say':('예상치 못한 대화상자가 있습니다: '+dialog_text+'. 직접 닫은 뒤 다시 요청하세요.') if dialog_text else '마지막 확인 이후 변경되었습니다. 대상을 다시 찾아 확인하세요.','key':'server.error.dialog' if dialog_text else 'server.error.verification_changed','values':{'title':dialog_text} if dialog_text else {},'changed':changed,'verification_failed':True,'reason_code':failure_reason}
        elif mutating: self._verify_event('pre',[],started)
        self.desktop.verify_emit=lambda event:self.verify_emit(dict(event)) if self.verify_emit else None
        result=self._run(name,args,context)
        if not result.get('ok'): return result
        hwnd=(context.get('window') or {}).get('hwnd'); key=args.get('target_id') or context.get('target_id')
        if hwnd:
            started=time.monotonic()
            try:
                if mutating and name=='click': self._poll_click_followup(hwnd,context)
                after=_supported(self.desktop.verification_snapshot,hwnd,keys=(self._touched.get(hwnd,set())|({key} if key else set())) if mutating else None)
                changed=self._verification_diff(self._observed.get(hwnd,after),after,self._touched.get(hwnd,set())-({key} if mutating and key else set()))
                if mutating:
                    changed=self._verification_diff(self._observed.get(hwnd,after),after,self._touched.get(hwnd,set())-({key} if key else set()))
                    # Navigation/title changes are expected results; modal appearance is still reported.
                    changed=[label for label in changed if label not in ('창 제목','주소')]
                    if after.get('dialogs'): changed.extend(after['dialogs']); self._verification_reason='dialog'
                    old_control=(before or {}).get('controls',{}).get(key,{})
                    new_control=after['controls'].get(key,{})
                    if name=='click' and old_control.get('toggle') is not None and new_control.get('toggle')==old_control['toggle']: changed.append(old_control['name'])
                    if key in after['controls']: self._touched.setdefault(hwnd,set()).add(key)
                if not mutating or not changed: self._observed[hwnd]=after
            except PlatformUnavailable: raise
            except Exception as exc: self._verification_reason=type(exc).__name__[:80]; changed=['작업 후 상태 확인 실패']
            self._verify_event('post' if mutating else 'checkpoint',changed,started)
            if changed and mutating:
                dialog_text=self.mask_args('find',{'query':' / '.join(after.get('dialogs',[]))},{})['query'] if 'after' in locals() else ''
                if dialog_text and name=='click':
                    self._observed[hwnd]=after
                    return dict(result,ok=True,say='클릭했습니다. 대화상자가 나타났습니다: '+dialog_text+'. 직접 닫은 뒤 다시 요청하세요.',reason_code='dialog_appeared',dialog_appeared=True,values={'title':dialog_text},changed=changed)
                return dict(result,ok=False,say=('예상치 못한 대화상자가 있습니다: '+dialog_text+'. 직접 닫은 뒤 다시 요청하세요.') if dialog_text else '작업 중 상태가 변경되었습니다. 대상을 다시 확인하세요.',key='server.error.dialog' if dialog_text else 'server.error.verification_changed',values={'title':dialog_text} if dialog_text else {},reason_code='dialog' if dialog_text else 'state_changed',verification_failed=True,changed=changed)
        return result
    def _legacy_check(self,hwnd):
        changed=[]
        try:
            if hasattr(self.desktop,'document_state'):
                state=self.desktop.document_state(hwnd)
                if hwnd in self._legacy_states and state!=self._legacy_states[hwnd]: changed.append('창 또는 입력 내용')
            for key in self._legacy_written.get(hwnd,set()):
                target=self.targets.get(key)
                if hasattr(self.desktop,'typed_value_matches') and not self.desktop.typed_value_matches(hwnd,target): changed.append(getattr(target,'label','입력 필드'))
        except PlatformUnavailable: raise
        except Exception as exc: self._verification_reason=type(exc).__name__[:80]; changed.append('창 또는 대화상자')
        return changed
    def _legacy_run(self,name,args,context):
        mutating=name not in READ_TOOLS; hwnd=(context.get('window') or {}).get('hwnd'); started=time.monotonic()
        capable=hasattr(self.desktop,'document_state') or hasattr(self.desktop,'typed_value_matches')
        changed=self._legacy_check(hwnd) if capable and hwnd else []
        if not capable: changed=['verification_unavailable']
        if changed:
            self._verify_event('pre' if mutating else 'checkpoint',changed,started)
            if mutating and (capable or self._unverified_mutations): return {'ok':False,'say':'상태 검증이 불가능하거나 마지막 확인 이후 변경되었습니다. 대상을 다시 확인하세요.','key':'server.error.verification_changed' if capable else 'server.error.verification_unavailable','verification_failed':True,'changed':changed}
        elif mutating: self._verify_event('pre',[],started)
        result=self._run(name,args,context)
        if not result.get('ok'): return result
        hwnd=(context.get('window') or {}).get('hwnd'); started=time.monotonic(); changed=[]
        if mutating and not capable: self._unverified_mutations+=1; changed=['verification_unavailable']
        if capable and hwnd:
            try:
                if name=='click': self._poll_click_followup(hwnd,context)
                if name=='type_text':
                    key=args.get('target_id') or context.get('target_id'); self._legacy_written.setdefault(hwnd,set()).add(key)
                    if hasattr(self.desktop,'typed_value_matches') and not self.desktop.typed_value_matches(hwnd,self.targets.get(key)): changed.append('입력 필드')
                if hasattr(self.desktop,'document_state'):
                    import copy
                    self._legacy_states[hwnd]=copy.deepcopy(self.desktop.document_state(hwnd))
                else: self._legacy_states[hwnd]=None
            except PlatformUnavailable: raise
            except Exception as exc: self._verification_reason=type(exc).__name__[:80]; changed.append('창 또는 대화상자')
        self._verify_event('post' if mutating else 'checkpoint',changed,started)
        if changed and capable and mutating: return dict(result,ok=False,verification_failed=True,say='작업 후 상태가 변경되었습니다. 대상을 다시 확인하세요.')
        return result
    def _run(self, name, args, context):
        try:
            if context.get('ambiguous') and name in ('click','type_text','select_option'): raise DesktopError('ambiguous')
            if name not in PARAMS or not isinstance(args,dict) or set(args)-set(PARAMS[name]): raise ValueError()
            if any(not isinstance(v,str) and not (name=='wait_for' and k=='timeout_s' and type(v) in (int,float)) for k,v in args.items()): raise ValueError()
            if not self.policy_allows(name,args,context):
                return {'ok':False,'say':msg('server.agent.policy',self.lang),'key':'server.agent.policy','data':None}
            if name=='type_text': context['_input_unverified']=True
            self.prepare_action(name,args,context)
            if name in ('click','type_text','highlight','move_pointer','select_option'): self._validate_id(args,context)
            d=self.desktop; d.cancel_event=self.cancel_event; data=None; say=msg('server.tool.done',self.lang,label=msg('server.tool.'+name,self.lang))
            if name=='list_windows':
                observed=d.list_windows()
                data=[w for w in observed if not self._is_hud(w)]
                if self.policy: data=[w for w in data if canonical_app(w.get('app','')) in {canonical_app(x) for x in self.policy.allowed_apps}]
                if not data:
                    excluded=len(observed)
                    key='server.windows.filtered_empty' if excluded else 'server.windows.no_controllable'
                    context['last_action']=msg('server.tool.list_windows',self.lang)
                    return {'ok':True,'say':msg(key,self.lang,count=excluded),'data':[],'key':key,'values':{'count':excluded}}
                say=msg('server.windows.list',self.lang,windows=' · '.join(w['title'] for w in data[:15]))
            elif name=='open_app':
                args['name']=canonical_app(args['name'])
                if args['name'] not in app_names(getattr(self.desktop,'system',None)): raise PlatformUnavailable('app')
                context['window']=data=d.open_app(args['name']); context['target']=None; context['target_id']=None; self.targets.clear()
            elif name=='focus_window':
                selected=self._resolve_window(args['query'],context)
                d.focus_window(selected)
                if (context.get('window') or {}).get('hwnd')!=selected['hwnd']: context['target']=None; context['target_id']=None; self.targets.clear()
                context['window']=data=selected
            elif name=='navigate':
                url,host,_=navigation_url(args['url'])
                window=self._resolve_window(args['window'],context) if args.get('window') else context.get('window')
                if window and (self._is_hud(window) or canonical_app(window.get('app','')) not in ('edge','chrome')): raise ValueError()
                data=d.navigate(url,window)
                if not isinstance(data,dict) or data.get('verified') is not True or not data.get('window'): raise DesktopError('input_unverified')
                context['window']=data['window']; context['target']=None; context['target_id']=None; self.targets.clear(); context['_site_host']=host
                context.setdefault('_visited_sites',[]).append([data['window']['hwnd'],host])
                context.pop('_typed_target',None); context.pop('_paste_target',None)
            else:
                window=context.get('window')
                if args.get('window'):
                    selected=self._resolve_window(args['window'],context)
                    if (context.get('window') or {}).get('hwnd')!=selected['hwnd']: self.targets.clear(); context['target']=None; context['target_id']=None
                    window=context['window']=selected
                if not window: raise ValueError()
                if self._is_hud(window): raise ValueError()
                hwnd=window['hwnd']
                if name=='select_option':
                    target=self.targets.get(args.get('target_id') or context.get('target_id'))
                    if target is None or target.role!='ComboBox': raise ValueError()
                    data=d.select_option(hwnd,target,args['option'])
                    if not isinstance(data,dict) or _window_text(data.get('selected',''))!=_window_text(args['option']): raise DesktopError('input_unverified')
                    return {'ok':True,'say':say,'data':data}
                if name in ('click','type_text','press_keys'): self._focus_for_input(window,allow_unbound=name=='click' or name=='press_keys' and args['keys'].lower() in ('ctrl+l','escape'))
                if name=='look':
                    if self.vision is None or not self._vision_configured(): raise RuntimeError()
                    self._ensure_vision()
                    # A description covers the whole window unless the user selected a region.
                    look_context=dict(context,target_id=None,target=None)
                    self._hide_overlay(); roi=self._roi(look_context); cache=self.warm(look_context); model=self._vision_model(self.cancel_event)
                    if cache is not None and hasattr(self.vision,'_ask'):
                        maximum=768 if self.depth=='fast' else 1024
                        frame=self._frame(cache,hwnd,roi,maximum,model.model)
                        data=self.vision._ask(hwnd,args['question'],model,cancel=self.cancel_event,frame_cache=FrozenFrame(hwnd,roi,frame),roi=roi,maximum=maximum)[0]
                    else: data=_supported(self.vision.describe,hwnd,args['question'],model,roi=roi,cancel=self.cancel_event)
                    say=data if isinstance(data,str) else msg('server.agent.done',self.lang) 
                elif name in ('find','wait_for'):
                    if name=='wait_for':
                        timeout=float(args.get('timeout_s',10))
                        if not 0<=timeout<=10: raise ValueError()
                        deadline=time.monotonic()+timeout
                        while True:
                            if self.cancel_event is not None and self.cancel_event.is_set(): raise RuntimeError()
                            region=self._region(context)
                            observed=[t for t in self._search_snapshot(args['query'],hwnd,context) if not region or _inside(t.rect,region['rect'])]
                            found=field_matches(args['query'],observed,getattr(d,'target_aliases',None))[:5]
                            if found or time.monotonic()>=deadline: break
                            if not context.get('_ordered_wait') and observed and not any(t.role=='ProgressBar' or _window_text(t.label).strip(' .…') in ('loading','로딩 중','불러오는 중') for t in observed): break
                            pause=min(.3,max(0,deadline-time.monotonic()))
                            if self.cancel_event is not None: self.cancel_event.wait(pause)
                            else: time.sleep(pause)
                        self.vision_targets={}
                    else:
                        found,vision_found=self._find_hybrid(args['query'],hwnd,context)
                        self.vision_targets.update(vision_found)
                    if found:
                        for expired,metadata in list(self.vision_targets.items()):
                            if self.clock()-metadata.get('observed_at',0)>=30:
                                self.vision_targets.pop(expired,None); self.targets.pop(expired,None); self._found_times.pop(expired,None)
                        for t in found: self.targets.pop(t.key,None); self.targets[t.key]=t
                        while len(self.targets)>64:
                            oldest=next(iter(self.targets)); self.targets.pop(oldest); self._uia_states.pop(oldest,None); self.vision_targets.pop(oldest,None); self._found_times.pop(oldest,None)
                        found_epoch=int(time.time()*1000)
                        self._found_times.update({t.key:self.vision_targets.get(t.key,{}).get('found_at_epoch_ms',found_epoch) for t in found})
                    if found and hasattr(d,'document_state'):
                        state=d.document_state(hwnd)
                        self._uia_states.update({t.key:(hwnd,state) for t in found if t.key not in self.vision_targets})
                    sections=d.sections_for(hwnd,found) if len(found)>1 and hasattr(d,'sections_for') else {}
                    data=[{'id':t.key,'name':t.label,'role':t.role,'rect':t.rect,'source':'vision' if t.key in self.vision_targets else 'uia','sections':list(dict.fromkeys([*getattr(t,'aliases',()),*sections.get(t.key,[])]))} for t in found]
                    for item in data:
                        if item['role']=='ComboBox': item['hint']='use select_option(target_id='+repr(item['id'])+', option=desired value)'
                    if found:
                        context.pop('_selection',None); context['ambiguous']=False
                        context['target_id']=found[0].key
                        context['target']={'name':found[0].label,'role':found[0].role,'source':'vision' if found[0].key in self.vision_targets else 'uia'}
                    if len(found)>1:
                        context['candidates']=data; context['ambiguous']=True
                        return {'ok':True,'say':'여러 대상이 있습니다: '+' / '.join(item['name']+' ('+', '.join(item['sections'])+')' for item in data)+'. 어느 쪽인지 알려주세요.','data':data,'ambiguous':True}
                    if found and self.overlay: self.overlay.show(found[0].rect,'도깨비 · '+found[0].label,'find')
                    if not found:
                        if name=='find' and getattr(self,'_find_diagnostics',{}).get('vision_reason')=='vision_box_implausible':
                            return {'ok':False,'say':msg('server.error.vision_box_implausible',self.lang),'key':'server.error.vision_box_implausible','reason_code':'vision_box_implausible','data':[],'verification_failed':True}
                        import difflib
                        observed=self._search_snapshot(args['query'],hwnd,context)
                        loading=any(t.role=='ProgressBar' or _window_text(t.label).strip(' .…') in ('loading','로딩 중','불러오는 중') for t in observed)
                        closest=sorted(observed,key=lambda t:difflib.SequenceMatcher(None,_window_text(args['query']),_window_text(t.label)).ratio(),reverse=True)[:3]
                        candidates=[t.label for t in closest]
                        return {'ok':False,'say':msg('server.error.not_found',self.lang)+' '+ ' · '.join(candidates),'key':'server.error.not_found','data':[],'candidates':candidates,'loading':loading,'search':dict(getattr(self,'_find_diagnostics',{})) if name=='find' else {},'next_action':'wait_for(query='+repr(args['query'])+', timeout_s=10) if loading; otherwise find one of the candidate names'}
                elif name=='press_keys':
                    if context.get('_input_unverified') and args['keys'].lower().replace(' ','') in ('enter','tab','ctrl+v'): raise DesktopError('input_unverified')
                    hud_platform.map_keys(args['keys'],getattr(d,'system',None))
                    expected=self.targets.get(context.get('target_id'))
                    keys=args['keys'].lower().replace(' ','')
                    selecting=selection_key(keys)
                    if selecting:
                        empty=None
                        if hasattr(d,'input_is_empty'):
                            try: empty=_supported(d.input_is_empty,hwnd,target=expected)
                            except Exception: pass  # Unknown contents require overwrite approval.
                        context['_selection']={'hwnd':hwnd,'target_id':context.get('target_id'),'empty':empty is True}
                    if 'target' in inspect.signature(d.press_keys).parameters: d.press_keys(hwnd,args['keys'],target=expected)
                    else: d.press_keys(hwnd,args['keys'])
                    if keys=='ctrl+v':
                        context['_paste_target']=[hwnd,context.get('target_id')]
                        context['_agent_input_windows']=list(dict.fromkeys([*context.get('_agent_input_windows',[]),hwnd]))
                    if args['keys'].lower().replace(' ','') in ('ctrl+l','win+r'):
                        context['_address_focused']=True; context['target']=None; context['target_id']=None
                    if args['keys'].lower()=='ctrl+l': context['_input_unverified']=False
                else:
                    target=self.targets.get(args.get('target_id') or context.get('target_id'))
                    if args.get('target_id') and target is None: raise ValueError()
                    if name=='type_text':
                        context['_input_unverified']=True
                        if getattr(target,'is_password',False) or getattr(target,'protected',False): raise ValueError()
                        if target is not None and target.key in self.region_targets:
                            if self.overlay: self._hide_overlay()
                            if self.region_targets[target.key]['coordinate']: d.click_region(hwnd,target); target=None
                            else: d.click(hwnd,target)
                        replace=args.get('replace','false').lower()=='true'
                        if replace:
                            if 'replace' not in inspect.signature(d.type_text).parameters: raise RuntimeError()
                            d.type_text(hwnd,args['text'],target,replace=True)
                        else: d.type_text(hwnd,args['text'],target)
                        context['_typed_this_turn']=True; context['_input_unverified']=False
                        context['_typed_target']=[hwnd,context.get('target_id')]
                        context['_agent_input_windows']=list(dict.fromkeys([*context.get('_agent_input_windows',[]),hwnd]))
                        context.pop('_selection',None)
                    else:
                        if target is None: raise ValueError()
                        if name=='highlight':
                            if self.overlay: self.overlay.show(target.rect,'도깨비 · '+target.label,'find')
                        elif name=='click':
                            if self.overlay: self.overlay.hide(); self.overlay.flush()
                            if target.key in self.region_targets and self.region_targets[target.key]['coordinate']:
                                d.click_region(hwnd,target); say=msg('server.tool.done',self.lang,label=msg('server.tool.click',self.lang))
                            elif target.key in self.vision_targets:
                                if not hasattr(d,'click_vision'): raise RuntimeError()
                                metadata=self.vision_targets[target.key]
                                visible=field_matches(metadata['query'],self._search_snapshot(metadata['query'],hwnd,context))
                                # Never silently redirect to a newly found control at
                                # another location: return its identity for a new action.
                                if visible:
                                    raise DesktopError('stale_target',reason_code='vision_uia_target_available')
                                if hasattr(d,'vision_point_check'): d.vision_point_check(hwnd,metadata['query'],target.rect)
                                self._ensure_vision()
                                metadata=dict(self.vision_targets[target.key],_vision=self.vision,_model=self._vision_model(),_cancel=self.cancel_event)
                                d.click_vision(hwnd,metadata); say=msg('server.vision.clicked',self.lang)
                            else:
                                data={'observation':d.click(hwnd,target)}
                                say=msg('server.tool.done',self.lang,label=msg('server.tool.click',self.lang))
                            context['target_id']=target.key
                            context['target']={'name':target.label,'role':target.role,'source':self.target_source({'target_id':target.key},context)}
                            if self.verify_click and self.vision is not None and self._vision_configured():
                                try:
                                    self._hide_overlay()
                                    verified,reason=_supported(self.vision.verify,hwnd,target.label+' 클릭 결과',self._vision_model(self.cancel_event),roi=self._roi(context),cancel=self.cancel_event)
                                    data={'verified':verified,'reason':reason}
                                    say+=' '+reason
                                except CloudVisionDenied: say+=' '+msg('server.error.cloud_vision',self.lang)
                                except Exception: say+=' '+msg('server.error.verify',self.lang)
                        else:
                            data={'observation':d.move_pointer(hwnd,target)}
                            say=msg('server.tool.done',self.lang,label=msg('server.tool.move_pointer',self.lang))
            if name in ('find','click','focus_window','open_app') or (name=='press_keys' and args.get('keys','').lower().replace(' ','') in ('escape','ctrl+l','win+r')):
                context.pop('_selection',None)
            if name in ('focus_window','open_app','click') or (name=='press_keys' and args.get('keys','').lower().replace(' ','') in ('escape','ctrl+l','win+r','tab')):
                context.pop('_typed_target',None)
            if name in ('focus_window','find'):
                context['_input_unverified']=False
                context['_address_focused']=False
                if hasattr(d,'reset_input_guard'): d.reset_input_guard()
            context['last_action']=msg('server.tool.'+name,self.lang)
            if name in ('open_app','focus_window'):
                try: self.warm(context)
                except Exception: pass
            return {'ok':True,'say':say,'data':data}
        except Exception as exc:
            if isinstance(exc,PlatformUnavailable):
                say=msg('server.error.platform',self.lang,say=exc.say)
                if exc.say not in say: say+=' '+exc.say
                return {'ok':False,'say':say,'key':'server.error.platform','data':None}
            if isinstance(exc,CloudVisionDenied): key='server.error.cloud_vision'
            elif isinstance(exc,DesktopError): key='server.error.'+(exc.code if exc.code in ERRORS else 'launch')
            elif isinstance(exc,(ValueError,KeyError,TypeError)): key='server.error.invalid'
            elif isinstance(exc,PermissionError): key='server.error.permission'
            elif isinstance(exc,OSError): key='server.error.os'
            elif isinstance(exc,RuntimeError): key='server.error.surface'
            else: key='server.error.unexpected'
            result={'ok':False,'say':msg(key,self.lang,**getattr(exc,'values',{})),'key':key,'data':None}
            result['reason_code']=getattr(exc,'values',{}).get('reason_code') or ('foreground_mismatch' if isinstance(exc,DesktopError) and exc.code=='foreground' else 'focused_element_mismatch' if isinstance(exc,DesktopError) and exc.code=='focus_target' else 'surface_verification_failed' if isinstance(exc,RuntimeError) else type(exc).__name__)
            if isinstance(exc,DesktopError) and exc.code in ('window_query','window_query_mismatch'): result.update(self._window_error_data(exc)); result['say']+=' '+exc.values.get('candidates','')
            if isinstance(exc,DesktopError): result.update({k:exc.values[k] for k in ('age_ms','attempt_epoch_ms') if k in exc.values})
            if isinstance(exc,DesktopError) and exc.code=='focus_target':
                result['say']+=' '+msg('server.error.find_first',self.lang)
                result['next_action']='먼저 find(query="입력칸 또는 버튼 이름")로 대상을 찾고 click(target_id="반환된 id") 후 다시 입력하세요.'
            if isinstance(exc,DesktopError) and exc.code=='partial_input':
                context['_input_unverified']=True; context.pop('_typed_target',None)
                result.update(partially_typed=True,readback=exc.values['readback'],next_action='Request overwrite approval, then type_text(target_id=current target, text=desired complete value, replace="true"). Do not continue or count this field as complete.')
            return result
