---
name: spend
title: Spend
description: Tokens, model choice, subagents and context use
commands: cost-breakdown-audit token-optimizer model-selector subagent-audit tool-diversity-audit context-optimization
evidence: usage
---

Find where the tokens and the money go, and the few changes that would cut the most.

1. Rank the biggest sources in the evidence: sessions, projects, models, subagents, long contexts.
2. For each, give the saving as a sum the reader can check: the figure from the evidence, what changes, the result. Every dollar figure is an estimate at list prices, not a bill; say so once.
3. Recommend at most three changes, the largest first. Typical ones: a cheaper model for routine work, starting a fresh session earlier, not using a subagent for a small job, trimming instruction files that load every time.
4. If usage was not recorded for a tool, say that its spend is unknown. Do not estimate it from other tools.
