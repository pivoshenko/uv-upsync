---
name: verify-uv-upsync
description: Drive the working-tree uv-upsync CLI end to end against a disposable fixture project and a local PEP 691 index, capturing stdout, stderr, exit code, the pyproject.toml diff and the uv.lock change as evidence. Use when proving a change to uv-upsync works the way a user runs it (upgrade and lock, --dry-run, --check, --strict, --resolve, --format, --max-bump, group selection, [tool.uv-upsync] config), not only that unit tests pass.
---

# Verify uv-upsync

uv-upsync is a short-lived CLI: it reads `pyproject.toml`, asks a PEP 691 index for versions, rewrites lower bounds, and runs `uv lock`. There is no server to keep alive. Verification means: start a fixture index, give the CLI a throwaway project that points at it, run the real binary, and diff what it changed.

The CLI is the main entry point. The pre-commit hooks (`.pre-commit-hooks.yaml`) run the same binary with no arguments or `--check` in the project dir, so a CLI drive in the fixture covers them. The GitHub Action (`action.yaml`) runs the published release through `uvx` on a runner and cannot be driven locally. Never report it as verified from a CLI run.

## Hard Rules

- Never run uv-upsync in the repo root. It would rewrite the repo's own `pyproject.toml` and `uv.lock`, which often hold the user's uncommitted work. `verify.sh drive` always runs inside the fixture
- Run the working tree, `<repo>/.venv/bin/uv-upsync`. `uvx uv-upsync` and `just update` run the published release, and `uv run` may re-lock the repo first
- Every run has its own `VERIFY_RUN_ID`, index port, fixture dir and uv cache, so parallel runs are safe. Never drive or clean up a run you did not launch

## Launch

```bash
S=.claude/skills/verify-uv-upsync/scripts
eval "$($S/verify.sh launch)"      # exports VERIFY_RUN_ID
```

Launch installs the repo venv if `uv-upsync` is missing (`uv sync --all-groups --frozen`, never touches `uv.lock`), starts `scripts/fixture_index.py` on an ephemeral `127.0.0.1` port, writes the baseline fixture, and runs a baseline `uv lock`. Ready is the stderr line `ready: index http://127.0.0.1:<port>/simple, fixture <dir>` followed by the `export` line. Launch refuses to report ready unless the baseline `uv.lock` resolved from the fixture index rather than PyPI. A failed launch kills its index and prints the cleanup command.

The baseline fixture and the fixed index catalog are what every feature file assumes:

| Specifier in the fixture                   | Location                      | Index versions                       | Default result                   |
| ------------------------------------------ | ----------------------------- | ------------------------------------ | -------------------------------- |
| `alpha >= 1.0.0 ; python_version >= '3.8'` | `project`                     | 1.0.0, 1.1.0, 1.2.0, 2.0.0, 2.1.0rc1 | `alpha >= 2.0.0 ; ...`           |
| `pinned==1.0.0`                            | `project`                     | 1.0.0, 1.1.0                         | Untouched                        |
| `widget>=1.0.0`                            | `project`                     | 1.0.0, 1.5.0, 1.9.0, 2.0.0           | Held back, conflicts with gadget |
| `gadget>=1.0.0`                            | `project`                     | 1.0.0 (requires `widget<2`)          | Up to date                       |
| `bravo>=1.0.0,<1.5`                        | `optional-dependencies.extra` | 1.0.0, 1.4.0, 1.5.2                  | `bravo>=1.4.0,<1.5`              |
| `tooling~=0.1.0`                           | `dependency-groups.dev`       | 0.1.0, 0.3.0                         | `tooling~=0.3.0`                 |

A comment line sits above `alpha` in the `dependencies` array and must survive every rewrite.

## Doctor

```bash
$S/verify.sh doctor
```

Read-only. Exits 0 only when every line is `ok`: the binary exists, `uv_upsync` imports from `<repo>/src`, the index pid is the one this run started, the index answers and serves `alpha 2.0.0`, the fixture points at this run's port and has a `uv.lock`, the binary runs, and the repo's own `pyproject.toml` and `uv.lock` hash the same as at launch (edits to `src/` between drives are expected and not checked). It also prints the uv-upsync and uv versions and the fixture and evidence paths. Run it first whenever anything looks off.

## Drive

```bash
$S/verify.sh reset                          # baseline pyproject.toml + fresh uv.lock
$S/verify.sh drive <label> -- <uv-upsync args>
```

`drive` runs `uv-upsync <args>` with the fixture as the working directory, with `NO_COLOR=1` and the run's own `UV_CACHE_DIR`. It prints the exit code, stdout, stderr, the `pyproject.toml` diff, the `uv.lock` hash before and after, and the number of index requests the run made. Each drive mutates the fixture, so `reset` before every journey that expects the baseline.

To exercise `[tool.uv-upsync]`, append to the fixture after `reset` and before `drive`:

```bash
F="${TMPDIR:-/tmp}/verify-uv-upsync/$VERIFY_RUN_ID/fixture"
printf '\n[tool.uv-upsync]\nexclude = ["alpha"]\nmax-bump = "minor"\n' >> "$F/pyproject.toml"
```

In zsh, pass flags as separate words. A quoted `"--format json"` reaches click as one unknown option.

Recipes per feature live in `features/`. Read `features/README.md` first.

## Evidence

Each drive writes `<repo>/.tmp/verify-uv-upsync/evidence/<run-id>/<NN>-<label>/` (`.tmp/` is gitignored):

- `argv.txt`, `stdout.txt`, `stderr.txt`, `exit_code`
- `pyproject.before.toml`, `pyproject.after.toml`, `pyproject.diff`
- `uv.lock.before.sha256`, `uv.lock.after.sha256`, `uv.lock.after`
- `index-requests.log`, every request the fixture index served during this drive

The run root also holds `pyproject.baseline.toml` and `repo-files.before.sha256` / `repo-files.after.sha256`, the hash of the repo's own `pyproject.toml` and `uv.lock` at launch and at cleanup.

Proof standards:

- Drive the binary the way a user does. Calling `parsers.plan_updates` or other internals is a unit test, not a verification
- Prove the action and the end state: stdout or stderr names the change, `pyproject.diff` shows exactly that token swap and nothing else, and `uv.lock.after` contains the new version under `source = { registry = "http://127.0.0.1:<port>/simple" }`
- Prove side effects by observation. `--dry-run` and `--check` still query the index and run `uv lock --dry-run` (non-zero `index-requests.log`), and they are proven not to write by an empty `pyproject.diff` and identical `uv.lock` hashes, not by their names
- Status lines go to stdout and `warning:` / `error:` lines to stderr. Assert each on its own stream
- The fixture index is a mock only in the sense a private index is: it sits behind the production `[[tool.uv.index]]` / `--index-url` boundary, and uv-upsync and `uv lock` both talk to it over real HTTP

## Cleanup

```bash
$S/verify.sh cleanup
```

Kills the index process by the pid this run recorded (after checking its command line is this run's `fixture_index.py`), deletes `$TMPDIR/verify-uv-upsync/<run-id>/` (fixture, wheels, uv cache), and writes `repo-files.after.sha256`. It warns if the repo's own `pyproject.toml` or `uv.lock` changed during the run. Evidence under `.tmp/verify-uv-upsync/evidence/<run-id>/` is never removed. Delete it by hand once it is no longer needed.

## Helpers

- `scripts/verify.sh` - `launch`, `doctor`, `reset`, `drive`, `cleanup` as shown above. Run with no arguments for usage
- `scripts/fixture_index.py <state-dir>` - builds the catalog's wheels into `<state-dir>/index/`, serves PEP 691 JSON at `/simple/<name>/`, wheels at `/files/`, and `/health`, writes the port to `<state-dir>/port`. Started by `launch`. To add a package or version for a new journey, edit its `CATALOG` and the table above together
