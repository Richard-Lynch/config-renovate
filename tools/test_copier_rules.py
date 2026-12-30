"""Tests for project.json5's rules on Copier templates written as `gh:owner/repo`.

Only a template under one of our own owners skips the release cooldown; every `gh:` template is
looked up with the github-tags datasource. The answers files are synthetic. Renovate's own code
(the pinned CLI's modules) reads them, resolves the working tree's two presets and applies the rules,
so nothing is looked up and no repository is contacted.
Run: python3 -m unittest discover -s tools -p 'test_*.py' (part of `make lint`). Stdlib only.
"""

import json
import subprocess
import unittest
from pathlib import Path

import owner
from resolve_presets import npx

ROOT = Path(__file__).resolve().parents[1]
COOLDOWN = "7 days"
# GitHub owner names are case-insensitive, so every spelling of ours is ours.
SPELLINGS = tuple(
    dict.fromkeys(
        spelling
        for known in owner.KNOWN
        for spelling in (known, known.lower(), known.upper())
    )
)
OWN = tuple(f"gh:{name}/template-example" for name in SPELLINGS)
THIRD_PARTY = (
    "gh:someone/template-example",
    *(f"gh:{name}-fork/template-example" for name in SPELLINGS),
    *(f"gh:not-{name}/template-example" for name in SPELLINGS),
    *(f"gh:someone/{name}" for name in SPELLINGS),
    *(f"gh:someone/{name}/template-example" for name in SPELLINGS),
)

# stdin: {default, project, cooldown, answers: {template: file text}}; stdout: {template: outcome}.
# project.json5's own `extends` names default.json5 on GitHub, so the working tree's copy is merged
# in its place. A consumer's cooldown is set in its own config, after both presets.
RESOLVE = """
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { delimiter, dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
const bin = process.env.PATH.split(delimiter).map((dir) => join(dir, "renovate")).find(existsSync);
if (!bin) throw new Error("renovate is not on PATH");
const main = realpathSync(bin);
const load = (path) => import(pathToFileURL(join(dirname(main), path)).href);
const JSON5 = createRequire(main)("json5");
const { resolveConfigPresets } = await load("config/presets/index.js");
const { mergeChildConfig } = await load("config/utils.js");
const { extractPackageFile } = await load("modules/manager/copier/extract.js");
const { applyPackageRules } = await load("util/package-rules/index.js");
const input = JSON.parse(readFileSync(0, "utf8"));
const base = await resolveConfigPresets(JSON5.parse(input.default));
const project = await resolveConfigPresets({ ...JSON5.parse(input.project), extends: [] });
const presets = mergeChildConfig(base.config, project.config);
const config = { ...presets, minimumReleaseAge: input.cooldown };
const outcome = {};
for (const [template, text] of Object.entries(input.answers)) {
  const [dep] = extractPackageFile(text, ".copier-answers.yml").deps;
  const { datasource, packageName, minimumReleaseAge } = await applyPackageRules({
    ...config, ...dep, manager: "copier", packageFile: ".copier-answers.yml",
  });
  outcome[template] = { datasource, packageName, minimumReleaseAge };
}
process.stdout.write(JSON.stringify(outcome));
"""


def resolve(templates: tuple[str, ...]) -> dict[str, dict[str, str | None]]:
    """Each template's datasource, package name and cooldown once Renovate has applied the rules."""
    request = {
        "default": (ROOT / "default.json5").read_text(),
        "project": (ROOT / "project.json5").read_text(),
        "cooldown": COOLDOWN,
        "answers": {
            template: f"_commit: v1.0.0\n_src_path: {template}\n"
            for template in templates
        },
    }
    result = subprocess.run(
        npx("node", "--input-type=module", "--eval", RESOLVE),
        input=json.dumps(request),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Renovate could not apply the rules:\n{result.stderr}")
    return json.loads(result.stdout)


class CopierTemplates(unittest.TestCase):
    outcome: dict[str, dict[str, str | None]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.outcome = resolve((*OWN, *THIRD_PARTY))

    def test_own_templates_skip_the_cooldown(self) -> None:
        for template in OWN:
            with self.subTest(template=template):
                self.assertIsNone(self.outcome[template]["minimumReleaseAge"])

    def test_third_party_templates_keep_the_cooldown(self) -> None:
        for template in THIRD_PARTY:
            with self.subTest(template=template):
                self.assertEqual(self.outcome[template]["minimumReleaseAge"], COOLDOWN)

    def test_every_gh_template_is_looked_up_on_github(self) -> None:
        for template in (*OWN, *THIRD_PARTY):
            with self.subTest(template=template):
                self.assertEqual(self.outcome[template]["datasource"], "github-tags")
                self.assertEqual(
                    self.outcome[template]["packageName"], template.removeprefix("gh:")
                )


if __name__ == "__main__":
    unittest.main()
