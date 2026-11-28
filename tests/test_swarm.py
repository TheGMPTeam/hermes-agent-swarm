import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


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
        self.assertEqual(roster.verifier, "code-reviewer")
        self.assertEqual(roster.synthesizer, "orchestrator")
        participating = set(roster.workers) | {
            roster.anchor,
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


if __name__ == "__main__":
    unittest.main()
