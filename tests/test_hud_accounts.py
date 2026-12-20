import json
import os

import pytest

from cueglide.hud.accounts import AccountPool


@pytest.fixture
def setup_pool(tmp_path):
    now = [1800000000]
    pool = AccountPool(tmp_path, clock=lambda: now[0])
    a, b, c = [pool.add("claude", name, tmp_path / name) for name in "abc"]
    return pool, now, a, b, c


def test_stay_and_one_failover(setup_pool):
    pool, now, a, b, c = setup_pool
    assert pool.select("claude", "s") == a
    pool.record(a["id"], "rate_limited", "Retry-After: 120")
    assert pool.failover("claude", "s", a) == b
    pool.record(b["id"], "exhausted", {"error": {"resets_at": now[0] + 180}})
    assert pool.failover("claude", "s", b) is None
    assert pool.select("claude", "s") == c
    now[0] += 180
    assert pool.select("claude", "new") == c
    pool.record(c["id"], "server_error")
    assert pool.select("claude", "new") == a


def test_threshold_is_soft_and_pins_survive_order(setup_pool):
    pool, now, a, b, c = setup_pool
    pool.configure("first", 0.8)
    assert pool.select("claude", "old")["id"] == a["id"]
    pool.record(
        a["id"], "ok", {"five_hour": {"utilization": 100, "resets_at": now[0] + 30}}
    )
    assert pool.select("claude", "other") == b
    pool.reorder("claude", [c["id"], b["id"], a["id"]])
    assert pool.select("claude", "old")["id"] == a["id"]
    assert pool.select("claude", "third")["id"] == c["id"]
    pool.record(c["id"], "ok", {"5h": 80})
    pool.record(b["id"], "ok", {"7d": 90})
    assert pool.select("claude", "fourth")["id"] == c["id"]
    now[0] += 30
    assert pool.select("claude", "fifth")["id"] == a["id"]


def test_first_failure_penalty(setup_pool):
    pool, now, a, b, _c = setup_pool
    pool.configure("first")
    pool.record(a["id"], "server_error")
    now[0] += 59
    assert pool.select("claude", "s") == b
    now[0] += 1
    assert pool.select("claude", "new") == a
    assert pool.select("claude", "s") == b


def test_spread(setup_pool):
    pool, now, a, b, c = setup_pool
    pool.configure("spread")
    for row, delay in [(a, 6000), (b, 5000)]:
        pool.record(
            row["id"],
            "ok",
            {
                "rate_limits": {
                    "secondary": {
                        "used_percent": 30,
                        "window_minutes": 10080,
                        "resets_at": now[0] + delay,
                    }
                }
            },
        )
    assert [pool.select("claude", s) for s in "1123"] == [b, b, a, c]
    assert pool.select("claude", "4") == b
    now[0] += 3600
    assert pool.select("claude", "5") == b


def test_expiring_first(setup_pool):
    pool, now, _a, b, c = setup_pool
    pool.configure("expiring-first")
    pool.record(
        b["id"],
        "ok",
        {"5h": {"reset_at": now[0] + 1}, "7d": {"reset_at": now[0] + 3000}},
    )
    pool.record(c["id"], "ok", {"7d": {"reset_at": now[0] + 2000}})
    assert pool.select("claude", "one") == c
    now[0] += 2000
    assert pool.select("claude", "two") == b


@pytest.mark.parametrize(
    "raw",
    [
        "resets at 1800000120",
        "try again in 2 minutes",
        '{"error":{"resets_at":1800000120000}}',
        {"retry_after": 120},
        {"5h": {"used_percent": 100, "reset_at": 1800000120}},
        {"error": {"message": "reset at 2027-01-15T08:02:00Z"}},
    ],
)
def test_refusals(tmp_path, raw):
    now = [1800000000]
    pool = AccountPool(tmp_path, clock=lambda: now[0])
    a = pool.add("codex", "a", tmp_path / "x")
    pool.record(a["id"], "exhausted", raw)
    now[0] += 119
    assert pool.select("codex", "s") is None
    now[0] += 1
    assert pool.select("codex", "s") == a


def test_auth_login_and_isolation(tmp_path):
    pool = AccountPool(tmp_path)
    assert not pool.has_accounts("codex")
    a = pool.add("codex", "a", tmp_path / "user's data", plan="Plus")
    assert pool.select("claude", "s") is None
    assert pool.select("codex", "s") == a
    pool.record(a["id"], "auth_error", {"message": "discard_me"})
    pool = AccountPool(tmp_path)
    assert pool.has_accounts("codex") and pool.select("codex", "s") is None
    assert pool.snapshot()["accounts"][0]["needs_login"]
    command = pool.login_command(a)
    assert "CODEX_HOME" in command and "codex login" in command
    if os.name == "nt":
        assert "user''s data" in command
    pool.update(a["id"], enabled=True)
    assert pool.select("codex", "s") == a
    pool.record(a["id"], "ok", {"token": "discard_me", "5h": {"token": "discard_me"}})
    assert "discard_me" not in json.dumps(pool.snapshot()) + pool.path.read_text()
    pool.remove(a["id"])
    assert not pool.has_accounts("codex")


def test_atomic_validation_and_quarantine(setup_pool, tmp_path, monkeypatch):
    pool, _now, a, _b, _c = setup_pool
    saved = pool.path.read_bytes()
    with pytest.raises(ValueError):
        pool.add("codex", "duplicate", a["config_dir"])
    with pytest.raises(ValueError):
        pool.reorder("claude", [a["id"]] * 3)
    with pytest.raises(ValueError):
        pool.update(a["id"], token="discard_me")
    with pytest.raises(ValueError):
        pool.configure("first", 90)
    with monkeypatch.context() as m:

        def fail(*args):
            raise OSError

        m.setattr(os, "replace", fail)
        with pytest.raises(OSError):
            pool.remove(a["id"])
    assert pool.path.read_bytes() == saved and pool.select("claude", "s") == a
    assert not list(tmp_path.glob("*.tmp"))
    pool.path.write_bytes(b"{")
    assert not AccountPool(tmp_path).has_accounts("claude")
    assert next(tmp_path.glob("accounts.json.corrupt-*")).read_bytes() == b"{"


def test_late_success_does_not_reopen_refused_account(setup_pool):
    pool, now, a, b, _c = setup_pool
    pool.configure("first")
    pool.record(a["id"], "exhausted", "Retry-After: 120")
    pool.record(a["id"], "ok")
    assert pool.select("claude", "other") == b
    now[0] += 120
    assert pool.select("claude", "after") == a


def test_disable_and_reorder_are_persistent(setup_pool, tmp_path):
    pool, _now, a, b, c = setup_pool
    pool.configure("first", 0.75)
    pool.reorder("claude", [c["id"], b["id"], a["id"]])
    pool.update(c["id"], enabled=False)
    pool = AccountPool(tmp_path)
    assert pool.snapshot()["strategy"] == "first"
    assert pool.snapshot()["switch_threshold"] == 0.75
    assert pool.select("claude", "new")["id"] == b["id"]
    assert "claude auth login" in pool.login_command(a)
