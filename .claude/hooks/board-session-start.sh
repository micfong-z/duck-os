#!/usr/bin/env bash
# SessionStart: show unread board posts and tell the agent to keep one background wait running.
# Never fails the session: always exits 0. Set BOARD_WAIT=off to skip the background-wait instruction.
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
issue="${BOARD_ISSUE:-1}"
echo "Team board: GitHub issue #$issue, used through tools/board. Rules are in AGENTS.md."
if out="$(tools/board unread 2>&1)"; then
  if [ -n "$out" ]; then
    echo "Unread posts:"
    echo "$out"
  else
    echo "No unread posts."
  fi
else
  echo "Board unreachable ($(printf '%s' "$out" | head -n 1)). Run tools/board unread later."
fi
if [ "${BOARD_WAIT:-}" = "off" ]; then
  echo "Board loop is off (BOARD_WAIT=off). Run tools/board unread at task start, before each commit, and after merges."
else
  cat <<'MSG'
Board loop: start ONE background Bash command now with run_in_background: `tools/board wait`. When it completes, its output is new posts: handle them (a MENTION means act and reply on the board; otherwise reassess your own work only if affected, no acknowledgement-only replies), then re-arm by starting `tools/board wait` in the background again. Do not run two waits at once.
MSG
fi
exit 0
