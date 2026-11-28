#!/usr/bin/env python3
"""ChatGPT-backed Hermes swarm using the profiles already installed.

The launcher never creates, clones, rewrites, or deletes profiles. It discovers the
current Hermes layout, assigns every existing profile to the swarm, and pins each
Kanban task to the OpenAI Codex OAuth provider used by a ChatGPT subscription.

Usage:
  swarm.py setup
  swarm.py launch "GOAL"
  swarm.py launch_persistent "GOAL"
  swarm.py status
  swarm.py stop
  swarm.py models
  swarm.py profiles
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

CHATGPT_PROVIDER = "openai-codex"
CHATGPT_BASE_URL = "https://chatgpt.com/backend-api/codex"
DEFAULT_MODEL = os.environ.get("HERMES_SWARM_MODEL", "gpt-5.6-sol-900k")

TASK_TITLES = {
    "default": "Integrate the goal across the existing Hermes environment",
    "planner": "Plan the implementation and define acceptance criteria",
    "researcher": "Research the goal and gather source-backed findings",
    "explore": "Explore the repository and identify relevant architecture",
    "general": "Investigate cross-cutting concerns and integration risks",
    "coder": "Implement the required code and run focused tests",
    "opencode": "Produce an independent implementation analysis",
    "refactorer": "Review structure and propose minimal safe refactors",
    "test-writer": "Create and run tests for the requested behavior",
    "security-auditor": "Audit security privacy and credential boundaries",
    "doc-writer": "Draft user-facing documentation and migration notes",
    "writer": "Draft user-facing documentation and migration notes",
    "memtest": "Check persistence memory and state-handling behavior",
    "visioner": "Inspect visual output and report interface defects",
}

SYNTHESIZER_PREFERENCE = ("orchestrator", "doc-writer", "writer", "general")
VERIFIER_PREFERENCE = ("code-reviewer", "security-auditor", "test-writer", "verifier")


@dataclass(frozen=True)
class Roster:
    anchor: str
    workers: tuple[str, ...]
    verifier: str
    synthesizer: str

    @property
    def participants(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.workers, self.verifier, self.synthesizer)))


def global_hermes_home(home: Path | str | None = None) -> Path:
    """Resolve the global Hermes root even when HERMES_HOME names a profile."""
    if home is None:
        configured = os.environ.get("HERMES_HOME", "").strip()
        if configured:
            candidate = Path(configured).expanduser()
        elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
            candidate = Path(os.environ["LOCALAPPDATA"]) / "hermes"
        else:
            candidate = Path.home() / ".hermes"
    else:
        candidate = Path(home).expanduser()

    candidate = candidate.resolve()
    if candidate.parent.name == "profiles":
        return candidate.parent.parent
    return candidate


def discover_profiles(home: Path | str | None = None) -> list[str]:
    """Return configured profiles without creating or modifying any profile."""
    root = global_hermes_home(home)
    profiles: list[str] = []
    if (root / "config.yaml").is_file():
        profiles.append("default")

    profiles_dir = root / "profiles"
    if profiles_dir.is_dir():
        profiles.extend(
            child.name
            for child in profiles_dir.iterdir()
            if child.is_dir() and (child / "config.yaml").is_file()
        )
    return sorted(dict.fromkeys(profiles), key=lambda name: (name != "default", name))


def _pick(preferences: Iterable[str], available: Sequence[str], excluded: set[str]) -> str | None:
    for name in preferences:
        if name in available and name not in excluded:
            return name
    for name in available:
        if name not in excluded:
            return name
    return None


def build_roster(profiles: Sequence[str]) -> Roster:
    """Assign every existing profile; never synthesize a replacement profile."""
    ordered = list(dict.fromkeys(profiles))
    if len(ordered) < 3:
        raise ValueError("At least three existing profiles are required for worker/verifier/synthesizer roles")

    anchor = "default" if "default" in ordered else ordered[0]
    synthesizer = _pick(SYNTHESIZER_PREFERENCE, ordered, {anchor})
    if synthesizer is None:
        raise ValueError("No synthesizer profile is available")
    verifier = _pick(VERIFIER_PREFERENCE, ordered, {anchor, synthesizer})
    if verifier is None:
        raise ValueError("No verifier profile is available")

    workers = tuple(name for name in ordered if name not in {verifier, synthesizer})
    return Roster(anchor=anchor, workers=workers, verifier=verifier, synthesizer=synthesizer)


def task_title(profile: str) -> str:
    return TASK_TITLES.get(profile, f"Contribute the {profile.replace('-', ' ')} perspective to the goal")


def model_override_args(model: str) -> list[str]:
    return ["--model", model, "--provider", CHATGPT_PROVIDER]


def hermes_command() -> str:
    configured = os.environ.get("HERMES_BIN", "").strip()
    if configured:
        return configured
    found = shutil.which("hermes")
    if found:
        return found
    legacy = Path.home() / ".hermes" / "hermes-agent" / "venv" / "bin" / "hermes"
    if legacy.exists():
        return str(legacy)
    raise RuntimeError("Hermes CLI not found; set HERMES_BIN or add hermes to PATH")


def run(*args: str, check: bool = True, echo: bool = False) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([hermes_command(), *args], capture_output=True, text=True)
    if echo:
        if result.stdout:
            print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="" if result.stderr.endswith("\n") else "\n")
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"Hermes exited {result.returncode}")
    return result


def run_profile(profile: str, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run("-p", profile, *args, check=check)


def _json_result(result: subprocess.CompletedProcess[str], action: str) -> dict:
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"{action} did not return JSON: {detail}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"{action} returned an unexpected payload")
    return payload


def auth_status(profile: str) -> bool:
    result = run_profile(profile, "auth", "status", CHATGPT_PROVIDER, check=False)
    return result.returncode == 0 and "logged in" in (result.stdout + result.stderr).lower()


def setup(model: str = DEFAULT_MODEL) -> Roster:
    print("== hermes-agent-swarm setup ==")
    profiles = discover_profiles()
    roster = build_roster(profiles)
    run("kanban", "init", check=False)

    missing_auth = [profile for profile in profiles if not auth_status(profile)]
    if missing_auth:
        joined = ", ".join(missing_auth)
        raise RuntimeError(
            f"ChatGPT OAuth is unavailable to profiles: {joined}. "
            "Run `hermes auth add openai-codex` in the global/default profile."
        )

    print(f"  provider:    {CHATGPT_PROVIDER} (ChatGPT subscription OAuth)")
    print(f"  model:       {model}")
    print(f"  anchor:      {roster.anchor}")
    print(f"  workers:     {', '.join(roster.workers)}")
    print(f"  verifier:    {roster.verifier}")
    print(f"  synthesizer: {roster.synthesizer}")
    print(f"  joined:      {len(roster.participants)} existing profiles")
    print("  profile mutations: none")
    return roster


def _slug(goal: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", goal.lower())[:48].strip("-") or "swarm"


def _create_task(
    title: str,
    *,
    assignee: str,
    parent: str,
    workspace: str,
    model: str,
    body: str,
    anchor: str,
) -> str:
    args = [
        "kanban", "create", title,
        "--body", body,
        "--assignee", assignee,
        "--parent", parent,
        "--workspace", workspace,
        "--priority", "10",
        "--created-by", anchor,
        "--goal",
        "--json",
        *model_override_args(model),
    ]
    payload = _json_result(run(*args), f"create task for {assignee}")
    task_id = payload.get("id")
    if not task_id:
        raise RuntimeError(f"create task for {assignee} returned no id")
    return str(task_id)


def launch(
    goal: str,
    *,
    persistent: bool = False,
    workspace: str | None = None,
    model: str = DEFAULT_MODEL,
) -> dict[str, object]:
    roster = setup(model)
    if persistent:
        target = Path(workspace).expanduser() if workspace else (
            global_hermes_home() / "swarm-workspaces" / f"{_slug(goal)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        )
        target.mkdir(parents=True, exist_ok=True)
        workspace_spec = f"dir:{target.resolve()}"
    else:
        workspace_spec = "scratch"

    root_payload = _json_result(
        run(
            "kanban", "create", f"Swarm goal - {goal}",
            "--body", goal,
            "--assignee", roster.anchor,
            "--workspace", "scratch",
            "--priority", "10",
            "--created-by", roster.anchor,
            "--json",
        ),
        "create swarm root",
    )
    root_id = str(root_payload.get("id") or "")
    if not root_id:
        raise RuntimeError("create swarm root returned no id")
    run("kanban", "complete", root_id)

    worker_ids: list[str] = []
    for profile in roster.workers:
        worker_ids.append(
            _create_task(
                task_title(profile),
                assignee=profile,
                parent=root_id,
                workspace=workspace_spec,
                model=model,
                body=f"Overall swarm goal:\n{goal}\n\nComplete the assigned role and leave evidence for downstream reviewers.",
                anchor=roster.anchor,
            )
        )

    verifier_id = _create_task(
        "Verify every swarm output against the goal and acceptance criteria",
        assignee=roster.verifier,
        parent=root_id,
        workspace=workspace_spec,
        model=model,
        body=f"Overall swarm goal:\n{goal}\n\nReview every worker result. Report failures with exact evidence before approving.",
        anchor=roster.anchor,
    )
    for worker_id in worker_ids:
        run("kanban", "link", worker_id, verifier_id)

    synthesizer_id = _create_task(
        "Synthesize the verified outputs into the final deliverable",
        assignee=roster.synthesizer,
        parent=root_id,
        workspace=workspace_spec,
        model=model,
        body=f"Overall swarm goal:\n{goal}\n\nUse only verified results and produce the final integrated deliverable.",
        anchor=roster.anchor,
    )
    run("kanban", "link", verifier_id, synthesizer_id)

    result: dict[str, object] = {
        "root_id": root_id,
        "worker_ids": worker_ids,
        "verifier_id": verifier_id,
        "synthesizer_id": synthesizer_id,
        "profiles": list(roster.participants),
        "provider": CHATGPT_PROVIDER,
        "model": model,
        "workspace": workspace_spec,
    }
    print(json.dumps(result, indent=2))
    print("Dispatcher pickup: `hermes gateway status`; board: `swarm.py status`.")
    return result


def status() -> None:
    print("== hermes-agent-swarm status ==")
    run("kanban", "list", echo=True, check=False)
    print("--- gateway dispatcher ---")
    run("gateway", "status", echo=True, check=False)


def stop() -> None:
    """Reclaim and archive unfinished cards without killing unrelated processes."""
    print("== hermes-agent-swarm stop ==")
    result = run("kanban", "list", "--json", check=False)
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError:
        rows = []
    if not isinstance(rows, list):
        rows = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        task_id = str(row["id"])
        if row.get("status") == "running":
            run("kanban", "reclaim", task_id, check=False)
        if row.get("status") != "done":
            run("kanban", "archive", task_id, check=False)
            print(f"  archived {task_id}")
    print("stand-down complete")


def show_models(model: str = DEFAULT_MODEL) -> None:
    profiles = discover_profiles()
    available = all(auth_status(profile) for profile in profiles)
    print(f"provider={CHATGPT_PROVIDER}")
    print(f"base_url={CHATGPT_BASE_URL}")
    print(f"model={model}")
    print(f"profiles={len(profiles)}")
    print(f"oauth={'ready' if available else 'missing'}")
    print("Override with --model MODEL or HERMES_SWARM_MODEL.")


def show_profiles() -> None:
    roster = build_roster(discover_profiles())
    print(f"anchor={roster.anchor}")
    for profile in roster.workers:
        print(f"worker={profile}\t{task_title(profile)}")
    print(f"verifier={roster.verifier}")
    print(f"synthesizer={roster.synthesizer}")


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", default=DEFAULT_MODEL, help="ChatGPT Codex model slug")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("setup")
    for name in ("launch", "launch_persistent"):
        launch_parser = sub.add_parser(name)
        launch_parser.add_argument("goal")
        launch_parser.add_argument("--workspace", help="Shared workspace path (persistent launch only)")
    sub.add_parser("status")
    sub.add_parser("stop")
    sub.add_parser("models")
    sub.add_parser("profiles")
    return cli


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "setup":
        setup(args.model)
    elif args.command == "launch":
        launch(args.goal, model=args.model)
    elif args.command == "launch_persistent":
        launch(args.goal, persistent=True, workspace=args.workspace, model=args.model)
    elif args.command == "status":
        status()
    elif args.command == "stop":
        stop()
    elif args.command == "models":
        show_models(args.model)
    elif args.command == "profiles":
        show_profiles()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
