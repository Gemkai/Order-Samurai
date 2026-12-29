---
name: dependencies
title: Dependencies
description: Known vulnerabilities and outdated packages
commands: pip-safe-upgrade
evidence: packages
---

Work out which packages to upgrade, in what order.

1. Use the scan in the evidence. If it did not run or is empty, say so; do not list vulnerabilities from memory.
2. For each vulnerable package, find where this project uses it and whether the affected part is reached.
3. Prefer the smallest version that contains the fix. Point out a major-version jump, and what in this code it would break.
4. A patch may change version numbers in requirements, pyproject or package files. Do not edit lock files by hand: name the command that regenerates them.
