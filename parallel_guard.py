#!/usr/bin/env python3
"""Exclusive coordinator lease for optional parallel Do All (stdlib-only).

This is a fail-closed advisory gate for cooperative coordinators, not a
filesystem permission boundary: workers still need explicit instructions not
to edit the shared board. It does not launch workers or allocate worktrees.
"""
import argparse
import json
import os
import secrets
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path


def lease_path(root):
    plans = (Path(root).resolve() / ".plans")
    if not plans.is_dir() or not (plans / "todo.md").is_file():
        raise ValueError("authoritative .plans/todo.md must already exist")
    return plans / ".coordinator-lease"


def owner_file(path):
    try:
        return json.loads((path / "owner.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def acquire(path, session):
    token = secrets.token_hex(24)
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError("lease already held or recovery required; inspect it, never steal")
    record = {
        "token": token, "session": session, "pid": os.getpid(),
        "host": socket.gethostname(),
        "started": datetime.now(timezone.utc).isoformat(),
        "plans_realpath": str(path.parent.resolve()),
    }
    try:
        # Exclusive creation: missing/incomplete metadata means ambiguous lease.
        with (path / "owner.json").open("x", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        # Do not erase ambiguous lease after a partially successful acquire.
        raise
    return record


def release(path, token):
    # Refuse release if unknown entries are in the lease directory.
    record = owner_file(path)
    if not record or not secrets.compare_digest(str(record.get("token", "")), token):
        raise ValueError("missing/invalid lease or mismatched token")
    if set(p.name for p in path.iterdir()) != {"owner.json"}:
        raise ValueError("lease contains unfamiliar files; refusing to remove")
    (path / "owner.json").unlink()
    path.rmdir()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".", help="integration checkout root")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("acquire")
    a.add_argument("--session", required=True)
    r = sub.add_parser("release")
    r.add_argument("--token", required=True)
    sub.add_parser("inspect")
    args = p.parse_args(argv)
    try:
        path = lease_path(args.root)
        if args.command == "acquire":
            print(json.dumps(acquire(path, args.session), sort_keys=True))
        elif args.command == "inspect":
            print(json.dumps({"held": path.exists(), "owner": owner_file(path)},
                             sort_keys=True))
        else:
            release(path, args.token)
            print("released")
        return 0
    except (OSError, ValueError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
