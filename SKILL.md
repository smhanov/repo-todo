---
name: repo-todo
description: Use to manage repo tasks and plans in .plans/todo.md. Also use when told to do all todo items or tasks.
---

# Repo Todo

Use this for a repository's bugs, features, implementation plans, and task status, captured in `.plans/todo.md`. Use it to capture, prioritize, plan, claim, resume, block, or complete repository work.

## Setup

- Use the target checkout root; read its applicable agent instructions, and survey the board with `python3 <this-skill-dir>/board.py status`. Never decide whether the board exists from a glob or `ls`: glob tools skip hidden (dot) directories, and `.plans/` is hidden, so an empty result proves nothing. Create a missing board only with `board.py init` — it writes the canonical empty board and refuses unless `.plans/` is empty, because plan files or a leftover backup mean the board exists or was lost (recover it; do not overwrite). NEVER create, overwrite, or delete `.plans/todo.md` with Write/Edit/file tools: `board.py` is the only writer. Preserve existing tasks and plans.
- By default ensure root `.gitignore` ignores `.plans/`; append `/.plans/` only if no effective rule there covers it. Preserve other rules; verify with `git check-ignore --no-index`. Do not untrack already tracked files automatically. If a repository intentionally tracks `.plans/`, preserve its policy; do not force-add ignored plans.
- Treat `.plans/todo.md` as authoritative for status. Ignored plans are checkout-local; optional parallel worktrees must expose one authoritative plans directory and obey the coordination protocol.
- Never refer to plans in source code. `.plans/` contents are temporary working notes, not part of the codebase. Do not add imports, comments, links, or task/plan IDs pointing at plans in source files.

## Board

Use this exact structure; keep empty tables. One row per item, in exactly one section. Use single-line cells, relative plan links, and `—` for empty values. Spacing is part of the format: exactly one blank line between blocks and none at the end of the file — never pad a section with blank lines (`board.py fix` restores canonical spacing).

```markdown
# Tasks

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
```

- Priorities: P0 urgent failure; P1 important; P2 normal/default. Sort open sections by priority, then ID; Done newest first.
- ID allocation: Do not invent an ID, and do not copy `T001` from the example below or from any other repo. Never reuse or renumber. Preserve existing unique IDs during migration. Run `python3 <this-skill-dir>/board.py next-id` — it implements the rule below. To do it by hand: plan files and board rows diverge, so take the higher number from both, then use the next integer.

  `ls .plans | tail` is the wrong command: `todo.md` sorts after `T*.md` and hides the last task. Glob the plan files, then take the numeric max so `T1000` does not sort before `T999`.

  ```bash
  # last plan file, if any — empty means no plan files yet
  ls -1 .plans/T*.md 2>/dev/null | tail -1

  # highest number already used by a filename OR a board row; empty means none
  { ls -1 .plans/T*.md 2>/dev/null; grep -oE 'T[0-9]+' .plans/todo.md 2>/dev/null; } | grep -oE '[0-9]+' | sort -n | tail -1
  ```

  Example: `ls -1 .plans/T*.md | tail -1` prints `.plans/T014-widget-export.md`, and the numeric command prints `14`. The next ID is `T015` (14 + 1, zero-padded to at least 3 digits). If both commands print nothing, the next ID is `T001`.

  Claim that ID before editing the board: create `.plans/T015-<slug>.md` first, then re-run the numeric command. It must print `15`, and `ls -1 .plans/T015*.md` must show exactly one file. If it prints a higher number, another writer took an ID — allocate again. Do not write a second file with an ID that already exists.
- Example row (format only — this ID is not free): `| P1 | T001 | Fix retry loop — [plan](T001-retry-loop.md) | draft |`.

### Board script

This skill ships `board.py` next to this file: a stdlib-only Python 3 script (any python3 ≥ 3.6; Linux, macOS, anywhere) that does the mechanical board work without the hand-editing mistakes that create duplicate rows. Prefer it for every board transition, ID allocation, and check; the manual procedures in this file are the fallback when python3 is unavailable. Run it from the checkout root (or pass `--root <path>`):

```bash
python3 <this-skill-dir>/board.py status     # report board, plan-file, and backup state (read-only)
python3 <this-skill-dir>/board.py init       # create the canonical empty board; refuses unless .plans/ is empty
python3 <this-skill-dir>/board.py validate   # list problems; exit 0 clean, 1 if any ERROR
python3 <this-skill-dir>/board.py next-id    # prints the next free ID (numeric max of plan files AND board rows, + 1)
python3 <this-skill-dir>/board.py fix        # rewrite with canonical spacing (collapse blank-line runs)
python3 <this-skill-dir>/board.py move T007 in-progress --notes "owner=<agent>; updated=<UTC timestamp>"
python3 <this-skill-dir>/board.py move T007 done --priority P1 --notes "completed=2026-10-27"
```

- `move` never creates duplicates: it relocates the row for that ID, collapses any duplicates already on the board (printing a warning), inserts in board order (priority, then ID; Done newest first), and is a no-op when the row is already in place. `--notes` replaces the Notes cell; `--priority P#` re-prioritizes. Every write is normalized: one blank line between blocks, no trailing whitespace, no blank run at the end of the file — so repeated sessions cannot grow the board's vertical gaps.
- `fix` rewrites the board with that same canonical spacing and is idempotent. It is whitespace-only and always safe: it never reorders rows, changes priorities, edits cells, or drops a row, so run it on any board — including one that has unrelated validate errors. Run it once on a board that accumulated blank lines (older `board.py` copies added one per `move`); `validate` warns with the longest run it finds.
- `move` is a strict no-op when the row is already in place, so it will not tighten an existing gap by itself — `fix` is the explicit trigger for spacing. `move` writes are then normalized, so spacing cannot regress afterwards.
- Every `board.py` write first copies the current board to `.plans/todo.md.bak` (one write deep). If the board is ever lost, truncated, or overwritten, restore it with `cp .plans/todo.md.bak .plans/todo.md` and run `validate`. `status` reports whether a backup exists; `init` refuses while one is visible next to a missing board.
- `next-id` is only a calculation. Claim the ID it prints by creating the plan file first, then re-run it — same rule as the manual procedure below.
- Run `fix` and then `validate` after any manual board edit (hand-added rows are where blank runs and stray spacing come from), and before marking an item Done; fix every ERROR before proceeding. Warnings flag convention drift (missing `owner=`/`completed=`, unsorted rows, blank-line runs) and are worth fixing but do not gate.

## Workflow

1. **Capture:** Check for duplicates. Allocate the ID by running the commands under ID allocation in this checkout — do not choose one from memory. Create `.plans/<ID>-<slug>.md` first, confirm the re-check, then add the Todo row. Read [plan template](references/plan-template.md) when creating or expanding plans. Every plan must include an implementation overview describing the overall approach and architectural changes so human reviewers understand the plan without deducing it from granular steps. Default to a ready plan when enough context exists; otherwise save a draft with the required expansion warning. Recording work does not authorize implementation.
2. **Prepare:** Before implementation, inspect current source, expand drafts (including a clear implementation overview and verified steps), resolve blocking unknowns, and verify dependencies. Mark the plan `ready` only when executable without guessing requirements.
3. **Claim:** Move an eligible item to In Progress with `board.py move <ID> in-progress --notes "owner=<agent/session>; updated=<UTC timestamp>"` (Notes must contain `owner=` and `updated=`). Follow requested scope; otherwise choose the highest-priority eligible item. Never take another active owner's item without a handoff.
4. **Execute:** Work in the plan's verified increments. Update its checkboxes, evidence, and next action after each increment and before stopping. Record newly discovered unrelated work separately.
5. **Block:** Move to Blocked with `board.py move <ID> blocked --notes "<blocker and concrete unblock action>"`. Preserve owner and detailed handoff in the plan. When resolved, return to Todo or explicitly reclaim.
6. **Complete:** Check every acceptance criterion against evidence, run applicable checks, and review the diff for scope/regressions. Plan names (`T` plus 3 or more digits — IDs are zero-padded to at least 3) must not appear in the source or docs to be committed; run this at the checkout root and require no output:

   ```bash
   git grep -nIE '(^|[^A-Za-z0-9_])T[0-9]{3,}([^0-9]|$)' -- . ':!.plans' | grep -v 'repo-todo:ignore'
   ```

   Write it in that POSIX form, not with `\b`: git grep uses the system regex engine, and the BSD regex on macOS never matches `\b`, so the check would silently pass there while missing every ID. The `-I` flag makes git grep skip binary files: their bytes can coincidentally match the pattern (e.g. a PNG, whose compressed data happens to spell out a `T`-plus-digits token), and a binary cannot carry a `repo-todo:ignore` pragma to exempt it, so without `-I` the gate would fail on an asset that is not a plan reference at all.

   A match is a candidate, not proof of a plan reference: source may legitimately hold a token of that shape (part number, model, fixture, error code). Resolve each one instead of guessing. Remove real plan references. For a legitimate token, confirm it is not a plan in this checkout (`ls -1 .plans/<ID>*.md` prints nothing), then clear it with judgment. When the token is obviously not a plan reference — its meaning is plain from the line itself (a fixture, a hex constant, an error code, a version string) — you may dismiss it without touching the source; record the `file:line`, the token, and the reason in the plan's evidence so a reviewer can audit the call. When the token could plausibly be mistaken for a plan ID, make the exemption visible: add a trailing `repo-todo:ignore` comment on that line beside the token, and record the `file:line` and reason in the plan's evidence. Never exempt or dismiss a line whose token does resolve to a plan in `.plans/`, and never mark a whole file or directory to silence the check. Missing or failing required checks prevent Done. Record results and residual limitations in the plan; move to Done with `board.py move <ID> done --notes "completed=YYYY-MM-DD"`. Reopen regressions under the same ID.

## Do All

Use when told to do all todo items, tasks, or plans. **Serial Do All is
the default**; do not infer permission to run parallel workers from a generic
Do All request. Process ready and draft items in board order:

1. **Delegate:** Claim the item and, when the host permits delegation, launch
   exactly one subagent and await its result before starting another. Never run
   serial-mode subagents in parallel. Give it the checkout root, plan path,
   and project instructions. For a draft, expand it to ready before implementing.
   The worker does not move board rows or commit in serial mode. If the host
   cannot delegate, follow its permissions rather than fabricating a worker.
2. **Verify:** Review the diff, run the plan's checks and resolve problems.
   Complete per Complete, and capture follow-ups through Capture.
3. **Commit:** Commit task source changes according to repository policy.
   Ignored `.plans/` files stay local/untracked: **never force-add them**.
   If the project intentionally tracks them, include plan/board updates in
   coordinator commits without changing its tracking policy.

### Optional coordinated parallel Do All

Only on an explicit request for parallel execution (or an explicit project
configuration authorizing it), read and follow
[the parallel Do All protocol](references/parallel-do-all.md) **in full**.
It defines the exclusive coordinator lease (enforced for cooperative
coordinators by `parallel_guard.py`), allocator contract, single board
and ID writer, symlinked authoritative plans, exclusive plan handoffs,
dependencies and draft preparation, bounded scheduling, worker commits,
serial cherry-pick integration, post-integration verification, and crash
recovery. Default to two workers only after all preflights pass. Without a
verified allocator, exclusive coordinator gate, safe worktrees or host
delegation, use serial Do All. Never treat symlinks or owner notes as locks.

## Concurrency

Serialize board writes through one exclusively leased coordinator when agents run concurrently; an owner cell is not a lock. Re-read before edits and preserve others' changes. After each update, run `board.py validate` — it verifies unique IDs across both `todo.md` and `.plans/`, valid priorities, existing plan links, and exactly one row per task. Keep completed records and plans. `board.py` replaces the board file atomically, but it does not serialize writers — the coordinator rule still applies.

## Maintaining board.py

`board.py` is the only thing that should write the board; treat it as source, not a scratch script.

- Canonical tree: `~/workspace/repo-todo` (origin `github.com/smhanov/repo-todo`). Edit there, never in a deployed copy — deployed copies are overwritten on the next sync.
- Its regression suite ships beside it: `python3 -m unittest test_board` (stdlib only, ~2 s). Run it before and after any change to insertion, sorting, or spacing.
- Line-oriented writer rule: the row builder returns a **bare** line and `write_board`'s `"\n".join` owns the newline. A builder that appends its own `\n` doubles it once per write, which is how boards grow a blank line per transition. Prove it with an invariant over repetitions — count blank lines before and after N moves and require equality — not by eyeballing one diff.
- When explicitly publishing a release (not merely editing the checkout), ship the fix to consumers: copy `board.py`, `SKILL.md`, `README.md`, `test_board.py` into `~/.hermes/skills/repo-todo/`, run the tests there, commit and push, then prove the published artifact: `curl -sL https://raw.githubusercontent.com/smhanov/repo-todo/main/board.py | diff - <local board.py>` must be empty. Agents install from raw, so an unpushed fix reaches nobody.
- Other checkouts (e14, steve-air, aorus opencode/Claude skill dirs) get the fix by re-copying or `git pull`; then run `board.py fix` once in every repo whose board predates the fix.

## Standing facts (2026-10)

- Checkouts carrying repo-todo: Hermes `skills/`, e14 + steve-air + aorus `opencode` skills dirs, steve-air Claude `skills/`, staging at `~/workspace/repo-todo`.
- Default Do All remains serial; optional parallel Do All requires the explicitly configured, verified isolated-worktree protocol above.
