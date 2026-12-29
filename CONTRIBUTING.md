# Contributing

There are three main ways to help: look for errors in Volume 1, formalize it in Lean, or develop the theory further. Corrections, questions and ideas of any size are welcome too.

To report something, open an issue. To talk about research or formalization, write to the author, Pablo Bustillo Vazquez, at [pbustillo@u.northwestern.edu](mailto:pbustillo@u.northwestern.edu).

## Find a counterexample to Volume 1

This is the most useful thing you can do, since no person has checked the proofs line by line. Try to break any statement, from the main theorems to the smallest lemma. In your issue, please include:

- the label of the statement or proof (for example `thm:cmod-compact-moduli`) or its number and page;
- the counterexample, or the step that fails;
- if you can, what would repair it.

A doubt is worth reporting even if you are not sure.

## Formalize it in Lean

No part of the book is formalized yet, and we would very much like it to be. A formal definition of molecules, or the precise statement of one main theorem, would already be valuable. To see everything that a result rests on, run `python3 scripts/semantex deps thm:cmod-compact-moduli`.

Two important libraries to know and build on:

- [higher-category-formalization](https://github.com/higher-category-formalization): higher category theory in Lean 4 and Rzk, with repositories on higher topos theory and higher algebra;
- [quantum-topology](https://github.com/formal-math-library/quantum-topology/): quantum topology in Lean 4, including tensor categories and topological field theories. For now it takes issues, but no pull requests from outside.

If you plan to start, please write to the author, so that people do not formalize the same part twice.

## Work towards Volume 2

Volume 2 will develop the theory further, and research in that direction is welcome. The author already has many results and extensive notes that are not public yet, among them work on the tangle hypothesis and on a moduli theorem with adjoints.

**If you want to expand the theory, please email the author first**, to see whether there are notes on your topic that can be shared. This matters most if you work with $(\infty,n)$-categories with adjoints, where the notes are the most extensive.

All the notes are meant to be released here progressively, as private information is removed from them.

## Quotations and notes on other people's papers

If you are an author of a paper quoted in `references/*/cited.tex` or discussed in `references/*/audit/`, or know it well, and think that something is mistaken, unfair or should not be quoted, please tell us. We will fix or remove it.

## Changes to the tools or the text

Small fixes can go straight to a pull request. For anything larger, open an issue first.

- Run `SEMANTEX_ONESHOT=1 python3 scripts/semantex check` before committing TeX or Markdown.
- Run `make test` for changes to the scripts.
- Follow [STYLE.md](STYLE.md) for mathematical writing, and [AGENTS.md](AGENTS.md) if you use an AI agent. Say in the pull request which parts an AI wrote and what you checked yourself.

The hook in `.githooks/pre-commit` runs the check and refuses changes under `draft/` unless you create a `.draft-unlocked` file. Enable it with `git config core.hooksPath .githooks`.

## Conduct

Discuss mathematics, not people. Be kind.
