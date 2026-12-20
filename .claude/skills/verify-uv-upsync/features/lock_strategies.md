# Lock Strategies

When the full set of upgrades does not lock, uv-upsync picks one of three behaviors. The default keeps every upgrade that still locks and holds back the rest. `--strict` restores the original `pyproject.toml` and fails. `--resolve` searches the failing package's versions for the newest one that does lock. `--no-lock` skips `uv lock` entirely and writes every upgrade.

## Sub-features

- `lock-best-effort` holds back `widget`, applies the rest, re-locks (also proven in `upgrade_and_lock.md`)
- `lock-strict` rolls back every change, prints uv's resolver error, exits 2
- `lock-resolve` lands `widget` at the newest version compatible with `gadget`
- `lock-no-lock` writes every upgrade, including unlockable ones, and leaves `uv.lock` alone
- `lock-config` enables `--resolve` from `resolve = true` in `[tool.uv-upsync]`

## How to get to it (user POV)

- Run `uv-upsync --strict`
- Run `uv-upsync --resolve`, or set `resolve = true` under `[tool.uv-upsync]`
- Run `uv-upsync --no-lock`
- Pass any of these through the GitHub Action `args` (not drivable locally)

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture before each bullet

- **Strict.** Run `$S/verify.sh drive strict -- --strict`. Exit code `2`. Stdout is only `Resolved 5 packages in <n>ms`. Stderr starts `error: Failed to lock the dependencies, rolling back changes`, then `Caused by: Command ['uv', 'lock'] returned non-zero exit status 1` and uv's resolver text naming `gadget` and `widget<2`. `pyproject.diff` is empty and the `uv.lock` hashes match
- **Resolve.** Run `$S/verify.sh drive resolve -- --resolve`. Exit code `0`. Stdout includes `Updated widget v1.0.0 -> v1.9.0` among four per-package `Updated` lines, then `Updated 4 dependencies in pyproject.toml`, and ends `Locked dependencies`. Stderr is empty. `pyproject.diff` changes `widget>=1.0.0` to `widget>=1.9.0`, and `uv.lock.after` locks `widget` `1.9.0` and `alpha` `2.0.0`
- **Resolve from config.** Run `printf '\n[tool.uv-upsync]\nresolve = true\n' >> "$F/pyproject.toml"`, then `$S/verify.sh drive resolve-config -- `. Same `widget>=1.9.0` result as the flag
- **No lock.** Run `$S/verify.sh drive no-lock -- --no-lock`. Exit code `0`, four per-package `Updated` lines plus the `Updated 4 dependencies in pyproject.toml` summary, no `Locked dependencies`. `pyproject.diff` includes `widget>=2.0.0`, and the `uv.lock` hashes match, so the project is now out of sync with its lockfile
- **Proof.** Keep the four evidence dirs. For strict, the empty diff after a non-zero exit is the rollback proof

## Gotchas

- `--resolve` bisects with one `uv lock` per probe, so its `index-requests.log` is the longest of any journey (over 100 lines)
- The `Caused by` block in strict mode is multi-line and indented. Match `error: Failed to lock` on the first line, not the whole block
- `--no-lock` happily writes a bound that cannot resolve. A follow-up `uv lock` in `$F` fails, which is the expected consequence, not a regression
- `--strict` and `--resolve` together: strict wins, because the rollback happens before any per-package search
