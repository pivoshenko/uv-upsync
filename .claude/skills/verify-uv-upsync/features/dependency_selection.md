# Dependency Selection

Users narrow a run to some dependency locations (`--group`), some packages (`-P` / `--upgrade-package`), or everything except some packages (`--exclude`). The same choices can live in `[tool.uv-upsync]` so they apply on every run. CLI flags win over the table, which wins over the defaults.

## Sub-features

- `select-group` limits the run to named locations (`project`, an optional-dependencies extra name, or a dependency group name)
- `select-all-groups` selects every location, the same as passing no `--group`
- `select-package` limits the run to the named packages
- `select-exclude` skips the named packages
- `select-config` reads `exclude`, `group`, `upgrade-package`, `all-groups`, `max-bump`, `prerelease`, `resolve` and `index-url` from `[tool.uv-upsync]`
- `select-config-invalid` rejects a malformed table with a uv-style error and exit 2

## How to get to it (user POV)

- Run `uv-upsync --group dev`, `uv-upsync --all-groups`, `uv-upsync -P bravo`, `uv-upsync --exclude alpha`
- Add a `[tool.uv-upsync]` table to `pyproject.toml` and run `uv-upsync`
- Put the flags in the pre-commit hook `args` or the GitHub Action `args` (the Action is not drivable locally)

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture before each bullet

- **One group.** Run `$S/verify.sh drive group-dev -- --group dev`. Exit code `0`. Stdout `Resolved 1 packages`, `Updated tooling v0.1.0 -> v0.3.0`, `Locked dependencies`. `pyproject.diff` changes only the `dev` line
- **Project location.** Run `$S/verify.sh drive group-project -- --group project`. Only `alpha` is bumped and `widget` is held back. The `extra` and `dev` lines do not change
- **One package.** Run `$S/verify.sh drive package-bravo -- -P bravo`. Stdout `Resolved 1 packages`, `Updated bravo v1.0.0 -> v1.4.0`. Only the `extra` line changes
- **Exclude.** Run `$S/verify.sh drive exclude -- --exclude alpha --exclude widget`. Stdout `Resolved 3 packages`, bumps `bravo` and `tooling` only, no held-back warning
- **Config table.** Run `printf '\n[tool.uv-upsync]\nexclude = ["alpha"]\nmax-bump = "minor"\n' >> "$F/pyproject.toml"`, then `$S/verify.sh drive config -- --dry-run -v`. Stdout has `Skipping alpha >= 1.0.0 ; python_version >= '3.8' (excluded)` once, `Resolved 4 packages`, and `Would update widget v1.0.0 -> v1.9.0` (held to 1.x by `max-bump`)
- **CLI over config.** With the same table, run `$S/verify.sh drive config-override -- --dry-run --exclude widget`. Stdout has `Would update alpha v1.0.0 -> v1.2.0` and no `widget` line, proving the CLI list replaced the table's list rather than merging with it
- **Invalid config.** Run `printf '\n[tool.uv-upsync]\nmax-bump = "tiny"\n' >> "$F/pyproject.toml"`, then `$S/verify.sh drive config-invalid -- --dry-run`. Exit code `2`, stderr `error: Invalid value for 'tool.uv-upsync.max-bump': expected one of major, minor, patch`, empty diff
- **Proof.** Keep each evidence dir. The claim for every bullet is the set of lines in `pyproject.diff`, not only the stdout

## Gotchas

- With no `--group`, every location is already selected, so `--all-groups` and the default produce identical results. Prove `--all-groups` only in combination with a `group` set in `[tool.uv-upsync]`
- The optional-dependencies location is selected by the extra's bare name (`--group extra`), not `optional-dependencies.extra`, even though reports label it `optional-dependencies.extra`
- `Resolved 1 packages` is the real wording for one package
- Flag-shaped settings are OR-ed: a CLI value cannot switch off `resolve = true` or `prerelease = true` from the table
