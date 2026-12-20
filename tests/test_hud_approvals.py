from dataclasses import replace
import pytest
from cueglide.hud.policy import Policy, load_policy
from cueglide.hud.approvals import RuleStore
from cueglide.hud.audit import Audit


def action(**kw):
    return dict(dict(kind='click', app='msedge.exe', host='mail.google.com', target_label='Settings', keys='', risk='medium', source='uia', tier='unpermitted', verified=True), **kw)


def store(tmp_path, **kw):
    return RuleStore(tmp_path / 'rules.json', policy=kw.get('policy', Policy()), audit=Audit(tmp_path / 'audit'))


def test_roundtrip_scope_and_audit(tmp_path):
    s = store(tmp_path)
    r = s.add_from_action(action(text='NEVER STORE', secret_text='NEVER STORE'))
    assert 'NEVER STORE' not in s.path.read_text(encoding='utf-8')
    assert s.match(action(host='mail.google.com.evil.com')) is None
    assert s.match(action(host='MAIL.GOOGLE.COM', target_label='Ｓｅｔｔｉｎｇｓ'))['uses'] == 1
    assert s.audit.recent(1)[0]['rule_id'] == r['id']
    assert store(tmp_path).list()[0]['uses'] == 1
    s.set_enabled(r['id'], False)
    assert s.match(action()) is None
    s.set_enabled(r['id'], True)
    assert s.match(action())
    s.delete(r['id'])
    assert s.list() == []


@pytest.mark.parametrize('changes', [dict(tier='sensitive'), dict(tier='permitted'), dict(risk='high'), dict(source='vision'), dict(source='region'), dict(verified=False), dict(target_label='결제'), dict(target_label='Password'), dict(target_label='Submit'), dict(command=True), dict(paste_enter=True), dict(host='127.0.0.1'), dict(host='https://x.com'), dict(host='xn--bcher-kva.de'), dict(kind='press_keys', keys='ctrl+v+enter')])
def test_sensitive_never_remembered(tmp_path, changes):
    s = store(tmp_path)
    with pytest.raises((ValueError, PermissionError)):
        s.add_from_action(action(**changes))
    assert s.match(action(**changes)) is None


def test_policy_and_corruption(tmp_path):
    s = store(tmp_path)
    s.add_from_action(action())
    s.policy = replace(Policy(), allow_remembered_approvals=False)
    assert s.match(action()) is None
    with pytest.raises((ValueError, PermissionError)):
        s.add_from_action(action())
    s.path.write_text('{broken')
    with pytest.warns(RuntimeWarning):
        s = store(tmp_path)
    assert s.list() == []
    assert next(tmp_path.glob('*.corrupt')).read_text(encoding='utf-8') == '{broken'
    s.add_from_action(action())
    assert len(s.list()) == 1


def test_cap_and_copy(tmp_path):
    s = store(tmp_path)
    s.MAX_RULES = 2
    s.add_from_action(action(target_label='one'))
    s.add_from_action(action(target_label='two'))
    with pytest.raises((ValueError, PermissionError)):
        s.add_from_action(action(target_label='three'))
    rows = s.list()
    rows.clear()
    assert len(s.list()) == 2


def test_policy_schema(tmp_path):
    assert Policy().allow_remembered_approvals
    p = tmp_path / 'p'
    p.write_text('{"allow_remembered_approvals":false}')
    assert not load_policy([p]).allow_remembered_approvals
    p.write_text('{"allow_remembered_approvals":1}')
    with pytest.warns(RuntimeWarning):
        assert not load_policy([p]).allow_remembered_approvals



def test_binding_contract_and_unknown_ids(tmp_path):
    s = store(tmp_path)
    info = action()
    info.pop('verified')
    info.pop('risk')
    info['keys'] = None
    assert s.allowed
    summary = s.summarize(info)
    row = s.add_from_action(info)
    assert row['summary'] == summary and isinstance(row['created_at'], float)
    assert 'scope' not in row
    assert s.set_enabled(row['id'], False)['enabled'] is False
    with pytest.raises(KeyError):
        s.delete('missing')
    with pytest.raises(KeyError):
        s.set_enabled('missing', True)


def test_atomic_failure_keeps_memory_and_file(tmp_path, monkeypatch):
    import cueglide.hud.approvals as module
    s = store(tmp_path)
    row = s.add_from_action(action())
    before = s.path.read_bytes()
    def fail(*args):
        raise OSError('simulated')
    monkeypatch.setattr(module.os, 'replace', fail)
    with pytest.raises(OSError):
        s.set_enabled(row['id'], False)
    assert s.list()[0]['enabled'] and s.path.read_bytes() == before


def stats_store(tmp_path):
    from cueglide.hud.approvals import DecisionStats
    return DecisionStats(tmp_path / 'approval-decisions.json', Policy())


def test_stats_ranking_privacy_and_exact_host(tmp_path):
    import time
    s = stats_store(tmp_path)
    now = time.time() - 1
    for i in range(3):
        s.record(action(text='SECRET_TYPED', url='https://mail.google.com/private?secret=yes'), True, 'unpermitted', now - i)
    other = action(host='paypa1.com')
    assert s.count(s.key_for(other)) == 0
    for i in range(4):
        s.record(other, True, 'unpermitted', now - 100 - i)
    rows = s.suggestions()
    assert [r['approved_count'] for r in rows] == [4, 3]
    assert rows[0]['host'] == 'paypa1.com'
    assert 'SECRET_TYPED' not in s.path.read_text(encoding='utf-8') and '/private' not in s.path.read_text(encoding='utf-8')
    assert stats_store(tmp_path).count(s.key_for(action())) == 3
    assert s.action_for(rows[0]['key'])['host'] == 'paypa1.com'
    s.rule_store = store(tmp_path)
    s.rule_store.add_from_action(other)
    assert len(s.suggestions()) == 1


def test_stats_sensitive_denial_policy_dismiss(tmp_path, monkeypatch):
    import time
    import cueglide.hud.approvals as module
    s = stats_store(tmp_path)
    now = time.time()
    for _ in range(100):
        s.record(action(tier='sensitive'), True, 'sensitive', now)
    assert s.key_for(action(tier='sensitive')) is None
    assert not s.path.exists()
    for _ in range(3):
        s.record(action(), True, 'unpermitted', now)
    key = s.key_for(action())
    s.record(action(), False, 'unpermitted', now)
    assert s.suggestions() == []
    monkeypatch.setattr(module.time, 'time', lambda: now + 8 * 86400)
    assert s.suggestions()[0]['approved_count'] == 3
    s.dismiss(key)
    assert s.suggestions() == []
    with pytest.raises(KeyError):
        s.dismiss('missing')
    s.policy = replace(Policy(), force_ask=True)
    assert not s.allowed and s.suggestions() == [] and s.count(key) == 0
    s.policy = replace(Policy(), allow_remembered_approvals=False)
    assert not s.allowed


def test_stats_corrupt_and_atomic_failure(tmp_path, monkeypatch):
    import cueglide.hud.approvals as module
    s = stats_store(tmp_path)
    s.path.write_text('{bad')
    with pytest.warns(RuntimeWarning):
        s = stats_store(tmp_path)
    assert next(tmp_path.glob('*.corrupt')).read_text(encoding='utf-8') == '{bad'
    s.record(action(), True, 'unpermitted')
    before = s.path.read_bytes()
    def fail(*args):
        raise OSError('simulated')
    monkeypatch.setattr(module.os, 'replace', fail)
    with pytest.raises(OSError):
        s.record(action(), True, 'unpermitted')
    assert s.count(s.key_for(action())) == 1 and s.path.read_bytes() == before


def test_stats_window_and_recency(tmp_path, monkeypatch):
    import time
    import cueglide.hud.approvals as module
    s = stats_store(tmp_path)
    now = time.time()
    for _ in range(3):
        s.record(action(), True, 'unpermitted', now - 2 * 86400)
        s.record(action(host='new.example.com'), True, 'unpermitted', now - 1)
    assert s.suggestions()[0]['host'] == 'new.example.com'
    assert len(s.suggestions(window_days=1)) == 1
    monkeypatch.setattr(module.time, 'time', lambda: now + 31 * 86400)
    assert s.suggestions() == [] and s.count(s.key_for(action())) == 0



def test_stats_action_copy_accept_and_stale_key(tmp_path):
    s = stats_store(tmp_path)
    for _ in range(3):
        s.record(action(text='DO_NOT_STORE'), True, 'unpermitted')
    key = s.key_for(action())
    info = s.action_for(key)
    assert set(info) == {'kind', 'app', 'host', 'target_label', 'keys', 'tier', 'source'}
    info['host'] = 'evil.example.com'
    assert s.action_for(key)['host'] == 'mail.google.com'
    rules = store(tmp_path)
    rule = s.accept(key, rules)
    assert rule['host'] == 'mail.google.com' and rule['enabled']
    with pytest.raises(KeyError):
        s.action_for(key)
    with pytest.raises(KeyError):
        s.accept(key, rules)


def test_stats_accept_rechecks_policy_and_denial(tmp_path):
    s = stats_store(tmp_path)
    for _ in range(3):
        s.record(action(), True, 'unpermitted')
    key = s.key_for(action())
    rules = store(tmp_path, policy=replace(Policy(), force_ask=True))
    with pytest.raises(PermissionError):
        s.accept(key, rules)
    rules.policy = Policy()
    s.record(action(), False, 'unpermitted')
    with pytest.raises(KeyError):
        s.accept(key, rules)
    assert rules.list() == []

