---
name: release
description: Release config-renovate (a new vX.Y.Z tag the fleet's Renovate presets pin) after a change to its presets has merged. Use when the user asks to release, tag or ship config-renovate.
user-invocable: true
disable-model-invocation: true
---

# Release config-renovate (template-core L5, fleet F1)

A repo that pins extends these presets at an exact tag
(`github>Richard-Lynch/config-renovate:project.json5#vX.Y.Z`) that Renovate bumps in a PR that
merges on green checks (README, Pinning a release). A repo with no pin follows `main`, and for it a
release only marks a known-good state.
`make release` runs on the host (it pushes a tag as you), so each run needs the user's approval.

1. The preset change is squash-merged and main's CI is green. Agree the version with the user
   (patch: a fix; minor: a new rule or manager; major: a removed rule or a changed default that
   breaks a repo's config).
2. `make release VERSION=vX.Y.Z ARGS=--dry-run`: the checks (clean `main` at origin, CI green,
   newer than the last tag, `default.json5` or `project.json5` changed:
   `.github/release-rules.json`).
3. `make release VERSION=vX.Y.Z`: tags main (annotated) and pushes the tag. Renovate then opens
   the pin PR in every repo that pins a tag.
4. `make lint REF=vX.Y.Z`: real Renovate reads both presets at the new tag, as a pinned repo will.

Never move or delete a pushed tag; a mistake is a new patch release.
