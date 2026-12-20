"""Immutable enterprise policy; paths are ordered administrator, user."""
from dataclasses import dataclass, field, fields
import json
import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
import warnings

ALWAYS_ASK = ('결제', '구매', '송금', '삭제', '전송')


def validate_endpoints(value):
    """Validate configuration only; never probe URLs or execute commands."""
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError('잘못된 엔드포인트 목록')
    rows, ids = [], set()
    for entry in value:
        if not isinstance(entry, dict) or set(entry) - {'id', 'name', 'kind', 'base_url', 'command', 'args', 'model', 'vision', 'enabled'}:
            raise ValueError('잘못된 엔드포인트 필드')
        row = dict(entry)
        for key in ('id', 'name', 'kind'):
            if not isinstance(row.get(key), str) or not row[key].strip() or len(row[key]) > 256:
                raise ValueError('엔드포인트 식별자 필요')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', row['id']) or row['id'] in ids:
            raise ValueError('중복 또는 잘못된 엔드포인트 ID')
        ids.add(row['id'])
        for key, default in (('vision', False), ('enabled', True)):
            row.setdefault(key, default)
            if type(row[key]) is not bool:
                raise ValueError('잘못된 엔드포인트 플래그')
        if 'model' in row and (not isinstance(row['model'], str) or len(row['model']) > 256):
            raise ValueError('잘못된 모델 이름')
        if row['kind'] == 'openai':
            url = row.get('base_url')
            if not isinstance(url, str) or len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url) or '\\' in url:
                raise ValueError('잘못된 모델 주소')
            parsed = urlsplit(url)
            if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment or 'command' in row or 'args' in row:
                raise ValueError('모델 주소는 자격증명 없는 HTTP(S)여야 합니다')
            parsed.port  # Validate malformed ports.
        elif row['kind'] == 'acp':
            cmd = row.get('command')
            args = row.setdefault('args', [])
            if not isinstance(cmd, str) or not cmd.strip() or len(cmd) > 2048 or any(c in cmd for c in ('\n', '\r', '\0')) or 'base_url' in row:
                raise ValueError('잘못된 ACP 명령')
            if not isinstance(args, list) or len(args) > 100 or any(not isinstance(a, str) or len(a) > 2048 or '\0' in a for a in args):
                raise ValueError('잘못된 ACP 인자')
        else:
            raise ValueError('지원하지 않는 엔드포인트 종류')
        rows.append(row)
    return tuple(rows)


def _default_apps():
    from .tools import app_names
    return tuple(sorted(app_names()))

@dataclass(frozen=True)
class Policy:
    allowed_apps: tuple[str, ...] = field(default_factory=_default_apps)
    force_ask: bool = False
    allow_auto: bool = True
    voice: bool = True
    cloud_vision: bool = False
    trusted_vision_hosts: tuple[str, ...] | None = None
    allowed_model_hosts: tuple[str, ...] | None = None
    endpoints: tuple[dict, ...] = ()
    endpoints_configured: bool = False
    audit: bool = True
    allow_remembered_approvals: bool = True
    max_tool_steps: int | None = None
    sessions_retention_days: int = 365
    audit_retention_days: int = 365
    account_pool_enabled: bool | None = None
    account_pool_strategy: str | None = None
    session_model_summary: bool | None = None
    context_budget: int | None = None
    blocked_words: tuple[str, ...] = ALWAYS_ASK
    warnings: tuple[str, ...] = ()


def model_hosts_for(policy, endpoints=()):
    """Resolve missing host policy from enabled registered OpenAI endpoints.

    Subscription CLI execution is a separate local permission, not a hostname.
    Explicit policy lists (including empty) are never extended by registrations.
    """
    if policy.allowed_model_hosts is not None:
        return tuple(policy.allowed_model_hosts)
    rows = validate_endpoints(list(policy.endpoints if policy.endpoints_configured or policy.endpoints else endpoints))
    return tuple(dict.fromkeys(urlsplit(row['base_url']).hostname.lower()
                              for row in rows if row['kind'] == 'openai' and row['enabled']))


def load_policy(paths=None) -> Policy:
    """Merge per field, administrator first. Missing/empty apps use defaults.

    Missing files are normal. Any unreadable/invalid present file fails the
    entire load closed. Custom paths are [administrator, user].
    """
    if paths is None:
        paths = (Path(os.environ.get('PROGRAMDATA', r'C:\ProgramData')) / 'Dokkaebi/policy.json',
                 Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Dokkaebi/user-policy.json')
    merged = {}
    keys = {f.name for f in fields(Policy)} - {'warnings', 'endpoints_configured'}
    try:
        for path in paths:
            try:
                with Path(path).open('r', encoding='utf-8-sig') as stream:
                    raw = stream.read(65537)
            except FileNotFoundError:
                continue
            if len(raw) > 65536:
                raise ValueError()
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data) - keys:
                raise ValueError()
            for key, value in data.items():
                if key == 'endpoints':
                    value = validate_endpoints(value)
                elif key in ('allowed_apps', 'allowed_model_hosts', 'blocked_words', 'trusted_vision_hosts'):
                    if not isinstance(value, list) or len(value) > 256 or any(not isinstance(x, str) or not x.strip() or len(x) > 256 for x in value):
                        raise ValueError()
                    value = tuple(dict.fromkeys(x.strip() for x in value))
                    if key == 'trusted_vision_hosts':
                        normalized = []
                        for host in value:
                            host = host.lower()
                            try:
                                ipaddress.ip_address(host)
                            except ValueError:
                                if len(host) > 253 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in host.split('.')):
                                    raise ValueError()
                            normalized.append(host)
                        value = () if 'none' in normalized else tuple(dict.fromkeys(normalized))
                elif key in ('account_pool_enabled', 'session_model_summary'):
                    if value is not None and type(value) is not bool:
                        raise ValueError()
                elif key == 'account_pool_strategy':
                    if value is not None and (not isinstance(value, str) or value not in ('stay', 'first', 'spread', 'expiring-first')):
                        raise ValueError()
                elif key == 'context_budget':
                    if value is not None and (type(value) is not int or not 8192 <= value <= 1048576):
                        raise ValueError()
                elif key == 'max_tool_steps':
                    if type(value) is not int or not 1 <= value <= 50:
                        raise ValueError()
                elif key in ('sessions_retention_days', 'audit_retention_days'):
                    if type(value) is not int or not 1 <= value <= 3650:
                        raise ValueError()
                elif type(value) is not bool:
                    raise ValueError()
                merged.setdefault(key, value)
    except (OSError, ValueError, TypeError, UnicodeError):
        message = '정책 파일을 읽거나 검증할 수 없어 안전 기본값을 적용했습니다. 관리자에게 정책 확인을 요청하세요.'
        warnings.warn(message, RuntimeWarning, stacklevel=2)
        return Policy(allowed_apps=('none',), allowed_model_hosts=('none',),
                      account_pool_enabled=False,
                      session_model_summary=False,
                      allow_remembered_approvals=False,
                      trusted_vision_hosts=(),
                      force_ask=True, allow_auto=False, voice=False, warnings=(message,))
    if 'allowed_apps' in merged:
        apps = merged['allowed_apps']
        merged['allowed_apps'] = ('none',) if 'none' in apps else (apps or _default_apps())
    merged['endpoints_configured'] = 'endpoints' in merged
    merged['blocked_words'] = tuple(dict.fromkeys(ALWAYS_ASK + merged.get('blocked_words', ())))
    if merged.get('force_ask', False):
        merged['allow_auto'] = False
    return Policy(**merged)

