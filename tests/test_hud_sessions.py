import json
import pytest
from cueglide.hud.sessions import SessionStore


def test_roundtrip_masking_and_handoff(tmp_path):
    store = SessionStore(tmp_path, mask=lambda value: value.replace('synthetic-secret', '[MASKED]'))
    original = store.active_id
    store.update(original, history=[{'role': 'user', 'content': 'synthetic-secret password=foo 4111 1111 1111 1111'}])
    payload = {'parent_id': original, 'title': 'continued', 'handoff': 'data only', 'history': [{'role':'assistant','content':'summary'}]}
    child = store.handoff(payload)
    assert child['parent_id'] == original and store.get(original)['read_only']
    assert store.active_id == child['id']
    with pytest.raises(PermissionError): store.switch(original)
    restored = SessionStore(tmp_path)
    assert restored.active_id == child['id']
    raw = ''.join(path.read_text() for path in tmp_path.glob('*.json'))
    for secret in ('synthetic-secret', 'password=foo', '4111 1111 1111 1111'):
        assert secret not in raw


def test_retention_archived_only_on_startup_and_archive(tmp_path):
    now = [10000000]
    store = SessionStore(tmp_path, retention_days=30, clock=lambda: now[0])
    old = store.active_id
    store.archive(old)
    active = store.active_id
    now[0] += 31 * 86400
    restored = SessionStore(tmp_path, retention_days=30, clock=lambda: now[0])
    assert old not in restored.rows and active in restored.rows
    archived = restored.new()['id']; restored.archive(archived)
    now[0] += 31 * 86400
    other = restored.new()['id']; restored.archive(other)
    assert archived not in restored.rows and restored.active_id in restored.rows


def test_corrupt_quarantine_and_paths(tmp_path):
    ident = 'a' * 32
    (tmp_path / (ident + '.json')).write_text('{bad')
    store = SessionStore(tmp_path)
    assert list(tmp_path.glob('*.corrupt-*'))
    with pytest.raises(KeyError): store.get('../escape')
    with pytest.raises(ValueError): store.update(store.active_id, title='')


def test_atomic_failure_preserves_selected_session(tmp_path, monkeypatch):
    store = SessionStore(tmp_path)
    original = store.active_id
    second = store.new()['id']
    store.switch(original)
    monkeypatch.setattr(store, '_write', lambda *args: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError): store.switch(second)
    assert store.active_id == original


def test_archive_write_failure_restores_selection(tmp_path,monkeypatch):
    store=SessionStore(tmp_path)
    first=store.active_id
    write=store._write
    def failing(name,data):
        if name==first+'.json' and data.get('status')=='archived': raise OSError('disk full')
        return write(name,data)
    monkeypatch.setattr(store,'_write',failing)
    with pytest.raises(OSError): store.archive(first)
    assert store.active_id==first and not store.get(first)['read_only']


def test_default_one_year_retention_preserves_active(tmp_path):
    now = [100000000]
    store = SessionStore(tmp_path, clock=lambda: now[0])
    assert store.retention_days == 365
    archived = store.active_id
    store.archive(archived)
    active = store.active_id
    now[0] += 31 * 86400
    restored = SessionStore(tmp_path, clock=lambda: now[0])
    assert archived in restored.rows and active in restored.rows
    now[0] += 335 * 86400
    restored = SessionStore(tmp_path, clock=lambda: now[0])
    assert archived not in restored.rows and active in restored.rows
