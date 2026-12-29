#!/usr/bin/env python3
"""Build a neutral specimen of the manuscript's four environment styles."""
from pathlib import Path
import argparse
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def specimen():
    start = r"""\documentclass[11pt,openany]{book}
\usepackage{manuscript}
\title{Moduli typography specimen}
\author{Layout verification}
\begin{document}
\section*{The four visual roles}
These paragraphs and symbols test typography. They are not mathematical claims.

ParagraphStart marks the ordinary first-line indentation after an initial
paragraph. Subsequent lines should return to the text margin.

\begin{definition}[Defining role]
\label[Defining typography specimen.]{def:layout-specimen}
DefinitionStart marks the upright defining body and its thick gray rule.

DefinitionParagraph marks an indented subsequent paragraph in this environment.
\end{definition}
\begin{notation}Notation uses the same defining style.\end{notation}
\begin{construction}Construction uses the same defining style.\end{construction}
\begin{remark}Remarks use quiet upright text, without a drawn rule.\end{remark}
\begin{example}Examples use the same quiet style.\end{example}
\begin{counterexample}Counterexamples use the same quiet style.\end{counterexample}
\begin{openquestion}Open questions use the same quiet style.\end{openquestion}
\begin{theorem}[Stating role]
\label[Stating typography specimen.]{thm:layout-specimen}
StatementStart marks the italic body below an underlined heading.

StatementParagraph marks an indented subsequent paragraph in this environment.
\end{theorem}
\begin{conjecture}Conjectures use the same stating style.\end{conjecture}
\begin{proof}[label={prf:layout-specimen},proves={thm:layout-specimen},description={Proof typography specimen.}]
ProofStart marks the smaller proof text in its indented column.

ProofParagraph marks an indented subsequent paragraph within the proof.
\end{proof}
Reference checks: \mention{def:layout-specimen}, \mention{thm:layout-specimen},
and \mention{prf:layout-specimen}.

\clearpage
\section*{Heading and nesting checks}
\begin{theorem}[A deliberately long typography heading that needs more than one line and checks wrapping, underline width, and separation from the first body line]
WrappedBody starts below the complete heading and its underline.
\end{theorem}
\begin{theorem}[List first]
\begin{enumerate}
\item FirstItem is below the heading.
\item SecondItem remains aligned with the first item.
\end{enumerate}
\end{theorem}
\begin{theorem}[Nested block]
OuterBody starts the outer environment.
\begin{lemma}[Inner block]
InnerBody tests a nested rule and heading.
\end{lemma}
OuterResume resumes the outer body.
\end{theorem}
\begin{proof}[heading={Display-ending proof}]
An aligned display can end a proof without duplicating the QED.
\begin{equations*} A&=&B\\&=&C.\qedhere\end{equations*}
\end{proof}
\begin{proof}[heading={List-ending proof}]
\begin{enumerate}
\item FirstProofItem tests the space after its number.
\item Last proof item.\qedhere
\end{enumerate}
\end{proof}
\begin{proof}[heading={Nested proof}]
Outer proof text.
\begin{proof}[heading={Inner proof}]Inner proof text.\end{proof}
Outer proof resumes.
\end{proof}
\begin{construction}[Figure inside a defining entry]
The captioned figure stays with its defining context.
\begin{figure}[htbp]
\centering\rule{.35\linewidth}{12pt}
\caption{InsideCaption is a nonfloating figure in a framed environment.}
\label[Caption and placement typography specimen.]{fig:layout-inside}
\end{figure}
ConstructionAfterFigure follows the caption within the same gray rule.
\end{construction}
\begin{figure}[htbp]
\centering\rule{.25\linewidth}{8pt}
\caption{OutsideCaption retains ordinary floating behavior.}
\label[Ordinary float typography specimen.]{fig:layout-outside}
\end{figure}
\clearpage
\section*{Page continuation checks}
\begin{theorem}[Page breaking]
"""
    paragraph = ("Continuation paragraph. This typography placeholder tests the body rule "
                 "across page boundaries. It supplies ordinary words to inspect line breaking "
                 "and indentation without introducing a mathematical assertion.\n\n")
    return start + paragraph * 25 + r"""\end{theorem}
\begin{proof}[heading={Long proof}]
""" + paragraph * 20 + r"""\end{proof}
\clearpage
\noindent Spacer text sets up a nearly full page.
\par\vspace*{.91\textheight}
\section{SectionHeadingKeep}
\begin{lemma}[Following entry]
FollowingEntryKeep must share its page with the section heading.
This paragraph gives the body enough text to exercise the frame's page logic.
\end{lemma}
\end{document}
"""


def build(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "layout.tex").write_text(specimen())
    env = os.environ.copy()
    env["TEXINPUTS"] = str(ROOT / "preamble") + os.pathsep
    for _ in range(2):
        result = subprocess.run(
            ["pdflatex", "-no-shell-escape", "-halt-on-error",
             "-interaction=nonstopmode", "layout.tex"],
            cwd=folder, env=env, capture_output=True, text=True, timeout=90,
        )
        (folder / "console.log").write_text(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError(result.stdout[-5000:] + result.stderr[-1000:])
    return folder / "layout.pdf"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/manuscript-layout")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    pdf = build(args.output.resolve())
    if args.render:
        subprocess.run(["pdftoppm", "-png", "-scale-to", "1800", str(pdf),
                        str(pdf.parent / "page")], check=True, capture_output=True)
    print(pdf)


if __name__ == "__main__":
    main()
