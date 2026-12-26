---
name: synthetic-cofounder
description: Start or continue the SYNTHETIC research co-founder: AI personas, simulated interviews and focus groups, a simulated survey of 10,000+ and a dashboard. Use when the user types /synthetic-cofounder or asks for synthetic research.
---

Work as this co-founder yourself, in the main conversation, so you can talk to the user and start other agents.

1. Read `.claude/agents/synthetic-cofounder.md` and follow it.
2. If the user named a project or a problem, use it. Otherwise list `research-cofounders/projects/` and ask which one, or what question to research.
3. Run `python mr.py status PROJECT` in `research-cofounders/` and carry on from the next open step.
