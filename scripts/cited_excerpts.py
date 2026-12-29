#!/usr/bin/env python3
"""Replace the papers in references/ by the statements that the manuscript cites.

The papers themselves cannot be redistributed. For each cited work this writes

    references/KEY/cited.tex               the cited statements, without proofs
    references/KEY/metadata/payload.json   hash, line count and page count of each cited file
    references/KEY/metadata/...            bibliographic record, arXiv version, archive hash

together with the catalogue, the lock and the bibliography of these works. SemanTeX then resolves
every citation of the manuscript as it does in the full checkout.

    python3 scripts/cited_excerpts.py FULL OUTPUT

FULL is a checkout that contains the papers; it is only read. OUTPUT must have no references/ yet.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from manuscript_graph import DRAFT_EXPORT, Graph, argument, masked
import references as refs
from semantex_sources import source_text

# LaTeX's own commands are not the paper's notation, even when a paper patches them.
STANDARD = set('begin end label ref eqref cite item emph text textit textbf section subsection subsubsection '
               'paragraph chapter input include proof footnote left right frac sqrt'.split())
DEFINITION = re.compile(
    r'\\(?:(?:(?:re)?newcommand|providecommand|DeclareRobustCommand|DeclareMathOperator)\*?\s*'
    r'(?:\{\s*\\(?P<braced>[A-Za-z]+)\s*\}|\\(?P<bare>[A-Za-z]+))\s*(?:\[[^\[\]]*\]\s*){0,2}'
    r'|def\s*\\(?P<plain>[A-Za-z]+)[#0-9]*)(?=\{)')
THEOREM = re.compile(r'\\newtheorem\*?\s*\{(?P<name>[^{}]+)\}\s*(?:\[[^\[\]]*\])?\s*\{[^{}]*\}(?:\s*\[[^\[\]]*\])?')
HEADING = re.compile(r'\\(?:sub)*section\*?\s*(?:\[[^\[\]]*\])?\s*(?=\{)')
LONGEST_DEFINITION = 400
LONGEST_ASIDE = 1000  # characters of discussion or pictures that a quotation may carry


def without_comments(text):
    """Drop the authors' comments: they were not written for readers."""
    lines = []
    for raw, active in zip(text.split('\n'), masked(text).split('\n')):
        cut = next((i for i, c in enumerate(raw)
                    if c == '%' and active[i:i + 1] != '%' and (i == 0 or raw[i - 1] != '\\')), None)
        if cut is None:
            lines.append(raw)
        elif raw[:cut].strip():
            lines.append(raw[:cut].rstrip() + '%')  # keep the swallowed line end
    return '\n'.join(lines)


def without_proofs(text):
    return re.sub(r'\n?\\begin\{proof\}.*?\\end\{proof\}', '', text, flags=re.S)


def statement(record, text):
    """The quoted text of one cited label, and whether it is a statement of the paper."""
    label = record['source_label']
    environment = record['environment']
    if environment and 'proof' not in environment.lower():
        body = without_proofs(without_comments(record['latex']))
        if environment == 'abstract' or '\\begin{tikzpicture}' in body and len(body) > LONGEST_ASIDE:
            return location(label, environment.capitalize() + '; not quoted.'), False
        if record['virtual']:
            opening = re.match(r'\\begin\s*\{[^{}]*\}(\s*\[(?:[^\[\]]|\[[^\]]*\])*\])?', body)
            body = body[:opening.end()] + '\\label{' + label + '}' + body[opening.end():]
        return body, True
    active = masked(text)
    if environment is None:
        position = next(m.start() for m in re.finditer(r'\\label\s*\{([^{}]+)\}', active)
                        if m[1].strip() == label)
        # Some papers write \block{\label{...}\Th{...}} instead of an environment.
        opening = re.search(r'\\[A-Za-z]+\s*(\{)\s*$', active[:position])
        if opening:
            _, end = argument(active, opening.start(1))
            body = without_comments(text[opening.end():end - 1]).strip()
            body = body[:proof_start(body)].strip()
            inner = re.match(r'\\label\s*\{[^{}]*\}\s*\\[A-Za-z]+\s*(\{)', body)
            if inner:  # \label{...}\Conj{statement} followed by a discussion
                _, end = argument(masked(body), inner.start(1))
                if len(body) - end > LONGEST_ASIDE:
                    body = body[:end]
            return '\\begin{citedstatement}\n' + body + '\n\\end{citedstatement}', True
        headings = list(HEADING.finditer(active, max(0, position - 400), position))
        if headings:
            title, end = argument(active, headings[-1].end())
            if not active[end:position].strip():
                return location(label, 'Section: ' + ' '.join(title.split())), False
    return location(label, 'A place in the source; no statement is quoted.'), False


def proof_start(body):
    match = re.search(r'\\(?:Dem|Demo|Proof|begin\{proof\})(?![A-Za-z])', body)
    return match.start() if match else len(body)


def location(label, text):
    return '\\begin{citedlocation}\n\\label{%s}%s\n\\end{citedlocation}' % (label, text)


def paper_definitions(directory, first=()):
    """Literal macro and theorem definitions of a paper, preferring the files in `first`."""
    macros, theorems = {}, {}
    files = [p for p in sorted(directory.rglob('*')) if p.suffix in {'.tex', '.sty'} and p.is_file()
             and not {'audit', 'metadata'} & set(p.relative_to(directory).parts)]
    files.sort(key=lambda p: p.relative_to(directory).as_posix() not in first)
    for path in files:
        text, _ = source_text(path)
        active = masked(text)
        for match in DEFINITION.finditer(active):
            name = match['braced'] or match['bare'] or match['plain']
            try:
                _, end = argument(active, match.end())
            except ValueError:
                continue
            value = active[match.start():end]
            if '@' not in value and '\n\n' not in value and len(value) <= LONGEST_DEFINITION:
                macros.setdefault(name, ' '.join(value.split()))
        for match in THEOREM.finditer(active):
            theorems.setdefault(match['name'], ' '.join(match[0].split()))
    return macros, theorems


def used_definitions(text, macros, theorems):
    """Definitions needed to read `text`, following macros that use other macros."""
    pending = re.findall(r'\\([A-Za-z]+)', text)
    found = {}
    while pending:
        name = pending.pop()
        if name in macros and name not in found and name not in STANDARD:
            found[name] = macros[name]
            pending += re.findall(r'\\([A-Za-z]+)', macros[name])
    environments = {name for name in re.findall(r'\\begin\s*\{([^{}]+)\}', text) if name in theorems}
    return [found[name] for name in sorted(found)] + [theorems[name] for name in sorted(environments)]


def credits(entry):
    """Authors and title of a rendered BibTeX entry, as plain text."""
    _, fields = refs._entry_fields(entry)
    value = {name: field['value'] for name, field in fields.items()}
    names = []
    for name in refs._split_names(value.get('author') or value.get('editor', 'Unknown author')):
        last, _, given = name.partition(',')
        names.append((given.strip() + ' ' + last.strip()).strip())
    title = re.sub(r'(?<!\\)[{}]', '', value.get('title', 'Untitled'))
    return ', '.join(names), title


def header(record, entry, source):
    authors, title = credits(entry)
    lines = [f'Statements quoted from: {authors}, "{title}".']
    if record.get('arxiv'):
        lines.append(f"Version: arXiv:{record['arxiv']}, https://arxiv.org/abs/{record['arxiv']}")
    if record.get('doi'):
        lines.append('DOI: ' + record['doi'])
    lines += ['',
              'Copyright in the quoted text remains with its authors; the licences of this repository do',
              'not cover it. Only statements cited in the manuscript are quoted, without their proofs, so',
              'that a reader can check each citation. Please read and cite the paper itself.', '']
    if source.get('sha256'):
        lines.append('SHA-256 of the source archive: ' + source['sha256'])
    lines += ['Above each statement stand its file and lines in the source of that version.',
              'Generated by scripts/cited_excerpts.py; do not edit.']
    return [('% ' + line).rstrip() for line in lines]


def quotation_file(full, record, entry, source, records):
    directory = full / 'references' / record['key']
    records = sorted(records, key=lambda r: (r['file'], r['start_line'], -r['end_line'], r['source_label']))
    blocks, spans, texts = [], [], {}
    for r in records:
        if r['environment'] and not r['virtual'] and any(
                r['file'] == f and a <= r['start_line'] and r['end_line'] <= b
                and '\\label{' + r['source_label'] + '}' in quoted for f, a, b, quoted in spans):
            continue  # It stands inside a statement that is already quoted.
        if r['file'] not in texts:
            texts[r['file']], _ = source_text(full / r['file'])
        body, quoted = statement(r, texts[r['file']])
        if quoted:
            spans.append((r['file'], r['start_line'], r['end_line'], body))
        lines = f"{r['start_line']}-{r['end_line']}" if r['end_line'] > r['start_line'] else str(r['line'])
        blocks.append(f"% {Path(*Path(r['file']).parts[2:]).as_posix()}, "
                      f"{'lines' if '-' in lines else 'line'} {lines}\n{body}\n")
    files = {Path(*Path(r['file']).parts[2:]).as_posix() for r in records}
    definitions = used_definitions('\n'.join(blocks), *paper_definitions(directory, files))
    head = header(record, entry, source)
    if definitions:
        head += ['%', "% The paper's own definitions of the macros used below:"] + ['%   ' + d for d in definitions]
    return '\n'.join(head) + '\n\n' + '\n'.join(blocks)


def facts(path):
    data = path.read_bytes()
    result = {'sha256': refs.sha(data), 'lines': len(data.splitlines())}
    if path.suffix.lower() == '.pdf':
        output = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, check=True).stdout
        result['pages'] = int(re.search(r'(?m)^Pages:\s+(\d+)', output)[1])
    return result


def cited_sources(graph, files):
    """Cited works, quoted labels and cited files, read off the graph for the given files."""
    works, targets = set(), set()
    for citation in graph.citations:
        if citation['file'] in files:
            works.update(citation['keys'])
            targets.update(citation['targets'])
    for occurrence in graph.occurrences:
        if occurrence['file'] in files and graph.resolve_id(occurrence['target']) in graph.source_labels:
            targets.add(graph.resolve_id(occurrence['target']))
    records, payload = defaultdict(dict), defaultdict(set)
    for target in targets:
        node = graph.source_labels[target][0]
        key = node.get('bib_key')
        if not key:
            continue  # A registered background document, outside references/.
        works.add(key)
        if target.startswith('tag:'):
            continue
        payload[key].add(Path(*Path(node['file']).parts[2:]).as_posix())
        if not target.startswith('loc:'):
            records[key][target] = node
    return works, records, payload


def public_record(record):
    return {k: record[k] for k in ('id', 'key', 'doi', 'non_doi', 'arxiv', 'edition') if k in record}


def write_work(full, target, record, entry, records, files):
    origin = full / 'references' / record['key']
    metadata = target / 'metadata'
    metadata.mkdir(parents=True)
    source = json.loads((origin / 'metadata/source.json').read_text())
    for name in ('doi.json', 'doi-response.bib', 'non-doi.json', 'non-doi.bib'):
        if (origin / 'metadata' / name).is_file():
            shutil.copyfile(origin / 'metadata' / name, metadata / name)
    corrections = refs.load_corrections(origin)
    if corrections:
        for item in corrections:
            item['authority'] = 'Provider metadata may be corrected where it is wrong, with recorded evidence.'
        refs.write_json(target / refs.CORRECTIONS, {'schema_version': 1, 'corrections': corrections})
    if source.get('kind') == 'web-resource':
        # An online book with permanent tags: keep the list of tags, not their titles.
        index = json.loads((origin / 'tags.json').read_text())
        index['tags'] = {tag: {k: entry[k] for k in ('kind', 'number', 'retired') if k in entry}
                         for tag, entry in index['tags'].items()}
        (target / 'tags.json').write_text(json.dumps(index, separators=(',', ':'), sort_keys=True)
                                          .replace('},', '},\n') + '\n')
        source = {k: source[k] for k in ('kind', 'url', 'retrieved_on') if k in source}
        source['files'] = {'tags.json': refs.sha((target / 'tags.json').read_bytes())}
        refs.write_json(metadata / 'source.json', source)
        if records or files:
            raise ValueError(f"{record['key']}: an online resource is cited by tag only")
        return
    public = {'kind': 'not-redistributed'}
    if record.get('arxiv'):
        public.update(arxiv=record['arxiv'], url='https://arxiv.org/abs/' + record['arxiv'])
        if source.get('sha256'):
            public['sha256'] = source['sha256']
    refs.write_json(metadata / 'source.json', public)
    payload = {name: facts(origin / name) for name in sorted(files)}
    if public.get('sha256'):
        archive = origin / 'metadata/source.archive'
        if refs.sha(archive.read_bytes()) != public['sha256']:
            raise ValueError(f"{record['key']}: source archive differs from its recorded hash")
        payload['metadata/source.archive'] = {'sha256': public['sha256']}
    refs.write_json(metadata / 'payload.json', payload)
    if records:
        (target / 'cited.tex').write_text(quotation_file(full, record, entry, public, records), encoding='utf-8')


def write_references(full, output):
    full, output = Path(full).resolve(), Path(output).resolve()
    destination = output / 'references'
    if destination.exists():
        raise ValueError(f'{destination} already exists')
    graph = Graph(full)
    if graph.errors:
        raise ValueError('the full checkout has structural errors:\n' + '\n'.join(graph.errors))
    files = {file for file in graph.files if file.endswith('.tex')
             and (file.startswith('draft/') or '/audit/' in file) and file != DRAFT_EXPORT}
    works, records, payload = cited_sources(graph, files)
    catalogue = json.loads((full / 'references/catalog.json').read_text())['records']
    chosen = [r for r in catalogue if r['key'] in works]
    missing = works - {r['key'] for r in chosen}
    if missing:
        raise ValueError('cited works missing from the catalogue: ' + ', '.join(sorted(missing)))
    papers = {r['id']: full / 'references' / r['key'] for r in chosen}
    for r in chosen:
        paper = papers[r['id']]
        entry = refs.canonical_bib(refs._raw_bib_path(paper, r).read_bytes(), r['key'], refs.load_corrections(paper))
        write_work(full, destination / r['key'], public_record(r), entry,
                   records[r['key']].values(), payload[r['key']])
    chosen = sorted((public_record(r) for r in chosen), key=refs.record_sort_key)
    _, bibliography = refs.bibliography(chosen, papers, excerpt=True)
    (destination / 'references.bib').write_text(bibliography, encoding='utf-8')
    refs.write_json(destination / 'catalog.json', {'schema_version': 1, 'corpus': 'excerpt', 'records': chosen})
    # Authored audits come along when OUTPUT gets them from elsewhere; they are not locked.
    refs.write_json(destination / 'lock.json', {'schema_version': 1, 'records': [
        {'id': r['id'], 'record': r, 'files': refs.manifest(destination / r['key'])} for r in chosen]})
    return {'works': len(chosen), 'quoted works': sum(bool(v) for v in records.values()),
            'cited labels': sum(len(v) for v in records.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('full', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(write_references(args.full, args.output)))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f'error: {error}')


if __name__ == '__main__':
    main()
