"""The reference layer of a checkout without papers: quotations, hashes, links."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cited_excerpts as excerpts
from manuscript_graph import Graph
import references as refs
from semantex_sources import link_base, payload_facts, published_url

needs_tex = unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'bibliography keys need TeX')
PAPER = r'''\documentclass{article}
\newcommand{\Cat}{\mathsf{Cat}}
\newcommand{\nCat}[1]{#1\text{-}\Cat}
\newcommand{\unused}{x}
\newtheorem{theorem}{Theorem}
\begin{document}
\section{Categories}\label{sec:cats}
% a private remark of the author
\begin{theorem}\label{thm:main}
Every $\nCat{2}$ is nice.% another remark
\end{theorem}
\begin{proof}
A long argument.
\end{proof}
\begin{theorem}
An unlabelled statement.
\end{theorem}
\end{document}
'''


class CitedExcerptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.full, self.public = self.root / 'full', self.root / 'public'
        doi = '10.48550/arxiv.2401.00001'
        self.key = 'Alp24'
        paper = self.full / 'references' / self.key
        (paper / 'metadata').mkdir(parents=True)
        (self.full / 'draft').mkdir()
        self.record = {'id': 'r' + refs.sha(doi.encode())[:16], 'key': self.key, 'doi': doi,
                       'arxiv': '2401.00001v2', 'relevance': 'A private remark.'}
        (paper / 'paper.tex').write_text(PAPER)
        (paper / 'metadata/source.archive').write_bytes(b'archive')
        raw = (b'@misc{x, title={Nice categories}, author={Alpha, Ada}, year={2024}, '
               b'DOI={10.48550/arXiv.2401.00001}}\n')
        (paper / 'metadata/doi-response.bib').write_bytes(raw)
        refs.write_json(paper / 'metadata/doi.json', {'doi': doi, 'response_sha256': refs.sha(raw)})
        refs.write_json(paper / 'metadata/source.json', {
            'kind': 'arxiv-source', 'arxiv': '2401.00001v2', 'url': 'https://arxiv.org/e-print/2401.00001v2',
            'sha256': refs.sha(b'archive')})
        for name in ('catalog', 'lock'):
            refs.write_json(self.full / 'references' / (name + '.json'),
                            {'schema_version': 1, 'records': [self.record] if name == 'catalog' else []})
        (self.full / 'references/references.bib').write_text('@misc{Alp24, title={Nice categories}}\n')

    def write(self, body):
        (self.full / 'draft/main.tex').write_text(
            '\\documentclass{article}\n\\begin{document}\n' + body + '\n\\end{document}\n')

    def generate(self):
        self.public.mkdir()
        shutil.copytree(self.full / 'draft', self.public / 'draft')
        summary = excerpts.write_references(self.full, self.public)
        return summary, (self.public / 'references/Alp24/cited.tex')

    @needs_tex
    def test_quotes_statement_with_its_macros_and_without_its_proof(self):
        self.write(r'See \cite[text={Theorem 1}, label={thm:main}]{Alp24}.')
        summary, cited = self.generate()
        text = cited.read_text()
        self.assertEqual(summary, {'works': 1, 'quoted works': 1, 'cited labels': 1})
        for part in ('Ada Alpha', 'Nice categories', 'arXiv:2401.00001v2', 'remains with its authors',
                     '% paper.tex, lines 9-11', r'\label{thm:main}', r'%   \newcommand{\nCat}[1]',
                     r'%   \newcommand{\Cat}', r'%   \newtheorem{theorem}{Theorem}'):
            self.assertIn(part, text)
        for part in ('long argument', 'remark', r'\unused', 'unlabelled'):
            self.assertNotIn(part, text)
        self.assertFalse((cited.parent / 'paper.tex').exists())
        self.assertNotIn('private remark', (self.public / 'references/catalog.json').read_text())

    @needs_tex
    def test_public_checkout_resolves_the_same_labels(self):
        virtual = next(label for label in Graph(self.full).source_labels
                       if label.startswith('Alp24:auto:') and ':theorem:2' in label)
        self.write(r'See \cite[text={Theorem 1}, label={thm:main}]{Alp24}, \cite[text={Section 1}, label={sec:cats}]{Alp24} '
                   r'and \cite[text={Theorem 2}, label={%s}]{Alp24}.' % virtual.split(':', 1)[1])
        _, cited = self.generate()
        graph = Graph(self.public)
        self.assertEqual(graph.errors, [])
        self.assertIn(virtual, graph.source_labels)
        self.assertIn('Section: Categories', cited.read_text())
        self.assertIn('An unlabelled statement.', cited.read_text())

    @needs_tex
    def test_hashes_of_absent_files_are_recorded(self):
        self.write(r'See \cite[text={Theorem 1}, label={thm:main}]{Alp24}.')
        self.generate()
        recorded = payload_facts(self.public, 'references/Alp24/paper.tex')
        self.assertEqual(recorded, {'sha256': refs.sha(PAPER.encode()), 'lines': len(PAPER.splitlines())})
        self.assertIsNone(payload_facts(self.public, 'references/Alp24/other.tex'))
        self.assertIsNone(payload_facts(self.public, 'draft/main.tex'))

    @needs_tex
    def test_public_checkout_hashes_and_exports_absent_line_citations(self):
        self.write(
            '\\begin{lemma}\n'
            '\\label[Uses a line citation.]{lem:uses-line}\n'
            'See \\cite[text={Theorem 1}, file={paper.tex}, line=9]{Alp24}.\n'
            '\\end{lemma}\n'
        )
        self.generate()
        graph = Graph(self.public)
        self.assertEqual(graph.errors, [])
        self.assertEqual(graph.hash_file('references/Alp24/paper.tex'), refs.sha(PAPER.encode()))
        self.assertTrue(graph.fingerprint('lem:uses-line'))
        self.assertIn('lem:uses-line', {n['id'] for n in graph.export()['nodes']})
        loc = next(k for k in graph.source_labels if k.startswith('loc:Alp24:'))
        self.assertTrue(graph.fingerprint(loc))
        self.assertIn('not included in this checkout', graph.source(loc))

    @needs_tex
    def test_changed_archive_or_existing_output_is_refused(self):
        self.write(r'See \cite[text={Theorem 1}, label={thm:main}]{Alp24}.')
        (self.full / 'references/Alp24/metadata/source.archive').write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'recorded hash'):
            self.generate()
        with self.assertRaisesRegex(ValueError, 'already exists'):
            excerpts.write_references(self.full, self.public)

    def test_comments_keep_escaped_percent_signs(self):
        self.assertEqual(excerpts.without_comments('a 5\\% b % c\n% d\ne'), 'a 5\\% b%\ne')

    def test_published_links(self):
        base = 'https://github.com/OWNER/REPOSITORY/blob/main'
        with mock.patch.dict(os.environ, {'SEMANTEX_LINK_BASE': base + '/'}):
            self.assertEqual(link_base(), base)
        with mock.patch.dict(os.environ, {'SEMANTEX_LINK_BASE': 'file:///tmp'}), self.assertRaises(ValueError):
            link_base()
        links = {'draft/main.tex': base + '/draft/main.tex#L7',
                 'references/Alp24/audit/use.tex': base + '/references/Alp24/audit/use.tex#L7',
                 'references/Alp24/cited.tex': base + '/references/Alp24/cited.tex#L7',
                 'references/Alp24/paper.tex': 'https://arxiv.org/abs/2401.00001v2'}
        for file, url in links.items():
            self.assertEqual(published_url(self.full, {'file': file, 'line': 7}, base), url)


if __name__ == '__main__':
    unittest.main()
