"""Resolve this repo's presets with real Renovate, as the hosted app does for every consumer.

renovate-config-validator checks each file's shape but never fetches an `extends`, so a preset
name GitHub cannot serve (e.g. `:project` when the file is `project.json5`) passes it and only
fails later, in every consuming repo. This runs the pinned Renovate CLI (`--platform=local`, dry
run) in a throwaway repo whose config extends both presets at the commit under test, and fails on
any warning or error Renovate logs. Needs network and a GitHub token (`GH_TOKEN` or `gh auth`).
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from owner import OWNER

RENOVATE = "renovate@44.257.5"
PRESETS = ("default.json5", "project.json5")
WARN = 40  # bunyan level


def ref() -> str:
    """The commit under test when GitHub has it (CI, a pushed branch), else main."""
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    pushed = subprocess.run(
        ["git", "branch", "-r", "--contains", head],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if os.environ.get("CI") or pushed:
        return head
    print("resolve-presets: HEAD is not on GitHub yet, resolving main", file=sys.stderr)
    return "main"


def token() -> str:
    found = (
        os.environ.get("GH_TOKEN")
        or subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True
        ).stdout.strip()
    )
    if not found:
        sys.exit("resolve-presets: needs GH_TOKEN or `gh auth login`")
    return found


def npx(*command: str) -> list[str]:
    """`command` with the pinned Renovate on its PATH, under the Makefile's pinned Node (NPX)."""
    return [
        *os.environ.get("NPX", "npx --yes").split(),
        "--package",
        RENOVATE,
        "--",
        *command,
    ]


def extends(owner: str, at: str) -> list[str]:
    """The `extends` a consumer writes for every preset, at one commit (tools/owner.py's OWNER)."""
    return [f"github>{owner}/config-renovate:{preset}#{at}" for preset in PRESETS]


def main() -> int:
    at = ref()
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "renovate.json").write_text(json.dumps({"extends": extends(OWNER, at)}))
        # --platform=local reads committed files only
        git = [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=ci",
            "-c",
            "user.email=ci@localhost",
        ]
        subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
        subprocess.run([*git, "add", "renovate.json"], check=True)
        subprocess.run(
            [*git, "commit", "--quiet", "--no-verify", "-m", "presets"], check=True
        )
        github = token()
        result = subprocess.run(
            npx("renovate", "--platform=local", "--dry-run=extract"),
            cwd=repo,
            env={
                **os.environ,
                "RENOVATE_TOKEN": github,  # fetches the presets
                "GITHUB_COM_TOKEN": github,  # github.com lookups, which local mode has no token for
                "LOG_FORMAT": "json",
                "LOG_LEVEL": "warn",
            },
            capture_output=True,
            text=True,
            check=False,
        )
    problems = [
        line
        for line in result.stdout.splitlines()
        if line.startswith("{") and json.loads(line).get("level", 0) >= WARN
    ]
    for line in problems:
        print(line, file=sys.stderr)
    if problems or result.returncode != 0:
        print(result.stderr[-4000:], file=sys.stderr)
        return 1
    print(f"resolve-presets: {', '.join(PRESETS)} resolve at {at}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
