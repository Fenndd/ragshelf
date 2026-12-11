# Working with Subagents

## Operating Sequence

For substantial work, use this sequence. Choose useful assignments, not an agent count; there are no policy quotas, target proportions, or artificial concurrency limits. Respect actual tool and session limits.

1. Establish the requested result, confirmed requirements, dependencies, and observable checks. Use bounded investigation to discover facts; ask the user about material product decisions outside existing authorization.
2. Identify coherent results to delegate: investigation, implementation, diagnosis, documentation, or verification. Apply the client-specific tiers below: Codex uses Luna and Gemini uses Hydrogen for bounded implementation with known contracts and checks; Claude uses Haiku for collection and Sonnet for engineering judgment. Separate collection from judgment when it yields a useful assignment. Before retaining substantial execution in the main session, identify a concrete reason, such as an unavailable tool or inseparable context that makes handoff ineffective. Keep short actions and coordination in the main session; do not create an agent for every command or fragment a result into uncheckable pieces.
3. Decide scheduling separately. Run independent assignments in parallel where supported; delegate dependent stages sequentially after checking the preceding output. A shared contract or sequential dependency does not require the orchestrator to implement everything itself.
4. Choose the lowest tier that fits each assignment: Codex and Gemini tier 1 for bounded execution and tier 2 for a justified advantage exception; Claude tier 1 for collection and tier 2 for engineering judgment; tier 3 or 4 only for one narrow question. Choose for each assignment, not for a wave, batch, or parent task.
5. Give the executor the brief below and explicitly apply the client's model and effort settings where supported. Do not inherit the orchestrator's settings accidentally.
6. Inspect the result and evidence. Resolve missing checks or conflicting claims before accepting a significant conclusion, without repeating the executor's entire investigation. At each hand-back, commit the accepted finished part locally under the repository's commit rule before assigning work that builds on it. Executors do not commit unless their brief says so.
7. After a stronger agent resolves its question, return ordinary implementation, documentation, and checks to the working default. Integrate results and update the owning task/state documents.

An orchestrator reads the sections it needs and its client's section before delegation. An executor reads only [SUBAGENT_DUTIES.md](SUBAGENT_DUTIES.md); it needs this policy only if it will delegate. Do not reread unchanged policy during every step of the same assignment. This is advisory routing through existing tools, not an enforced router.

## Orchestrator and Executors

The selected main-session orchestrators are GPT-6.1 Sol at low effort in Codex, Sonnet 5.5 or Opus 5.5 at high effort in Claude, and Gemini 4 Neon at medium effort in Gemini (Gemini CLI and Antigravity). These are user-selected session settings; this repository does not switch the main session. The working defaults are GPT-6 Luna max in Codex (tier 1), Gemini 4 Hydrogen medium in Gemini (tier 1), and Sonnet 5.5 high in Claude (tier 2). Tier 2 is GPT-6.1 Sol medium in Codex and Gemini 4 Neon medium in Gemini for an explicit advantage exception or independent review/verification; Claude tier 1 is Haiku 5.5 high for collection and mechanical work. Keep the model and effort set fixed unless the user changes it.

The orchestrator interprets the request, coordinates dependencies, assigns work, checks evidence, and owns integration and the final report. It may delegate a bounded integration stage, contract analysis, planning question, or independent review when that requires reasoning it cannot reliably supply. Responsibility for concurrency, security, or cross-component correctness does not oblige it to personally implement those changes. Product behavior remains governed by confirmed requirements and the user's decision authority.

Executors perform most substantive work at their client's working default. Codex Luna and Gemini Hydrogen may exercise engineering judgment within a known contract and meaningful checks; solution discovery and difficult diagnosis may justify tier 2 (Sol or Neon) as described below. Claude Sonnet performs engineering judgment, with Haiku supplying facts, inventories, check outputs and precisely specified edits. Executors may choose implementation details within the brief and existing requirements. Report new product requirements or significant unapproved decisions as proposals. Implementation stays roleless: the brief defines the role and the tier follows difficulty. Role profiles are limited to the predeclared sets in [Role Profiles](#role-profiles), [Codex Agents](#codex-agents) and [Gemini Agents](#gemini-agents). Do not bundle unrelated work into one stronger-model assignment.

## Choosing a Tier

Every assignment has one tier, chosen for that assignment rather than for a wave, batch, or parent task. Choose the lowest tier whose description fits. Most assignments are tier 1 or tier 2. Tiers 3 and 4 answer one narrow question with a stronger model or effort; they never carry a feature, module, broad review, or audit. A stronger model given a broad assignment spends its capacity on routine work that a lower tier does equally well, so keep it for the part that actually needs it.

Decide the model tier and effort from reasoning difficulty and available checks, independently of tool requirements. Separately identify the concrete capability the child needs: use the minimum native per-child control the client supports, and put task-specific rules in the brief and name required skills. Avoid combinatorial capability profiles. For Codex and Gemini, check for a concrete tier-2 advantage (Sol or Neon) before falling back to the tier-1 default (Luna or Hydrogen); if none applies and the work has a known contract and meaningful checks, use tier 1. In the existing brief, give one short reason: the contract/checks that make tier 1 sufficient or the hard part that warrants tier 2. This needs no separate routing call or report. Use only verified capability options below. A missing capability does not by itself change the model tier or justify tier 2.

| Tier | Use for the delegated task |
| --- | --- |
| 1 — client-specific base | All clients: search, facts, inventories, specified checks and established edits. **Codex and Gemini working default:** bounded implementation with a known contract and meaningful checks, including functions, CRUD, local refactors, diagnosed fixes, tests, documentation and known API integrations. **Claude:** collection and mechanical work whose result is directly checkable. |
| 2 — client-specific judgment | **Codex and Gemini:** explicit tier-2 advantage exception under the criteria below, plus independent reviewer/verifier roles. **Claude working default:** implement, diagnose, review, test, design or document a bounded result needing engineering judgment; normal design choices and competing initial hypotheses belong here. |
| 3 — narrow hard question | Answer one stated question, such as an invariant, protocol, contract, root cause, or choice between concrete alternatives, that tier 2 could not settle or that available checks cannot discriminate. The deliverable is the answer with evidence and, at most, the narrow implementation that itself needs that reasoning. |
| 4 — exceptional | Answer a focused question only when every condition of the tier-4 gate holds. |

### Tier-2 Advantage Exceptions (Codex and Gemini)

Use Codex Luna max or Gemini Hydrogen medium for bounded work when the contract and meaningful checks are known. Local implementation choices within that contract do not require escalation. Select tier 2 (Codex Sol medium or Gemini Neon medium) directly when a concrete advantage is known; no tier-1 trial or failed attempt is required. Its brief states that advantage: architecture, solution discovery or competing design alternatives; nontrivial root-cause diagnosis; multi-step autonomous terminal or environment work with an uncertain sequence; complex coupled changes or constraints; weak correctness checks; high correction cost, such as a security-sensitive change or data migration; or demonstrated tier-1 failures on analogous work. Explain the actual difficulty or cost, not just the topic label. Independent reviewer and verifier roles stay tier 2 without needing an implementation exception.

A tier-2 executor may own substantive implementation from the outset for these cases. It may establish a diagnosis, invariant or implementation contract, or finish the hard implementation as one coherent unit; no mid-unit handoff is required. Once the hard part is resolved and its checked contract is clear, give bounded follow-up to tier 1 (Luna or Hydrogen) when the handoff is worthwhile; do not extend tier 2 to unrelated routine work. Tier-1 executors report missing decisions or stalled progress with the failed checks, hypotheses and attempts so far. The orchestrator improves the contract, environment or checks, or assigns a justified tier-2 exception; never retry the same blind approach. Missing authority is a decision gap, not permission to invent behavior.

### Signals for a Higher Tier

Consider tier 3 when a specific question can be stated and one of these holds:

- Two tier-2 attempts, or an implementer and an independent reviewer, reach conflicting conclusions on the same question, and no discriminating check is available.
- The same defect or failure survives two tier-2 correction rounds after the brief, environment, and checks were improved.
- Correctness depends on reasoning about interacting constraints, for example ordering, concurrency, a security property, or a data migration, that the available tests cannot distinguish.

An executor that meets such a question stops and reports it with evidence instead of guessing; the orchestrator decides the escalation and writes the narrow brief. The topic's label, file count, context volume, tool availability, consequences, parent model, or lack of confidence alone does not set the tier; high consequences call for stronger checks and independent verification. Missing requirements, access, data, or a usable brief are not reasoning gaps. Diagnose a failed check first: improve the brief, environment, implementation, or verification as appropriate.

For tier 3, "important architecture work" is not a question. "Determine whether these two ordering guarantees can both hold under the documented interleaving; the available test cannot distinguish the candidate protocols" states a question and a verification limitation. If no such question can be stated, use the client's working default or a justified tier-2 exception with bounded investigation instead of a stronger model as insurance.

### The Tier-4 Gate

Record all of the following in the brief before selecting tier 4:

1. The narrow question or artifact and its boundaries.
2. The concrete reasoning difficulty that makes tier 3 inadequate, supported by known interacting constraints or unresolved contradictory evidence. A failed tier-3 attempt is useful but not required when the difficulty is clear in advance.
3. Why an incorrect answer would be costly or hard to detect **and** why available checks or independent review at tier 3 cannot adequately resolve that difficulty.
4. How the orchestrator will obtain adequate verification before integration, including a bounded independent check if it cannot assess the reasoning itself.

If a condition is absent, use tier 3 or below and improve verification. A tier-4 failure returns the unresolved issue and evidence to the orchestrator; it does not authorize repeating a broad request.

### Return to the Working Default

A tier-3 or tier-4 assignment ends at its stated deliverable. Usually it returns a conclusion, invariant, diagnosis, or proposed contract with evidence and uncertainty. Direct edits are allowed when the narrow implementation itself needs that reasoning and the brief assigns those paths. Do not automatically extend the stronger agent's assignment into surrounding code, routine tests, documentation, or follow-up work; give those steps to the working default. Reusing a stronger agent for another difficult question requires a fresh, specific justification. Do not resume it for routine work merely because it has context.

## Brief and Coordination

Each brief is a short contract: the **objective** (result or question), tier and client-specific exception reason when applicable; the **implementation contract** (expected behavior, constraints and non-goals); the **acceptance evidence** (completion criteria and proportionate checks for the coherent unit, reusing a passing result while its relevant source is unchanged); the **output** format and size (the compact result in [SUBAGENT_DUTIES.md](SUBAGENT_DUTIES.md), which the executor is told to read); and the **ownership and boundaries** (required sources, relevant confirmed decisions, read-only mode or the exact paths it may edit, and tools or sources it may not use). Do not require a separate test for every small edit or a full suite when narrower checks provide sufficient evidence. A brief that omits a needed contract element invites duplicated or out-of-scope work. A tier-3 or tier-4 brief states the question, the signal or gate conditions that justify it, and the expected answer; it does not hand over a feature or an area to work through. Provide minimal sufficient context instead of copying the entire history. Clarify who owns a shared contract before dependent implementation; bounded proposals and investigation use the fitting client-specific tier.

Parallel editors own disjoint implementation areas; two writers never edit the same path unless the brief names one as the integrator and the other returns its change instead. The orchestrator is the single writer/integrator of shared `ROADMAP.md` and `STATUS.md` facts; assign each task file to one writer. See [task areas and acceptance](TASK_FORMAT.md). Run dependent changes sequentially. Use an isolated checkout only when needed; do not create duplicate implementations without a concrete reason. Executors respect their boundary even when broader edits seem helpful. When a result needs a change outside the executor's area, the executor makes it only if the brief names that path; otherwise it returns the needed change in its report, and the orchestrator applies it or extends the area. With a single writer, the orchestrator may simply extend the area and record it in the task.

### Subagent Duties

Executors follow [SUBAGENT_DUTIES.md](SUBAGENT_DUTIES.md), which also defines the compact structured result (verdict, `file:line` evidence, checks, coverage, details file). Accept that result instead of requesting logs or transcripts; ask for the details file only for a claim you cannot assess. A multi-reviewer review that may be interrupted or outlive edits can use the `review-checkpoint` skill; independent verification of a finding stays a separate agent.

Keep every common mandatory guardrail (safety, restricted data, scope, tests, reporting, commits) in the instructions every executor loads. A rarely used role rule may move into a named skill only as a pilot. The always-loaded instructions then name the skill, state when it applies, and say that it is mandatory in that case. A worker whose task meets that condition and cannot load the skill stops and reports; a missing skill is never optional. Check in the logs that the skill was actually loaded for the tasks that needed it. By default a reviewer gets the brief's criteria and the change itself, in a clean context, and not the author's verdict, summary or reasoning; hand it the author's account only when the review question is about that account.

## Verification and Integration

The orchestrator inspects relevant original source sections, significant assumptions, diff, and checks proportionally to risk. A summary or "done" message alone is insufficient. Verify important cited locations; do not reread every file to reproduce the worker's effort. Reports should allow checking results without repeating the investigation.

When the orchestrator cannot reliably assess a substantive claim, delegate a bounded independent review at Sol medium in Codex, Neon medium in Gemini, or the fitting tier in Claude. Give the reviewer requirements, sources, result/diff and checks without treating the implementer's conclusion as established. Apply the same tier gates to reviews and implementation. Independence means a separate assessment, not a renamed self-review.

When agents disagree, identify the conflicting factual claim, contract, or invariant; inspect its owning source or obtain a discriminating check. Disagreement alone does not justify escalation. Record unresolved uncertainty instead of accepting consensus or an unsupported stronger-model answer. New product decisions still require user authority. Implementation completion and acceptance are distinct; follow [the workflow](DEVELOPMENT_WORKFLOW.md) and task status rules.

## Context and Usage

In clients that send the conversation context with each model request, usage grows roughly with requests × context size, summed over the main session and every agent it starts. Claude Code works this way according to its cost documentation, and its local session logs show cache reads as most of the input. In Claude Code a subagent or workflow agent also has its own context and draws on the same plan limits. Check other clients' documentation before assuming the same behavior. Apply these rules without lowering the acceptance criteria or skipping checks; a cheaper run that hides a defect or an unverified claim is not a saving.

- **Size fan-out by distinct results.** Launch one agent per coherent result or independent question rather than per file or mechanical item. Each agent pays its own startup context, so group small items that share sources and need no separate judgment. Separate verifiers per finding are legitimate when independent judgment is the point of the check, for example confirming or rejecting review findings; choose that deliberately rather than by default. There is no agent quota, but each additional agent needs its own reason; an active session or tool size guideline still applies.
- **One owner per question.** Before launching, check the agents already running or finished in this session for the same question or area. Continue that agent with a follow-up instead of starting a duplicate, but only while its cache is warm (about 5 minutes after its last activity for a subagent) or when the answer needs its large context; otherwise start a fresh brief with the persisted results. Do not relaunch an identical brief after a failure or a missing answer; first improve the brief, environment, or check, or resolve the gap yourself.
- **Bound context.** Read the relevant section of a large file instead of the whole file, and do not reread a file that has not changed since you read it. Filter, count, or limit command output before it enters the context. First use the project's native options and a targeted extraction, for example a quiet flag or a search for failure lines, and keep the command's true exit status: a pipe reports the filter's status unless the shell preserves the original. An output digest or exact-command filter is opt-in for a project only after it shows an end-to-end benefit there at equal quality; it is not a default. Return compact findings, never whole files or full logs.
- **End assignments at their deliverable.** A worker stops when it has returned its result; follow-up on a different question gets a fresh brief rather than an ever-growing context. Before compacting or handing over a long session, record the durable state in the owning document so the next context starts small.
- **Respect usage limits.** The usage guard ([USAGE_GUARD.md](USAGE_GUARD.md)) tells every agent, subagents included, to write a checkpoint when account usage reaches 90%, and tells a new session once to read unfinished checkpoints; follow its notices without stopping: at a notice launch only planned units and record each new subagent (unit, agent id when known, checkpoint path) in `orchestrator.md` before or right after launching it, and record each commit hash and unit status there. Read-only agents get no notice; their results return to you, so record them. When a request is refused for a usage or rate limit, stop launching new agents and do not retry in a loop. Record what is complete, what is unverified, and the next step in the owning task or status document. Where the client resumes by itself after the reset, let it resume instead of relaunching: documented Claude Code behavior is that an interactive or Desktop Code-tab session on a subscription waits and continues, and a Workflow run pauses at the limit and replays finished agent calls, but `-p`, background and scheduled runs do not, and neither does a limit that resets more than a day away. Check the installed version's documentation. Otherwise continue after the reset or when the user decides. A resume after the reset reads the whole context uncached because the cache has expired, so when accepted units are persisted and the context is large, a fresh session that starts from those units is cheaper than resuming. A finished worker's handback can exist only in its session's context, so persist each accepted unit with its evidence (the guard's checkpoint format, or `review-checkpoint` files) as soon as it is accepted, without waiting for a notice: a usage reading can jump past the threshold or never arrive where the guard is not installed. Relaunch only units without a usable result, and count the calls an interrupted Workflow run repeats (see [Choosing a Model in Claude Code](#choosing-a-model-in-claude-code)). Do not start an unplanned fan-out or another heavy workflow while usage is high (about 80% or more where the client shows it); when the remaining allowance is unknown, run heavy workflows one after another so a refusal interrupts fewer in-flight agents. What a refusal does to agents already in flight depends on the client and tool; do not assume that it terminates every worker. Workers never poll usage limits: the guard's detached reader is the only poller, because hooks receive no plan usage and no documented unattended Desktop usage source exists.

Measure rather than assume: compare runs by the client's usage and context displays, not by model names or impressions.

## Data Handling

See [SUBAGENT_DUTIES.md](SUBAGENT_DUTIES.md#data-handling); it applies to the orchestrator as well.

## Choosing a Model in Codex

These fixed combinations concern development executors, not product models. They are routing preferences, not verified price rankings or quality guarantees.

| Tier | Model | Effort |
| --- | --- | --- |
| 1 | GPT-6 Luna (`gpt-6-luna`) | max (always) |
| 2 | GPT-6.1 Sol (`gpt-6.1-sol`) | medium |
| 3 | GPT-6.1 Sol (`gpt-6.1-sol`) | high |
| 4 | GPT-6 Astra (`gpt-6-astra`) | high |

Do not change tier to match the parent or silently substitute another model. Luna always uses max. Sol high is reserved for its tier-3 question; Astra requires the tier-4 gate.

### Codex Agents

The project custom agents in [.codex/agents/](../../.codex/agents/) carry the table's model and effort, so selecting an agent by name applies the tier without per-call overrides; according to the [official subagent configuration](https://learn.chatgpt.com/docs/agent-configuration/subagents) a custom agent's `model` and `model_reasoning_effort` take precedence. Ask for the agent by name in the delegation request. Where the collaboration tool takes per-agent overrides instead, pass both `model` and `reasoning_effort` from the selected row with `fork_turns: "none"`; a full-history fork inherits the parent and does not accept overrides. Recheck the actual schema if it changes.

| Agent | Tier | Model | Effort | Use |
| --- | --- | --- | --- | --- |
| `luna_max` | 1 | `gpt-6-luna` | max | Full inherited tool surface; use only when a required capability is unavailable through verified narrower access, and note the broader surface in the brief. |
| `luna_max_lean` | 1 | `gpt-6-luna` | max | Lean profile disables apps, plugins and memories; other parent-inherited tools, including MCP, remain. Prefer when they suffice. |
| `sol_medium` | 2 | `gpt-6.1-sol` | medium | Roleless advantage exception; full inherited tool surface only when a required capability is unavailable through verified narrower access. State the reason in the brief. |
| `sol_medium_lean` | 2 | `gpt-6.1-sol` | medium | Lean profile for a justified Sol exception; disables apps, plugins and memories while other parent-inherited tools, including MCP, remain. |
| `sol_high` | 3 | `gpt-6.1-sol` | high | One narrow tier-3 question. |
| `astra_high` | 4 | `gpt-6-astra` | high | Only after the tier-4 gate. |
| `reviewer` | 2 | `gpt-6.1-sol` | medium | Independent review of a change or unit with a falsifiable check per finding. |
| `verifier` | 2 | `gpt-6.1-sol` | medium | Confirm or reject one finding or claim; the brief carries the claim, the rule it rests on and the sources. |
| `scout` | 1 | `gpt-6-luna` | max | Search and fact collection with read-only commands. |
| `explorer` | 1 | `gpt-6-luna` | max | Project override of the built-in `explorer`, which otherwise inherits the parent's settings; equivalent to `scout`. |

The same rules as for the Claude presets apply: implementation stays roleless, a role is added only by the test in [Role Profiles](#role-profiles), and long procedures live in skills. Codex capability guidance:

- **Choose the model independently of tools.** Select tier and effort from the task's reasoning needs and checks. Name the concrete capability needed in the brief, and name any relevant skill; neither the brief nor a skill grants or isolates tools.
- **Use supported native capability controls.** The current Codex spawn schema has no per-call `tools`, `config` or MCP parameter. Custom-agent `features` can disable the `apps`, `plugins` and `memories` categories, but cannot add one selected capability or define a per-tool allowlist. Child tools and MCP servers are inherited from the parent. Use native subagents and the existing lean/full presets; do not create category variants, temporary task-profile launchers, or change global settings to simulate per-call tool injection.
- **Check actual access before widening.** Prefer the same-tier `*_lean` agent when the child's existing inherited tools provide the required access. Check the child's visible tools and available parent access when a capability appears missing. Use the same-tier full agent only if the needed capability is unavailable through narrower existing access and the full agent supplies it; state that this broadens the inherited tool surface. Tool needs alone do not change the tier or justify Sol.
- **Name skills explicitly** for lean and role agents. Read-only roles are read-only by instruction only, and say "read-only" in their `description`, which the usage guard uses to keep them silent. When read-only must be enforced, run the parent session read-only.
- **Verify before relying on it.** The client's agent display or session log shows the model and effort that actually ran; check it at the first launch of each agent. A changed agent file may need a new session.

The optional `presets/codex-config.toml` sets `[agents]` defaults to GPT-6 Luna / max for subagents launched without a named agent, compacts threads at about 300k tokens (`model_auto_compact_token_limit`), and enforces blocking agent waits (see [Codex Orchestration](#codex-orchestration)). A project `.codex/config.toml` applies only when the client trusts the project. Merge it into a destination's `.codex/config.toml` through the transfer procedure after checking support. It does not set the orchestrator, grant permissions, enable tools, or cap agents. Settings supplement explicit routing and do not prove what executed.

### Codex Usage

The [usage guard](USAGE_GUARD.md) also serves Codex through `.codex/hooks.json`, with readings from Codex's own session logs. The checkpoint format, the orchestrator duties at a notice and resume from checkpoints are the same as in [Context and Usage](#context-and-usage); checkpoints are shared by both clients in `.agent-local/checkpoints/`, so a session in either client can resume the other's unfinished units. What Codex does by itself after a usage-limit refusal is not documented here: persist accepted units at once, do not retry in a loop, and continue after the reset or when the user decides. Compaction rewrites the context and invalidates the cached prefix; if progress or cache reuse stalls after repeated compactions, stop and start a fresh session from the persisted state instead of compacting again (one public report, a watch item). Where available, `/status` shows context use and rate limits.

### Codex Orchestration

In Codex every main-session request re-reads the whole main context, so orchestration-only requests and the orchestrator's own tool output are the largest avoidable costs. In addition to [Context and Usage](#context-and-usage):

- **Block on waits.** Launch every independent assignment of a step in one turn, then wait with `wait_agent` and a long timeout; it returns at the first update from any agent. Do not poll with `sleep`, spend a request only to list or ping agents, or send status-only messages. The optional preset enforces this: it turns off the `sleep` tool and sets a 5-minute minimum and 30-minute default wait.
- **One agent per unit.** This replaces the follow-up allowance in *One owner per question*: follow up an existing agent only to correct the unit it delivered. A new unit gets a fresh agent with the accepted results it needs, because a reused agent re-reads its whole history on every request.
- **Lean main session.** This narrows [Verification and Integration](#verification-and-integration) for the Codex main session. The orchestrator does not run tests, builds, browser checks or full diffs. The executor runs its checks and reports them; a specified check run may go to `luna_max`; independent review or claim verification goes to the Sol medium `reviewer` or `verifier`. The orchestrator keeps short bounded read-only commands (`git status --short`, `git diff --stat`, `git log --oneline -n`, a project's own short status script), commits, and reads only cited lines.
- **Bounded output everywhere.** Executors also use quiet flags and failure-only reporters and never paste a full diff or log into a request.

With the preset's 300k compaction, record durable state in the owning document before a large step. A tier-4 question goes to `astra_high` through the gate; it is not a reason to run the main session on a stronger model.

## Choosing a Model in Claude Code

Tier 1 uses Haiku 5.5 high and the tier-2 working default uses Sonnet 5.5 high. Opus is reserved for a specific tier-3 or tier-4 question. Do not introduce models or efforts beyond the presets below; high is also a deliberate deviation from the client's medium default, so change effort only after a comparison.

| Tier | Preset | Model | Effort | Selection within tier |
| --- | --- | --- | --- | --- |
| 1 | `haiku-high` | Haiku 5.5 | high | Collection and mechanical work. |
| 2 | `sonnet-high` | Sonnet 5.5 | high | Working default with every tool; fallback for work that needs web, MCP, skills, PowerShell or nested agents. |
| 2 | `sonnet-high-lean` | Sonnet 5.5 | high | Preferred for code work that needs only read, search, edit and shell commands. |
| 3 | `opus-medium` | Opus 5.5 | medium | Targeted reasoning difficulty with meaningful checks. |
| 3 | `opus-high` | Opus 5.5 | high | The same focused difficulty when an error has serious consequences or checks cover only part of the answer. State why medium is inadequate; consequences alone do not establish tier 3. |
| 4 | `opus-max` | Opus 5.5 | max | Only after the tier-4 gate. |

The tier presets in [.claude/agents/](../../.claude/agents/) are roleless: they request fixed model versions and efforts, and the brief defines the task. Launch the selected agent type without per-call `model` or `effort` overrides. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` can override preset models, and `CLAUDE_CODE_EFFORT_LEVEL` can override preset effort. Inspect only relevant non-secret settings when diagnosing a conflict; do not dump the environment. Where supported, `/tasks` shows a running agent's model and effort. See [official Claude subagent documentation](https://code.claude.com/docs/en/sub-agents). Presets request settings; client reporting is execution evidence.

In Claude Code, a multi-agent workflow script starts one agent per agent call, so apply the fan-out and usage-limit rules in [Context and Usage](#context-and-usage) to the script itself: decide deliberately between grouped and per-finding verification, and resume an interrupted run rather than relaunching it. The Workflow tool's resume replays finished agent calls from its cache, but a call that a limit interrupted runs again. According to the official prompt-caching page at the time of writing, a subagent has its own prompt cache, so its first request does not reuse the parent's cache, while a fork does. Where available, `/usage` attributes plan usage to subagents, skills, and MCP servers, and `/context` shows what fills the current context. A `tools:` allowlist is the lever for a worker's tool surface, because built-in Desktop MCP servers can arrive with full schemas; `omitClaudeMd: true` drops project instructions for a role whose brief carries its rules. The template's `.claude/settings.json` sets `"autoCompactWindow": 300000`, so the main session compacts at about 300k tokens instead of near a 1M window; the `CLAUDE_CODE_AUTO_COMPACT_WINDOW` and `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` environment variables override it, and `/autocompact` shows the effective value. See [official cost guidance](https://code.claude.com/docs/en/costs) and [prompt caching](https://code.claude.com/docs/en/prompt-caching); recheck them when client behavior changes.

### Role Profiles

A small set of predeclared role presets serves frequent, stable, procedural tasks with their own tool rights. Long procedures live in skills, not agent files. Implementation stays roleless, with the tier chosen by difficulty.

| Preset | Tier | Model | Effort | Tools | Use |
| --- | --- | --- | --- | --- | --- |
| `reviewer` | 2 | Sonnet 5.5 | high | Read, Grep, Glob, Bash | Independent review of a change or unit with a falsifiable check per finding. Keeps project instructions. |
| `verifier` | 2 | Sonnet 5.5 | medium | Read, Grep, Glob, Bash | Confirm or reject one finding or claim. Omits project instructions: the brief carries the claim, the rule it rests on and the sources; if the claim needs a repository rule the brief cannot quote, use `reviewer`. |
| `scout` | 1 | Haiku 5.5 | high | Read, Grep, Glob | Search and fact collection; no commands. Omits project instructions. |
| `Explore` | 1 | Haiku 5.5 | high | Read, Grep, Glob | Project override of the built-in agent of the same name, which otherwise runs on Opus on a subscription; equivalent to `scout`. A project agent outranks a built-in one by name. Without it, use `scout` instead of the built-in. |

Add a role only if the task recurs, its procedure and tools are the same, one tier almost always fits, and its output is checkable. Otherwise use a roleless preset. A tool allowlist narrows the tool surface and is not a sandbox: `Bash` can still write files, so read-only roles also state that rule in their instructions.

### Lean Worker Tool Profile

`sonnet-high-lean` is `sonnet-high` restricted to `Read, Edit, Write, Bash, Grep, Glob`. Its first request carries about a quarter of the context of a worker that inherits every tool. Recheck this after client updates.

- **Keep the full presets.** Do not restrict `sonnet-high`, research or broad workers, or the other presets. Use the full preset for anything that needs the web, MCP servers, skills through the Skill tool, PowerShell or nested agents. When choosing it over the lean preset, state the reason in the brief.
- **Name skills explicitly.** The lean worker has no Skill or ToolSearch tool. Project instructions reach it, but the brief names any role-skill `SKILL.md` path it needs and tells the worker to read it first. If a client run shows the instructions missing, name the project rule files in the brief as well.
- **Give an extra capability per child through a predeclared preset.** The Agent tool has no per-call tools parameter, so a capability is granted only by choosing a preset declared before the session starts, for example `tools: Read, Write, Grep` for a search-only child, or a read-only MCP server defined inline in that preset's `mcpServers` frontmatter with its tool named in `tools:`. In the tested client, each extra tool reached only its target child. Never widen every worker to cover one task.
- **No mid-session presets in Desktop.** A preset file created after the Desktop session started was reported as not found. For a new definition, start a fresh session that resumes from the persisted accepted units.
- **Fall back, do not work around.** If a lean worker reports that a needed tool is missing, continue on the full preset with that reason.
- **Verify before relying on it.** Check that the lean worker's first request lists only the allowlisted tools plus client-internal ones, with no MCP tools: use `/context` or content-free log aggregates. In the tested client the `tools:` allowlist alone excluded every MCP tool; if a client version does not, `disallowedTools: mcp__*` is the documented way to withhold them.

### Stable Cohorts and Prompt Cache

Claude Code caches a request's stable prefix, and a subagent has its own cache. When one workflow launches several agents for the **same role** (for example per-module reviewers), keep them a cohort: the same preset/agent type, model, effort, toolset, working directory and output schema, and a brief whose fixed text (role, rules, criteria, schema) comes first and whose variable part (unit, paths, identity) comes last. This lets later cohort members reuse the shared prefix where the client supports it. Do not merge different roles into one cohort, do not change a role's model, effort or toolset to match another, and do not add tools just for uniformity. Launching in quick succession may help reuse; do not delay work for it. Cache reuse is a client behavior to observe, not a guarantee.

Subagent and workflow requests use the 5-minute cache even on a subscription. A 1-hour cache (`subagentPromptCacheTtl`, `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL`, or `experimental.cacheTtl: 1h` in a preset) is not enabled here: 1-hour writes cost more and pay off only when requests of the same role are more than 5 minutes apart.

## Choosing a Model in Gemini

These fixed combinations concern development executors in Gemini CLI and Antigravity (AGY), not product models. The selected main-session orchestrator is Gemini 4 Neon at medium effort. Internal thinking tokens are billed as output tokens, so keeping Hydrogen and Neon at `medium` avoids unnecessary thinking-token burn on routine execution and orchestration; Neon `high` answers narrow tier-3 questions before escalating to Carbon `high` behind the tier-4 gate.

| Tier | Gemini Model | Effort |
| --- | --- | --- |
| 1 | Gemini 4 Hydrogen (`gemini-4-hydrogen`) | medium |
| 2 | Gemini 4 Neon (`gemini-4-neon`) | medium |
| 3 | Gemini 4 Neon (`gemini-4-neon`) | high |
| 4 | Gemini 4 Carbon (`gemini-4-carbon`) | high |

Do not change tier to match the parent or silently substitute another model. Hydrogen medium is the working default for search, collection, mechanical work and bounded implementation with known contracts and checks; Neon medium covers direct tier-2 advantage exceptions and independent review/verification; Neon high is reserved for its tier-3 question; Carbon high requires the tier-4 gate.

### Gemini Agents

Both Gemini CLI and Antigravity discover canonical skills in `.agents/skills/` natively, so no `.gemini/skills/` adapters are needed. Both clients read `GEMINI.md` (`@./AGENTS.md`), and Antigravity also reads `AGENTS.md` directly and deduplicates by resolved path. Implementation stays roleless; predeclared roles follow the same test as in [Role Profiles](#role-profiles).

#### Gemini CLI (`.gemini/agents/`)

Gemini CLI loads project subagents from [.gemini/agents/](../../.gemini/agents/) with explicit `model`, `effort` and `tools:` allowlists in YAML frontmatter. Launch by agent name (`@agent-name` or automatic delegation) without overriding the tier.

| Gemini CLI Agent | Tier | Model | Effort | Tools | Use |
| --- | --- | --- | --- | --- | --- |
| `hydrogen-medium` | 1 | `gemini-4-hydrogen` | medium | Inherited | Full-tool working default for bounded implementation, documentation and collection; state why the lean profile is insufficient. |
| `hydrogen-medium-lean` | 1 | `gemini-4-hydrogen` | medium | `read_file, write_file, replace, grep_search, glob, run_shell_command` | Preferred lean code worker for bounded implementation with known contracts and checks. |
| `neon-medium` | 2 | `gemini-4-neon` | medium | Inherited | Roleless tier-2 advantage exception with full tools; state the exception and tool reason in the brief. |
| `neon-medium-lean` | 2 | `gemini-4-neon` | medium | `read_file, write_file, replace, grep_search, glob, run_shell_command` | Preferred lean profile for a justified Neon advantage exception. |
| `neon-high` | 3 | `gemini-4-neon` | high | Inherited | One narrow tier-3 question. |
| `carbon-high` | 4 | `gemini-4-carbon` | high | Inherited | Only after the tier-4 gate. |
| `reviewer` | 2 | `gemini-4-neon` | medium | `read_file, grep_search, glob, run_shell_command` | Independent review of a change or unit with a falsifiable check per finding. Read-only by role. |
| `verifier` | 2 | `gemini-4-neon` | medium | `read_file, grep_search, glob, run_shell_command` | Confirm or reject one finding or claim from requirements and sources. Read-only by role. |
| `scout` | 1 | `gemini-4-hydrogen` | medium | `read_file, grep_search, glob` | Search and fact collection; no shell commands. Read-only. |
| `codebase_investigator` | 1 | `gemini-4-hydrogen` | medium | `read_file, grep_search, glob` | Project override of the built-in `codebase_investigator` so it stays on Hydrogen medium; equivalent to `scout`. |

#### Antigravity (`.agents/agents/` and `invoke_subagent`)

Antigravity loads project subagents from [.agents/agents/](../../.agents/agents/) and also supports dynamic `define_subagent` / `invoke_subagent` calls. Because `.agents/agents/*.md` and `invoke_subagent` accept client model tiers (`flash_lite`, `flash`, `pro`, `inherit`) rather than exact model/effort pairs, map the Gemini table as follows when the main session runs on `gemini-4-neon` `medium`:

- Tier 1 (`hydrogen-medium`, `hydrogen-medium-lean`, `scout`) uses `model: flash`.
- Tier 2 (`neon-medium`, `neon-medium-lean`, `reviewer`, `verifier`) uses `model: inherit` (inheriting `gemini-4-neon` `medium` from the main session; if the main session is on another model, pin `gemini-4-neon` `medium` via `agy --model` or `/swarm` instead of relying on `inherit`).
- Tiers 3 and 4 (`neon-high`, `carbon-high`) use `model: pro` in `.agents/agents/` and `invoke_subagent`; where explicit model IDs and effort are supported (`agy --model ... --effort ...` or `/swarm`), pin `gemini-4-neon` (`high`) for tier 3 and `gemini-4-carbon` (`high`) for tier 4.

| Antigravity Agent | Tier | Model | Tools | Use |
| --- | --- | --- | --- | --- |
| `hydrogen-medium` | 1 | `flash` | Inherited | Full-tool tier-1 working default for bounded implementation, documentation and collection. |
| `hydrogen-medium-lean` | 1 | `flash` | `read_file, write_file, edit_file, run_command` | Preferred lean code worker for bounded implementation with known contracts and checks. |
| `neon-medium` | 2 | `inherit` | Inherited | Roleless tier-2 advantage exception with full tools (assumes Neon medium main session). |
| `neon-medium-lean` | 2 | `inherit` | `read_file, write_file, edit_file, run_command` | Preferred lean tier-2 advantage exception (assumes Neon medium main session). |
| `neon-high` | 3 | `pro` | Inherited | One narrow tier-3 question; pin `gemini-4-neon` `high` where explicit IDs are supported. |
| `carbon-high` | 4 | `pro` | Inherited | Only after the tier-4 gate; pin `gemini-4-carbon` `high` where explicit IDs are supported. |
| `reviewer` | 2 | `inherit` | `read_file, run_command` | Independent review of a change or unit; read-only by role. |
| `verifier` | 2 | `inherit` | `read_file, run_command` | Confirm or reject one finding or claim; read-only by role. |
| `scout` | 1 | `flash` | `read_file` | Search and fact collection; no shell commands. Read-only. |

For parallel Antigravity editors, use `workspace: "share"` or `"branch"`; keep `workspace: "inherit"` for readers, reviewers and verifiers. Prefer the predeclared profiles or built-in `research` (read-only) over spawning `self` for routine collection. A `tools:` allowlist narrows the tool surface and is not a sandbox: `run_shell_command` and `run_command` can still write files, so read-only roles also enforce read-only behavior by instruction.

### Gemini Context, Caching and Usage

- **Thinking tokens and quota windows.** Paid Antigravity plans (Pro/Ultra) meter agent work on 5-hour rolling windows plus a weekly ceiling; Gemini CLI also applies RPM/RPD/TPM limits. Because internal thinking tokens count as output, keep Hydrogen and Neon at `medium` unless a narrow tier-3 or tier-4 question justifies `high`.
- **Compaction and cache cliffs.** Automatic compaction in Gemini clients can trigger around 250k–276k tokens and invalidate the cached prefix, increasing quota burn. Record durable state in the owning document before large steps, keep stable brief instructions first for prefix reuse, and prefer starting a fresh session from persisted checkpoints over repeating compactions.
- **Checkpoints without an automated guard.** Neither Gemini CLI nor Antigravity exposes a verified local quota source for `usage_guard.py`, so no Gemini usage-guard hook is installed (see [USAGE_GUARD.md](USAGE_GUARD.md)). Persist each accepted unit immediately in `.agent-local/checkpoints/` (or `review-checkpoint` files) and check for unfinished checkpoints manually when resuming.

## Environment and Reporting

Check models, efforts, launch methods and applicable overrides at the first launch, then recheck on capability changes or mismatches. Do not silently substitute unavailable combinations. Continue useful work that does not require the unavailable executor and report the limitation; do not move a large assignment into an unsuitable orchestrator to bypass it. Other clients use common principles where supported, without invented model equivalencies.

The [model-routing skill](../../.agents/skills/model-routing/SKILL.md) and its [Claude adapter](../../.claude/skills/model-routing/SKILL.md) are entrypoints to this policy. Apart from the usage guard hook, this template configures no custom routing service, MCP server, telemetry, or automatic global settings. Add enforcement only for demonstrated recurring failures and a tested integration.

For substantial delegation, briefly report delegated results, requested model/effort and reason, verification, and any mismatch or unavailable execution evidence. Use reported time/usage only; do not infer savings from model names or confuse worker usage with total usage. Use existing task results and state documents instead of a parallel activity log. Static consistency checks cannot establish execution quality or quota savings.
