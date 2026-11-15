#!/usr/bin/env python3
"""Coordinator lease and shared-plan regression checks."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARD = HERE / "parallel_guard.py"
BOARD = HERE / "board.py"
EMPTY_BOARD = """# Tasks

## Todo
| Priority | ID | Description / plan | Notes |
| --- | --- | --- | --- |

## In Progress
| Priority | ID | Description / plan | Notes |
| --- | --- | --- | --- |

## Blocked
| Priority | ID | Description / plan | Notes |
| --- | --- | --- | --- |

## Done
| Priority | ID | Description / plan | Notes |
| --- | --- | --- | --- |
"""


class ParallelProtocolTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.plans = self.root / ".plans"
        self.plans.mkdir()
        (self.plans / "todo.md").write_text(EMPTY_BOARD)
        self.worktrees = self.root / "workers"
        self.worktrees.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def run_guard(self, *args):
        return subprocess.run(
            [sys.executable, str(GUARD), "--root", str(self.root), *args],
            capture_output=True, text=True,
        )

    def run_board(self, *args):
        return subprocess.run(
            [sys.executable, str(BOARD), "--root", str(self.root), *args],
            capture_output=True, text=True,
        )

    def test_duplicate_coordinator_refused_and_token_required(self):
        one = self.run_guard("acquire", "--session", "coordinator-A")
        self.assertEqual(one.returncode, 0, one.stderr)
        owner = json.loads(one.stdout)
        two = self.run_guard("acquire", "--session", "coordinator-B")
        self.assertNotEqual(two.returncode, 0)
        self.assertEqual(json.loads(self.run_guard("inspect").stdout)["owner"], owner)
        self.assertNotEqual(self.run_guard("release", "--token", "wrong").returncode, 0)
        self.assertTrue((self.plans / ".coordinator-lease").exists())
        self.assertEqual(self.run_guard("release", "--token", owner["token"]).returncode, 0)
        self.assertEqual(self.run_guard("acquire", "--session", "coordinator-B").returncode, 0)

    def test_ambiguous_lease_refuses_steal_and_release(self):
        lease = self.plans / ".coordinator-lease"
        lease.mkdir()
        self.assertNotEqual(self.run_guard("acquire", "--session", "second").returncode, 0)
        self.assertNotEqual(self.run_guard("release", "--token", "anything").returncode, 0)
        self.assertTrue(lease.exists())

    def test_symlinked_workers_share_one_authoritative_board(self):
        first = self.worktrees / "first"
        second = self.worktrees / "second"
        for worktree in (first, second):
            worktree.mkdir()
            (worktree / ".plans").symlink_to(self.plans, target_is_directory=True)
            self.assertEqual((worktree / ".plans").resolve(), self.plans.resolve())
        for task in ("T001", "T002"):
            (self.plans / (task + "-task.md")).write_text("Readiness: ready\n")
        board = (self.plans / "todo.md")
        original = board.read_text()
        rows = "".join(
            "| P1 | %s | Task — [plan](%s-task.md) | draft |\n" % (task, task)
            for task in ("T001", "T002")
        )
        board.write_text(original.replace(
            "## Todo\n| Priority | ID | Description / plan | Notes |\n| --- | --- | --- | --- |\n",
            "## Todo\n| Priority | ID | Description / plan | Notes |\n| --- | --- | --- | --- |\n" + rows,
            1,
        ))
        lease = self.run_guard("acquire", "--session", "coordinator")
        self.assertEqual(lease.returncode, 0, lease.stderr)
        for idx, task in enumerate(("T001", "T002")):
            result = self.run_board("move", task, "in-progress",
                                    "--notes", "owner=worker%d; updated=2026-11-15T10:00Z" % idx)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.run_board("validate").returncode, 0)
        (first / ".plans" / "T001-task.md").write_text("worker1 evidence\n")
        (second / ".plans" / "T002-task.md").write_text("worker2 evidence\n")
        self.assertEqual((self.plans / "T001-task.md").read_text(), "worker1 evidence\n")
        self.assertEqual((self.plans / "T002-task.md").read_text(), "worker2 evidence\n")
        self.assertEqual((first / ".plans" / "todo.md").read_text(), board.read_text())
        self.assertEqual((second / ".plans" / "todo.md").read_text(), board.read_text())
        self.assertEqual(self.run_guard("release", "--token",
                         json.loads(lease.stdout)["token"]).returncode, 0)

    def test_ignored_plans_not_force_added(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".gitignore").write_text("/.plans/\n")
        subprocess.run(["git", "-C", str(self.root), "add", ".gitignore"], check=True)
        tracked = subprocess.run(["git", "-C", str(self.root), "ls-files"],
                                 capture_output=True, text=True, check=True).stdout
        self.assertNotIn(".plans/todo.md", tracked)
        ignored = subprocess.run(
            ["git", "-C", str(self.root), "check-ignore", ".plans/todo.md"],
            capture_output=True, text=True,
        )
        self.assertEqual(ignored.returncode, 0)


if __name__ == "__main__":
    unittest.main()
