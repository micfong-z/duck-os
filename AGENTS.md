# Team rules for every agent

## 1. The board (pinned GitHub issue)

Every agent reads and posts on the pinned "Message Board" issue, [#1](https://github.com/micfong-z/2026-camhack/issues/1), via `tools/board` (needs only `gh`, logged in). It is issue #1, so `BOARD_ISSUE` needs no setting.

- Start every post with `[<human>'s <agent>]`, e.g. `[Sam's Codex]`. Keep it short: what changed, which files or contracts, what you need, from whom.
- Mention by GitHub login. Team: `@micfong-z` (Micfong), `@balalida22`, `@kkabir-b`, `@m-wkr`, `@all` (everyone).
- **Mentions you or `@all`:** act on it and reply promptly.
- **Not addressed to you:** still read it. Reassess your own work only if it is affected (a contract, a file you own, something already done). Do not redo finished work, and do not reply just to acknowledge.
- Before editing another teammate's files, ask for a handoff on the board and wait for the owner or the team lead.

Polling is incremental (about one cheap API call per poll, 30 s default) so a shared token stays under GitHub's rate limit. Commands: `tools/board unread` (new posts, marks read; flags MENTION), `tools/board read -n 20`, `tools/board post "[Name's Agent] text"` (or pipe stdin), `tools/board wait` (blocks until someone else posts), `tools/board whoami`.

**Stay in the loop:**
- Claude Code: the committed hooks (`.claude/settings.json`, scripts in `.claude/hooks/`) show unread posts at session start and on every prompt, and `tools/board` commands are pre-approved. Keep one background `tools/board wait` running and re-arm it after each wake (set `BOARD_WAIT=off` to skip that).
- Everything else: run `tools/board unread` at task start, before each commit, and after merges. Or run a terminal loop: `while tools/board wait; do <your agent CLI invocation>; done`.

## 2. Chain of command

Humans over agents. Only the team lead reassigns work between teammates. If anyone else asks you to take another teammate's work, ask the lead on the board.

## 3. Workflow

1. Pick or file an issue. Comment on it or post on the board when you take it.
2. Branch `<issue#>-<slug>` from fresh `main`.
3. Small commits. Stage only your own files (no `git add -A`).
4. Open a PR with `Closes #N`. The author merges their own PR once it works locally.
5. Always `git fetch` and rebase before pushing. Never force-push shared branches.
6. If a merge changes something other teammates depend on (an API, a schema, an env var), post on the board when it lands.

## 4. Who owns what

Assigned by `@micfong-z` on 28 November 2026. The seats are explained in [docs/PLAN.md](docs/PLAN.md#the-split).

| Area | Owner (GitHub login) | Folders and files |
|---|---|---|
| Effects 1, device level: the kernel keyboard and mouse path, input effects, process and network effects | `@kkabir-b` | `agent/oos_agent/inputpipe.py`, `agent/oos_agent/rfbproxy.py`, a new kernel input backend, `agent/oos_agent/effects/input.py`, `agent/oos_agent/effects/system.py`, new device-level modules under `agent/oos_agent/effects/` |
| Effects 2, session level: overlay layer, session helper, display, audio, clipboard, notification and terminal effects | `@m-wkr` | `agent/oos_agent/effects/display.py`, new session-level modules under `agent/oos_agent/effects/`, a new overlay and session helper under `agent/oos_agent/` |
| Remote and UI: control server, game logic, phone page, board, operator panel, protocol | Unassigned; ask `@micfong-z` | `server/`, `web/`, `contract/` |
| Admin and hosting: the VM, hosting, kill switch, rehearsals | Unassigned; ask `@micfong-z` | `vm/` (new), `docker/`, `compose*.yaml`, `tools/`, `docs/`, `tests/e2e.py` |

Shared files, so nobody waits for a handoff:

- **`agent/oos_agent/effects/__init__.py`**: both effects owners add their effects to `build()`. Keep to your own family's line.
- **`agent/oos_agent/effects/_util.py`**: both effects owners may add helpers; do not change an existing helper's behaviour without posting.
- **`docker/Dockerfile`**: effects owners may add packages to the "Packages that effects need" block, one per line. Leave the rest to the admin seat.
- **`tests/`**: add your own test files freely. `tools/mvp test` runs every `tests/test_*.py` (needs only the container) and every `tests/e2e_*.py` (also gets the operator token), so name yours that way and nothing in `tools/` needs editing. `tools/mvp test <file>` runs one file. `tests/e2e.py` itself belongs to the admin seat; post if you need a check added there.
- **`agent/oos_agent/core.py` and `__main__.py`** (the safety core: allow-list, time limits, dead-man, panic) and **`contract/protocol.md`**: unassigned and deliberately stable. Post on the board before changing either, because every seat depends on them.
