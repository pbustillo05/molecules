# SemanTeX reference

SemanTeX gives mathematical units stable IDs, exposes their exact LaTeX, and records the premises they declare. This guide covers the annotation syntax, command line, graph semantics, checked builds, and local search used by this project.

| I want to… | Start here |
| --- | --- |
| Read or search the project | [Quick start](#quick-start) and [CLI](#cli) |
| Write labels, proofs, references, or citations | [Files and labels](#files-and-labels) and [Literature](#literature) |
| Understand why an ID resolves where it does | [Identity and provenance](#identity-and-provenance) |
| Interpret a dependency, check, or review status | [Graph semantics](#graph-semantics) |
| Build TeX or navigate from VS Code | [Build and editor](#build-and-editor) |
| Set up semantic search | [Local semantic retrieval](#local-semantic-retrieval) |
| Read an upstream paper or plan its conversion | [Reference source guide](../references/REFERENCE-VIEWS.md) |

## Quick start

Install `semantex` and `unroll` from the repository root with `make install-semantex`.
The installer places both symlinks in `~/.local/bin`, which must be on your
shell's `PATH`. Use
`make install-semantex BIN_DIR=/your/bin` for another executable directory.

Then run `semantex` from **any directory inside the project**. It selects the
nearest enclosing checkout, including worktrees. `semantex root` prints that
checkout; `semantex --root /path/to/project COMMAND` selects one explicitly.
Outside a project, the command uses the checkout it was installed from.
Relative input/output files, such as `rename --map plan.json` and
`export --output index.json`, are relative to your current directory. Corpus
paths returned by SemanTeX remain relative to the selected project root. The
existing `scripts/semantex` entrypoint continues to work.

This example opens `\mention{thm:cmod-compact-moduli}`, follows its immediate declared premises, and bundles exact blocks for reading.

```sh
semantex get thm:cmod-compact-moduli --show content --latex
semantex deps thm:cmod-compact-moduli --depth 1
semantex context thm:cmod-compact-moduli --depth 1 --max-chars 8000
```

Start from `search "phrase" --mode lexical` if you have a phrase and from `locate ID` before editing a retrieved unit. Use `--json` where supported to read resolved identities, blocks, and locations as data. For authoring policy and evidence requirements, see [AGENTS.md](../AGENTS.md) and the style rules in [STYLE.md](../STYLE.md) and [STYLE-project.md](../STYLE-project.md).

## Files and labels

The index covers the manuscript in `draft/`, active LaTeX notes in `notes/`, and the quoted statements and LaTeX audits in `references/`. It reads literal saved source and masks comments and verbatim. It also indexes SemanTeX navigation links in Markdown. Write semantic commands directly, outside macros and conditionals.

The scan, `check`, and `rename` skip every path with an `archived` component and every path or glob listed in [`semantex-exclude.txt`](semantex-exclude.txt), such as quoted prompts and external model replies whose old labels must stay verbatim. Agents add entries to that list only with the owner's approval.

Give each mathematical environment one principal label directly after its opening. Use stable IDs such as `def:`, `lem:`, `thm:`, `prf:`, `src:`, or `cex:`. Use `sec:`, `eq:`, `fig:`, or `tab:` for navigation anchors. Descriptions are mandatory for principal mathematical labels and optional for anchors. Describe the objects, decisive hypotheses, and conclusion in one or two sentences. Proof descriptions should name the technique and the step it achieves. Write descriptions with English concept names and canonical macros, never bare label IDs.

Source hygiene in `draft/`: no raw `\ref` or `\eqref` (use the reference macros below); `\qedhere` when a proof ends in a list or display; ASCII source; declarations only in `preamble/`, with legacy macro names kept as aliases.

```latex
\begin{lemma}
\label[Description of the statement.]{lem:NAME}
% Statement body.
\end{lemma}
\begin{proof}[
  label={prf:NAME},
  proves={lem:NAME},
  description={Description of the decisive step.}
]
% Proof body with the relevant premise links at their points of use.
\end{proof}
```

| Command | PDF | Recorded relationship |
| --- | --- | --- |
| `\mention{ID}` | Typed, linked reference | Mention |
| `\hiddenmention{ID}` | Invisible | Mention |
| `\use{ID}` | Typed, linked reference | Premise |
| `\hiddenuse{ID}` | Invisible | Premise |

Give each command one literal label and place it at the use site. The visible forms use the runtime's typed reference formatter. Visible proof references use the form “Proof of Lemma 1.2.” Subordinate equations own their anchors and the surrounding mathematical unit owns its premise uses. Dependency arrows point toward the prerequisite. Logical cycles fail validation.

Every theorem, lemma, proposition, and corollary needs an attached proof for review acceptance. If several proofs attach to one claim, select one with `% @proof: prf:chosen` immediately before the claim. The graph includes the chosen proof’s premise uses. A proof heading can be set with `heading={...}`.

A comment block immediately before a unit may supply `@title`, `@sketch`, `@sources`, `@tags`, `@related`, `@supersedes`, and `@proof`. Related and superseded links are navigational.

### Labeled items and clauses

Inside a mathematical environment, write ordinary `enumerate` or `itemize`
items with `\item\label[Concise description of this condition.]{item:NAME}`.
The nearest labeled item or mathematical environment supplies the parent;
authors do not repeat its ID. A named property uses the existing list syntax
`\item[(P)]\label[Concise description.]{item:NAME}`. Give new items descriptions;
legacy navigation items without descriptions remain readable.

References use the normal `\mention` and `\use` commands. The optional
`[short]` display modifier prints only an item's linked marker; other units keep
their normal complete reference. This supports compact ranges with a complete
parent reference followed by short endpoint mentions, retaining the original
parent premise when the whole range is used. It changes presentation only;
each command still records exactly one literal identity.

By default, references print the parent
reference followed by the item's displayed marker and link directly to that
item. Nested references include the enclosing item markers. When a parent has
multiple numbered lists, references add the list number to avoid ambiguous
repeated markers. Unnamed bullet
items keep their bullets in the list and use a unique `item N` reference within
the parent. Keep existing labels when reordering lists: the PDF marker follows
the new position, while the semantic ID remains stable. An optional named
`clause` block is available for a property outside a list: its tag goes in the
optional argument and its described `clause:` label immediately follows the
opening. Untagged legacy clause blocks remain visually unframed and receive a
unique clause locator in references.

An explicitly prefixed child marker such as `(b.1)` already includes its parent
`(b)`, so references omit that duplicate marker. This affects display only;
the child retains its semantic parent. Standalone chapters use their local
numbering for local references and the latest successfully built main PDF's
numbers and item destinations for references outside the chapter, including
`[short]` endpoints. The checked builder refreshes this presentation snapshot
after each successful main build and verifies that it matches the published
PDF. Without a matching snapshot, references retain source navigation and
parent/item context. The main build never imports its own older numbering.

The graph records `contained-in` relationships separately from logical premises.
Items retain their parent's external prerequisites. `get ITEM --latex` and
`context ITEM` include the exact item, its enclosing statement context and the
parent's selected proof as explicitly identified context blocks. Items inside
proofs also retain the statement that the enclosing proof establishes. `--show
statement` requests only the exact item. The parent's proof is not silently
attached as an independent proof of the item. A dedicated proof may explicitly
use `proves={item:NAME}` when appropriate. Without one, the item reports
`subordinate` status; its separate `support_status` derives from its enclosing
assertion, and the review frontier uses that support status.
A logical dependency on a result's own contained condition requires an explicit
independent clause proof; otherwise use `\mention` for internal navigation
within that result or its proof.

Fingerprints include enclosing hypotheses and proof context. Item references,
containment, context dependencies and explicit proof attachments survive
`semantex rename`, including its cached-graph updates. The JSON node view
exposes `parent`, `ancestors`, `children` and `context_dependencies`; graph export
also exposes typed containment records. `rdeps PARENT` and `backrefs PARENT`
include consumers of its contained items. `why CONSUMER PARENT` shows a typed
`contained-in` step when the premise names an item. Prerequisite and review
closures retain the parent and its proof support without adding containment to
the stored logical DAG. Described semantic items participate in lexical, hybrid
and vector retrieval; embedding inputs include their enclosing descriptions.
An incremental `semantex rag build` refreshes their vectors while reusing unchanged
inputs. The parser's `item_inventory` supplies
precise list spans for tooling without interpreting mathematical prose.

### Clean label naming rules

Authored labels should be short, token-friendly, and environment-consistent so agents and readers can identify them reliably without hash clutter:

- **Format (`draft/`, `notes/`):** `<kind>:<short-slug>` (optionally ending in `-v<N>`, e.g. `thm:compact-moduli`, `conj:escprog-dualities-v4`). Use lowercase ASCII kebab-case matching `[a-z0-9][a-z0-9._-]*`. Never use nested colons (such as `prf:v1bp:thm-foo` or `thm:v1:foo`) or 10+ hex hash segments (such as `v7f875cc00c` or `-d9a6b03613-`). Do not begin a non-navigation slug with `eq-`, `sec-`, `fig-`, or `tab-`.
- **Canonical `<kind>` prefixes:**
  - Semantic statements: `thm`, `lem`, `prop`, `cor`, `def`, `conj`, `rem`, `ex`, `cex`, `con`, `conv`, `not`, `obs`, `warn`, `claim`, `hyp`, `assump`, `question`, `prob`, `exercise`, `obl`, `tool`, `scope`, `proposal`, `clause`, `input`.
  - Proofs: `prf` (every `proof` environment must use `prf:<short-slug>`, or `prf:ref:<KEY>:<short-slug>` in a paper audit).
  - Checked literature applications: `src` (`src:<short-slug>`).
  - Navigation anchors: `part`, `chap`, `sec`, `subsec`, `app`, `eq`, `fig`, `tab`, `item`. Subordinate anchors (`eq:`, `fig:`, `tab:`, `item:`) are allowed inside enclosing semantic or heading environments.
- **Environment compatibility:** `proof` requires `prf`; `conjecture` requires `conj`; `theorem`/`conditionaltheorem` allow `thm`, `src`, `cex`; `lemma` allows `lem`, `src`, `cex`; `proposition` allows `prop`, `src`, `cex`; `corollary` allows `cor`, `src`, `cex`; `definition` allows `def`, `con`, `src`, `not`, `conv`; `counterexample` requires `cex`; `example` allows `ex`, `cex`; `remark` allows `rem`, `src`, `cex`, `warn`, `obs`; `construction` allows `con`, `def`; `convention` requires `conv`; `notation` requires `not`; `question`/`openquestion` require `question`; `problem` requires `prob`; `obligation` requires `obl`; `exercise` requires `exercise`; `assumption` requires `assump`; `hypothesis` requires `hyp`; `claim`/`observation`/`warning`/`proposal`/`tool`/`scope`/`clause` match their short prefix (`claim`/`obs`/`warn`/`proposal`/`tool`/`scope`/`clause`); `manuscriptinput` allows `input`, `src`; `chapter` allows `chap`, `app`; `section`/`subsection`/`subsubsection` allow `sec`, `subsec`, `app`; `item` requires `item`.
- **Special non-standard prefixes:**
  - Reference provenance overlays (`references/<KEY>/audit/`): `ref:<KEY>:<short-slug>` and `prf:ref:<KEY>:<short-slug>`.
  - Background PDF locators (`workflow/source-documents.json`, absent until you register one): `loc:<doc>:<short-slug>`.
  - Explicit unresolved gaps (`workflow/unresolved.json`): `gap:<short-slug>`.
  - Read-only retained upstream labels (`<KEY>:<native-label>`) are never authored and are skipped by `lint-labels`.

Run `semantex lint-labels --scope draft,notes --active-only` (optionally `--json` or `--strict`) to audit authored labels against these rules.

## Identity and provenance

| Identity | Resolution |
| --- | --- |
| Authored label | Resolves to the unit in active TeX. A document's literal `\SemanTeXContext` and `workflow/document-contexts.json` bind local spellings to qualified graph IDs and external targets. The embedded context travels with the document. The namespace and reference-binding JSON files cover older documents. |
| Native alias | Resolves to the canonical unit and retains its own declaration location. Native aliases must label the same semantic frame. |
| Retired unit redirect | Resolves a historical ID to a reviewed canonical replacement. `workflow/unit-redirects.json` (absent until the first redirect) records the original source span, proof attachment where applicable, and hash-pinned evidence. |
| Retained source ID | A bibliography-key namespace plus a native or generated virtual label. The same native spelling in different papers has a different graph ID. |
| Audit overlay ID | Resolves to editable project TeX and carries provenance pointing to the exact retained source. See [Provenance overlays](#provenance-overlays). |
| Explicit gap | `workflow/unresolved.json` records known missing support or source destinations. The graph carries the gap with status `unresolved`. |

Use `locate ID --json` to inspect the destination and available alias or provenance information. Links between independently authored versions are a separate relationship. See [Versions and release](#versions-and-release).

### Registering a new note or a changed label set

In a checkout with `workflow/document-contexts.json`, run `python3 scripts/semantex_runtime.py register PATH` after creating an authored TeX file, moving it, or changing its declarations. The command inserts a document identity when needed and refreshes that file’s bindings. Keep the context line when moving a file. Commit the source and registry together. Use `make pdf SOURCE=PATH` to check a standalone entry point.

### Renaming labels safely

Never rename SemanTeX labels by manual edits or regex search-and-replace. Use `semantex rename`:

```sh
semantex rename OLD NEW --dry-run
semantex rename OLD NEW
semantex rename --map rename-plan.json --sync-native
```

- **Pre-validation:** refuses if the graph has structural errors, refuses non-authored/retired/gap/locator labels, enforces canonical naming rules (unless `--allow-nonstandard`), preserves `prf:`, `ref:<KEY>:`, `prf:ref:<KEY>:`, navigation status, registered `src:` applications, and redirect target kinds, and checks zero collisions while supporting simultaneous swaps (`A->B, B->A`) and chains (`A->B, B->C`).
- **Context-safe rewrites:** uses the SemanTeX TeX/Markdown scanners to rewrite declarations (`\label`, `proof` `label=`/`proves=`), metadata comments (`% @proof:`, `% @related:`, `% @supersedes:`), references (`\mention`, `\use`, `\hiddenmention`, `\hiddenuse`, plus reference commands and exact `~ID` tokens inside descriptions), and active Markdown references and backticked label tokens while leaving `archived/`, fenced code blocks, and hash-pinned evidence untouched. When a file has a clean distinct native spelling (for duplicate native labels across contexts), it preserves the local native spelling unless `--sync-native` is passed.
- **Registries and zero-recompute caches:** atomically updates `workflow/document-contexts.json`, `workflow/label-namespaces.json`, `workflow/reference-bindings.json`, `workflow/label-aliases.json`, `workflow/unit-redirects.json` (both `target` and `canonical_unit_sha256`, never altering `original` or `review`), `workflow/reviews.json`, `workflow/links.json`, `workflow/unresolved.json` (`candidates`), and `references/*/audit/semantex.json` (`applications` and `units`). Stops any running worker, patches `build/semantex/rag/*/index.sqlite3` in-place via a two-phase transaction (**zero vectors recomputed**), and patches `build/semantex/graph.sqlite3` in-place (pass `--skip-cache` to skip cache updates). Rolls back all modified files on any post-rename invariant failure.

## Literature

```latex
\cite[text={Theorem 3.2}, label={thm:main}]{KEY}
\cite[text={p.~17}, page=19]{KEY}
\cite[text={Proposition~7.1.3.1}, tag={02W7}]{Lur18}
```

Use one key per citation. For a TeX source, resolve `label` within the retained paper. For an unlabeled entry, use its indexed virtual label or assign a LaTeX label in the audit overlay. A page citation is permitted only for a bibliographic source under `references/KEY/` whose corresponding TeX is unavailable. Here `page` counts physical PDF pages from one and `text` gives the printed locator. Supply the relative PDF filename in `file` when needed to disambiguate the source. Use `\cite{KEY}` for a citation of the whole paper.

For tag-indexed online resources whose pinned tag map lives at `references/KEY/tags.json` (such as Kerodon, `Lur18`), cite permanent 4-character tags with `\cite[tag={02W7}]{Lur18}` (or with `text={...}`). Read statements and proofs lazily without loading the full graph via `semantex get Lur18:02W7 --latex` (or `tag:Lur18:02W7`, with `--show statement`, `--show content`, or `--show proof`), resolve URLs with `semantex locate Lur18:02W7`, and run offline lexical search over previously cached tags with `semantex search "phrase" --paper Lur18 --mode lexical`; statements are read from `build/kerodon-cache/` (`kerodon-full-index.json` or `tags/XXXX.json`, populated by prior fetches) with polite on-demand HTTPS fallback to `kerodon.net` (`scripts/kerodon_client.py`).

Retained labels use a paper-key namespace such as `KEY:thm:main`. The original blocks and adjacent proof are retrievable when structurally identifiable. Ordinary upstream cross-references provide mentions. Join the project’s argument to the published result through a checked authored `src:` application with an exact citation. Record the original hypotheses, matched conventions, specialization, proof dependencies, and errata checks in a Markdown audit. Register the audit path, relative to the paper’s audit directory, in `references/KEY/audit/semantex.json`.

```json
{
  "schema_version": 1,
  "applications": {"src:application": "application.md"}
}
```

`workflow/source-documents.json`, if present, registers hash-pinned background PDFs and explicit physical page locators. These locators open the document at the registered page. The [bibliography guide](../references/README.md) governs acquisition and project keys, and the [reference source guide](../references/REFERENCE-VIEWS.md) covers upstream labels and citations.

## CLI

Prefix these commands with `semantex`. Run `semantex COMMAND --help` for its accepted options, or `semantex` for the command overview. Global options such as `--root` and `--rebuild` precede the command.

| Command | Use |
| --- | --- |
| `root` | Print the selected project root without loading its graph. |
| `get ID --latex` | Exact statement and selected proof. `--show` selects statement, proof, description, or content. `--proof all` or `--proof PROOF_ID` selects alternative attached proofs. `show` is a command alias. |
| `locate ID --json` | Resolve a label to an editable file, retained source, or physical PDF page. Inspect alias and origin information here. |
| `search "phrase" --mode lexical` | Search labels, metadata, and source. Lexical is the default. Use semantic mode for paraphrases or hybrid mode to combine rankings. |
| `neighbors ID` | Rank units near an indexed unit using its stored embedding. |
| `deps ID --depth 1` / `rdeps ID --tree` | Follow prerequisites or dependents. Depth defaults to all. `ancestors` and `descendants` are aliases. |
| `refs ID --json` / `backrefs ID --json` | Inspect outgoing or incoming occurrences, with their use sites, relation, visibility, and resolved targets. |
| `backrefs ID --markdown` | List the Markdown files that mention this label, with the first matching line in each. Use `--json` for every occurrence or `--scope notes` to restrict the source files. Results can include historical discussions. |
| `why RESULT INPUT --json` | Show a shortest logical path and the exact use sites along it. |
| `order ID` / `frontier ID` / `fingerprint ID` | Read prerequisites in dependency order, inspect review blockers, or identify the reviewed candidate and support. |
| `context ID [ID …]` | Return exact source blocks for seeds and their nearby premises. `--depth` defaults to one and `--max-chars` defaults to 8,000. Over-budget or out-of-scope units are reported as omissions. |
| `links ID` / `link A B --relation equivalent` | Inspect or record version relationships. See [Versions and release](#versions-and-release). |
| `lint-labels [--scope draft,notes] [--active-only]` | Audit authored labels against canonical naming rules. Pass `--strict` to exit non-zero on violations or `--json` for structured output. |
| `rename OLD NEW` / `rename --map FILE.json` | Deterministically rename authored labels across TeX, Markdown, registries, graph snapshot, and RAG indexes (supports `--dry-run`, `--sync-native`, `--allow-nonstandard`, `--skip-cache`, `--json`). |
| `source-labels KEY` / `paper-graph KEY` / `reference-view KEY --main FILE` | List retained-source anchors, inspect their paper-local graph, or produce a flattened reading view with a source map. |
| `graph --target ID --format dot` / `export --output build/semantex/index.json` | Export a diagram or a machine-readable graph snapshot. `make graph` writes JSON, Mermaid, and DOT. |
| `check` / `check --release --target ID` | Validate structure and freshness of accepted reviews, or check release requirements for the assembled manuscript. |

Use `--scope draft,notes,references` or `--paper KEY` where supported to focus results. A focused traversal can show intermediate units outside the focus. Add `--within` to restrict the traversal itself. Use `--mentions` on dependency walks to include navigation and citation edges. For an integration, start with `get --json` for exact blocks and metadata, `refs --json` for occurrences, and `export` for the broader index.

## Graph semantics

- A direct logical edge runs from the **unit that uses a premise** to the premise. A statement's logical dependencies include those of its selected proof. Review support also includes the selected proof unit itself. Alternative proofs remain separately retrievable and their premises belong to their own proof units.
- Mentions and exact citation locators are recorded with their source positions. They provide navigation. Use the explicit logical commands at the point where a premise is actually used. A paper graph can contain unresolved upstream destinations and ambiguous native labels. Its ordinary cross-references describe where the paper points.
- `workflow/reviews.json` (created on demand, like `links.json` and `unresolved.json`) records review state. Authored units start as `unreviewed`, and retained sources have status `source-unreviewed`. An acceptance can become `stale` when its fingerprint or required support changes. Fingerprints cover the exact reviewed text, selected proofs, transitive premises, source and audit inputs, and shared preamble and instructions. SemanTeX descriptions are excluded from the mathematical body fingerprint. A pinned source file contributes its full file hash. The `referee` skill in `.agents/skills/referee/` describes the review protocol.

`semantex check` covers structural validity and review freshness. `make check` also verifies reference integrity and runs the tests. Mathematical validity requires reading the argument.

## Provenance overlays

Use the repository’s `tex-to-semantex` skill to annotate a retained paper. Write a `ref:KEY:NAME` label for a statement or `prf:ref:KEY:NAME` for a proof in `references/KEY/audit/`. Put exactly one originating citation with an exact locator in the unit. Use other papers’ exact citations where needed. Keep unresolved use sites and partial coverage in the audit ledger.

In `audit/semantex.json`, add entries under `units` such as:

```json
{
  "schema_version": 1,
  "units": {
    "ref:KEY:main": {
      "representation": "restatement",
      "coverage": "statement-and-proof",
      "dependencies": "partial",
      "source_sha256": "SHA-256 of the exact retained file"
    }
  }
}
```

The locator and hash connect the annotation to the original. When a unit cites several locations in the same paper, set the `source` field to the originating locator ID returned by `refs`. `locate ref:KEY:main --json` gives both locations. `get ref:KEY:main` retrieves the overlay and its selected proof. `get KEY:upstream-label --latex` retrieves the original TeX. For physical PDF locators, install Poppler's `pdfinfo` to check the page range.

## Versions and release

Use `semantex link A B --relation equivalent` after checking that two units state the same mathematics under matching hypotheses and conventions. The command pins each statement. Descriptive edits preserve the relationship. A change to a statement marks the link stale, and rerunning the command records a new inspection. Use `derived-from` for a directional relationship from a revised unit to its source. `semantex links ID` shows either relation.

The release gate follows literal includes from `draft/main.tex`. It checks current acceptance of the selected support and reports visible references and required premises outside the manuscript. Bring the support into the assembly or establish an applicable literature result through a cited `src:` unit and its audit.

## Build and editor

Use `make pdf SOURCE=PATH` for a checked build of a draft, note, or authored audit entry point. The builder validates the graph and prepares `build/semantex/semantex-runtime.tex`. The [TeX package](../preamble/semantex.sty) uses this table to resolve document contexts, aliases, proof titles, and links to source locations. The compiler produces local numbering and anchors through the usual LaTeX passes. See [build commands and output paths](BUILDING.md).

The [VS Code companion](../tools/vscode-semantex/README.md) reads the same graph for hover, definitions, references, and dependency trees. Its editor index can include unsaved TeX buffers. The regular CLI and checked PDF build read saved files by default.

| Implementation | Where to look |
| --- | --- |
| Literal authored scanner, graph assembly, and CLI | [manuscript_graph.py](../scripts/manuscript_graph.py) |
| Native and virtual upstream labels and flattened views | [semantex_sources.py](../scripts/semantex_sources.py) and [reference_views.py](../scripts/reference_views.py) |
| Checked build and generated TeX bindings | [build_latex.py](../scripts/build_latex.py) and [semantex_runtime.py](../scripts/semantex_runtime.py) |
| Reference acquisition, lock checks and bibliography key migrations | [references.py](../scripts/references.py) |
| Related versions and review records | [semantex_links.py](../scripts/semantex_links.py) and [reviews.py](../scripts/reviews.py) |
| Label naming rules, linting, and deterministic renaming | [semantex_rename.py](../scripts/semantex_rename.py) |
| Interactive worker, graph caches and retrieval | [semantex_service.py](../scripts/semantex_service.py), [semantex_cache.py](../scripts/semantex_cache.py), and [semantex_rag.py](../scripts/semantex_rag.py) |

## Index caches and the local worker

SemanTeX reuses the checked graph and keeps a separate cache of parsed files under `build/semantex/`. Editing an existing Markdown file in `notes/` or `draft/` refreshes that file’s navigation links and their positions against the checked graph. New or moved paths, changes to mathematical sources or bindings, and edits to hash-pinned redirect evidence trigger graph revalidation. The VS Code index uses the same file cache and previews source on hover.

Interactive commands start a private worker for the checkout. The worker keeps the current graph, Python modules, and search caches open. A semantic query or indexing pass loads the requested model into llama.cpp, which keeps it resident for subsequent commands. Loading a different embedding profile releases the previous model. `semantex rag stop` releases the worker and model. Set `SEMANTEX_ONESHOT=1` to run commands without the worker.

Use `semantex --rebuild check` to reparse the corpus and refresh the graph cache. Use `semantex --rebuild rag build` to regenerate the selected profile’s vectors as well.

Saved TeX and the registries are authoritative. `build/semantex/scans.sqlite3` caches file parses, `graph.sqlite3` holds a checked snapshot, and `rag/PROFILE/index.sqlite3` holds embedding vectors and their unit mappings. The exported `index.json` is a snapshot for other consumers.

## Local semantic retrieval

Install `llama-server` from [llama.cpp build b12359](https://github.com/ggml-org/llama.cpp/releases/tag/b12359) or set `SEMANTEX_LLAMA_SERVER` to the binary. Model download and indexing are explicit commands. Search runs locally, with a single slot and a 512-token embedding cap.

```sh
semantex rag profiles
semantex rag setup
semantex rag build
semantex rag status
semantex search "how are triangulations of overlapping polyhedra glued" --mode hybrid
semantex neighbors lem:flfam-triangulation-gluing --scope draft,notes --show description
semantex get lem:flfam-triangulation-gluing --show content --latex
semantex context lem:flfam-triangulation-gluing --depth 1 --max-chars 8000 --json
```

| Profile | Model |
| --- | --- |
| `light` (default; fits in 8 GB) | Qwen3-Embedding-0.6B Q8_0, 639 MB on disk |
| `mac8` (higher memory use) | Qwen3-Embedding-4B Q4_K_M, 2.50 GB |
| `gemma` | Text-only EmbeddingGemma 2 BF16, 558 MB |
| `mac16` | Qwen3-Embedding-8B Q5_K_M, 5.42 GB |
| `mac24` | Qwen3-Embedding-8B Q8_0, 8.05 GB |
| `mac32` | Qwen3-Embedding-8B F16, 15.1 GB |

Pass `--profile NAME` consistently to the setup, build, search, and neighbor commands when switching models. `rag build` initializes the vector index and incrementally updates it. A query against an existing index adds new or changed inputs when it encounters stale units in its scope. File moves preserve cached vectors when the embedding input stays the same. `rag status --scope references --paper KEY` reports eligibility, description coverage, and the worker’s resident model if one is loaded.

Nearest-neighbor search ranks exact cosine similarities. The worker uses NumPy when it is installed and keeps the vector matrix in memory across queries. A standard-library scorer is available on installations without NumPy. The Metal runtime uses automatic GPU offloading by default.

Search and neighbor queries default to 16 hits. `--kind` and `--status` filter eligible units before ranking. Choose `--show labels`, `--show description`, or `--show content`. Use `--all-versions` to inspect linked versions separately. Neighbor lookup from an indexed ID uses the cached vector, and text queries use the local embedder. Hybrid queries fuse semantic and lexical ranks. `context` returns complete blocks up to its source-character budget and reports omissions.

[Qwen GGUF models](https://huggingface.co/Qwen/Qwen3-Embedding-4B-GGUF) · [EmbeddingGemma 2 GGUF](https://huggingface.co/ggml-org/embeddinggemma-2-GGUF)


### M2 measurements

The benchmark uses 34 mathematical units across the three scopes and 20 paraphrased queries with expected IDs. On a laptop with an Apple M2 chip and 8 GB of memory, with llama.cpp b12359, the three semantic profiles each found all 20 expected IDs in the first 16 hits. The lightweight Qwen profile offered the best retrieval quality among the two low-memory profiles. The 4B model ranked more expected hits near the top, with system swap increasing during both of its runs. Memory figures below are maximum child resident set sizes. The heavier 8B profiles are suggestions for machines with more memory.

| Profile | Semantic MRR@5 | Warm median query | Max child RSS |
| --- | ---: | ---: | ---: |
| light | 0.702 | 41 ms | 766 MiB |
| mac8 | 0.775 | 283 ms | 2,363 MiB |
| gemma | 0.438 | 25 ms | 721 MiB |

The lexical baseline found 15 of 20 expected IDs in its first 16 hits. Rerun the fixture with `python3 scripts/benchmark_semantex.py --profile NAME` after setting up the corresponding weights. Supply `--fixture PATH` to use a project-specific set of questions and expected labels. The benchmark uses a disposable corpus so it can run alongside a real project.
