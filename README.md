# hermes-agent-swarm

> ChatGPT-subscription-backed autonomous swarms for Hermes Agent, using the profiles you already maintain.

This skill turns an existing Hermes profile layout into one Kanban swarm. It does **not** clone a canned set of profiles, overwrite profile configuration, or copy credentials. Instead it discovers every configured profile, assigns each one real work, and pins each task to Hermes' `openai-codex` OAuth provider so usage comes from the signed-in ChatGPT/Codex allowance rather than an API key.

## Swarm shape

For a typical existing layout:

```text
root goal (default profile owns the board anchor)
 ├─ default          integration worker
 ├─ planner          planning worker
 ├─ researcher       research worker
 ├─ explore          architecture worker
 ├─ general          cross-cutting worker
 ├─ coder            implementation worker
 ├─ opencode         independent implementation analysis
 ├─ refactorer       structure/refactor worker
 ├─ test-writer      test worker
 ├─ security-auditor security worker
 ├─ doc-writer       documentation worker
 ├─ memtest          persistence/state worker
 ├─ code-reviewer    verifier, gated on every worker
 └─ orchestrator     synthesizer, gated on verification
```

The exact roster is discovered at runtime. New profiles automatically join the next swarm. The preferred verifier is `code-reviewer`; the preferred synthesizer is `orchestrator`. Sensible fallbacks are selected when those names do not exist.

## Requirements

- Hermes Agent with profiles and the Kanban gateway dispatcher.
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

# Observe the board and dispatcher.
python scripts/swarm.py status
```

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

- `setup` - discover the layout, initialize Kanban, verify ChatGPT OAuth for every profile.
- `profiles` - print the computed worker/verifier/synthesizer roster.
- `models` - print provider, endpoint, selected model, profile count, and OAuth readiness.
- `launch "GOAL"` - build a scratch-workspace swarm.
- `launch_persistent "GOAL"` - build a shared-directory swarm whose artifacts survive the run.
- `status` - print the Kanban board and gateway status.
- `stop` - reclaim and archive unfinished cards without killing unrelated processes.

## Testing

```bash
python -m unittest discover -s tests -v
python -m py_compile scripts/swarm.py
```

The tests cover profile discovery, global/profile home normalization, whole-layout participation, semantic role selection, task titles, and ChatGPT provider overrides.

## Operational notes

- The gateway dispatcher must be running for autonomous pickup: `hermes gateway status`.
- Every existing profile participates. The default profile is both the board anchor and an integration worker.
- The verifier depends on every worker; the synthesizer depends on the verifier.
- Persistent launches use one shared `dir:` workspace. Scratch launches rely on Kanban task results and discard per-worker scratch files.
- OAuth and model limits are real constraints. A large swarm consumes the same ChatGPT/Codex allowance used by other signed-in Codex clients.

## License

[MIT](LICENSE) © TheGMPTeam
