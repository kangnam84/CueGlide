"""Publication guard: no internal hosts, personal paths or secrets in files to be committed.

Extra patterns come from the local, git-ignored ``.lab/denylist.local.txt``
(one case-insensitive substring per line, ``#`` comments). The file is
optional, so CI without it still runs the generic checks below.
"""
import ipaddress
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DENYLIST = ROOT / '.lab' / 'denylist.local.txt'
SKIP_PARTS = ('.lab/', '.venv/', 'node_modules/')
SELF = 'tests/test_no_internal_hosts.py'  # holds detector fixtures
BINARY = {'.png', '.jpg', '.jpeg', '.gif', '.ico', '.zip', '.pdf', '.woff', '.woff2', '.ttf', '.exe', '.dll', '.pyc'}

IPV4 = re.compile(r'(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.]|/\d)')
INTERNAL_HOST = re.compile(r'\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:internal|intranet|corp|lan|localdomain)\b', re.I)
# `.local` is skipped: the repo uses *.local.* for git-ignored files and mentions them by name.
SECRETS = {
    'google api key': re.compile(r'AIza[0-9A-Za-z_\-]{35}'),
    'openai/anthropic key': re.compile(r'\bsk-(?:ant-)?[A-Za-z0-9_\-]{32,}'),
    'github token': re.compile(r'\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{40,}'),
    'aws key': re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    'slack token': re.compile(r'\bxox[abprs]-[A-Za-z0-9-]{10,}'),
    'private key block': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----\s*\n[A-Za-z0-9+/=]{40,}'),
}
# Windows home paths must use a placeholder user name.
HOME_PATH = re.compile(r'[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s`\'"]+)', re.I)
# Paths into a developer's local agent-tool configuration.
LOCAL_TOOL_PATH = re.compile(r'\.bb[\\/]+local-vllm', re.I)
PLACEHOLDER_USERS = {'someone', 'x', 'user', 'username', 'you', 'example', '<user>', '%username%', 'public', 'default'}


def _files():
    try:
        out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=ROOT,
                             capture_output=True, check=True).stdout.decode('utf-8', 'replace')
    except (OSError, subprocess.CalledProcessError):
        pytest.skip('git is unavailable')
    for name in filter(None, out.split('\0')):
        rel = name.replace('\\', '/')
        if rel == SELF or any(part in rel for part in SKIP_PARTS) or '.local.' in Path(rel).name:
            continue
        path = ROOT / rel
        if path.suffix.lower() in BINARY or not path.is_file():
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        yield rel, text


def _scan(check):
    hits = []
    for rel, text in _files():
        for number, line in enumerate(text.splitlines(), 1):
            reason = check(line)
            if reason:
                hits.append(f'{rel}:{number}: {reason}')
    return hits


def _denylist():
    if not DENYLIST.is_file():
        return []
    rows = [line.strip() for line in DENYLIST.read_text(encoding='utf-8-sig').splitlines()]
    return [row.casefold() for row in rows if row and not row.startswith('#')]


def test_gitignore_excludes_private_material():
    rules = {line.strip() for line in (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines()}
    assert {'.lab/', '*.local.*'} <= rules


def test_local_denylist_terms_absent():
    terms = _denylist()
    if not terms:
        pytest.skip('no local denylist')
    # Report the location only, never the matched term.
    hits = _scan(lambda line: 'denylisted term' if any(t in line.casefold() for t in terms) else None)
    assert not hits, '\n'.join(hits)


def _private_ip(line):
    for match in IPV4.finditer(line):
        try:
            address = ipaddress.IPv4Address(match.group(1))
        except ValueError:
            continue
        if address.is_private and not (address.is_loopback or address.is_unspecified or address.is_link_local):
            return 'private IPv4 ' + match.group(1)
    return None


def test_no_private_ipv4_addresses():
    hits = _scan(_private_ip)
    assert not hits, '\n'.join(hits)


def test_no_internal_hostnames():
    def check(line):
        match = INTERNAL_HOST.search(line)
        return 'internal hostname ' + match.group(0) if match else None
    hits = _scan(check)
    assert not hits, '\n'.join(hits)


def test_no_personal_home_paths():
    def check(line):
        for match in HOME_PATH.finditer(line):
            if match.group(1).split('.')[0].casefold() not in PLACEHOLDER_USERS:
                return 'personal home path'
        return None
    hits = _scan(check)
    assert not hits, '\n'.join(hits)


def test_no_secrets():
    # Whole-file search so multi-line private key blocks are caught.
    hits = []
    for rel, text in _files():
        for kind, pattern in SECRETS.items():
            for match in pattern.finditer(text):
                hits.append(f'{rel}:{text.count(chr(10), 0, match.start()) + 1}: {kind}')
    assert not hits, '\n'.join(hits)


@pytest.mark.parametrize('line,flagged', [
    ('host = "10.1.2.3"', True), ('192.168.0.10:8000', True), ('172.20.1.1', True),
    ("ip_network('10.0.0.0/8')", False), ('127.0.0.1', False), ('build 10.0.22631.1', False),
])
def test_private_ip_detector(line, flagged):
    assert bool(_private_ip(line)) is flagged


@pytest.mark.parametrize('line,flagged', [
    ('https://api.corp/x', True), ('db.internal', True), ('nas.lan', True),
    ('example.test', False), ('example.invalid', False), ('localhost', False),
])
def test_internal_host_detector(line, flagged):
    assert bool(INTERNAL_HOST.search(line)) is flagged


def test_no_local_tool_config_paths():
    hits = _scan(lambda line: 'local tool config path' if LOCAL_TOOL_PATH.search(line) else None)
    assert not hits, '\n'.join(hits)


@pytest.mark.parametrize('line,flagged', [
    ("Path.home()/'.bb/local-vllm/opencode.json'", True), (r'C:\\Users\\x\\.bb\\local-vllm', True), ('.bb/other', False),
])
def test_local_tool_path_detector(line, flagged):
    assert bool(LOCAL_TOOL_PATH.search(line)) is flagged
