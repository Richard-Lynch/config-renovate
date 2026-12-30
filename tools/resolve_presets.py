"""Resolve this repo's presets with real Renovate, as the hosted app does for every consumer.

renovate-config-validator checks each file's shape but never fetches an `extends`, so a preset
name GitHub cannot serve (e.g. `:project` when the file is `project.json5`) passes it and only
fails later, in every consuming repo. This runs the pinned Renovate CLI (`--platform=local`,
extract-only dry run) in a throwaway repo pinned to `project.json5` at one ref: the commit under
test, or the ref given as the argument (`make lint REF=v1.2.0`). It fails on any warning or error
Renovate logs, when Renovate read a preset of this repo at any other ref (project.json5 must reach
default.json5 at its own), and when the pin is not an extracted dependency (the `renovate-config`
manager, which is what offers a pinned consumer the next release).
Needs network and a GitHub token (`GH_TOKEN` or `gh auth`).
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from owner import OWNER

RENOVATE = "renovate@44.257.5"
WARN = 40  # bunyan level
# Renovate's own messages (debug and info): the presets it read, and what the managers found.
RESOLVED = "Resolved shallow config, without merging internal presets"
EXTRACTED = "Extracted dependencies"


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
    """The `extends` of a consumer pinned to one ref (tools/owner.py's OWNER)."""
    return [f"github>{owner}/config-renovate:project.json5#{at}"]


def reads(owner: str, at: str) -> list[str]:
    """What Renovate must read for it: project.json5, and default.json5 through it, at that ref."""
    return [*extends(owner, at), f"github>{owner}/config-renovate//default.json5#{at}"]


def main(argv: list[str]) -> int:
    at = argv[0] if argv else ref()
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
                "LOG_LEVEL": "debug",
            },
            capture_output=True,
            text=True,
            check=False,
        )
    lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
    records = [json.loads(line) for line in lines]
    problems = [
        line for line, record in zip(lines, records) if record.get("level", 0) >= WARN
    ]
    read = [
        preset
        for record in records
        if record.get("msg") == RESOLVED
        for preset in record["visitedPresets"]["merged"]
    ]
    if sorted(read) != sorted(reads(OWNER, at)):
        problems.append(
            f"resolve-presets: Renovate read {read}, not {reads(OWNER, at)}"
        )
    pins = [
        dep.get("currentValue")
        for record in records
        if record.get("msg") == EXTRACTED
        for file in record["packageFiles"].get("renovate-config", [])
        for dep in file["deps"]
        if dep.get("depName") == f"{OWNER}/config-renovate"
    ]
    if pins != [at]:
        problems.append(
            f"resolve-presets: the pin is not an extracted dependency (found {pins})"
        )
    for line in problems:
        print(line, file=sys.stderr)
    if problems or result.returncode != 0:
        print(result.stderr[-4000:], file=sys.stderr)
        return 1
    print(f"resolve-presets: read {', '.join(read)}; the pin {at} is a dependency")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
