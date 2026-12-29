"""Rendered numbering and cache-eviction checks for the typography packages."""
from pathlib import Path
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX/Poppler unavailable")
class TypographyTests(unittest.TestCase):
    def compile(self, folder, body, packages, passes=1):
        source = (r"\documentclass{article}" "\n" + packages + "\n"
                  r"\pagestyle{empty}\begin{document}" "\n" + body + "\n" r"\end{document}")
        (folder / "test.tex").write_text(source)
        env = os.environ.copy()
        env["TEXINPUTS"] = str(ROOT / "preamble") + os.pathsep
        for _ in range(passes):
            result = subprocess.run(["pdflatex", "-no-shell-escape", "-halt-on-error",
                                     "-interaction=nonstopmode", "test.tex"],
                                    cwd=folder, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout[-4000:])
        return (folder / "test.log").read_text(errors="replace")

    def test_production_symbols_limits_fonts_and_pdf_text(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            log = self.compile(folder, r"""
\ifx\lim\Lim\else\errmessage{Limit default is inconsistent}\fi
\ifx\colim\Colim\else\errmessage{Colimit default is inconsistent}\fi
\ifdefined\Bilim\errmessage{Retired bilimit interface was loaded}\fi
\setbox0=\hbox{$\lim$}\setbox1=\hbox{$\plainlim$}
\ifdim\wd0=\wd1\else\errmessage{Decoration changed operator width}\fi
\ifdim\dp0>\dp1\else\errmessage{Default limit lacks its decoration}\fi
\pdfbookmark[0]{Symbols: \actto, \inertto, \lim, \colim, \flagicon}{symbols}
$A\markedto B\quad A\inertto B\quad A\xlongleftmarkedmapsto[f][g]B$.
\[\lim_{i\in I} X_i\quad\colim_{i\in I} X_i\quad X_{\lim_i Y_i}.\]
$\walkingid\quad X_{\walkingid}\quad X_{Y_{\walkingid}}$.
{\color{blue}$\flagicon\quad X_{\flagicon}$}
{\color{red}$\flagicon\quad X_{Y_{\flagicon}}$}.
\colorbox{yellow!30}{\begin{tikzpicture}
 \draw[blue,->,active] (0,0) to[bend left=35] (3,0);
 \draw[red,->,marked] (0,-1) -- (3,-1);
 \draw[green!60!black,inert,marked] (0,-2) -- (3,-2);
\end{tikzpicture}}
""", r"\usepackage{research,notation}", passes=2)
            for problem in ("Overfull", "Undefined control sequence", "Token not allowed in a PDF string"):
                self.assertNotIn(problem, log)
            text = subprocess.check_output(["pdftotext", str(folder / "test.pdf"), "-"], text=True)
            self.assertIn("→○", text)
            self.assertIn("↣", text)
            if shutil.which("pdffonts"):
                fonts = subprocess.check_output(["pdffonts", str(folder / "test.pdf")], text=True)
                self.assertNotIn("Type 3", fonts)
            if shutil.which("pdftoppm"):
                rendered = subprocess.run(["pdftoppm", "-png", "-r", "100", "-singlefile",
                    str(folder / "test.pdf"), str(folder / "page")], capture_output=True, text=True, timeout=30)
                self.assertEqual(rendered.returncode, 0, rendered.stderr)
                self.assertNotIn("Syntax Error", rendered.stderr)

    def test_neutral_arrow_shapes_and_project_alias_load_orders(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            self.compile(folder, r"""
\ifdefined\inertto\errmessage{Generic package assigned an inert meaning}\fi
\ifdefined\actto\errmessage{Generic package assigned an active meaning}\fi
$A\tailto B\quad A\markedto B\quad A\xmarkedtailto[f][g]B$.
""", r"\usepackage{category-arrows}")
            base = r"""
\newcommand{\AssertAlias}[2]{\ifx#1#2\else\errmessage{Arrow alias mismatch}\fi}
\AssertAlias\inertto\tailto\AssertAlias\xinertto\xtailto
\AssertAlias\actto\markedto\AssertAlias\xactto\xmarkedto
$A\inertto B\quad A\actto B\quad A\xactto[f]B$.
"""
            vector = r"""
\AssertAlias\markedinertto\markedtailto
\AssertAlias\xlongmarkedinertto\xlongmarkedtailto
\AssertAlias\xleftinertto\xlefttailto
\AssertAlias\longactto\longmarkedto
\AssertAlias\xleftactto\xleftmarkedto
\AssertAlias\wto\markedto\AssertAlias\xwto\xmarkedto
$A\xlongmarkedinertto[f][g]B\quad A\xleftactto[F][G]B$.
"""
            for packages, extra in [
                (r"\usepackage{research,notation}", ""),
                (r"\usepackage{research,notation,category-arrows}", vector),
                (r"\usepackage{research,category-arrows,notation}", vector),
            ]:
                with self.subTest(packages=packages):
                    log = self.compile(folder, base + extra, packages)
                    self.assertNotIn("Undefined control sequence", log)

    def test_equation_labels_tags_nesting_and_qed(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            log = self.compile(folder, r"""
\begin{equations}
 A&=&B\label[First row.]{eq:first}\\ C&=&D\label{eq:second}
\end{equations}
\begin{equations*}[rL]
 A&=B\tag{H}\label[Custom tag.]{eq:custom}\\ C&=D\tag{L}
\end{equations*}
\begin{equation}A=B\label{eq:third}\end{equation}
\begin{equations*}[c]
 \rule{.65\linewidth}{.3pt}\text{ENDMARK}\tag*{WIDE-TAG}\label{eq:star}
\end{equations*}
\[
X=\left\{\begin{equations*}[l'l][t]
  A&\text{first case}\\B&\text{second case}
\end{equations*}\right.
\]
\renewcommand{\qedsymbol}{QEDMARK}
\begin{proof}
\begin{equations*}[rL]A&=B\\&=C.\qedhere\end{equations*}
\end{proof}
References: \mention{eq:first}, \mention{eq:second}, \mention{eq:custom}, \mention{eq:third}.
Starred reference: \mention{eq:star}.
""", r"\usepackage{equations,hyperref,semantex}", passes=2)
            aux = (folder / "test.aux").read_text()
            for label, value in [("first", "1"), ("second", "2"), ("custom", "H"), ("third", "3"), ("star", "WIDE-TAG")]:
                key = hashlib.md5(("eq:" + label).encode()).hexdigest().upper()
                self.assertIn(r"\newlabel{semantex@" + key + "}{{" + value + "}", aux)
            text = subprocess.check_output(["pdftotext", str(folder / "test.pdf"), "-"], text=True)
            normalized = " ".join(text.split())
            self.assertIn("References: Equation 1, Equation 2, Equation H, Equation 3.", normalized)
            self.assertIn("Starred reference: Equation WIDE-TAG.", normalized)
            self.assertEqual(text.count("QEDMARK"), 1)
            self.assertIn("first case", text)
            self.assertIn("second case", text)
            self.assertNotIn("undefined references", log)
            self.assertNotIn("same identifier", log)
            self.assertNotIn("Package amsthm Warning", log)
            self.assertNotIn("No autoref name", log)
            self.assertNotIn("Overfull", log)
            bbox = subprocess.check_output(["pdftotext", "-bbox", str(folder / "test.pdf"), "-"])
            # Poppler can emit legacy math-font control characters in words;
            # those characters are forbidden in XML 1.0 and are irrelevant to
            # the two ASCII markers whose bounding boxes we compare.
            bbox = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", bbox)
            words = {word.text: word for word in ET.fromstring(bbox).iter()
                     if word.tag.endswith("}word")}
            self.assertLess(float(words["ENDMARK"].attrib["xMax"]) + 3,
                            float(words["WIDE-TAG"].attrib["xMin"]),
                            "Wide rows must leave automatic clearance for their tags")

    def test_cache_reuse_bound_and_eviction_render(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            log = self.compile(folder, r"""
\newcommand{\Panel}{\noindent\colorbox{yellow!20}{$\color{blue}
 A\xmarkedmono[f][g]B\quad A\adjoint[F][G]B\quad X_{Y_{A\markedepi B}}$}\par}
\Panel
\CategoryArrowCacheClear
\setbox0=\hbox{$A\markedmono B$}\CategoryArrowCacheStats
\newcount\Trial\Trial=0
\loop\ifnum\Trial<300
 \setbox0=\hbox{$A\markedmono B$}\advance\Trial by1
\repeat
\CategoryArrowCacheStats
\Trial=0
\loop\ifnum\Trial<1000
 \setbox0=\hbox{$A\xmarkedepi[\mathrm{label}\kern\Trial pt]B$}\advance\Trial by1
\repeat
\CategoryArrowCacheStats
\clearpage\Panel
""", r"\usepackage{xcolor,category-arrows}")
            stats = [tuple(map(int, row)) for row in re.findall(
                r"ARROW-CACHE\s+hits=(\d+)\s*misses=(\d+)\s*resident=(\d+)\s*capacity=(\d+)", log)]
            self.assertEqual(len(stats), 3)
            self.assertEqual(stats[0][1], stats[1][1], "Repeated shapes must not be rebuilt")
            self.assertGreater(stats[1][0], stats[0][0])
            self.assertGreater(stats[2][1], 1000, "Exercise many genuinely novel widths")
            self.assertLessEqual(stats[2][2], 256)
            self.assertEqual(stats[2][3], 256)
            if shutil.which("pdftoppm"):
                subprocess.run(["pdftoppm", "-png", "-r", "110", str(folder / "test.pdf"), str(folder / "page")],
                               check=True, capture_output=True, timeout=30)
                self.assertEqual((folder / "page-1.png").read_bytes(), (folder / "page-2.png").read_bytes(),
                                 "Eviction must preserve geometry, colors, labels and script sizes")


if __name__ == "__main__": unittest.main()
