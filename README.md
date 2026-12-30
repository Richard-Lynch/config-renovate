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

## Pinning a release

Decided by the owner on 2026-12-30
(https://github.com/Richard-Lynch/config-renovate/issues/26#issuecomment-8221031591): a consumer
pins a tagged release of these presets, and the pull request that moves its pin merges by itself
once that repository's checks pass. So every change to the rules reaches a repository as a recorded,
checked pull request, with no manual step.

| ID | A consumer that extends | Reads | Gets a change made here |
| --- | --- | --- | --- |
| P1 | `github>Richard-Lynch/config-renovate:project.json5#v1.2.0` (or `:default.json5#v1.2.0`) | every preset at `v1.2.0` | at the next release, as a Renovate PR that moves the pin and merges on green checks |
| P2 | the same with no `#v...` | every preset from `main` | on its next Renovate run after the merge here, with no PR |

How it holds together:

1. **Releases are tags** `vX.Y.Z` on `main` (Releasing, below); a ruleset stops a pushed tag being
   moved or deleted, so a pinned consumer never sees a later change.
2. **One release for both files.** `project.json5` extends `./default.json5`, a relative preset
   reference: Renovate reads it from the repository and the tag of the file that names it. Nothing
   is rewritten at release time, so the two cannot drift. Needs Renovate 44.29.0 or later.
3. **A pinned consumer is offered each release** by Renovate's `renovate-config` manager, which is
   on by default and which `project.json5` no longer turns off. It only moves a pin that exists: it
   never adds one to an `extends` that has no tag, so P2 stays P2 until that repository pins itself.
4. **The update merges by itself.** A rule in `default.json5` (`matchManagers: ["renovate-config"]`,
   this repository's name) gives it its own PR with `automerge: true`. Renovate merges only on passing
   checks (`ignoreTests` stays off). With Renovate's default `platformAutomerge`, GitHub does the
   merge, so the consumer's default branch must require its checks.

`make lint` proves 2 and 3 with real Renovate on a consumer pinned to the commit under test, and
`make lint REF=v1.2.0` does the same for a release. To go back to following `main`, a consumer
removes the `#v...` from its `extends`.

## Owner

The GitHub owner is named in one place, `OWNER` in `tools/owner.py`, and spelt out only in the files
its `FILES` list holds (this repo's own `extends`, the Makefile's devkit-core pin, the
release skill, this README); `tools/resolve_presets.py` reads it from there. `make lint` fails on an
owner literal anywhere else. The deliberate exceptions are `default.json5`'s own-tools and
preset-pin matchers and `project.json5`'s own-templates matcher, which accept both owners while the
fleet moves to the org
(`tools/test_presets.py`, `tools/test_copier_rules.py`). Moving this
repo is `python3 tools/owner.py set <new-owner>` in a PR merged right after the transfer, then a
release; consumers then change their `extends` to the new owner.

## Releasing

`make release VERSION=vX.Y.Z [ARGS=--dry-run]` on the host (the `release` skill drives it), after
the change is squash-merged and main is green: it tags main (annotated) and pushes the tag. It
is devkit-core's `dk release tag` at the pinned commit (`DEVKIT_CORE_REF` in the Makefile). It
refuses unless main is clean, at origin and green, the version is newer than the last tag, and a
preset changed (`.github/release-rules.json`). dk's own tests cover it. Then `make lint REF=vX.Y.Z`
resolves the new tag as a pinned consumer would. A consumer that pins a tag is offered the new one
by Renovate; one that does not follows `main` (Pinning a release, above).

## Working here

`make` lists the targets. `make lint` (the validator, the owner check and tests, real Renovate resolving the presets) is exactly what CI runs; `make repo-check` / `make repo-apply`
diff and apply the rulesets and settings in `.github/` (the same `tools/repo.py` every repo carries).
