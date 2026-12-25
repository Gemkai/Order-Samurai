#!/usr/bin/env bash
# lib_pro_gate.sh — shared Order Samurai Pro entitlement gate for shell entrypoints.
#
# For shell entrypoints of Pro features (none ship today). This gate reads the SAME
# ~/.samurai/license.json that `samurai activate` writes (agentica_core/licensing.py)
# and fails CLOSED to Free: any absence/parse-error/non-active status blocks the run.
# Source this and call `require_pro "<feature name>"` at the top of a Pro entrypoint.
#
# Maintainer/CI use: run `bin/make_dev_license.sh` to write a simulated Pro
# license.json (clearly marked "simulated") instead of bypassing this gate.

_samurai_home() { printf '%s' "${SAMURAI_HOME:-$HOME/.samurai}"; }

# is_pro: exit 0 when a valid, active, non-refunded Pro entitlement exists; else 1.
# Delegates to agentica_core.licensing.is_pro() so the refund-window re-check applies to
# shell gates too. agentica_core is a child of the repo root in the public export (checked
# first, so a package planted in a shared parent directory cannot shadow it) and a sibling
# of "Order Samurai/" in the monorepo. If it cannot be imported, the stored-file check
# below is used (still fail-closed).
_LIB_PRO_GATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
is_pro() {
  local lic; lic="$(_samurai_home)/license.json"
  [ -f "$lic" ] || return 1
  python3 -I - "$lic" "$_LIB_PRO_GATE_DIR/.." "$_LIB_PRO_GATE_DIR/../.." <<'PY' 2>/dev/null
import json, os, sys
for d in sys.argv[2:]:
    if os.path.isdir(os.path.join(d, "agentica_core")):
        sys.path.insert(0, os.path.abspath(d))
        break
try:
    from agentica_core import licensing
except Exception:
    licensing = None
if licensing is not None:
    sys.exit(0 if licensing.is_pro() else 1)
try:
    e = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(1)
ok = (e.get("tier") == "pro" and e.get("valid") is True
      and e.get("status") == "active" and not e.get("refunded", False))
sys.exit(0 if ok else 1)
PY
}

# require_pro "<feature>": run the feature or print an upgrade notice and exit 2.
require_pro() {
  local feature="${1:-This feature}"
  if is_pro; then
    return 0
  fi
  cat >&2 <<EOF
⚔️  $feature is an Order Samurai Pro feature.
    Free tier includes the full Security pillar, the guards and samurai audit.
    Unlock Pro:  samurai activate <license-key>
    Buy a key:   https://jemakaib1.gumroad.com/l/sqwomh  (14-day money-back guarantee)
EOF
  exit 2
}
