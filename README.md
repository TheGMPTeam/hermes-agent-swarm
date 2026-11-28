# hermes-agent-swarm

> ChatGPT-subscription-backed autonomous swarms for Hermes Agent, using the profiles you already maintain.

This skill turns an existing Hermes profile layout into one coordinated project system:

- **Hermes Todo** tracks the user-facing goal and lifecycle.
- **Kanban task lists** hold the durable planner, worker, verifier, and synthesizer cards.
- **Advanced Delegation** lets capable profiles use bounded `delegate_task` subagents for genuinely independent subtasks.
- **ChatGPT/Codex OAuth** supplies inference without an OpenAI API key.

It does **not** clone a canned set of profiles, overwrite profile configuration, or copy credentials. Every configured profile is discovered and assigned real work.

## Swarm shape

For a typical existing layout:

```text
root goal + linked Hermes Todo item
 └─ planner          execution plan and delegation map
      ├─ default          integration worker
      ├─ researcher       research worker
      ├─ explore          architecture worker
      ├─ general          cross-cutting worker
      ├─ coder            implementation worker
      ├─ opencode         independent implementation analysis
      ├─ refactorer       structure/refactor worker
      ├─ test-writer      test worker
      ├─ security-auditor security worker
      ├─ doc-writer       documentation worker
      └─ memtest          persistence/state worker
             |
             v
      code-reviewer    verifier, gated on every worker
             |
             v
      orchestrator     synthesizer, gated on verification
```

The exact roster is discovered at runtime. New profiles automatically join the next swarm. The preferred verifier is `code-reviewer`; the preferred synthesizer is `orchestrator`. Sensible fallbacks are selected when those names do not exist.

## Requirements

- Hermes Agent with profiles and the Kanban gateway dispatcher.
- Hermes Todo enabled in the `default` profile.
- Advanced delegation enabled for the planner and synthesizer profiles (`delegation.orchestrator_enabled`, concurrency >= 1, depth >= 1).
- At least three existing profiles.
- ChatGPT/Codex OAuth configured in Hermes:

```bash
hermes auth add openai-codex
hermes auth status openai-codex
```

No OpenAI API key is required. OpenAI documents Codex access through eligible ChatGPT plans and sign-in with a ChatGPT account. Usage remains subject to the plan's Codex limits.

## Install

Clone as a global/default-profile skill:

```bash
git clone https://github.com/TheGMPTeam/hermes-agent-swarm.git ~/.hermes/skills/agent-swarm
```

On Windows Hermes layouts, place it under the global skill root, for example:

```text
%LOCALAPPDATA%\hermes\skills\agent-swarm
```

Do not copy it into every profile. The launcher discovers and dispatches to the existing global profile layout.

## Usage

```bash
# Read-only profile discovery plus OAuth checks; initializes the board if needed.
python scripts/swarm.py setup

# Show exactly how existing profiles will be assigned.
python scripts/swarm.py profiles

# Launch with scratch workspaces.
python scripts/swarm.py launch "Audit and improve this repository"

# Launch with one shared persistent workspace for worker handoff.
python scripts/swarm.py launch_persistent "Build and verify the requested feature"

# Observe and synchronize the linked Todo + Kanban task list.
python scripts/swarm.py status
python scripts/swarm.py task-list
```

Each launch writes a run manifest under the global Hermes home at `agent-swarm/runs/<root-id>.json`. The manifest links the Todo id, Kanban root, planner, workers, verifier, synthesizer, model, and workspace. `status` and `task-list` use this manifest instead of dumping unrelated board history.

### Model selection

The default task override is:

```text
provider: openai-codex
model:    gpt-5.6-sol-900k
```

Override it without changing any profile:

```bash
python scripts/swarm.py --model gpt-6-sol-900k launch_persistent "your goal"
```

or:

```bash
HERMES_SWARM_MODEL=gpt-6-sol-900k python scripts/swarm.py launch "your goal"
```

Use a model shown for your account in Hermes' model picker. Model availability is account- and plan-dependent.

## Profile safety

`setup` deliberately does **not** run any of these operations:

- `hermes profile create`
- `hermes profile describe`
- `hermes config set ... -p PROFILE`
- copying `auth.json`, `.env`, `SOUL.md`, `AGENTS.md`, memories, or skills

Each task receives `--model MODEL --provider openai-codex` as a Kanban task override. Existing profile identities, tools, skills, routing, local-model defaults, and fallback chains remain untouched.

Hermes profiles can read the global OpenAI Codex OAuth state when they have no profile-specific override. `setup` verifies access profile-by-profile before creating a swarm.

## Commands

- `setup` - discover the layout; verify ChatGPT OAuth, Hermes Todo, Kanban, and advanced delegation readiness.
- `profiles` - print the computed planner/worker/verifier/synthesizer roster.
- `models` - print provider, endpoint, selected model, profile count, and OAuth readiness.
- `launch "GOAL"` - create a linked Todo item plus a scratch-workspace Kanban task list.
- `launch_persistent "GOAL"` - create a linked Todo item plus a shared-directory task list whose artifacts survive the run.
- `tasks [ROOT_ID]` / `task-list [ROOT_ID]` - print the recorded task list and synchronize its Todo lifecycle.
- `status [ROOT_ID]` - synchronize the run, print its task states, and show gateway status.
- `stop [ROOT_ID]` - reclaim/archive only that recorded swarm's unfinished cards and block its Todo item.

## Testing

```bash
python -m unittest discover -s tests -v
python -m py_compile scripts/swarm.py
```

The tests cover profile discovery, global/profile home normalization, whole-layout participation, semantic role selection, task titles, and ChatGPT provider overrides.

## Operational notes

- The gateway dispatcher must be running for autonomous pickup: `hermes gateway status`.
- Every existing profile participates. The default profile is the board anchor and an integration worker.
- The planner creates the execution/delegation map before workers promote.
- Workers may use one batched `delegate_task` call for independent subtasks; child claims remain unverified until the assigned profile checks them.
- The verifier depends on every worker; the synthesizer depends on the verifier.
- Todo is the user-facing lifecycle, Kanban is the durable execution task list, and run manifests link both systems.
- Persistent launches use one shared `dir:` workspace. Scratch launches rely on Kanban task results and discard per-worker scratch files.
- OAuth and model limits are real constraints. A large swarm consumes the same ChatGPT/Codex allowance used by other signed-in Codex clients.

## License

[MIT](LICENSE) © TheGMPTeam
