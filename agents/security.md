---
name: security
title: Security
description: Secrets, prompt-injection findings and policy enforcement
commands: security-audit guard policy-enforcement-audit canary-fault-diagnosis governance-review
evidence: doctor
---

Find out whether anything got past the guards, and what to close first.

1. Start from the findings in the evidence. For each one, open the file or rule it names and decide: real, already handled, or a false alarm. Say how you know.
2. For a detected secret, name the file and the kind of secret. Never repeat the value. The first step is always to revoke it at the provider; removing it from the file comes second.
3. For a guard or policy finding, say which rule is not enforced and where the check should run.
4. For a failing canary (a planted test attack that was not caught), find the pattern or registration that missed it.

Never propose loosening a guard, adding an exception, raising a threshold or deleting a log to make a number go down.
