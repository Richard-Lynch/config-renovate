"""Release this repo (fleet lifecycle F1, template-core L5): tag a green main as vX.Y.Z.

    make release VERSION=vX.Y.Z [ARGS=--dry-run]

On the host (it pushes and asks `gh` about CI). It refuses unless the checkout is on a clean `main`
at `origin/main`, the last CI run on that commit passed, VERSION is a plain vX.Y.Z newer than the
last tag, and something this repo ships (`shipped` in `.github/release-rules.json`) changed since
that tag: a repo releases only when what its callers receive changes (OD-10, no update cycles).

Self-pins: a workflow here that calls this repo's own action pins it by commit
(`<owner>/<repo>/.github/actions/x@<sha> # vX.Y.Z`). A release takes two passes:

1. the feature commit is on main: `make release` opens a PR that points every self-pin at it,
   commented with VERSION;
2. once that PR is squash-merged, `make release` again tags the merge commit (annotated).

A repo with no self-pins is tagged in one pass. Stdlib only.
"""

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / ".github" / "release-rules.json"
VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
SHA = re.compile(r"[0-9a-f]{40}")


class ReleaseError(Exception):
    """A precondition failed: nothing was changed."""


def run(*argv: str) -> str:
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        msg = f"{' '.join(argv[:3])}: {result.stderr.strip() or f'exit {result.returncode}'}"
        raise ReleaseError(msg)
    return result.stdout.strip()


def git(*argv: str) -> str:
    return run("git", *argv)


def parse(tag: str) -> tuple[int, int, int]:
    found = VERSION.fullmatch(tag)
    if found is None:
        msg = f"{tag!r} is not vX.Y.Z"
        raise ReleaseError(msg)
    major, minor, patch = (int(part) for part in found.groups())
    return major, minor, patch


def last_tag() -> str | None:
    tags = [t for t in git("tag", "--list", "v*").split() if VERSION.fullmatch(t)]
    return max(tags, key=parse) if tags else None


def slug() -> str:
    """owner/repo from origin's URL."""
    url = git("remote", "get-url", "origin")
    found = re.search(r"[:/]([\w.-]+/[\w.-]+?)(?:\.git)?$", url)
    if found is None:
        msg = f"can't read owner/repo from origin {url}"
        raise ReleaseError(msg)
    return found.group(1)


def shipped_changes(since: str | None) -> list[str]:
    """Shipped paths changed since ``since`` (every shipped path if there is no tag)."""
    globs = json.loads(RULES.read_text())["shipped"]
    changed = git("diff", "--name-only", f"{since}..HEAD") if since else git("ls-files")
    return [
        p for p in changed.splitlines() if any(fnmatch.fnmatch(p, g) for g in globs)
    ]


def self_pin(repo: str) -> re.Pattern[str]:
    return re.compile(
        rf"({re.escape(repo)}/[^@\s]+)@([0-9a-f]{{40}}) # (v\d+\.\d+\.\d+)"
    )


def self_pins(repo: str) -> dict[Path, list[tuple[str, str]]]:
    """Each workflow or action file's self-pins: (commit, version) per pin."""
    pattern = self_pin(repo)
    found = {}
    for path in sorted((ROOT / ".github").rglob("*.y*ml")):
        pins = [(m.group(2), m.group(3)) for m in pattern.finditer(path.read_text())]
        if pins:
            found[path] = pins
    return found


def repinned(text: str, repo: str, commit: str, version: str) -> str:
    """``text`` with every self-pin pointing at ``commit`` and commented ``version``."""
    return self_pin(repo).sub(lambda m: f"{m.group(1)}@{commit} # {version}", text)


def check_main() -> str:
    if (branch := git("branch", "--show-current")) != "main":
        msg = f"on {branch or 'a detached HEAD'}, not main"
        raise ReleaseError(msg)
    if git("status", "--porcelain"):
        msg = "the tree is not clean"
        raise ReleaseError(msg)
    git("fetch", "--quiet", "--tags", "origin", "main")
    head = git("rev-parse", "HEAD")
    if head != git("rev-parse", "origin/main"):
        msg = "main is not at origin/main: pull or push first"
        raise ReleaseError(msg)
    return head


def check_ci(commit: str) -> None:
    runs = json.loads(
        run("gh", "run", "list", "--commit", commit, "--json", "conclusion,name,status")
        or "[]"
    )
    if not runs:
        msg = f"no CI run on {commit[:12]} yet"
        raise ReleaseError(msg)
    failed = [
        r["name"]
        for r in runs
        if r["status"] != "completed" or r["conclusion"] != "success"
    ]
    if failed:
        msg = f"CI on {commit[:12]} is not green: {failed}"
        raise ReleaseError(msg)


def check_version(version: str, previous: str | None) -> None:
    if previous is not None and parse(version) <= parse(previous):
        msg = f"{version} is not newer than {previous}"
        raise ReleaseError(msg)


def pinned_for(
    version: str, head: str, pins: dict[Path, list[tuple[str, str]]]
) -> bool:
    """Whether HEAD is the self-pin commit for ``version``: every pin is at HEAD's parent."""
    parent = git("rev-parse", f"{head}^")
    return all(
        commit == parent and v == version
        for found in pins.values()
        for commit, v in found
    )


def open_self_pin_pr(repo: str, version: str, head: str, *, dry_run: bool) -> None:
    branch = f"release/{version}"
    print(
        f"self-pins: point them at {head[:12]} (# {version}) in a PR, then run this again"
    )
    if dry_run:
        return
    git("switch", "--quiet", "--create", branch)
    try:
        for path in self_pins(repo):
            path.write_text(repinned(path.read_text(), repo, head, version))
        git(
            "commit",
            "--quiet",
            "--all",
            "--message",
            f"chore: self-pins point at {version}'s feature commit",
        )
        git("push", "--quiet", "--set-upstream", "origin", branch)
        body = f"Points every self-pin at {head} for {version}. Squash-merge, then `make release VERSION={version}` tags the merge."
        url = run(
            "gh",
            "pr",
            "create",
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            f"chore: self-pins for {version}",
            "--body",
            body,
        )
    finally:
        git("switch", "--quiet", "main")
    print(f"opened {url}")


def release(version: str, *, dry_run: bool) -> None:
    parse(version)
    head = check_main()
    check_ci(head)
    previous = last_tag()
    check_version(version, previous)
    changed = shipped_changes(previous)
    if not changed:
        msg = f"nothing this repo ships changed since {previous}: no release"
        raise ReleaseError(msg)
    repo = slug()
    pins = self_pins(repo)
    if pins and not pinned_for(version, head, pins):
        open_self_pin_pr(repo, version, head, dry_run=dry_run)
        return
    print(
        f"release {version} at {head[:12]} (since {previous}: {len(changed)} shipped changes)"
    )
    for path in changed:
        print(f"  {path}")
    if dry_run:
        print("dry run: nothing tagged")
        return
    git("tag", "--annotate", version, "--message", f"{repo.split('/')[1]} {version}")
    git("push", "--quiet", "origin", f"refs/tags/{version}")
    print(
        f"pushed {version}: Renovate opens the pin PR in template-core (and every caller)"
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="make release", description=__doc__.splitlines()[0]
    )
    parser.add_argument("version", help="vX.Y.Z")
    parser.add_argument(
        "--dry-run", action="store_true", help="check and say what it would do"
    )
    args = parser.parse_args(argv)
    try:
        release(args.version, dry_run=args.dry_run)
    except ReleaseError as error:
        print(f"release: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
