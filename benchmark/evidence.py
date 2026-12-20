"""Offline receipt v2 contract. Digests detect changes, not author authenticity.

Trace references are repository-relative .lab paths. Legacy data is diagnostic
only and is never promoted to clean completion evidence.

"interfered" means a case invalidated by foreground interference from a window
not owned by the harness, HUD or fixture. It is reported separately, never a
pass. Scoring consumers must exclude it from pass-rate denominators; receipt
coverage and counts still retain the case. This module does not compute rates.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile

SCHEMA_VERSION = 2
KINDS = {'unit', 'live', 'compose', 'manual'}
STATUSES = ('pass', 'fail', 'skip', 'error', 'blocked', 'interfered')
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,159}\Z')


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def _digest(receipt):
    return hashlib.sha256(_canonical({k:v for k,v in receipt.items() if k != 'digest'})).hexdigest()


def _git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL)


def provenance(root):
    root = Path(root).resolve()
    try:
        head = _git(root, 'rev-parse', 'HEAD').decode().strip()
        dirty = bool(_git(root, 'status', '--porcelain', '--untracked-files=all').strip())
        raw = _git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', 'cueglide/', 'benchmark/')
        paths = sorted(set(os.fsdecode(p) for p in raw.split(b'\0') if p))
        tree = hashlib.sha256()
        for name in paths:
            path = root / name
            # Do not follow tracked symlinks into secrets outside the tree.
            if path.is_symlink():
                content = b'LINK\0' + os.fsencode(os.readlink(path))
            elif path.exists():
                if not path.resolve().is_relative_to(root):
                    raise ValueError('outside_root')
                content = b'FILE\0' + path.read_bytes()
            else:
                content = b'DELETED'
            label = name.replace('\\', '/').encode('utf-8')
            tree.update(len(label).to_bytes(8, 'big') + label)
            tree.update(len(content).to_bytes(8, 'big') + content)
        tree_hash = tree.hexdigest()
    except (OSError, ValueError, subprocess.SubprocessError):
        head, dirty, tree_hash = None, True, None
    return dict(head=head, dirty=dirty, tree_hash=tree_hash,
                python='.'.join(map(str, sys.version_info[:3])), platform=sys.platform)


def _safe_trace(value):
    if not isinstance(value, str) or '\\' in value or ':' in value or '\x00' in value:
        return False
    parts = value.split('/')
    return len(parts) > 1 and parts[0] == '.lab' and all(p not in ('', '.', '..') for p in parts) and not PurePosixPath(value).is_absolute()


def build(*, kind, run_id, cases, prov, started, finished, extra=None):
    receipt = dict(schema=SCHEMA_VERSION, kind=kind, run_id=run_id,
                   provenance=prov, cases=cases,
                   counts={s:sum(c.get('status') == s for c in cases) for s in STATUSES},
                   started=started, finished=finished, extra={} if extra is None else extra)
    # Round-trip isolates the receipt from subsequent mutation of caller objects.
    receipt = json.loads(_canonical(receipt))
    receipt['digest'] = _digest(receipt)
    problems = validate(receipt)
    if any(code not in ('dirty_tree', 'legacy_v1') for code in problems):
        raise ValueError('invalid_receipt:' + ','.join(problems))
    return receipt


def validate(receipt, *, root=None, expected_cases=None):
    problems = []
    def add(code):
        if code not in problems: problems.append(code)
    if not isinstance(receipt, dict) or receipt.get('schema') != 2 or type(receipt.get('schema')) is not int:
        return ['bad_schema']
    try:
        if receipt.get('digest') != _digest(receipt): add('digest_mismatch')
    except (TypeError, ValueError, OverflowError): add('bad_schema')
    if not isinstance(receipt.get('kind'), str) or receipt.get('kind') not in KINDS or not isinstance(receipt.get('run_id'), str) or not _ID.fullmatch(receipt['run_id']): add('bad_schema')
    for key in ('started', 'finished'):
        v = receipt.get(key)
        if type(v) not in (int, float) or not math.isfinite(v): add('bad_schema')
    if 'bad_schema' not in problems and receipt['finished'] < receipt['started']: add('bad_schema')
    prov = receipt.get('provenance')
    if not isinstance(prov, dict): prov = {}; add('bad_schema')
    if type(prov.get('dirty')) is not bool: add('bad_schema')
    if prov.get('dirty') is not False: add('dirty_tree')
    if prov.get('head') is None and prov.get('dirty') is False: add('bad_schema')
    if prov.get('head') is not None and (not isinstance(prov['head'], str) or not re.fullmatch(r'[0-9a-f]{40,64}', prov['head'])): add('bad_schema')
    extra = receipt.get('extra')
    if not isinstance(extra, dict): add('bad_schema')
    elif extra.get('legacy_v1'): add('legacy_v1')
    if root is not None:
        current = provenance(root)['head']
        if current is None or current != prov.get('head'): add('stale_head')
    cases = receipt.get('cases')
    if not isinstance(cases, list): return problems + ([] if 'bad_schema' in problems else ['bad_schema'])
    ids = set(); counts = dict.fromkeys(STATUSES, 0)
    for case in cases:
        if not isinstance(case, dict): add('bad_schema'); continue
        ident = case.get('id')
        if not isinstance(ident, str) or not _ID.fullmatch(ident): add('bad_schema')
        elif ident in ids: add('duplicate_case')
        else: ids.add(ident)
        status = case.get('status')
        if not isinstance(status, str) or status not in STATUSES: add('unknown_status')
        else: counts[status] += 1
        for key in ('failure_code', 'trace', 'ms'):
            if key not in case: add('bad_schema')
        code = case.get('failure_code')
        if status == 'blocked' and code is None: add('bad_schema')
        if code is not None and (not isinstance(code, str) or not _ID.fullmatch(code)): add('bad_schema')
        ms = case.get('ms')
        if ms is not None and (type(ms) is not int or ms < 0): add('bad_schema')
        trace = case.get('trace')
        if trace is not None:
            if not _safe_trace(trace): add('trace_outside_root')
            elif root is not None:
                base = Path(root).resolve(); path = base / trace
                try:
                    if not path.resolve().is_relative_to(base / '.lab') or any(p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()) for p in [path, *path.parents] if p != base and p.is_relative_to(base)):
                        add('trace_outside_root')
                    elif not path.is_file(): add('trace_missing')
                except (OSError, RuntimeError): add('trace_outside_root')
    declared = receipt.get('counts')
    # Compatibility is comparison-only: do not mutate old v2 payloads/digests.
    normalized = {'blocked': 0, 'interfered': 0, **declared} if isinstance(declared, dict) else None
    if normalized != counts or any(type(v) is not int for v in (normalized or {}).values()): add('bad_schema')
    if expected_cases is not None:
        if set(expected_cases) - ids: add('missing_cases')
        if ids - set(expected_cases): add('unexpected_cases')
    return problems


def _pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj: raise ValueError('duplicate_json_key')
        obj[key] = value
    return obj


def load(path):
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_pairs,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite_json')))
    except (OSError, ValueError, UnicodeError) as exc:
        raise ValueError('receipt_unreadable') from None
    if not isinstance(raw, dict): raise ValueError('bad_schema')
    if 'schema' in raw:
        structural = [c for c in validate(raw) if c not in ('dirty_tree', 'legacy_v1')]
        if structural: raise ValueError('invalid_receipt:' + ','.join(structural))
        return raw
    # Do not copy arbitrary legacy commands, endpoints, output or success claims.
    return build(kind='unit', run_id='legacy-' + hashlib.sha256(_canonical(raw)).hexdigest()[:24],
                 cases=[], prov={'head':None,'dirty':True}, started=0, finished=0,
                 extra={'legacy_v1':True})


def atomic_write(receipt, directory):
    structural = [c for c in validate(receipt) if c not in ('dirty_tree', 'legacy_v1')]
    if structural: raise ValueError('invalid_receipt:' + ','.join(structural))
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if directory.is_symlink() or any(p.is_symlink() for p in directory.parents): raise ValueError('unsafe_directory')
    target = directory / (receipt['kind'] + '-' + receipt['run_id'] + '.json')
    payload = _canonical(receipt) + b'\n'
    lock = target.with_suffix('.json.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temp = None
    try:
        os.close(fd)
        if target.is_symlink(): raise FileExistsError('receipt_exists')
        if target.exists():
            if target.read_bytes() == payload: return target
            raise FileExistsError('receipt_exists')
        fd, temp = tempfile.mkstemp(prefix='.receipt-', suffix='.tmp', dir=directory)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload); stream.flush(); os.fsync(stream.fileno())
        os.replace(temp, target)
        temp = None
        return target
    finally:
        if temp is not None: Path(temp).unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
