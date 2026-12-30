# config-renovate

Shared Renovate presets.

| ID | Preset | Extend with | For |
| --- | --- | --- | --- |
| R1 | `default.json5` | `github>Richard-Lynch/config-renovate` | Any repo (incl. template-python-app and ci themselves) |
| R2 | `project.json5` | `github>Richard-Lynch/config-renovate:project` | Repos generated from template-python-app: adds `ignorePaths` for template-owned files |

Project repos render `minimumReleaseAge` themselves from the template's `cooldown_days` constant.

A pin Renovate can't otherwise see opts in with a marker on the line above it: a Dockerfile
`ARG <NAME>_VERSION=...`, a Dockerfile `ARG <NAME>_REF=<commit>` whose tag is in the marker, or a whole
string literal in any Python file (tag and digest update together in the last two):

```dockerfile
# renovate: datasource=git-tags depName=<owner>/<repo> packageName=https://github.com/<owner>/<repo> version=v1.2.3
ARG TOOL_REF=<40-character commit>
```

A repo with its own `customManagers` entry for that `_REF` form should remove it when it takes this
preset version: Renovate adds the two lists together, so the pin would be extracted twice.

```python
# renovate: datasource=docker depName=node
IMAGE = "node:24.22.3-alpine3.24@sha256:<digest>"
```

## Owner

The GitHub owner is named in one place, `OWNER` in `tools/owner.py`, and spelt out only in the files
its `FILES` list holds (the presets' and this repo's `extends`, the Makefile's devkit-core pin, the
release skill, this README); `tools/resolve_presets.py` reads it from there. `make lint` fails on an
owner literal anywhere else. The deliberate exceptions are `default.json5`'s own-tools matcher and
`project.json5`'s own-templates matcher, which accept both owners while the fleet moves to the org
(`tools/test_presets.py`, `tools/test_copier_rules.py`). Moving this
repo is `python3 tools/owner.py set <new-owner>` in a PR merged right after the transfer, then a
release; consumers then change their `extends` to the new owner.

## Releasing

`make release VERSION=vX.Y.Z [ARGS=--dry-run]` on the host (the `release` skill drives it), after
the change is squash-merged and main is green: it tags main (annotated) and pushes the tag. It
is devkit-core's `dk release tag` at the pinned commit (`DEVKIT_CORE_REF` in the Makefile). It
refuses unless main is clean, at origin and green, the version is newer than the last tag, and a
preset changed (`.github/release-rules.json`). dk's own tests cover it. Repos follow `main` until they
pin a tag (template-core plan §8).

## Working here

`make` lists the targets. `make lint` (the validator, the owner check and tests, real Renovate resolving the presets) is exactly what CI runs; `make repo-check` / `make repo-apply`
diff and apply the rulesets and settings in `.github/` (the same `tools/repo.py` every repo carries).
