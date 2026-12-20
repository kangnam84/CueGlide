"""Local bb team gate. No prompts, reply bodies or account details in receipts."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROLES = ("RED", "BLUE", "GREEN")


def bb(*args):
    cli = shutil.which("bb")
    if not cli:
        raise RuntimeError("bb CLI unavailable")
    result = subprocess.run(
        [cli, *args, "--json"], check=True, capture_output=True, timeout=40
    )
    return json.loads(result.stdout)


def roster(rows, parent, environment, roles):
    if not set(ROLES).issubset(roles):
        raise ValueError("RED, BLUE and GREEN are mandatory")
    selected = {}
    for row in sorted(rows, key=lambda r: r["createdAt"]):
        parts = (row.get("title") or "").split(" | ", 2)
        if (
            len(parts) == 3
            and parts[0] == "DOKKAEBI"
            and parts[1] in roles
            and row.get("visibility") == "visible"
            and not row.get("archivedAt")
            and row.get("environmentId") == environment
            and row.get("parentThreadId") == parent
            and re.fullmatch(r"thr_[a-zA-Z0-9_-]+", row["id"])
        ):
            selected[parts[1]] = row
    if set(selected) != set(roles) or len({r["id"] for r in selected.values()}) != len(
        roles
    ):
        raise ValueError("Missing distinct visible child threads")
    return selected


def reports(team, output):
    hashes = {}
    for role, row in team.items():
        if row["status"] != "idle":
            raise ValueError(f"{role} is not finished")
        body = output(row["id"])
        if not isinstance(body, str) or not body.strip():
            raise ValueError(f"{role} has no final report")
        hashes[role] = hashlib.sha256(body.encode()).hexdigest()
    return hashes


def evidence(folder, version):
    """Require successful real Windows and model runs for this exact clean tree."""
    if not version.get("head") or version.get("dirty") is not False:
        raise ValueError("Commit the reviewed changes before final verification")
    interaction = None
    for path in sorted(folder.glob("interaction-*.json")):
        data = json.loads(path.read_bytes())
        if data.get("head") == version["head"] and data.get("dirty") is False:
            interaction = (
                path.name
                if all(
                    data.get(k) is True
                    for k in (
                        "passed",
                        "keyboard_chat",
                        "browser",
                        "voice",
                        "audio_requested",
                    )
                )
                else None
            )
    if not interaction:
        raise ValueError("Missing successful interaction --voice on current HEAD")
    live = None
    journey = None
    for path in sorted(folder.glob("journey-*.json")):
        data = json.loads(path.read_bytes())
        if data.get("head") == version["head"] and data.get("dirty") is False:
            journey = (
                path.name
                if all(data.get(key) is True for key in ("passed", "context", "plan"))
                else None
            )
    models = {}
    for path in sorted(folder.glob("run-*.json")):
        data = json.loads(path.read_bytes())
        if data.get("head") != version["head"] or data.get("dirty") is not False:
            continue
        ok = data.get("passed") is True and not data.get("required_not_passed")
        if all(data.get(k) is True for k in ("live", "browsers", "ultron")):
            live = path.name if ok and data.get("skipped") == 0 else None
        if data.get("model") and data.get("model_id_hash"):
            models[data["model_id_hash"]] = (
                path.name
                if ok and data.get("dokkaebi", {}).get("exact") == 24
                else None
            )
    if not live or not journey or not models or not all(models.values()):
        raise ValueError("Missing or failed live or model verification on current HEAD")
    return {
        "interaction": interaction,
        "live": live,
        "journey": journey,
        "models": list(models.values()),
        **version,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "finish"])
    parser.add_argument("--roles", nargs="+", default=ROLES)
    args = parser.parse_args()
    host = bb("status")["thread"]
    parent = host["id"]
    if parent != os.environ.get("BB_THREAD_ID") or not re.fullmatch(
        r"thr_[\w-]+", parent
    ):
        raise ValueError("Run from the parent bb thread")
    environment = host["environment"]["display"]["id"]
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"team-{parent}.json"
    start = args.action == "start"
    record = {} if start else json.loads(path.read_bytes())
    roles = args.roles if start else record["threads"].keys()
    rows = bb("thread", "list", "--parent-thread", parent, "--include-hidden")
    team = roster(rows, parent, environment, roles)
    ids = {name: row["id"] for name, row in team.items()}
    if start:
        record = {"threads": ids, "environment": environment, "parent": parent}
    else:
        from .harness import revision
        from .quality import assess

        record["passed"] = False
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        if (record["threads"], record["environment"], record["parent"]) != (
            ids,
            environment,
            parent,
        ):
            raise ValueError("Team changed since registration")
        record["reports"] = reports(
            team, lambda tid: bb("thread", "output", tid)["output"]
        )
        record["evidence"] = evidence(folder, revision())
        record["quality"] = assess()
        record["passed"] = record["quality"]["passed"]
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(path, record.get("quality", ids))
    return 0 if start or record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
