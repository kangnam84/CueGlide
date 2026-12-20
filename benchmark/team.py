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
    """HUD replaces legacy journey/interaction (OpenUltron panel dependent).

    Keep offline run evidence for regressions; HUD A/B/C proves actual tool,
    model and application behavior. Latest current clean-HEAD failure wins.
    """
    from .hud_live import validate_receipt
    if not version.get("head") or version.get("dirty") is not False:
        raise ValueError("Commit the reviewed changes before final verification")
    from . import evidence as receipts
    selected={}
    for kind in ('unit','live'):
        candidates=[]
        for path in folder.glob(kind+'-*.json'):
            data=receipts.load(path)
            if data.get('provenance',{}).get('head')==version['head']:
                candidates.append((data.get('finished',0),path.name,data))
        if candidates:
            _,name,data=max(candidates,key=lambda item:(item[0],item[1]))
            if receipts.validate(data) or not data.get('cases') or any(c['status']!='pass' for c in data['cases']):
                raise ValueError('Latest v2 receipt failed validation')
            selected['run' if kind=='unit' else 'live']=name
    if selected:
        if set(selected)!={'run','live'}: raise ValueError('Missing v2 unit or live receipt')
        return dict(selected,**version)
    def latest(pattern):
        found = None
        for path in sorted(folder.glob(pattern)):
            data = json.loads(path.read_bytes())
            if data.get("head") == version["head"] and data.get("dirty") is False:
                found = (path.name, data)
        return found
    offline = latest("run-*.json")
    live = latest("hud-live-*.json")
    if not offline or offline[1].get("passed") is not True or offline[1].get("required_not_passed"):
        raise ValueError("Missing successful offline run on current HEAD")
    if not live or not validate_receipt(live[1]) or live[1]["passed"] is not True:
        raise ValueError("Missing successful HUD A/B/C receipt on current HEAD")
    return {"run": offline[0], "live": live[0], **version}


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
    if not start:
        record['passed'] = False
        from .harness import atomic_json
        atomic_json(path, record)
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
        from .gates import evaluate_workspace
        from .evidence import provenance
        try:
            record['gates'] = evaluate_workspace(Path.cwd(), provenance(Path.cwd()), record['quality'])
        except Exception:
            record['gates'] = {'passed': False, 'problems': ['gate_input_error']}
        record["passed"] = record["quality"]["passed"] is True and record['gates']['passed'] is True
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(path, record.get("quality", ids))
    return 0 if start or record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
