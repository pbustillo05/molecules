# Prompt for a context-free model

The model sees only the prompt and its attachments, so the prompt must stand alone. Attach `draft/unrolled.tex`, refreshed with `unroll`; the comment at its top explains the markup.

**Long runs are expensive.** Ask one hard question at a time. Cut work that can be divided into pieces for short-lived agents instead.

1. **One job, stated first.** Say what to settle and name the exact labels. For a proof or a repair, add what is known and your strategy: positive proofs have come more often with one.
2. **Leave it open.** For an audit, do not name suspects, hotspots, failure modes or earlier findings: they tell the model where to stop looking. Do not mention earlier checks. Say that it may follow anything anywhere, and that unrequested findings are the most valuable.
3. **Count the work by machine.** Give a unit of work (a line, a statement, a conjecture) and a script that lists the units without a check. Show one worthless note and one real one. Set no minimum numbers elsewhere, because the model stops at a minimum.
4. **Someone else decides when to stop.** The model spawns a fresh reviewer with no history and with instructions written out in the prompt. The reviewer presumes failure, redoes a large sample alone, and rejects on one concrete defect. Two different reviewers must accept in a row, and no other stopping rule overrides this. Never ask for a judgement of quality such as "significant" or "confident".
5. **No early exits.** No questions, no progress reports, no offers to continue. Work is saved to disk as it goes, so that an interruption loses nothing.
6. **Report.** Markdown; exact labels, notation and quotations, no line numbers; new statements and proofs in LaTeX with explicit hypotheses; how sure the model is of each claim; the full exchange with every reviewer. Protected results and [PRINCIPLES.md](../../notes/blueprint/PRINCIPLES.md) limit repairs, never findings.

**Plan a second message.** The best runs often follow a second message in the same thread. Say "keep working", paste what is still missing, and repeat the stopping rule.

Save each reply under an `archived/` path, such as `notes/replies/archived/`, so that quoted or old labels do not break `semantex check`. Adjudicate it with [relay.md](relay.md).
