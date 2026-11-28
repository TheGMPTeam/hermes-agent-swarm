---
name: agent-swarm
description: "Use when the user wants a ChatGPT-backed Hermes project swarm that links Todo lifecycle, durable Kanban task lists, every existing profile, and bounded advanced delegation without rebuilding profile configuration."
version: 2.1.0
author: TheGMPTeam
license: MIT
metadata:
  hermes:
    tags: [multi-agent, swarm, kanban, todo, task-list, delegation, autonomous, profiles, chatgpt, codex, oauth]
---

# Agent Swarm - existing profiles, ChatGPT subscription

Use this skill to turn the current Hermes profile layout into an autonomous project system: Hermes Todo is the user-facing lifecycle, Kanban is the durable task list, and bounded `delegate_task` children provide advanced delegation inside assigned work.

## Invariants

- Discover profiles from the active global Hermes home.
- Join every configured profile to the swarm.
- Never create, clone, rebuild, rename, delete, describe, or reconfigure profiles.
- Never copy `auth.json`, `.env`, SOUL files, skills, memories, or credentials between profiles.
- Pin individual Kanban tasks to `openai-codex`, which uses the signed-in ChatGPT/Codex OAuth credential rather than an OpenAI API key.
- Create one Hermes Todo item per swarm and link it to the Kanban root through `source=agent-swarm` and `external-id=<root-id>`.
- Persist a run manifest under `agent-swarm/runs/` so Todo, planner, worker, verifier, synthesizer, model, and workspace ids can be read back exactly.
- Use the existing `planner` profile as a dependency gate when present; it writes the execution and delegation map before workers promote.
- Permit bounded advanced delegation only for genuinely independent subtasks; batch children, verify their evidence, and keep durable state in Kanban.
- Verify OAuth, Todo, Kanban, and delegation readiness before creating cards.
- Preserve each profile's normal model, provider, tools, identity, skills, routing, and fallbacks outside the swarm task.

## Quick start

```bash
hermes auth status openai-codex
python scripts/swarm.py setup
python scripts/swarm.py profiles
python scripts/swarm.py launch_persistent "Complete the requested goal and produce verified artifacts"
python scripts/swarm.py status
```

If OAuth is missing:

```bash
hermes auth add openai-codex
```

## Runtime roster

The script chooses roles from profiles already on disk:

- Board anchor: `default` when present.
- Planner preference: `planner`, `explore`, `general`; the planner gates workers and writes the execution/delegation map.
- Verifier preference: `code-reviewer`, `security-auditor`, `test-writer`, `verifier`, then another available profile.
- Synthesizer preference: `orchestrator`, `doc-writer`, `writer`, `general`, then another available profile.
- Workers: every remaining profile, including `default`, so every profile receives real work.

Known profile names receive role-specific task titles. Unknown profile names still join with a generic task based on the profile name.

## ChatGPT model override

Default:

```text
provider=openai-codex
model=gpt-5.6-sol-900k
```

Override per launch without mutating profiles:

```bash
python scripts/swarm.py --model MODEL launch_persistent "GOAL"
```

or set `HERMES_SWARM_MODEL`.

Use only a model available to the signed-in ChatGPT account. Availability and usage limits depend on the account's plan and current Codex catalog.

## Commands

- `setup` - initialize Kanban; discover profiles; verify OAuth, Todo, and advanced delegation readiness. No profile mutation.
- `profiles` - print planner/worker/verifier/synthesizer assignments without launching work.
- `models` - print selected provider/model and OAuth readiness.
- `launch "GOAL"` - linked Todo + scratch-workspace Kanban task list.
- `launch_persistent "GOAL"` - linked Todo + shared `dir:` task list.
- `tasks [ROOT_ID]` / `task-list [ROOT_ID]` - read the run manifest, fetch exact Kanban task state, and synchronize Todo.
- `status [ROOT_ID]` - synchronized run status plus gateway state.
- `stop [ROOT_ID]` - reclaim/archive only the recorded swarm's unfinished cards and block its Todo item.

## Dependency graph

```text
Hermes Todo goal
        |
        v
planner / delegation map
        |
        v
all workers in parallel
        |
        v
verifier waits for every worker
        |
        v
synthesizer waits for verifier
        |
        v
Todo closes only after synchronized read-back
```

`kanban link PARENT CHILD` means the child depends on the parent. Link planner to each worker, every worker to the verifier, then verifier to synthesizer. Todo state is updated only from exact Kanban read-back through the run manifest.

## Profile layout behavior

The launcher resolves the global Hermes home from:

1. `HERMES_HOME`, normalized back to the global root when it points at `profiles/<name>`;
2. `%LOCALAPPDATA%/hermes` on Windows;
3. `~/.hermes` elsewhere.

A profile is considered configured when its directory contains `config.yaml`. The default profile is the global root when that root contains `config.yaml`.

## Install or update the live skill

Install once in the global/default Hermes skill root; never duplicate the skill into every profile. Keep the repository checkout as the development source and copy only distributable files into the live skill directory with a non-destructive overlay:

```bash
python -c "from pathlib import Path; import shutil; src=Path(r'PATH/TO/hermes-agent-swarm'); dst=Path(r'PATH/TO/global/hermes/skills/agent-swarm'); dst.mkdir(parents=True, exist_ok=True); [shutil.copy2(src/n, dst/n) for n in ('SKILL.md','README.md','LICENSE')]; [shutil.copytree(src/n, dst/n, dirs_exist_ok=True) for n in ('scripts','references','tests')]"
```

Test the installed copy, not only the checkout. Compare hashes for `SKILL.md` and `scripts/swarm.py`; matching hashes prove the live launcher is the reviewed launcher rather than a stale copy.

## Verification

Before reporting a change complete:

```bash
python -m unittest discover -s tests -v
python -m py_compile scripts/swarm.py
python scripts/swarm.py profiles
python scripts/swarm.py setup
hermes -p default todo list --project hermes-agent-swarm
hermes -p default --provider openai-codex -m gpt-5.6-sol-900k -z "Reply exactly SWARM_CHATGPT_OK"
```

A full acceptance run additionally requires `launch_persistent`, polling `task-list ROOT_ID` until every planner/worker/verifier/synthesizer card is `done`, checking the Todo item is `done`, and reading the final artifacts from the shared workspace.

Require:

- all tests pass;
- every configured profile appears exactly once as worker, verifier, or synthesizer;
- `setup` reports zero profile mutations;
- every profile reports `openai-codex: logged in`;
- the live model probe returns exactly `SWARM_CHATGPT_OK`.

## Pitfalls

- Do not restore the old behavior that cloned six canned profiles and rewrote their model/provider/toolsets.
- Do not assume macOS `~/.hermes/hermes-agent/venv/bin/hermes`; resolve `hermes` from PATH or `HERMES_BIN`.
- Do not configure an OpenAI API key for this path. `openai-codex` is OAuth-backed ChatGPT/Codex access.
- Do not use `hermes kanban daemon`; the dispatcher lives in the gateway.
- Do not use `pkill` for stand-down. Archive only task ids from the selected run manifest so unrelated Kanban work survives.
- Do not close the Todo item because a process exited. Close it only after every recorded Kanban task reads back `done`.
- Do not force every worker to delegate. Use `delegate_task` only for independent work, batch children, and verify child claims.
- Do not claim a model is available merely because it is documented; verify the signed-in account's live catalog or run a real probe.
