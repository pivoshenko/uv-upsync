#!/usr/bin/env bash
# Drive the working-tree uv-upsync against a disposable fixture project and a local index
#
#   verify.sh launch                       -> prints `export VERIFY_RUN_ID=...`
#   verify.sh doctor
#   verify.sh reset                        restore the fixture to its baseline
#   verify.sh drive <label> [--] <args>    run uv-upsync in the fixture, capture evidence
#   verify.sh cleanup
#
# Every subcommand but launch needs VERIFY_RUN_ID in the environment

set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(git -C "$SKILL_DIR" rev-parse --show-toplevel)"
BIN="$REPO/.venv/bin/uv-upsync"
PY="$REPO/.venv/bin/python"
RUNS_ROOT="${TMPDIR:-/tmp}"
RUNS_ROOT="${RUNS_ROOT%/}/verify-uv-upsync"
EVIDENCE_ROOT="$REPO/.tmp/verify-uv-upsync/evidence"

die() { printf 'verify: %s\n' "$*" >&2; exit 2; }

# Only the files a stray uv-upsync run would rewrite, so editing src/ between drives is fine
repo_hash() { cat "$REPO/pyproject.toml" "$REPO/uv.lock" | shasum -a 256 | cut -d' ' -f1; }

require_run() {
  [[ -n "${VERIFY_RUN_ID:-}" ]] || die "VERIFY_RUN_ID is not set, run launch first"
  STATE="$RUNS_ROOT/$VERIFY_RUN_ID"
  FIXTURE="$STATE/fixture"
  EVIDENCE="$EVIDENCE_ROOT/$VERIFY_RUN_ID"
  [[ -d "$STATE" ]] || die "no state for run $VERIFY_RUN_ID at $STATE"
}

# Isolates uv from the user's cache and index env vars. UV_NO_CONFIG is not an option:
# it also drops the fixture's own [tool.uv] section, sending uv lock to PyPI
uv_env() {
  export UV_CACHE_DIR="$STATE/uv-cache" NO_COLOR=1
  unset VIRTUAL_ENV UV_INDEX UV_INDEX_URL UV_DEFAULT_INDEX UV_EXTRA_INDEX_URL UV_OFFLINE
}

server_alive() {
  local pid
  pid="$(cat "$STATE/pid" 2>/dev/null)" || return 1
  ps -p "$pid" -o command= 2>/dev/null | grep -q "fixture_index.py $STATE"
}

write_baseline() {
  local port
  port="$(cat "$STATE/port")"
  cat >"$FIXTURE/pyproject.toml" <<EOF
[project]
name = "upsync-fixture"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
  # this comment and the odd spacing below must survive an upgrade
  "alpha >= 1.0.0 ; python_version >= '3.8'",
  "pinned==1.0.0",
  "widget>=1.0.0",
  "gadget>=1.0.0",
]

[project.optional-dependencies]
extra = ["bravo>=1.0.0,<1.5"]

[dependency-groups]
dev = ["tooling~=0.1.0"]

[[tool.uv.index]]
name = "fixture"
url = "http://127.0.0.1:$port/simple"
default = true
EOF
  rm -f "$FIXTURE/uv.lock"
  (cd "$FIXTURE" && uv lock --quiet) || die "baseline uv lock failed in $FIXTURE"
  grep -q 'registry = "http://127.0.0.1:' "$FIXTURE/uv.lock" || die "baseline lock did not resolve from the fixture index"
}

cmd_launch() {
  [[ -x "$BIN" ]] || (cd "$REPO" && uv sync --all-groups --frozen --quiet)
  [[ -x "$BIN" ]] || die "uv-upsync is not installed in $REPO/.venv"

  VERIFY_RUN_ID="$(date +%Y%m%d-%H%M%S)-$$"
  STATE="$RUNS_ROOT/$VERIFY_RUN_ID"
  FIXTURE="$STATE/fixture"
  EVIDENCE="$EVIDENCE_ROOT/$VERIFY_RUN_ID"
  mkdir -p "$FIXTURE" "$EVIDENCE"
  repo_hash >"$STATE/repo-files.sha256"
  cp "$STATE/repo-files.sha256" "$EVIDENCE/repo-files.before.sha256"

  nohup "$PY" -I "$SKILL_DIR/scripts/fixture_index.py" "$STATE" >"$STATE/index.log" 2>&1 &
  echo $! >"$STATE/pid"
  for _ in $(seq 100); do
    [[ -s "$STATE/port" ]] && curl -fsS "http://127.0.0.1:$(cat "$STATE/port")/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  [[ -s "$STATE/port" ]] || die "fixture index did not start, see $STATE/index.log"

  uv_env
  # A failed launch must not strand the index process
  trap 'kill "$(cat "$STATE/pid")" 2>/dev/null; printf "verify: launch failed, state kept at %s, remove it with VERIFY_RUN_ID=%s %s cleanup\n" "$STATE" "$VERIFY_RUN_ID" "$0" >&2' EXIT
  write_baseline
  trap - EXIT
  cp "$FIXTURE/pyproject.toml" "$EVIDENCE/pyproject.baseline.toml"
  printf 'ready: index http://127.0.0.1:%s/simple, fixture %s\n' "$(cat "$STATE/port")" "$FIXTURE" >&2
  printf 'export VERIFY_RUN_ID=%s\n' "$VERIFY_RUN_ID"
}

cmd_doctor() {
  require_run
  local ok=1 port module
  check() { if eval "$2"; then printf 'ok    %s\n' "$1"; else printf 'FAIL  %s\n' "$1"; ok=0; fi; }

  module="$("$PY" -I -c 'import uv_upsync; print(uv_upsync.__file__)' 2>/dev/null || true)"
  check "binary $BIN" '[[ -x "$BIN" ]]'
  check "uv_upsync imports from the working tree ($module)" '[[ "$module" == "$REPO/src/uv_upsync/"* ]]'
  check "binary runs ($("$BIN" --version 2>&1 | head -1))" '"$BIN" --version >/dev/null 2>&1'
  printf 'info  %s\n' "$(uv --version)"
  check "fixture index process is ours (pid $(cat "$STATE/pid" 2>/dev/null))" server_alive
  port="$(cat "$STATE/port" 2>/dev/null || echo none)"
  check "index answers on 127.0.0.1:$port" 'curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1'
  check "index serves alpha 2.0.0" \
    'curl -fsS -H "Accept: application/vnd.pypi.simple.v1+json" "http://127.0.0.1:$port/simple/alpha/" 2>/dev/null | grep -q "\"2.0.0\""'
  check "fixture pyproject points at this index" 'grep -q "127.0.0.1:$port/simple" "$FIXTURE/pyproject.toml"'
  check "fixture has a uv.lock" '[[ -f "$FIXTURE/uv.lock" ]]'
  check "repo pyproject.toml and uv.lock unchanged since launch" '[[ "$(repo_hash)" == "$(cat "$STATE/repo-files.sha256")" ]]'
  printf 'info  fixture %s\ninfo  evidence %s\n' "$FIXTURE" "$EVIDENCE"
  [[ $ok == 1 ]] || exit 1
}

cmd_reset() {
  require_run
  server_alive || die "fixture index is down, run doctor"
  uv_env
  write_baseline
  printf 'reset: %s restored to baseline and re-locked\n' "$FIXTURE" >&2
}

lock_digest() { if [[ -f "$1" ]]; then shasum -a 256 "$1" | cut -d' ' -f1; else echo absent; fi; }

cmd_drive() {
  require_run
  [[ $# -ge 1 ]] || die "usage: drive <label> [--] <uv-upsync args>"
  local label="$1"; shift
  [[ "${1:-}" == "--" ]] && shift
  server_alive || die "fixture index is down, run doctor"

  local seq out code log_start
  seq="$(find "$EVIDENCE" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')"
  out="$EVIDENCE/$(printf '%02d' "$((seq + 1))")-$label"
  mkdir -p "$out"

  printf '%q ' uv-upsync "$@" >"$out/argv.txt"; echo >>"$out/argv.txt"
  cp "$FIXTURE/pyproject.toml" "$out/pyproject.before.toml"
  lock_digest "$FIXTURE/uv.lock" >"$out/uv.lock.before.sha256"
  log_start="$(wc -l <"$STATE/index.log" | tr -d ' ')"

  uv_env
  set +e
  (cd "$FIXTURE" && "$BIN" "$@") >"$out/stdout.txt" 2>"$out/stderr.txt"
  code=$?
  set -e

  echo "$code" >"$out/exit_code"
  cp "$FIXTURE/pyproject.toml" "$out/pyproject.after.toml"
  diff -u "$out/pyproject.before.toml" "$out/pyproject.after.toml" >"$out/pyproject.diff" || true
  lock_digest "$FIXTURE/uv.lock" >"$out/uv.lock.after.sha256"
  [[ -f "$FIXTURE/uv.lock" ]] && cp "$FIXTURE/uv.lock" "$out/uv.lock.after"
  tail -n +"$((log_start + 1))" "$STATE/index.log" >"$out/index-requests.log"

  printf '== %s  exit=%s\n' "$out" "$code"
  printf -- '-- stdout\n'; cat "$out/stdout.txt"
  printf -- '-- stderr\n'; cat "$out/stderr.txt"
  printf -- '-- pyproject.diff\n'; cat "$out/pyproject.diff"
  printf -- '-- uv.lock %s -> %s, index requests: %s\n' \
    "$(cat "$out/uv.lock.before.sha256" | cut -c1-12)" "$(cat "$out/uv.lock.after.sha256" | cut -c1-12)" \
    "$(wc -l <"$out/index-requests.log" | tr -d ' ')"
}

cmd_cleanup() {
  require_run
  local pid
  if server_alive; then
    pid="$(cat "$STATE/pid")"
    kill "$pid"
    for _ in $(seq 50); do ps -p "$pid" >/dev/null 2>&1 || break; sleep 0.1; done
  fi
  mkdir -p "$EVIDENCE"
  repo_hash >"$EVIDENCE/repo-files.after.sha256"
  if ! cmp -s "$STATE/repo-files.sha256" "$EVIDENCE/repo-files.after.sha256"; then
    printf 'verify: WARNING the repo pyproject.toml or uv.lock changed during this run, inspect git diff\n' >&2
  fi
  rm -rf "$STATE"
  printf 'cleaned: %s\nevidence kept: %s\n' "$STATE" "$EVIDENCE"
}

case "${1:-}" in
  launch) shift; cmd_launch "$@" ;;
  doctor) shift; cmd_doctor "$@" ;;
  reset) shift; cmd_reset "$@" ;;
  drive) shift; cmd_drive "$@" ;;
  cleanup) shift; cmd_cleanup "$@" ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
