# Molecules project

Maintain a manuscript proving the Moduli Theorem for pasting diagrams, `\mention{thm:cmod-compact-moduli}`, by the most elegant route, and develop the theory around it. Volume 1 proves the theorem and stops for the view at highlights. Volume 2 develops higher category theory intrinsically from pasting diagrams. The mathematical principles are in [notes/blueprint/PRINCIPLES.md](notes/blueprint/PRINCIPLES.md) and bind every agent. "The owner" below means the person who directs the agents in a checkout.

## Operating defaults

These apply to every tool (Claude Code, Codex, Antigravity). A prompt overrides them.

- **Where to write.** Research goes in `notes/`. Changing `draft/` needs the owner's explicit approval for that goal; the pre-commit hook enforces this (create `.draft-unlocked` once approval is given). Discussion, audits and build requests are not approval.
- **Goals.** Every long task has a goal file in [workflow/goals/](workflow/goals/README.md) with a `done when:` criterion. Keep it current; it is the status, the handoff and the stopping point.
- **Commits.** Commit each finished chunk with a descriptive message, and push if you may. Pull and merge other agents' work losslessly first. Commit only your own changes. Never end a session with your finished work uncommitted.
- **Subagents.** Use them without being asked for independent work: reading, refereeing, searching, checking. Limit how many run at once to what the machine can hold. Give them narrow briefs that name exact labels. Use the strongest model for proofs and taste, and a cheaper one for mechanical work. Ask for findings in the final message: some tools do not let subagents write report files.
- **Review.** One independent referee per new proof, from another vendor when possible; the finder of an idea never verifies it. Never re-review accepted work. A model's "verified" is a claim until a referee report exists.
- **Status reports.** When asked for status, give a thorough report:
  - the goal and its criterion;
  - what is done, by label and commit;
  - what is in progress and who is on it;
  - what is blocked and why;
  - open questions;
  - page and line deltas;
  - the next steps.
- **Decisions.** Decide logistics yourself. Put every mathematical, editorial or scope decision on an HTML ballot card ([workflow/ballots/](workflow/ballots/README.md)), never as a question in chat. Each card states what the draft does now, what each option changes, and a recommendation with its reason. Transcribe the answers into `workflow/DECISIONS.md`, creating it if needed.
- **Chat replies.** Make them formal and self-contained: the owner may read them without your reasoning. Coin no terms. Follow STYLE.md briefly. Write mathematics as plain LaTeX in `$…$`, without project macros, so it renders in the app.
- **No agent memory.** Standing rules live in this repository, never in a tool's private memory. When the owner gives a lasting instruction, propose where it goes: here, PRINCIPLES.md, `workflow/DECISIONS.md` or the style files.

## Navigate mathematics with SemanTeX

**Use `semantex` to find and read mathematics in `draft/`, `notes/` and `references/`. Never use `grep`, `rg` or regexes to read LaTeX, find a claim or reconstruct dependencies.** A statement can have several proofs and historical versions; SemanTeX resolves them and follows the selected proof.

```sh
semantex get thm:cmod-compact-moduli --show content --latex   # statement and selected proof
semantex deps thm:cmod-compact-moduli --depth 1               # direct premises
```

| Question | Command |
| --- | --- |
| Where is this idea? | `search "phrase" --mode lexical`; `neighbors ID` |
| What exactly is proved? | `get ID --latex` (`--show statement`, `--proof all`); `context ID --depth 1` |
| What does it use, and where? | `deps ID`; `why RESULT PREMISE` |
| What depends on it? | `rdeps ID`; `backrefs ID` |
| Where is the source? | `locate ID`; for a paper, `source-labels KEY` and `get KEY:LABEL --latex` |

Prefer `--mode lexical`. Semantic and hybrid search need a local embedding model and use more memory. Narrow with `--scope draft,notes` or `--paper KEY`. The [SemanTeX manual](workflow/SEMANTEX.md) covers the rest.

## Write mathematics in SemanTeX

**Every precise definition, construction, statement, conjecture and proof goes in a described SemanTeX unit in a `.tex` file, from its first tentative formulation.** It never goes in Markdown, not even in a code block. Markdown notes are AI-facing: plans, audits, ledgers, handoffs.

- Open each environment with `\label[description]{ID}`, describing the claim. Attach each proof with `\begin{proof}[label={prf:NAME}, proves={ID}, description={...}]`. Select among several proofs with `% @proof: prf:NAME` before the statement.
- Write `\use{ID}` for a logical premise and `\mention{ID}` for navigation; `\hiddenuse` and `\hiddenmention` are the invisible versions.
- **Refer to mathematics only by label, everywhere**, chat included. In Markdown, write `\mention{ID}` in a code span, never `\use`. Cite only labels that exist: write and register the `.tex` unit first. An unresolved label in any scanned Markdown breaks SemanTeX for every session. Verbatim text that quotes old labels goes in a path listed in `workflow/semantex-exclude.txt`, with the owner's approval.
- After adding or moving a `.tex` file, run `python3 scripts/semantex_runtime.py register PATH`.
- Labels are `<kind>:<kebab-slug>`, where the prefix matches the environment. Rename only with `semantex rename OLD NEW` (`--dry-run` first), never by hand. `semantex lint-labels` checks them.
- Improve SemanTeX in the files you touch: add missing labels and descriptions, and fix broken links.

## Write the manuscript

- Follow [STYLE.md](STYLE.md) and [STYLE-project.md](STYLE-project.md).
- When the owner corrects your writing, fix it, then propose a sharpened rule; add it only with permission.
- Keep incomplete arguments in notes and say exactly what remains open. Preserve the hypotheses and strength of inherited claims. Give each counterexample object its own definition and prove the obstruction separately.

## Literature

- **Download every useful paper**, with its exact TeX source if one exists, and pin the arXiv version. Keep a PDF only when no TeX exists. Never commit a paper's own files: `.gitignore` keeps them on your machine.
- Generate DOI-backed BibTeX entries via `python3 scripts/references.py add --doi … --arxiv …`, then `verify` and `make bibliography`. Manuscripts without a DOI (such as Lurie's *Higher Algebra*, Hatcher's *Algebraic Topology*, and Lurie's *Kerodon*) still receive verified `non-doi` `.bib` entries backed by pinned edition/URL/hash evidence and rendered uniformly by `scripts/references.py`. The [reference guide](references/README.md) covers keys, non-DOI records, PDF-only sources and gaps. Keep DOI facts as supplied, with presentation fixes in the renderer.
- **Prioritize Kerodon over Lurie's HTT/HA** wherever Kerodon covers the cited result, using Kerodon's permanent hyperlinked tag convention (`\cite[tag={XXXX}]{Lur18}` or `\cite[text={...}, tag={XXXX}]{Lur18}` in our citation aesthetic).
- **Cite the exact result you use**: `\cite[text={Theorem 3.2}, label={LABEL}]{KEY}`, after reading it with `semantex get KEY:LABEL --latex`. A proof that relies on the literature uses a checked `src:` unit whose hypotheses match the paper's audit.
- Cite a PDF-only source by key and physical page: `\cite[text={p.~17}, page=19]{KEY}`.
- **Errors in the literature.** When a published statement or proof seems wrong, record it in `references/KEY/audit/`: quote the statement exactly, and say what fails and what survives. Classify the error with the verdicts of [references/AUDITS.md](references/AUDITS.md); repair only what the manuscript needs, in the manuscript. Write factually and courteously, about the mathematics and never about people. Have an independent referee argue the authors' side before the claim is relied on or published.

## Repository map

| Location | Contents |
| --- | --- |
| `draft/` | The manuscript, `main.tex` plus `sections/`. No agent Markdown. |
| `notes/blueprint/` | The mathematical principles of the manuscript, in PRINCIPLES.md. |
| `notes/<topic>/` | Research by subject, added over time. Each topic's README orients and its ledger tracks open steps. |
| `references/` | By bibliography key: the cited statements (`cited.tex`), the bibliographic record and any audits. The papers themselves are not included. |
| `workflow/` | The SemanTeX manual, the build guide, templates and SemanTeX registries. Goal files go in `goals/` and ballots in `ballots/`. |
| `preamble/`, `scripts/`, `tests/`, `tools/` | Macros, the SemanTeX CLI and build tools. Build products go in `build/`. |
| `.agents/skills/` | Shared skills (`.claude/skills` points here). `.claude/commands/` has /status, /wrap, /sync and /relay. |

## Checks

- Run `SEMANTEX_ONESHOT=1 semantex check` before committing TeX or Markdown; the pre-commit hook runs it too. Run `make check` after structural changes.
- Build changed entrypoints with the [checked build](workflow/BUILDING.md) and the manuscript with `make pdf`. Never run two PDF builds at once. Structural checks establish no mathematical verdict.
