#!/usr/bin/env python3
"""Render the production categorical symbol interface."""
from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r"""\documentclass[11pt]{article}
\usepackage{research,notation}
\geometry{a4paper,margin=20mm}
\begin{document}
\section*{Named categorical arrows}
These are typography specimens. All custom shapes use direct PDF paths.
\[ A\to B\quad A\mono B\quad A\epi B\quad A\tailto B\quad A\mapsto B.\]
\[ A\markedto B\quad A\markedmono B\quad A\markedepi B\quad A\markedtailto B.\]
\[ A\longmarkedmono B\quad A\leftmarkedmono B\quad A\xmarkedmono[f][g]B.\]
\[ A\xlongleftmarkedmono[f][g]B\quad A\markedmapsto B\quad A\longleftmarkedmapsto B.\]
\[ A\adjoint[F][G]B\qquad A\longadjoint[L][R]B\qquad A\curvedto B.\]
\[ A\bito B\quad A\trito B\quad A\equivto B\quad A\dashto B\quad A\dottedto B.\]
Inline: $A\markedmono B$, $X_{A\xmarkedepi[f]B}$, $X_{Y_{A\adjoint[F][G]B}}$.
\par\medskip
\colorbox{yellow!30}{Transparent mark: $A\longmarkedmono B$.}
\par\medskip
{\color{blue}$A\longmarkedmono B\quad A\adjoint[F][G]B$.}
\par\medskip
{\boldmath Bold: $A\to B\quad A\markedmono B\quad A\adjoint[F][G]B$.}
\par\medskip
Compatibility: $A\to[0,1]$, $A\mono[0,1]$, $A\xmono[f]B$.
\par\medskip
In the manuscript, \texttt{\string\inertto} aliases \texttt{\string\tailto},
and \texttt{\string\actto} aliases \texttt{\string\markedto}.
\[\lim_{i\in I}X_i\qquad\colim_{i\in I}X_i\qquad X_{\lim_iY_i}.\]
Identity and flag: $\walkingid\quad X_{\walkingid}\quad\FlagR{n}\quad X_{\FlagR{n}}$.
\par\medskip
\colorbox{yellow!30}{\begin{tikzpicture}
  \draw[blue,->,marked] (0,0) to[bend left=30] (2.5,0);
  \draw[red,inert,marked] (3,0) -- (5.5,0);
\end{tikzpicture}}
\CategoryArrowCacheStats
\end{document}
"""


def main():
    out = ROOT / "build/category-toolbox"
    out.mkdir(parents=True, exist_ok=True)
    (out / "preview.tex").write_text(SOURCE)
    env = os.environ.copy()
    env["TEXINPUTS"] = str(ROOT / "preamble") + os.pathsep
    result = subprocess.run(["pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", "preview.tex"],
                            cwd=out, env=env, capture_output=True, text=True)
    (out / "console.log").write_text(result.stdout + result.stderr)
    if result.returncode: raise RuntimeError(result.stdout[-3000:])
    subprocess.run(["pdftoppm", "-png", "-scale-to", "2000", "-singlefile", str(out / "preview.pdf"), str(out / "preview")], check=True)
    print(out / "preview.pdf")


if __name__ == "__main__": main()
