# config-renovate

Shared Renovate presets.

| ID | Preset | Extend with | For |
| --- | --- | --- | --- |
| R1 | `default.json5` | `github>Richard-Lynch/config-renovate` | Any repo (incl. template-python-app and ci themselves) |
| R2 | `project.json5` | `github>Richard-Lynch/config-renovate:project` | Repos generated from template-python-app: adds `ignorePaths` for template-owned files |

Project repos render `minimumReleaseAge` themselves from the template's `cooldown_days` constant.

A pin Renovate can't otherwise see opts in with a marker on the line above it: a Dockerfile
`ARG <NAME>_VERSION=...`, or a whole string literal in any Python file (tag and digest update together):

```python
# renovate: datasource=docker depName=node
IMAGE = "node:24.22.3-alpine3.24@sha256:<digest>"
```

## Working here

`make` lists the targets. `make lint` is exactly what CI runs; `make repo-check` / `make repo-apply`
diff and apply the rulesets and settings in `.github/` (the same `tools/repo.py` every repo carries).
