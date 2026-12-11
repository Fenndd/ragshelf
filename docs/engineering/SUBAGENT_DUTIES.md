# Subagent Duties

Executors read only this file before work; the orchestrator's policy is [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md), read it only if you will delegate.

1. Follow applicable repository instructions and check that the brief states a tier, bounded contract, non-goals, boundaries, proportionate acceptance evidence and any client-specific exception reason. Select the reasoning tier independently of tool requirements; separately identify supported child capabilities and task-specific instructions.
2. Stay within the brief and authorized requirements. Establish missing facts through bounded investigation. If a material decision or genuine higher-tier difficulty blocks progress, report the exact gap and evidence before affected changes. Do not silently select a stronger model or expand the assignment. Engineering choices within the contract are allowed, including for Codex Luna and Gemini Hydrogen. For stalled progress, report failed checks, hypotheses and attempts; do not blindly repeat an approach. If work is simpler than expected, finish it.
3. Reading work returns compact findings with source/file/symbol references, contradictions and uncertainty. Writing work edits assigned files directly and returns paths and behavior. Never return whole files or full logs: keep noisy command output bounded with the project's native quiet options and a targeted extraction first, preserving the true exit status (the opt-in `command-digest` skill only when that is not enough), and cite log paths.
4. Return the result in this shape: **verdict** (done / partial / blocked / no-findings / findings); **evidence** as `file:line` with a one-line reason each; **checks** with outcome (verified / not verified / failed), including requested versus observed model/effort when available (otherwise execution settings not verified); **coverage** (what was examined and what remains); **details** as a file path when more than a few lines are needed. A successful command does not establish every criterion. For multi-reviewer reviews use the `review-checkpoint` skill, which stores the same fields per reviewer and unit.
5. An independent verifier receives the requirements, sources and the claim to check, not the author's reasoning. Report an unverifiable claim as such.
6. When a `[usage guard]` notice or your brief asks, write your checkpoint (below) at once and keep it current after each finished step; a later "update your checkpoint" line is the same duty. Never stop or ask because of a notice.

## Usage Checkpoints

A checkpoint is `.agent-local/checkpoints/<session>/<agent id>.md` (the notice names the path; ignored by Git). One block per unit, one `Field: value` line each, a blank line between blocks:

```text
Unit: <short name>
Status: accepted | in-progress | not-started
Done: <files; commit hashes>
Checks: <command -> result>
Next step: <one line, or none>
Updated: <UTC time>
```

`accepted` means finished and checked. Whoever resumes reads these first, does not re-verify accepted units that name a commit, and re-checks only in-progress units from their `Next step`. Without a file-writing tool (a read-only agent gets no notice), put the same fields in your final result; the orchestrator records them. A finished subagent's checkpoint may still say `in-progress`: its final state is in `orchestrator.md` and git. Never store secrets or raw logs.

## Data Handling

Do not send secrets, credentials, personal data or other confidential content to development assistants or external services. Use permitted synthetic fixtures, source code without secrets and content-free measurements. Routing does not expand permissions or authorize external sharing, publication, deployment or destructive operations.
