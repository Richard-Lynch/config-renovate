"""`make release` (tools/release.py): one pass without self-pins, two with them. `make test`.

Real git in a temporary clone of a temporary origin; `gh` is a fake on PATH. Stdlib unittest.
"""

import contextlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import release

GREEN = [{"name": "lint", "status": "completed", "conclusion": "success"}]
RED = [{"name": "lint", "status": "completed", "conclusion": "failure"}]
REPO = "Richard-Lynch/example"
OLD = "1" * 40
PIN = f"      - uses: {REPO}/.github/actions/run@{OLD} # v1.0.0\n"


def git(cwd: Path, *argv: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    return subprocess.run(
        ["git", *identity, *argv], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


class ReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)], check=False)
        origin = self.tmp / "example.git"
        git(self.tmp, "init", "--quiet", "--bare", "--initial-branch=main", str(origin))
        self.work = self.tmp / "work"
        git(self.tmp, "clone", "--quiet", str(origin), str(self.work))
        git(self.work, "remote", "set-url", "origin", str(origin))
        (self.work / ".github" / "workflows").mkdir(parents=True)
        rules = {"shipped": [".github/workflows/*", ".github/actions/**"]}
        (self.work / ".github" / "release-rules.json").write_text(json.dumps(rules))
        self.workflow = self.work / ".github" / "workflows" / "ci.yml"
        self.workflow.write_text("jobs:\n")
        self.publish("init")
        git(self.work, "tag", "--annotate", "v1.0.0", "--message", "v1.0.0")
        git(self.work, "push", "--quiet", "origin", "v1.0.0")
        self.gh_log = self.tmp / "gh.log"
        self.patch_env()

    def patch_env(self) -> None:
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        gh = bin_dir / "gh"
        runs = self.tmp / "runs.json"
        gh.write_text(
            "#!/bin/sh\n"
            f'echo "$@" >> {self.gh_log}\n'
            f'case "$1 $2" in "run list") cat {runs} ;; "pr create") echo https://pr/1 ;; esac\n'
        )
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        env = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        patches = [
            mock.patch.dict(os.environ, env),
            mock.patch.object(release, "ROOT", self.work),
            mock.patch.object(
                release, "RULES", self.work / ".github" / "release-rules.json"
            ),
            mock.patch.object(release, "slug", lambda: REPO),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.set_runs(GREEN)

    def set_runs(self, runs: list[dict[str, str]]) -> None:
        (self.tmp / "runs.json").write_text(json.dumps(runs))

    def publish(self, message: str) -> None:
        git(self.work, "add", "-A")
        git(self.work, "commit", "--quiet", "-m", message)
        git(self.work, "push", "--quiet", "origin", "main")

    def main(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = release.main(list(argv))
        return code, out.getvalue()

    def tags(self) -> set[str]:
        refs = git(self.work, "ls-remote", "--tags", "--refs", "origin").split()[1::2]
        return {ref.removeprefix("refs/tags/") for ref in refs}

    def test_without_self_pins_one_pass_tags_main(self) -> None:
        self.workflow.write_text("jobs: {lint: {}}\n")
        self.publish("feat: lint")
        code, out = self.main("v1.1.0", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn(".github/workflows/ci.yml", out)
        self.assertEqual(self.tags(), {"v1.0.0"})
        code, out = self.main("v1.1.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.tags(), {"v1.0.0", "v1.1.0"})
        kind = git(self.work, "cat-file", "-t", "v1.1.0")
        self.assertEqual(kind, "tag")  # annotated

    def test_with_self_pins_a_pin_pr_then_the_tag_on_its_merge(self) -> None:
        self.workflow.write_text("jobs:\n  x:\n    steps:\n" + PIN)
        self.publish("feat: an action")
        feature = git(self.work, "rev-parse", "HEAD")
        code, out = self.main("v1.1.0")
        self.assertEqual(code, 0, out)
        self.assertIn("https://pr/1", out)
        self.assertEqual(self.tags(), {"v1.0.0"})
        pinned = git(
            self.work, "show", "origin/release/v1.1.0:.github/workflows/ci.yml"
        )
        self.assertIn(f"run@{feature} # v1.1.0", pinned)
        self.assertEqual(git(self.work, "branch", "--show-current"), "main")
        # The PR is squash-merged: main gets the pin change as one commit.
        self.workflow.write_text(pinned + "\n")
        self.publish("chore: self-pins for v1.1.0 (#2)")
        code, out = self.main("v1.1.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.tags(), {"v1.0.0", "v1.1.0"})
        self.assertEqual(
            git(self.work, "rev-list", "-n1", "v1.1.0"),
            git(self.work, "rev-parse", "HEAD"),
        )

    def test_refusals(self) -> None:
        code, out = self.main("v1.1.0")  # nothing shipped since v1.0.0
        self.assertEqual(code, 1)
        self.assertIn("nothing this repo ships changed", out)
        self.workflow.write_text("jobs: {lint: {}}\n")
        self.publish("feat: lint")
        for version, why in (("1.1.0", "not vX.Y.Z"), ("v1.0.0", "not newer")):
            code, out = self.main(version)
            self.assertEqual(code, 1)
            self.assertIn(why, out)
        self.set_runs(RED)
        code, out = self.main("v1.1.0")
        self.assertEqual(code, 1)
        self.assertIn("not green", out)
        self.set_runs(GREEN)
        self.workflow.write_text("dirty\n")
        code, out = self.main("v1.1.0")
        self.assertEqual(code, 1)
        self.assertIn("not clean", out)
        self.assertEqual(self.tags(), {"v1.0.0"})


if __name__ == "__main__":
    unittest.main()
