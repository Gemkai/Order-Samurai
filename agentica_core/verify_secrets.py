"""Sword pillar — the secret-scanner verifier. Harvested from Jarvis `ag_security_gate.py`
(Step 0 of its daemon) and made platform-agnostic: scans given roots, returns VerifierResult,
and can emit canonical security telemetry into the Data layer (the future unified dashboard's
security feed).

Default scope is bounded to the control plane (governance config + code + Data telemetry) so a
doctor run stays fast — it does NOT walk the Execution junctions (167k+ files) or the Knowledge
vault by default. Point it at other roots explicitly when needed.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .core_types import VerifierResult

_THIS = Path(__file__).resolve()

# A key block needs key material after its header, so prose that names the header is not a hit.
# With an END line in reach the whole block matches, so redaction never leaves the body behind.
_PRIVATE_KEY = (r"-----BEGIN (?:[A-Z0-9]{1,12} ){0,3}PRIVATE KEY-----"
                r"(?:[^-]|-(?!-)){0,200}?[A-Za-z0-9+/]{40}"  # allows Proc-Type/DEK-Info lines
                r"(?:[^-]{0,16384}-----END (?:[A-Z0-9]{1,12} ){0,3}PRIVATE KEY-----)?")

# (regex, name). generic_hardcoded_secret captures the value in group(2); the rest use group(0).
SECRET_PATTERNS: list[tuple[str, str]] = [
    (r"AIzaSy[A-Za-z0-9_-]{33}", "google_gemini_key"),
    (r"sk-or-v1-[A-Za-z0-9_-]{32,}", "openrouter_key"),
    (r"github_pat_[A-Za-z0-9_]{30,}", "github_pat"),
    (r"sk-ant-[A-Za-z0-9_-]{24,}", "anthropic_key"),
    (r"\bgh[pousr]_[A-Za-z0-9]{36,}", "github_token"),
    (r"\b(?:AKIA|ASIA)(?![0-9A-Z]{9}EXAMPLE)[0-9A-Z]{16}\b", "aws_access_key"),
    (r"""(?i)\baws_?secret_?access_?key\b['"]?\s{0,8}[:=]\s{0,8}['"]?[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+])""",
     "aws_secret_key"),
    (r"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}", "openai_key"),
    (r"\bsk-[A-Za-z0-9]{48}(?![A-Za-z0-9])", "openai_key"),
    (r"\b[sr]k_live_[A-Za-z0-9]{20,}", "stripe_live_key"),
    (r"\bxox[abeprs]-[A-Za-z0-9-]{20,}", "slack_token"),
    (_PRIVATE_KEY, "private_key"),
    (r"fc-[a-zA-Z0-9]{32,}", "firecrawl_key"),
    (r"sk_test_[a-zA-Z0-9]{20,}", "clerk_test_key"),
    (r"bb_live_[a-zA-Z0-9]{24,}", "browserbase_key"),
    (r"eyJ[a-zA-Z0-9._-]{30,}", "jwt_token"),
    (r"""(?i)(api[_-]?key|secret|token|password)['"]?\s*[:=]\s*['"]([A-Za-z0-9_\-\.]{32,})['"]""",
     "generic_hardcoded_secret"),
]

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".json", ".jsonl", ".md", ".txt",
    ".yaml", ".yml", ".env", ".sh", ".ps1", ".toml", ".cfg", ".ini",
}
EXCLUDE_DIRS = {
    ".git", "node_modules", "__pycache__", ".obsidian", ".mex",
    "brain", "artifacts", ".tmp", "backups", "file-history", ".pytest_cache",
    # gitignored personal-comms/idea PII archives (email/SMS bodies) — never in
    # git, but they contain token-shaped strings that aren't real leaked secrets.
    "comms", "ideabrowser",
}
_MAX_BYTES = 2_000_000
_PLACEHOLDER = re.compile(r"\$\{|\$\(|os\.environ|process\.env|<[^>]+>|your[_-]|example|xxxx|placeholder", re.I)


def _mask(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"


def _is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value))


def scan_text(text: str, source: str) -> list[dict]:
    findings: list[dict] = []
    for pattern, name in SECRET_PATTERNS:
        for m in re.finditer(pattern, text):
            value = m.group(2) if name == "generic_hardcoded_secret" else m.group(0)
            if _is_placeholder(value):
                continue
            findings.append({"pattern_name": name, "match_masked": _mask(value), "source": source})
    return findings


def scan_path(root: Path) -> list[dict]:
    findings: list[dict] = []
    if root.is_file():
        files = [root]
    else:
        files = [p for p in root.rglob("*")
                 if p.is_file()
                 and (p.suffix.lower() in TEXT_EXTENSIONS or p.name.startswith(".env"))
                 # Exclude directories inside the root, not names above it.
                 and not any(part in EXCLUDE_DIRS for part in p.relative_to(root).parts)
                 and p.name != _THIS.name]  # never scan this scanner (its own patterns would match)
    for path in files:
        try:
            if path.stat().st_size > _MAX_BYTES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        findings.extend(scan_text(text, str(path)))
    return findings


def _default_roots() -> list[Path]:
    governance = _THIS.parents[1]            # Governance
    agentica = governance.parent             # Agentica OS
    os_repo = governance / "Order Samurai"
    if not os_repo.is_dir():                 # an installed copy: those folders sit at the top
        os_repo = governance
    # Data is scoped to telemetry + reports — the surfaces OUR pipelines write,
    # where a leaked secret would be ours. Ingest categories (Data/<cat>/raw/)
    # hold scraped third-party content whose embedded token-shaped strings are
    # not leaked secrets: 10 JWT-pattern hits in Data/tech-news/raw kept
    # Secrets_Detected breached and burned 5 no-op /security-* fires
    # (SENSEI-7, 2026-07-26). This also matches the module docstring, which
    # always said "Data telemetry" — the implementation over-scanned.
    roots = [
        governance / "agentica_core",
        governance / "api" / "src",
        governance / "dashboard-ui" / "src",
        governance / "bin",
        governance / "tools",
        governance / "governance_review.py",
        governance / "refresh_dashboard.py",
        governance / "build_obsidian.py",
        os_repo / "bin",
        os_repo / "config",
        os_repo / "execution",
        os_repo / "evalsuite",
        os_repo / "scouts",
        agentica / "Data" / "telemetry",
        agentica / "Data" / "reports",
    ]
    return list(dict.fromkeys(roots))        # bin is named twice in an installed copy


def run_checks(roots: list[Path] | None = None) -> list[VerifierResult]:
    roots = roots if roots is not None else _default_roots()
    results: list[VerifierResult] = []
    all_findings: list[dict] = []
    roots = [root for root in roots if root.exists()]
    for root in roots:
        all_findings.extend(scan_path(root))

    if not all_findings:
        results.append({"status": "OK", "label": "secret-scan",
                        "detail": f"no hardcoded secrets found across {len(roots)} scanned root(s)"})
        return results

    # one FAIL per source file with findings
    by_source: dict[str, list[str]] = {}
    for f in all_findings:
        by_source.setdefault(f["source"], []).append(f"{f['pattern_name']}={f['match_masked']}")
    for source, hits in by_source.items():
        results.append({"status": "FAIL", "label": "secret-scan", "detail": f"{source}: {', '.join(hits)}"})
    return results


def write_log(findings: list[dict], exit_code: int, path: Path | None = None,
              timestamp: str | None = None) -> Path:
    """Append a canonical security event to the Data layer (feeds the unified dashboard)."""
    target = path or (_THIS.parents[2] / "Data" / "telemetry" / "security_gate_log.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
        "findings": findings,
        "finding_count": len(findings),
        "exit_code": exit_code,
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event) + "\n")
    return target


def main() -> int:
    from .verifiers import summarize

    results = run_checks()
    for r in results:
        print(f"[{r['status']}] {r['label']}: {r['detail']}")
    counts, exit_code = summarize(results)
    print(f"Summary: OK={counts['OK']} WARN={counts['WARN']} FAIL={counts['FAIL']}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
