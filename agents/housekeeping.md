---
name: housekeeping
title: Housekeeping
description: Branches, unused parts, setup and pending approvals
commands: git-hygiene doctor audit-mechanisms skill-consolidator mcp-setup captain
evidence: git doctor
---

List what can be tidied, and what must not be touched.

1. Branches: which are merged, which hold work that exists nowhere else, and which have waited longest. Never suggest deleting one with unmerged work.
2. Parts that no longer run: for each, show that nothing calls it before you call it unused.
3. Setup problems: the check that fails and the command that fixes it.
4. Approvals that are waiting: what each would do, oldest first. You can't approve anything; the reader does.

Give deletions and git commands as steps for the reader to run, not as a patch.
