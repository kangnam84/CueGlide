"""Local routing for CLI subscriptions. Never open the CLI's config files."""

import json
import math
import os
import re
import shlex
import tempfile
import time
from collections import defaultdict, deque
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

_PROVIDERS = ("claude", "codex")
_STRATEGIES = ("stay", "first", "spread", "expiring-first")
_OUTCOMES = ("ok", "rate_limited", "exhausted", "auth_error", "server_error")


def _number(value):
    try:
        n = float(value)
        if not isinstance(value, bool) and math.isfinite(n):
            return n
    except (TypeError, ValueError, OverflowError):
        pass


def _reset(value, now):
    n = _number(value)
    if n is None and isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo:
                n = dt.timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    if n is not None:
        if n > 1e12:
            n /= 1000
        if now < n < 253402300800:
            return n


def _observation(raw, now):
    """Allowlist numeric observations only. Never retain CLI output."""
    windows = {}
    deadline = None

    def read(data, depth=0):
        nonlocal deadline
        if depth > 6:
            return
        if isinstance(data, str):
            data = data[:65536]
            if data.lstrip().startswith("{"):
                try:
                    return read(json.loads(data), depth + 1)
                except (ValueError, RecursionError):
                    pass
            match = re.search(r"(?i)\bresets?(?:[ _-]at)?[:= ]+([\dT:Z.+-]+)", data)
            if match:
                deadline = _reset(match[1], now) or deadline
            retry = re.search(
                r"(?i)\b(?:retry[- ]after|try again in|resets? in)[:= ]+(\d+(?:\.\d+)?)\s*([smhd]?)",
                data,
            )
            if retry:
                delay = float(retry[1]) * {"m": 60, "h": 3600, "d": 86400}.get(
                    retry[2].lower(), 1
                )
                deadline = _reset(now + delay, now) or deadline
            return
        if not isinstance(data, dict):
            return
        for key in (
            "error",
            "message",
            "usage",
            "rate_limits",
            "rate_limit",
            "windows",
        ):
            read(data.get(key), depth + 1)
        for key in ("reset_at", "resets_at", "resetAt"):
            deadline = _reset(data.get(key), now) or deadline
        for key in ("retry_after", "retry_after_seconds", "resets_in_seconds"):
            seconds = _number(data.get(key))
            if seconds is not None:
                deadline = _reset(now + seconds, now) or deadline
        for key, name in [
            ("5h", "5h"),
            ("five_hour", "5h"),
            ("primary", "5h"),
            ("7d", "7d"),
            ("seven_day", "7d"),
            ("secondary", "7d"),
        ]:
            if key not in data:
                continue
            item = data[key]
            if not isinstance(item, dict):
                item = {"used_percent": item}
            minutes = item.get("window_minutes")
            if minutes is not None:
                name = {300: "5h", 10080: "7d"}.get(_number(minutes))
                if not name:
                    continue
            used = _number(
                item.get("used_percent", item.get("utilization", item.get("percent")))
            )
            stamp = item.get("reset_at", item.get("resets_at"))
            reset = _reset(stamp, now)
            if stamp is not None and reset is None:
                continue
            if used is not None and not 0 <= used <= 100:
                used = None
            if reset or used is not None:
                windows[name] = {"used_percent": used, "reset_at": reset}

    read(raw)
    return windows, deadline


def _validate(state):
    if not isinstance(state, dict) or set(state) != {
        "accounts",
        "strategy",
        "switch_threshold",
    }:
        raise ValueError("invalid pool")
    threshold = state["switch_threshold"]
    if (
        state["strategy"] not in _STRATEGIES
        or type(threshold) not in (int, float)
        or not 0 < threshold <= 1
        or not isinstance(state["accounts"], list)
    ):
        raise ValueError("invalid routing settings")
    ids, paths = set(), set()
    for a in state["accounts"]:
        if not isinstance(a, dict) or set(a) != {
            "id",
            "provider",
            "config_dir",
            "label",
            "plan",
            "priority",
            "enabled",
            "needs_login",
        }:
            raise ValueError("invalid account fields")
        for value in (
            a["id"],
            a["label"],
            a["config_dir"],
            a["plan"] if a["plan"] is not None else "-",
        ):
            if (
                not isinstance(value, str)
                or not value.strip()
                or not value.isprintable()
            ):
                raise ValueError("invalid account text")
        path = os.path.normcase(os.path.normpath(a["config_dir"]))
        if (
            a["provider"] not in _PROVIDERS
            or not os.path.isabs(path)
            or type(a["enabled"]) is not bool
            or type(a["needs_login"]) is not bool
            or a["enabled"]
            and a["needs_login"]
            or type(a["priority"]) is not int
            or a["priority"] < 0
            or a["id"] in ids
            or path in paths
        ):
            raise ValueError("invalid or duplicate account")
        ids.add(a["id"])
        paths.add(path)


def login_command(account):
    provider = account["provider"]
    env, command = {
        "claude": ("CLAUDE_CONFIG_DIR", "claude auth login"),
        "codex": ("CODEX_HOME", "codex login"),
    }[provider]
    path = account["config_dir"]
    if os.name == "nt":
        # Escape PowerShell's typographic single quotes as well as ASCII.
        quoted = re.sub("['‘’‚‛]", lambda m: m[0] * 2, path)
        return (
            f"& {{ $old = $env:{env}; try {{ $env:{env} = '{quoted}'; {command} }}"
            f" finally {{ $env:{env} = $old }} }}"
        )
    return f"{env}={shlex.quote(path)} {command}"


class AccountPool:
    """Share one instance per HUD. select starts one request per provider/session."""

    def __init__(self, settings_dir=None, *, clock=time.time):
        base = (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
            / "Dokkaebi"
        )
        self.path = Path(settings_dir or base) / "accounts.json"
        self._clock = clock
        self._lock = RLock()
        self._pins = {}
        self._pending = {}
        self._active = {}
        self._history = defaultdict(deque)
        self._observed = {}
        self._state = {"accounts": [], "strategy": "stay", "switch_threshold": 0.9}
        try:
            state = json.loads(self.path.read_text(encoding="utf-8-sig"))
            _validate(state)
            self._state = state
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError):
            self.path.rename(
                self.path.with_name(f"accounts.json.corrupt-{uuid4().hex}")
            )

    def _commit(self, state):
        _validate(state)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
            self._state = state
        finally:
            Path(name).unlink(missing_ok=True)

    def _ordered(self, provider):
        if provider not in _PROVIDERS:
            raise ValueError("unknown provider")
        return sorted(
            (a for a in self._state["accounts"] if a["provider"] == provider),
            key=lambda a: a["priority"],
        )

    def _get(self, account_id):
        for a in self._state["accounts"]:
            if a["id"] == account_id:
                return a
        raise KeyError(account_id)

    def has_accounts(self, provider):
        with self._lock:
            return bool(self._ordered(provider))

    def configure(self, strategy=None, switch_threshold=None):
        with self._lock:
            state = self._state.copy()
            if strategy is not None:
                state["strategy"] = strategy
            if switch_threshold is not None:
                state["switch_threshold"] = switch_threshold
            self._commit(state)

    def add(
        self, provider, label, config_dir, *, enabled=True, priority=None, plan=None
    ):
        with self._lock:
            if priority is None:
                priority = (
                    max((a["priority"] for a in self._ordered(provider)), default=0) + 1
                )
            a = {
                "id": uuid4().hex,
                "provider": provider,
                "label": label,
                "config_dir": os.fspath(config_dir),
                "enabled": enabled,
                "priority": priority,
                "plan": plan,
                "needs_login": False,
            }
            self._commit(dict(self._state, accounts=[*self._state["accounts"], a]))
            return a.copy()

    def _forget(self, account_id):
        for mapping in (self._pins, self._pending):
            for key in list(mapping):
                if mapping[key] == account_id:
                    del mapping[key]

    def update(self, account_id, **changes):
        if changes.keys() - {"label", "enabled", "priority", "plan"}:
            raise ValueError("unsupported account change")
        with self._lock:
            a = self._get(account_id)
            if changes.get("enabled") is True:
                changes["needs_login"] = False
            updated = dict(a, **changes)
            self._commit(
                dict(
                    self._state,
                    accounts=[
                        updated if row is a else row for row in self._state["accounts"]
                    ],
                )
            )
            if not updated["enabled"]:
                self._forget(account_id)
            return updated.copy()

    def remove(self, account_id):
        with self._lock:
            a = self._get(account_id)
            self._commit(
                dict(
                    self._state,
                    accounts=[row for row in self._state["accounts"] if row is not a],
                )
            )
            self._forget(account_id)
            self._observed.pop(account_id, None)
            self._history.pop(account_id, None)

    def reorder(self, provider, ids):
        with self._lock:
            rows = self._ordered(provider)
            if len(ids) != len(rows) or set(ids) != {a["id"] for a in rows}:
                raise ValueError("expected every provider account exactly once")
            state = deepcopy(self._state)
            for a in state["accounts"]:
                if a["provider"] == provider:
                    a["priority"] = ids.index(a["id"]) + 1
            self._commit(state)

    def login_command(self, account):
        with self._lock:
            return login_command(
                self._get(account["id"] if isinstance(account, dict) else account)
            )

    def _status(self, aid, now):
        obs = self._observed.setdefault(
            aid, {"windows": {}, "outcome": None, "retry_at": None}
        )
        obs["windows"] = {
            k: v
            for k, v in obs["windows"].items()
            if v["reset_at"] is None or v["reset_at"] > now
        }
        if obs["retry_at"] is not None and obs["retry_at"] <= now:
            obs.update(retry_at=None, outcome=None)
        return obs

    def snapshot(self):
        with self._lock:
            now = self._clock()
            rows = [
                dict(a, **self._status(a["id"], now))
                for p in _PROVIDERS
                for a in self._ordered(p)
            ]
            for row in rows:
                if row["needs_login"]:
                    row["outcome"] = "auth_error"
            return deepcopy(dict(self._state, accounts=rows))

    def record(self, account_id, outcome, windows=None):
        if outcome not in _OUTCOMES:
            raise ValueError("unknown outcome")
        with self._lock:
            if not any(a["id"] == account_id for a in self._state["accounts"]):
                return  # removed while a CLI was running
            now = self._clock()
            usage, deadline = _observation(windows, now)
            obs = self._status(account_id, now)
            obs["windows"].update(usage)
            if outcome == "auth_error":
                return self._mark_login(account_id)
            # A concurrent request may finish after a provider refusal.
            if obs["outcome"] in ("exhausted", "rate_limited") and outcome in (
                "ok",
                "server_error",
            ):
                return
            if outcome != "ok":
                self._pins = {k: v for k, v in self._pins.items() if v != account_id}
            if outcome in ("exhausted", "rate_limited"):
                resets = [
                    w["reset_at"]
                    for w in obs["windows"].values()
                    if w["reset_at"] and w["used_percent"] == 100
                ]
                if not resets and len(usage) == 1:
                    resets = [next(iter(usage.values()))["reset_at"]]
                deadline = deadline or max(resets, default=None) or now + 60
            elif outcome == "server_error":
                deadline = now + 60
                provider = self._get(account_id)["provider"]
                if (
                    self._state["strategy"] == "stay"
                    and self._active.get(provider) == account_id
                ):
                    rows = self._ordered(provider)
                    i = rows.index(self._get(account_id))
                    self._active[provider] = rows[(i + 1) % len(rows)]["id"]
            else:
                deadline = None
            obs.update(outcome=outcome, retry_at=deadline)

    def _mark_login(self, aid):
        state = deepcopy(self._state)
        for row in state["accounts"]:
            if row["id"] == aid:
                row.update(enabled=False, needs_login=True)
        self._commit(state)
        self._forget(aid)
        self._observed.pop(aid, None)

    def select(self, provider, session_id):
        with self._lock:
            key = (provider, session_id)
            self._pending.pop(key, None)
            account = self._choose(key)
            if account:
                self._pending[key] = account["id"]
            return account

    def failover(self, provider, session_id, failed_account):
        with self._lock:
            key = (provider, session_id)
            aid = (
                failed_account["id"]
                if isinstance(failed_account, dict)
                else failed_account
            )
            if not aid or self._pending.get(key) != aid:
                return None
            del self._pending[key]
            self._pins.pop(key, None)
            return self._choose(key, aid)

    def _choose(self, key, failed=None):
        provider, session = key
        now = self._clock()
        strategy = self._state["strategy"]
        rows = self._ordered(provider)
        if strategy == "stay":
            start = failed or self._active.get(provider)
            for i, row in enumerate(rows):
                if row["id"] == start:
                    offset = i + int(bool(failed))
                    rows = rows[offset:] + rows[:offset]
                    break

        candidates = []
        for a in rows:
            aid = a["id"]
            obs = self._status(aid, now)
            if (
                aid == failed
                or not a["enabled"]
                or obs["outcome"] in ("exhausted", "rate_limited")
            ):
                continue
            if session and self._pins.get(key) == aid:
                return a.copy()
            windows = obs["windows"]
            high = any(
                (w["used_percent"] or 0) >= 100 * self._state["switch_threshold"]
                for w in windows.values()
            )
            history = self._history[aid]
            while history and history[0] <= now - 3600:
                history.popleft()
            rank = (strategy != "stay" and obs["outcome"] == "server_error", high)
            if strategy == "spread":
                week = windows.get("7d", {})
                pace = 0
                if week.get("reset_at") and week.get("used_percent") is not None:
                    pace = (100 - week["used_percent"]) / (week["reset_at"] - now)
                rank += (len(history), -pace)
            elif strategy == "expiring-first":
                longest = windows.get("7d", windows.get("5h", {}))
                rank += (longest.get("reset_at") or math.inf,)
            candidates.append((rank, a))

        if not candidates:
            return None
        chosen = min(candidates, key=lambda pair: pair[0])[1]
        aid = chosen["id"]
        if session:
            self._pins[key] = aid
        self._active[provider] = aid
        self._history[aid].append(now)
        return chosen.copy()
