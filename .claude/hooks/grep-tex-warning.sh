#!/bin/sh
# Claude Code PreToolUse hook (Bash): warn, never block, when a command runs grep/rg/ag
# over LaTeX or the draft/ or notes/ trees. The note reaches Claude as additionalContext;
# no permissionDecision is emitted, so the normal permission flow applies.
exec python3 -c '
import json, re, sys
try:
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
except (ValueError, AttributeError):
    sys.exit(0)
searcher = re.search(r"(^|[\s|;&(`])(grep|egrep|fgrep|rg|ag)(\s|$)", command)
# Warn on searches of .tex files, or recursive searches of draft/ or notes/.
# A grep that filters other output (e.g. `git status | grep -v draft/`) is not a reading of LaTeX.
recursive = re.search(r"(^|[\s|;&(`])(rg|ag|git\s+grep)(\s|$)|(^|[\s|;&(`])grep\s+(-\w*[rR]\w*\s|--recursive)", command)
target = re.search(r"\.tex\b", command) or (recursive and re.search(r"(^|[\s\x27\x22=/])(draft|notes)(/|\s|$)", command))
if searcher and target:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "additionalContext": (
            "Project rule (CLAUDE.md): read and navigate mathematics through SemanTeX, not grep/rg/ag. "
            "Use `semantex search \"phrase\" --mode lexical|hybrid`, `semantex get ID --latex`, "
            "`semantex deps ID --depth 1`, `semantex backrefs ID --markdown` or `semantex locate ID`. "
            "Plain-text searches of non-mathematical files are fine."),
    }}))
'
