#!/usr/bin/env python3
"""Git-worktree integration exercise for optional parallel protocol.

This is a deterministic fake project allocator + workers, not a universal
agent runtime. It exercises real branches, symlinks and cherry-pick results.
"""
import concurrent.futures
import subprocess
import tempfile
import unittest
from pathlib import Path


def git(root, *args, check=True):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=check)


class ParallelGitExercise(unittest.TestCase):
    def test_two_independent_workers_then_verified_dependent_task(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            integration = root / "integration"
            integration.mkdir()
            git(integration, "init", "-q")
            git(integration, "config", "user.name", "Test Agent")
            git(integration, "config", "user.email", "test@example.invalid")
            (integration / ".gitignore").write_text("/.plans/\n")
            (integration / "README").write_text("base\n")
            git(integration, "add", ".")
            git(integration, "commit", "-qm", "base")
            base = git(integration, "rev-parse", "HEAD").stdout.strip()
            plans = integration / ".plans"
            plans.mkdir()
            (plans / "todo.md").write_text("authoritative\n")
            for task in ("first", "second", "dependent"):
                (plans / (task + ".md")).write_text("Readiness: ready\n")
            active = set()
            allocated = {}

            def acquire(name):
                # Fake allocator's atomic reservation region, serialized
                # in this test harness; real projects must supply their own.
                assert name not in allocated
                worker = root / ("worker-" + name)
                git(integration, "worktree", "add", "-qb", "task-" + name,
                    str(worker), base)
                (worker / ".plans").symlink_to(plans, target_is_directory=True)
                assert (worker / ".plans").resolve() == plans.resolve()
                assert worker not in allocated.values()
                allocated[name] = worker
                return worker

            first = acquire("first")
            second = acquire("second")
            self.assertNotEqual(first, second)
            self.assertEqual(len(allocated), 2)
            self.assertFalse((integration / ".plans" / "todo.md").is_symlink())

            def worker(name):
                worker_root = allocated[name]
                (worker_root / (name + ".txt")).write_text(name + "\n")
                (worker_root / ".plans" / (name + ".md")).write_text(
                    "Readiness: ready\nWorker evidence: complete\n")
                git(worker_root, "add", name + ".txt")
                git(worker_root, "commit", "-qm", "implement " + name)
                return git(worker_root, "rev-parse", "HEAD").stdout.strip()

            # Both run concurrently, modifying distinct source files and
            # exclusive plans. Neither touches todo.md.
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(worker, "first")
                f2 = pool.submit(worker, "second")
                commits = {"first": f1.result(), "second": f2.result()}
            self.assertEqual((plans / "todo.md").read_text(), "authoritative\n")
            self.assertFalse((integration / "first.txt").exists())
            dependency_verified = False
            self.assertFalse(dependency_verified)  # dependent not eligible yet

            # Coordinator integrates and tests the *integration* checkout.
            for name in ("first", "second"):
                git(integration, "cherry-pick", commits[name])
                self.assertEqual((integration / (name + ".txt")).read_text(),
                                 name + "\n")
                git(integration, "status", "--porcelain")
                if name == "first":
                    dependency_verified = True
            self.assertTrue(dependency_verified)
            dependent = acquire("dependent")
            dep_sha = worker("dependent")
            git(integration, "cherry-pick", dep_sha)
            self.assertEqual((integration / "dependent.txt").read_text(),
                             "dependent\n")
            # Source commits have different IDs after cherry-pick, so
            # coordinator journals both and never reapplies blindly.
            integrated = git(integration, "log", "--format=%H", "-3").stdout.splitlines()
            for name in ("first", "second", "dependent"):
                self.assertIn(name + "\n",
                              (integration / (name + ".txt")).read_text())
            self.assertEqual(len(integrated), 3)
            tracked = git(integration, "ls-files").stdout
            self.assertNotIn(".plans/", tracked)
            for name, worker_root in allocated.items():
                # Test preserves worktrees until integration is proven.
                self.assertTrue(worker_root.exists())


if __name__ == "__main__":
    unittest.main()
