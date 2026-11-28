#!/usr/bin/env python3
"""ChatGPT-backed Hermes swarm using the profiles already installed.

The launcher never creates, clones, rewrites, or deletes profiles. It discovers the
current Hermes layout, assigns every existing profile to the swarm, and pins each
Kanban task to the OpenAI Codex OAuth provider used by a ChatGPT subscription.

Usage:
  swarm.py setup
  swarm.py launch "GOAL"
  swarm.py launch_persistent "GOAL"
  swarm.py status [ROOT_ID]
  swarm.py tasks [ROOT_ID]
  swarm.py stop [ROOT_ID]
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
PLANNER_PREFERENCE = ("planner", "explore", "general")
TODO_PROJECT = "hermes-agent-swarm"
TODO_SOURCE = "agent-swarm"
RUNS_DIR = "agent-swarm/runs"


@dataclass(frozen=True)
class Roster:
    anchor: str
    planner: str | None
    workers: tuple[str, ...]
    verifier: str
    synthesizer: str

    @property
    def participants(self) -> tuple[str, ...]:
        roles = (*self.workers, *((self.planner,) if self.planner else ()), self.verifier, self.synthesizer)
        return tuple(dict.fromkeys(roles))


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
    planner = _pick(PLANNER_PREFERENCE, ordered, {anchor, verifier, synthesizer})

    excluded = {verifier, synthesizer}
    if planner:
        excluded.add(planner)
    workers = tuple(name for name in ordered if name not in excluded)
    return Roster(
        anchor=anchor,
        planner=planner,
        workers=workers,
        verifier=verifier,
        synthesizer=synthesizer,
    )


def task_title(profile: str) -> str:
    return TASK_TITLES.get(profile, f"Contribute the {profile.replace('-', ' ')} perspective to the goal")


def model_override_args(model: str) -> list[str]:
    return ["--model", model, "--provider", CHATGPT_PROVIDER]


def root_create_args(goal: str, anchor: str, workspace: str = "scratch") -> list[str]:
    return [
        "kanban", "create", f"Swarm goal - {goal}",
        "--body", goal,
        "--assignee", anchor,
        "--workspace", workspace,
        "--priority", "10",
        "--created-by", anchor,
        "--json",
    ]


def root_complete_args(root_id: str) -> list[str]:
    return [
        "kanban", "complete", root_id,
        "--summary", "Swarm graph created; linked Todo, planner, workers, verifier, and synthesizer are ready.",
        "--metadata", json.dumps({"swarm_graph_ready": True, "root_id": root_id}),
    ]


def advanced_delegation_protocol() -> str:
    return (
        "## Advanced delegation protocol\n"
        "- Use delegate_task only for genuinely independent subtasks that improve the assigned result.\n"
        "- Use one batched delegate_task call for independent children; do not spawn a chain of tiny agents.\n"
        "- Keep delegation bounded by the profile's configured concurrency and spawn depth.\n"
        "- Child findings are unverified until you inspect their evidence.\n"
        "- Put durable coordination and completion state on the Kanban task, not only in child sessions."
    )


def planner_board_contract() -> str:
    return (
        "## Launcher-owned Kanban graph\n"
        "- The launcher has already created and linked every planner, worker, verifier, and synthesizer card.\n"
        "- Do not create, clone, reassign, unblock, block, archive, or complete Kanban cards.\n"
        "- Do not link or unlink Kanban dependencies.\n"
        "- Your coordination artifact is PLAN.md plus your assigned report; describe the existing graph without mutating it."
    )


def dependency_contract() -> str:
    return (
        "## Non-circular dependency contract\n"
        "- The planner defines work only for profiles that are predecessors of the verifier.\n"
        "- The verifier validates planner and worker outputs available before synthesis.\n"
        "- Never require the verifier to validate synthesizer artifacts; the synthesizer is downstream of the verifier.\n"
        "- The synthesizer consumes the passing verifier evidence and alone owns final post-verification artifacts."
    )


def todo_add_args(root_id: str, goal: str) -> list[str]:
    title_goal = " ".join(goal.split())[:120]
    return [
        "todo", "add", f"Swarm - {title_goal}",
        "--project", TODO_PROJECT,
        "--source", TODO_SOURCE,
        "--external-id", root_id,
        "--brief", f"Autonomous Hermes swarm for Kanban root {root_id}: {goal}",
        "--next-action", "Monitor the linked Kanban task list and verify the synthesizer output.",
        "--closure-condition", "All linked Kanban tasks are done and the synthesizer produced a verified result.",
        "--execution-mode", "autonomous",
        "--approval-state", "approved",
        "--status", "open",
        "--plan", "now",
        "--category", "today",
        "--compact",
    ]


def extract_todo_id(payload: dict) -> str:
    task = payload.get("task") if isinstance(payload, dict) else None
    if isinstance(task, dict) and task.get("id"):
        return str(task["id"])
    if isinstance(payload, dict) and payload.get("id"):
        return str(payload["id"])
    raise RuntimeError("Todo mutation returned no task id")


def _runs_path(home: Path | str | None = None) -> Path:
    return global_hermes_home(home) / RUNS_DIR


def save_run_manifest(manifest: dict, home: Path | str | None = None) -> Path:
    root_id = str(manifest.get("root_id") or "").strip()
    if not root_id:
        raise ValueError("Run manifest requires root_id")
    directory = _runs_path(home)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{root_id}.json"
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)
    return path


def load_run_manifest(root_id: str, home: Path | str | None = None) -> dict:
    path = _runs_path(home) / f"{root_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"Invalid run manifest: {path}")
    return payload


def list_run_manifests(home: Path | str | None = None) -> list[dict]:
    directory = _runs_path(home)
    if not directory.is_dir():
        return []
    manifests = []
    for path in sorted(directory.glob("t_*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            manifests.append(payload)
    return manifests


def hermes_command() -> str:
    configured = os.environ.get("HERMES_BIN", "").strip()
    if configured:
        return configured
    found = shutil.which("hermes")
    if found:
        return found
    candidates = (
        Path.home() / ".local" / "bin" / "hermes",
        Path.home() / ".hermes" / "hermes-agent" / "venv" / "bin" / "hermes",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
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


def delegation_status(profile: str) -> dict[str, object]:
    def value(key: str) -> str:
        result = run_profile(profile, "config", "get", key, check=False)
        return result.stdout.strip() if result.returncode == 0 else ""

    enabled = value("delegation.orchestrator_enabled").lower() == "true"
    try:
        max_children = int(value("delegation.max_concurrent_children"))
    except ValueError:
        max_children = 0
    try:
        max_depth = int(value("delegation.max_spawn_depth"))
    except ValueError:
        max_depth = 0
    return {
        "enabled": enabled,
        "max_concurrent_children": max_children,
        "max_spawn_depth": max_depth,
        "ready": enabled and max_children >= 1 and max_depth >= 1,
    }


def todo_ready() -> bool:
    result = run_profile("default", "todo", "list", "--project", TODO_PROJECT, check=False)
    if result.returncode != 0:
        return False
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("ok") is True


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
    if not todo_ready():
        raise RuntimeError("Hermes Todo is unavailable in the default profile")

    delegation_profiles = tuple(dict.fromkeys(filter(None, (roster.planner, roster.synthesizer))))
    delegation = {profile: delegation_status(profile) for profile in delegation_profiles}
    not_ready = [profile for profile, status in delegation.items() if not status["ready"]]
    if not_ready:
        raise RuntimeError(f"Advanced delegation is not enabled for: {', '.join(not_ready)}")

    print(f"  provider:    {CHATGPT_PROVIDER} (ChatGPT subscription OAuth)")
    print(f"  model:       {model}")
    print(f"  anchor:      {roster.anchor}")
    print(f"  planner:     {roster.planner or 'none'}")
    print(f"  workers:     {', '.join(roster.workers)}")
    print(f"  verifier:    {roster.verifier}")
    print(f"  synthesizer: {roster.synthesizer}")
    print(f"  joined:      {len(roster.participants)} existing profiles")
    print(f"  todo board:  ready ({TODO_PROJECT})")
    for profile, state in delegation.items():
        print(
            f"  delegation:  {profile} ready "
            f"(children={state['max_concurrent_children']}, depth={state['max_spawn_depth']})"
        )
    print("  profile mutations: none")
    return roster


def _slug(goal: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", goal.lower())[:48].strip("-") or "swarm"


def kanban_create_args(
    title: str,
    *,
    assignee: str,
    parent: str,
    workspace: str,
    model: str,
    body: str,
    anchor: str,
) -> list[str]:
    return [
        "kanban", "create", title,
        "--body", body,
        "--assignee", assignee,
        "--parent", parent,
        "--workspace", workspace,
        "--priority", "10",
        "--created-by", anchor,
        "--initial-status", "blocked",
        "--json",
        *model_override_args(model),
    ]


def release_task_args(task_id: str) -> list[str]:
    return ["kanban", "unblock", task_id]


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
    args = kanban_create_args(
        title,
        assignee=assignee,
        parent=parent,
        workspace=workspace,
        model=model,
        body=body,
        anchor=anchor,
    )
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
        run(*root_create_args(goal, roster.anchor)),
        "create swarm root",
    )
    root_id = str(root_payload.get("id") or "")
    if not root_id:
        raise RuntimeError("create swarm root returned no id")
    # Close the coordination root before the dispatcher can claim it as worker work.
    run(*root_complete_args(root_id))

    todo_payload = _json_result(
        run_profile("default", *todo_add_args(root_id, goal)),
        "create linked Todo task",
    )
    todo_id = extract_todo_id(todo_payload)
    run_profile("default", "todo", "start", todo_id, "--compact")

    protocol = advanced_delegation_protocol()
    contract = dependency_contract()
    board_contract = planner_board_contract()
    planner_id: str | None = None
    if roster.planner:
        planner_id = _create_task(
            "Create the execution plan and delegation map",
            assignee=roster.planner,
            parent=root_id,
            workspace=workspace_spec,
            model=model,
            body=(
                f"Overall swarm goal:\n{goal}\n\n"
                "Create a concise execution plan, acceptance criteria, dependencies, and a delegation map for "
                "the parallel workers. Write PLAN.md in the shared workspace when one exists. Do not invent "
                "acceptance requirements for downstream synthesizer artifacts.\n\n"
                f"{board_contract}\n\n{contract}\n\n{protocol}"
            ),
            anchor=roster.anchor,
        )

    worker_ids: list[str] = []
    for profile in roster.workers:
        worker_id = _create_task(
            task_title(profile),
            assignee=profile,
            parent=root_id,
            workspace=workspace_spec,
            model=model,
            body=(
                f"Overall swarm goal:\n{goal}\n\n"
                "Complete the assigned role, read PLAN.md if present, and leave exact evidence for downstream "
                f"reviewers.\n\n{protocol}"
            ),
            anchor=roster.anchor,
        )
        worker_ids.append(worker_id)
        if planner_id:
            run("kanban", "link", planner_id, worker_id)

    verifier_id = _create_task(
        "Verify every swarm output against the goal and acceptance criteria",
        assignee=roster.verifier,
        parent=root_id,
        workspace=workspace_spec,
        model=model,
        body=(
            f"Overall swarm goal:\n{goal}\n\n"
            "Review only the planner and worker predecessors. Run concrete checks, report failures with exact "
            "evidence, and approve only when that pre-synthesis task list passes. Do not wait for or require "
            f"synthesizer artifacts.\n\n{contract}\n\n{protocol}"
        ),
        anchor=roster.anchor,
    )
    for worker_id in worker_ids:
        run("kanban", "link", worker_id, verifier_id)
    if planner_id and not worker_ids:
        run("kanban", "link", planner_id, verifier_id)

    synthesizer_id = _create_task(
        "Synthesize the verified outputs into the final deliverable",
        assignee=roster.synthesizer,
        parent=root_id,
        workspace=workspace_spec,
        model=model,
        body=(
            f"Overall swarm goal:\n{goal}\n\n"
            "Use only verified predecessor results. Produce the final integrated deliverable, summarize the Todo/Kanban "
            "task state, and preserve all useful artifacts in the shared workspace. You own post-verification final "
            f"artifacts; do not send them backward as verifier prerequisites.\n\n{contract}\n\n{protocol}"
        ),
        anchor=roster.anchor,
    )
    run("kanban", "link", verifier_id, synthesizer_id)

    # Release the complete graph atomically enough for a live dispatcher: every
    # card was created blocked, so no worker can outrun dependency wiring.
    task_ids = [planner_id, *worker_ids, verifier_id, synthesizer_id]
    for task_id in filter(None, task_ids):
        run(*release_task_args(str(task_id)))

    result: dict[str, object] = {
        "root_id": root_id,
        "todo_id": todo_id,
        "planner_id": planner_id,
        "worker_ids": worker_ids,
        "verifier_id": verifier_id,
        "synthesizer_id": synthesizer_id,
        "profiles": list(roster.participants),
        "provider": CHATGPT_PROVIDER,
        "model": model,
        "workspace": workspace_spec,
        "goal": goal,
        "created_at": datetime.now().astimezone().isoformat(),
    }
    manifest_path = save_run_manifest(result)
    result["manifest"] = str(manifest_path)
    print(json.dumps(result, indent=2))
    print("Dispatcher pickup: `hermes gateway status`; board: `swarm.py status`.")
    return result


def _kanban_task(task_id: str) -> dict:
    payload = _json_result(run("kanban", "show", task_id, "--json"), f"show Kanban task {task_id}")
    task = payload.get("task")
    if not isinstance(task, dict):
        raise RuntimeError(f"Kanban task {task_id} returned no task object")
    return {
        "id": task_id,
        "title": task.get("title"),
        "assignee": task.get("assignee"),
        "status": task.get("status"),
        "summary": payload.get("latest_summary"),
        "error": task.get("last_failure_error"),
    }


def sync_run(manifest: dict) -> dict:
    ids = [manifest.get("planner_id"), *manifest.get("worker_ids", []), manifest.get("verifier_id"), manifest.get("synthesizer_id")]
    tasks = [_kanban_task(str(task_id)) for task_id in ids if task_id]
    statuses = [str(task.get("status") or "unknown") for task in tasks]
    todo_id = str(manifest.get("todo_id") or "")

    if statuses and all(status == "done" for status in statuses):
        if manifest.get("status") != "done":
            run_profile(
                "default", "todo", "done", todo_id,
                "--closure-note", "Linked Kanban task list completed and synthesizer passed.",
                "--evidence", str(manifest.get("workspace") or manifest.get("synthesizer_id") or ""),
                "--compact", check=False,
            )
        manifest["status"] = "done"
        manifest.setdefault("completed_at", datetime.now().astimezone().isoformat())
    elif any(status == "blocked" for status in statuses):
        blocked = [task["id"] for task in tasks if task.get("status") == "blocked"]
        run_profile(
            "default", "todo", "update", todo_id,
            "--status", "blocked",
            "--blocker", f"Blocked Kanban tasks: {', '.join(blocked)}",
            "--next-action", "Inspect blocked Kanban task errors and resume the swarm.",
            "--compact", check=False,
        )
        manifest["status"] = "blocked"
    else:
        counts = {state: statuses.count(state) for state in sorted(set(statuses))}
        run_profile(
            "default", "todo", "update", todo_id,
            "--status", "open",
            "--next-action", f"Monitor Kanban progress: {counts}",
            "--compact", check=False,
        )
        manifest["status"] = "active"

    manifest["tasks"] = tasks
    manifest["synced_at"] = datetime.now().astimezone().isoformat()
    save_run_manifest(manifest)
    return manifest


def task_list(root_id: str | None = None) -> list[dict]:
    manifests = [load_run_manifest(root_id)] if root_id else list_run_manifests()
    runs = []
    for manifest in manifests:
        try:
            runs.append(sync_run(manifest))
        except RuntimeError as exc:
            failed = dict(manifest)
            failed["sync_error"] = str(exc)
            runs.append(failed)
    return runs


def status(root_id: str | None = None) -> None:
    print("== hermes-agent-swarm status ==")
    runs = task_list(root_id)
    if not runs:
        print("No agent-swarm run manifests found.")
    else:
        print(json.dumps(runs if root_id is None else runs[0], indent=2))
    print("--- gateway dispatcher ---")
    run("gateway", "status", echo=True, check=False)


def stop(root_id: str | None = None) -> None:
    """Reclaim and archive only cards belonging to a recorded swarm run."""
    manifests = [load_run_manifest(root_id)] if root_id else list_run_manifests()[:1]
    if not manifests:
        print("No agent-swarm run manifests found.")
        return
    manifest = manifests[0]
    task_ids = [
        manifest.get("planner_id"),
        *manifest.get("worker_ids", []),
        manifest.get("verifier_id"),
        manifest.get("synthesizer_id"),
    ]
    print(f"== hermes-agent-swarm stop {manifest.get('root_id')} ==")
    for task_id in filter(None, task_ids):
        snapshot = _kanban_task(str(task_id))
        if snapshot.get("status") == "running":
            run("kanban", "reclaim", str(task_id), check=False)
        if snapshot.get("status") != "done":
            run("kanban", "archive", str(task_id), check=False)
            print(f"  archived {task_id}")
    todo_id = str(manifest.get("todo_id") or "")
    if todo_id:
        run_profile(
            "default", "todo", "update", todo_id,
            "--status", "blocked",
            "--blocker", "Swarm manually stood down.",
            "--next-action", "Relaunch or inspect the archived Kanban tasks.",
            "--compact", check=False,
        )
    manifest["status"] = "stopped"
    manifest["stopped_at"] = datetime.now().astimezone().isoformat()
    save_run_manifest(manifest)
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
    if roster.planner:
        print(f"planner={roster.planner}")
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
    for name in ("status", "stop", "tasks", "task-list"):
        run_parser = sub.add_parser(name)
        run_parser.add_argument("root_id", nargs="?", help="Kanban root id; defaults to the latest run")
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
        status(args.root_id)
    elif args.command == "stop":
        stop(args.root_id)
    elif args.command in {"tasks", "task-list"}:
        runs = task_list(args.root_id)
        print(json.dumps(runs if args.root_id is None else (runs[0] if runs else {}), indent=2))
    elif args.command == "models":
        show_models(args.model)
    elif args.command == "profiles":
        show_profiles()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
