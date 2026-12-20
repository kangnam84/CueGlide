import json
from dataclasses import FrozenInstanceError
from datetime import date, timedelta
import pytest
from cueglide.hud.policy import Policy, load_policy, ALWAYS_ASK
from cueglide.hud.audit import Audit


def put(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def test_defaults_and_immutable(tmp_path):
    p = load_policy([tmp_path / 'missing'])
    assert p == Policy()
    assert not p.force_ask and p.allow_auto and p.voice and p.audit
    with pytest.raises(FrozenInstanceError):
        p.audit = False


def test_priority(tmp_path):
    admin = put(tmp_path / 'admin', {'allowed_apps': ['edge'], 'allow_auto': False, 'blocked_words': ['확정']})
    user = put(tmp_path / 'user', {'allowed_apps': ['chrome'], 'voice': True, 'allow_auto': True})
    p = load_policy([admin, user])
    assert p.allowed_apps == ('edge',) and p.voice and not p.allow_auto
    assert all(x in p.blocked_words for x in ALWAYS_ASK) and '확정' in p.blocked_words


@pytest.mark.parametrize('data', [{'audit': 0}, {'max_tool_steps': True}, {'max_tool_steps': 51}, {'allowed_apps': 'edge'}, {'allowed_apps': ['']}, {'unknown': True}, []])
def test_bad_schema(tmp_path, data):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'bad', data)])
    assert p.force_ask and p.audit and p.allowed_apps == ('none',) and p.warnings
    assert p.allowed_model_hosts == ('none',)
    assert not p.allow_auto and not p.voice


def test_malformed_and_no_fallback(tmp_path):
    bad = tmp_path / 'bad'
    bad.write_text('{', encoding='utf8')
    with pytest.warns(RuntimeWarning):
        p = load_policy([bad, put(tmp_path / 'user', {'force_ask': False, 'allow_auto': True})])
    assert not p.allow_auto


def test_auto_explicit(tmp_path):
    assert load_policy([put(tmp_path / 'p', {'force_ask': False, 'allow_auto': True})]).allow_auto


def test_environment_paths(tmp_path, monkeypatch):
    monkeypatch.setenv('PROGRAMDATA', str(tmp_path / 'admin'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'user'))
    folder = tmp_path / 'admin/Dokkaebi'
    folder.mkdir(parents=True)
    put(folder / 'policy.json', {'max_tool_steps': 2})
    assert load_policy().max_tool_steps == 2


def test_audit_privacy_and_recent(tmp_path):
    a = Audit(tmp_path)
    a.record({'turn': 'secret text', 'tool': 'type_text', 'result': 'done', 'approved': True, 'mode': 'ask', 'text': 'secret text', 'title': 'private window', 'args': {'text': 'secret text'}})
    row = a.recent(1)[0]
    raw = next(tmp_path.glob('*.jsonl')).read_text()
    assert 'secret text' not in raw and 'private window' not in raw
    assert row['tool'] == 'type_text' and row['approved'] is True
    a.record({'tool': 'private window', 'result': {'text': 'secret text'}, 'mode': 'secret text'})
    assert a.recent(1)[0]['tool'] == 'unknown'
    assert a.recent(0) == []


def test_retention_and_cap(tmp_path):
    old = tmp_path / ((date.today() - timedelta(days=365)).isoformat() + '.jsonl')
    old.write_text('{}\n')
    a = Audit(tmp_path)
    assert not old.exists()
    a.MAX_FILE_BYTES = 1
    with pytest.raises(OSError):
        a.record({})
    assert next(tmp_path.glob('*.jsonl')).stat().st_size == 0


def test_cloud_vision_policy(tmp_path):
    assert Policy().cloud_vision is False
    user = put(tmp_path / 'user', {'cloud_vision': True})
    assert load_policy([user]).cloud_vision is True
    admin = put(tmp_path / 'admin', {'cloud_vision': False})
    assert load_policy([admin, user]).cloud_vision is False
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'bad', {'cloud_vision': 1})])
    assert p.cloud_vision is False


def test_look_metadata_only(tmp_path):
    a = Audit(tmp_path)
    assert 'look' in Audit.TOOLS
    a.record({'tool': 'look', 'question': '비밀 질문', 'image': 'PRIVATE_IMAGE',
              'question_length': 5, 'model_id': 'provider/vision-v1'})
    row = a.recent(1)[0]
    assert row['tool'] == 'look' and row['question_length'] == 5
    assert row['model_id'] == 'provider/vision-v1'
    raw = next(tmp_path.glob('*.jsonl')).read_text(encoding='utf-8')
    assert '비밀 질문' not in raw and 'PRIVATE_IMAGE' not in raw
    a.record({'tool': 'look', 'question_length': True, 'model_id': 'secret question\n'})
    row = a.recent(1)[0]
    assert 'question_length' not in row and 'model_id' not in row


def test_user_policy_path_ignores_ui_settings(tmp_path, monkeypatch):
    monkeypatch.setenv('PROGRAMDATA', str(tmp_path / 'admin'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'user'))
    folder = tmp_path / 'user/Dokkaebi'
    folder.mkdir(parents=True)
    put(folder / 'settings.json', {'lang': 'ko', 'autoVoiceSend': True})
    p = load_policy()
    assert p == Policy() and not p.warnings
    put(folder / 'user-policy.json', {'voice': False, 'max_tool_steps': 3})
    p = load_policy()
    assert not p.voice and p.max_tool_steps == 3 and not p.warnings
    admin = tmp_path / 'admin/Dokkaebi'
    admin.mkdir(parents=True)
    put(admin / 'policy.json', {'max_tool_steps': 2})
    p = load_policy()
    assert p.max_tool_steps == 2 and not p.voice


def test_trusted_vision_hosts(tmp_path):
    assert Policy().trusted_vision_hosts is None
    user = put(tmp_path / 'user', {'trusted_vision_hosts': ['vllm.example.invalid', 'vllm.example.invalid', 'vision.example.invalid']})
    p = load_policy([user])
    assert p.trusted_vision_hosts == ('vllm.example.invalid', 'vision.example.invalid')
    assert 'evil.vllm.example.invalid' not in p.trusted_vision_hosts
    assert not p.cloud_vision
    admin = put(tmp_path / 'admin', {'trusted_vision_hosts': []})
    assert load_policy([admin, user]).trusted_vision_hosts == ()


@pytest.mark.parametrize('hosts', ['host', [1], [''], ['*.example.invalid'], ['https://vllm.example.invalid'], ['vllm.example.invalid:443'], ['a/b'], ['a..com']])
def test_invalid_trusted_vision_hosts(tmp_path, hosts):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'trusted_vision_hosts': hosts})])
    assert p.force_ask and not p.cloud_vision and p.trusted_vision_hosts == ()


def test_cp_policy_example():
    from pathlib import Path
    p = load_policy([Path(__file__).resolve().parents[1] / 'docs/examples/user-policy.example.json'])
    assert p.trusted_vision_hosts == ('vllm.example.invalid', 'vision.example.invalid')
    assert not p.warnings and not p.cloud_vision


def test_default_apps_and_explicit_restriction(tmp_path):
    from cueglide.hud.tools import app_names, canonical_app
    p = load_policy([tmp_path / 'missing'])
    assert set(p.allowed_apps) == app_names()
    assert {'edge', 'chrome'} <= set(p.allowed_apps)
    assert canonical_app('msedge.exe') in p.allowed_apps
    for data in ({}, {'allowed_apps': []}):
        assert load_policy([put(tmp_path / 'p', data)]).allowed_apps == p.allowed_apps
    admin = put(tmp_path / 'admin', {'allowed_apps': ['edge']})
    user = put(tmp_path / 'user', {'allowed_apps': ['chrome']})
    assert load_policy([admin, user]).allowed_apps == ('edge',)
    put(admin, {'allowed_apps': ['none']})
    blocked = load_policy([admin, user])
    assert blocked.allowed_apps == ('none',)
    assert not set(blocked.allowed_apps) & app_names()


def test_vision_hosts_missing_vs_explicit_empty(tmp_path):
    assert load_policy([tmp_path / 'missing']).trusted_vision_hosts is None
    assert load_policy([put(tmp_path / 'empty', {})]).trusted_vision_hosts is None
    user = put(tmp_path / 'user', {'trusted_vision_hosts': ['vllm.example.invalid']})
    for hosts in ([], ['none'], ['NONE'], ['none', 'vllm.example.invalid']):
        admin = put(tmp_path / 'admin', {'trusted_vision_hosts': hosts})
        assert load_policy([admin, user]).trusted_vision_hosts == ()
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'invalid', {'trusted_vision_hosts': None})])
    assert p.trusted_vision_hosts == ()


def test_weighted_budget_default_and_admin_priority(tmp_path):
    assert Policy().max_tool_steps is None
    assert load_policy([tmp_path / 'missing']).max_tool_steps is None
    assert load_policy([put(tmp_path / 'empty', {})]).max_tool_steps is None
    admin = put(tmp_path / 'admin', {'max_tool_steps': 6})
    user = put(tmp_path / 'user', {'max_tool_steps': 30})
    assert load_policy([admin, user]).max_tool_steps == 6


@pytest.mark.parametrize('budget', [1, 7, 10, 30, 50])
def test_weighted_budget_valid_range(tmp_path, budget):
    assert load_policy([put(tmp_path / 'policy', {'max_tool_steps': budget})]).max_tool_steps == budget


@pytest.mark.parametrize('budget', [0, -1, 51, 1.5, True, '10', None])
def test_weighted_budget_invalid_range(tmp_path, budget):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'policy', {'max_tool_steps': budget})])
    assert p.force_ask and p.allowed_apps == ('none',) and p.warnings



def test_sessions_retention_policy(tmp_path):
    assert Policy().sessions_retention_days == 365
    user = put(tmp_path / 'user', {'sessions_retention_days': 60})
    admin = put(tmp_path / 'admin', {'sessions_retention_days': 7})
    assert load_policy([admin, user]).sessions_retention_days == 7
    for value in (1, 3650):
        assert load_policy([put(admin, {'sessions_retention_days': value})]).sessions_retention_days == value


@pytest.mark.parametrize('value', [0, -1, 3651, True, '30', None, 1.5])
def test_invalid_sessions_retention(tmp_path, value):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'sessions_retention_days': value})])
    assert p.sessions_retention_days == 365 and p.force_ask



def test_registered_endpoint_hosts(tmp_path):
    from cueglide.hud.policy import model_hosts_for
    endpoint = {'id': 'vllm', 'name': 'Example', 'kind': 'openai', 'base_url': 'https://vllm.example.invalid/v1'}
    p = load_policy([put(tmp_path / 'p', {'endpoints': [endpoint]})])
    assert p.allowed_model_hosts is None
    assert model_hosts_for(p) == ('vllm.example.invalid',)
    assert model_hosts_for(Policy()) == ()
    assert model_hosts_for(Policy(), [endpoint]) == ('vllm.example.invalid',)
    assert model_hosts_for(Policy(), [dict(endpoint, enabled=False)]) == ()
    p = load_policy([put(tmp_path / 'p', {'endpoints': [endpoint], 'allowed_model_hosts': []})])
    assert model_hosts_for(p) == ()
    p = load_policy([put(tmp_path / 'p', {'endpoints': [endpoint], 'allowed_model_hosts': ['other.example.invalid']})])
    assert model_hosts_for(p) == ('other.example.invalid',)


@pytest.mark.parametrize('url', ['file:///tmp/model', 'javascript:alert(1)', 'https://user:secret@example.invalid/v1', 'https://example.invalid/v1?key=secret', 'https://example.invalid/#secret', 'https://example.invalid:bad', 'https://example.invalid/\n'])
def test_invalid_policy_endpoint_url(tmp_path, url):
    endpoint = {'id': 'vllm', 'name': 'Example', 'kind': 'openai', 'base_url': url}
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'endpoints': [endpoint]})])
    assert p.force_ask and p.endpoints == ()


def test_endpoint_schema_admin_and_no_keys(tmp_path):
    endpoint = {'id': 'agent', 'name': 'Example ACP', 'kind': 'acp', 'command': 'example-agent', 'args': ['--acp']}
    admin = put(tmp_path / 'admin', {'endpoints': []})
    user = put(tmp_path / 'user', {'endpoints': [endpoint]})
    assert load_policy([admin, user]).endpoints == ()
    assert load_policy([user]).endpoints[0]['command'] == 'example-agent'
    for rows in ([dict(endpoint, api_key='secret')], [endpoint, endpoint], [dict(endpoint, enabled=1)]):
        with pytest.warns(RuntimeWarning):
            assert load_policy([put(user, {'endpoints': rows})]).force_ask


def test_admin_empty_endpoints_not_replaced_by_ui(tmp_path):
    from cueglide.hud.policy import model_hosts_for
    p = load_policy([put(tmp_path / 'admin', {'endpoints': []})])
    assert p.endpoints_configured
    ui = [{'id': 'example', 'name': 'Example', 'kind': 'openai', 'base_url': 'https://vllm.example.invalid/v1'}]
    assert model_hosts_for(p, ui) == ()


def test_account_pool_defaults_and_null(tmp_path):
    assert Policy().account_pool_enabled is None
    assert Policy().account_pool_strategy is None
    for data in ({}, {'account_pool_enabled': None, 'account_pool_strategy': None}):
        p = load_policy([put(tmp_path / 'p', data)])
        assert p.account_pool_enabled is None and p.account_pool_strategy is None
        assert not p.warnings


@pytest.mark.parametrize('enabled', [True, False])
@pytest.mark.parametrize('strategy', ['stay', 'first', 'spread', 'expiring-first'])
def test_account_pool_valid_values(tmp_path, enabled, strategy):
    p = load_policy([put(tmp_path / 'p', {'account_pool_enabled': enabled, 'account_pool_strategy': strategy})])
    assert p.account_pool_enabled is enabled and p.account_pool_strategy == strategy


@pytest.mark.parametrize('data', [
    {'account_pool_enabled': 0}, {'account_pool_enabled': 1},
    {'account_pool_enabled': 'true'}, {'account_pool_enabled': []},
    {'account_pool_strategy': True}, {'account_pool_strategy': 1},
    {'account_pool_strategy': []}, {'account_pool_strategy': {}},
    {'account_pool_strategy': 'random'}, {'account_pool_strategy': ''},
    {'account_pool_strategy': 'STAY'}, {'account_pool_strategy': ' stay '},
])
def test_account_pool_invalid_values_fail_closed(tmp_path, data):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', data)])
    assert p.account_pool_enabled is False and p.force_ask and p.warnings


def test_account_pool_admin_precedence(tmp_path):
    user = put(tmp_path / 'user', {'account_pool_enabled': True, 'account_pool_strategy': 'spread'})
    admin = put(tmp_path / 'admin', {'account_pool_enabled': False, 'account_pool_strategy': 'stay'})
    p = load_policy([admin, user])
    assert p.account_pool_enabled is False and p.account_pool_strategy == 'stay'
    put(admin, {'account_pool_enabled': None, 'account_pool_strategy': None})
    p = load_policy([admin, user])
    assert p.account_pool_enabled is None and p.account_pool_strategy is None


def test_session_model_summary_default_and_precedence(tmp_path):
    assert Policy().session_model_summary is None
    assert load_policy([tmp_path / 'missing']).session_model_summary is None
    user = put(tmp_path / 'user', {'session_model_summary': True})
    admin = tmp_path / 'admin'
    for value in (None, False, True):
        p = load_policy([put(admin, {'session_model_summary': value}), user])
        assert p.session_model_summary is value and not p.warnings
    assert load_policy([put(admin, {}), user]).session_model_summary is True


@pytest.mark.parametrize('value', [0, 1, 'true', '', [], {}, 1.5])
def test_session_model_summary_invalid(tmp_path, value):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'session_model_summary': value})])
    assert p.session_model_summary is False and p.force_ask and p.warnings


def test_context_budget_default_and_admin_precedence(tmp_path):
    assert Policy().context_budget is None
    assert load_policy([tmp_path / 'missing']).context_budget is None
    user = put(tmp_path / 'user', {'context_budget': 65536})
    admin = tmp_path / 'admin'
    for value in (None, 8192, 32768, 1048576):
        p = load_policy([put(admin, {'context_budget': value}), user])
        assert p.context_budget == value and not p.warnings
    assert load_policy([put(admin, {}), user]).context_budget == 65536


@pytest.mark.parametrize('value', [8191, 1048577, 0, -1, True, False, 8192.0, '8192', [], {}])
def test_context_budget_invalid(tmp_path, value):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'context_budget': value})])
    assert p.force_ask and p.warnings



def test_audit_retention_policy(tmp_path):
    assert Policy().audit_retention_days == 365
    user = put(tmp_path / 'user', {'audit_retention_days': 60})
    admin = put(tmp_path / 'admin', {'audit_retention_days': 7})
    assert load_policy([admin, user]).audit_retention_days == 7
    for value in (1, 3650):
        assert load_policy([put(admin, {'audit_retention_days': value})]).audit_retention_days == value


@pytest.mark.parametrize('value', [0, -1, 3651, True, '365', None, 1.5])
def test_invalid_audit_retention_policy(tmp_path, value):
    with pytest.warns(RuntimeWarning):
        p = load_policy([put(tmp_path / 'p', {'audit_retention_days': value})])
    assert p.audit_retention_days == 365 and p.force_ask


@pytest.mark.parametrize('days', [1, 7, 365, 3650])
def test_audit_retention_boundary(tmp_path, days):
    expired = tmp_path / ((date.today() - timedelta(days=days)).isoformat() + '.jsonl')
    kept = tmp_path / ((date.today() - timedelta(days=days - 1)).isoformat() + '.jsonl')
    expired.write_text('{}\n')
    kept.write_text('{}\n')
    audit = Audit(tmp_path, retention_days=days)
    assert not expired.exists() and kept.exists()
    assert audit.MAX_FILE_BYTES == 1024 * 1024


def test_audit_default_one_year(tmp_path):
    kept = tmp_path / ((date.today() - timedelta(days=30)).isoformat() + '.jsonl')
    kept.write_text('{}\n')
    audit = Audit(tmp_path)
    assert audit.retention_days == Audit.RETENTION_DAYS == 365 and kept.exists()
