# Optional coordinated parallel Do All

Parallel Do All is an **opt-in protocol**, not a bundled worktree allocator or an
automatic upgrade of serial Do All. Use it only if the host permits worker
delegation, a project documents an allocator satisfying the contract below, and
every safety preflight succeeds. Otherwise use serial Do All unchanged. Default
maximum: **two** simultaneous implementation workers (lower if requested).
The coordinator does scheduling, integration and verification; it must never
delegate those responsibilities to workers.

## Authority and single-coordinator gate

- Identify the **one canonical, absolute, real-path** `.plans` directory and
  integration checkout. Its `todo.md` is the only authoritative board. A
  worktree's private `.plans` copy is never another board.
- Before touching the board, acquire an exclusive coordinator lease for that
  canonical directory using `python3 <skill-dir>/parallel_guard.py --root <integration-root>
  acquire --session <unique-session>` (atomic directory creation), or a
  project-provided exclusive cross-process lock. The guard records a random lease token, coordinator identity,
  host, process ID and session; record the journal location separately. A failed acquisition means **refuse** the
  second coordinator, never proceed optimistically. The lease is not the
  owner Notes cell or an atomic rename by `board.py`.
- If the lease exists after a crash, inspect process/session and journal,
  confirm the previous coordinator is stopped, and explicitly authorize a
  takeover; no TTL or timeout alone grants ownership. Never automatically
  delete an ambiguous lease. Hold the exclusive lease across all board/ID
  updates and the whole scheduling run; serialize updates within it. Release with `parallel_guard.py --root <root> release --token <token>`
  only when no worker/integration is active or transfer is explicitly
  documented. `inspect` is read-only; recovery of an abandoned lease is a
  manual action after positive confirmation, never an automatic timeout. If exclusivity cannot be guaranteed, **fall back to serial**
  after the existing coordinator has relinquished authority.
- The coordinator alone runs `board.py next-id`, creates new plan files,
  adds rows, moves rows, and runs `board.py validate` immediately after
  **each** board change. `next-id` does not reserve an ID: create the plan
  before adding the row under the same exclusive coordinator lease. Workers
  must never write `todo.md`, allocate IDs or create plans for new tasks.
- Record a durable journal in authoritative `.plans/` (outside the board,
  e.g. `parallel-run.json`) with each task's ID, plan path, dependency IDs,
  plan owner, worker identity/session, allocator reservation, worktree real
  path, branch, base commit, task commit IDs, integration result and rewritten
  cherry-pick IDs, verification commands/results, next action and timestamp.
  Write it transactionally. The journal is not a second board: board state is
  authoritative for status; reconcile it with the journal on restart. The
  coordinator owns journal writes. Do not write secrets into it.

## Discovery and allocator interface

The project must explicitly identify its allocator in its own instructions
(or an explicit user configuration), including how to call it and how it
isolates work. Do not guess project commands, filesystem layout, data paths,
servers or cleanup procedures. An allocator must offer equivalent semantics:

1. **Acquire/reserve** (task ID, unique owner, requested base commit):
   exclusively reserve a distinct worktree and task branch, return absolute
   worktree path, branch, actual base SHA, owner and reservation token.
   Allocation must be atomic across simultaneous requests and refuse a
   duplicate owner/worktree/branch or dirty/unfamiliar destination. No
   allocator may reset, clean, stash or overwrite existing work.
2. **Inspect/recover** (token or worktree/branch): report ownership, current
   status, worktree cleanliness, branch/base and whether resources/worker are
   active, including after coordinator restart. Unknown status is ambiguous,
   not free. The project owns runtime isolation (ports, databases, fixtures,
   services) and its cleanup.
3. **Release** (token, owner): safely relinquish only after the coordinator
   proves work is integrated or explicitly preserved, and the worker and its
   resources are stopped. Refuse mismatched ownership or unknown state.
   Preserve branch and worktree when integration, tests, or cleanup fail.

Verify the allocator with a harmless acquire/inspect/release preflight and
verify the integration checkout is safe. Failure, uncertain isolation, absent
host delegation permissions, or missing lifecycle operations -> **serial
fallback** without disturbing any active resources. Never invoke a universal
allocator inferred from this skill.

## Authoritative plans via symlink

Every worker gets a dedicated worktree and task branch based on a documented
integration base, but shares **one** authoritative `.plans/` directory.
The project allocator may expose it as a directory symlink at
`<worker-worktree>/.plans`. Resolve the realpath on both sides; require the
worker-visible directory to resolve to the canonical `.plans` realpath.
Use absolute symlink targets (or verified relative targets with correct
resolution). Do not replace an existing file, directory, or conflicting
symlink at that location. A symlink exposes the **entire** board and all
plans for writing: it provides convenience, **not access control**.
Before dispatch pass both `<worker-worktree>/.plans/<assigned-plan>` and
`<canonical-plans>/<assigned-plan>` plus the explicit restrictions:

- Worker may **only** edit the assigned existing plan and task source files
  in its own worktree, never `todo.md`, any other plan, the journal, or
  task IDs. Do not modify or commit the shared plans through the worktree.
- Coordinator prepares or expands a draft **before** handing plan ownership
  to an implementation worker; planning can be assigned separately to one
  exclusive planner (without implementation), with coordinator-mediated
  capture. A worker must not implement a draft.
- Plan editing ownership transfers coordinator -> one worker -> coordinator
  with durable journal transitions and an explicit handoff. Coordinator never
  edits a plan while a worker owns it. Unexpected worker death requires
  explicit confirmation of termination before ownership recovery. Workers
  report newly discovered work; only the coordinator captures IDs/plans/rows.
- For tracked `.plans/`, do not silently change repository tracking policy.
  Avoid cherry-picking any worker plan/board changes. The coordinator alone
  handles tracked plan updates in the integration checkout (after handoff),
  commits them under the repository's policy, and never force-adds ignored
  files. For the default ignored `.plans/`, plans/board/journal remain local
  and untracked; **commit only task source changes**.

## Scheduling

1. Under the exclusive coordinator lease, read and validate the board,
   prepare/expand draft plans to ready (one planner owns each draft during
   expansion), and identify dependencies in the ready plans' Context and
   prerequisites section as `Depends on: <IDs or none>`. Record them in
   the journal. This requires **no board migration**. Unknown dependencies,
   invalid references and dependency cycles block implementation until
   resolved; capture a concrete unblock action.
2. A dependency is satisfied **only** after its result is integrated into
   the integration checkout, post-integration verification has passed,
   and the coordinator has reconciled the Done board transition. A worker
   reporting success, a branch existing, or a cherry-pick alone never clears
   the dependency.
3. Schedule ready Todo items by priority then ID, preferring independent
   tasks. Compare predicted file touch sets, shared interfaces, schema
   migrations, tests, external services, fixtures and any shared resources.
   Unknown or overlapping effects -> serialize, even if no explicit dependency
   is listed. Record conflict decisions in the journal. Cap active workers at
   configured concurrency (default 2); consider new work after every finish,
   blocker, integration or completion. One worker owns one task/plan.
4. Claim with `board.py move ... in-progress --notes "owner=<worker>;
   updated=<UTC>"`, validate, reserve worktree, verify returned base/owner
   and plan symlink, then launch. On reserve or launch failure, verify no
   worker started and no reservation remains before returning to Todo;
   otherwise mark Blocked with a specific recovery action and retain the
   reservation details. Never hand out the same worktree twice.
5. Distinguish **done** (no Todo, draft, runnable, active or recoverable
   work), **waiting** (active workers/integration), and **blocked** (tasks
   remain but dependencies/resources/unknowns prevent dispatch). Do not
   silently skip draft items or report completion while blocked work remains.

## Worker handoff, serial integration, verification

Worker follows project instructions in its isolated worktree, commits *only*
task code to its branch, records progress and evidence in its assigned plan,
and returns: task ID, owner/token, worktree, branch, original base SHA,
ordered commit SHAs, test commands/results, limitations, discovered tasks,
and explicit handoff. Worker never moves board rows or marks Done.

The coordinator takes back plan ownership, checks the task branch and
integration checkout, reviews the diff and journal, and integrates **one
task at a time**, preferably cherry-picking the task commits (preserves
authorship, unlike copying files). Require a clean, safe integration checkout
and do not reset/clean/stash or overwrite unfamiliar uncommitted work.
On conflicts: preserve the worker branch and partial integration state for
manual resolution, record the exact point and block further integration.
After integration rerun all acceptance checks in the **integrated** checkout,
plus affected cross-task regression checks, inspect scope and validate the
board. Worker-side tests alone cannot justify Done. Record cherry-picked SHAs
because they differ from source SHAs; confirm integrated tree/patch identity
before any future reapply, never infer it from SHA equality alone.
Only then mark Done and validate; capture follow-up plans/rows through the
coordinator. Release resources only after verifying the worker stopped and
all work is integrated or explicitly preserved. Preserve everything when
release/inspection cannot prove safety.

## Interrupted operations and recovery

On restart, take the exclusive lease only after confirming the previous
coordinator is inactive, inspect board, journal, allocator and Git branch
history, and reconcile each task before scheduling. Never assume an
apparently stale worker is dead from elapsed time. Preserve ambiguous
worktrees, branches and plan edits; block and request explicit recovery
when uncertain.

- **Claim / allocator / launch failure:** distinguish not-started from
  uncertain-started; return to Todo only after proving no worker or live
  reservation, otherwise Blocked with owner/token and recovery instructions.
- **Worker interruption:** inspect its session and worktree, preserve
  commits and assigned plan, and transfer plan ownership only after its
  termination is proven; restart from evidence, not a fresh worktree guess.
- **Coordinator interruption:** second coordinator must refuse while
  lease/ownership is ambiguous; reconcile journal and board before takeover.
- **Failed checks / integration conflict:** do not mark Done; keep commits
  and worktree, retain failed commands/results, and block with next action.
- **Crash between cherry-pick and board Done:** first inspect integration
  history/tree and evidence; if integrated, verify again and complete without
  cherry-picking twice. If partial or ambiguous, block for reconciliation.
- **Allocator release failure:** keep worktree/branch/token recorded and
  intact, even if board says Done; retry only after safe inspection.

## Regression exercise

Use an isolated temporary Git repository and a project-supplied **fake**
allocator with the same contract to exercise: two independent ready tasks
running simultaneously against a symlink to one canonical `.plans/`, plus a
third task depending on the first; confirm the third cannot start before
integration and verification. Check one coordinator/ID writer, second
coordinator refusal, distinct worktrees, exclusive plan ownership, the
concurrency cap, draft preparation, allocator collision/failure, failed
integrated tests, merge conflicts, interrupted worker/coordinator, and
restart after cherry-pick but before Done. Assert ignored plans remain
untracked and tracked-plan policy stays unchanged. Run
`python3 -m unittest discover -p 'test_*.py'` and existing serial Do All
checks. If the host or allocator cannot support this exercise, do **not**
claim that parallel execution has been validated.
