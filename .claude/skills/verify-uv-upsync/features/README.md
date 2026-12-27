# uv-upsync Verification Map

This directory is the maintained source for verifying the user-facing behavior of uv-upsync. Read this index before driving the CLI, then use the matching feature file as the recipe. A proof that drives one convenient entry point is incomplete when the feature file lists others.

## Baseline Preconditions

- Run from the repo root with `S=.claude/skills/verify-uv-upsync/scripts`
- Launch with `eval "$($S/verify.sh launch)"`, which exports `VERIFY_RUN_ID`
- Set `F="${TMPDIR:-/tmp}/verify-uv-upsync/$VERIFY_RUN_ID/fixture"` and `E=.tmp/verify-uv-upsync/evidence/$VERIFY_RUN_ID`
- `$S/verify.sh doctor` exits 0
- The fixture is the baseline from the table in `../SKILL.md`. Run `$S/verify.sh reset` before each journey unless its preconditions say otherwise
- Never drive a run another agent launched, and never run uv-upsync in the repo root

## Driving Conventions

- Run every CLI action through `$S/verify.sh drive <label> -- <args>`. The label names the evidence dir `$E/<NN>-<label>/`
- Treat commands as literal. In zsh, keep each flag and value a separate word
- Edit the fixture only to add the `[tool.uv-upsync]` table or another precondition a recipe names, and only after `reset`
- Assert stdout and stderr separately. Status lines (`Resolved`, `Updated`, `Locked`, `Audited`) are stdout, `warning:` and `error:` are stderr, `Skipping ...` lines appear on stdout only with `-v`

## Proof and Skip Reporting

- CLI proof is the drive's evidence dir: argv, stdout, stderr, exit code, `pyproject.diff`, the `uv.lock` hashes and `index-requests.log`
- A write is proven by `pyproject.diff` showing only the version token change, and a lock by `uv.lock.after` naming the new version
- A non-write is proven by an empty `pyproject.diff` and equal `uv.lock` hashes, never by the flag's name
- Record the feature ID and entry point with every claim
- The GitHub Action entry point cannot be driven locally. Report it as not verified, not as covered by a CLI drive
- Report an unreachable path with the attempted command and the unmet precondition

## Feature Entry Contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. It then uses exactly four H2 sections in this order. The H2 names are fixed by the generator's feature-map contract, so they keep their exact casing.

1. `Sub-features` lists short IDs with one line for each behavior
2. `How to get to it (user POV)` lists every user entry point
3. `Driving it with verify.sh` starts with `Preconditions:` and uses labeled bullets that pair each user action with an exact command and observable result
4. `Gotchas` lists traps that can waste or invalidate a verification run

Keep implementation details out of the map. Name only user paths, flags, required fixture state, commands and observable proof.

## Features

- [Upgrade and lock](./upgrade_and_lock.md) covers the default run: raise lower bounds in every dependency location, keep formatting, re-lock, hold back what does not resolve
- [Preview](./preview.md) covers `--dry-run` and `--check`, their lock trials, the `uv-upsync-check` pre-commit hook and its exit codes
- [Lock strategies](./lock_strategies.md) covers `--strict` rollback, `--resolve` bisection and `--no-lock`
- [Dependency selection](./dependency_selection.md) covers `--group`, `--all-groups`, `-P`, `--exclude` and the `[tool.uv-upsync]` table
- [Version policy](./version_policy.md) covers `--max-bump` and `--prerelease`
- [Output formats](./output_formats.md) covers `--format json`, `--format markdown`, `-q`, `-v`, `--color`, and failure rendering
