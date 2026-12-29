# Building the manuscript and notes

Open the repository root as the VS Code workspace. The green triangle runs **Quick build (this file)**, and so does the default build task (Cmd+Shift+B). For a subfiles note, the editor builds the note itself without asking. The second recipe, **Checked project build**, generates validated SemanTeX bindings first; the **Math: build active TeX** task does the same, and **Math: build PDF** runs `make pdf`.

A quick build is `python3 scripts/build_latex.py --fast --source FILE`. It compiles only that file and differs from a checked build as follows:

- It skips the SemanTeX graph and reuses the runtime of the last checked build: `build/semantex/semantex-runtime.tex`, or `build/semantex/main/semantex-runtime.tex` for `draft/main.tex`. If that runtime is missing, it says so and runs the checked build.
- Undefined references and citations, labels missing from the old runtime, and an unregistered document context are warnings. TeX errors still stop it.
- It never updates `draft/main.pdf` or the recorded manuscript numbering, even when it falls back to the checked build.

After adding labels or files elsewhere, run a checked build to refresh the runtime. Agents use `make pdf SOURCE=...` when they need a checked build; a quick build is not evidence that references resolve.

The `semantex` navigation command works from any directory inside the project after `make install-semantex`; `semantex root` shows the selected checkout. The build commands below still run from the project root:

```sh
make pdf SOURCE=draft/main.tex               # monograph only
make pdf SOURCE=draft/sections/cells.tex     # one standalone chapter
make pdf SOURCE=references/AFT17/audit/audit.tex  # one standalone audit
make pdf                                     # monograph plus all standalone chapters
python3 scripts/build_latex.py --source draft/main.tex
```

The full draft sweep builds the manuscript first, then its standalone chapters. A selected build accepts authored documentclass entrypoints under `draft/`, `notes/`, or `references/<KEY>/audit/`; retained reference payloads and symlinks into them remain excluded.

Every successful checked manuscript build atomically updates `draft/main.pdf`, which is the persistent document to open or share. Compiler or semantic-validation failures preserve the previous successful PDF and report an error; that PDF then represents the last good source state. LaTeX Workshop previews the corresponding output under `build/latex/`. Successful note PDFs can be discarded after verification.

`make clean` removes only temporary TeX output directories and preserves `draft/main.pdf`, the semantic runtime, embedding models and the vector index. Build diagnostics live beside the temporary PDF; each entrypoint has its own `.build.log` as well as a compiler `.log`.

By default the links of a built PDF that leave the document open files on the machine that built it. For a PDF that others will read, make them open the repository instead:

```sh
SEMANTEX_LINK_BASE=https://github.com/pbustillo05/molecules/blob/main make pdf
```

`scripts/build_latex.py` also takes the address as the option `--link-base`. References to a paper then open the paper on arXiv or at its publisher.

Bare editor recipes that invoke `pdflatex` or `latexmk` without this project configuration do not supply the shared package and runtime paths. Use the configured recipe or these commands. A successful compiler run does not establish mathematical acceptance.

After `make install-semantex`, run `unroll` from anywhere inside the checkout to refresh `draft/unrolled.tex`. You can also run `python3 scripts/export_draft.py` from the project root. The command assembles a lean, standalone LaTeX file with all mathematical macros, labels, proof links (`label=`, `proves=`), dependency macros (`\use`, `\mention`, `\hiddenuse`), citations, and embedded BibTeX, headed by a brief machine-navigation comment. It omits visual box-framing (`manuscript-layout.sty`), style-review notes, SemanTeX descriptions, and generated SemanTeX runtime tables. Git and SemanTeX ignore the generated file.

Compile a copy of the export in any directory with `latexmk -pdf -silent -no-shell-escape unrolled.tex` (for the full ~1,020-page manuscript, pass `extra_mem_top=10000000 extra_mem_bot=10000000 pool_size=20000000`). LaTeX extracts the embedded bibliography at compile time, and `latexmk` runs BibTeX. Use `make pdf SOURCE=draft/main.tex` for the checked manuscript build.
