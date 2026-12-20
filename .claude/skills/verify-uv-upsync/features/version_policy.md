# Version Policy

`--max-bump` caps how far a bound may move (`major`, `minor`, or `patch` release level relative to the current bound), and `--prerelease` lets pre-release versions count as candidates. Both also apply from `max-bump` and `prerelease` in `[tool.uv-upsync]`.

## Sub-features

- `policy-max-bump-minor` stays within the current major version
- `policy-max-bump-patch` stays within the current minor version, reporting held bumps under `-v`
- `policy-prerelease-off` ignores `2.1.0rc1` by default
- `policy-prerelease-on` picks `2.1.0rc1` with `--prerelease`

## How to get to it (user POV)

- Run `uv-upsync --max-bump minor` or `uv-upsync --max-bump patch`
- Run `uv-upsync --prerelease`
- Set `max-bump` or `prerelease` under `[tool.uv-upsync]`

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture before each bullet

- **Minor cap.** Run `$S/verify.sh drive max-bump-minor -- --max-bump minor`. Exit code `0`. Stdout `Resolved 5 packages in <n>ms`, `Updated alpha v1.0.0 -> v1.2.0`, `Updated widget v1.0.0 -> v1.9.0`, `Updated bravo v1.0.0 -> v1.4.0`, `Updated tooling v0.1.0 -> v0.3.0`, `Updated 4 dependencies in pyproject.toml`, `Locked dependencies`. No held-back warning, because `widget` 1.9.0 is compatible with `gadget`
- **Patch cap.** Run `$S/verify.sh drive max-bump-patch -- --max-bump patch --dry-run -v`. Exit code `0`. Stdout lists `Skipping alpha >= 1.0.0 ; python_version >= '3.8' (v2.0.0 exceeds --max-bump patch)`, `Skipping widget>=1.0.0 (v2.0.0 exceeds --max-bump patch)`, `Skipping bravo>=1.0.0,<1.5 (v1.4.0 exceeds --max-bump patch)` and `Skipping tooling~=0.1.0 (v0.3.0 exceeds --max-bump patch)`, plus `Skipping gadget>=1.0.0 (up to date)`, then `Audited 5 dependencies, all up to date`. Empty diff
- **Pre-release default.** Run `$S/verify.sh drive stable-only -- --dry-run`. `alpha` goes to `v2.0.0`, never `v2.1.0rc1`
- **Pre-release on.** Run `$S/verify.sh drive prerelease -- --prerelease --dry-run`. Stdout `Would update alpha v1.0.0 -> v2.1.0rc1`
- **Proof.** Keep the four evidence dirs, comparing the `alpha` line across them

## Gotchas

- The patch-cap skip reasons appear only with `-v`. Without it, the run just says `all up to date`, which looks identical to a project with nothing newer
- The tilde specifier `tooling~=0.1.0` moves to `~=0.3.0` under `--max-bump minor`, because the cap compares release segments, and `0.1` to `0.3` stays within major `0`
- Use `--dry-run` for the pre-release journey: `--prerelease` without it rewrites `alpha` to a release candidate and re-locks, which later journeys then inherit unless you `reset`
