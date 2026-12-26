"""Exercise deployment tracking without starting Telegram."""

import importlib.util
import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "deployment", Path(__file__).resolve().parents[1] / "userbot/helpers/deployment.py"
)
deployment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deployment)


class DeploymentTests(unittest.TestCase):
    def setUp(self) -> None:
        """Create a minimal checkout and persistent config directory."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "config").mkdir()
        (self.root / "userbot").mkdir()
        (self.root / "requirements.txt").touch()
        self.head = self.root / ".git/HEAD"
        self.head.parent.mkdir()
        self.head.write_text("a" * 40)

    def report(self, day: int) -> str:
        """Simulate a successful start on the given day."""
        now = datetime(2026, 1, day, tzinfo=UTC)
        with patch.object(deployment, "datetime", wraps=datetime) as clock:
            clock.now.return_value = now
            return deployment.deployment_report(now, self.root).report()

    def test_alive_summary(self) -> None:
        """Keep the status command concise and consistent with the full report."""
        info = deployment.deployment_report(datetime.now(UTC), self.root)
        self.assertEqual(
            info.summary(), f"-> Commit: `aaaaaaaaaaaa`\n-> Deployed: `{info.deployed}`"
        )
        self.assertIn(f"Deployed: `{info.deployed}`", info.report())

    def test_restart_and_updates(self) -> None:
        """Only a changed checkout or changed source resets deployment time."""
        self.assertIn("Commit: `aaaaaaaaaaaa`", self.report(1))
        restarted = self.report(2)
        self.assertIn("Deployed: `2026-01-01", restarted)
        self.assertIn("Started: `2026-01-02", restarted)
        (self.root / "userbot/plugin.py").touch()
        self.assertIn("Deployed: `2026-01-03", self.report(3))
        self.head.write_text("b" * 40)
        self.assertIn("Deployed: `2026-01-04", self.report(4))

    def test_branch_and_packed_refs(self) -> None:
        """Loose branch refs take precedence over packed refs."""
        self.head.write_text("ref: refs/heads/master\n")
        (self.head.parent / "packed-refs").write_text("b" * 40 + " refs/heads/master\n")
        self.assertEqual(deployment.revision(self.root), "b" * 40)
        branch = self.head.parent / "refs/heads/master"
        branch.parent.mkdir(parents=True)
        branch.write_text("c" * 40 + "\n")
        self.assertEqual(deployment.revision(self.root), "c" * 40)

    def test_image_and_missing_metadata(self) -> None:
        """Published images supply a SHA and other builds can omit it."""
        self.head.unlink()
        self.head.parent.rmdir()
        with patch.dict(os.environ, USERBOT_REVISION="d" * 40):
            self.assertIn("Commit: `dddddddddddd`", self.report(1))
        with patch.dict(os.environ, USERBOT_REVISION=""):
            self.assertIn("Commit: `unknown`", self.report(2))
