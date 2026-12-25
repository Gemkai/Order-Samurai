#!/usr/bin/env bash
# ronin-daemon.sh — 24/7 autonomous daemon for the Order Samurai Meditation.
# No time or cycle cap. Runs until MEDITATION_STOP, daily budget exceeded, or
# MAX_CONSECUTIVE_FAILS consecutive failures.
#
# Usage:
#   state/MEDITATION_STOP file    — place in state/ to halt gracefully
#   bin/ronin promote       — approve backlog proposals so daemon can continue
#
# Env var defaults (override via meditation.env or shell export):
#   DAILY_BUDGET_USD=5.00   MAX_CONSECUTIVE_FAILS=5   CYCLE_TIMEOUT=1200
#   MAX_TURNS=30            COOLDOWN=15
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Fail closed: without the gate library this Pro feature does not run.
. "${SCRIPT_DIR}/lib_pro_gate.sh" 2>/dev/null || { echo "Ronin Daemon: license gate missing (bin/lib_pro_gate.sh)" >&2; exit 2; }
require_pro "Ronin Daemon"

# End a process group: TERM first, KILL what is left after 10 s. $1 is the group leader's PID.
stop_group() {
  local _
  kill -TERM -- "-$1" 2>/dev/null || return 0
  for _ in {1..20}; do
    kill -0 -- "-$1" 2>/dev/null || return 0
    sleep 0.5
  done
  kill -KILL -- "-$1" 2>/dev/null || true
}

# Run a cycle's agent for at most $1 seconds and return its exit code, or 124 when the time
# limit ended it. The agent gets its own process group (set -m), so stopping it also stops
# whatever it started. macOS has no `timeout` command, so a watchdog stands in for it there;
# $2 is the scratch file it leaves when it ended the agent.
AGENT_PID=""
STOPPING=0
run_agent() {
  local secs="$1" expired="$2" watchdog="" rc
  shift 2
  rm -f "$expired"
  set -m
  if command -v timeout >/dev/null 2>&1; then
    timeout -k 10 "$secs" "$@" </dev/null &
    AGENT_PID=$!
  else
    "$@" </dev/null &
    AGENT_PID=$!
    ( sleep "$secs"; : > "$expired"; stop_group "$AGENT_PID" ) </dev/null >/dev/null 2>&1 &
    watchdog=$!
  fi
  set +m
  # A stop that arrived before AGENT_PID was set.
  [ "$STOPPING" = 0 ] || stop_group "$AGENT_PID"
  # `wait` also returns when a signal arrives, so wait again until the agent is really gone.
  while :; do
    rc=0
    wait "$AGENT_PID" || rc=$?
    kill -0 "$AGENT_PID" 2>/dev/null || break
  done
  AGENT_PID=""
  [ -n "$watchdog" ] || return "$rc"
  if [ -e "$expired" ]; then
    wait "$watchdog" 2>/dev/null
    rm -f "$expired"
    return 124
  fi
  kill -TERM -- "-$watchdog" 2>/dev/null
  wait "$watchdog" 2>/dev/null
  return "$rc"
}

# `ronin disarm`, Ctrl-C or a closed terminal during a cycle. The main loop then records the
# cost and exits. Outside a cycle these signals end the daemon at once.
on_stop() {
  STOPPING=1
  [ -z "$AGENT_PID" ] || stop_group "$AGENT_PID"
}

# ---------------------------------------------------------------------------
# Config & defaults
# ---------------------------------------------------------------------------
REPO_DIR="${REPO_DIR:-$(pwd)}"
DAILY_BUDGET_USD="${DAILY_BUDGET_USD:-5.00}"
MAX_CONSECUTIVE_FAILS="${MAX_CONSECUTIVE_FAILS:-5}"
CYCLE_TIMEOUT="${CYCLE_TIMEOUT:-1200}"
MAX_TURNS="${MAX_TURNS:-80}"      # 4 parallel ronins × ~15 turns each + Sensei overhead
COOLDOWN="${COOLDOWN:-15}"
CYCLE_COST_USD="${CYCLE_COST_USD:-0.08}"   # counted when a cycle fails without reporting a cost
ENABLED_RONINS="${ENABLED_RONINS:-bow,sword,brush,arts}"
# NB: must stay in sync with meditation.env and meditation_overnight.sh — the old fallback's
# `&& python agentica_core/aggregate.py` half never resolved from this cwd.
VALIDATE_CMD="${VALIDATE_CMD:-python execution/doctor.py}"
MEDITATION_DRYRUN="${MEDITATION_DRYRUN:-0}"

cd "$REPO_DIR"

# Load meditation.env if present (set -a exports every assignment; set +a restores)
[ -f meditation.env ] && set -a && . ./meditation.env && set +a

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROMPT_FILE="prompts/meditation_cycle.md"
LOGBOOK="artifacts/ronin_logs.md"
STATE_DIR="state"
BUDGET_LEDGER="${STATE_DIR}/budget_ledger.json"
WARN_BASELINE="${STATE_DIR}/daemon_warn_baseline.txt"
MEDITATION_STATE="${STATE_DIR}/MEDITATION_STATE.json"
DATE="$(date +%F)"

mkdir -p "${STATE_DIR}" "${STATE_DIR}/logs" artifacts

# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------
log() { printf '%s | %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOGBOOK"; }

# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
command -v claude >/dev/null 2>&1 || { echo "claude not found in PATH"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found in PATH"; exit 1; }
[ -f "$PROMPT_FILE" ] || { echo "missing $PROMPT_FILE"; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "not a git repo"; exit 1; }
# The ledger is tracked and changes every cycle, so it does not count as a dirty tree.
OTHER_FILES=(. ":(exclude)${BUDGET_LEDGER}")
if ! git diff --quiet -- "${OTHER_FILES[@]}" || ! git diff --cached --quiet -- "${OTHER_FILES[@]}"; then
    echo "Working tree is dirty. Commit your changes, or stash them without today's spend:"
    echo "  git stash push -- . ':(exclude)${BUDGET_LEDGER}'"
    exit 1
fi
[ -f "$MEDITATION_STATE" ] || cp "${STATE_DIR}/MEDITATION_STATE.seed.json" "$MEDITATION_STATE" 2>/dev/null || true

# ---------------------------------------------------------------------------
# Budget ledger helpers
# ---------------------------------------------------------------------------

# Initialise ledger for today if missing or stale
init_budget_ledger() {
    local today; today="$(date +%F)"
    # If file exists and today's entry is already there, do nothing
    if [ -f "$BUDGET_LEDGER" ]; then
        local stored_date
        stored_date="$(python3 -c "
import json, sys
try:
    d = json.load(open('${BUDGET_LEDGER}'))
    print(d.get('date',''))
except Exception:
    print('unreadable')
" 2>/dev/null || echo unreadable)"
        [ "$stored_date" = "$today" ] && return 0
        # A reset here could hand out a second budget for the same day.
        if [ "$stored_date" = unreadable ]; then
            log "FATAL: ${BUDGET_LEDGER} is damaged, so today's spend is unknown. Delete it to start again from \$0."
            exit 1
        fi
    fi
    # Create/reset for today
    python3 - <<PYEOF
import json
ledger = {"date": "${today}", "spent_usd": 0.0, "daily_limit_usd": ${DAILY_BUDGET_USD}, "cycles": 0}
with open("${BUDGET_LEDGER}", "w") as f:
    json.dump(ledger, f, indent=2)
PYEOF
    log "Budget ledger reset for ${today} (limit: \$${DAILY_BUDGET_USD})"
}

# Returns 0 if under budget, 1 if at/over
check_budget() {
    python3 - <<PYEOF
import json, sys
try:
    d = json.load(open("${BUDGET_LEDGER}"))
    spent = float(d.get("spent_usd", 0))
    limit = float(d.get("daily_limit_usd", ${DAILY_BUDGET_USD}))
    sys.exit(0 if spent < limit else 1)
except Exception as e:
    # Fail CLOSED: an unreadable ledger must stop spending, not silently
    # disable the daily cap (the whole point of the ledger).
    print(f"check_budget: ledger unreadable ({e}) — treating as over budget", file=sys.stderr)
    sys.exit(1)
PYEOF
}

# Dollars left today: the most one cycle may spend
budget_left() {
    python3 - "$BUDGET_LEDGER" "$DAILY_BUDGET_USD" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
print(f"{float(d.get('daily_limit_usd', sys.argv[2])) - float(d.get('spent_usd', 0)):.4f}")
PYEOF
}

# Add one cycle to the ledger; fails if it cannot. $1 is the cycle's stream-json log, where
# the last total_cost_usd is its cost. $2 is what to count when the log has no usable figure.
# $3 = killed: only the very last line counts, because an earlier figure misses later work.
record_cycle_cost() {
    python3 - "$BUDGET_LEDGER" "$1" "$2" "${3:-}" <<'PYEOF'
import json, math, os, sys
ledger, cycle_log, fallback, killed = sys.argv[1:]
cost = float(fallback)
try:
    with open(cycle_log, "rb") as f:
        lines = [line for line in f.read().split(b"\n") if line.strip()]
except OSError:
    lines = []
if killed:
    lines = lines[-1:]
for line in reversed(lines):
    try:
        found = json.loads(line)["total_cost_usd"]
        if type(found) in (int, float) and math.isfinite(found) and found >= 0:
            cost = found
            break
    except (ValueError, LookupError, TypeError, OverflowError):
        continue
try:
    with open(ledger) as f:
        d = json.load(f)
    d["spent_usd"] = round(float(d.get("spent_usd", 0)) + cost, 4)
    d["cycles"] = int(d.get("cycles", 0)) + 1
    if not os.access(ledger, os.W_OK):
        raise PermissionError(f"{ledger} is read-only")
    # Rename into place, so a kill during the write cannot leave a damaged ledger.
    with open(ledger + ".tmp", "w") as f:
        json.dump(d, f, indent=2)
    os.replace(ledger + ".tmp", ledger)
except Exception as e:
    sys.exit(f"budget ledger update failed: {e}")
PYEOF
}

budget_spent() {
    python3 -c "
import json
try:
    d = json.load(open('${BUDGET_LEDGER}'))
    print(round(float(d.get('spent_usd',0)),4))
except Exception:
    print('?')
" 2>/dev/null || echo '?'
}

# Undo a cycle's edits but keep the ledger: it is tracked, so a plain checkout would also
# undo today's spend.
discard_cycle() { git checkout -- "${OTHER_FILES[@]}" 2>/dev/null || true; }

# ---------------------------------------------------------------------------
# WARN baseline helpers
# ---------------------------------------------------------------------------

# Read current WARN count from doctor.py output. Prints an integer, or the
# sentinel ERR when the validator did not actually run (crash/timeout/no
# Summary line). ERR must NEVER be treated as a passing count — a dead
# validator previously printed 0 (or -1, which no count can exceed), silently
# disabling the WARN ratchet forever. The Summary-line check distinguishes
# "doctor ran and found FAILs" (trust its WARN count, nonzero rc is fine)
# from "doctor never produced a verdict".
count_warns() {
    python3 -c "
import subprocess, re, sys
try:
    r = subprocess.run('${VALIDATE_CMD}', shell=True,
                       capture_output=True, text=True, timeout=120)
    out = r.stdout or ''
    if 'Summary:' not in out:
        print('ERR')
    else:
        print(len(re.findall(r'\\bWARN\\b', out)))
except Exception:
    print('ERR')
" 2>/dev/null || echo ERR
}

# True when \$1 is a non-negative integer (i.e. a real WARN count, not ERR/garbage)
is_count() { case "$1" in ''|*[!0-9]*) return 1 ;; *) return 0 ;; esac; }

# Read the saved WARN baseline (returns integer, 0 if missing)
read_warn_baseline() {
    if [ -f "$WARN_BASELINE" ]; then
        cat "$WARN_BASELINE" 2>/dev/null || echo 0
    else
        echo 0
    fi
}

# Write a new WARN baseline
write_warn_baseline() {
    printf '%s\n' "$1" > "$WARN_BASELINE"
}

# ---------------------------------------------------------------------------
# Backlog gate helpers
# ---------------------------------------------------------------------------

# Returns 0 if at least one approved item exists, 1 otherwise
has_approved_backlog() {
    python3 - <<PYEOF
import json, sys
try:
    with open("${MEDITATION_STATE}") as f:
        state = json.load(f)
    items = state.get("backlog", [])
    approved = [i for i in items if str(i.get("status","")).lower() == "approved"]
    sys.exit(0 if approved else 1)
except Exception:
    # If we can't read state, don't block the daemon
    sys.exit(0)
PYEOF
}

# ---------------------------------------------------------------------------
# Tool allowlist (matches meditation_overnight.sh)
# ---------------------------------------------------------------------------
ALLOWED='Read,Edit,Write,Grep,Glob,Task,Bash(git add:*),Bash(git commit:*),Bash(git status:*),Bash(git diff:*),Bash(git checkout -- :*),Bash(git worktree:*),Bash(./bin/ronin-local:*),Bash(python:*),Bash(python3:*),Bash(pytest:*),Bash(node:*),Bash(jq:*)'

export MEDITATION_ENABLED_RONINS="$ENABLED_RONINS" MEDITATION_VALIDATE_CMD="$VALIDATE_CMD"

# ---------------------------------------------------------------------------
# Daemon startup
# ---------------------------------------------------------------------------
log "RONIN DAEMON start: daily_budget=\$${DAILY_BUDGET_USD} max_fails=${MAX_CONSECUTIVE_FAILS} timeout=${CYCLE_TIMEOUT}s"

init_budget_ledger

# Capture pre-run WARN baseline (before first cycle). Fail closed: a daemon
# whose quality gate can't run must not fire unattended code-modifying cycles.
PRE_WARNS="$(count_warns)"
if ! is_count "$PRE_WARNS"; then
    log "FATAL: validator (${VALIDATE_CMD}) did not produce a verdict — refusing to start with a dead WARN ratchet"
    exit 1
fi
write_warn_baseline "$PRE_WARNS"
log "Initial WARN baseline: ${PRE_WARNS}"

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
cycle=0
consecutive_fails=0

while :; do

    # ── 1. Stop-file gate ────────────────────────────────────────────────────
    # "${STATE_DIR}/", not bare/cwd-relative: cwd is $REPO_DIR here, so the bare
    # form resolved to a repo-root path that has never existed — the daemon would
    # never have halted on the real flag. state/ is where STEP A writes it.
    if [ -f "${STATE_DIR}/MEDITATION_STOP" ]; then
        log "MEDITATION_STOP present — halting daemon."
        break
    fi

    # ── 2. Daily budget gate (reset ledger if day rolled over) ───────────────
    init_budget_ledger   # no-op unless date changed
    if ! check_budget; then
        SPENT="$(budget_spent)"
        log "Daily budget \$${DAILY_BUDGET_USD} reached (spent \$${SPENT}) — halting until tomorrow."
        break
    fi

    # ── 3. Consecutive failure gate ──────────────────────────────────────────
    if [ "$consecutive_fails" -ge "$MAX_CONSECUTIVE_FAILS" ]; then
        log "MAX_CONSECUTIVE_FAILS (${MAX_CONSECUTIVE_FAILS}) reached — halting."
        break
    fi

    # ── 4. Backlog gate ──────────────────────────────────────────────────────
    if ! has_approved_backlog; then
        log "Backlog empty — running replenish_backlog.py ..."
        set +e
        python3 bin/replenish_backlog.py >> "$LOGBOOK" 2>&1
        set -e
        log "Backlog empty, proposals written, awaiting human: bin/ronin promote"
        break
    fi

    # ── 5. Capture WARN count BEFORE cycle ───────────────────────────────────
    PREV_WARNS="$(read_warn_baseline)"

    # ── 6. Run cycle ─────────────────────────────────────────────────────────
    cycle=$((cycle+1))
    log "── cycle ${cycle} ── (spent \$$(budget_spent) / \$${DAILY_BUDGET_USD}, fails=${consecutive_fails}/${MAX_CONSECUTIVE_FAILS})"

    CYCLE_LOG="${STATE_DIR}/logs/cycle_${DATE}_$(printf '%03d' "$cycle")"

    BUDGET_LEFT="$(budget_left)"
    trap on_stop TERM INT HUP
    set +e
    run_agent "$CYCLE_TIMEOUT" "${CYCLE_LOG}.expired" claude -p "$(cat "$PROMPT_FILE")" \
        --allowedTools "$ALLOWED" \
        --permission-mode acceptEdits \
        --max-turns "$MAX_TURNS" \
        --max-budget-usd "$BUDGET_LEFT" \
        --output-format stream-json --verbose \
        > "${CYCLE_LOG}.json" 2> "${CYCLE_LOG}.err"
    rc=$?
    set -e
    # Before the checks below, because a discarded cycle still cost money. A killed cycle
    # reports no cost, so count all it was allowed to spend.
    UNREPORTED_COST="$CYCLE_COST_USD"; KILLED=""
    case "${STOPPING}:${rc}" in 1:*|*:124|*:137|*:143) UNREPORTED_COST="$BUDGET_LEFT"; KILLED=killed ;; esac
    if ! record_cycle_cost "${CYCLE_LOG}.json" "$UNREPORTED_COST" "$KILLED"; then
        log "FATAL: could not record this cycle's cost, so the daily budget cannot be enforced. Halting."
        exit 1
    fi

    trap - TERM INT HUP
    if [ "$STOPPING" = 1 ]; then
        log "Stopped during cycle ${cycle}. Its cost is recorded; any edits it made are still in the working tree."
        break
    fi

    # Extract result summary from last JSON line
    CYCLE_RESULT="$(tail -n1 "${CYCLE_LOG}.json" 2>/dev/null \
        | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('result','(no result)'))" \
        2>/dev/null || echo '(parse error)')"

    # ── 7. WARN ratchet ──────────────────────────────────────────────────────
    POST_WARNS="$(count_warns)"

    # Validator dead/garbled after a code-modifying cycle → the cycle may have
    # broken it. Discard the cycle like a ratchet trip; never write a
    # non-numeric baseline.
    if ! is_count "$POST_WARNS" || ! is_count "$PREV_WARNS"; then
        log "VALIDATOR DEAD after cycle (post='${POST_WARNS}' prev='${PREV_WARNS}') — discarding cycle (git checkout -- .)"
        discard_cycle
        consecutive_fails=$((consecutive_fails+1))
        printf '%s | cycle %d | VALIDATOR_DEAD post=%s prev=%s rc=%d\n' \
            "$(date '+%F %T')" "$cycle" "$POST_WARNS" "$PREV_WARNS" "$rc" >> "$LOGBOOK"
        sleep "$COOLDOWN"
        continue
    fi

    if [ "$POST_WARNS" -gt "$PREV_WARNS" ] 2>/dev/null; then
        log "WARN ratchet triggered: ${PREV_WARNS} -> ${POST_WARNS} WARNs — discarding cycle (git checkout -- .)"
        discard_cycle
        consecutive_fails=$((consecutive_fails+1))
        printf '%s | cycle %d | WARN_RATCHET warns=%d->%d rc=%d\n' \
            "$(date '+%F %T')" "$cycle" "$PREV_WARNS" "$POST_WARNS" "$rc" >> "$LOGBOOK"
        sleep "$COOLDOWN"
        continue
    fi

    # WARN baseline stays at prev value (or improves)
    write_warn_baseline "$POST_WARNS"

    # ── 8. Result classification ─────────────────────────────────────────────
    case $rc in
        0)
            log "cycle ${cycle} ok — ${CYCLE_RESULT}"
            printf '%s | cycle %d | OK rc=0 result=%s\n' \
                "$(date '+%F %T')" "$cycle" "$CYCLE_RESULT" >> "$LOGBOOK"
            consecutive_fails=0
            ;;
        124)
            log "cycle ${cycle} TIMED OUT after ${CYCLE_TIMEOUT}s"
            printf '%s | cycle %d | TIMEOUT rc=124\n' \
                "$(date '+%F %T')" "$cycle" >> "$LOGBOOK"
            consecutive_fails=$((consecutive_fails+1))
            ;;
        *)
            log "cycle ${cycle} FAILED rc=${rc} — backing off 30s"
            printf '%s | cycle %d | FAIL rc=%d result=%s\n' \
                "$(date '+%F %T')" "$cycle" "$rc" "$CYCLE_RESULT" >> "$LOGBOOK"
            consecutive_fails=$((consecutive_fails+1))
            sleep 30
            ;;
    esac

    # ── 9. Dry-run early exit ────────────────────────────────────────────────
    if [ "$MEDITATION_DRYRUN" = "1" ]; then
        log "DRYRUN — one cycle done, stopping."
        break
    fi

    sleep "$COOLDOWN"
done

log "RONIN DAEMON end: ${cycle} cycles run, \$$(budget_spent) spent. consecutive_fails=${consecutive_fails}"
