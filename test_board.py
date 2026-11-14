#!/usr/bin/env python3
"""Regression tests for board.py. Run: python3 -m unittest test_board -v"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "board.py")

BOARD_TEMPLATE = """# Tasks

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

ROW = "| %s | %s | %s — [plan](%s-%s.md) | %s |"


def blank_lines(text):
    return sum(1 for line in text.split("\n") if not line.strip())


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, ".plans"))
        self.write(BOARD_TEMPLATE)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self):
        return os.path.join(self.dir, ".plans", "todo.md")

    def write(self, text):
        with open(self.path(), "w") as f:
            f.write(text)

    def read(self):
        with open(self.path()) as f:
            return f.read()

    def plan(self, tid, slug="task"):
        with open(os.path.join(self.dir, ".plans", "%s-%s.md" % (tid, slug)), "w") as f:
            f.write("plan\n")

    def add_row(self, section_heading, tid, slug="task", notes="draft", priority="P1"):
        self.plan(tid, slug)
        text = self.read()
        row = ROW % (priority, tid, tid, tid, slug, notes)
        head = "## %s\n| Priority | ID | Description / plan | Notes |\n| --- | --- | --- | --- |\n" % section_heading
        self.assertIn(head, text)
        self.write(text.replace(head, head + row + "\n", 1))

    def run_board(self, *args, cwd=None):
        return subprocess.run([sys.executable, BOARD] + list(args),
                              cwd=cwd or self.dir, capture_output=True, text=True)

    # -- the reported bug ---------------------------------------------------
    def test_move_never_adds_blank_lines(self):
        """Each board.py move used to append one blank line (trailing \\n + join)."""
        self.add_row("Todo", "T001")
        before = blank_lines(self.read())
        sections = ["in-progress", "blocked", "todo", "done", "in-progress"]
        for i, section in enumerate(sections):
            r = self.run_board("move", "T001", section, "--notes", "owner=a; updated=%d" % i)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(blank_lines(self.read()), before,
                             "move to %s changed blank-line count" % section)
        # Exactly one blank line between consecutive blocks, never two.
        self.assertNotIn("\n\n\n", self.read())
        self.assertTrue(self.read().endswith("|\n"))

    def test_move_to_same_section_is_byte_identical(self):
        self.add_row("Todo", "T001")
        first = self.run_board("move", "T001", "in-progress", "--notes", "owner=a; updated=1")
        self.assertEqual(first.returncode, 0, first.stderr)
        snapshot = self.read()
        second = self.run_board("move", "T001", "in-progress", "--notes", "owner=a; updated=1")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.read(), snapshot)

    def test_move_collapses_existing_gap(self):
        """A board already polluted with blank lines self-heals on the next move."""
        self.add_row("Todo", "T001")
        polluted = self.read().replace("## Blocked", "\n" * 30 + "## Blocked")
        self.write(polluted)
        r = self.run_board("move", "T001", "blocked", "--notes", "blocked on T002")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("\n\n\n", self.read())

    # -- fix ----------------------------------------------------------------
    def test_fix_collapses_and_is_idempotent(self):
        self.add_row("Todo", "T001")
        self.write(self.read().replace("## Blocked", "\n" * 40 + "## Blocked"))
        r = self.run_board("fix")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("\n\n\n", self.read())
        again = self.run_board("fix")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("nothing to do", again.stdout)
        self.assertEqual(blank_lines(self.read()), 5)

    # -- pre-existing behaviour we must not regress -------------------------
    def test_duplicate_rows_collapse(self):
        self.add_row("Todo", "T001")
        text = self.read()
        head = "| P1 | T001 | T001 — [plan](T001-task.md) | draft |\n"
        self.write(text.replace(head, head + head))
        r = self.run_board("move", "T001", "in-progress", "--notes", "owner=a; updated=1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read().count("| T001 |"), 1)

    def test_done_is_newest_first(self):
        for tid in ("T001", "T002", "T003"):
            self.add_row("Todo", tid)
            self.run_board("move", tid, "done", "--notes", "completed=2026-11-03")
        text = self.read()
        self.assertLess(text.index("| T003 |"), text.index("| T002 |"))
        self.assertLess(text.index("| T002 |"), text.index("| T001 |"))

    def test_missing_table_is_recreated(self):
        """Moving into a section whose table was stripped rebuilds header+separator."""
        self.add_row("Todo", "T009", notes="draft")
        self.write(self.read().replace(
            "## In Progress\n| Priority | ID | Description / plan | Notes |\n"
            "| --- | --- | --- | --- |\n", "## In Progress\n"))
        r = self.run_board("move", "T009", "in-progress", "--notes", "owner=a; updated=1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.read()
        self.assertIn("## In Progress\n| Priority | ID | Description / plan | Notes |\n"
                      "| --- | --- | --- | --- |\n| P1 | T009 |", text)
        self.assertEqual(blank_lines(text), 5)
        self.assertNotIn("\n\n\n", text)

    # -- flags --------------------------------------------------------------
    def test_root_before_subcommand_is_honoured(self):
        other = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(other, ".plans"))
            shutil.copy(self.path(), os.path.join(other, ".plans", "todo.md"))
            r = subprocess.run([sys.executable, BOARD, "--root", other, "validate"],
                               cwd=self.dir, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(os.path.join(other, ".plans"), r.stdout + r.stderr)
        finally:
            shutil.rmtree(other, ignore_errors=True)

    # -- validate -----------------------------------------------------------
    def test_validate_warns_on_blank_run(self):
        self.add_row("Todo", "T001")
        self.write(self.read().replace("## Blocked", "\n" * 25 + "## Blocked"))
        r = self.run_board("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("consecutive blank lines", r.stdout + r.stderr)

    def test_validate_flags_duplicate_id(self):
        self.add_row("Todo", "T001")
        row = "| P1 | T001 | T001 — [plan](T001-task.md) | draft |\n"
        text = self.read()
        self.write(text.replace(row, row + row))
        r = self.run_board("validate")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    # -- init: the anti-clobber gate ------------------------------------------
    def bare_dir(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        return d

    def test_init_creates_fresh_board(self):
        d = self.bare_dir()  # no .plans/ at all
        r = self.run_board("init", cwd=d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(d, ".plans", "todo.md")))
        v = self.run_board("validate", cwd=d)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertFalse(os.path.isfile(os.path.join(d, ".plans", "todo.md.bak")),
                         "no backup should exist before the first rewrite")

    def test_init_refuses_when_board_exists(self):
        before = self.read()
        r = self.run_board("init")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("already exists", r.stdout + r.stderr)
        self.assertEqual(self.read(), before)

    def test_init_refuses_when_plan_files_exist(self):
        """The 2026-11-14 eh-trade incident: 336 plan files, a hidden-dir-blind
        glob reported 'no .plans/', and the agent wrote an empty board over it."""
        d = self.bare_dir()
        os.makedirs(os.path.join(d, ".plans"))
        with open(os.path.join(d, ".plans", "T342-minimize-yahoo-api-usage.md"), "w") as f:
            f.write("plan\n")
        r = self.run_board("init", cwd=d)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("not empty", r.stdout + r.stderr)
        self.assertIn("LOST board", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(d, ".plans", "todo.md")),
                         "init must not create a board over existing plan files")

    def test_init_refuses_when_other_entries_exist(self):
        d = self.bare_dir()
        os.makedirs(os.path.join(d, ".plans", "research"))
        r = self.run_board("init", cwd=d)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(d, ".plans", "todo.md")))

    def test_init_allows_hidden_entries(self):
        d = self.bare_dir()
        os.makedirs(os.path.join(d, ".plans"))
        with open(os.path.join(d, ".plans", ".todo-leftover"), "w") as f:
            f.write("junk\n")
        r = self.run_board("init", cwd=d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # -- one-write-deep backup -------------------------------------------------
    def test_every_write_keeps_previous_board_in_bak(self):
        self.add_row("Todo", "T001")
        before = self.read()
        r = self.run_board("move", "T001", "in-progress", "--notes", "owner=a; updated=1")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.dir, ".plans", "todo.md.bak")) as f:
            bak = f.read()
        self.assertEqual(bak, before)           # pre-move content preserved
        self.assertNotEqual(self.read(), bak)   # board moved on
        v = self.run_board("validate")          # .bak must not confuse the parser
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)

    def test_restore_from_bak_validates(self):
        self.add_row("Todo", "T001")
        self.run_board("move", "T001", "done", "--notes", "completed=2026-11-14")
        shutil.copyfile(os.path.join(self.dir, ".plans", "todo.md.bak"), self.path())
        r = self.run_board("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("| T001 |", self.read())

    # -- status ------------------------------------------------------------------
    def test_status_reports_counts_and_lost_board_warning(self):
        self.add_row("Todo", "T001")
        r = self.run_board("status")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rows: 1", r.stdout)
        self.assertIn("plan files: 1", r.stdout)
        self.assertIn("backup: none", r.stdout)
        # Lost board: board.py wrote a backup, then the board vanished.
        self.run_board("move", "T001", "done", "--notes", "completed=2026-11-14")
        os.remove(self.path())
        r2 = self.run_board("status")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("absent", r2.stdout)
        self.assertIn("LOST board", r2.stdout)
        self.assertIn("todo.md.bak", r2.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
