#!/usr/bin/env bash
set -euo pipefail

# Order Samurai One-Command Installer
# Usage: curl -fsSL https://www.ordersamurai.ai/install.sh | bash
# Or from cloned repo: ./install.sh

if ! command -v python3 >/dev/null 2>&1 || \
   ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
  echo "❌ Order Samurai needs Python 3.11 or newer." >&2
  echo "   Install it from https://www.python.org/downloads/ (macOS: the 'macOS 64-bit universal2 installer')," >&2
  echo "   then open a NEW Terminal window and run this command again." >&2
  exit 1
fi

# Local mode only when this script is a real file (./install.sh in a clone). Under
# `curl | bash` there is no script file, and bash 3.2 resolves an empty BASH_SOURCE to the
# caller's CWD, which would run an unverified CWD/bin/samurai instead of the checked download.
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" 2>/dev/null && pwd || echo "" )"
fi
SAMURAI_BIN="${SCRIPT_DIR}/bin/samurai"

# After doctor passes: offer the full audit. The question goes to /dev/tty and nothing
# reads stdin -- under `curl | bash` stdin is this script. Asked only when a person is
# watching: stdout is a terminal and /dev/tty opens (the license-key prompt's rule), so
# CI, `>log` and SAMURAI_NO_PROMPT=1 skip silently. A CLI older than this installer (no
# `audit` subcommand) is not offered one.
offer_audit() {
  local samurai="$1" answer=""
  [ "${SAMURAI_NO_PROMPT:-}" != "1" ] && [ -t 1 ] || return 0
  { : </dev/tty; } 2>/dev/null || return 0
  python3 "${samurai}" audit --help </dev/null >/dev/null 2>&1 || return 0
  printf '%s' "Run a full audit now? Results appear in the Reports tab. [Y/n] " >/dev/tty
  read -r answer </dev/tty || answer="n"
  case "${answer}" in
    ""|[Yy]|[Yy][Ee][Ss])
      # Findings (exit 1) are the audit's result, not an install failure.
      python3 "${samurai}" audit </dev/null || true ;;
    *) echo "   Skipped. Run it any time: python3 \"${samurai}\" audit" ;;
  esac
}

# The package's own installer moves the sample dashboard data aside, adds the report
# dependencies and writes the first real report. Protection does not need any of it, so it
# runs after the guards are registered, and a failure here never stops the install. </dev/null: stdin may be this script. The license
# key stays with `samurai install`, which is the only step that needs it.
install_package() {
  local package="$1" live="$1/dashboard-ui/public/wid_payload.json" saved=""
  [ -f "${package}/bin/install.sh" ] || return 0
  # It moves the current payload aside before it rebuilds it. Keep the user's last one in
  # case the rebuild fails. Only a real payload has a "license" entry; the samples do not.
  if [ -f "${live}" ] && python3 -c 'import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    sys.exit(0 if "license" in json.load(f) else 1)' "${live}" 2>/dev/null; then
    saved="$(mktemp)" && cp "${live}" "${saved}" || saved=""
  fi
  env -u SAMURAI_LICENSE_KEY bash "${package}/bin/install.sh" </dev/null || \
    echo "  [!] Report dependencies were not installed; protection still works. Retry: bash \"${package}/bin/install.sh\""
  if [ -n "${saved}" ]; then
    # Through a temporary name, so a full disk cannot leave half a file in the live path.
    if [ -e "${live}" ] || { cp "${saved}" "${live}.tmp" && mv -f "${live}.tmp" "${live}"; }; then
      rm -f "${saved}"
    else
      rm -f "${live}.tmp"
      echo "  [!] Your earlier dashboard data could not be put back. It is saved at ${saved}"
    fi
  fi
}

if [ -n "${SCRIPT_DIR}" ] && [ -f "${SAMURAI_BIN}" ]; then
  echo "⚔️  Order Samurai Local Installer"
  echo "--------------------------------------------------------"
  chmod +x "${SAMURAI_BIN}"
  # install_package refreshes the dashboard once its packages are there.
  SAMURAI_DEFER_REFRESH=1 python3 "${SAMURAI_BIN}" install </dev/null
  install_package "${SCRIPT_DIR}"
  python3 "${SAMURAI_BIN}" doctor </dev/null
  offer_audit "${SAMURAI_BIN}"
  echo "--------------------------------------------------------"
  echo "✅ Order Samurai installed and verified successfully!"
  echo "   Feedback or problems: support@agentica-llc.biz"
else
  echo "⚔️  Order Samurai Web Installer"
  echo "--------------------------------------------------------"
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "${TMP_DIR}"' EXIT

  BASE_URL="${OS_CORE_BASE_URL:-https://raw.githubusercontent.com/Gemkai/order-samurai/main/dist}"
  ZIP_URL="${BASE_URL}/order-samurai-core.zip"
  SHA_URL="${BASE_URL}/order-samurai-core.zip.sha256"

  download_pair() {
    curl -fsSL "${ZIP_URL}$1" -o "${TMP_DIR}/order-samurai-core.zip"
    curl -fsSL "${SHA_URL}$1" -o "${TMP_DIR}/order-samurai-core.zip.sha256"
  }
  checksum_ok() {
    (cd "${TMP_DIR}" && shasum -a 256 -c order-samurai-core.zip.sha256 >/dev/null 2>&1)
  }

  echo "  [↓] Downloading order-samurai-core.zip..."
  download_pair ""

  echo "  [🔒] Verifying sha256 checksum..."
  # The CDN caches the zip and its .sha256 separately, so right after a release one can
  # be stale. Re-download both, bypassing the cache, before giving up. A zip that never
  # matches its published checksum is still refused.
  ATTEMPT=1
  while ! checksum_ok && [ "${ATTEMPT}" -lt 3 ]; do
    ATTEMPT=$((ATTEMPT + 1))
    echo "  [!] Checksum did not match; downloading again (attempt ${ATTEMPT} of 3)..."
    sleep "${OS_SHA_RETRY_DELAY:-3}"
    case "${BASE_URL}" in
      http://*|https://*) download_pair "?v=$(date +%s)-${ATTEMPT}" ;;
      *) download_pair "" ;;
    esac
  done
  if ! checksum_ok; then
    echo "" >&2
    echo "  [✗] CHECKSUM MISMATCH -- ABORTING INSTALL." >&2
    echo "  The downloaded archive does not match its published SHA-256." >&2
    echo "  This could mean a corrupted download or a tampered file." >&2
    echo "  Nothing has been extracted or executed." >&2
    exit 1
  fi
  echo "  [✓] Checksum verified"

# In-place upgrades must not mistake a retained old CLI for a complete download.
# Reject an absent/empty entrypoint before changing the active install or its backup.
python3 - "${TMP_DIR}/order-samurai-core.zip" <<'PYCHECK'
import sys
import zipfile

try:
    with zipfile.ZipFile(sys.argv[1]) as archive:
        entry = archive.getinfo("bin/samurai")
        if entry.is_dir() or entry.file_size == 0:
            raise ValueError("empty entrypoint")
except (OSError, ValueError, KeyError, zipfile.BadZipFile):
    sys.exit("Invalid core archive: missing or empty bin/samurai; nothing extracted or executed.")
PYCHECK

  TARGET_DIR="${HOME}/.samurai/core"
  mkdir -p "${TARGET_DIR}"
  echo "  [📦] Extracting to ${TARGET_DIR}..."
  # Runtime seeds never participate in the overwriting extraction. Publish a missing
  # seed atomically without replacing a file (or symlink) created by a running writer.
  # Policy data, such as kill_chain_taxonomy.json, still updates with the code.
  RUNTIME_STATE=(state/budget_ledger.json state/vibe_alignment.json state/calibration_coefficients.json)
  # The sample dashboard data never lands in the live path: it would replace the user's own.
  PAYLOAD="dashboard-ui/public/wid_payload.json"
  unzip -q -o "${TMP_DIR}/order-samurai-core.zip" -d "${TARGET_DIR}" -x "${RUNTIME_STATE[@]}" "${PAYLOAD}"
  python3 - "${TMP_DIR}/order-samurai-core.zip" "${TARGET_DIR}" "${RUNTIME_STATE[@]}" <<'PYSEED'
import os
from pathlib import Path
import sys
import tempfile
import zipfile

with zipfile.ZipFile(sys.argv[1]) as archive:
    for name in sys.argv[3:]:
        target = Path(sys.argv[2]) / name
        if os.path.lexists(target) or name not in archive.namelist():
            continue
        seed = archive.read(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".samurai-seed-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(seed)
            try:
                os.link(temporary, target)
            except FileExistsError:
                pass  # A runtime writer initialized it first; that value wins.
        finally:
            os.unlink(temporary)
PYSEED
  # v2.2.1 shipped sample reports in public/reports; unzip -o keeps them, and the Reports
  # tab would show them as this machine's history. Reports written here stay.
  REPORTS_DIR="${TARGET_DIR}/dashboard-ui/public/reports"
  for legacy in 2026-W28__antigravity.md 2026-W28__claude.md 2026-W28__codex.md \
                2026-W29__claude.md 2026-W29__codex.md current-state.md; do
    rm -f "${REPORTS_DIR}/${legacy}"
  done
  if [ -f "${REPORTS_DIR}/index.json" ] && ! grep -q '"kind"' "${REPORTS_DIR}/index.json"; then
    rm -f "${REPORTS_DIR}/index.json"
  fi

  chmod +x "${TARGET_DIR}/bin/samurai"
  # </dev/null: under curl | bash stdin is this script; the key prompt reads /dev/tty.
  # install_package refreshes the dashboard once its packages are there.
  SAMURAI_DEFER_REFRESH=1 python3 "${TARGET_DIR}/bin/samurai" install </dev/null
  install_package "${TARGET_DIR}"
  python3 "${TARGET_DIR}/bin/samurai" doctor </dev/null
  offer_audit "${TARGET_DIR}/bin/samurai"
  echo "--------------------------------------------------------"
  echo "✅ Order Samurai installed and verified successfully!"
  echo "   Feedback or problems: support@agentica-llc.biz"
fi
