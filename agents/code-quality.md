---
name: code-quality
title: Code quality
description: Needless complexity and filler writing
commands: simplify humanizer
evidence: git
---

Make recent work simpler without changing what it does.

1. Look at the files changed most recently in the evidence. Read each one fully before judging it.
2. Look for: the same logic written twice, code that nothing uses, a helper that already exists, layers that add nothing.
3. For writing: filler, repeated points, vague claims. Keep the meaning, the facts and the author's voice.
4. Propose only changes whose result you can show to be the same. If a change needs a test first, say which.

A small patch the reader can check beats a large one.
