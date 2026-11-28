import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "swarm.py"
spec = importlib.util.spec_from_file_location("swarm", SCRIPT)
swarm = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = swarm
spec.loader.exec_module(swarm)


class ProfileDiscoveryTests(unittest.TestCase):
    def test_discovers_default_and_existing_profiles_without_creating_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "config.yaml").write_text("model: local\n", encoding="utf-8")
            for name in ("coder", "orchestrator", "code-reviewer"):
                profile = home / "profiles" / name
                profile.mkdir(parents=True)
                (profile / "config.yaml").write_text("model: local\n", encoding="utf-8")
            (home / "profiles" / "incomplete").mkdir(parents=True)

            self.assertEqual(
                swarm.discover_profiles(home),
                ["default", "code-reviewer", "coder", "orchestrator"],
            )

    def test_profile_home_is_normalized_to_global_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            global_home = Path(tmp) / "hermes"
            profile_home = global_home / "profiles" / "coder"
            profile_home.mkdir(parents=True)
            self.assertEqual(swarm.global_hermes_home(profile_home), global_home)


class RosterTests(unittest.TestCase):
    def test_existing_layout_is_joined_without_rebuilding_profiles(self):
        profiles = [
            "default",
            "coder",
            "code-reviewer",
            "doc-writer",
            "explore",
            "general",
            "memtest",
            "opencode",
            "orchestrator",
            "planner",
            "refactorer",
            "researcher",
            "security-auditor",
            "test-writer",
        ]

        roster = swarm.build_roster(profiles)

        self.assertEqual(roster.anchor, "default")
        self.assertEqual(roster.planner, "planner")
        self.assertEqual(roster.verifier, "code-reviewer")
        self.assertEqual(roster.synthesizer, "orchestrator")
        participating = set(roster.workers) | {
            roster.anchor,
            roster.planner,
            roster.verifier,
            roster.synthesizer,
        }
        self.assertEqual(participating, set(profiles))
        self.assertEqual(len(participating), len(profiles))

    def test_roster_falls_back_for_small_custom_layouts(self):
        roster = swarm.build_roster(["default", "alpha", "beta"])
        self.assertEqual(roster.anchor, "default")
        self.assertIn(roster.verifier, {"alpha", "beta"})
        self.assertIn(roster.synthesizer, {"alpha", "beta"})
        self.assertNotEqual(roster.verifier, roster.synthesizer)


class ChatGPTModelTests(unittest.TestCase):
    def test_all_task_overrides_use_chatgpt_subscription_provider(self):
        override = swarm.model_override_args("gpt-5.6-sol-900k")
        self.assertEqual(
            override,
            ["--model", "gpt-5.6-sol-900k", "--provider", "openai-codex"],
        )

    def test_profile_task_titles_cover_known_layout_roles(self):
        self.assertIn("plan", swarm.task_title("planner").lower())
        self.assertIn("test", swarm.task_title("test-writer").lower())
        self.assertIn("security", swarm.task_title("security-auditor").lower())
        self.assertIn("research", swarm.task_title("researcher").lower())


class CoordinationIntegrationTests(unittest.TestCase):
    def test_hermes_command_finds_user_local_binary_when_path_is_minimal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            binary = home / ".local" / "bin" / "hermes"
            binary.parent.mkdir(parents=True)
            binary.write_text("#!/bin/sh\n", encoding="utf-8")
            binary.chmod(0o755)
            with patch.object(swarm.Path, "home", return_value=home), patch.object(
                swarm.shutil, "which", return_value=None
            ), patch.dict(os.environ, {"HERMES_BIN": ""}, clear=False):
                self.assertEqual(swarm.hermes_command(), str(binary))

    def test_todo_task_args_link_goal_to_kanban_root(self):
        args = swarm.todo_add_args("t_root123", "Ship the integration")
        self.assertEqual(args[:3], ["todo", "add", "Swarm - Ship the integration"])
        self.assertIn("--source", args)
        self.assertEqual(args[args.index("--source") + 1], "agent-swarm")
        self.assertEqual(args[args.index("--external-id") + 1], "t_root123")
        self.assertEqual(args[args.index("--execution-mode") + 1], "autonomous")
        self.assertEqual(args[args.index("--approval-state") + 1], "approved")
        self.assertIn("--compact", args)

    def test_extract_todo_id_accepts_compact_todo_payload(self):
        payload = {"ok": True, "task": {"id": "todo123"}}
        self.assertEqual(swarm.extract_todo_id(payload), "todo123")

    def test_advanced_delegation_protocol_is_actionable_and_bounded(self):
        text = swarm.advanced_delegation_protocol()
        self.assertIn("delegate_task", text)
        self.assertIn("independent", text.lower())
        self.assertIn("one batched", text.lower())
        self.assertIn("Kanban", text)

    def test_planner_contract_forbids_mutating_launcher_owned_graph(self):
        text = swarm.planner_board_contract().lower()
        self.assertIn("do not create", text)
        self.assertIn("do not link", text)
        self.assertIn("launcher", text)

    def test_dependency_contract_prevents_verifier_synthesizer_cycle(self):
        text = swarm.dependency_contract()
        self.assertIn("never require the verifier to validate synthesizer", text.lower())
        self.assertIn("predecessor", text.lower())
        self.assertIn("synthesizer", text.lower())

    def test_worker_cards_are_one_shot_to_avoid_goal_gate_deadlocks(self):
        args = swarm.kanban_create_args(
            "Do the assigned role",
            assignee="coder",
            parent="t_root",
            workspace="scratch",
            model="gpt-5.6-sol-900k",
            body="Role-scoped body",
            anchor="default",
        )
        self.assertNotIn("--goal", args)
        self.assertIn("--model", args)
        self.assertIn("--provider", args)
        self.assertEqual(args[args.index("--initial-status") + 1], "blocked")

    def test_release_task_args_unblock_after_graph_is_linked(self):
        self.assertEqual(swarm.release_task_args("t_worker"), ["kanban", "unblock", "t_worker"])

    def test_root_card_is_not_dispatched_as_a_goal_worker(self):
        args = swarm.root_create_args("Ship the integration", "default", "scratch")
        self.assertNotIn("--goal", args)
        self.assertEqual(args[:3], ["kanban", "create", "Swarm goal - Ship the integration"])

    def test_root_completion_includes_evidence_summary(self):
        args = swarm.root_complete_args("t_root")
        self.assertEqual(args[:3], ["kanban", "complete", "t_root"])
        self.assertIn("--summary", args)
        self.assertTrue(args[args.index("--summary") + 1])

    def test_run_manifest_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            manifest = {
                "root_id": "t_root",
                "todo_id": "todo123",
                "worker_ids": ["t_worker"],
                "verifier_id": "t_verify",
                "synthesizer_id": "t_synth",
            }
            path = swarm.save_run_manifest(manifest, home)
            self.assertTrue(path.is_file())
            self.assertEqual(swarm.load_run_manifest("t_root", home), manifest)


if __name__ == "__main__":
    unittest.main()
