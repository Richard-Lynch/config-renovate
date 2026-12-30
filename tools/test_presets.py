"""Tests for the presets' owner coordinates during the org migration (O5).

The own-tools rule in default.json5 must group the fleet's own packages under either owner, in both
spellings Renovate sees (`owner/repo` for github-tags and actions, the git URL for a git-tags
pin), and resolve_presets.py must build the `github>` coordinate for either owner.
Run: python3 -m unittest discover -s tools -p 'test_*.py' (part of `make lint`). Stdlib only.
"""

import json
import re
import unittest
from pathlib import Path

import owner
import resolve_presets

ROOT = Path(__file__).resolve().parents[1]


def own_tools_matchers() -> list[re.Pattern[str]]:
    """The own-tools rule's matchPackageNames, as Renovate reads them (`/regex/` strings)."""
    text = (ROOT / "default.json5").read_text()
    rule = text[: text.index('groupName: "own tools"')]
    line = rule[rule.rindex("matchPackageNames:") :].split("\n", 1)[0]
    names = json.loads(line.split(":", 1)[1].strip().rstrip(","))
    patterns = []
    for name in names:
        assert name.startswith("/") and name.endswith("/"), name
        patterns.append(re.compile(name[1:-1]))
    return patterns


def matched(package: str) -> bool:
    return any(pattern.search(package) for pattern in own_tools_matchers())


class OwnTools(unittest.TestCase):
    def test_both_owners_match(self) -> None:
        self.assertEqual(len(owner.KNOWN), 2)
        for known in owner.KNOWN:
            for package in (
                f"{known}/devkit-core",
                f"{known}/workflows-python",
                f"https://github.com/{known}/devkit-core",
            ):
                with self.subTest(package=package):
                    self.assertTrue(matched(package))

    def test_others_do_not_match(self) -> None:
        for package in (
            "actions/checkout",
            *(f"someone/{known}" for known in owner.KNOWN),
            "https://github.com/someone/devkit-core",
            *(f"https://gitlab.com/{known}/devkit-core" for known in owner.KNOWN),
            *(f"{known}-fork/devkit-core" for known in owner.KNOWN),
        ):
            with self.subTest(package=package):
                self.assertFalse(matched(package))


class Coordinates(unittest.TestCase):
    def test_extends_for_either_owner(self) -> None:
        for known in owner.KNOWN:
            with self.subTest(owner=known):
                self.assertEqual(
                    resolve_presets.extends(known, "abc123"),
                    [
                        f"github>{known}/config-renovate:default.json5#abc123",
                        f"github>{known}/config-renovate:project.json5#abc123",
                    ],
                )

    def test_resolves_at_the_current_owner(self) -> None:
        self.assertEqual(resolve_presets.OWNER, owner.OWNER)

    def test_this_repo_extends_the_current_owner(self) -> None:
        coordinate = f'"github>{owner.OWNER}/config-renovate:default.json5"'
        self.assertIn(coordinate, (ROOT / "renovate.json5").read_text())

    def test_project_reaches_default_by_a_relative_reference(self) -> None:
        # It inherits the tag a consumer pins; an absolute coordinate follows main or goes stale.
        self.assertIn('extends: ["./default.json5"],', (ROOT / "project.json5").read_text())


if __name__ == "__main__":
    unittest.main()
