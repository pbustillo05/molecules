# Molecules: the moduli of pasting diagrams

This repository holds a monograph on the shapes of composition in higher category theory, together with the tools used to write it.

**Author:** Pablo Bustillo Vazquez (Northwestern University).

## For mathematicians

*The Moduli of Pasting Diagrams for $(\infty,n)$-Categories* (Volume 1) is in [draft/](draft/), with entry point [draft/main.tex](draft/main.tex). Compiled PDFs of the monograph and the standalone literature audits are attached to the [GitHub Releases](https://github.com/pbustillo05/molecules/releases).

It studies computads, free $(\infty,n)$-categories and the shapes of their cells, called *molecules*. Its main results are:

- molecules form an $\infty$-category $\mathrm{Mol}_n$, and adding occurrences of subdiagrams enlarges it to $\mathrm{Mol}_n^+$;
- both are equivalent to $\infty$-categories of *pasting diagrams*, which are piecewise-linear stratifications of $\mathbb{R}^n$;
- consequences for $(\infty,n)$-categories as presheaves on pasting diagrams, for Segalification, univalent completion and the Gray tensor product.

The introduction states the theorems precisely.

### Authorship and verification

The text of the monograph was written by AI models, except for the sections "AI methodology" and "Future Work and Collaboration", which the author wrote or edited by hand. The proofs were checked by AI models from several companies; they have not been checked line by line by a human reader or peer reviewed. The section "AI methodology" of the book describes what was done and by whom. The commits that it counts are those of the private repository in which the book was written; this one starts from a single commit.

Corrections, counterexamples and questions are very welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

### The literature

Where we had the TeX source of a paper, the results that the book cites are quoted in `references/<KEY>/cited.tex`, without their proofs, with the version and the lines they come from. Other works are cited by page or tag. The papers themselves are not included; see the [reference guide](references/README.md). We owe a great deal to these papers. While reading, we noted some errors; they are described in the [audits](references/AUDITS.md).

The research notes behind the book, which the section "AI methodology" mentions, are not included yet. We plan to add them topic by topic.

## For people interested in the tooling

The repository is also a worked setup for doing long mathematical projects with AI agents. You can reuse it on your own LaTeX.

| Part | What it does |
| --- | --- |
| **SemanTeX** (`scripts/`, `preamble/semantex.sty`) | Gives every definition, statement and proof a label and a description, records what each uses, and lets you or an agent query the graph. |
| [AGENTS.md](AGENTS.md) | Operating rules shared by coding agents. `CLAUDE.md` links to it. |
| [STYLE.md](STYLE.md), [STYLE-examples.md](STYLE-examples.md) | Writing rules for mathematics, each with a bad and a good example. |
| `.agents/skills/`, `.claude/` | Skills for refereeing, source checking and paper indexing; commands and hooks. |
| `workflow/` | The [SemanTeX manual](workflow/SEMANTEX.md), [build guide](workflow/BUILDING.md), and templates for goals, ballots and prompts. |
| [docs/typography.md](docs/typography.md) | Manuscript typography, custom arrow commands and environment roles. |
| [tools/vscode-semantex](tools/vscode-semantex/README.md) | Hover, go to definition and dependency trees in VS Code. |

### Try it in a minute

You need Python 3.9 or later. No Python packages are required. From the repository root:

```sh
stx() { python3 scripts/semantex --root examples/quickstart "$@"; }
stx get lem:involution-bijective --latex   # statement and proof
stx rdeps def:involution                   # what depends on the definition
stx search inverse --mode lexical
stx check
```

The example is [examples/quickstart/notes/involution.tex](examples/quickstart/notes/involution.tex). Run `make install-semantex` once if you want `semantex` on your `PATH`.

Building PDFs needs a TeX Live installation with pdfTeX and `latexmk`. Run `make pdf SOURCE=draft/main.tex` to build only the monograph (bare `make pdf` compiles the monograph and every standalone chapter; see the [build guide](workflow/BUILDING.md)). Search by meaning is optional and needs `llama-server` from llama.cpp and a model download; see the [manual](workflow/SEMANTEX.md#local-semantic-retrieval).

The tools have been used mainly on macOS.

## Licence

The code is under the [MIT licence](LICENSE): `scripts/`, `tests/`, `tools/`, `preamble/`, the hooks and the build configuration. Everything else, the manuscript included, is under [CC BY 4.0](LICENSE-CC-BY-4.0). Statements quoted from other papers, in `references/*/cited.tex`, belong to their authors and are under neither licence. To cite the book, see [CITATION.cff](CITATION.cff).
