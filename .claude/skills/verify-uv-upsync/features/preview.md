# Preview

`--dry-run` lists the upgrades uv-upsync would make without writing anything, and `--check` does the same but exits 1 when any upgrade would land, which is what the `uv-upsync-check` pre-commit hook and CI gates rely on. Both run the same lock trials as a real run through `uv lock --dry-run`, so an upgrade a real run would hold back is reported as held back here too. With `--no-lock` they skip the lock trials and count every newer version.

## Sub-features

- `preview-dry-run` prints `Would update` lines, a held-back warning and a dry-run warning, writes nothing
- `preview-check-dirty` exits 1 with a count warning when an upgrade that locks exists
- `preview-check-held-back` exits 0 when the only candidate is held back
- `preview-check-clean` exits 0 with `Audited ... all up to date` when nothing is newer
- `preview-no-lock` counts every candidate, held-back ones included, with no lock trials
- `preview-index-error` exits 2 when the package index cannot be reached
- `preview-no-write` leaves `pyproject.toml` and `uv.lock` byte-identical in every mode

## How to get to it (user POV)

- Run `uv-upsync --dry-run` in the project directory
- Run `uv-upsync --check` in the project directory or CI
- Commit with the `uv-upsync-check` pre-commit hook installed, which runs `uv-upsync --check`
- Run the GitHub Action with `args: --check` (not drivable locally)

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture

- **Dry run.** Run `$S/verify.sh drive dry-run -- --dry-run`. Exit code `0`. Stdout is `Resolved 5 packages in <n>ms`, `Would update alpha v1.0.0 -> v2.0.0`, `Would update bravo v1.0.0 -> v1.4.0`, `Would update tooling v0.1.0 -> v0.3.0`, `Would update 3 dependencies in pyproject.toml`. Stderr is `warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)` then `warning: Dry run enabled, no changes were written to pyproject.toml`
- **No write.** In `$E/<NN>-dry-run/`, `pyproject.diff` is empty and the two `uv.lock` hashes match, although `index-requests.log` has about 95 lines from the lock trials
- **Check with upgrades.** Reset, then run `$S/verify.sh drive check-dirty -- --check`. Exit code `1`, the same `Would update` lines on stdout, stderr has the `widget` held-back warning and `warning: 3 dependencies can be upgraded`. Empty diff, equal `uv.lock` hashes
- **Check after a real run.** Reset, run `$S/verify.sh drive upgrade -- `, then `$S/verify.sh drive check-after -- --check`. Exit code `0`. Stdout is only the `Resolved` line, stderr only the `widget` held-back warning, empty diff
- **Check when clean.** Reset, then edit the fixture so nothing is newer: `sed -i.bak -e 's/alpha >= 1.0.0/alpha >= 2.0.0/' -e 's/widget>=1.0.0/widget>=2.0.0/' -e 's/bravo>=1.0.0/bravo>=1.4.0/' -e 's/tooling~=0.1.0/tooling~=0.3.0/' "$F/pyproject.toml" && rm "$F/pyproject.toml.bak"`. Run `$S/verify.sh drive check-clean -- --check`. Exit code `0`, stdout ends with `Audited 5 dependencies, all up to date`, stderr empty
- **No-lock check.** Reset, then run `$S/verify.sh drive no-lock-check -- --no-lock --check`. Exit code `1`, four `Would update` lines including `widget v1.0.0 -> v2.0.0`, stderr `warning: 4 dependencies can be upgraded`, and `index-requests.log` has 5 lines (no lock traffic)
- **Unreachable index.** Run `$S/verify.sh drive bad-index -- --index-url http://127.0.0.1:9/simple --check`. Exit code `2`, empty stdout, stderr `error: Failed to fetch versions for <name>: ...` ending in the OS connection error (`[Errno 111] Connection refused` on Linux, `[Errno 61]` on macOS)
- **Proof.** Keep the evidence dirs. The exit codes `0`, `1`, `0`, `0`, `1`, `2` and the empty diffs are the claim

## Gotchas

- Previews still query the index and run `uv lock --dry-run`, so they cost about as much as a real run. Prove the non-write from the diff and the hashes, not from the flag's name
- The package named in the unreachable-index error varies between runs, because lookups run concurrently. Match `error: Failed to fetch versions for` and `Connection refused`, not a name or an errno number
- A 404 for one package is only a warning (`not found at <url>`), because the package may live on another index. Only other failures exit 2
- If `uv lock --dry-run` fails for a reason other than a conflict, every candidate is held back as `could not be resolved` and `--check` exits 0. Read the held-back reasons before trusting a green check
- `--offline` makes every lookup empty, so `--check --offline` always exits `0`
