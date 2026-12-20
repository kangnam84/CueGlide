"""Persistent narrowly scoped approvals. Call with verified desktop metadata only."""
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unicodedata
import uuid
import time
import warnings

KINDS = {'navigate', 'click', 'type_text', 'press_keys', 'open_app', 'select_option'}
BROWSERS = {'chrome.exe', 'msedge.exe', 'firefox.exe'}
DANGER = ('password', 'secret', 'otp', 'cvv', 'card', 'account', 'payment', 'purchase', 'order', 'transfer', 'delete', 'remove', 'send', 'submit', 'withdraw', 'command', 'upload', 'download', '비밀번호', '비밀', '인증', '카드', '계좌', '결제', '구매', '주문', '송금', '삭제', '제거', '전송', '제출', '출금', '명령', '업로드', '다운로드')

def norm(value):
    if not isinstance(value, str) or len(value) > 256:
        raise ValueError('잘못된 승인 범위')
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())

def signature(info):
    if info.get('tier') != 'unpermitted' or info.get('risk', 'medium') not in ('low', 'medium'):
        raise PermissionError('기억할 수 없는 위험 등급')
    if info.get('source') != 'uia' or info.get('verified', True) is not True:
        raise ValueError('검증된 대상만 기억할 수 있습니다')
    kind = info.get('kind')
    if kind not in KINDS:
        raise ValueError('지원하지 않는 작업')
    app = norm(info.get('app'))
    app = {'edge': 'msedge.exe', 'chrome': 'chrome.exe', 'notepad': 'notepad.exe', 'explorer': 'explorer.exe', 'calculator': 'calc.exe'}.get(app, app)
    if not re.fullmatch(r'[a-z0-9_.-]+\.exe', app) or app in ('cmd.exe', 'powershell.exe', 'pwsh.exe', 'wt.exe'):
        raise ValueError('앱 식별자 거부')
    label = norm(info.get('target_label') or '')
    keys = norm(info.get('keys') or '').replace(' ', '')
    if any(word in label for word in DANGER) or any(info.get(k) for k in ('password', 'secret', 'command', 'paste_enter', 'file_dialog')):
        raise ValueError('민감한 작업은 기억할 수 없습니다')
    if kind == 'press_keys' and (not keys or not re.fullmatch(r'[a-z0-9+_-]+', keys) or 'enter' in keys or 'ctrl+v' in keys or 'shift+insert' in keys):
        raise ValueError('위험 키 조합')
    host = norm(info.get('host') or '')
    if host:
        host = host.encode('idna').decode('ascii')
        # Exact host, never parent-domain/suffix expansion. Reject risky URL classes.
        if host.startswith('xn--') or '.xn--' in host or not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', host) or all(c.isdigit() or c == '.' for c in host):
            raise ValueError('위험 호스트')
        if any(not part or part.startswith('-') or part.endswith('-') or len(part) > 63 for part in host.split('.')):
            raise ValueError('잘못된 호스트')
    if (app in BROWSERS and kind != 'open_app') or kind == 'navigate':
        if not host:
            raise ValueError('브라우저 호스트 필요')
    if kind in ('click', 'type_text', 'select_option') and not label:
        raise ValueError('대상 이름 필요')
    return {'kind': kind, 'app': app, 'host': host or None, 'target_label': label or None, 'keys': (keys or None) if kind == 'press_keys' else None}

class RuleStore:
    MAX_RULES = 200

    @property
    def allowed(self):
        return self.policy.allow_remembered_approvals

    @staticmethod
    def _summary(sig):
        labels = {'navigate': '주소 열기', 'click': '클릭', 'type_text': '입력', 'press_keys': '키 누르기', 'open_app': '앱 열기', 'select_option': '항목 선택'}
        return ' · '.join(str(v) for v in (sig['app'], sig['host'], labels[sig['kind']], sig['target_label'], sig['keys']) if v)

    def summarize(self, info):
        if not self.allowed:
            raise PermissionError('관리자가 승인 기억을 금지했습니다')
        try:
            return self._summary(signature(info))
        except ValueError as exc:
            raise PermissionError(str(exc)) from exc

    def __init__(self, path=None, policy=None, audit=None):
        from .policy import Policy
        self.path = Path(path) if path is not None else Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Dokkaebi/approval-rules.json'
        self.policy = policy if policy is not None else Policy()
        self.audit = audit
        self._rules = []
        self._corrupt = False
        self._lock = threading.RLock()
        self.load()

    def load(self):
        with self._lock:
            self._rules = []
            self._corrupt = False
            try:
                if self.path.is_symlink() or self.path.stat().st_size > 1024 * 1024:
                    raise ValueError()
                rows = json.loads(self.path.read_text(encoding='utf-8-sig'))
                if not isinstance(rows, list) or len(rows) > self.MAX_RULES:
                    raise ValueError()
                ids = set()
                for row in rows:
                    if set(row) != {'id', 'created_at', 'enabled', 'uses', 'last_used', 'kind', 'app', 'host', 'target_label', 'keys', 'summary'}:
                        raise ValueError()
                    if not re.fullmatch('[0-9a-f]{32}', row['id']) or row['id'] in ids or type(row['enabled']) is not bool or type(row['uses']) is not int or row['uses'] < 0:
                        raise ValueError()
                    float(row['created_at'])
                    if row['last_used'] is not None:
                        float(row['last_used'])
                    check = signature(dict(kind=row['kind'], app=row['app'], tier='unpermitted', risk='medium', source='uia', verified=True, host=row['host'], target_label=row['target_label'], keys=row['keys']))
                    legacy_summary = ' · '.join(str(check[k]) for k in ('app', 'host', 'kind', 'target_label', 'keys') if check[k])
                    if any(row[k] != check[k] for k in check) or row['summary'] not in (self._summary(check), legacy_summary):
                        raise ValueError()
                    row['summary'] = self._summary(check)
                    ids.add(row['id'])
                self._rules = rows
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, KeyError, UnicodeError, PermissionError):
                self._corrupt = True
                backup = self.path.with_name(self.path.name + '.' + uuid.uuid4().hex + '.corrupt')
                try:
                    self.path.rename(backup)
                    self._corrupt = False
                except OSError:
                    pass
                warnings.warn('승인 규칙 파일 오류: 원본을 보존하고 규칙을 비활성화했습니다.', RuntimeWarning)
            return self.list()

    def _save(self):
        if self._corrupt:
            raise ValueError('손상된 승인 파일을 먼저 복구하세요')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix='.approvals-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump(self._rules, out, ensure_ascii=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _commit(self, rows):
        old = self._rules
        self._rules = rows
        try:
            self._save()
        except Exception:
            self._rules = old
            raise

    def add_from_action(self, action_info):
        if not self.policy.allow_remembered_approvals:
            raise PermissionError('관리자가 승인 기억을 금지했습니다')
        try:
            sig = signature(action_info)
        except ValueError as exc:
            raise PermissionError(str(exc)) from exc
        with self._lock:
            for row in self._rules:
                if all(row[k] == v for k, v in sig.items()):
                    return copy.deepcopy(row)
            if len(self._rules) >= self.MAX_RULES:
                raise ValueError('승인 규칙은 최대 200개입니다')
            row = dict(id=uuid.uuid4().hex, summary=self._summary(sig), created_at=time.time(), enabled=True, uses=0, last_used=None, **sig)
            self._commit(self._rules + [row])
            return copy.deepcopy(row)

    def match(self, action_info):
        if not self.policy.allow_remembered_approvals or self.policy.force_ask:
            return None
        try:
            sig = signature(action_info)
        except (ValueError, TypeError, UnicodeError, PermissionError):
            return None
        with self._lock:
            for i, row in enumerate(self._rules):
                if row['enabled'] and all(row[k] == v for k, v in sig.items()):
                    if self.audit is None and self.policy.audit:
                        from .audit import Audit
                        self.audit = Audit(retention_days=getattr(self.policy, 'audit_retention_days', 365))
                    if self.policy.audit:
                        self.audit.record({'tool': row['kind'], 'result': 'done', 'approved': True, 'mode': 'auto', 'rule_id': row['id']})
                    rows = copy.deepcopy(self._rules)
                    rows[i]['uses'] += 1
                    rows[i]['last_used'] = time.time()
                    self._commit(rows)
                    return copy.deepcopy(rows[i])
        return None

    def set_enabled(self, id, enabled):
        if type(enabled) is not bool:
            raise ValueError('enabled는 bool이어야 합니다')
        with self._lock:
            rows = copy.deepcopy(self._rules)
            for row in rows:
                if row['id'] == id:
                    row['enabled'] = enabled
                    self._commit(rows)
                    return copy.deepcopy(row)
            raise KeyError(id)

    def delete(self, id):
        with self._lock:
            if not any(r['id'] == id for r in self._rules):
                raise KeyError(id)
            self._commit([r for r in self._rules if r['id'] != id])

    def list(self):
        with self._lock:
            return copy.deepcopy(self._rules)


class DecisionStats:
    """One shared instance per agent. Raw action arguments never enter storage."""
    MAX_EVENTS = 20000

    def __init__(self, path=None, policy=None):
        from .policy import Policy
        self.path = Path(path) if path is not None else Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Dokkaebi/approval-decisions.json'
        self.policy = policy if policy is not None else Policy()
        self.rule_store = None  # CORE/BLUE may bind their shared RuleStore here.
        self._lock = threading.RLock()
        self._corrupt = False
        self._rules = {'events': [], 'dismissed': {}}
        self.load()

    @property
    def allowed(self):
        return self.policy.allow_remembered_approvals and not self.policy.force_ask

    @staticmethod
    def _key(sig):
        import hashlib
        return hashlib.sha256(json.dumps(sig, sort_keys=True, ensure_ascii=True).encode()).hexdigest()

    def key_for(self, action_info):
        try:
            return self._key(signature(action_info))
        except (ValueError, TypeError, PermissionError, UnicodeError):
            return None

    def load(self):
        import math
        with self._lock:
            try:
                if self.path.is_symlink() or self.path.stat().st_size > 32 * 1024 * 1024:
                    raise ValueError()
                data = json.loads(self.path.read_text(encoding='utf-8-sig'))
                if not isinstance(data, dict) or set(data) != {'events', 'dismissed'} or not isinstance(data['events'], list) or len(data['events']) > self.MAX_EVENTS or not isinstance(data['dismissed'], dict):
                    raise ValueError()
                for e in data['events']:
                    if set(e) != {'scope', 'allow', 'ts'} or type(e['allow']) is not bool or type(e['ts']) not in (int, float) or not math.isfinite(e['ts']):
                        raise ValueError()
                    if signature(dict(e['scope'], tier='unpermitted', source='uia')) != e['scope']:
                        raise ValueError()
                for k, v in data['dismissed'].items():
                    if not re.fullmatch('[0-9a-f]{64}', k) or type(v) not in (int, float) or not math.isfinite(v):
                        raise ValueError()
                self._rules = data
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, KeyError, PermissionError, UnicodeError):
                self._rules = {'events': [], 'dismissed': {}}
                self._corrupt = True
                try:
                    self.path.rename(self.path.with_name(self.path.name + '.' + uuid.uuid4().hex + '.corrupt'))
                    self._corrupt = False
                except OSError:
                    pass
                warnings.warn('승인 통계 파일 오류: 원본을 격리하고 빈 통계로 시작합니다.', RuntimeWarning)

    _save = RuleStore._save
    _commit = RuleStore._commit

    def record(self, action_info, allow, tier, ts=None):
        import math
        if tier != 'unpermitted' or action_info.get('tier', tier) != 'unpermitted':
            return
        try:
            sig = signature(dict(action_info, tier=tier))
        except (ValueError, TypeError, PermissionError, UnicodeError):
            return
        if type(allow) is not bool:
            raise ValueError('allow는 bool이어야 합니다')
        now = time.time()
        ts = now if ts is None else ts
        if type(ts) not in (int, float) or not math.isfinite(ts) or ts > now:
            raise ValueError('잘못된 결정 시각')
        if ts < now - 30 * 86400:
            return
        with self._lock:
            data = copy.deepcopy(self._rules)
            data['events'] = [e for e in data['events'] if e['ts'] >= now - 30 * 86400]
            # Fail explicitly rather than silently forgetting a recent denial.
            if len(data['events']) >= self.MAX_EVENTS:
                raise ValueError('승인 통계 용량 초과')
            data['events'].append({'scope': sig, 'allow': allow, 'ts': ts})
            data['dismissed'] = {k: v for k, v in data['dismissed'].items() if v > now}
            self._commit(data)

    def count(self, key):
        if not self.allowed:
            return 0
        now = time.time()
        with self._lock:
            return sum(e['allow'] for e in self._rules['events'] if self._key(e['scope']) == key and now - 30 * 86400 <= e['ts'] <= now)

    def action_for(self, key):
        """Resolve an offered key for CORE; never reconstruct from client fields."""
        with self._lock:
            if not self.allowed or key not in {s['key'] for s in self.suggestions(limit=self.MAX_EVENTS)}:
                raise KeyError(key)
            for e in reversed(self._rules['events']):
                if self._key(e['scope']) == key:
                    return dict(copy.deepcopy(e['scope']), tier='unpermitted', source='uia')
        raise KeyError(key)

    def accept(self, key, rule_store):
        """Accept only a currently eligible suggestion, using stored scope."""
        with self._lock:
            # Use the same live policy and existing rules as the target store.
            if not rule_store.allowed or rule_store.policy.force_ask:
                raise PermissionError('관리자가 승인 기억을 금지했습니다')
            self.rule_store = rule_store
            return rule_store.add_from_action(self.action_for(key))

    def suggestions(self, min_count=3, window_days=30, limit=10):
        if type(min_count) is not int or min_count < 1 or type(window_days) is not int or not 1 <= window_days <= 30 or type(limit) is not int or not 0 <= limit <= self.MAX_EVENTS:
            raise ValueError('잘못된 제안 조회 범위')
        if not self.allowed or not limit:
            return []
        now = time.time()
        store = self.rule_store
        if store is None:
            store = RuleStore(self.path.with_name('approval-rules.json'), self.policy)
        existing = {self._key({k: row[k] for k in ('kind', 'app', 'host', 'target_label', 'keys')}) for row in store.list()}
        with self._lock:
            groups = {}
            denied = set()
            for e in self._rules['events']:
                key = self._key(e['scope'])
                if not e['allow'] and now - 7 * 86400 <= e['ts'] <= now:
                    denied.add(key)
                if e['allow'] and now - window_days * 86400 <= e['ts'] <= now:
                    group = groups.setdefault(key, {'scope': e['scope'], 'count': 0, 'last': e['ts']})
                    group['count'] += 1
                    group['last'] = max(group['last'], e['ts'])
            ranked = sorted(groups.items(), key=lambda item: (-item[1]['count'], -item[1]['last'], item[0]))
            return [{'key': key, 'summary': RuleStore._summary(g['scope']), 'approved_count': g['count'], 'last_used': datetime.fromtimestamp(g['last'], timezone.utc).isoformat(), 'app': g['scope']['app'], 'host': g['scope']['host'], 'action': g['scope']['kind']} for key, g in ranked if g['count'] >= min_count and key not in existing and key not in denied and self._rules['dismissed'].get(key, 0) <= now][:limit]

    def dismiss(self, key, days=30):
        if type(days) is not int or not 1 <= days <= 30:
            raise ValueError('숨김 기간은 1~30일입니다')
        with self._lock:
            if not any(self._key(e['scope']) == key for e in self._rules['events']):
                raise KeyError(key)
            data = copy.deepcopy(self._rules)
            data['dismissed'][key] = time.time() + days * 86400
            self._commit(data)
