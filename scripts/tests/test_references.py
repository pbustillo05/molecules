"""Acquisition boundaries, exact evidence, replay, real alpha collisions and migration."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import references as refs
from bibtex_utils import compute_alpha_labels


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'references').mkdir()
        for name in ('catalog', 'lock'):
            refs.write_json(self.root / 'references' / (name + '.json'), {'schema_version': 1, 'records': []})
        (self.root / 'references/references.bib').write_text('% Add papers with scripts/references.py add.\n')

    def paper(self, doi, title, author='Ada Alpha'):
        identity = 'r' + refs.sha(doi.encode())[:16]
        paper = self.root / 'incoming' / identity
        (paper / 'metadata').mkdir(parents=True)
        data = ('@article{provider, author={' + author + '}, title={' + title + '}, year={2024}, doi={' + doi + '}}').encode()
        (paper / 'metadata/doi-response.bib').write_bytes(data)
        refs.write_json(paper / 'metadata/doi.json', {'doi': doi, 'sha256': refs.sha(data)})
        payload = b'%PDF-1.5\nsynthetic fixture'
        (paper / 'original.pdf').write_bytes(payload)
        refs.write_json(paper / 'metadata/source.json', {'sha256': refs.sha(payload)})
        (paper / 'audit').mkdir()
        (paper / 'audit/README.md').write_text('Unreviewed.')
        return {'id': identity, 'key': identity, 'doi': doi, 'relevance': title, 'source_gap': 'fixture'}, paper

    def tar(self, name, *, link=False, content=b'\\begin{lemma}Fixture\\end{lemma}'):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w:gz') as archive:
            info = tarfile.TarInfo(name)
            if link:
                info.type = tarfile.SYMTYPE
                info.linkname = '/tmp/outside'
                archive.addfile(info)
            else:
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
        return stream.getvalue()

    def test_archive_rejects_traversal_links_reserved_metadata_and_html(self):
        for data in [self.tar('../escape.tex'), self.tar('/absolute.tex'), self.tar('link', link=True),
                     self.tar('metadata/source.json'), b'<!doctype html><html>rate limited</html>']:
            with self.subTest(data=data[:25]), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    refs.extract_payload(data, Path(tmp))

    def test_safe_archive_preserves_exact_payload_bytes(self):
        data = self.tar('section/lemma.tex')
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            self.assertEqual(refs.extract_payload(data, dest), 'tar')
            self.assertEqual((dest / 'section/lemma.tex').read_bytes(), b'\\begin{lemma}Fixture\\end{lemma}')

    def test_unversioned_arxiv_is_rejected_before_network(self):
        with mock.patch.object(refs, 'download') as fetch:
            with self.assertRaisesRegex(ValueError, 'pin an arXiv version'):
                refs.acquire_arxiv('2301.12345', self.root)
            fetch.assert_not_called()

    def test_doi_replay_uses_exact_response_and_rejects_cache_tampering(self):
        data = b'@article{remote, author={Ada Alpha}, title={Example}, year={2024}}'
        with mock.patch.object(refs, 'download', return_value=(data, {'sha256': refs.sha(data)})) as fetch:
            one, info = refs.doi_metadata(self.root, '10.1234/demo')
            two, _ = refs.doi_metadata(self.root, '10.1234/demo')
            self.assertEqual(one, two)
            self.assertEqual(fetch.call_count, 1)
        payload = next((self.root / 'build/doi-metadata').glob('*.bib'))
        payload.write_bytes(data + b'\n')
        with self.assertRaisesRegex(ValueError, 'cache mismatch'):
            refs.doi_metadata(self.root, '10.1234/demo')
        self.assertEqual(refs.normalize_doi('https://doi.org/10.1234/DeMo'), '10.1234/demo')

    @unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'real alpha.bst needs TeX')
    def test_add_and_sync_preserve_directory_identity_and_unchanged_files(self):
        corpus = self.root / 'references'
        original = corpus.stat()
        with contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root, self.paper('10.1234/one', 'First'))
            first = corpus / 'Alp24'
            existing = {p: p.stat() for p in [first, *first.rglob('*')]}
            refs.synchronize(self.root, self.paper('10.1234/two', 'Second', 'Bob Beta'))
            self.assertEqual(corpus.stat().st_ino, original.st_ino)
            for p, before in existing.items():
                self.assertEqual(p.stat().st_ino, before.st_ino, str(p))
            before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in [corpus, *corpus.rglob('*')]}
            with mock.patch.object(shutil, 'copytree', side_effect=AssertionError('copied existing corpus')):
                refs.synchronize(self.root)
            self.assertEqual(before, {p: (p.stat().st_ino, p.stat().st_mtime_ns)
                                      for p in [corpus, *corpus.rglob('*')]})
        self.assertEqual(len(refs.verify(self.root)), 2)

    @unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'real alpha.bst needs TeX')
    def test_failed_publish_restores_rekeyed_paper_catalog_and_locators(self):
        corpus = self.root / 'references'
        with contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root, self.paper('10.1234/one', 'First'))
        first = corpus / 'Alp24'
        original = first.stat()
        (first / 'audit/README.md').write_text('See references/Alp24/original.pdf')
        (self.root / 'notes').mkdir()
        locator = self.root / 'notes/guide.md'
        locator.write_text('See references/Alp24/original.pdf')
        before = {p: p.read_bytes() for p in corpus.rglob('*') if p.is_file()}
        incoming = self.paper('10.1234/two', 'Second')
        rename = refs.os.rename

        def fail_on_new_paper(source, target):
            if source.name == 'incoming':
                raise OSError('injected publishing failure')
            rename(source, target)

        with mock.patch.object(refs.os, 'rename', side_effect=fail_on_new_paper):
            with self.assertRaisesRegex(OSError, 'injected publishing failure'):
                refs.synchronize(self.root, incoming, apply_rekeys=True)
        self.assertEqual(first.stat().st_ino, original.st_ino)
        self.assertEqual(locator.read_text(), 'See references/Alp24/original.pdf')
        self.assertEqual(before, {p: p.read_bytes() for p in corpus.rglob('*') if p.is_file()})
        self.assertEqual(len(refs.verify(self.root)), 1)

    @unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'real alpha.bst needs TeX')
    def test_global_collision_migrates_payload_audit_and_authored_locators_without_network(self):
        with contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root, self.paper('10.1234/one', 'A first paper'))
        first = refs.verify(self.root)[0]
        key = first['key']
        paper_inode = (self.root / 'references' / key).stat().st_ino
        (self.root / 'draft').mkdir()
        authored = self.root / 'draft/claim.tex'
        authored.write_text(r'\cite[text={A result}, page=1]{' + key + '}\n' +
                            r'\hiddenuse{ref:' + key + ':main}')
        audit = self.root / 'references' / key / 'audit'
        (audit / 'README.md').write_text('See references/' + key + '/original.pdf')
        locator = f'loc:{key}:references/{key}/original.pdf:1'
        (audit / 'semantex.json').write_text(json.dumps(
            {'schema_version': 1, 'units': {f'ref:{key}:main': {'source': locator}}}))
        before = (self.root / 'references' / key / 'original.pdf').read_bytes()
        incoming = self.paper('10.1234/two', 'Z second paper')
        with self.assertRaisesRegex(ValueError, 'collision'):
            refs.synchronize(self.root, incoming)
        self.assertEqual(len(refs.verify(self.root)), 1)
        with mock.patch.object(refs, 'download', side_effect=AssertionError('network')), contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root, incoming, apply_rekeys=True)
            refs.synchronize(self.root)
        records = refs.verify(self.root)
        self.assertEqual({r['key'] for r in records}, {'Alp24a', 'Alp24b'})
        migrated = next(r for r in records if r['doi'] == first['doi'])['key']
        self.assertEqual((self.root / 'references' / migrated).stat().st_ino, paper_inode)
        self.assertIn(r'\cite[text={A result}, page=1]{' + migrated + '}', authored.read_text())
        self.assertIn('ref:' + migrated + ':main', authored.read_text())
        self.assertEqual((self.root / 'references' / migrated / 'original.pdf').read_bytes(), before)
        self.assertIn('references/' + migrated + '/', (self.root / 'references' / migrated / 'audit/README.md').read_text())
        manifest = json.loads((self.root / 'references' / migrated / 'audit/semantex.json').read_text())
        self.assertEqual(manifest['units'][f'ref:{migrated}:main']['source'],
                         f'loc:{migrated}:references/{migrated}/original.pdf:1')
        (self.root / 'references' / migrated / 'original.pdf').write_bytes(b'%PDF changed')
        with self.assertRaisesRegex(ValueError, 'retained source'):
            refs.verify(self.root)
        with self.assertRaisesRegex(ValueError, 'retained source'):
            refs.synchronize(self.root)

    @unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'real alpha.bst needs TeX')
    def test_real_alpha_handles_authors_accents_and_collision_suffixes(self):
        entries = [refs.canonical_bib(('@article{z, author={' + author + '}, title={' + title + '}, year={2024}}').encode(), key)
                   for key, author, title in [('one', 'Ada Alpha', 'A'), ('two', 'Ada Alpha', 'Z'),
                                              ('three', 'Émile Bêta and Ada Alpha', 'C')]]
        labels = compute_alpha_labels(entries)
        self.assertEqual(labels['one'], 'Alp24a')
        self.assertEqual(labels['two'], 'Alp24b')
        self.assertEqual(labels['three'], 'BA24')

    def test_rekey_follows_locators_in_guides_and_skills(self):
        for directory in ('docs/methods', '.agents/skills/author'):
            guide = self.root / directory / 'guide.md'
            guide.parent.mkdir(parents=True)
            guide.write_text('Read references/Old24/audit/README.md')
            changes = refs.replacements(self.root, {'Old24': 'New24'})
            self.assertEqual(changes[guide][1], 'Read references/New24/audit/README.md')

    def test_collision_chain_rewrites_are_simultaneous(self):
        content = r'\cite{AB24a} AB24a:lemma references/AB24b/source.tex'
        self.assertEqual(refs.rewrite_tokens(content, {'AB24a': 'AB24b', 'AB24b': 'AB24c'}),
                         r'\cite{AB24b} AB24b:lemma references/AB24c/source.tex')

    def test_uniform_rendering_normalizes_provider_presentation(self):
        data = ('@article{p, title={On $\\Theta _{n}$-spaces and {II}. Morita\ntheory}, '
                'author={RAPTIS, GEORGE and Lickorish, W B R and Dimitri Ara}, journal={Inventiones mathematicae}, '
                'year={2017}, month=Sept, pages={30:1-30:26}}').encode()
        with mock.patch.object(refs, 'NORMALIZE_CAPITALS_NAMES', True):
            text = refs.canonical_bib(data, 'key')
            self.assertEqual(refs.style_problems(text), [])
        self.assertIn('title={On {$\\Theta _{n}$}-spaces and {II}. {M}orita theory}', text)
        self.assertIn('author={Raptis, George and Lickorish, W. B. R. and Ara, Dimitri}', text)
        self.assertIn('journal={Inventiones Mathematicae}', text)
        self.assertIn('month=sep,', text)
        self.assertIn('pages={30:1--30:26}', text)
        book = refs.canonical_bib(b'@book{b, title={T}, journal={Universitext}, author={A, B}, year={2015}}', 'b')
        self.assertIn('series={Universitext}', book)

    def test_recorded_correction_must_match_provider_and_carry_evidence(self):
        paper = self.root / 'paper'
        (paper / 'metadata').mkdir(parents=True)
        data = b'@misc{p, author={Loubaton, Simon Henry Felix}, title={T}, year={2023}}'
        item = {'field': 'author', 'provider': 'Loubaton, Simon Henry Felix', 'value': 'Henry, Simon and Loubaton, F\u00e9lix',
                'reason': 'merged authors', 'evidence': ['title page'], 'recorded': '2026-12-11', 'authority': 'owner'}
        refs.write_json(paper / refs.CORRECTIONS, {'schema_version': 1, 'corrections': [item]})
        text = refs.canonical_bib(data, 'k', refs.load_corrections(paper))
        self.assertIn("author={Henry, Simon and Loubaton, F{\\'{e}}lix}", text)
        with self.assertRaisesRegex(ValueError, 'no longer matches'):
            refs.canonical_bib(data.replace(b'Felix', b'Fx'), 'k', refs.load_corrections(paper))
        refs.write_json(paper / refs.CORRECTIONS, {'schema_version': 1, 'corrections': [dict(item, evidence=[])]})
        with self.assertRaisesRegex(ValueError, 'evidence'):
            refs.load_corrections(paper)
        self.assertNotIn(refs.CORRECTIONS, refs.manifest(paper))

    def test_multi_entry_or_html_metadata_is_rejected(self):
        for data in [b'<html>error</html>', b'@article{a,title={a}}\n@book{b,title={b}}']:
            with self.assertRaises(ValueError):
                refs.canonical_bib(data, 'key')

    def test_non_doi_validation_rejects_fabricated_doi_and_bad_urls(self):
        bib_with_doi = self.root / 'bad.bib'
        bib_with_doi.write_text('@misc{k, author={Lurie, Jacob}, title={Kerodon}, year={2018}, doi={10.1234/fake}}')
        with self.assertRaisesRegex(ValueError, 'must not declare a doi field'):
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'kerodon', '--bib', str(bib_with_doi),
                       '--url', 'https://kerodon.net', '--edition', '2026-12-19',
                       '--web-resource', '--relevance', 'Online reference'])
        bib_ok = self.root / 'ok.bib'
        bib_ok.write_text('@misc{k, author={Lurie, Jacob}, title={Kerodon}, howpublished={\\url{https://kerodon.net}}, year={2018}}')
        with self.assertRaisesRegex(ValueError, 'HTTPS'):
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'kerodon', '--bib', str(bib_ok),
                       '--url', 'http://kerodon.net', '--edition', '2026-12-19',
                       '--web-resource', '--relevance', 'Online reference'])

    @unittest.skipUnless(shutil.which('pdflatex') and shutil.which('bibtex'), 'real alpha.bst needs TeX')
    def test_non_doi_web_resource_and_pdf_add_sync_verify_and_tamper_detection(self):
        kerodon_bib = self.root / 'kerodon.bib'
        kerodon_bib.write_text(
            '@misc{kerodon,\n'
            '  author = {Lurie, Jacob},\n'
            '  title = {Kerodon},\n'
            '  howpublished = {\\url{https://kerodon.net}},\n'
            '  year = {2018},\n'
            '}\n'
        )
        tags_file = self.root / 'tags.json'
        tags_file.write_text(json.dumps({'schema_version': 1, 'tags': {'02W7': {'title': 'Proposition 7.1.3.1'}}}))

        ha_bib = self.root / 'ha.bib'
        ha_bib.write_text(
            '@misc{ha,\n'
            '  author = {Lurie, Jacob},\n'
            '  title = {Higher Algebra},\n'
            '  howpublished = {\\url{https://www.math.ias.edu/~lurie/papers/HA.pdf}},\n'
            '  year = {2017},\n'
            '}\n'
        )
        ha_pdf = self.root / 'HA.pdf'
        ha_pdf.write_bytes(b'%PDF-1.5\nsynthetic HA fixture')

        hatcher_bib = self.root / 'hatcher.bib'
        hatcher_bib.write_text(
            '@book{hatcher,\n'
            '  author = {Hatcher, Allen},\n'
            '  title = {Algebraic Topology},\n'
            '  publisher = {Cambridge University Press},\n'
            '  year = {2002},\n'
            '  url = {https://pi.math.cornell.edu/~hatcher/AT/AT.pdf},\n'
            '}\n'
        )
        hatcher_pdf = self.root / 'AT.pdf'
        hatcher_pdf.write_bytes(b'%PDF-1.4\nsynthetic Hatcher fixture')

        with contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root, self.paper('10.1234/one', 'First paper'))
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'kerodon', '--bib', str(kerodon_bib),
                       '--url', 'https://kerodon.net',
                       '--edition', 'Living online reference (snapshot 2026-12-19)',
                       '--retrieved-on', '2026-12-19',
                       '--web-resource', '--extra-file', str(tags_file),
                       '--relevance', 'Primary online reference for infinity-categories'])
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'lurie-ha-2017-09-18', '--bib', str(ha_bib),
                       '--url', 'https://www.math.ias.edu/~lurie/papers/HA.pdf',
                       '--edition', 'Version dated 18 September 2017',
                       '--retrieved-on', '2026-12-19',
                       '--local-pdf', str(ha_pdf),
                       '--reason', 'Distributed as PDF only without a DOI',
                       '--relevance', 'Higher Algebra'])
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'hatcher-at-2002', '--bib', str(hatcher_bib),
                       '--url', 'https://pi.math.cornell.edu/~hatcher/AT/AT.pdf',
                       '--edition', 'Cambridge University Press, 2002',
                       '--retrieved-on', '2026-12-19',
                       '--local-pdf', str(hatcher_pdf),
                       '--relevance', 'Algebraic Topology'])

        records = refs.verify(self.root)
        self.assertEqual([r['key'] for r in records], ['Alp24', 'Hat02', 'Lur18', 'Lur17'])
        by_key = {r['key']: r for r in records}
        self.assertNotIn('doi', by_key['Lur18'])
        self.assertEqual(by_key['Lur18']['non_doi'], 'kerodon')
        self.assertEqual(by_key['Lur18']['id'], 'r' + refs.sha(b'non-doi:kerodon')[:16])
        self.assertNotIn('doi', by_key['Lur17'])
        self.assertEqual(by_key['Lur17']['source_gap'], 'Distributed as PDF only without a DOI')
        self.assertNotIn('doi', by_key['Hat02'])
        self.assertTrue((self.root / 'references/Lur18/tags.json').is_file())
        self.assertTrue((self.root / 'references/Lur18/metadata/non-doi.bib').is_file())
        self.assertTrue((self.root / 'references/Lur18/metadata/non-doi.json').is_file())
        self.assertFalse((self.root / 'references/Lur18/metadata/doi.json').exists())

        # Duplicate non-DOI ID is rejected.
        with self.assertRaisesRegex(ValueError, 'already retained'):
            refs.main(['--root', str(self.root), 'add-non-doi',
                       '--non-doi-id', 'kerodon', '--bib', str(kerodon_bib),
                       '--url', 'https://kerodon.net', '--edition', '2026-12-19',
                       '--web-resource', '--relevance', 'Duplicate'])

        # Offline sync is idempotent and passes verify.
        with mock.patch.object(refs, 'download', side_effect=AssertionError('network')), \
                contextlib.redirect_stdout(io.StringIO()):
            refs.synchronize(self.root)
        self.assertEqual(len(refs.verify(self.root)), 4)

        # Tampering with pinned web-resource file is caught.
        (self.root / 'references/Lur18/tags.json').write_text('{"tags": {}}')
        with self.assertRaisesRegex(ValueError, 'retained source'):
            refs.verify(self.root)

    def test_correction_completes_a_page_range(self):
        raw = (b'@article{Alpha_1962, title={Loops}, volume={10}, DOI={10.1/loops}, journal={Journal}, '
               b'author={Alpha, Ada}, year={1962}, pages={111} }')
        paper = self.root / 'references/Alp62'
        (paper / 'metadata').mkdir(parents=True)
        correction = {'field': 'pages', 'provider': '111', 'value': '111--118', 'recorded': '2026-12-19',
                      'reason': 'The provider records only the first page.',
                      'evidence': ['The printed page numbers run from 111 to 118.'], 'authority': 'Test.'}
        refs.write_json(paper / refs.CORRECTIONS, {'schema_version': 1, 'corrections': [correction]})
        corrections = refs.load_corrections(paper)
        self.assertEqual([c['value'] for c in corrections], ['111--118'])
        rendered = refs.canonical_bib(raw, 'Alp62', corrections)
        self.assertIn('pages={111--118}', rendered)
        self.assertNotIn('pages={111}', rendered)
        self.assertEqual(refs.style_problems(rendered), [])

    def test_excerpt_labels_keep_suffixes_of_the_full_catalogue(self):
        records = [{'id': '1', 'key': 'AB24b'}, {'id': '2', 'key': 'CD20'}, {'id': '3', 'key': 'new'}]
        labels = {'1': 'AB24', '2': 'CD20', '3': 'CD20'}
        self.assertEqual(refs.excerpt_labels(records, labels), {'1': 'AB24b', '2': 'CD20', '3': 'CD20a'})


if __name__ == '__main__':
    unittest.main()
