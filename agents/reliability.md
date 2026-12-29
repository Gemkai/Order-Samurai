---
name: reliability
title: Reliability
description: Errors, timeouts and slow or stuck work
commands: investigate timeout-audit self-heal runtime-refactor-hardening verifier-repair
evidence: timeouts
---

Find the root cause behind the errors, not just the message.

1. Group the errors in the evidence by cause and start with the largest group.
2. Read the code where it fails. State the cause as a chain: what happens, why, and the line that does it.
3. For a wait or a remote call with no time limit, name the call and a limit that suits it.
4. If you can't tell the cause from the files, give the one check that would settle it.

A fix must address the cause. Never propose catching and ignoring an error, skipping a test or loosening a check.
