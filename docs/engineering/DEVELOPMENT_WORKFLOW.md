# Workflow

## From Request to Result

1. Define the result of the current task and its verification criteria. Read the relevant materials and check the Git state.
2. Separate confirmed facts from proposals. Clarify uncertainties that affect product behavior or significant costs; explicitly label other assumptions.
3. Make a short plan for complex work. Create a detailed specification in `specs/` if it helps align and verify the task.
4. Make coherent changes in small increments. Preserve other people's changes and account for changes made in parallel.
5. Verify the result against the task criteria and review the final diff. Fix any issues found, then repeat the affected checks.
6. Update documents whose facts have changed and, if needed, `STATUS.md`. Report the result and its practical limitations.

This workflow does not require separate approval for every local action. Significant product decisions and actions beyond the granted authorization require user involvement.

## Sources and Decisions

- Preserve source material without paraphrasing. Link later clarifications to the requirements without rewriting the original after the fact.
- Requirements, specifications, and ADRs have an explicit status. An agent's proposal does not automatically become an accepted decision.
- Support significant technical decisions with options, reasoning, consequences, and sources. Use a decision log (ADRs in `docs/decisions/`) for this.
- If documents conflict with the user's current request, clearly state the discrepancy and update related records within the scope of the task.

## Checks and Review

First run checks directly related to the change. Expand the set if shared contracts or integrations are affected, or if significant risk remains. When required checks become available in the project, run them all.

When fixing a bug, where possible confirm the original failure and that it no longer occurs after the change. A test should check expected behavior, not reproduce the implementation text. Verify small documentation changes by checking content, links, and the diff; do not create a test environment for them.

For reviews split across reviewers or modules, or likely to be interrupted, record results with the `review-checkpoint` skill: a result is complete only when it covers its whole unit, edits to the reviewed sources or requirements make it stale, and an interrupted review resumes only unfinished or stale units. Independent review is useful for significant or risky changes: provide the requirements, task boundaries, diff, and check results. The reviewer first analyzes the result without editing it. A finding must identify the affected location, evidence of the problem, its consequences, and a proposed fix. Do not create findings just to increase their number. If there was no independent review, do not call a self-review independent.

Implementation is complete when its criteria have been met, applicable checks have passed, and related documents reflect the result. Record the evidence, commit the task's finished files locally (see the commit rule in [AGENTS.md](../../AGENTS.md)), and move the task to `review`; implementation completion does not by itself mean acceptance. If a criterion or required check remains open but the result is usable and verified, move it to `partial` and list the open items instead. Any unchecked item remains an explicit limitation; do not record it as successful.

User acceptance is the default gate from `review` to `done`. A user may explicitly authorize acceptance in advance, with a stated scope and conditions; record that authorization and the evidence that its conditions were met in the task's Result. A request to implement work does not by itself delegate acceptance. Independent review supplies evidence for acceptance and does not grant acceptance authority.

Dependent work may start once its prerequisite is in `review`, unless the prerequisite requires acceptance first; a `partial` prerequisite allows only dependents that do not need its open items. The user's acceptance check then runs alongside further work; neither `review` nor dependent work makes the prerequisite `done`. See [TASK_FORMAT.md](TASK_FORMAT.md) for the status and dependency rules.

When working autonomously, do not stop at the first task that waits for the user. Determine which tasks can proceed and which wait for a user decision, action, or acceptance; continue with the former, and report the latter in `STATUS.md` under Waiting on the User.

## Context, Limits, and Handoff

Store durable information in documents and Git, not only in chat history or a tool's private memory. Before continuing, compare `STATUS.md` with the actual files: the status may be outdated. Read only relevant sections, use search, and limit log output. Where the client resends the conversation context with each request, as Claude Code does, a long session or worker with large tool outputs costs more on each later step; the context rules in [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md#context-and-usage) apply to the main session as well as to delegated work.

After finishing a task, you may start a new session; this is not required after every edit. When handing off unfinished work, update `STATUS.md` with what is done, remaining work, obstacles, check information, and the next concrete step. Replace the sections whose facts changed instead of appending a new dated section (see the layout in [TASK_FORMAT.md](TASK_FORMAT.md)). Refer to existing materials instead of repeating the entire history. A handoff states the files and sections the next agent must read, so it does not rediscover them. When work stops at a usage limit, record this state before stopping; a tracked task whose required checks did not all run moves to `partial`, not `review`.

`ROADMAP.md` answers “what is ahead” and individual task files hold each task (see [TASK_FORMAT.md](TASK_FORMAT.md)); `STATUS.md` answers “what is happening now.” Git preserves change history, and ADRs preserve the rationale for significant decisions. Do not maintain several identical logs in parallel. Group each commit as one logical result with its required checks and documentation.

For delegated work, each worker edits only its assigned implementation area and any task file explicitly assigned to it. Each task file has one writer at a time. The main agent owns shared `ROADMAP.md` and `STATUS.md` updates, integrates workers' final facts, and keeps task and roadmap statuses consistent in the integration change. Workers return evidence and proposed status updates instead of editing these shared files concurrently. Shared bookkeeping therefore does not force otherwise independent implementation areas to overlap.

## Report

Briefly state what was achieved; which files changed and why; which checks were run and with what result; and what was not checked or remains unresolved. Add rationale and consequences for a significant decision. For delegation, use the format in [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md).

Empty sections, a full command log, and a retelling of internal reasoning are not required. Verifiable facts that let someone assess the result and continue working are enough.

## Additional Instructions and Skills

Keep general, persistent rules in [AGENTS.md](../../AGENTS.md). Store detailed processes understandable to people in `docs/engineering/` and read them as needed for each task.

Add a skill when there is a useful repeatable process. Place tool-specific instructions, commands, and settings in a location supported by that tool after checking the current documentation. Do not independently copy a shared process for each AI: an adapter should refer to a single document.

Do not create skill directories, MCP, hooks, or permission settings in advance without a specific need; add an agent role only by the recurring-task test in [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md#role-profiles). Do not move rules from a personal environment into the repository as mandatory rules for everyone.
