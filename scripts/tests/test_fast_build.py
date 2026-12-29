"""Quick builds reuse the last runtime, warn about what it lacks, and never publish."""
import contextlib
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parents[1]))
spec = importlib.util.spec_from_file_location('fast_builder', HERE.parents[1] / 'build_latex.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class FastBuildTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='fast-build-')
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        for directory in ('draft', 'notes', 'preamble', 'build/semantex/main'):
            (self.root / directory).mkdir(parents=True)
        for name in ('draft/main.tex', 'notes/a.tex'):
            (self.root / name).write_text(r'\documentclass{article}\begin{document}Fixture.\end{document}')
        self.runtime = self.root / 'build/semantex/semantex-runtime.tex'
        self.main_runtime = self.root / 'build/semantex/main/semantex-runtime.tex'
        self.runtime.write_text('% old runtime\n')
        self.main_runtime.write_text('% old main runtime\n')
        self.published = self.root / 'draft/main.pdf'
        self.published.write_bytes(b'last-good')

    def compiler(self, command, **kwargs):
        output = Path(next(arg.split('=', 1)[1] for arg in command if arg.startswith('-outdir=')))
        stem = Path(command[-1]).stem
        (output / (stem + '.log')).write_text('')
        (output / (stem + '.pdf')).write_bytes(b'%PDF-fixture')
        return subprocess.CompletedProcess(command, 0, '')

    def run_fast(self, source):
        """Build with a fake compiler; return its calls, the graph loader and the output."""
        output = io.StringIO()
        with patch.object(builder.shutil, 'which', return_value='/test/latexmk'), \
                patch('semantex_cache.load_graph', return_value=types.SimpleNamespace(errors=[])) as graph, \
                patch.object(builder.subprocess, 'run', side_effect=self.compiler) as run, \
                contextlib.redirect_stdout(output):
            builder.build(self.root, source=source, fast=True)
        return run, graph, output.getvalue()

    def test_reuses_the_matching_runtime_without_graph_or_publication(self):
        for source, runtime in (('notes/a.tex', self.runtime), ('draft/main.tex', self.main_runtime)):
            with self.subTest(source=source):
                before = runtime.read_bytes()
                run, graph, _ = self.run_fast(source)
                graph.assert_not_called()
                self.assertEqual(run.call_count, 1)
                self.assertEqual(run.call_args.args[0][-1], Path(source).name)
                self.assertTrue(run.call_args.kwargs['env']['TEXINPUTS'].startswith(str(runtime.parent) + ':'))
                self.assertEqual(runtime.read_bytes(), before)
        self.assertEqual(self.published.read_bytes(), b'last-good')
        self.assertFalse((self.root / 'build/semantex/main-presentation.json').exists())

    def test_missing_runtime_falls_back_to_checked_build_without_publishing(self):
        self.runtime.unlink()
        self.main_runtime.unlink()
        for source in ('notes/a.tex', 'draft/main.tex'):
            with self.subTest(source=source):
                run, graph, output = self.run_fast(source)
                graph.assert_called_once()
                self.assertEqual(run.call_count, 1)
                self.assertIn('is missing; running the checked build instead', output)
        self.assertEqual(self.published.read_bytes(), b'last-good')

    def test_shadowing_runtime_is_rejected(self):
        (self.root / 'notes/semantex-runtime.tex').write_text('')
        with self.assertRaisesRegex(ValueError, 'shadow'):
            self.run_fast('notes/a.tex')

    def test_fast_requires_source(self):
        with self.assertRaisesRegex(ValueError, '--fast requires --source'):
            builder.build(self.root, fast=True)
        result = subprocess.run([sys.executable, str(HERE.parents[1] / 'build_latex.py'), '--fast'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('--fast requires --source', result.stderr)

    @unittest.skipUnless(shutil.which('latexmk') and shutil.which('pdflatex'), 'TeX required')
    def test_real_compile_warns_about_everything_the_old_runtime_lacks(self):
        shutil.copyfile(ROOT / 'preamble/semantex.sty', self.root / 'preamble/semantex.sty')
        (self.root / 'notes/a.tex').write_text(r'''\documentclass{article}
\usepackage{amsmath,amsthm,hyperref,semantex}
\newtheorem{lemma}{Lemma}\providecommand{\lemmaautorefname}{Lemma}
\begin{document}\SemanTeXContext{ctx:new}
\begin{lemma}\label[New claim.]{lem:new}Claim.\end{lemma}
\mention{lem:new}, \mention{lem:absent-from-the-stale-runtime-with-a-long-name-that-would-wrap-in-the-log},
\ref{plain}, \cite{Nobody}.\end{document}''')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            builder.build(self.root, source='notes/a.tex', fast=True)
        for expected in ('Unregistered document context ctx:new',
                         'Unresolved reference lem:absent-from-the-stale-runtime-with-a-long-name-that-would-wrap-in-the-log',
                         "Reference `plain'", "Citation `Nobody'"):
            self.assertIn(expected, output.getvalue())
        self.assertNotIn('Unresolved reference lem:new', output.getvalue())
        self.assertTrue((self.root / 'build/latex/notes/a.pdf').is_file())
        # The same source must still fail a checked compile: the flag is what relaxes it.
        checked = subprocess.run(['pdflatex', '-interaction=nonstopmode', '-halt-on-error', '../notes/a.tex'],
                                 cwd=self.root / 'preamble', capture_output=True, text=True)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn('Unregistered document context ctx:new', checked.stdout)


if __name__ == '__main__':
    unittest.main()
