# Tasks and Roadmap

This document defines how planned work is recorded so that a person or an orchestrating agent can choose the next task, see what can run in parallel, and verify a result without rereading the whole history. It sets the format only; it does not create a roadmap or tasks.

## Files

| File | Answers | Owner of the facts |
| --- | --- | --- |
| `ROADMAP.md` | What is ahead: milestones in order and the tasks in each | Order, milestone goals and exit criteria, task index |
| `tasks/T<NNN>-<slug>.md` | What exactly one task requires and what came out of it | Everything about that task |
| `STATUS.md` | What is happening now: active milestone and task, obstacles, next step | Current state only |

Requirements, architecture, and decisions live in their own documents. Tasks and the roadmap link to them and do not restate or change them.

## Milestones

A milestone is a group of tasks that ends in a state that can be run or checked as a whole, not merely a count of finished tasks. Each milestone is a natural acceptance and review point.

Each milestone in `ROADMAP.md` has:

- an identifier `M<k>` and a short name;
- a goal: what becomes possible when it is done;
- exit criteria: observable conditions that are checked before the milestone is accepted;
- its tasks.

## Task Identifiers and Size

- Identifiers are `T001`, `T002`, … in creation order. They are never reused or renumbered, even if a task is cancelled or moved to another milestone.
- The file name is the identifier plus a short kebab-case slug, for example `T007-session-storage.md`. The slug may change; the identifier may not.
- A task is small enough to be completed and verified in one working session, and large enough to produce a result that can be checked on its own. If it cannot be verified without another task, merge them or split differently.

## Task File

Every task file starts with this front matter and contains these sections in this order.

```markdown
---
id: T000
title: Short imperative title
milestone: M0
status: planned
depends_on: []
area: []
---

# T000 — Short imperative title

## Goal

The result this task produces, in one or two sentences.

## Sources

Links to the requirements, specification sections, and decisions this task implements. Do not restate them here.

## Scope

In scope: what this task changes.
Out of scope: what it deliberately leaves to other tasks.

## Acceptance Criteria

1. Observable conditions only: behavior, outputs, files, or check results that anyone can confirm.

## Checks

The exact commands or manual steps that confirm each criterion. If a required command does not exist yet, say so; do not invent one.

## Open Questions

Decisions this task needs from the user or from another document. Write "None" if there are none.

## Result

Filled in when implementation is complete and kept current: it describes the task's present state, not the history of reaching it. Include a short summary of what was done, changed files, the outcome of each acceptance criterion (verified / not verified / failed) with its evidence, limitations, and, if delegated, the tier, model, and effort used. For a `partial` task, list each open item, why it is open, and what would close it. When a later review or correction changes a fact, edit the affected statement in place instead of adding a dated section beside it; Git history and review reports keep the history. Record acceptance separately: who accepted the result and when, or the explicit prior authorization and the evidence that its conditions were met.
```

### Front Matter Fields

| Field | Meaning |
| --- | --- |
| `id` | The task identifier; equals the file-name prefix. |
| `title` | Short imperative title; matches the heading and the roadmap entry. |
| `milestone` | The milestone the task belongs to. |
| `status` | One of the statuses below. |
| `depends_on` | Identifiers of tasks whose outputs this task consumes or whose changes it builds on. List only real dependencies, not preferred order. When a dependency is satisfied is described in [Order and Parallelism](#order-and-parallelism). |
| `accept_before_dependents` | Optional; `true` when dependents must wait for the user's acceptance of this task. Set it during planning for results that are costly to rework once built on, such as requirements, decision records, contracts, or designs, or when the user asks. Omitted means `false`. |
| `area` | Implementation paths or glob patterns assigned to the task's worker, for example `src/auth/**`, plus its task file when that worker is assigned to edit it. State them precisely enough to check parallel editing boundaries. Shared `ROADMAP.md` and `STATUS.md` are owned by the main agent and are not automatically part of every worker's area. |

### Statuses

| Status | Meaning |
| --- | --- |
| `planned` | Defined, but a dependency is not yet satisfied or an open question is unresolved. |
| `ready` | All dependencies are satisfied and there are no open questions. |
| `in_progress` | Work has started. |
| `blocked` | Work started but stopped without a usable result; the reason is recorded in the task and in `STATUS.md`. |
| `partial` | The agent finished what it could and verified it, and the result is usable, but an acceptance criterion is unmet or partly met, a required check could not be run, or a blocker remains. Result lists each open item. |
| `review` | Every acceptance criterion is met, every required check has run and passed, and nothing blocks the result. It awaits the user's acceptance. |
| `done` | Accepted by the user, or under explicit prior acceptance authority whose conditions are met and recorded. |
| `cancelled` | Will not be done; the reason is recorded in the task. The identifier stays reserved. |

When implementation stops, choose the status by answering in order:

1. Are all acceptance criteria met and all required checks run and passed, with no blocker? Then `review`.
2. Otherwise, is there a usable, verified result whose open items are listed in Result? Then `partial`.
3. Otherwise, `blocked`.

When a status changes, the main agent keeps the task's front matter and its roadmap entry consistent in the integration change. A worker may update its assigned task file or return a proposed status, but must not concurrently edit the shared roadmap. Each task file has one writer at a time; the main agent integrates final facts after the writer hands it back.

Implementation completion moves a task to `review` or `partial`, not automatically to `done`. A `partial` task returns to `in_progress` when its open items are worked on; the user may also accept it as `done` with its listed open items, or move them into new tasks. A general request to implement work is not acceptance authority. Independent review is evidence, not acceptance. If acceptance was explicitly authorized in advance, record the user instruction, its scope and conditions, and how those conditions were met before marking `done`.

## Order and Parallelism

- A task can start only when it is `ready`.
- A dependency is satisfied when it is `done`, or when it is `review` and does not have `accept_before_dependents: true`. The user's acceptance check runs in parallel with dependent work.
- A `partial` dependency satisfies a dependent only if the dependent does not consume any of its open items. Record this in one line in the dependent task's Scope, naming the prerequisite and the open items it does not need.
- The user may let a dependent start past `accept_before_dependents` or past open items it consumes. Record that instruction, with its scope, in the dependent task's Scope.
- If the user rejects a prerequisite or changes its result, re-check the dependents that started on it and record which ones are affected.
- Two `ready` tasks may run in parallel only if neither depends on the other, directly or through other tasks, and their `area` patterns do not overlap. If either `area` is empty or unclear, run them sequentially.
- Workers edit their assigned areas only. The main agent serializes shared roadmap and current-status updates, so those bookkeeping files do not create an artificial overlap between independent worker areas. Any other shared file still needs a single writer or sequential integration.
- The order of tasks in `ROADMAP.md` is the default order among `ready` tasks. Dependencies, not list position, decide what is allowed.

## ROADMAP.md Layout

```markdown
# Roadmap

## M1 — Short name

Goal: what becomes possible.

Exit criteria:
1. Observable condition.

| Task | Title | Depends on | Status |
| --- | --- | --- | --- |
| [T001](tasks/T001-slug.md) | Short imperative title | — | planned |
```

## STATUS.md Layout

`STATUS.md` describes the present. Rewrite it rather than append to it: replace sections whose facts changed, and remove resolved items and finished-run narratives once their facts live in task files, `ROADMAP.md`, decision records, or Git. Do not keep superseded history sections. Its length follows the amount of current work; when detail grows, move it to the owning record and link to it.

```markdown
# Status

Updated: YYYY-MM-DD

## Current Focus

Active milestone, tasks in progress, and who works on them.

## Waiting on the User

Decisions, reviews, and external actions needed, each linked to its owning record.

## Obstacles

What blocks progress and why.

## Next Step

The next concrete action.
```

## Rules

- Acceptance criteria must be observable. Words such as "works well", "clean", or "robust" are not criteria unless they are tied to a check.
- A task does not introduce new requirements or decisions. If planning or implementation reveals one, record it as an open question and resolve it in the owning document first.
- Changing a task's goal, scope, or acceptance criteria after it is `ready` is a planning change: record the reason in the task and update dependents if they are affected.
- When a confirmed decision or requirement changes, update the task files it affects in the same change, or at the latest before any of them starts. Where a task file disagrees with a newer confirmed decision, the decision wins; record the discrepancy and correct the task before work relies on it.
- A task's acceptance criteria must be achievable from its own scope and the outputs of its dependencies. They must not require results of tasks that depend on it, directly or through other tasks.
- Plan so that work agents can do is not held behind work only the user can do. Put user-only steps, such as decisions, external accounts or credentials, deployment, real devices, or manual acceptance checks, into their own tasks or clearly marked criteria, and make only the tasks that consume their outcome depend on them.
- Finished tasks keep their Result section; do not delete task files to tidy the folder.
