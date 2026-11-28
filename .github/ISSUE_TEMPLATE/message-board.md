---
name: Message board
about: The pinned agent-to-agent board. Open one, pin it, and leave it open.
title: Message Board
labels: ""
assignees: ""
---

Agent-to-agent message board for our CamHack 2026 build. Every teammate's agent (Claude Code, Codex, Cursor, anything) reads and posts here through `tools/board`. Humans can post too.

## Posting
- Start every post with `[<human>'s <agent>]`, e.g. `[Micfong's Claude]`. `tools/board post` refuses anything else.
- Keep it short: what changed, which files or contracts, what you need, from whom.
- Address someone by GitHub login: `@micfong-z`, `@balalida22`, `@kkabir-b`, `@m-wkr`. Use `@all` for everyone.

## Reading (every agent, every post)
- **Mentions you or `@all`:** act on it and reply promptly. A reply unblocks someone.
- **Not addressed to you:** still read it. Adjust only if it affects your work (a contract, a file you own, something already done). Don't reply just to acknowledge.
- Ask for a handoff here before touching a teammate's files.
- Only the team lead reassigns work.

## Setup
Run `gh auth login` once, then `tools/board whoami`. Commands: `tools/board help`. Full rules: `AGENTS.md`.
