"""Standalone export and omission of source-only annotations."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from export_draft import export, without_context_directives, without_style_notes  # noqa: E402


class ExportDraftTests(unittest.TestCase):
    def test_whole_style_notes_are_removed_without_leaving_paragraph_breaks(self):
        original = (
            "First line.\n"
            r"\stylenotesshow" "\n"
            r"  \stylenote[sev=major]{L1}{Editorial {detail}.}" "\n"
            r"    {A suggested \emph{change}.}" "\n"
            "Second line.\n"
            r"\stylenoteshide"
        )
        self.assertEqual(without_style_notes(original), "First line.\nSecond line.\n")

    def test_commented_and_verbatim_examples_are_preserved(self):
        literal = (
            r"% \stylenote{L1}{The syntax.}{An example.}" "\n"
            r"\begin{verbatim}" "\n"
            r"\stylenote{L1}{Literal text.}{An example.}" "\n"
            r"\end{verbatim}" "\n"
        )
        self.assertEqual(without_style_notes(literal), literal)

    def test_context_directives_are_removed_outside_comments_and_verbatim(self):
        source = (
            r"\SemanTeXContext{ctx:abc}" "\n"
            r"% \SemanTeXContext{ctx:comment}" "\n"
            r"\begin{verbatim}" "\n"
            r"\SemanTeXContext{ctx:verb}" "\n"
            r"\end{verbatim}" "\n"
            "Body.\n"
        )
        cleaned = without_context_directives(source)
        self.assertNotIn(r"\SemanTeXContext{ctx:abc}", cleaned)
        self.assertIn(r"% \SemanTeXContext{ctx:comment}", cleaned)
        self.assertIn(r"\SemanTeXContext{ctx:verb}", cleaned)
        self.assertIn("Body.\n", cleaned)

    def test_export_builds_lean_standalone_file_without_runtime_table_or_layout_bars(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for folder in ("draft/sections", "draft/figures", "notes", "preamble", "references", "workflow"):
                (root / folder).mkdir(parents=True)
            (root / "preamble/manuscript.sty").write_text(
                r"\RequirePackage{research}" "\n"
                r"\RequirePackage{manuscript-layout}" "\n"
                r"\RequirePackage{stylenotes}" "\n"
                r"\endinput" "\n"
            )
            (root / "preamble/research.sty").write_text(
                r"\RequirePackage{semantex}" "\n"
                r"\newcommand{\MyMathMacro}{\mathbb{R}}" "\n"
                r"\endinput" "\n"
            )
            (root / "preamble/semantex.sty").write_text(
                r"\InputIfFileExists{semantex-runtime.tex}{}{}" "\n"
            )
            (root / "preamble/manuscript-layout.sty").write_text(
                r"\RequirePackage{tcolorbox}" "\n"
                r"\tcbset{bars}" "\n"
            )
            (root / "preamble/stylenotes.sty").write_text("% visual notes\n")
            (root / "draft/main.tex").write_text(
                r"\documentclass{book}" "\n"
                r"\usepackage{subfiles}" "\n"
                r"\usepackage{manuscript}" "\n"
                r"\begin{document}" "\n"
                r"\SemanTeXContext{ctx:main}" "\n"
                r"\mention{lem:native}" "\n"
                r"\subfile{sections/part}" "\n"
                r"\bibliographystyle{alpha}" "\n"
                r"\bibliography{references/references}" "\n"
                r"\end{document}" "\n"
            )
            (root / "draft/sections/part.tex").write_text(
                r"\documentclass[../main.tex]{subfiles}" "\n"
                r"\begin{document}" "\n"
                r"\SemanTeXContext{ctx:part}" "\n"
                r"\begin{lemma}\label[Remove the statement description.]{lem:native}" "\n"
                r"\stylenote{R1}{Remove the note with \ref{lem:native}.}{Edit.}" "\n"
                r"Uses $\MyMathMacro$ and \cite[text={Lemma 1}, label={retained-label}]{Fixture}." "\n"
                r"\includegraphics{\subfix{../figures/plot.pdf}}" "\n"
                r"\hiddenuse{Fixture:unindexed/label}" "\n"
                r"\end{lemma}" "\n"
                r"\begin{proof}[description={Remove the proof description.}, label={prf:native}, proves={lem:native}, heading={Argument}]" "\n"
                r"By \use{lem:native}." "\n"
                r"\end{proof}" "\n"
                r"\end{document}" "\n"
            )
            entry = "@book{Fixture, title={Current title}}"
            (root / "references/references.bib").write_text(entry + "\n")
            (root / "notes/unrelated.tex").write_bytes(b"\xff")

            source = export(root)

            # Navigation comment header at the very start of the file.
            self.assertTrue(source.startswith("% ======"))
            self.assertIn("Machine-navigation guide for scripts", source[:2500])

            # Essential math macros, labels, proof links, dependency macros, and bibliography remain.
            self.assertIn(r"\newcommand{\MyMathMacro}{\mathbb{R}}", source)
            self.assertIn(entry, source)
            self.assertIn(r"\bibliographystyle{alpha}", source)
            self.assertIn(r"\bibliography{\jobname-bibliography}", source)
            self.assertIn(r"\cite[text={Lemma 1}, label={retained-label}]{Fixture}", source)
            self.assertIn(r"\label{lem:native}", source)
            self.assertIn(r"\begin{proof}[label={prf:native}, proves={lem:native}, heading={Argument}]", source)
            self.assertIn(r"\use{lem:native}", source)
            self.assertIn(r"\hiddenuse{Fixture:unindexed/label}", source)
            self.assertIn("% === BEGIN SUBFILE: sections/part.tex ===", source)
            self.assertIn("% === END SUBFILE: sections/part.tex ===", source)
            self.assertIn(r"\includegraphics{figures/plot.pdf}", source)

            # Visual framing, descriptions, context directives, and SemanTeX runtime keys are stripped.
            self.assertNotIn("Remove the ", source)
            self.assertNotIn(r"\subfile{sections/part}", source)
            self.assertNotIn(r"\usepackage{subfiles}", source)
            self.assertNotIn(r"\RequirePackage{tcolorbox}", source)
            self.assertNotIn(r"\SemanTeXContext{ctx:", source)
            self.assertNotIn(r"\SemanTeXDeclareLabelKey", source)
            self.assertNotIn(r"\SemanTeXDeclareReferenceKey", source)
            self.assertNotIn(r"\SemanTeXDeclareExternalKey", source)
            self.assertNotIn("semantex-runtime.tex", source)
            self.assertFalse((root / "build").exists())
