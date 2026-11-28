# config-renovate

Shared Renovate presets.

| ID | Preset | Extend with | For |
| --- | --- | --- | --- |
| R1 | `default.json5` | `github>Richard-Lynch/config-renovate` | Any repo (incl. template-python-app and ci themselves) |
| R2 | `project.json5` | `github>Richard-Lynch/config-renovate:project` | Repos generated from template-python-app: adds `ignorePaths` for template-owned files |

Project repos render `minimumReleaseAge` themselves from the template's `cooldown_days` constant.
