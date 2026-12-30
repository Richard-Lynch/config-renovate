"""Tests for default.json5's marked Dockerfile pins, `ARG <NAME>_VERSION=` and `ARG <NAME>_REF=`.

The pinned Renovate reads a synthetic repository (`--platform=local`, extract only) whose config is
the working tree's default.json5, and the test compares what it extracted. The run gets no GitHub
token: that preset extends only Renovate's built-in ones, and an extract looks nothing up.
Run: python3 -m unittest discover -s tools -p 'test_*.py' (part of `make lint`). Stdlib only.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from resolve_presets import npx

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("datasource", "depName", "packageName", "currentValue", "currentDigest")
TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GITHUB_COM_TOKEN", "RENOVATE_TOKEN")
MARKED, NO_PACKAGE, UNMARKED, WRONG_SOURCE = (digit * 40 for digit in "abcd")
DOCKERFILE = f"""\
FROM scratch
# renovate: datasource=pypi depName=example-tool
ARG EXAMPLE_TOOL_VERSION=1.2.3
# renovate: datasource=git-tags depName=someone/marked packageName=https://github.com/someone/marked version=v1.2.3
ARG MARKED_REF={MARKED}
# renovate: datasource=git-tags depName=https://github.com/someone/no-package version=v2.0.0
ARG NO_PACKAGE_REF={NO_PACKAGE}
ARG UNMARKED_REF={UNMARKED}
# an ordinary comment, version=v3.0.0
ARG COMMENTED_REF={UNMARKED}
# renovate: datasource=pypi depName=wrong-source version=v4.0.0
ARG WRONG_SOURCE_REF={WRONG_SOURCE}
"""
VERSION_PIN = {
    "datasource": "pypi",
    "depName": "example-tool",
    "currentValue": "1.2.3",
}
COMMIT_PINS = [
    {
        "datasource": "git-tags",
        "depName": "someone/marked",
        "packageName": "https://github.com/someone/marked",
        "currentValue": "v1.2.3",
        "currentDigest": MARKED,
    },
    {
        "datasource": "git-tags",
        "depName": "https://github.com/someone/no-package",
        "currentValue": "v2.0.0",
        "currentDigest": NO_PACKAGE,
    },
]


def extract(files: dict[str, str]) -> dict[str, list[dict[str, str]]]:
    """What Renovate's regex managers extract from each file, under the working tree's default.json5."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        shutil.copy2(ROOT / "default.json5", repo / "renovate.json5")
        for name, text in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text)
        # --platform=local lists the files git tracks
        subprocess.run(["git", "init", "--quiet", tmp], check=True)
        subprocess.run(["git", "-C", tmp, "add", "-A"], check=True)
        env = {key: value for key, value in os.environ.items() if key not in TOKENS}
        result = subprocess.run(
            npx("renovate", "--platform=local", "--dry-run=extract"),
            cwd=repo,
            env={**env, "LOG_FORMAT": "json", "LOG_LEVEL": "info"},
            capture_output=True,
            text=True,
            check=False,
        )
    records = [
        json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")
    ]
    extracted = [r for r in records if r.get("msg") == "Extracted dependencies"]
    if result.returncode != 0 or len(extracted) != 1:
        raise RuntimeError(
            f"Renovate did not extract:\n{result.stdout}\n{result.stderr}"
        )
    found: dict[str, list[dict[str, str]]] = {}
    for entry in extracted[0]["packageFiles"].get("regex", []):
        found.setdefault(entry["packageFile"], []).extend(
            {field: dep[field] for field in FIELDS if field in dep}
            for dep in entry["deps"]
        )
    return found


class DockerfilePins(unittest.TestCase):
    paths = ("Dockerfile", "services/api/Dockerfile", "template/Dockerfile.jinja")
    found: dict[str, list[dict[str, str]]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = extract(dict.fromkeys(cls.paths, DOCKERFILE))

    def test_version_pin_is_extracted(self) -> None:
        for path in self.paths:
            with self.subTest(path=path):
                pins = [p for p in self.found[path] if "currentDigest" not in p]
                self.assertEqual(
                    [{k: v for k, v in p.items() if k in VERSION_PIN} for p in pins],
                    [VERSION_PIN],
                )

    def test_marked_commit_pins_are_extracted(self) -> None:
        for path in self.paths:
            with self.subTest(path=path):
                pins = [p for p in self.found[path] if "currentDigest" in p]
                self.assertEqual(len(pins), len(COMMIT_PINS), pins)
                for pin, expected in zip(pins, COMMIT_PINS, strict=True):
                    self.assertEqual(pin, {**pin, **expected})

    def test_other_commits_are_not_extracted(self) -> None:
        text = json.dumps(self.found)
        self.assertNotIn(UNMARKED, text)
        self.assertNotIn(WRONG_SOURCE, text)


if __name__ == "__main__":
    unittest.main()
