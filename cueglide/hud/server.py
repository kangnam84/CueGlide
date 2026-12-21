"""Token-protected loopback HUD server."""
import json
import os
import inspect
import tempfile
import unicodedata
import html
import re
import math
import mimetypes
import queue
import secrets
import threading
import time
import ctypes
import socket
from collections import deque
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png'}

GUIDE_LANGS = ('ko', 'en', 'ja', 'zh')


def bounded_tool_args(value):
    """Bound already-masked Agent arguments without changing their source object."""
    if isinstance(value, str):
        return value[:120]
    if isinstance(value, dict):
        return {key[:120] if isinstance(key, str) else key: bounded_tool_args(item)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [bounded_tool_args(item) for item in value]
    return value


def render_guide(markdown, lang, token):
    """Small escaped Markdown subset; no raw HTML, images, scripts or unsafe URLs."""
    def inline(text):
        escaped = html.escape(text, quote=True)
        def replace(match):
            if match.group(1) is not None:
                return '<code>' + match.group(1) + '</code>'
            label, target = match.group(2), html.unescape(match.group(3))
            if target in [language + '.md' for language in GUIDE_LANGS]:
                target = '/docs/guide/' + target[:-3] + '?t=' + token
            else:
                try:
                    parts = urlsplit(target)
                    if (parts.scheme not in ('http', 'https') or not parts.hostname
                            or parts.username or parts.password or any(ord(ch) < 33 for ch in target)):
                        return label
                except ValueError:
                    return label
            return '<a rel="noreferrer noopener" href="' + html.escape(target, quote=True) + '">' + label + '</a>'
        return re.sub(r'`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)', replace, escaped)

    lines = markdown.splitlines()
    output = []
    index = 0
    def cells(line):
        return line.strip().strip('|').split('|')
    while index < len(lines):
        line = lines[index]
        if line.startswith('```'):
            index += 1
            code = []
            while index < len(lines) and not lines[index].startswith('```'):
                code.append(lines[index])
                index += 1
            output.append('<pre><code>' + html.escape('\n'.join(code)) + '</code></pre>')
        elif re.match(r'^#{1,6} ', line):
            level = len(line) - len(line.lstrip('#'))
            output.append(f'<h{level}>' + inline(line[level + 1:]) + f'</h{level}>')
        elif ('|' in line and index + 1 < len(lines)
              and all(re.fullmatch(r'\s*:?-{3,}:?\s*', cell) for cell in cells(lines[index + 1]))):
            output.append('<table><thead><tr>' + ''.join('<th>' + inline(c.strip()) + '</th>' for c in cells(line)) + '</tr></thead><tbody>')
            index += 2
            while index < len(lines) and '|' in lines[index] and lines[index].strip():
                output.append('<tr>' + ''.join('<td>' + inline(c.strip()) + '</td>' for c in cells(lines[index])) + '</tr>')
                index += 1
            output.append('</tbody></table>')
            continue
        elif re.match(r'^\s*(?:[-*] |\d+\. )', line):
            ordered = bool(re.match(r'^\s*\d+\. ', line))
            tag = 'ol' if ordered else 'ul'
            pattern = r'^\s*\d+\. (.*)' if ordered else r'^\s*[-*] (.*)'
            output.append('<' + tag + '>')
            while index < len(lines):
                match = re.match(pattern, lines[index])
                if not match:
                    break
                output.append('<li>' + inline(match.group(1)) + '</li>')
                index += 1
            output.append('</' + tag + '>')
            continue
        elif line.strip():
            output.append('<p>' + inline(line) + '</p>')
        index += 1
    return ('<!doctype html><html lang="' + lang + '"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; style-src &#39;self&#39; &#39;unsafe-inline&#39;; base-uri &#39;none&#39;; form-action &#39;none&#39;">'
            '<title>DOKKAEBI Guide</title><link rel="stylesheet" href="/static/hud.css"><style>'
            'body.guide-page{display:block;height:auto;min-height:100vh;overflow:auto;margin:0;padding:40px 24px;background:var(--hud-bg);color:var(--hud-text);font:16px/1.8 var(--hud-sans)}'
            '.guide-page main.guide-document{display:block;position:relative;max-width:960px;margin:0 auto;padding:32px;overflow:visible;background:var(--hud-glass);border:1px solid var(--hud-line);box-shadow:0 0 35px color-mix(in srgb,var(--hud-blue) 12%,transparent)}'
            '.guide-document:before,.guide-document:after{content:"";position:absolute;width:28px;height:28px;pointer-events:none;border-color:var(--hud-cyan);filter:drop-shadow(0 0 5px var(--hud-blue))}'
            '.guide-document:before{top:-1px;left:-1px;border-top:2px solid var(--hud-cyan);border-left:2px solid var(--hud-cyan)}'
            '.guide-document:after{bottom:-1px;right:-1px;border-bottom:2px solid var(--hud-cyan);border-right:2px solid var(--hud-cyan)}'
            '.guide-page .guide-eyebrow{font:12px var(--hud-mono);letter-spacing:.22em;color:var(--hud-cyan);text-transform:uppercase}'
            '.guide-page h1,.guide-page h2,.guide-page h3{display:block;color:var(--hud-cyan);margin:28px 0 14px;text-shadow:0 0 18px color-mix(in srgb,var(--hud-blue) 35%,transparent)}'
            '.guide-page p{font-size:16px;line-height:1.8;white-space:normal}.guide-page a{color:var(--hud-cyan)}'
            '.guide-page a:focus-visible{outline:2px solid var(--hud-amber);outline-offset:3px}'
            '.guide-page pre,.guide-page code{font-family:var(--hud-mono);background:var(--hud-bg-2);border-radius:3px}.guide-page pre{padding:18px;overflow:auto;border-left:2px solid var(--hud-blue)}'
            '.guide-page table{border-collapse:collapse;width:100%;display:block;overflow:auto}.guide-page td,.guide-page th{padding:9px 15px;border:1px solid var(--hud-line)}'
            '.guide-page th{background:var(--hud-bg-2);color:var(--hud-muted);font-family:var(--hud-mono)}'
            '@media(max-width:600px){body.guide-page{padding:16px 12px}.guide-page main.guide-document{padding:20px}}'
            '</style><body class="guide-page"><main class="guide-document"><div class="guide-eyebrow">DOKKAEBI / FIELD GUIDE</div>'
            + '\n'.join(output) + '</main></body></html>').encode('utf-8')


class SystemMetrics:
    """Windows counters; unavailable measurements remain null."""
    def __init__(self):
        self.previous = None

    def sample(self):
        result = dict(cpu=None, ram_used_gb=None, ram_total_gb=None)
        try:
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            idle, system, user = (ctypes.c_ulonglong() for _ in range(3))
            if kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(system), ctypes.byref(user)):
                current = (idle.value, system.value + user.value)
                if self.previous is not None:
                    elapsed = current[1] - self.previous[1]
                    if elapsed > 0:
                        result['cpu'] = round(max(0., min(100., 100. * (1 - (current[0] - self.previous[0]) / elapsed))), 2)
                self.previous = current
            class MemoryStatus(ctypes.Structure):
                _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in ('total', 'available', 'page_total', 'page_available', 'virtual_total', 'virtual_available', 'extended')]
            memory = MemoryStatus()
            memory.length = ctypes.sizeof(memory)
            if kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
                result['ram_total_gb'] = round(memory.total / 1024 ** 3, 3)
                result['ram_used_gb'] = round((memory.total - memory.available) / 1024 ** 3, 3)
        except (AttributeError, OSError):
            pass
        return result


class HUDServer(ThreadingHTTPServer):
    daemon_threads = True
    # HTTPServer enables SO_REUSEADDR by default. Windows gives that option
    # sharing semantics; our loopback listener must own its allocated port.
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, port=0, agent=None, static_dir=None, policy=None, audit=None, settings_path=None,
                 secrets_store=None, window_manager=None, foreground_tracker_factory=None):
        owns_agent = agent is None
        self.foreground_tracker = None
        self.foreground_tracker_error = None
        from .policy import load_policy
        from .audit import Audit
        self.policy = policy if policy is not None else load_policy()
        self.audit = (audit if audit is not None else Audit(retention_days=getattr(self.policy, 'audit_retention_days', 365))) if self.policy.audit else None
        self.settings_path = Path(settings_path) if settings_path else Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Dokkaebi/settings.json'
        from .secrets_store import SecretsStore
        self.secrets_store = secrets_store if secrets_store is not None else SecretsStore(self.settings_path.parent / 'credentials')
        self.window_manager = window_manager
        self.window_pids = set()
        self.window_process = None
        self.window_mode = 'full'
        from .accounts import AccountPool
        self.pool = AccountPool(self.settings_path.parent)
        if getattr(self.policy,'account_pool_strategy',None):
            self.pool.configure(strategy=self.policy.account_pool_strategy)
        self.selected_model = None
        self.selected_label = None
        self.token = secrets.token_urlsafe(32)
        self.static_dir = Path(static_dir or Path(__file__).parent / 'static').resolve()
        self.guide_dirs = (Path(__file__).resolve().parents[2] / 'docs/guide', Path(__file__).parent / 'guide')
        self.clients = set()
        self.lock = threading.RLock()
        self.busy = False
        self.turn_context = threading.local()
        self.stopping = threading.Event()
        self.overlay = None
        self.selector = None
        self.region_active = False
        self.region_cancelled = threading.Event()
        self.region_thumb = None
        self.region_thumb_until = 0
        self.region_timer = None
        self.region = None
        self.region_generation = 0
        super().__init__(('127.0.0.1', port), Handler)
        if agent is None:
            from .agent import Agent
            from .tools import Tools
            from . import platform
            try:
                self.overlay = platform.get_overlay()
            except Exception:
                self.overlay = None
            tools = Tools(desktop=platform.get_desktop(), overlay=self.overlay)
            tools.hud_url = self.url
            agent = Agent(self.emit, tools, model=configured_model(self.policy), policy=self.policy, audit=self.audit)
        self.agent = agent
        agent_tools = getattr(agent, 'tools', None)
        if agent_tools is not None:
            agent_tools.hud_url = self.url
        self._tools_closed = False
        self._sessions = None
        self.notifications = []
        if callable(getattr(agent, 'load_session', None)):
            self.init_sessions()
        try:
            self.apply_settings(self.settings(), mode=True)
        except (ValueError, OSError):
            self.agent.mode = 'ask'
        self.started_at = time.monotonic()
        self.metrics_source = SystemMetrics()
        self.metrics_history = deque(maxlen=60)
        self.latest_metrics = dict(cpu=None, ram_used_gb=None, ram_total_gb=None)
        self.metrics_thread = threading.Thread(target=self._metrics_loop, daemon=True)
        self.metrics_thread.start()
        self.model_ready = threading.Event()
        self.model_thread = threading.Thread(target=self._model_loop, daemon=True)
        self.model_thread.start()
        desktop = getattr(agent_tools, 'desktop', None)
        if os.name == 'nt' and desktop is not None and (owns_agent or foreground_tracker_factory is not None):
            try:
                if foreground_tracker_factory is None:
                    from .platform.foreground import get_foreground_tracker
                    foreground_tracker_factory = get_foreground_tracker
                tracker = foreground_tracker_factory(exclude_pids=lambda: set(self.window_pids) | {os.getpid()})
                self.foreground_tracker = tracker
                desktop.previous_foreground_hwnd = tracker.previous_foreground_hwnd
                tracker.start()
            except Exception as exc:
                self.foreground_tracker_error = type(exc).__name__
                if self.foreground_tracker is not None:
                    try: self.foreground_tracker.stop()
                    except Exception: pass
                self.foreground_tracker = None
                desktop.previous_foreground_hwnd = lambda: None

    def _model_loop(self):
        self._initialize_model()
        if not callable(getattr(self.agent, 'set_model', None)):
            return
        while not self.stopping.wait(30):
            try:
                self.model_list()  # registry has a policy-keyed 30-second cache.
            except Exception:
                pass

    def _endpoint_matches(self, spec):
        # Environment-only endpoints no longer participate in HUD selection.
        return False

    def _initialize_model(self):
        try:
            if not callable(getattr(self.agent, 'set_model', None)):
                return
            available = [m for m in self.model_list() if m['available']]
            available.sort(key=lambda m: m['id'] != 'qwen-l40s')
            chosen = next((m for m in available if self._endpoint_matches(m)), None)
            chosen = chosen or next(iter(available), None)
            if chosen is None:
                return
            while not self.stopping.is_set():
                with self.lock:
                    # A user's explicit selection always wins over startup discovery.
                    if self.selected_model is not None:
                        return
                    if not self.busy:
                        self.busy=True
                        ready=True
                    else:
                        ready=False
                if ready:
                    try:
                        self.set_model(chosen['id'])
                        self.selected_model = chosen['id']
                        self.selected_label = chosen['label']
                        self.bind_model()
                    finally:
                        with self.lock: self.busy=False
                    break
                self.stopping.wait(0.1)
        except Exception:
            self.emit('error', {'text': '초기 모델을 선택하지 못했습니다. 모델 설정을 확인해 주세요.'})
        finally:
            self.model_ready.set()

    def apply_settings(self, settings, mode=False):
        model=getattr(self.agent,'model',None)
        if model is not None and hasattr(model,'settings'):model.settings=dict(settings)
        tools=getattr(self.agent,'tools',None)
        if tools is not None:
            tools.settings=dict(settings)
            tools.secret_getter=self.secrets_store.get
            tools.pool=self.pool if getattr(self.policy,'account_pool_enabled',None) is not False else None
        if mode:
            self.agent.mode = settings['defaultMode']
        setter = getattr(self.agent, 'set_name', None)
        if callable(setter):
            setter(settings['assistantName'])
        if hasattr(self.agent, 'council_enabled'):
            self.agent.council_enabled = settings['council']
        if hasattr(self.agent,'model_summary_enabled'):
            self.agent.model_summary_enabled=settings['sessionModelSummary'] and getattr(self.policy,'session_model_summary',None) is not False
        set_max_steps = getattr(self.agent, 'set_max_steps', None)
        if callable(set_max_steps):
            set_max_steps(settings['maxSteps'])
        setter = getattr(self.agent, 'set_context_budget', None)
        if callable(setter):
            setter(self.context_budget(settings))

    def context_budget(self, settings):
        from .models import working_window
        model_id = self.selected_model or getattr(getattr(self.agent, 'model', None), 'id', None)
        value = working_window(model_id, settings['contextBudget'])
        cap = getattr(self.policy, 'context_budget', None)
        return min(value, cap) if type(cap) is int else value

    def set_model(self, model_id):
        setter=self.agent.set_model
        kwargs=dict(settings=self.settings(for_models=True), emit=self.emit, secret_getter=self.secrets_store.get,
                    session_id=self._sessions.active_id if self._sessions else None,
                    pool=self.pool if getattr(self.policy,'account_pool_enabled',None) is not False else None)
        parameters=inspect.signature(setter).parameters
        if not any(p.kind==p.VAR_KEYWORD for p in parameters.values()):
            kwargs={k:v for k,v in kwargs.items() if k in parameters}
        return setter(model_id,**kwargs)

    def bind_model(self):
        model = getattr(self.agent, 'model', None)
        if model is not None:
            model.emit = self.emit
            model.session_id = self._sessions.active_id if self._sessions else getattr(self.agent,'session_id',None)
        setter = getattr(self.agent, 'set_context_budget', None)
        if callable(setter): setter(self.context_budget(self.settings()))

    def init_sessions(self):
        if self._sessions is None:
            from .sessions import SessionStore
            self._sessions = SessionStore(self.settings_path.parent / 'sessions',
                retention_days=getattr(self.policy, 'sessions_retention_days', 365),
                mask=lambda text: getattr(self.agent, '_redact', lambda value: value)(text))
            callback = getattr(self.agent, 'on_handoff', None)
            if callable(callback): callback(self.handoff_session)
            loader = getattr(self.agent, 'load_session', None)
            if callable(loader): loader(self._sessions.get(self._sessions.active_id))
            self.bind_model()
            if self._sessions.get(self._sessions.active_id)['execution'] == 'interrupted':
                self.notify_session('interrupted', {})
        return self._sessions

    def save_session(self):
        snapshot = getattr(self.agent, 'session_snapshot', None)
        if self._sessions is not None and callable(snapshot):
            data = snapshot()
            ident = data.get('session_id') or self._sessions.active_id
            self._sessions.update(ident, history=data.get('history', []), handoff=data.get('handoff', ''),
                                  execution_state=getattr(self.agent,'execution_state','idle'))

    def emit_session(self, change, ident):
        store = self.init_sessions()
        row = store.summary(ident)
        self.emit('session', {'active_id': store.active_id, 'change': change, 'session': row, 'parent_id': row['parent_id']})

    def handoff_session(self, payload):
        with self.lock:
            store = self.init_sessions()
            self.save_session()
            row = store.handoff(payload)
            self.clear_region_thumb()
            self.region = None
            self.emit_session('handoff', row['id'])
            model = getattr(self.agent, 'model', None)
            if model is not None: model.session_id = row['id']
            self.notify_session('handoff', {})
            return row

    def notify_session(self, kind, values):
        from .sessions import iso
        now = time.time()
        self.notifications.append({'id': secrets.token_hex(16), 'kind':kind, 'text_key':'session.'+kind,
                                   'values':values, 'created':iso(now), 'expires':iso(now+600)})
        self.notifications = self.notifications[-100:]

    def clear_region_thumb(self):
        with self.lock:
            self.region_thumb = None
            self.region_thumb_until = 0
            if self.region_timer:
                self.region_timer.cancel()
                self.region_timer = None

    def expire_region_thumb(self):
        with self.lock:
            if time.monotonic() >= self.region_thumb_until:
                self.clear_region_thumb()

    def clear_region(self):
        with self.lock:
            self.region_generation += 1
            self.region_cancelled.set()
            if self.selector:
                self.selector.cancel()
            self.region = None
            self.clear_region_thumb()
            clear = getattr(self.agent, 'clear_region', None)
            setter = getattr(self.agent, 'set_region', None)
            if callable(clear):
                clear()
            elif callable(setter):
                setter(None, None)
            if self.overlay:
                self.overlay.hide()
            self.emit('region', {'rect': None, 'reason': 'cleared'})

    def region_window(self, rect):
        from ctypes import wintypes as w
        from .tools import Desktop
        desktop = Desktop()
        api = desktop._api()
        api.user.WindowFromPoint.argtypes = [w.POINT]
        api.user.WindowFromPoint.restype = w.HWND
        api.user.GetAncestor.argtypes = [w.HWND, w.UINT]
        api.user.GetAncestor.restype = w.HWND
        point = w.POINT((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        hwnd = api.user.GetAncestor(api.user.WindowFromPoint(point), 2)
        window = next((item for item in desktop.list_windows() if item['hwnd'] == hwnd), None)
        if window and ('DOKKAEBI' in window['title'] or '도깨비 ·' in window['title']):
            return None
        return window

    def capture_region(self, rect):
        # Bypass the vision encoder cache: this thumbnail must expire completely.
        from .vision import _capture_raw, _png
        if self.overlay:
            self.overlay.hide()
            flush = getattr(self.overlay, 'flush', None)
            if callable(flush):
                flush()
        pixels, bounds = _capture_raw(roi=rect, method='bitblt')
        return _png(pixels, bounds[2] - bounds[0], bounds[3] - bounds[1], maximum=240)

    def select_region(self, timeout):
        with self.lock:
            if self.region_active or self.busy:
                return {'ok': False, 'rect': None, 'reason': 'busy', 'window': None}
            self.region_active = True
            generation = self.region_generation
            self.region_cancelled.clear()
            self.clear_region_thumb()
        result = {'ok': False, 'rect': None, 'reason': 'error', 'window': None}
        try:
            if self.selector is None:
                from .region import RegionSelector
                self.selector = RegionSelector(overlay=self.overlay)
            self.emit('status', {'status': 'selecting'})
            rect = self.selector.select(timeout=timeout)
            if self.region_cancelled.is_set():
                rect = None
                reason = 'cancel'
            else:
                reason = self.selector.last_reason
            result['reason'] = reason if reason in ('selected', 'click', 'cancel', 'timeout', 'busy', 'error') else 'error'
            if rect is not None:
                rect = list(rect)
                window = self.region_window(rect)
                setter = getattr(self.agent, 'set_region', None)
                result.update(ok=True, rect=rect, window=window)
                try:
                    png = self.capture_region(rect)
                    with self.lock:
                        if not self.region_cancelled.is_set():
                            self.region_thumb = png
                            self.region_thumb_until = time.monotonic() + 60
                            self.region_timer = threading.Timer(60, self.expire_region_thumb)
                            self.region_timer.daemon = True
                            self.region_timer.start()
                except Exception:
                    pass  # Selection remains usable if preview capture fails.
                with self.lock:
                    if self.region_cancelled.is_set():
                        self.clear_region_thumb()
                        result = {'ok': False, 'rect': None, 'reason': 'cancel', 'window': None}
                    elif callable(setter):
                        setter(rect, window)
                    if result['ok']:
                        self.region = {'rect': rect, 'window': window}
        except Exception:
            result = {'ok': False, 'rect': None, 'reason': 'error', 'window': None}
        finally:
            with self.lock:
                self.region_active = False
                if generation == self.region_generation:
                    self.emit('region', result)
            self.emit('status', {'status': 'idle'})
        return result

    def settings(self, update=None, *, for_models=False):
        if for_models and update is not None: raise ValueError('read-only model settings')
        if update is not None and 'vision_model' in update:
            chosen=update['vision_model']
            if not isinstance(chosen,str) or not chosen:raise ValueError('invalid vision model')
            if chosen!='auto':
                from .models import supports_vision
                preview=self.settings(for_models=True)|update
                if not supports_vision(chosen,settings=preview,policy=self.policy):raise ValueError('invalid vision model')
        with self.lock:
            result = {'lang': 'ko', 'autoVoiceSend': True, 'assistantName': '도깨비',
                      'defaultMode': 'auto', 'council': False, 'voice': True, 'depth': 'balanced',
                      'subscriptions': {'claude': False, 'codex': False},
                      'tourDone': False, 'tourVersion': 0, 'maxSteps': None, 'contextBudget': 65536,
                      'endpoints': [], 'miniMode': 'full', 'miniBounds': {}, 'miniTopmost': True,
                      'sessionModelSummary': True,'vision_model':'auto'}
            def subscriptions(value):
                if (not isinstance(value, dict) or set(value) - {'claude', 'codex'}
                        or any(type(flag) is not bool for flag in value.values())):
                    raise ValueError()
                return value
            try:
                raw = json.loads(self.settings_path.read_text(encoding='utf-8-sig'))
            except FileNotFoundError:
                raw = {}
            if not isinstance(raw, dict) or set(raw) - set(result):
                raise ValueError('설정 파일에 정책 또는 알 수 없는 항목이 있습니다.')
            result.update(raw)
            if not isinstance(result['endpoints'],list): raise ValueError()
            normalized=[]
            for row in result['endpoints']:
                try: normalized.append(self.validate_endpoint(row,stored=True))
                except ValueError:
                    if not for_models: raise
                    normalized.append(row)  # MODELS isolates malformed user rows.
            result['endpoints']=normalized
            if update is not None and 'endpoints' in update:
                if not isinstance(update['endpoints'], list): raise ValueError()
                update = dict(update, endpoints=[self.validate_endpoint(row, stored=True) for row in update['endpoints']])
            result['subscriptions'] = dict(claude=False, codex=False) | subscriptions(result['subscriptions'])
            if update is not None:
                if set(update) - set(result):
                    raise ValueError()
                previous_subscriptions = result['subscriptions']
                result.update(update)
                if 'subscriptions' in update:
                    result['subscriptions'] = previous_subscriptions | subscriptions(update['subscriptions'])
            from .policy import validate_endpoints
            if not for_models: validate_endpoints(result['endpoints'])
            if result['lang'] not in ('ko', 'en', 'ja', 'zh') or type(result['autoVoiceSend']) is not bool:
                raise ValueError()
            if result['miniMode'] not in ('full', 'mini') or type(result['miniTopmost']) is not bool:
                raise ValueError()
            if type(result['sessionModelSummary']) is not bool: raise ValueError()
            if not isinstance(result['vision_model'],str) or not result['vision_model']:raise ValueError()
            if getattr(self.policy,'session_model_summary',None) is False: result['sessionModelSummary']=False
            bounds = result['miniBounds']
            if not isinstance(bounds, dict) or len(bounds) > 32: raise ValueError()
            for key, value in bounds.items():
                if (not isinstance(key,str) or len(key)>128 or not isinstance(value,dict)
                    or set(value) != {'x','y','w','h'} or any(type(v) is not int for v in value.values())
                    or not 100 <= value['w'] <= 16384 or not 100 <= value['h'] <= 16384): raise ValueError()
            if (type(result['tourDone']) is not bool or type(result['tourVersion']) is not int
                    or not 0 <= result['tourVersion'] <= 100):
                raise ValueError()
            if result['maxSteps'] == 'unlimited': result['maxSteps'] = None
            if result['maxSteps'] is not None and (type(result['maxSteps']) is not int or not 5 <= result['maxSteps'] <= 200):
                raise ValueError()
            if type(result['contextBudget']) is not int or result['contextBudget'] < 8192:
                raise ValueError()
            if update is not None and 'contextBudget' in update:
                from .models import context_window
                model_id = self.selected_model or getattr(getattr(self.agent, 'model', None), 'id', None)
                if result['contextBudget'] > context_window(model_id): raise ValueError()
            if not isinstance(result['assistantName'], str):
                raise ValueError()
            result['assistantName'] = ''.join(ch for ch in result['assistantName']
                                             if unicodedata.category(ch) not in ('Cc', 'Cf', 'Cs')).strip()
            if not 1 <= len(result['assistantName']) <= 16:
                raise ValueError()
            if (result['defaultMode'] not in ('ask', 'auto')
                    or result['depth'] not in ('fast', 'balanced', 'deep')
                    or type(result['council']) is not bool or type(result['voice']) is not bool):
                raise ValueError()
            if self.policy.force_ask or not self.policy.allow_auto:
                if update is not None and update.get('defaultMode') == 'auto':
                    raise PermissionError('관리자 정책에 따라 자동 모드를 사용할 수 없습니다.')
                result['defaultMode'] = 'ask'
            if not self.policy.voice:
                result['voice'] = False
            if update is not None:
                self.settings_path.parent.mkdir(parents=True, exist_ok=True)
                fd, name = tempfile.mkstemp(dir=self.settings_path.parent, suffix='.tmp')
                try:
                    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                        json.dump(result, stream)
                    os.replace(name, self.settings_path)
                finally:
                    Path(name).unlink(missing_ok=True)
                self.apply_settings(result, mode='defaultMode' in update)
            return result

    @staticmethod
    def validate_endpoint(data, stored=False):
        if not isinstance(data, dict): raise ValueError('bad_endpoint')
        from .models import normalize_endpoint
        data=normalize_endpoint(data)
        fields = {'id','name','kind','base_url','command','args','model','vision','enabled'}
        if isinstance(data.get('id'),str) and data['id'].startswith(('claude-','codex-','gemini-','gpt-')): raise ValueError('reserved_id')
        if set(data) - fields or (not stored and 'id' in data): raise ValueError('bad_endpoint')
        row = dict(name='', kind='openai', base_url=None, command=None, args=[], model=None, vision=False, enabled=True)
        row.update(data)
        if (not isinstance(row['name'],str) or not 1 <= len(row['name'].strip()) <= 120
                or any(ord(ch)<32 for ch in row['name'])): raise ValueError('bad_name')
        if row['kind'] not in ('openai','acp'): raise ValueError('bad_kind')
        if type(row['enabled']) is not bool or type(row['vision']) is not bool: raise ValueError('bad_endpoint')
        if row['model'] is not None and (not isinstance(row['model'],str) or len(row['model'])>200): raise ValueError('bad_model')
        if (not isinstance(row['args'],list) or len(row['args'])>64
                or any(not isinstance(v,str) or len(v)>2048 or '\x00' in v for v in row['args'])): raise ValueError('bad_command')
        if row['kind']=='openai':
            if not isinstance(row['base_url'],str): raise ValueError('bad_url')
            url = row['base_url']
            if len(url)>2048 or any(ch.isspace() or ord(ch)<32 for ch in url) or '\\' in url: raise ValueError('bad_url')
            try:
                parsed=urlsplit(url)
                if parsed.scheme not in ('http','https'): raise ValueError('bad_scheme')
                if not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment: raise ValueError('bad_url')
                parsed.port
            except ValueError as exc:
                raise ValueError('bad_scheme' if str(exc)=='bad_scheme' else 'bad_url') from None
            if row['command'] is not None or row['args']: raise ValueError('bad_command')
            row['base_url']=url.rstrip('/')
        else:
            if (not isinstance(row['command'],str) or not row['command'].strip() or len(row['command'])>2048
                or any(ord(ch)<32 for ch in row['command']) or row['base_url'] is not None): raise ValueError('bad_command')
        if stored and (not isinstance(row.get('id'),str) or not re.fullmatch('[a-zA-Z0-9_-]{1,128}',row['id'])): raise ValueError('bad_id')
        if row['model'] is None: row.pop('model')
        if row['kind']=='openai':
            row.pop('command',None); row.pop('args',None)
        else: row.pop('base_url',None)
        return row

    def endpoints(self):
        rows = []
        for source, entries in (('user',self.settings()['endpoints']), ('policy',getattr(self.policy,'endpoints',()) or ())):
            for entry in entries:
                row = dict(entry) if isinstance(entry,dict) else asdict(entry)
                safe = {key:row.get(key) for key in ('id','name','kind','base_url','command','model')}
                safe.update(args=list(row.get('args') or []), vision=bool(row.get('vision',False)), enabled=bool(row.get('enabled',True)),source=source,locked=source=='policy')
                try: safe['has_key']=bool(self.secrets_store.get(safe['id']))
                except OSError: safe['has_key']=False
                rows.append(safe)
        return rows

    def change_endpoint(self, endpoint_id, data=None, delete=False):
        with self.lock:
            entries=self.settings()['endpoints']
            existing=next((row for row in self.endpoints() if row['id']==endpoint_id),None) if endpoint_id else None
            if endpoint_id and existing is None: raise KeyError()
            if existing and existing['locked']: raise PermissionError()
            old_key = self.secrets_store.get(endpoint_id) if endpoint_id else ''
            if delete:
                self.settings({'endpoints':[row for row in entries if row['id']!=endpoint_id]})
                self.secrets_store.delete(endpoint_id)
                return None
            data=dict(data)
            if 'api_key' in data and not isinstance(data['api_key'],str): raise ValueError('bad_key')
            key=data.pop('api_key',None)
            if key is not None and (not isinstance(key,str) or len(key)>8192): raise ValueError('bad_key')
            original=next((row for row in entries if row['id']==endpoint_id),{})
            if 'id' in data:
                if isinstance(data['id'],str) and data['id'].startswith(('claude-','codex-','gemini-','gpt-')): raise ValueError('reserved_id')
                raise ValueError('bad_id')
            merged={k:v for k,v in original.items() if k!='id'} | data
            row=self.validate_endpoint(merged)
            row['id']=endpoint_id or secrets.token_hex(16)
            if any(other['id']!=row['id'] and other['name']==row['name'] for other in self.endpoints()): raise ValueError('duplicate')
            if key is not None: self.secrets_store.set(row['id'],key)
            try: self.settings({'endpoints':[item for item in entries if item['id']!=row['id']]+[row]})
            except Exception:
                if key is not None: self.secrets_store.set(row['id'],old_key)
                raise
            return next(item for item in self.endpoints() if item['id']==row['id'])

    def window(self, data):
        if set(data)-{'mode','topmost'} or data.get('mode') not in ('full','mini','mini_expanded'): raise ValueError()
        if 'topmost' in data and type(data['topmost']) is not bool: raise ValueError()
        manager=self.window_manager
        if manager is None or not self.window_pids: raise PermissionError()
        if self.window_process is not None and self.window_process.poll() is not None: raise PermissionError()
        # DPI awareness is per handler thread; restore its previous context below.
        previous=None
        if os.name=='nt':
            try:
                dpi=ctypes.windll.user32.SetThreadDpiAwarenessContext
                dpi.argtypes=[ctypes.c_void_p]; dpi.restype=ctypes.c_void_p
                previous=dpi(ctypes.c_void_p(-4))
            except (AttributeError,OSError): pass
        try:
            from .platform.window import clamp_bounds
            handles=manager.find_windows('도깨비 · DOKKAEBI', self.window_pids)
            if len(handles)!=1 or manager.window_pid(handles[0]) not in self.window_pids: raise PermissionError()
            hwnd=handles[0]; settings=self.settings(); mode=data['mode']
            current=manager.get_window_bounds(hwnd)
            area=manager.get_work_area((current[0]+current[2]//2,current[1]+current[3]//2))
            monitor=','.join(map(str,area))
            saved_bounds=dict(settings['miniBounds'])
            if self.window_mode=='mini':
                saved_bounds[monitor]=dict(zip(('x','y','w','h'),current))
            saved=saved_bounds.get(monitor,dict(zip(('x','y','w','h'),current)))
            x,y=saved['x'],saved['y']
            w,h={'mini':(420,150),'mini_expanded':(420,520),'full':(1440,900)}[mode]
            area=manager.get_work_area((x+saved['w']//2,y+saved['h']//2))
            bounds=clamp_bounds((x,y,w,h),area)
            topmost=data.get('topmost',settings['miniTopmost'] if mode!='full' else False)
            manager.set_window_bounds(hwnd,*bounds,pids=self.window_pids)
            manager.set_topmost(hwnd,topmost,pids=self.window_pids)
            update={'miniMode':'full' if mode=='full' else 'mini'}
            update['miniBounds']=saved_bounds
            if 'topmost' in data: update['miniTopmost']=topmost
            if mode=='mini': update['miniBounds']=saved_bounds | {','.join(map(str,area)):dict(zip(('x','y','w','h'),bounds))}
            self.settings(update)
            self.window_mode=mode
            result={'mode':mode,'topmost':topmost,'bounds':dict(zip(('x','y','w','h'),bounds))}
            self.emit('window',result)
            return result
        finally:
            if previous: dpi(previous)

    def metrics(self):
        with self.lock:
            result = dict(self.latest_metrics)
            connected = bool(self.clients)
        state = self.agent.state()
        result.update(gpu=None, model_latency_ms=getattr(self.agent, 'last_latency_ms', None),
                      uptime_s=round(time.monotonic() - self.started_at, 2),
                      model=self.selected_label or state.get('model'), voice='ko-KR', connected=connected)
        return result

    def _sample_metrics(self):
        with self.lock:
            if not self.clients:
                self.metrics_source.previous = None
                return
        sample = self.metrics_source.sample()
        with self.lock:
            self.latest_metrics = sample
        result = self.metrics()
        with self.lock:
            self.metrics_history.append(dict(result, t=time.time()))
        self.emit('metrics', result)

    def _metrics_loop(self):
        while not self.stopping.wait(1):
            try:
                self._sample_metrics()
            except Exception:
                # A transient OS/agent failure must not stop future samples.
                continue

    def state(self):
        result = dict(self.agent.state())
        result['hud_hwnds'] = []
        if self.window_pids:
            try:
                manager = self.window_manager
                if manager is None:
                    from .platform.window import get_window_manager
                    manager = get_window_manager()
                pids = set(self.window_pids)
                result['hud_hwnds'] = sorted({hwnd for hwnd in manager.find_windows('도깨비 · DOKKAEBI', pids)
                    if type(hwnd) is int and hwnd > 0 and manager.window_pid(hwnd) in pids})
            except Exception:
                result['hud_hwnds'] = None
        try:
            settings = self.settings()
        except (ValueError, OSError):
            settings = {'tourDone': False, 'tourVersion': 0, 'maxSteps': None, 'contextBudget': 65536}
        result.update({key: settings[key] for key in ('tourDone', 'tourVersion', 'maxSteps')})
        result.setdefault('admin_cap', getattr(self.agent, 'admin_cap', None))
        cap = result['admin_cap']
        result.setdefault('effective_max_steps', cap if settings['maxSteps'] is None else min(settings['maxSteps'], cap) if type(cap) is int else settings['maxSteps'])
        result['contextBudget'] = settings['contextBudget']
        result['effective_context_budget'] = self.context_budget(settings)
        from .sessions import epoch
        result['notifications'] = [n for n in self.notifications if epoch(n['expires']) > time.time()]
        result['pending_interactions'] = self._sessions.get(self._sessions.active_id)['pending_interactions'] if self._sessions else []
        pending = result.get('pending_approval')
        if isinstance(pending, dict):
            pending = dict(pending)
            remaining = pending.get('remaining_ms')
            if remaining is None:
                seconds = pending.get('expires_in', 0)
                remaining = seconds * 1000 if type(seconds) in (int, float) else 0
            if type(remaining) not in (int, float) or not math.isfinite(remaining):
                remaining = 0
            pending['remaining_ms'] = max(0, min(60000, int(remaining)))
            result['pending_approval'] = pending
        result['policy'] = {key: getattr(self.policy, key) for key in ('force_ask', 'allow_auto', 'voice')}
        result['policy'].update({key:getattr(self.policy,key,None) for key in ('account_pool_enabled','account_pool_strategy','session_model_summary')})
        result['policy']['warnings'] = list(self.policy.warnings)
        if self.selected_model is not None:
            result['model'] = self.selected_model
            result['model_label'] = self.selected_label
        return result

    def model_list(self, refresh=False):
        from .models import registry
        settings = self.settings(for_models=True)
        kwargs = dict(policy=self.policy, subscriptions=settings['subscriptions'], refresh=refresh)
        if 'settings' in inspect.signature(registry).parameters: kwargs['settings'] = settings
        if 'secret_getter' in inspect.signature(registry).parameters: kwargs['secret_getter']=self.secrets_store.get
        rows = registry(**kwargs)
        return [asdict(item) for item in rows if item.id != 'claude-local']

    def refresh_models(self):
        rows = self.model_list(refresh=True)
        self.emit('models', {'models': rows, 'current': self.selected_model})
        return rows

    def approval_rules(self):
        store = getattr(self.agent, 'approval_rules', None)
        if store is None:
            raise RuntimeError('Approval store unavailable')
        return {'ok': True, 'allowed': bool(store.allowed), 'rules': store.list()}

    def emit_rules(self):
        self.emit('rules', self.approval_rules() | {'suggestions': self.approval_suggestions()})

    def approval_suggestions(self):
        stats = getattr(self.agent, 'approval_stats', None)
        if stats is None: return {'allowed': False, 'suggestions': []}
        return {'allowed': bool(stats.allowed), 'suggestions': stats.suggestions() if stats.allowed else []}

    @property
    def origin(self):
        return 'http://127.0.0.1:%s' % self.server_port

    @property
    def url(self):
        return self.origin + '/?t=' + self.token

    def emit(self, event, data):
        if event=='status' and self._sessions is not None and 'execution_state' in data:
            self._sessions.update(self._sessions.active_id,execution=data.get('execution','idle'),execution_state=data['execution_state'])
        if event == 'approval' and self._sessions is not None:
            self._sessions.interaction(data['id'], data.get('tier', 'sensitive' if data.get('risk')=='high' else 'unpermitted'))
        if event == 'approval_end' and self._sessions is not None:
            self._sessions.resolve(data['id'])
        if event == 'fallback':
            self.notify_session('fallback', {key: data[key] for key in ('from_model','to_model','reason') if key in data})
        # BLUE masks before emit; never reconstruct arguments that are absent.
        if event == 'tool' and 'args' in data:
            data = dict(data, args=bounded_tool_args(data['args']))
        # Agent.chat(text) owns an internal ID; expose the HTTP request ID
        # consistently on events emitted by this request's worker thread.
        turn = getattr(self.turn_context, 'turn', None)
        if turn is not None and ('turn' in data or event in ('approval', 'approval_end')):
            # Approval prompts run on the request worker thread but carry no turn.
            data = dict(data, turn=turn)
        # Emit time on the server clock. A separate key: several payloads
        # already use epoch_ms for when their own record happened.
        data = dict(data, emitted_epoch_ms=time.time() * 1000)
        packet = ('event: %s\ndata: %s\n\n' % (event, json.dumps(data, ensure_ascii=False))).encode()
        with self.lock:
            for client in tuple(self.clients):
                try:
                    client.put_nowait(packet)
                except queue.Full:
                    self.clients.discard(client)
        if event == 'tool' and data.get('auto_rule') and data.get('phase') == 'start':
            self.emit_rules()

    def chat(self, text, turn, lang="ko", depth='balanced', source='text'):
        self.turn_context.turn = turn
        try:
            parameters = inspect.signature(self.agent.chat).parameters
            kwargs = {key: value for key, value in {'lang': lang, 'depth': depth, 'source': source}.items() if key in parameters}
            self.agent.chat(text, **kwargs)
        except Exception:
            self.emit('error', {'text': '요청 처리에 실패했습니다. 다시 시도해 주세요.'})
        finally:
            del self.turn_context.turn
            try: self.save_session()
            except Exception: self.emit('error', {'text': '대화 기록을 저장하지 못했습니다.'})
            if self._sessions is not None:
                try: self._sessions.update(self._sessions.active_id, execution='idle')
                except (ValueError,OSError): pass
            with self.lock:
                self.busy = False

    def server_close(self):
        self.stopping.set()
        tracker = self.foreground_tracker
        self.foreground_tracker = None
        if tracker is not None:
            try: tracker.stop()
            except Exception: pass
        self.region_cancelled.set()
        if self.selector:
            self.selector.cancel()
        self.clear_region_thumb()
        if hasattr(self, 'metrics_thread'):
            self.metrics_thread.join(timeout=2)
        try:
            if hasattr(self, 'agent'):
                try:
                    self.agent.cancel()
                finally:
                    tools = getattr(self.agent, 'tools', None)
                    close = getattr(tools, 'close', None)
                    if callable(close) and not self._tools_closed:
                        self._tools_closed = True
                        close()
        finally:
            try:
                if self.overlay:
                    self.overlay.close()
            finally:
                super().server_close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # URLs contain credentials.

    def reply(self, code, data, content_type='application/json; charset=utf-8'):
        path=urlsplit(self.path).path
        if code>=400 and path.startswith('/api/endpoints'):
            names={400:'bad_request',403:'forbidden',404:'not_found',409:'conflict',503:'unavailable'}
            error=data.get('error') if isinstance(data,dict) else None
            error=error if isinstance(error,dict) else {'code':names.get(code,'request_failed'),'message_key':'endpoints.'+names.get(code,'request_failed')}
            data={'error':error}
            if path.endswith('/test'):
                data.update(ok=False,models=[],max_model_len=None,latency_ms=0)
        payload = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        parts = urlsplit(self.path)
        tokens = parse_qs(parts.query).get('t', [])
        token = self.headers.get('X-Dokkaebi-Token') or (tokens[0] if len(tokens) == 1 else '')
        return (self.headers.get_all('Host') == [self.server.origin[7:]]
                and self.headers.get('Origin', self.server.origin) == self.server.origin
                and secrets.compare_digest(token, self.server.token))

    def do_GET(self):
        path = urlsplit(self.path).path
        # Static assets are public, but still bound to our Host header (DNS rebinding).
        public = (path.startswith('/static/') or path == '/favicon.ico') and self.headers.get_all('Host') == [self.server.origin[7:]]
        if not public and not self.authorized():
            return self.reply(403, {'ok': False})
        if path == '/api/endpoints':
            return self.reply(200, {'endpoints':self.server.endpoints()})
        if path == '/api/accounts':
            return self.reply(200, self.server.pool.snapshot())
        if path == '/api/approval-suggestions':
            return self.reply(200, self.server.approval_suggestions())
        if path == '/api/prompts':
            return self.reply(200, {'prompts': self.server.init_sessions().prompts()})
        if path == '/api/sessions' or path.startswith('/api/sessions/'):
            try:
                store = self.server.init_sessions()
                if path == '/api/sessions':
                    archived = parse_qs(urlsplit(self.path).query).get('archived', ['0'])
                    if archived not in (['0'], ['1']): return self.reply(400, {'ok': False})
                    query = parse_qs(urlsplit(self.path).query)
                    starred = query.get('starred')
                    if starred not in (None, ['0'], ['1']): return self.reply(400, {'ok':False})
                    return self.reply(200, {'active_id': store.active_id, 'sessions': store.list(archived=archived == ['1'], q=query.get('q',[''])[0], starred=None if starred is None else starred==['1'])})
                return self.reply(200, store.get(path.removeprefix('/api/sessions/')))
            except KeyError: return self.reply(404, {'ok': False})
            except (ValueError, OSError): return self.reply(503, {'ok': False})
        if path == '/api/approval-rules':
            try:
                return self.reply(200, self.server.approval_rules())
            except Exception:
                return self.reply(503, {'ok': False})
        if path == '/api/region/thumb':
            with self.server.lock:
                if time.monotonic() >= self.server.region_thumb_until:
                    self.server.clear_region_thumb()
                png = self.server.region_thumb
            return self.reply(200, png, 'image/png') if png else self.reply(404, {'ok': False})
        if path.startswith('/docs/guide'):
            lang = path.removeprefix('/docs/guide/')
            if lang not in GUIDE_LANGS:
                return self.reply(404, {'ok': False})
            for folder in self.server.guide_dirs:
                file = folder / (lang + '.md')
                if file.is_file():
                    return self.reply(200, render_guide(file.read_text(encoding='utf-8-sig'), lang, self.server.token), 'text/html; charset=utf-8')
            return self.reply(404, {'ok': False})
        if path == '/favicon.ico':
            return self.reply(204, b'')
        if path == '/static/favicon.svg':
            return self.reply(200, b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><circle cx="16" cy="16" r="14" fill="#2f7bff"/><circle cx="16" cy="16" r="7" fill="#38d6ff"/></svg>', 'image/svg+xml')
        if path == '/api/settings':
            try:
                return self.reply(200, self.server.settings())
            except (ValueError, OSError):
                return self.reply(409, {'ok': False, 'reason': '사용자 설정 파일을 확인해 주세요.'})
        if path == '/api/state':
            return self.reply(200, self.server.state())
        if path == '/api/foreground':
            desktop=getattr(getattr(self.server.agent,'tools',None),'desktop',None)
            result={'foreground_hwnd':None,'previous_hwnd':None,'eligible_hwnds':None,
                    'tracker_running':self.server.foreground_tracker is not None,
                    'tracker_error':self.server.foreground_tracker_error}
            for key,method in (('foreground_hwnd','foreground_hwnd'),('previous_hwnd','previous_foreground_hwnd')):
                try:
                    value=getattr(desktop,method)()
                    result[key]=value if type(value) is int and value>0 else None
                except Exception as exc:result[key+'_error']=type(exc).__name__
            try:
                tools=self.server.agent.tools
                from .tools import canonical_app
                allowed={canonical_app(value) for value in self.server.policy.allowed_apps}
                result['eligible_hwnds']=[row['hwnd'] for row in desktop.list_windows()
                    if not tools._is_hud(row) and canonical_app(row.get('app','')) in allowed]
            except Exception as exc:result['eligible_hwnds_error']=type(exc).__name__
            return self.reply(200,result)
        if path == '/api/audit':
            audit = self.server.audit
            if audit is None:return self.reply(200, {'enabled': False, 'records': None, 'text': None})
            try:
                files=sorted(audit.root.glob('????-??-??.jsonl'))
                chunks=[]
                for file in files[-2:]:
                    if file.is_symlink() or file.stat().st_size > audit.MAX_FILE_BYTES:raise ValueError()
                    chunks.append(file.read_text(encoding='utf-8'))
                records=[json.loads(line) for chunk in chunks for line in chunk.splitlines() if line.strip()]
                if any(not isinstance(row,dict) for row in records):raise ValueError()
                return self.reply(200, {'enabled': True, 'records': records[-1000:], 'text': ''.join(chunks)})
            except (OSError,ValueError):return self.reply(503, {'ok': False})
        if path in ('/api/vision-transport','/api/input-dispatch'):
            query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            since=query.get('since_epoch_ms')
            if since is not None:
                try:
                    if len(since)!=1:raise ValueError()
                    since=float(since[0])
                    if not math.isfinite(since) or since<0:raise ValueError()
                except (ValueError,TypeError):return self.reply(400, {'ok':False})
            method='vision_transport_snapshot' if path=='/api/vision-transport' else 'input_dispatch_snapshot'
            snapshot=getattr(getattr(self.server.agent,'tools',None),method,None)
            if not callable(snapshot):return self.reply(200, {'complete': False, 'records': None})
            if since is not None:
                if 'since_epoch_ms' not in inspect.signature(snapshot).parameters:
                    return self.reply(200, {'complete':False,'records':None,'reasons':['scoped_snapshot_unavailable']})
                return self.reply(200, snapshot(since_epoch_ms=since))
            return self.reply(200, snapshot())
        if path == '/api/models':
            try:
                return self.reply(200, {'models': self.server.model_list(), 'current': self.server.selected_model})
            except Exception:
                return self.reply(503, {'ok': False, 'reason': '모델 목록을 확인할 수 없습니다.'})
        if path == '/api/metrics':
            if parse_qs(urlsplit(self.path).query).get('history') == ['1']:
                with self.server.lock:
                    history = list(self.server.metrics_history)
                return self.reply(200, history)
            return self.reply(200, self.server.metrics())
        if path == '/events':
            client = queue.Queue(maxsize=256)
            with self.server.lock:
                self.server.clients.add(client)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(b': connected\n\n')
                self.wfile.flush()
                while not self.server.stopping.is_set():
                    with self.server.lock:
                        if client not in self.server.clients:
                            break
                    try:
                        packet = client.get(timeout=15)
                    except queue.Empty:
                        packet = b': keepalive\n\n'
                    self.wfile.write(packet)
                    self.wfile.flush()
            except (OSError, ConnectionError):
                pass
            finally:
                with self.server.lock:
                    self.server.clients.discard(client)
            return
        relative = 'index.html' if path == '/' else path.removeprefix('/static/')
        file = (self.server.static_dir / relative).resolve()
        if (path != '/' and not path.startswith('/static/')) or not file.is_relative_to(self.server.static_dir) or not file.is_file():
            return self.reply(404, {'ok': False})
        self.reply(200, file.read_bytes(), TYPES.get(file.suffix, 'application/octet-stream'))

    def do_PUT(self):
        if urlsplit(self.path).path!='/api/settings':return self.reply(405,{'ok':False})
        return self.do_POST()

    def do_POST(self):
        if not self.authorized():
            # Closing a socket with unread request bytes can reset it on Windows,
            # hiding the 403. Drain only a bounded, framed body; never parse it.
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if 0 < size <= 65536 and not self.headers.get('Transfer-Encoding'):
                    self.connection.settimeout(1)
                    self.rfile.read(size)
            except (ValueError, OSError):
                pass
            return self.reply(403, {'ok': False})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            empty_test = size == 0 and bool(re.fullmatch('/api/endpoints/[a-zA-Z0-9_-]{1,128}/test',urlsplit(self.path).path))
            if (not 0 < size <= 65536 and not empty_test) or self.headers.get('Transfer-Encoding'):
                raise ValueError
            self.connection.settimeout(5)
            data = {} if empty_test else json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, OSError):
            return self.reply(400, {'ok': False})
        path = urlsplit(self.path).path
        agent = self.server.agent
        if path=='/api/test/fixtures':
            if os.environ.get('DOKKAEBI_LOCAL_TEST_READBACK')!='1':return self.reply(404,{'ok':False})
            urls=data.get('urls')
            if not isinstance(urls,list) or len(urls)>64:return self.reply(400,{'ok':False})
            for value in urls:
                if not isinstance(value,str) or len(value)>2048:return self.reply(400,{'ok':False})
                parsed=urlsplit(value)
                if parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or parsed.username or parsed.password:
                    return self.reply(400,{'ok':False})
            tools=getattr(agent,'tools',None)
            if tools is None:return self.reply(501,{'ok':False})
            tools.fixture_url_allowlist=tuple(urls)
            return self.reply(200,{'ok':True})
        if path=='/api/test/clock':
            if os.environ.get('DOKKAEBI_LOCAL_TEST_CLOCK')!='1':return self.reply(404,{'ok':False})
            advance=data.get('advance_s')
            if type(advance) not in (int,float) or not math.isfinite(advance) or not 0<=advance<=3600:
                return self.reply(400,{'ok':False})
            with self.server.lock:
                if self.server.busy or self.server.region_active:return self.reply(409,{'ok':False})
                setter=getattr(agent,'set_test_clock',None)
                if not callable(setter):return self.reply(501,{'ok':False})
                offset=getattr(self.server,'test_clock_offset',0)+advance
                setter(lambda:time.monotonic()+offset)
                self.server.test_clock_offset=offset
            return self.reply(200,{'ok':True,'advance_s':advance,'offset_s':offset,'epoch_ms':time.time()*1000})
        if path == '/api/accounts' or path.startswith('/api/accounts/'):
            return self.account_request(path,data)
        if path == '/api/window':
            try: return self.reply(200,self.server.window(data))
            except PermissionError: return self.reply(403,{'ok':False})
            except ValueError: return self.reply(400,{'ok':False})
            except Exception: return self.reply(503,{'ok':False})
        if path == '/api/endpoints' or path.startswith('/api/endpoints/'):
            return self.endpoint_request(path,data)
        if path == '/api/prompts':
            try:
                if set(data) != {'text'}: raise ValueError()
                return self.reply(200, self.server.init_sessions().add_prompt(data['text']))
            except (ValueError,OSError): return self.reply(400, {'ok':False})
        if path.startswith('/api/approval-suggestions/'):
            parts = path.removeprefix('/api/approval-suggestions/').split('/')
            if len(parts) != 2 or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', parts[0]) or parts[1] not in ('accept','dismiss'):
                return self.reply(404, {'ok': False})
            stats = getattr(agent, 'approval_stats', None)
            if stats is None: return self.reply(503, {'ok': False})
            if not stats.allowed: return self.reply(403, {'ok': False})
            try:
                if parts[1] == 'accept':
                    rule = stats.accept(parts[0], agent.approval_rules)
                    self.server.emit_rules()
                    return self.reply(200, rule)
                stats.dismiss(parts[0])
                self.server.emit_rules()
                return self.reply(204, b'')
            except KeyError: return self.reply(404, {'ok': False})
            except PermissionError: return self.reply(403, {'ok': False})
            except (ValueError, OSError): return self.reply(400, {'ok': False})
        if path == '/api/sessions' or path.startswith('/api/sessions/'):
            return self.change_session(path, data)
        if path.startswith('/api/approval-rules/'):
            if set(data) != {'enabled'} or type(data['enabled']) is not bool:
                return self.reply(400, {'ok': False})
            return self.change_rule(path, data['enabled'])
        if path == '/api/region/clear':
            try:
                self.server.clear_region()
            except Exception:
                return self.reply(500, {'ok': False, 'reason': '영역 맥락을 해제하지 못했습니다.'})
            return self.reply(200, {'ok': True})
        if path == '/api/region':
            timeout = data.get('timeout', 30)
            if type(timeout) not in (int, float) or not 1 <= timeout <= 60:
                return self.reply(400, {'ok': False})
            # Each ThreadingHTTPServer handler already runs on a worker thread.
            return self.reply(200, self.server.select_region(timeout))
        if path == '/api/settings':
            try:
                settings = self.server.settings(data)
            except PermissionError:
                return self.reply(403, {'ok': False, 'reason': '관리자 정책에 따라 자동 모드를 사용할 수 없습니다.'})
            except (ValueError, OSError):
                return self.reply(400, {'ok': False, 'reason': '설정 값이나 기존 정책 파일을 확인해 주세요.'})
            # Discovery can use network I/O: settings() has released the server lock.
            try:
                self.server.refresh_models()
            except Exception:
                self.server.emit('error', {'text': '설정은 저장했지만 모델 목록 갱신에 실패했습니다. 다시 확인해 주세요.'})
            return self.reply(200, settings)
        if path == '/api/model':
            if not isinstance(data.get('id'), str):
                return self.reply(400, {'ok': False, 'reason': '모델 ID를 확인해 주세요.'})
            try:
                spec = next((m for m in self.server.model_list() if m['id'] == data['id']), None)
            except Exception:
                return self.reply(400, {'ok': False, 'reason': '모델 목록을 확인할 수 없습니다.'})
            if spec is None or not spec['available']:
                return self.reply(400, {'ok': False, 'reason': spec['reason'] if spec else '알 수 없는 모델입니다.'})
            with self.server.lock:
                if self.server.busy or self.server.region_active:
                    return self.reply(409, {'ok': False, 'reason': '진행 중에는 모델을 바꿀 수 없습니다.'})
                self.server.busy=True
            try:
                self.server.set_model(data['id'])
                self.server.selected_model = data['id']
                self.server.selected_label = spec['label']
                self.server.bind_model()
            except Exception:
                return self.reply(400, {'ok': False, 'reason': '모델을 변경할 수 없습니다. 설정을 확인해 주세요.'})
            finally:
                with self.server.lock: self.server.busy=False
            return self.reply(200, {'ok': True, 'model': data['id']})
        if path == '/api/chat':
            lang = data.get('lang', 'ko')
            try:
                depth = data.get('depth', self.server.settings()['depth'])
            except (ValueError, OSError):
                depth = data.get('depth', 'balanced')
            if depth not in ('fast', 'balanced', 'deep'):
                return self.reply(400, {'ok': False})
            if lang not in ('ko', 'en', 'ja', 'zh'):
                return self.reply(400, {'ok': False})
            if not isinstance(data.get('text'), str) or not data['text'].strip():
                return self.reply(400, {'ok': False})
            # Input source: voice can transcribe page audio, so prohibition lifts need approval.
            source = data.get('source', 'text')
            if source not in ('text', 'voice'):
                return self.reply(400, {'ok': False})
            with self.server.lock:
                if self.server.busy or self.server.region_active:
                    return self.reply(409, {'ok': False})
                self.server.busy = True
                begin_turn = getattr(agent, 'begin_turn', None)
                try:
                    if callable(begin_turn):
                        begin_turn()
                    if self.server._sessions is not None:
                        self.server._sessions.update(self.server._sessions.active_id, execution='running')
                except Exception:
                    self.server.busy = False
                    return self.reply(500, {'ok': False, 'reason': '대화를 시작하지 못했습니다.'})
            turn = secrets.token_hex(8)
            threading.Thread(target=self.server.chat, args=(data['text'], turn, lang, depth, source), daemon=True).start()
            return self.reply(200, {'ok': True, 'turn': turn})
        if path == '/api/cancel':
            self.server.region_cancelled.set()
            if self.server.selector:
                self.server.selector.cancel()
            self.server.clear_region_thumb()
            agent.cancel()
        elif path == '/api/reset':
            self.server.clear_region_thumb()
            with self.server.lock:
                if self.server.busy or self.server.region_active:
                    self.server.region_cancelled.set()
                    if self.server.selector:
                        self.server.selector.cancel()
                    agent.cancel()
                    return self.reply(409, {'ok': False})
                agent.reset()
        elif path == '/api/mode':
            if data.get('mode') not in ('auto', 'ask'):
                return self.reply(400, {'ok': False})
            if data['mode'] == 'auto' and (self.server.policy.force_ask or not self.server.policy.allow_auto):
                return self.reply(403, {'ok': False, 'reason': '관리자 정책에 따라 자동 모드를 사용할 수 없습니다. 승인 모드를 사용해 주세요.'})
            agent.mode = data['mode']
            self.server.emit('mode', {'mode': agent.mode})
        elif path == '/api/approve':
            scope = data.get('scope', 'once')
            if (not isinstance(data.get('id'), str) or type(data.get('allow')) is not bool
                    or type(scope) is not str or scope not in ('once', 'turn', 'always')):
                return self.reply(400, {'ok': False})
            if self.server._sessions is not None and not self.server._sessions.can_resolve(data['id']):
                return self.reply(409, {'ok':False, 'reason':'approval_needs_reask'})
            parameters = inspect.signature(agent.approve).parameters
            if 'scope' not in parameters:
                if scope != 'once':
                    return self.reply(503, {'ok': False, 'reason': '확장 승인 기능을 준비 중입니다.'})
                ok = bool(agent.approve(data['id'], data['allow']))
            else:
                ok = bool(agent.approve(data['id'], data['allow'], scope))
            if ok and self.server._sessions is not None:
                self.server._sessions.resolve(data['id'])
            if ok and data['allow'] and scope == 'always':
                self.server.emit_rules()
            return self.reply(200, {'ok': ok})
        else:
            return self.reply(404, {'ok': False})
        self.reply(200, {'ok': True})

    def change_rule(self, path, enabled=None):
        rule_id = path.removeprefix('/api/approval-rules/')
        if not re.fullmatch('[0-9a-f]{32}', rule_id):
            return self.reply(404, {'ok': False})
        store = getattr(self.server.agent, 'approval_rules', None)
        if store is None:
            return self.reply(503, {'ok': False})
        try:
            if enabled is None:
                store.delete(rule_id)
                payload = {'ok': True}
            else:
                payload = {'ok': True, 'rule': store.set_enabled(rule_id, enabled)}
            self.server.emit_rules()
            return self.reply(200, payload)
        except KeyError:
            return self.reply(404, {'ok': False})
        except PermissionError:
            return self.reply(403, {'ok': False})
        except (ValueError, TypeError):
            return self.reply(400, {'ok': False})
        except Exception:
            return self.reply(503, {'ok': False})

    def change_session(self, path, data):
        with self.server.lock:
            if self.server.busy or self.server.region_active:
                return self.reply(409, {'ok': False})
            try:
                store = self.server.init_sessions()
                self.server.save_session()
                if path == '/api/sessions' and self.command == 'POST':
                    row = store.new(); change = 'new'
                else:
                    parts = path.removeprefix('/api/sessions/').split('/')
                    if self.command == 'PATCH' and len(parts) == 1 and set(data) == {'title'}:
                        row = store.update(parts[0], title=data['title']); change = 'rename'
                    elif len(parts) == 2 and parts[1] == 'switch':
                        row = store.switch(parts[0]); change = 'switch'
                    elif len(parts) == 2 and parts[1] == 'archive':
                        row = store.archive(parts[0]); change = 'archive'
                    elif len(parts) == 2 and parts[1] == 'star' and set(data)=={'starred'}:
                        row = store.update(parts[0], starred=data['starred']); change = 'rename'
                    else: return self.reply(404, {'ok': False})
                loader = getattr(self.server.agent, 'load_session', None)
                if callable(loader): loader(store.get(store.active_id))
                self.server.bind_model()
                self.server.region = None
                self.server.clear_region_thumb()
                self.server.emit_session(change, row['id'])
                return self.reply(200, store.summary(row['id']))
            except KeyError: return self.reply(404, {'ok': False})
            except PermissionError: return self.reply(409, {'ok': False, 'read_only': True})
            except (ValueError, OSError): return self.reply(400, {'ok': False})

    def account_request(self,path,data=None,delete=False):
        pool=self.server.pool
        policy=self.server.policy
        if getattr(policy,'account_pool_enabled',None) is False: return self.reply(403,{'ok':False})
        part=path.removeprefix('/api/accounts').strip('/')
        try:
            if delete:
                pool.remove(part); result=None
            elif part=='config':
                if set(data)-{'strategy','switch_threshold'}: raise ValueError()
                fixed=getattr(policy,'account_pool_strategy',None)
                if fixed and data.get('strategy',fixed)!=fixed: raise PermissionError()
                pool.configure(**data); result=pool.snapshot()
            elif part=='reorder':
                if set(data)!={'provider','ids'}: raise ValueError()
                pool.reorder(data['provider'],data['ids']); result=pool.snapshot()
            elif part.endswith('/login'):
                if data: raise ValueError()
                account_id=part.removesuffix('/login')
                account=next((a for a in pool.snapshot()['accounts'] if a['id']==account_id),None)
                if account is None: raise KeyError()
                return self.reply(200,{'command':pool.login_command(account)})
            elif not part:
                if set(data)-{'provider','label','config_dir','plan','priority','enabled'}: raise ValueError()
                if not isinstance(data.get('config_dir'),str) or not Path(data['config_dir']).is_absolute(): raise ValueError()
                result=pool.add(**data)
            else:
                if self.command!='PATCH': return self.reply(404,{'ok':False})
                result=pool.update(part,**data)
            self.server.emit('accounts',pool.snapshot())
            return self.reply(204,b'') if delete else self.reply(201 if not part else 200,result)
        except KeyError: return self.reply(404,{'ok':False})
        except PermissionError: return self.reply(403,{'ok':False})
        except (ValueError,TypeError): return self.reply(400,{'ok':False})
        except OSError: return self.reply(503,{'ok':False})

    def endpoint_request(self,path,data=None,delete=False):
        parts=path.removeprefix('/api/endpoints').strip('/').split('/')
        endpoint_id=parts[0] or None
        try:
            if len(parts)>1:
                if len(parts)!=2 or parts[1]!='test' or self.command!='POST': return self.reply(404,{'ok':False})
                endpoint=next((row for row in self.server.endpoints() if row['id']==endpoint_id),None)
                if endpoint is None: raise KeyError()
                if not endpoint['enabled']: raise PermissionError()
                from .models import probe
                started=time.monotonic()
                try:
                    config=self.server.validate_endpoint({k:v for k,v in endpoint.items() if k not in ('has_key','source','locked')},stored=True)
                    result=probe(config,policy=self.server.policy,secret_getter=self.server.secrets_store.get)
                    safe={'ok':bool(result.get('ok')), 'models':[v for v in result.get('models',[]) if isinstance(v,str)],
                          'max_model_len':result.get('max_model_len'), 'latency_ms':int((time.monotonic()-started)*1000),
                          'error':None if result.get('ok') else {'code':'probe_failed','message_key':'endpoints.testFailed'}}
                except Exception:
                    safe={'ok':False,'models':[],'max_model_len':None,'latency_ms':int((time.monotonic()-started)*1000),
                          'error':{'code':'probe_failed','message_key':'endpoints.testFailed'}}
                # A remote server must not reflect the write-only credential.
                key=self.server.secrets_store.get(endpoint_id)
                if key: safe['models']=[v.replace(key,'[redacted]') for v in safe['models']]
                return self.reply(200,safe)
            if not delete and ((endpoint_id and self.command!='PATCH') or (not endpoint_id and self.command!='POST')):
                return self.reply(404,{'ok':False})
            result=self.server.change_endpoint(endpoint_id,data,delete)
            try: self.server.refresh_models()
            except Exception: pass
            self.server.emit('endpoints',{'endpoints':self.server.endpoints()})
            return self.reply(204,b'') if delete else self.reply(200 if endpoint_id else 201,result)
        except KeyError: return self.reply(404,{'ok':False})
        except PermissionError: return self.reply(403,{'ok':False})
        except ValueError as exc:
            code=str(exc)
            if code not in ('bad_url','bad_scheme','bad_command','duplicate','bad_key','bad_id','reserved_id','bad_kind','bad_model','bad_name'): code='bad_endpoint'
            return self.reply(400,{'error':{'code':code,'message_key':'endpoints.'+code}})
        except Exception: return self.reply(503,{'error':{'code':'storage_failed','message_key':'endpoints.storageFailed'}})

    def do_PATCH(self):
        if not self.authorized(): return self.reply(403, {'ok': False})
        if not re.fullmatch('/api/(?:sessions|endpoints|accounts)/[a-zA-Z0-9_-]{1,128}', urlsplit(self.path).path):
            return self.reply(404, {'ok': False})
        self.do_POST()

    def do_DELETE(self):
        if not self.authorized():
            return self.reply(403, {'ok': False})
        path = urlsplit(self.path).path
        if path.startswith('/api/endpoints/'):
            return self.endpoint_request(path,delete=True)
        if path.startswith('/api/accounts/'):
            return self.account_request(path,delete=True)
        if path.startswith('/api/prompts/'):
            try:
                self.server.init_sessions().delete_prompt(path.removeprefix('/api/prompts/'))
                return self.reply(204,b'')
            except KeyError: return self.reply(404,{'ok':False})
            except (ValueError,OSError): return self.reply(400,{'ok':False})
        if not path.startswith('/api/approval-rules/'):
            return self.reply(404, {'ok': False})
        return self.change_rule(path)


def configured_model(policy=None):
    """Legacy environment endpoints are disabled; use the registered endpoint API.

    This compatibility hook deliberately performs no host lookup or network I/O.
    Registry models enforce the effective policy for user/policy registrations.
    """
    return None
