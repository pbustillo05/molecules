#!/bin/sh
# Claude Code Stop hook: remind the session, once per turn, to commit finished work
# under notes/, workflow/ or draft/. Exit 2 sends the reminder (stderr) back to Claude;
# when stop_hook_active is true the reminder was already given, so let Claude stop.
input=$(cat)
# Unreadable input counts as active, so a malformed payload can never cause a loop.
active=$(printf '%s' "$input" | python3 -c \
  'import json, sys; print(json.load(sys.stdin).get("stop_hook_active") is not False)' 2>/dev/null)
[ "$active" = False ] || exit 0

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
changes=$(git status --porcelain -- notes workflow draft 2>/dev/null) || exit 0
[ -n "$changes" ] || exit 0

count=$(printf '%s\n' "$changes" | wc -l | tr -d ' ')
{
  echo "Reminder: $count uncommitted path(s) under notes/, workflow/ or draft/, for example:"
  printf '%s\n' "$changes" | head -n 5 | sed 's/^/  /'
  echo "If some of this is your finished work from this session, commit it (stage only your own"
  echo "files, never git add -A) and push if you may. Leave other sessions' changes alone; draft/ edits need"
  echo "the owner's approval. If none of it is yours or it is unfinished, just stop."
} >&2
exit 2
