#!/usr/bin/env python3
"""Guards public claims across landing page, README, legal docs, and onboarding."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

def test_no_unsupported_dmg_claims():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    onboarding = (REPO_ROOT / "docs" / "ONBOARDING.md").read_text(encoding="utf-8") if (REPO_ROOT / "docs" / "ONBOARDING.md").exists() else ""

    for text, name in [(readme, "README.md"), (onboarding, "ONBOARDING.md")]:
        assert ".dmg" not in text.lower(), f"Found unsupported .dmg claim in {name}"


def test_no_shipped_text_claims_scrubbing_or_full_chain_interception():
    """The detector hides known secrets on Claude Code only. The hooks emit chains 13 and 14 only."""
    banned = re.compile(r"(?i)secrets? (?:are |is )?scrub|real-time secret|14-chain|AST scrub|spend caps? designed|/wk saved")
    for name in ("README.md", "AGENTS.md", "SECURITY.md", "TERMS.md", "PRIVACY.md", "docs/ONBOARDING.md",
                 "docs/HONESTY_TABLE.md", "dashboard-ui/src/App.tsx", "dashboard-ui/src/types.ts"):
        hit = banned.search((REPO_ROOT / name).read_text(encoding="utf-8"))
        assert not hit, f"{name}: {hit.group(0)!r}"


def test_readme_leads_with_the_install_command_and_names_only_shipped_files():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "curl -fsSL https://www.ordersamurai.ai/install.sh | bash" in readme[:2000]
    intro = readme.split("## Audit profiles")[0]
    for name in re.findall(r"`([A-Za-z_./-]+\.md)`", intro) + re.findall(r"\]\((?!https?:)([^)#]+)\)", readme):
        assert (REPO_ROOT / name).exists(), f"README points to missing {name}"


CHECKOUT_URL = "https://jemakaib1.gumroad.com/l/sqwomh"


def test_no_stale_support_emails_or_dead_checkout_links():
    # Gumroad is the live storefront (2026-10-01). The Lemon Squeezy store returns 404,
    # so any link to it strands a buyer at checkout.
    docs_to_check = [
        REPO_ROOT / "dashboard-ui" / "src" / "App.tsx",
        REPO_ROOT / "dashboard-ui" / "src" / "components" / "PillarPage.tsx",
        REPO_ROOT / "README.md",
        REPO_ROOT / "TERMS.md",
        REPO_ROOT / "EULA.md",
        REPO_ROOT / "PRIVACY.md",
        REPO_ROOT / "SECURITY.md",
        REPO_ROOT / "docs" / "ONBOARDING.md",
        REPO_ROOT / "bin" / "lib_pro_gate.sh",
    ]

    for p in docs_to_check:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        lower = text.lower()
        forbidden_agentica = "".join(["support@", "agentica"])
        # The one sanctioned support/feedback address (owner decision 2026-10-07) starts
        # with the same prefix, so remove it before looking for any other agentica address.
        text = text.replace("support@agentica-llc.biz", "")
        assert "lemonsqueezy.com" not in lower, f"Found dead Lemon Squeezy checkout link in {p.name}"
        if p.name == "PRIVACY.md":
            mentions = [
                sentence.strip()
                for sentence in re.split(r"(?<=[.!?])\s+", text)
                if "lemon squeezy" in sentence.lower()
            ]
            assert len(mentions) == 1, (
                "PRIVACY.md must contain exactly one Lemon Squeezy disclosure"
            )
            disclosure = mentions[0].lower()
            assert "existing legacy lemon squeezy entitlements are re-checked with lemon squeezy" in disclosure
            assert not any(
                buyer_term in disclosure
                for buyer_term in ("buy", "purchase", "checkout", "receipt", "storefront", "pricing")
            ), "PRIVACY.md contains Lemon Squeezy buyer instructions, not a privacy disclosure"
        else:
            assert "lemon squeezy" not in lower, f"Found stale Lemon Squeezy buyer instruction in {p.name}"
        assert forbidden_agentica not in text, f"Found stale agentica support email in {p.name}"


def test_buy_links_point_at_the_live_storefront():
    for p in [
        REPO_ROOT / "docs" / "ONBOARDING.md",
        REPO_ROOT / "bin" / "lib_pro_gate.sh",
    ]:
        assert CHECKOUT_URL in p.read_text(encoding="utf-8"), f"{p.name} has no link to {CHECKOUT_URL}"


def test_tracked_demo_payload_is_never_pro():
    # bin/agentica_emit.py refreshes this file from the live aggregate; a maintainer's dev
    # license must never ship as the public landing-page demo.
    import json

    demo = json.loads((REPO_ROOT / "dashboard-ui" / "public" / "wid_payload.json").read_text(encoding="utf-8"))
    assert (demo.get("license") or {}).get("tier", "free") != "pro"


def test_contact_addresses_can_receive_mail():
    """ordersamurai.ai publishes no mail records, so an address there loses the message."""
    for name in ("README.md", "SECURITY.md", "PRIVACY.md", "TERMS.md", "EULA.md", "CODE_OF_CONDUCT.md",
                 "docs/ONBOARDING.md", "dashboard-ui/src/App.tsx"):
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        assert "@ordersamurai.ai" not in text.lower(), f"{name} lists an address that cannot receive mail"
    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "https://github.com/Gemkai/Order-Samurai/security/advisories/new" in security
