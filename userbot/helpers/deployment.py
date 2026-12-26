"""Identify the code loaded at startup and remember when it went live."""

import logging
import os
import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]


def revision(root: Path) -> str | None:
    """Read the checkout HEAD without a Git executable, or use the CI image SHA."""
    git = root / ".git"
    try:
        if git.is_dir():
            value = (git / "HEAD").read_text().strip()
            if value.startswith("ref: "):
                ref = value.removeprefix("ref: ")
                try:
                    value = (git / ref).read_text().strip()
                except FileNotFoundError:
                    for line in (git / "packed-refs").read_text().splitlines():
                        sha, _, name = line.partition(" ")
                        if name == ref:
                            value = sha
                            break
        else:
            value = os.getenv("USERBOT_REVISION", "")
    except (OSError, UnicodeError):
        return None
    return value if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) else None


def source_id(root: Path) -> str:
    """Detect local code changes even when the checkout commit stays the same."""
    digest = sha256()
    for path in [root / "requirements.txt", *sorted((root / "userbot").rglob("*.py"))]:
        relative = path.relative_to(root)
        if relative.parts[:2] == ("userbot", "downloads"):
            continue
        digest.update(relative.as_posix().encode() + b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


class Deployment(NamedTuple):
    """Startup metadata shared by the status commands."""

    commit: str
    source: str
    deployed: str
    started: str

    def summary(self) -> str:
        """Show the revision and deployment time alongside uptime."""
        return f"-> Commit: `{self.commit}`\n-> Deployed: `{self.deployed}`"

    def report(self) -> str:
        """Include the source fingerprint and process start time."""
        return (
            f"**Running version**\nCommit: `{self.commit}`\n"
            f"Source ID: `{self.source}`\nDeployed: `{self.deployed}`\n"
            f"Started: `{self.started}`"
        )


def deployment_report(started: datetime, root: Path = ROOT) -> Deployment:
    """Remember the first successful start of the current revision across restarts."""
    commit = revision(root)
    source = "unknown"
    state = root / "config" / "deployment.txt"
    try:
        source = source_id(root)
        key = f"{commit or '-'} {source}"
        try:
            saved, _, timestamp = state.read_text().strip().rpartition(" ")
            deployed = (
                datetime.fromtimestamp(int(timestamp), UTC) if saved == key else None
            )
        except (FileNotFoundError, ValueError, OverflowError):
            deployed = None
        if deployed is None:
            deployed = datetime.now(UTC)
            temp = state.with_suffix(".tmp")
            temp.write_text(f"{key} {int(deployed.timestamp())}\n")
            temp.replace(state)
        deployed_at = f"{deployed:%Y-%m-%d %H:%M:%S} UTC"
    except OSError:
        logging.getLogger(__name__).warning(
            "Deployment tracking unavailable", exc_info=True
        )
        deployed_at = "unknown"
    return Deployment(
        commit[:12] if commit else "unknown",
        source[:12],
        deployed_at,
        f"{started.astimezone(UTC):%Y-%m-%d %H:%M:%S} UTC",
    )
