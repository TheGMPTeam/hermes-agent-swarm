---
name: agent-swarm
description: "Use when the user wants an autonomous Kanban swarm that joins every existing Hermes profile and runs tasks through the signed-in ChatGPT/Codex subscription without rebuilding profile identities or configuration."
version: 2.0.0
author: TheGMPTeam
license: MIT
metadata:
  hermes:
    tags: [multi-agent, swarm, kanban, autonomous, profiles, chatgpt, codex, oauth]
---

# Agent Swarm - existing profiles, ChatGPT subscription

Use this skill to turn the current Hermes profile layout into an autonomous Kanban swarm.

## Invariants

- Discover profiles from the active global Hermes home.
- Join every configured profile to the swarm.
- Never create, clone, rebuild, rename, delete, describe, or reconfigure profiles.
- Never copy `auth.json`, `.env`, SOUL files, skills, memories, or credentials between profiles.
- Pin individual Kanban tasks to `openai-codex`, which uses the signed-in ChatGPT/Codex OAuth credential rather than an OpenAI API key.
- Verify OAuth access for every discovered profile before creating cards.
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

- `setup` - initialize the Kanban board if needed, discover profiles, verify OAuth, print the roster. No profile mutation.
- `profiles` - print assignments without launching work.
- `models` - print selected provider/model and OAuth readiness.
- `launch "GOAL"` - scratch workspace swarm.
- `launch_persistent "GOAL"` - shared `dir:` workspace swarm.
- `status` - Kanban list plus gateway dispatcher state.
- `stop` - reclaim and archive unfinished cards only; do not kill unrelated Hermes processes.

## Dependency graph

```text
all workers in parallel
        |
        v
verifier waits for every worker
        |
        v
synthesizer waits for verifier
```

`kanban link PARENT CHILD` means the child depends on the parent. Link every worker to the verifier, then the verifier to the synthesizer.

## Profile layout behavior

The launcher resolves the global Hermes home from:

1. `HERMES_HOME`, normalized back to the global root when it points at `profiles/<name>`;
2. `%LOCALAPPDATA%/hermes` on Windows;
3. `~/.hermes` elsewhere.

A profile is considered configured when its directory contains `config.yaml`. The default profile is the global root when that root contains `config.yaml`.

## Verification

Before reporting a change complete:

```bash
python -m unittest discover -s tests -v
python -m py_compile scripts/swarm.py
python scripts/swarm.py profiles
python scripts/swarm.py setup
hermes -p default --provider openai-codex -m gpt-5.6-sol-900k -z "Reply exactly SWARM_CHATGPT_OK"
```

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
- Do not use `pkill` for stand-down. Archive only the unfinished swarm cards so unrelated sessions survive.
- Do not claim a model is available merely because it is documented; verify the signed-in account's live catalog or run a real probe.
