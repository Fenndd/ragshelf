# Infrastructure Provenance

- Transfer date: 2026-12-11 (prior update 2026-12-08; initial transfer 2026-11-18)
- Source: canonical AI Development Infrastructure source (`AgentsInfrastructure` repository)
- Source baseline: `07398ca` (source `master`, working tree clean)
- Prior installed baseline: `5f560800653671e2c8509649108bf27ae2bf28b8` (2026-12-08)
- State: applied and committed locally; post-application static checks passed. Client loading and execution remain unverified.

## Latest Update Delta (2026-12-11, `5f56080` -> `07398ca`)

- Installed `.agents/agents/` (9 Antigravity presets) and `.gemini/agents/` (10 Gemini CLI presets).
- Updated `.codex/agents/luna_max.toml`, `.codex/agents/sol_medium.toml`, `.codex/agents/sol_medium_lean.toml`, added `.codex/agents/luna_max_lean.toml`, and updated `.codex/config.toml` to the `gpt-6-luna` / `max` executor default (retaining 300k compaction and blocking waits).
- Updated `.agents/skills/model-routing/SKILL.md`, `docs/engineering/AI_ORCHESTRATION.md`, `docs/engineering/SUBAGENT_DUTIES.md`, and `docs/engineering/USAGE_GUARD.md`.
- Merged `templates/AGENTS.md` updates into `AGENTS.md` while preserving all ragshelf-specific rules and `Task Context` pointers.
- Retained previously recorded retired files untouched.
- Verification (2026-12-11): destination checks via source `validate_infrastructure.py` functions (`check_skills`, `check_routing`, `check_context`, `check_skill_scripts`, `check_hooks`, `check_codex_hooks`), TOML/JSON parsing, synthetic `usage_guard.py` calls (Claude and Codex modes), `digest.py list`, and `git check-ignore .agent-local/` passed. Client loading and runtime execution remain not verified.

## Prior Transfer Evidence (2026-12-08, baseline `5f56080`)

- Transfer date: 2026-12-08
- Source: canonical AI Development Infrastructure source (`AgentsInfrastructure` repository)
- Source baseline: `5f560800653671e2c8509649108bf27ae2bf28b8` (source working tree observed clean)
- Prior installed baseline: `5ab76bf2f5b726998b690b362a15c6e164f4ae85`; available and used for three-way comparison with current source and destination.
- State: applied; static checks passed. Client loading and execution remain unverified.

## Installed or Merged Paths

The complete current payload inventory follows, including unchanged files checked against the source. Existing unrelated files are outside this inventory.

| Source path | Destination path | Outcome |
| --- | --- | --- |
| `.agents/skills/command-digest/SKILL.md` | `.agents/skills/command-digest/SKILL.md` | Installed or updated from current baseline |
| `.agents/skills/command-digest/scripts/digest.py` | `.agents/skills/command-digest/scripts/digest.py` | Installed or updated from current baseline |
| `.agents/skills/model-routing/SKILL.md` | `.agents/skills/model-routing/SKILL.md` | Installed or updated from current baseline |
| `.agents/skills/review-checkpoint/SKILL.md` | `.agents/skills/review-checkpoint/SKILL.md` | Installed or updated from current baseline |
| `.agents/skills/review-checkpoint/scripts/checkpoint.py` | `.agents/skills/review-checkpoint/scripts/checkpoint.py` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/LICENSE.txt` | `.agents/skills/security-best-practices/LICENSE.txt` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/SKILL.md` | `.agents/skills/security-best-practices/SKILL.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/agents/openai.yaml` | `.agents/skills/security-best-practices/agents/openai.yaml` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/golang-general-backend-security.md` | `.agents/skills/security-best-practices/references/golang-general-backend-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-express-web-server-security.md` | `.agents/skills/security-best-practices/references/javascript-express-web-server-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-general-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-general-web-frontend-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-jquery-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-jquery-web-frontend-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-typescript-nextjs-web-server-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-nextjs-web-server-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-typescript-react-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-react-web-frontend-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/javascript-typescript-vue-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-vue-web-frontend-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/python-django-web-server-security.md` | `.agents/skills/security-best-practices/references/python-django-web-server-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/python-fastapi-web-server-security.md` | `.agents/skills/security-best-practices/references/python-fastapi-web-server-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-best-practices/references/python-flask-web-server-security.md` | `.agents/skills/security-best-practices/references/python-flask-web-server-security.md` | Installed or updated from current baseline |
| `.agents/skills/security-threat-model/LICENSE.txt` | `.agents/skills/security-threat-model/LICENSE.txt` | Installed or updated from current baseline |
| `.agents/skills/security-threat-model/SKILL.md` | `.agents/skills/security-threat-model/SKILL.md` | Installed or updated from current baseline |
| `.agents/skills/security-threat-model/agents/openai.yaml` | `.agents/skills/security-threat-model/agents/openai.yaml` | Installed or updated from current baseline |
| `.agents/skills/security-threat-model/references/prompt-template.md` | `.agents/skills/security-threat-model/references/prompt-template.md` | Installed or updated from current baseline |
| `.agents/skills/security-threat-model/references/security-controls-and-assets.md` | `.agents/skills/security-threat-model/references/security-controls-and-assets.md` | Installed or updated from current baseline |
| `.agents/skills/session-teacher/SKILL.md` | `.agents/skills/session-teacher/SKILL.md` | Installed or updated from current baseline |
| `.claude/agents/Explore.md` | `.claude/agents/Explore.md` | Installed or updated from current baseline |
| `.claude/agents/haiku-high.md` | `.claude/agents/haiku-high.md` | Installed or updated from current baseline |
| `.claude/agents/opus-high.md` | `.claude/agents/opus-high.md` | Installed or updated from current baseline |
| `.claude/agents/opus-max.md` | `.claude/agents/opus-max.md` | Installed or updated from current baseline |
| `.claude/agents/opus-medium.md` | `.claude/agents/opus-medium.md` | Installed or updated from current baseline |
| `.claude/agents/reviewer.md` | `.claude/agents/reviewer.md` | Installed or updated from current baseline |
| `.claude/agents/scout.md` | `.claude/agents/scout.md` | Installed or updated from current baseline |
| `.claude/agents/sonnet-high-lean.md` | `.claude/agents/sonnet-high-lean.md` | Installed or updated from current baseline |
| `.claude/agents/sonnet-high.md` | `.claude/agents/sonnet-high.md` | Installed or updated from current baseline |
| `.claude/agents/verifier.md` | `.claude/agents/verifier.md` | Installed or updated from current baseline |
| `.claude/hooks/setup_usage_reader.py` | `.claude/hooks/setup_usage_reader.py` | Installed or updated from current baseline |
| `.claude/hooks/usage_guard.py` | `.claude/hooks/usage_guard.py` | Installed or updated from current baseline |
| `.claude/hooks/usage_reader.py` | `.claude/hooks/usage_reader.py` | Installed or updated from current baseline |
| `.claude/settings.json` | `.claude/settings.json` | Installed or updated from current baseline |
| `.claude/skills/command-digest/SKILL.md` | `.claude/skills/command-digest/SKILL.md` | Installed or updated from current baseline |
| `.claude/skills/model-routing/SKILL.md` | `.claude/skills/model-routing/SKILL.md` | Installed or updated from current baseline |
| `.claude/skills/review-checkpoint/SKILL.md` | `.claude/skills/review-checkpoint/SKILL.md` | Installed or updated from current baseline |
| `.claude/skills/security-best-practices/SKILL.md` | `.claude/skills/security-best-practices/SKILL.md` | Installed or updated from current baseline |
| `.claude/skills/security-threat-model/SKILL.md` | `.claude/skills/security-threat-model/SKILL.md` | Installed or updated from current baseline |
| `.claude/skills/session-teacher/SKILL.md` | `.claude/skills/session-teacher/SKILL.md` | Installed or updated from current baseline |
| `.codex/agents/astra_high.toml` | `.codex/agents/astra_high.toml` | Installed or updated from current baseline |
| `.codex/agents/explorer.toml` | `.codex/agents/explorer.toml` | Installed or updated from current baseline |
| `.codex/agents/luna_max.toml` | `.codex/agents/luna_max.toml` | Installed or updated from current baseline |
| `.codex/agents/reviewer.toml` | `.codex/agents/reviewer.toml` | Installed or updated from current baseline |
| `.codex/agents/scout.toml` | `.codex/agents/scout.toml` | Installed or updated from current baseline |
| `.codex/agents/sol_high.toml` | `.codex/agents/sol_high.toml` | Installed or updated from current baseline |
| `.codex/agents/sol_medium.toml` | `.codex/agents/sol_medium.toml` | Installed or updated from current baseline |
| `.codex/agents/sol_medium_lean.toml` | `.codex/agents/sol_medium_lean.toml` | Installed or updated from current baseline |
| `.codex/agents/verifier.toml` | `.codex/agents/verifier.toml` | Installed or updated from current baseline |
| `.codex/hooks.json` | `.codex/hooks.json` | Installed or updated from current baseline |
| `.editorconfig` | `.editorconfig` | Installed or updated from current baseline |
| `.gitattributes` | `.gitattributes` | Installed or updated from current baseline |
| `.gitignore` | `.gitignore` | Merged .agent-local/ rule; retained all existing ignores |
| `CLAUDE.md` | `CLAUDE.md` | Installed or updated from current baseline |
| `GEMINI.md` | `GEMINI.md` | Installed or updated from current baseline |
| `docs/engineering/AI_ORCHESTRATION.md` | `docs/engineering/AI_ORCHESTRATION.md` | Installed or updated from current baseline |
| `docs/engineering/DEVELOPMENT_WORKFLOW.md` | `docs/engineering/DEVELOPMENT_WORKFLOW.md` | Installed or updated from current baseline |
| `docs/engineering/SUBAGENT_DUTIES.md` | `docs/engineering/SUBAGENT_DUTIES.md` | Installed or updated from current baseline |
| `docs/engineering/TASK_FORMAT.md` | `docs/engineering/TASK_FORMAT.md` | Installed or updated from current baseline |
| `docs/engineering/USAGE_GUARD.md` | `docs/engineering/USAGE_GUARD.md` | Installed or updated from current baseline |
| `presets/codex-config.toml` | `.codex/config.toml` | Merged compatible optional config; retained Sol / medium |
| `templates/AGENTS.md` | `AGENTS.md` | Merged shared rules; retained project context table |
| Generated transfer receipt | `docs/engineering/INFRASTRUCTURE_PROVENANCE.md` | Updated; complete prior receipt retained below |

## Deliberate Adaptations and Omissions

- Three-way comparison found destination adaptations only in `AGENTS.md` and `.gitignore`. Preserved the project requirements, layout, ADR, roadmap/status and workflow pointers verbatim, alongside current shared rules. Preserved all project-specific ignores; added only `.agent-local/`.
- Existing client entrypoints, `.editorconfig` and `.gitattributes` already match the source and remain unchanged. No existing Claude settings/hooks or Codex hooks/role agents needed merging; existing four Claude tier presets matched the prior baseline and were updated. Existing unrelated files and ignored worktrees remain untouched.
- Updated the optional `.codex/config.toml` after local compatibility validation: installed Codex app-server strict startup-config validation accepted the candidate keys with exit 0. Existing fixed GPT-6.1 Sol / medium executor defaults retained; added 300k compaction and blocking agent waits. No trust, permissions, sandbox, approvals, agent-count limits or global settings changed.
- Retired upstream `.agents/skills/session-teacher/references/original-gist.md` and `docs/engineering/AI_INFRASTRUCTURE_EVALUATION.md` reviewed and retained byte-for-byte as prior-transfer material; they are outside the current payload inventory. Current session-teacher instructions no longer link the old gist.
- Source-only README, root instructions, templates/presets directories, transfer procedure and checker/tests omitted. No product files, task/status records, requirements, dependencies, data or credentials transferred.
- Usage-reader one-time external-tool setup deferred, not rerun: no explicit consent to install it in this transfer. Codex hook trust remains for the user to review; no trust dialog answered or trust record edited.

## Verification

- Verified source HEAD and clean working tree; destination initially clean. Baseline/current/destination comparison distinguished adaptations before writes. No nested instructions in affected directories.
- Read-only destination-aware source checker functions passed: skills/adapters/resources, routing and fixed model/effort/tool presets, context/checkpoint ignores, skill scripts, Claude hooks and Codex hooks. Source-only payload checker intentionally excluded; payload local Markdown links and client includes checked from destination locations.
- All Codex agent/config TOML and both client JSON files parse. Both hook files register all five prescribed events and reference installed guard scripts. Claude 300k compaction is present.
- Optional compatibility command: `codex app-server --strict-config --print-startup-config` with overrides for `model_auto_compact_token_limit=300000`, `features.sleep_tool=false`, `features.multi_agent_v2.min_wait_timeout_ms=300000` and `features.multi_agent_v2.default_wait_timeout_ms=1800000` returned exit 0 without stderr. Startup settings output suppressed. This validates key support, not project trust or effective session behavior.
- Synthetic `PostToolUse` input to `python -I -S .claude/hooks/usage_guard.py`, both without a client flag and with `--client codex`, returned exit 0 with empty stdout/stderr. These are isolated direct invocations, not evidence of live client firing.
- `python -B .agents/skills/command-digest/scripts/digest.py list` passed with empty wrappers and candidates; `git check-ignore` confirms `.agent-local/` ignored. No wrappers or observations pre-populated.
- Payload compared against current source after installation; only the recorded AGENTS context and ignore adaptations differ. Unrelated tracked files verified unchanged by hashes, including both retained retired files. Final diff/whitespace and content scan checked; no source-machine absolute paths or product/task history introduced into shared payload.
- Product tests not run: product code and runtime settings are unchanged. Client instruction loading, project config/hook trust, effective models, subagent hook firing and quota savings remain not verified.

## Prior Transfer Evidence (2026-11-18)

The full prior receipt is preserved below; its baseline, limitations and verification claims describe the earlier transfer, not this update.

# Infrastructure Provenance (prior receipt)

- Preparation / transfer date: 2026-11-18
- Source: canonical AI Development Infrastructure source
- Source baseline: `5ab76bf2f5b726998b690b362a15c6e164f4ae85` (source working tree observed clean)
- Prior installed baseline: unavailable; no prior provenance receipt found
- State: applied; post-application static checks passed. Client loading and execution remain unverified.

## Installed or Merged Paths

| Source path | Destination path | Outcome |
| --- | --- | --- |
| `.agents/skills/model-routing/SKILL.md` | `.agents/skills/model-routing/SKILL.md` | Updated |
| `.agents/skills/security-best-practices/LICENSE.txt` | `.agents/skills/security-best-practices/LICENSE.txt` | Verified unchanged |
| `.agents/skills/security-best-practices/SKILL.md` | `.agents/skills/security-best-practices/SKILL.md` | Verified unchanged |
| `.agents/skills/security-best-practices/agents/openai.yaml` | `.agents/skills/security-best-practices/agents/openai.yaml` | Verified unchanged |
| `.agents/skills/security-best-practices/references/golang-general-backend-security.md` | `.agents/skills/security-best-practices/references/golang-general-backend-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-express-web-server-security.md` | `.agents/skills/security-best-practices/references/javascript-express-web-server-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-general-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-general-web-frontend-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-jquery-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-jquery-web-frontend-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-typescript-nextjs-web-server-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-nextjs-web-server-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-typescript-react-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-react-web-frontend-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/javascript-typescript-vue-web-frontend-security.md` | `.agents/skills/security-best-practices/references/javascript-typescript-vue-web-frontend-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/python-django-web-server-security.md` | `.agents/skills/security-best-practices/references/python-django-web-server-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/python-fastapi-web-server-security.md` | `.agents/skills/security-best-practices/references/python-fastapi-web-server-security.md` | Verified unchanged |
| `.agents/skills/security-best-practices/references/python-flask-web-server-security.md` | `.agents/skills/security-best-practices/references/python-flask-web-server-security.md` | Verified unchanged |
| `.agents/skills/security-threat-model/LICENSE.txt` | `.agents/skills/security-threat-model/LICENSE.txt` | Verified unchanged |
| `.agents/skills/security-threat-model/SKILL.md` | `.agents/skills/security-threat-model/SKILL.md` | Verified unchanged |
| `.agents/skills/security-threat-model/agents/openai.yaml` | `.agents/skills/security-threat-model/agents/openai.yaml` | Verified unchanged |
| `.agents/skills/security-threat-model/references/prompt-template.md` | `.agents/skills/security-threat-model/references/prompt-template.md` | Verified unchanged |
| `.agents/skills/security-threat-model/references/security-controls-and-assets.md` | `.agents/skills/security-threat-model/references/security-controls-and-assets.md` | Verified unchanged |
| `.agents/skills/session-teacher/SKILL.md` | `.agents/skills/session-teacher/SKILL.md` | Verified unchanged |
| `.agents/skills/session-teacher/references/original-gist.md` | `.agents/skills/session-teacher/references/original-gist.md` | Verified unchanged |
| `.claude/agents/opus-high.md` | `.claude/agents/opus-high.md` | Updated |
| `.claude/agents/opus-max.md` | `.claude/agents/opus-max.md` | Updated |
| `.claude/agents/opus-medium.md` | `.claude/agents/opus-medium.md` | Updated |
| `.claude/agents/sonnet-high.md` | `.claude/agents/sonnet-high.md` | Updated |
| `.claude/skills/model-routing/SKILL.md` | `.claude/skills/model-routing/SKILL.md` | Updated |
| `.claude/skills/security-best-practices/SKILL.md` | `.claude/skills/security-best-practices/SKILL.md` | Verified unchanged |
| `.claude/skills/security-threat-model/SKILL.md` | `.claude/skills/security-threat-model/SKILL.md` | Verified unchanged |
| `.claude/skills/session-teacher/SKILL.md` | `.claude/skills/session-teacher/SKILL.md` | Verified unchanged |
| `presets/codex-config.toml` | `.codex/config.toml` | Added |
| `.editorconfig` | `.editorconfig` | Verified unchanged |
| `.gitattributes` | `.gitattributes` | Verified unchanged |
| `.gitignore` | `.gitignore` | Verified unchanged |
| `templates/AGENTS.md` | `AGENTS.md` | Merged |
| `CLAUDE.md` | `CLAUDE.md` | Verified unchanged |
| `GEMINI.md` | `GEMINI.md` | Verified unchanged |
| `docs/engineering/AI_INFRASTRUCTURE_EVALUATION.md` | `docs/engineering/AI_INFRASTRUCTURE_EVALUATION.md` | Added |
| `docs/engineering/AI_ORCHESTRATION.md` | `docs/engineering/AI_ORCHESTRATION.md` | Updated |
| `docs/engineering/DEVELOPMENT_WORKFLOW.md` | `docs/engineering/DEVELOPMENT_WORKFLOW.md` | Updated |
| `docs/engineering/TASK_FORMAT.md` | `docs/engineering/TASK_FORMAT.md` | Updated |
| Generated transfer receipt | `docs/engineering/INFRASTRUCTURE_PROVENANCE.md` | New provenance record |

## Deliberate Adaptations and Omissions

- AGENTS.md preserves the existing project-specific context table: requirements, layout, ADR, roadmap/status and workflow pointers; shared execution, acceptance, delegation and safety rules updated.
- CLAUDE.md, GEMINI.md, .editorconfig and .gitattributes retained byte-for-byte; behavior already matches the shared template.
- .gitignore retained byte-for-byte; every generic source ignore is covered while Python, private documents/data, models, tools and runtime secret exclusions remain.
- Optional .codex/config.toml prepared with executor-only Sol/medium defaults: no existing project config or conflicting settings found; parent verified current official support on 2026-11-18. Client loading remains unverified.
- No prior provenance receipt is present; prior source baseline unavailable. Available source and destination compared directly; no retirements or unrelated-file changes.

## Verification

- Every listed payload path compared against the requested source and destination bytes; existing payload SHA-256 baselines and staged-file hashes recorded in the preparation manifest.
- Applicable root instructions read; no nested AGENTS.md or CLAUDE.md files found under affected infrastructure directories.
- Local Markdown links, project context pointers, client includes, all four adapter metadata pairs, canonical resources and licenses checked against a staged-over-destination view.
- Fixed Codex model/effort table and four Claude model/effort presets match the requested source. Optional project TOML parses with only the two approved executor-default settings.
- Source-only README, source root instructions, transfer procedure and scripts omitted. Product source, requirements, decisions, tasks, roadmap, status, private data, unrelated skills/presets/settings, permissions and ignores preserved.
- Parent supplied authoritative read-only Git status and HEAD `5d5276fd6c99e2384f9acdcf7a24534d150bd7b2`; existing work in README, roadmap/status, data-layout, pyproject, CLI, T004/T005, CLI tests and untracked parse implementation/tests preserved. Executor Git status itself was sandbox-blocked.
- Product tests not run: this is an instructions-only update.

## Applied Verification

- Applied on 2026-11-18 from source revision `5ab76bf2f5b726998b690b362a15c6e164f4ae85`.
- Prepared content hashes and original destination hashes matched before writing.
- Installed file bytes, local payload links/client includes, fixed model/effort tables, adapters, presets, and optional TOML defaults verified after writing.
- Git diff whitespace check for affected tracked infrastructure files passed.
- Existing unrelated modified/untracked file contents preserved (19 non-secret paths checked by hash).
- Client instruction loading, effective model execution, and quota savings: not verified.
