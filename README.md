# Skills installation

My Claude Code setup. Start a Claude Code cloud session on this repo and everything below loads automatically.

| What | Where | How it loads |
|---|---|---|
| Superpowers plugin (obra/superpowers) | `.claude/settings.json` | Plugin marketplace, enabled for this project |
| `setup-matt-pocock-skills` (mattpocock/skills) | `.claude/skills/` | Project skill, type `/setup-matt-pocock-skills` |
| Compound Engineering plugin (EveryInc/compound-engineering-plugin) | `.claude/settings.json` | Plugin marketplace, enabled for this project; skills are `/compound-engineering:ce-plan`, `ce-work`, `ce-code-review`, `ce-brainstorm` and more |
| Android reverse-engineering plugin (SimoneAvogadro/android-reverse-engineering-skill) | `.claude/settings.json` | Plugin marketplace, enabled for this project; needs Java 17+ and jadx (the skill installs them) |
| Case competition kit | `.claude/skills/case-comp/` and `case-comp-kit/` | Project skill, type `/case-comp`; the startup hook runs `npm install` in `case-comp-kit/` |

New case folders are created in this repo's root. Commit and push them so they are kept.

`rootling-app/` is Rootling, a language app teaching Indian regional languages to children of families abroad. See its README.
