# Upgrade and Lock

Running `uv-upsync` with no flags raises the lower bound of every upgradable specifier in `[project.dependencies]`, `[project.optional-dependencies]` and `[dependency-groups]` to the newest version the index offers, rewriting only the version token, then runs `uv lock`. An upgrade that does not lock is held back with a warning naming the conflicting dependency, and the rest still land.

## Sub-features

- `upgrade-bump` raises `>=`, `>` and `~=` lower bounds to the newest stable version
- `upgrade-surgical` keeps spacing, markers, extras, caps and comments verbatim
- `upgrade-locations` covers project dependencies, optional dependencies and dependency groups in one run
- `upgrade-pinned` leaves `==` pins and up-to-date specifiers untouched
- `upgrade-lock` re-locks so `uv.lock` matches the new bounds
- `upgrade-held-back` keeps the maximal subset that locks and warns about the rest
- `upgrade-errors` renders a missing `pyproject.toml` as a uv-style `error:` with exit 2

## How to get to it (user POV)

- Run `uv-upsync` inside the project directory
- Run `uv-upsync --project <dir>` or `uv-upsync --directory <dir>` from elsewhere
- Commit with the `uv-upsync` pre-commit hook installed, which runs `uv-upsync` with no arguments when `pyproject.toml` is staged
- Run the GitHub Action with empty `args` (not drivable locally)

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture

- **Default run.** Upgrade everything. Run `$S/verify.sh drive upgrade -- `. Exit code `0`. Stdout is `Resolved 5 packages in <n>ms`, then `Updated alpha v1.0.0 -> v2.0.0`, `Updated bravo v1.0.0 -> v1.4.0`, `Updated tooling v0.1.0 -> v0.3.0`, `Updated 3 dependencies in pyproject.toml`, `Locked dependencies`. Stderr is `warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)`
- **Surgical rewrite.** Read `$E/<NN>-upgrade/pyproject.diff`. Exactly three lines change: `"alpha >= 1.0.0 ; python_version >= '3.8'"` becomes `"alpha >= 2.0.0 ; python_version >= '3.8'"` (spaces and marker intact), `extra = ["bravo>=1.0.0,<1.5"]` becomes `extra = ["bravo>=1.4.0,<1.5"]` (cap intact), `dev = ["tooling~=0.1.0"]` becomes `dev = ["tooling~=0.3.0"]`. The comment line, `pinned==1.0.0`, `widget>=1.0.0` and `gadget>=1.0.0` are context lines, not changes
- **Lock.** Read `$E/<NN>-upgrade/uv.lock.after.sha256` against `uv.lock.before.sha256`. They differ, and `uv.lock.after` has `name = "alpha"` with `version = "2.0.0"` and `source = { registry = "http://127.0.0.1:<port>/simple" }`, and `widget` still at `1.9.0`
- **Project flag.** After a reset, copy the fixture to a sibling the run owns: `O="$(dirname "$F")/other"; rm -rf "$O"; cp -R "$F" "$O"`. Run `$S/verify.sh drive upgrade-project -- --project "$O"`. Stdout matches the default run, the drive's own `pyproject.diff` is empty (the fixture in the working dir is untouched), and `diff "$F/pyproject.toml" "$O/pyproject.toml"` shows the same three bumps
- **Directory flag.** Recopy with the same `rm -rf` and `cp -R`, then run `$S/verify.sh drive upgrade-directory -- --directory "$O"`. Same result as the project flag
- **Missing file.** Point at an empty dir the run owns. Run `mkdir -p "$F/empty"` and `$S/verify.sh drive upgrade-missing -- --project "$F/empty"`. Exit code `2`, stderr `error: No pyproject.toml found at <F>/empty/pyproject.toml`, empty diff
- **Proof.** Keep `$E/<NN>-upgrade/` with its `stdout.txt`, `stderr.txt`, `pyproject.diff` and `uv.lock.after`

## Gotchas

- `Resolved 5 packages` counts only upgradable specifiers. `pinned==1.0.0` is never looked up
- The best-effort path runs `uv lock` once per upgrade after the first failure, so `index-requests.log` grows to around 90 lines. That is expected, not a loop
- `drive` always runs with the fixture as its working dir, so pointing `--project` or `--directory` at `$F` proves nothing. Target the sibling copy and check that `$F` stayed unchanged
- The pre-commit hook form is the bare default run in the project dir. It is covered by the default run, not by a separate harness
