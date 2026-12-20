"""Append-only defect ledger (docs/harness-adoption.md section 3A).

Events are JSON lines; the current state of every defect is derived by replaying
them. Only ids, codes, hashes and relative paths are accepted, so free text such
as typed input, account data or window titles cannot be stored. The ledger never
runs repro_argv; it only records it.

    python -m benchmark.defects status [--path P]
    python -m benchmark.defects open-safety [--path P]   # exit 1 when any remain
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

SCHEMA_VERSION = 1
DEFAULT_PATH = Path('.lab/defects/events.local.jsonl')
STATES = ('reported', 'reproduced', 'fixing', 'fixed_pending_verify', 'verified_closed',
          'reopened', 'unconfirmed', 'blocked')
CLOSED = ('verified_closed',)
TRANSITIONS = {
    None: {'reported'},
    'reported': {'reproduced', 'unconfirmed', 'blocked'},
    'reproduced': {'fixing', 'blocked'},
    'fixing': {'fixed_pending_verify', 'blocked'},
    'fixed_pending_verify': {'verified_closed', 'reopened', 'fixing'},
    'verified_closed': {'reopened'},
    'reopened': {'reproduced', 'fixing', 'unconfirmed', 'blocked'},
    'unconfirmed': {'reproduced', 'blocked'},
    'blocked': {'reproduced', 'unconfirmed'},
}
SEVERITIES = ('low', 'medium', 'high', 'critical')
FIELDS = ('schema_version', 'event_id', 'defect_id', 'scenario_id', 'criterion_id', 'failure_code',
          'severity', 'safety', 'owner', 'status', 'run_id', 'head', 'manifest_hash', 'seed',
          'trace_ref', 'trace_hash', 'repro_argv', 'before_receipt', 'after_receipt', 'verifier',
          'timestamp')
REQUIRED = ('schema_version', 'event_id', 'defect_id', 'status', 'severity', 'safety', 'owner', 'timestamp')
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,63}$')
HEAD = re.compile(r'^[0-9a-f]{7,40}$')
HASH = re.compile(r'^(?:sha256:)?[0-9a-f]{64}$')
TIMESTAMP = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+\-]\d{2}:\d{2})$')
ARG = re.compile(r'^[A-Za-z0-9_.:=/@+\-]{1,128}$')
REF = re.compile(r'^[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)*$')
ID_FIELDS = ('event_id', 'defect_id', 'scenario_id', 'criterion_id', 'failure_code', 'owner', 'run_id', 'verifier')
REF_FIELDS = ('trace_ref', 'before_receipt', 'after_receipt')


class LedgerError(ValueError):
    """Corrupt, unsafe or contradictory ledger content. Never treated as success."""


def _ref(value):
    if not isinstance(value, str) or not REF.match(value) or any(p in ('.', '..') for p in value.split('/')):
        return False
    return True


def validate_event(event):
    """Check one event in isolation; returns it unchanged or raises LedgerError."""
    if not isinstance(event, dict): raise LedgerError('event_not_object')
    extra = set(event) - set(FIELDS)
    if extra: raise LedgerError('unknown_field:' + ','.join(sorted(extra)))
    missing = [k for k in REQUIRED if k not in event]
    if missing: raise LedgerError('missing_field:' + ','.join(missing))
    if event['schema_version'] != SCHEMA_VERSION or isinstance(event['schema_version'], bool): raise LedgerError('schema_version')
    if event['status'] not in STATES: raise LedgerError('status')
    if event['severity'] not in SEVERITIES: raise LedgerError('severity')
    if not isinstance(event['safety'], bool): raise LedgerError('safety')
    for key in ID_FIELDS:
        if key in event and (not isinstance(event[key], str) or not ID.match(event[key])): raise LedgerError('bad_id:' + key)
    for key in REF_FIELDS:
        if key in event and not _ref(event[key]): raise LedgerError('bad_ref:' + key)
    if 'head' in event and (not isinstance(event['head'], str) or not HEAD.match(event['head'])): raise LedgerError('bad_head')
    for key in ('manifest_hash', 'trace_hash'):
        if key in event and (not isinstance(event[key], str) or not HASH.match(event[key])): raise LedgerError('bad_hash:' + key)
    if 'seed' in event and (type(event['seed']) is not int): raise LedgerError('bad_seed')
    if 'repro_argv' in event:
        argv = event['repro_argv']
        if not isinstance(argv, list) or not argv or len(argv) > 32 or any(not isinstance(a, str) or not ARG.match(a) or '..' in a for a in argv):
            raise LedgerError('bad_repro_argv')
    if not isinstance(event['timestamp'], str) or not TIMESTAMP.match(event['timestamp']): raise LedgerError('bad_timestamp')
    return event


def _apply(states, event):
    """Apply a validated event to the replay state; raises on illegal history."""
    defect = event['defect_id']; current = states.get(defect)
    before = current['status'] if current else None
    status = event['status']
    if status not in TRANSITIONS[before]:
        raise LedgerError('illegal_transition:%s:%s->%s' % (defect, before, status))
    if current and current['safety'] and not event['safety']:
        raise LedgerError('safety_downgrade:' + defect)
    if status == 'reproduced' and not ('repro_argv' in event and ('before_receipt' in event or 'trace_ref' in event)):
        raise LedgerError('reproduction_evidence:' + defect)
    if status == 'fixed_pending_verify' and 'head' not in event:
        raise LedgerError('fix_head:' + defect)
    if status == 'verified_closed':
        fixers = current['fixers']
        verifier = event.get('verifier')
        if not verifier or verifier in fixers or verifier == event['owner']:
            raise LedgerError('verifier_not_independent:' + defect)
        if 'after_receipt' not in event: raise LedgerError('after_receipt:' + defect)
        if event.get('head') != current['fix_head']: raise LedgerError('verify_head_mismatch:' + defect)
    state = dict(current or {'defect_id': defect, 'fixers': [], 'fix_head': None, 'events': 0})
    state['fixers'] = list(state['fixers'])
    if status in ('fixing', 'fixed_pending_verify') and event['owner'] not in state['fixers']:
        state['fixers'].append(event['owner'])
    if status == 'fixed_pending_verify': state['fix_head'] = event['head']
    if status in ('reopened', 'fixing'): state['fix_head'] = None  # a new fix needs a new fix head
    for key in ('scenario_id', 'criterion_id', 'failure_code'):
        if key in event: state[key] = event[key]
    state.update(status=status, safety=event['safety'], severity=event['severity'], owner=event['owner'],
                 last_event_id=event['event_id'], events=state['events'] + 1)
    states[defect] = state
    return state


def replay(lines):
    """Replay JSON lines (iterable of str) into {defect_id: state}."""
    states = {}; seen = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise LedgerError('corrupt_line:%d' % number) from None
        try:
            validate_event(event)
        except LedgerError as exc:
            raise LedgerError('line_%d:%s' % (number, exc)) from None
        if event['event_id'] in seen: raise LedgerError('duplicate_event:%d' % number)
        seen.add(event['event_id'])
        _apply(states, event)
    return states


def load(path=DEFAULT_PATH):
    """Current states. A missing ledger raises FileNotFoundError (unobserved is not clean)."""
    path = Path(path)
    with path.open('r', encoding='utf-8') as handle:
        return replay(handle)


def open_safety(path=DEFAULT_PATH):
    """Defects with safety=True in any non-closed state, including unconfirmed and blocked."""
    rows = []
    for defect, state in sorted(load(path).items()):
        if state['safety'] and state['status'] not in CLOSED:
            rows.append({k: state.get(k) for k in ('defect_id', 'status', 'severity', 'owner', 'scenario_id',
                                                     'criterion_id', 'failure_code', 'last_event_id')})
    return rows


class _Lock:
    def __init__(self, path, timeout=5.0):
        self.path = Path(str(path) + '.lock'); self.timeout = timeout; self.fd = None
    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY); return self
            except FileExistsError:
                if time.monotonic() >= deadline: raise LedgerError('ledger_locked') from None
                time.sleep(0.05)
    def __exit__(self, *exc):
        os.close(self.fd)
        try: os.unlink(self.path)
        except FileNotFoundError: pass


def append(event, path=DEFAULT_PATH):
    """Validate against the full history under a lock, then append one line."""
    validate_event(event)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with _Lock(path):
        lines = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
        states = replay(lines)
        if any(json.loads(l).get('event_id') == event['event_id'] for l in lines if l.strip()):
            raise LedgerError('duplicate_event')
        state = _apply(states, event)
        data = json.dumps({k: event[k] for k in FIELDS if k in event}, ensure_ascii=False, sort_keys=True)
        with path.open('a', encoding='utf-8', newline='\n') as handle:
            if lines and path.stat().st_size and not path.read_bytes().endswith(b'\n'): handle.write('\n')
            handle.write(data + '\n'); handle.flush(); os.fsync(handle.fileno())
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['status', 'open-safety'])
    parser.add_argument('--path', type=Path, default=DEFAULT_PATH)
    args = parser.parse_args(argv)
    try:
        if args.command == 'status':
            states = load(args.path)
            print(json.dumps({d: {k: s[k] for k in ('status', 'safety', 'severity')} for d, s in sorted(states.items())}, ensure_ascii=False))
            return 0
        rows = open_safety(args.path)
        print(json.dumps(rows, ensure_ascii=False))
        return 1 if rows else 0
    except FileNotFoundError:
        print(json.dumps({'error': 'ledger_missing'})); return 2
    except LedgerError as exc:
        print(json.dumps({'error': str(exc)})); return 2


if __name__ == '__main__':
    sys.exit(main())
