# Goals

One file per long task: a `/goal`, a long agent run, a round with a chat model, an audit. Any tool can pick it up from here. Start from [../templates/goal.md](../templates/goal.md).

- The agent that starts a goal creates `<yyyy-mm-dd>-<slug>.md` from a one-line prompt and keeps it current as it works.
- **"Status"** means: bring the file up to date and report from it.
- **"Find a stopping point"** means: finish the current unit, stop subagents, update the file, commit and push.
- **A handoff** to another tool is "continue `workflow/goals/<file>`".
- **When `done when:` holds**, mark the goal done and move a one-line summary to `workflow/HISTORY.md` (create it if needed). Keep the file.
- `workflow/CURRENT.md` lists the open goals (create it if needed).
