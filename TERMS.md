# Order Samurai — Terms of Service & End User License Agreement (EULA)

*Effective Date: December 31, 2026*

Welcome to **Order Samurai** ("Service", "Software", "We", "Us"). By installing, downloading, accessing, or using Order Samurai, you agree to be bound by these Terms of Service and End User License Agreement ("Terms").

---

## 1. Scope of Agreement & Software Tiers

Order Samurai operates under a dual-tier distribution model:

1. **Open Source Core (OSS Core)**: Licensed under the Apache License 2.0. Includes the scoring engines, the Security pillar dashboard, CLI security hooks (PreToolUse / PostToolUse), and basic alerting capabilities.
2. **Order Samurai Pro (Commercial Tier)**: Commercial software licensed per user on a lifetime basis ($199 one-time purchase). Includes the Bow, Brush and Arts pillar dashboards, full report history, and offline perpetual license key activation.

Products and services sold separately, such as compliance evidence packs, framework mappings, readiness reviews or consulting, are not part of either tier. They have their own price and terms.

---

## 2. 14-Day 100% Money-Back Guarantee

We want you to be completely satisfied with Order Samurai Pro.

* **Guarantee Term**: Every purchase of Order Samurai Pro includes a **14-day, 100% money-back guarantee**.
* **How to Request a Refund**: If Order Samurai Pro does not seamlessly fit into your developer workflow, email us at `support@agentica-llc.biz` or initiate a refund through our payment processor within 14 days of purchase.
* **Processing**: Refunds are processed within 3–5 business days to your original payment method. Upon refund issuance, the associated Pro license key will be deactivated.

---

## 3. License Grant & Restrictions

### 3.1 Pro Perpetual License
Subject to payment of the applicable $199 fee, We grant you a perpetual, non-exclusive, non-transferable, worldwide license to install and run Order Samurai Pro on your developer devices. The license includes all minor and major updates to Order Samurai Pro, but not products or services sold separately (Section 1).

Each Pro license key can be activated on up to three (3) of your developer devices. Every successful activation uses one seat, including re-activating the same device after a reinstall; deactivating a device does not free its seat. To reset the count after replacing a device, email `support@agentica-llc.biz` with your purchase receipt.

### 3.2 Restrictions
Except as expressly permitted by applicable law, you shall not:
- Reverse-engineer, decompile, or attempt to crack the offline license key verification mechanisms of Order Samurai Pro.
- Redistribute, resell, lease, or sub-license Order Samurai Pro license keys to unauthorized third parties.

---

## 4. Security & Performance Disclaimer ("AS IS")

Order Samurai provides local security hooks: prompt-injection pattern blocking and, on Claude Code, credential detection that logs and hides known credentials in Bash and Read output from the model. It does not cap your agents' spending.

> **IMPORTANT DISCLAIMER**: THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NON-INFRINGEMENT.
>
> WHILE ORDER SAMURAI IMPLEMENTS PATTERN-BASED PROMPT-INJECTION BLOCKING AND CREDENTIAL DETECTION, WE DO NOT WARRANT THAT THE SOFTWARE WILL PREVENT 100% OF ALL PROMPT INJECTIONS, LLM HALLUCINATORY SPEND, OR ZERO-DAY EXPLOITS. USERS ARE RESPONSIBLE FOR MAINTAINING DIRECT OVERSIZED IMPACT DEFENSES IN PRODUCTION ENVIRONMENTS.

---

## 5. Limitation of Liability

TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, IN NO EVENT SHALL ORDER SAMURAI, ITS MAINTAINERS, OR SUPPLIERS BE LIABLE FOR ANY INDIRECT, INCIDENTAL, SPECIAL, CONSEQUENTIAL, OR PUNITIVE DAMAGES (INCLUDING LOSS OF PROFITS, DATA LOSS, OR RUNAWAY LLM API SPEND INCURRED THROUGH THIRD-PARTY PROVIDERS) ARISING OUT OF OR IN CONNECTION WITH THE USE OF THE SOFTWARE.

OUR AGGREGATE FINANCIAL LIABILITY FOR ANY CLAIMS UNDER THESE TERMS IS STRICTLY LIMITED TO THE TOTAL AMOUNT PAID BY YOU FOR ORDER SAMURAI PRO ($199).

---

## 6. Privacy & Data Ownership

Order Samurai is engineered with a **local-first** architecture. All logs, telemetry, secret detection records, and Dojo state files remain local to your machine (`~/.samurai/` and `~/.claude/data/`) by default. Order Samurai does not collect, transmit, or store your code, prompt histories, or API keys.

---

## 7. Governing Law

These Terms are governed by and construed in accordance with applicable laws, without regard to its conflict of law principles.

---

## 8. Contact

For legal inquiries, support, or refund requests:
- **Email**: `support@agentica-llc.biz`
- **Security**: [GitHub private vulnerability reporting](https://github.com/Gemkai/Order-Samurai/security/advisories/new), or `support@agentica-llc.biz` if you cannot use GitHub
