import json
import os
import socket
from datetime import datetime
import pytest

from benchmark import schedule

from benchmark.schedule import Plan, due, live_lease, main, resume_cases, validate_plans


def plan(name='p1', tier='smoke', start='2026-12-20T10:00:00Z',
         end='2026-12-20T11:00:00Z', live=False):
    return Plan(name, tier, start, end, live)


@pytest.mark.parametrize('tier,count', [('smoke', 30), ('daily', 200), ('full', 1000)])
def test_tiers_are_only_plans(tier, count, monkeypatch):
    import subprocess
    import socket
    def forbidden(*args, **kwargs):
        pytest.fail('external action during planning')
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    summary = plan(tier=tier).summary()
    assert summary['manifest_cases'] == count
    assert summary['completed_cases'] == 0
    assert summary['executes_input'] is False
    assert summary['fixed_live_suite'] == (tier == 'full')


def test_overlap_and_adjacent():
    with pytest.raises(ValueError, match='overlapping'):
        validate_plans([plan(live=True), plan('p2', live=True)])
    assert len(validate_plans([plan(), plan('p2')])) == 2
    assert len(validate_plans([plan(live=True), plan('p2', start='2026-12-20T11:00:00Z',
                end='2026-12-20T12:00:00Z', live=True)])) == 2


def test_due_and_validation():
    assert due([plan()], '2026-12-21T00:00:00Z') == [plan()]
    assert not due([plan()], '2026-12-19T00:00:00Z')
    assert not due([plan()], '2026-12-21T00:00:00Z', ['p1'])
    with pytest.raises(ValueError):
        due([plan()], '2026-12-21T00:00:00Z', ['unknown'])
    with pytest.raises(ValueError):
        validate_plans([plan(), plan()])
    with pytest.raises(ValueError):
        plan(start='2026-12-20T10:00:00')


def test_lease_exclusion_and_release(tmp_path):
    path = tmp_path / 'live.lock'
    with live_lease(path, plan(live=True), 'run1') as lease:
        assert lease['plan_id'] == 'p1' and lease['run_id'] == 'run1'
        assert lease['pid'] == os.getpid()
        assert lease['host'] == socket.gethostname()
        assert datetime.fromisoformat(lease['started_ts']).utcoffset() is not None
        assert json.loads(path.read_text()) == lease
        assert schedule.stale_owner(lease) is False
        with pytest.raises(ValueError, match='already held'):
            with live_lease(path, plan('p2', live=True), 'run2'):
                pytest.fail('overlap accepted')
    assert not path.exists()


def test_interrupted_lease_blocks_until_operator_recovery(tmp_path):
    path = tmp_path / 'live.lock'
    with pytest.raises(RuntimeError):
        with live_lease(path, plan(live=True), 'run1'):
            raise RuntimeError('interrupted')
    assert path.exists()
    with pytest.raises(ValueError):
        with live_lease(path, plan(live=True), 'run2'):
            pass


def test_resume_requires_matching_provenance_and_restarts_case():
    provenance = dict.fromkeys(('head', 'fixture_hash', 'model_fingerprint'), 'a'*64)
    assert resume_cases(['a', 'b', 'c'], ['a', 'b'], provenance, provenance, ['b']) == ['b', 'c']
    for key in provenance:
        with pytest.raises(ValueError):
            resume_cases(['a'], ['a'], provenance, {**provenance, key: 'b'*64})
    with pytest.raises(ValueError):
        resume_cases(['a'], ['unknown'], provenance, provenance)


def test_cli_redacts_invalid_content(tmp_path, capsys):
    file = tmp_path / 'plans.json'
    file.write_text('{"secret":"do-not-echo"}')
    assert main(['--tier', 'full', '--plan-id', 'p1', '--start', '2026-12-20T10:00:00Z',
                 '--end', '2026-12-20T11:00:00Z', '--existing', str(file)]) == 2
    output = capsys.readouterr().out
    assert 'do-not-echo' not in output
    assert json.loads(output)['error']


def test_stale_diagnostic_never_steals(tmp_path, monkeypatch):
    path = tmp_path / 'live.lock'
    lease = {'pid': 123, 'host': socket.gethostname(),
             'started_ts': '2026-12-20T10:00:00Z'}
    path.write_text(json.dumps(lease))
    before = path.read_bytes()
    monkeypatch.setattr(schedule, '_pid_dead', lambda pid: pid == 123)
    assert schedule.stale_owner(lease) is True
    assert path.read_bytes() == before
    with pytest.raises(ValueError, match='already held'):
        with live_lease(path, plan(live=True), 'newrun'):
            pytest.fail('stale lease stolen')
    assert path.read_bytes() == before


@pytest.mark.parametrize('changes', [dict(host='remote'), dict(pid=True), dict(pid=0),
                                    dict(pid=-1), dict(pid='123'), dict(pid=2**40),
                                    dict(started_ts='invalid')])
def test_unknown_owner_not_reported_dead(changes, monkeypatch):
    lease = {'pid': 123, 'host': socket.gethostname(),
             'started_ts': '2026-12-20T10:00:00Z', **changes}
    def forbidden(pid):
        pytest.fail('invalid or remote PID queried')
    monkeypatch.setattr(schedule, '_pid_dead', forbidden)
    assert schedule.stale_owner(lease) is False


def test_permission_failure_and_legacy_are_unknown(monkeypatch):
    def denied(pid):
        raise PermissionError
    monkeypatch.setattr(schedule, '_pid_dead', denied)
    assert not schedule.stale_owner({'pid': 123, 'host': socket.gethostname(),
                                     'started_ts': '2026-12-20T10:00:00Z'})
    assert not schedule.stale_owner({})
    assert not schedule.stale_owner(None)
