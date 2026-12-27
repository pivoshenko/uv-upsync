# Output Formats

The summary prints as uv-styled text by default. `--format json` emits a machine-readable object and `--format markdown` a pull-request body, which is what the GitHub Action's `summary` output carries. Any non-text format suppresses the status lines so stdout parses cleanly. `-q` silences status lines in text mode, `-v` adds per-specifier skip reasons, and `--color` forces or disables ANSI colors.

## Sub-features

- `format-text` prints `Resolved`, `Updated`, `Locked` status lines
- `format-json` prints `{"updated": [...], "held_back": [...]}` with `name`, `group`, `old`, `new` per entry, and nothing else on stdout
- `format-markdown` prints `### Updated dependencies` and `### Held back` sections
- `format-quiet` prints no status lines with `-q`
- `format-verbose` adds `Skipping ... (<reason>)` lines with `-v`
- `format-color` colors text output with `--color always` even when `NO_COLOR` is set

## How to get to it (user POV)

- Run `uv-upsync --format json` or `uv-upsync --format markdown`
- Run `uv-upsync -q` or `uv-upsync -v`
- Run `uv-upsync --color always|never|auto`
- Run the GitHub Action with `args: --format markdown` and read its `summary` output (not drivable locally)

## Driving it with verify.sh

Preconditions:

- `$S/verify.sh doctor` exits 0
- `$S/verify.sh reset` has restored the baseline fixture before each bullet

- **JSON.** Run `$S/verify.sh drive json -- --format json`. Exit code `0`. `python3 -m json.tool "$E/<NN>-json/stdout.txt"` succeeds. `updated` has `alpha` (`project`, `1.0.0` to `2.0.0`), `bravo` (`optional-dependencies.extra`, `1.0.0` to `1.4.0`) and `tooling` (`dependency-groups.dev`, `0.1.0` to `0.3.0`). `held_back` has `widget` (`project`, `1.0.0` to `2.0.0`). Stderr is empty. The fixture was still written and locked, so the diff matches the default run
- **Markdown.** Run `$S/verify.sh drive markdown -- --format markdown`. Stdout starts with `### Updated dependencies`, has one `- ` bullet per updated package with its group in parentheses, then `### Held back` with the `widget` bullet. No `Resolved` or `Locked` lines
- **Quiet.** Run `$S/verify.sh drive quiet -- -q --dry-run`. Stdout is empty. Stderr still has `warning: Held back widget v1.0.0 -> v2.0.0 (conflicts with gadget)` and `warning: Dry run enabled, no changes were written to pyproject.toml`
- **Verbose.** Run `$S/verify.sh drive verbose -- -v --dry-run`. Stdout begins with `Skipping gadget>=1.0.0 (up to date)` before the `Resolved` line, and each skip line appears once
- **Color.** Run `$S/verify.sh drive color -- --color always --dry-run`. Exit code `0`. `cat -v "$E/<NN>-color/stdout.txt"` shows `^[[` escape sequences around `Resolved` and `Would update`, and stderr warnings are colored too, although `drive` sets `NO_COLOR=1`. The default drives contain no escapes
- **Format with dry run.** Run `$S/verify.sh drive md-dry -- --format markdown --dry-run`. Stdout is the markdown body only, stderr is only `warning: Dry run enabled, no changes were written to pyproject.toml`, and the diff is empty. The `Held back` warning is text-mode only, so it is absent here
- **Proof.** Keep the six evidence dirs. For JSON, the successful `json.tool` parse of the raw `stdout.txt` is the claim

## Gotchas

- `--format` does not imply `--dry-run`. A JSON or markdown run writes and locks like a default run, so `reset` afterwards
- Markdown bullets contain an emoji and a Unicode arrow. Assert on the backticked package name and the group, not on those characters
- When nothing is upgradable, JSON prints both lists empty and markdown prints `No dependencies were updated.`
- With `--format json` or `--format markdown`, `-q` and `-v` change nothing: quiet is already on, so `Skipping` lines are suppressed too
- `-q` silences stdout only. Warnings and errors still go to stderr
