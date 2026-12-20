"""Offline plans only. Never executes tests, desktop input, or OS scheduling.

Live executors must explicitly cooperate with live_lease on one shared path.
No expiry/automatic takeover: interrupted leases require operator recovery.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import socket

COUNTS = {'smoke': 30, 'daily': 200, 'full': 1000}


def _id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
        raise ValueError('invalid identifier')
    return value


def _time(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.utcoffset() is None:
            raise ValueError
        return result.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError):
        raise ValueError('timezone-aware timestamp required') from None


@dataclass(frozen=True)
class Plan:
    plan_id: str
    tier: str
    start: str
    end: str
    live: bool = False

    def __post_init__(self):
        _id(self.plan_id)
        if self.tier not in COUNTS or type(self.live) is not bool:
            raise ValueError('invalid tier or live flag')
        if _time(self.start) >= _time(self.end):
            raise ValueError('empty or reversed interval')

    def summary(self) -> dict:
        return {**asdict(self), 'manifest_cases': COUNTS[self.tier],
                'offline_tasks': ['fake_tests', 'failure_digest', 'manifest_generation'],
                'fixed_live_suite': self.tier == 'full',
                'live_requires_lead_and_isolation': True,
                'executes_input': False, 'completed_cases': 0}


def validate_plans(plans) -> tuple[Plan, ...]:
    plans = tuple(plans)
    if len({p.plan_id for p in plans}) != len(plans):
        raise ValueError('duplicate plan identifier')
    live = sorted((p for p in plans if p.live), key=lambda p: _time(p.start))
    for first, second in zip(live, live[1:]):
        if _time(second.start) < _time(first.end):
            raise ValueError('overlapping live plans blocked')
    return plans


def due(plans, now: str, completed=()) -> list[Plan]:
    """Return due, unacknowledged plans, including overdue ones; never run them."""
    plans = validate_plans(plans)
    completed = {_id(item) for item in completed}
    if not completed <= {p.plan_id for p in plans}:
        raise ValueError('unknown completed plan')
    instant = _time(now)
    return sorted((p for p in plans if _time(p.start) <= instant
                   and p.plan_id not in completed), key=lambda p: _time(p.start))


def _pid_dead(pid: int) -> bool:
    """True only on positive local evidence; never send Windows process signals."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
        if not handle:
            return ctypes.get_last_error() == 87  # nonexistent PID
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0  # terminated
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)  # POSIX existence probe, no signal delivered
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


def stale_owner(lease: dict) -> bool:
    """Diagnostic only: false means alive OR unknown, never permission to steal.

    Remote hosts, malformed/legacy payloads and permission failures are unknown.
    PID reuse can hide a stale lease; started_ts is metadata, not PID identity.
    """
    if not isinstance(lease, dict) or lease.get('host') != socket.gethostname():
        return False
    pid = lease.get('pid')
    if type(pid) is not int or not 0 < pid <= 0x7fffffff:
        return False
    try:
        _time(lease.get('started_ts'))
        return _pid_dead(pid)
    except (ValueError, OSError):
        return False


@contextmanager
def live_lease(path: Path, plan: Plan, run_id: str):
    """Exclusive local lease, no desktop action. All runners share this path.

    Parent directory must already exist. Existing/corrupt/stale leases all block.
    Exceptions deliberately retain the lease for explicit operator recovery.
    """
    if not plan.live:
        raise ValueError('live plan required')
    _id(run_id)
    path = Path(path)
    lease = {'plan_id': plan.plan_id, 'run_id': run_id, 'pid': os.getpid(),
             'host': socket.gethostname(),
             'started_ts': datetime.now(timezone.utc).isoformat()}
    payload = json.dumps(lease)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError('live lease already held') from None
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    yield dict(lease)
    if path.read_text(encoding='utf-8') != payload:
        raise ValueError('lease ownership changed')
    path.unlink()


def resume_cases(expected, completed, previous: dict, current: dict,
                 interrupted=()) -> list[str]:
    """Mismatch blocks reuse; interrupted cases restart from initial state."""
    keys = ('head', 'fixture_hash', 'model_fingerprint')
    for key in keys:
        if not isinstance(current.get(key), str) or not re.fullmatch(
                r'[0-9a-f]{40}|[0-9a-f]{64}', current[key]):
            raise ValueError('invalid provenance fingerprint')
        if previous.get(key) != current[key]:
            raise ValueError('resume provenance mismatch')
    expected = tuple(_id(x) for x in expected)
    completed = {_id(x) for x in completed}
    interrupted = {_id(x) for x in interrupted}
    if len(set(expected)) != len(expected) or not (completed | interrupted) <= set(expected):
        raise ValueError('invalid case coverage')
    return [x for x in expected if x not in completed or x in interrupted]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tier', choices=tuple(COUNTS), required=True)
    parser.add_argument('--plan-id', required=True)
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--existing', type=Path, help='JSON list of Plan fields')
    parser.add_argument('--due-at', help='Only display plans due by this timestamp')
    args = parser.parse_args(argv)
    try:
        plans = [] if args.existing is None else [Plan(**x) for x in json.loads(
            args.existing.read_text(encoding='utf-8'))]
        plans.append(Plan(args.plan_id, args.tier, args.start, args.end, args.live))
        plans = validate_plans(plans)
        if args.due_at:
            plans = due(plans, args.due_at)
        print(json.dumps([p.summary() for p in plans], sort_keys=True))
        return 0
    except (ValueError, TypeError, OSError):
        # Never echo untrusted input, file paths, or JSON content.
        print('{"error": "invalid or conflicting schedule"}')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
