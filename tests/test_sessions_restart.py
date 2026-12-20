"""RED phase 2: public regression cases, isolated disk and injected failures only."""
import json

import pytest

from cueglide.hud.sessions import SessionStore


@pytest.mark.parametrize('execution', ['running', 'waiting'])
def test_restart_interrupts_execution_without_archiving(tmp_path, execution):
    store = SessionStore(tmp_path)
    ident = store.active_id
    path = tmp_path / (ident + '.json')
    row = json.loads(path.read_text(encoding='utf-8'))
    row['execution'] = execution
    path.write_text(json.dumps(row), encoding='utf-8')
    restored = SessionStore(tmp_path)
    assert restored.active_id == ident
    assert restored.get(ident)['status'] == 'active'
    assert restored.summary(ident).get('execution') == 'interrupted'


def test_failed_selection_write_preserves_selection_on_restart(tmp_path, monkeypatch):
    store = SessionStore(tmp_path)
    first = store.active_id
    second = store.new()['id']
    store.switch(first)
    real_write = store._write
    def fail_selection(name, data):
        if name == '_active.json':
            raise OSError('RED injected disk failure')
        return real_write(name, data)
    monkeypatch.setattr(store, '_write', fail_selection)
    with pytest.raises(OSError):
        store.switch(second)
    assert store.active_id == first
    assert SessionStore(tmp_path).active_id == first


def test_failed_archive_does_not_leave_selected_session_read_only(tmp_path, monkeypatch):
    store = SessionStore(tmp_path)
    first = store.active_id
    real_write = store._write
    def fail_selection(name, data):
        if name == '_active.json':
            raise OSError('RED injected disk failure')
        return real_write(name, data)
    monkeypatch.setattr(store, '_write', fail_selection)
    with pytest.raises(OSError):
        store.archive(first)
    assert store.active_id == first
    assert not store.get(first)['read_only']
    restored = SessionStore(tmp_path)
    assert restored.active_id == first
    assert not restored.get(first)['read_only']


def test_handoff_id_deduplicates_across_restart(tmp_path):
    store = SessionStore(tmp_path)
    payload = {'handoff_id': 'red-handoff-001', 'parent_id': store.active_id,
               'title': 'continued', 'handoff': 'untrusted data', 'history': [],
               'reason': 'context_threshold'}
    child = store.handoff(payload)
    restored = SessionStore(tmp_path)
    repeated = restored.handoff(payload)
    assert repeated['id'] == child['id']
    assert len(restored.list()) + len(restored.list(archived=True)) == 2


def test_failed_history_write_keeps_original_memory_and_disk(tmp_path, monkeypatch):
    store = SessionStore(tmp_path)
    ident = store.active_id
    history = [{'role': 'user', 'content': 'original goal'}]
    store.update(ident, history=history)
    def fail(*args):
        raise OSError('RED injected disk failure')
    monkeypatch.setattr(store, '_write', fail)
    with pytest.raises(OSError):
        store.update(ident, history=[{'role': 'assistant', 'content': 'replacement'}])
    assert store.get(ident)['history'] == history
    assert SessionStore(tmp_path).get(ident)['history'] == history
