#!/usr/bin/env python3
"""Acquire pinned papers, retain DOI evidence, and maintain real alpha.bst keys."""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import datetime
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
from bibtex_utils import bibtex_transport, compute_alpha_labels, safe_alpha_key

ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r'(@[A-Za-z]+\s*[{(])\s*([^,\s]+)(,)')
ARXIV = re.compile(r'(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*(?:\.[A-Z]{2})?/\d{7})v[1-9]\d*\Z')
NON_DOI_ID = re.compile(r'[a-z0-9][a-z0-9._-]*\Z')
NON_DOI_META_REQUIRED = frozenset({'non_doi', 'url', 'edition', 'retrieved_on', 'sha256'})
NON_DOI_META_OPTIONAL = frozenset({'notes'})
MAX_BYTES = 100 * 1024 * 1024
MAX_EXPANDED = 500 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n').encode()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def normalize_doi(doi):
    doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', doi.strip(), flags=re.I)
    doi = re.sub(r'^doi:\s*', '', doi, flags=re.I).lower()
    if not re.fullmatch(r'10\.\d{4,9}/\S+', doi) or any(c in doi for c in '{}<>'):
        raise ValueError('expected a DOI such as 10.1000/example')
    return doi


def normalize_non_doi(identifier):
    if not isinstance(identifier, str):
        raise ValueError('expected a non-DOI identifier string')
    value = identifier.strip().lower()
    if not NON_DOI_ID.fullmatch(value):
        raise ValueError('expected a non-DOI identifier such as kerodon or hatcher-at-2002')
    return value


def _validate_https_url(url, label='URL'):
    if not isinstance(url, str) or not url.strip():
        raise ValueError(f'{label} must be a non-empty HTTPS URL')
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != 'https' or not parsed.netloc:
        raise ValueError(f'{label} must be an HTTPS URL')
    return url


def _validate_iso_date(value, label='retrieved_on'):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(f'{label} must be an ISO date YYYY-MM-DD')
    return value


def is_non_doi(record):
    return 'non_doi' in record


def record_identity(record):
    if is_non_doi(record):
        if 'doi' in record:
            raise ValueError('record cannot have both doi and non_doi')
        non_doi = normalize_non_doi(record['non_doi'])
        if record['non_doi'] != non_doi:
            raise ValueError(f'non_doi identifier must be normalized: {record["non_doi"]!r}')
        return 'r' + sha(('non-doi:' + non_doi).encode())[:16]
    if 'doi' not in record or not isinstance(record['doi'], str):
        raise ValueError('record requires either doi or non_doi')
    return 'r' + sha(record['doi'].encode())[:16]


def record_sort_key(record):
    return (1, record['non_doi']) if is_non_doi(record) else (0, record['doi'])


def record_ref_id(record):
    return 'non-doi:' + record['non_doi'] if is_non_doi(record) else record['doi']


def _raw_bib_path(paper, record):
    return paper / ('metadata/non-doi.bib' if is_non_doi(record) else 'metadata/doi-response.bib')


def download(url, accept=None):
    if urllib.parse.urlparse(url).scheme != 'https':
        raise ValueError('downloads require an HTTPS URL')
    headers = {'User-Agent': 'semantex/1.0 (single-paper acquisition)'}
    if accept:
        headers['Accept'] = accept
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        if urllib.parse.urlparse(response.geturl()).scheme != 'https':
            raise ValueError('download redirected away from HTTPS')
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('download exceeds 100 MiB limit')
        return data, {'requested_url': url, 'resolved_url': response.geturl(),
                      'content_type': response.headers.get('Content-Type', ''), 'sha256': sha(data)}


PROPER_TITLE_TOKENS = (
    (r'(?<!\{)\bPL\b', '{PL}'),
    (r'(?<!\{)\bBO\b', '{BO}'),
    (r'(?<!\{)\bHEP\b', '{HEP}'),
    (r'(?<!\{)\bSO\(3\)', '{SO(3)}'),
    (r'(?<!\{)\b(I|II|III)\b', r'{\1}'),
    (r'(?<!\{)\bBoardman--Vogt\b', '{B}oardman--{V}ogt'),
    (r'(?<!\{)\bEilenberg-Zilber\b', '{E}ilenberg-{Z}ilber'),
    (r'(?<!\{)\bGaitsgory-Rozenblyum\b', '{G}aitsgory-{R}ozenblyum'),
    (r'(?<!\{)\bM\. Weiss\b', '{M}. {W}eiss'),
    (r'(?<!\{)\bm\. weiss\b', '{M}. {W}eiss'),
    (r'(?<!\{)\bSerre\b', '{S}erre'),
    (r'(?<!\{)\bserre\b', '{S}erre'),
    (r'(?<!\{)\bSegal\b', '{S}egal'),
    (r'(?<!\{)\bKan\b', '{K}an'),
    (r'(?<!\{)\bWhitehead\b', '{W}hitehead'),
    (r'(?<!\{)\bReedy\b', '{R}eedy'),
    (r'(?<!\{)\bMackey\b', '{M}ackey'),
    (r'(?<!\{)\bSimpson\b', '{S}impson'),
    (r'(?<!\{)\bHurwitz\b', '{H}urwitz'),
    (r'(?<!\{)\bKirbyfest\b', '{K}irbyfest'),
    (r'(?<!\{)\bKontsevich\b', '{K}ontsevich'),
    (r'(?<!\{)\bSoibelman\b', '{S}oibelman'),
    (r'(?<!\{)\bSoergel\b', '{S}oergel'),
    (r'(?<!\{)\bGray\b', '{G}ray'),
    (r'(?<!\{)\bEuclidean\b', '{E}uclidean'),
    (r'(?<!\{)\bRham\b', '{R}ham'),
    (r'(?<!\{)\bK-(?=[Tt]heory|[Hh]omology)', '{K}-'),
    (r'(?<!\{)\bConduch(?=\\|\{\\?[\\\'])', '{C}onduch'),
    (r'(?<!\{)\bM(?=\{\\\"\{o\}\})', '{M}'),
    (r'(?<!\{)\bBruhat\b', '{B}ruhat'),
    (r'(?<!\{)\bGrassmannian\b', '{G}rassmannian'),
    (r'(?<!\{)\bGysin\b', '{G}ysin'),
    (r'(?<!\{)\bMorita\b', '{M}orita'),
    (r'(?<!\{)\bYoneda\b', '{Y}oneda'),
    (r'(?<!\{)\bEulerian\b', '{E}ulerian'),
    # German nouns keep their capital under alpha.bst sentence casing.
    (r'(?<!\{)\bHomotopieerweiterungseigenschaft\b', '{H}omotopieerweiterungseigenschaft'),
    (r'(?<!\{)\bEigenschaft\b', '{E}igenschaft'),
)

MONTH_NAMES = ('january', 'february', 'march', 'april', 'may', 'june', 'july',
               'august', 'september', 'october', 'november', 'december')
# Provider month spellings -> standard BibTeX month macros (rendered as full names).
MONTH_FORMS = {**{m: m[:3] for m in MONTH_NAMES}, **{m[:3]: m[:3] for m in MONTH_NAMES}, 'sept': 'sep'}
NAME_FIELDS = ('author', 'editor')
VENUE_FIELDS = ('journal', 'booktitle', 'series')
# Capitals-only provider names (BRYANT, MILITON, RAPTIS) -> Bryant, Militon, Raptis.
# After changing this, run `sync --apply-rekeys`: citation keys depend on the names.
NORMALIZE_CAPITALS_NAMES = True
CORRECTIONS = 'metadata/corrections.json'
CORRECTION_KEYS = {'field', 'provider', 'value', 'reason', 'evidence', 'recorded', 'authority'}

JOURNAL_SMALL_WORDS = frozenset({
    'a', 'an', 'and', 'as', 'at', 'by', 'de', 'des', 'du', 'et',
    'for', 'in', 'its', 'la', 'le', 'les', 'of', 'on', 'or', 'the',
    'to', 'und', 'von',
})


def _is_escaped(text, idx):
    backslashes = 0
    pos = idx - 1
    while pos >= 0 and text[pos] == '\\':
        backslashes += 1
        pos -= 1
    return (backslashes % 2) == 1


def _parse_bib_entry(text):
    match = ENTRY.match(text)
    if not match:
        return None
    open_delim = match.group(1)[-1]
    close_delim = '}' if open_delim == '{' else ')'
    type_match = re.match(r'@([A-Za-z]+)', text)
    if not type_match:
        return None
    fields = []
    idx = match.end(3)
    n = len(text)
    while idx < n:
        while idx < n and text[idx].isspace():
            idx += 1
        if idx >= n or text[idx] == close_delim:
            return {
                'type': type_match.group(1).lower(),
                'type_span': type_match.span(1),
                'close_idx': idx,
                'fields': fields,
            }
        name_match = re.match(r'([A-Za-z][A-Za-z0-9_-]*)\s*=\s*', text[idx:])
        if not name_match:
            return None
        field_start = idx
        name_start = idx
        name_end = idx + len(name_match.group(1))
        name = name_match.group(1).lower()
        idx += name_match.end()
        if idx >= n:
            return None
        if text[idx] == '{':
            val_start = idx + 1
            depth = 1
            idx += 1
            while idx < n and depth > 0:
                if text[idx] == '{' and not _is_escaped(text, idx):
                    depth += 1
                elif text[idx] == '}' and not _is_escaped(text, idx):
                    depth -= 1
                idx += 1
            if depth != 0:
                return None
            val_end = idx - 1
            field_end = idx
        elif text[idx] == '"':
            val_start = idx + 1
            idx += 1
            while idx < n:
                if text[idx] == '"' and not _is_escaped(text, idx):
                    break
                idx += 1
            if idx >= n:
                return None
            val_end = idx
            idx += 1
            field_end = idx
        else:
            val_start = idx
            while idx < n and text[idx] not in {',', close_delim} and not text[idx].isspace():
                idx += 1
            val_end = idx
            field_end = idx
        while idx < n and text[idx].isspace():
            idx += 1
        comma_idx = None
        if idx < n and text[idx] == ',':
            comma_idx = idx
            idx += 1
        fields.append({
            'name': name,
            'name_span': (name_start, name_end),
            'val_span': (val_start, val_end),
            'value': text[val_start:val_end],
            'span': (field_start, field_end),
            'comma_idx': comma_idx,
        })
    return None


def _titlecase_allcaps_journal(body):
    letters = [c for c in body if c.isalpha()]
    if len(letters) <= 4 or not all(c.isupper() for c in letters):
        return body
    first = True

    def repl(match):
        nonlocal first
        word = match.group(0)
        lower = word.lower()
        if not first and lower in JOURNAL_SMALL_WORDS:
            return lower
        first = False
        return word[0].upper() + lower[1:]

    return re.sub(r'[A-Za-z]+', repl, body)


def protect_bib_title(text):
    match = re.search(r'\btitle\s*=\s*\{', text, flags=re.I)
    if not match:
        return text
    start = match.end()
    depth, idx = 1, start
    while idx < len(text) and depth > 0:
        if text[idx] == '{' and (idx == 0 or text[idx - 1] != '\\'):
            depth += 1
        elif text[idx] == '}' and (idx == 0 or text[idx - 1] != '\\'):
            depth -= 1
        idx += 1
    if depth != 0:
        return text
    end = idx - 1
    body = text[start:end]
    letters = [c for c in body if c.isalpha()]
    if len(letters) > 4 and all(c.isupper() for c in letters):
        body = body[0].upper() + body[1:].lower()
    for pattern, repl in PROPER_TITLE_TOKENS:
        body = re.sub(pattern, repl, body)
    return text[:start] + body + text[end:]


def _entry_fields(text):
    parsed = _parse_bib_entry(text)
    if not parsed:
        raise ValueError('cannot parse BibTeX entry for normalization')
    return parsed, {f['name']: f for f in parsed['fields']}


def _value_span(text, field):
    """Span of a field value including its delimiters, so a bare macro can replace it."""
    s, e = field['val_span']
    if s > 0 and text[s - 1] in '{"' and e < len(text) and text[e] in '}"':
        return s - 1, e + 1
    return s, e


def _set_field(text, name, value, *, bare=False):
    _, fields = _entry_fields(text)
    field = fields[name]
    if bare:
        s, e = _value_span(text, field)
    else:
        s, e = field['val_span']
    return text[:s] + value + text[e:]


def _rename_field(text, old, new):
    _, fields = _entry_fields(text)
    s, e = fields[old]['name_span']
    return text[:s] + new + text[e:]


def _set_type(text, entry_type):
    parsed, _ = _entry_fields(text)
    s, e = parsed['type_span']
    return text[:s] + entry_type + text[e:]


def _remove_field(text, name):
    parsed, fields = _entry_fields(text)
    field = fields[name]
    idx_in_fields = parsed['fields'].index(field)
    if field['comma_idx'] is not None:
        end = field['comma_idx'] + 1
        while end < len(text) and text[end] in ' \t':
            end += 1
        if end < len(text) and text[end] == '\n' and (
            field['span'][0] == 0 or text[field['span'][0] - 1] in ' \t\n'
        ):
            start = field['span'][0]
            while start > 0 and text[start - 1] in ' \t':
                start -= 1
            return text[:start] + text[end + 1:]
        return text[:field['span'][0]] + text[end:]
    if idx_in_fields > 0 and parsed['fields'][idx_in_fields - 1]['comma_idx'] is not None:
        prev_comma = parsed['fields'][idx_in_fields - 1]['comma_idx']
        return text[:prev_comma] + text[field['span'][1]:]
    return text[:field['span'][0]] + text[field['span'][1]:]


def _append_field(text, name, value):
    parsed, _ = _entry_fields(text)
    last = parsed['fields'][-1]
    insert_pos = last['comma_idx'] + 1 if last['comma_idx'] is not None else last['span'][1]
    comma = '' if last['comma_idx'] is not None else ','
    if '\n' in text[:parsed['close_idx']]:
        line_start = text.rfind('\n', 0, last['span'][0]) + 1
        indent = re.match(r'[ \t]*', text[line_start:last['span'][0]]).group(0)
        return text[:insert_pos] + f'{comma}\n{indent}{name} = {{{value}}}' + text[insert_pos:]
    return text[:insert_pos] + f'{comma} {name}={{{value}}}' + text[insert_pos:]


def _depths(value):
    """Brace depth before each character of a BibTeX value."""
    depths, depth = [], 0
    for idx, char in enumerate(value):
        if char == '}' and not _is_escaped(value, idx):
            depth -= 1
        depths.append(depth)
        if char == '{' and not _is_escaped(value, idx):
            depth += 1
    return depths


def _protect_inline_math(value):
    """Brace top-level $...$ so alpha.bst sentence casing cannot lowercase math (e.g. \\Theta)."""
    depths = _depths(value)
    out, idx = [], 0
    while idx < len(value):
        if value[idx] == '$' and depths[idx] == 0 and not _is_escaped(value, idx):
            end = idx + 1
            while end < len(value) and not (value[end] == '$' and depths[end] == 0 and not _is_escaped(value, end)):
                end += 1
            if end >= len(value):
                raise ValueError('unbalanced inline math in title: ' + value)
            out.append('{' + value[idx:end + 1] + '}')
            idx = end + 1
        else:
            out.append(value[idx])
            idx += 1
    return ''.join(out)


def _protect_sentence_starts(value):
    """Keep the capital of a word opening a new sentence or numbered part inside a title."""
    depths = _depths(value)
    marks = [m.start(1) for m in re.finditer(r'(?<=[a-z}]\.\s)([A-Z])', value) if depths[m.start(1)] == 0]
    for pos in reversed(marks):
        value = value[:pos] + '{' + value[pos] + '}' + value[pos + 1:]
    return value


def _title_value(value):
    value = _protect_inline_math(value)
    # A provider en dash joining a symbol to a word is a hyphen (``∞--categories'').
    value = re.sub(r'(\$\}|\}\})--(?=[a-z])', r'\1-', value)
    return _protect_sentence_starts(value)


def _letters(word):
    return re.sub(r'\\[A-Za-z]+|[^A-Za-z]', '', word)


def _titlecase_word(word):
    """CAPITALS -> Capitals, leaving TeX control words such as \\'{E} intact."""
    first = True

    def letter(match):
        nonlocal first
        char = match.group(0)
        if first:
            first = False
            return char.upper()
        return char.lower()

    return ''.join(part if part.startswith('\\') else re.sub(r'[A-Za-z]', letter, part)
                   for part in re.split(r'(\\[A-Za-z]+)', word))


def _split_names(value):
    names, start, depths = [], 0, _depths(value)
    for match in re.finditer(r'\s+and\s+', value):
        if depths[match.start()] == 0:
            names.append(value[start:match.start()])
            start = match.end()
    names.append(value[start:])
    return [n.strip() for n in names]


def _normalize_name(name):
    if not name or (name.startswith('{') and name.endswith('}')):
        return name
    words = name.split()
    letters = _letters(name)
    # Provider names typed entirely in capitals (``MILITON, E.'') -> ``Militon, E.''.
    if NORMALIZE_CAPITALS_NAMES and letters.isupper() and any(len(_letters(w)) > 1 for w in words):
        words = ['-'.join(_titlecase_word(p) if len(_letters(p)) > 1 else p for p in w.split('-')) for w in words]
        name = ' '.join(words)
    depths = _depths(name)
    commas = [i for i, c in enumerate(name) if c == ',' and depths[i] == 0]
    if not commas:
        # ``First Last'' -> ``Last, First'' when BibTeX would parse it identically
        # (no lowercase von particles, no braces).
        plain = re.sub(r'\{\\[^{}]*(?:\{[^{}]*\})?\}', 'x', name)
        if len(words) > 1 and '{' not in plain and all(_letters(w)[:1].isupper() for w in words):
            name = words[-1] + ', ' + ' '.join(words[:-1])
            commas = [name.index(',')]
        else:
            return name
    head, given = name[:commas[-1] + 1], name[commas[-1] + 1:]
    tokens = []
    for token in given.split():
        if re.fullmatch(r'[A-Z]', token):
            token += '.'
        elif re.fullmatch(r'(?:[A-Z]\.){2,}', token):
            token = ' '.join(c + '.' for c in token[::2])
        tokens.append(token)
    return head + ' ' + ' '.join(tokens) if tokens else head


def _normalize_names(value):
    return ' and '.join(_normalize_name(n) for n in _split_names(value))


def _titlecase_venue(value):
    """Journal, series and proceedings names in title case, small words lowercase."""
    value = _titlecase_allcaps_journal(value)
    out, first = [], True
    for token in re.split(r'(\s+)', value):
        if not token or token.isspace():
            out.append(token)
            continue
        core = _letters(token).lower()
        if (token[0].islower() and not re.match(r"[a-z]'", token)
                and (first or core not in JOURNAL_SMALL_WORDS)):
            token = token[0].upper() + token[1:]
        if core:
            first = False
        out.append(token)
    return ''.join(out)


def _normalize_pages(value):
    match = re.fullmatch(r'\s*(\S+?)\s*(?:-{1,3})\s*(\S+)\s*', value)
    if not match:
        return value.strip()
    first, last = match.groups()
    return first if first == last else first + '--' + last


def _normalize_month(value):
    macro = MONTH_FORMS.get(value.strip().rstrip('.').lower())
    if macro is None:
        raise ValueError(f'unsupported provider month {value!r}; record a correction')
    return macro


def normalize_bib_entry(text):
    """Apply deterministic presentation normalizations for uniform alpha.bst rendering.

    Rules: one-line field values; ``Last, First'' names
    with dotted initials and no all-capitals names; title-case venue names; book
    series and proceedings venues in the fields alpha.bst prints; brace-protected
    title math, sentence starts and proper nouns; ``a--b'' page ranges; BibTeX month
    macros; ``howpublished = {arXiv:ID}'' for arXiv records.
    """
    parsed, fields = _entry_fields(text)

    # Provider line breaks inside a value are layout, not content.
    for name, field in fields.items():
        if '\n' in field['value']:
            value = re.sub(r'\s*\n\s*(?=-)', '', field['value'])
            text = _set_field(text, name, re.sub(r'\s*\n\s*', ' ', value))
    parsed, fields = _entry_fields(text)

    for name in NAME_FIELDS:
        if name in fields:
            text = _set_field(text, name, _normalize_names(fields[name]['value']))
            parsed, fields = _entry_fields(text)

    if 'title' in fields:
        text = _set_field(text, 'title', _title_value(fields['title']['value']))
        parsed, fields = _entry_fields(text)

    # Promote @inbook with booktitle and no chapter to @incollection so alpha.bst prints booktitle.
    if parsed['type'] == 'inbook' and 'booktitle' in fields and 'chapter' not in fields:
        text = _set_type(text, 'incollection')
        parsed, fields = _entry_fields(text)

    # Promote @misc with journal and pages to @incollection and rename journal -> booktitle.
    if parsed['type'] == 'misc' and 'journal' in fields and 'pages' in fields:
        text = _set_type(_rename_field(text, 'journal', 'booktitle'), 'incollection')
        parsed, fields = _entry_fields(text)

    # Crossref files a book series (GTM, Universitext) as journal; alpha.bst prints series.
    if parsed['type'] == 'book' and 'journal' in fields and 'series' not in fields:
        text = _rename_field(text, 'journal', 'series')
        parsed, fields = _entry_fields(text)

    # A proceedings venue filed as journal is ignored by alpha.bst's @inproceedings.
    if parsed['type'] == 'inproceedings' and 'journal' in fields and 'booktitle' not in fields:
        text = _rename_field(text, 'journal', 'booktitle')
        parsed, fields = _entry_fields(text)

    # For @phdthesis with publisher and no school, rename publisher -> school.
    if parsed['type'] == 'phdthesis' and 'publisher' in fields and 'school' not in fields:
        text = _rename_field(text, 'publisher', 'school')
        parsed, fields = _entry_fields(text)

    for name in VENUE_FIELDS:
        if name in fields:
            text = _set_field(text, name, _titlecase_venue(fields[name]['value']))
            parsed, fields = _entry_fields(text)

    if 'pages' in fields:
        text = _set_field(text, 'pages', _normalize_pages(fields['pages']['value']))
        parsed, fields = _entry_fields(text)

    if 'month' in fields:
        text = _set_field(text, 'month', _normalize_month(fields['month']['value']), bare=True)
        parsed, fields = _entry_fields(text)

    # Remove spurious Crossref number={0} fields.
    if 'number' in fields and fields['number']['value'].strip() == '0':
        text = _remove_field(text, 'number')
        parsed, fields = _entry_fields(text)

    # Emit howpublished = {arXiv:<id>} for arXiv preprints (including journal-less @article).
    if 'doi' in fields:
        arxiv_match = re.fullmatch(r'10\.48550/arxiv\.(.+)', fields['doi']['value'].strip(), flags=re.I)
        if arxiv_match:
            if parsed['type'] == 'article' and 'journal' not in fields:
                text = _set_type(text, 'misc')
                parsed, fields = _entry_fields(text)
            if parsed['type'] == 'misc' and 'howpublished' not in fields and parsed['fields']:
                raw_id = arxiv_match.group(1).strip()
                arxiv_id = re.sub(
                    r'^([A-Za-z-]+)(?:\.([A-Za-z]{2}))?/',
                    lambda m: m.group(1).lower() + ('.' + m.group(2).upper() if m.group(2) else '') + '/',
                    raw_id,
                )
                text = _append_field(text, 'howpublished', 'arXiv:' + arxiv_id)

    return text


def style_problems(text):
    """Post-render check that every entry is in the normalized form verify enforces."""
    problems = []
    starts = [m.start() for m in ENTRY.finditer(text)] + [len(text)]
    for begin, end in zip(starts, starts[1:]):
        entry = text[begin:end].rstrip()
        key = ENTRY.match(entry).group(2)
        parsed, fields = _entry_fields(entry)
        value = {name: field['value'] for name, field in fields.items()}
        checks = [(f'line break inside {name}', '\n' in v) for name, v in value.items()]
        checks += [(f'{name} {person!r} not in "Last, First" form with dotted initials and no capitals-only name',
                    _normalize_name(person) != person)
                   for name in NAME_FIELDS if name in value for person in _split_names(value[name])]
        checks += [(f'{name} not in title case', _titlecase_venue(value[name]) != value[name])
                   for name in VENUE_FIELDS if name in value]
        checks += [
            ('title has unprotected math or sentence start', 'title' in value and _title_value(value['title']) != value['title']),
            ('pages not an a--b range', 'pages' in value and _normalize_pages(value['pages']) != value['pages']),
            ('month not a BibTeX month macro', 'month' in fields and (
                value['month'] not in MONTH_FORMS.values() or entry[fields['month']['val_span'][0] - 1] in '{"')),
            ('@book venue filed as journal', parsed['type'] == 'book' and 'journal' in value),
            ('@inproceedings without booktitle', parsed['type'] == 'inproceedings' and 'booktitle' not in value),
        ]
        problems += [f'{key}: {message}' for message, failed in checks if failed]
    return problems


def load_corrections(paper):
    """Recorded corrections of factual errors in a retained DOI response."""
    path = Path(paper) / CORRECTIONS
    if not path.exists():
        return []
    data = json.loads(path.read_text())
    if data.get('schema_version') != 1 or not isinstance(data.get('corrections'), list) or not data['corrections']:
        raise ValueError(f'{path}: expected schema_version 1 and a non-empty corrections list')
    for item in data['corrections']:
        if set(item) != CORRECTION_KEYS:
            raise ValueError(f'{path}: each correction needs exactly {sorted(CORRECTION_KEYS)}')
        if not re.fullmatch(r'[a-z][a-z0-9_-]*', item['field']):
            raise ValueError(f'{path}: invalid field name {item["field"]!r}')
        if item['provider'] is None and item['value'] is None:
            raise ValueError(f'{path}: a correction must change something')
        if not (isinstance(item['reason'], str) and item['reason'].strip() and isinstance(item['authority'], str)
                and item['authority'].strip() and isinstance(item['evidence'], list) and item['evidence']
                and all(isinstance(e, str) and e.strip() for e in item['evidence'])
                and re.fullmatch(r'\d{4}-\d{2}-\d{2}', item['recorded'] or '')):
            raise ValueError(f'{path}: a correction needs a reason, evidence, authority and recorded date')
    return data['corrections']


def apply_corrections(text, corrections):
    """Replace, add or remove provider fields; each change must match the recorded provider value."""
    for item in corrections:
        _, fields = _entry_fields(text)
        name = item['field']
        if item['provider'] is None:
            if name in fields:
                raise ValueError(f'correction adds {name}, but the DOI response already has it')
        elif name not in fields or fields[name]['value'] != bibtex_transport(item['provider']):
            raise ValueError(f'correction of {name} no longer matches the retained DOI response')
        if item['value'] is None:
            text = _remove_field(text, name)
        elif name in fields:
            text = _set_field(text, name, bibtex_transport(item['value']))
        else:
            text = _append_field(text, name, bibtex_transport(item['value']))
    return text


def canonical_bib(data, key, corrections=()):
    text = bibtex_transport(data.decode('utf-8').strip())
    matches = list(ENTRY.finditer(text))
    if len(matches) != 1 or not text.startswith('@'):
        raise ValueError('DOI response must contain exactly one BibTeX entry')
    if re.search(r'@(?:string|preamble|comment)\b', text, re.I):
        raise ValueError('DOI response is not a bibliographic entry')
    match = matches[0]
    text = text[:match.start(2)] + key + text[match.end(2):]
    text = apply_corrections(text, corrections)
    text = protect_bib_title(text)
    text = normalize_bib_entry(text)
    return text + '\n'


def doi_metadata(root, doi):
    cache = root / 'build/doi-metadata' / sha(doi.encode())
    payload, provenance = cache.with_suffix('.bib'), cache.with_suffix('.json')
    if payload.exists() or provenance.exists():
        data = payload.read_bytes()
        info = json.loads(provenance.read_text())
        if info['doi'] != doi or info['sha256'] != sha(data):
            raise ValueError('DOI metadata cache mismatch; inspect before removing it')
    else:
        url = 'https://doi.org/' + urllib.parse.quote(doi, safe='/')
        data, info = download(url, 'application/x-bibtex; charset=utf-8')
        canonical_bib(data, 'probe')
        info['doi'] = doi
        payload.parent.mkdir(parents=True, exist_ok=True)
        payload.write_bytes(data)
        write_json(provenance, info)
    return data, info


def extract_payload(data, destination):
    """Extract regular files only, rejecting traversal, links and archive bombs."""
    if data.lstrip().lower().startswith((b'<!doctype html', b'<html')):
        raise ValueError('received HTML instead of source')
    try:
        archive = tarfile.open(fileobj=io.BytesIO(data), mode='r:*')
    except tarfile.ReadError:
        archive = None
    if archive is not None:
        with archive:
            members = archive.getmembers()
            if len(members) > 20000 or sum(m.size for m in members) > MAX_EXPANDED:
                raise ValueError('expanded archive exceeds limits')
            names = set()
            for m in members:
                pure = PurePosixPath(m.name)
                if (pure.is_absolute() or '..' in pure.parts or '\\' in m.name or
                        not (m.isfile() or m.isdir()) or
                        (pure.parts and pure.parts[0] in {'audit', 'metadata'}) or
                        (m.isfile() and (pure.as_posix() in names or pure.as_posix() == '.'))):
                    raise ValueError(f'unsafe archive member: {m.name!r}')
                names.add(pure.as_posix())
            for m in members:
                target = destination / m.name
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.extractfile(m).read())
        return 'tar'
    if data.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed:
            data = compressed.read(MAX_EXPANDED + 1)
        if len(data) > MAX_EXPANDED:
            raise ValueError('expanded gzip exceeds limits')
    if data.startswith(b'%PDF'):
        (destination / 'original.pdf').write_bytes(data)
        return 'pdf'
    if b'\\' not in data or b'\x00' in data:
        raise ValueError('unrecognized arXiv source payload; retain and inspect manually')
    (destination / 'source.tex').write_bytes(data)
    return 'single-tex'


def acquire_arxiv(identifier, destination):
    if not ARXIV.fullmatch(identifier):
        raise ValueError('pin an arXiv version, e.g. 2301.01234v2 or math/0301234v1')
    url = 'https://arxiv.org/src/' + urllib.parse.quote(identifier, safe='/')
    data, info = download(url)
    kind = extract_payload(data, destination)
    if not any(destination.rglob('*.tex')) and not any(destination.rglob('*.pdf')):
        raise ValueError('arXiv payload contains neither TeX nor PDF; inspect manually')
    info.update(arxiv=identifier, format=kind)
    (destination / 'metadata').mkdir(exist_ok=True)
    (destination / 'metadata/source.archive').write_bytes(data)
    write_json(destination / 'metadata/source.json', info)
    return info


def manifest(directory):
    result = {}
    for p in sorted(directory.rglob('*')):
        if p.is_symlink():
            raise ValueError(f'symlink in retained payload: {p}')
        # Audit notes and recorded corrections are authored, not retained evidence;
        # verify checks a correction's effect through the regenerated bibliography.
        relative = p.relative_to(directory)
        if p.is_file() and relative.parts[0] != 'audit' and relative.as_posix() != CORRECTIONS:
            result[relative.as_posix()] = sha(p.read_bytes())
    return result


def _validate_non_doi_bib(data):
    canonical_bib(data, 'probe')
    _, fields = _entry_fields(bibtex_transport(data.decode('utf-8').strip()))
    if 'doi' in fields:
        raise ValueError('non-DOI BibTeX entry must not declare a doi field')


def _validate_non_doi_meta(meta, non_doi, data):
    if not isinstance(meta, dict):
        raise ValueError('non-DOI metadata must be a JSON object')
    keys = set(meta)
    if not NON_DOI_META_REQUIRED <= keys or keys - NON_DOI_META_REQUIRED - NON_DOI_META_OPTIONAL:
        raise ValueError(f'non-DOI metadata requires {sorted(NON_DOI_META_REQUIRED)} '
                         f'(optional: {sorted(NON_DOI_META_OPTIONAL)})')
    if meta['non_doi'] != non_doi or meta['sha256'] != sha(data):
        raise ValueError('non-DOI provenance mismatch')
    _validate_https_url(meta['url'], 'non-DOI metadata url')
    if not isinstance(meta['edition'], str) or not meta['edition'].strip():
        raise ValueError('non-DOI metadata edition must be non-empty')
    _validate_iso_date(meta['retrieved_on'], 'non-DOI metadata retrieved_on')
    if 'notes' in meta and not isinstance(meta['notes'], str):
        raise ValueError('non-DOI metadata notes must be a string')


def _verify_retained_file(directory, name, expected):
    if not isinstance(name, str) or not name:
        raise ValueError('unsafe source acquisition path')
    relative = Path(name)
    if (relative.is_absolute() or '..' in relative.parts or relative.as_posix() != name
            or not relative.parts or relative.parts[0] in {'metadata', 'audit'}):
        raise ValueError('unsafe source acquisition path')
    target = directory / relative
    if target.is_symlink() or not target.is_file() or not target.resolve().is_relative_to(directory.resolve()):
        raise ValueError('source acquisition path escapes retained paper')
    if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('source acquisition hash mismatch')
    if expected != sha(target.read_bytes()):
        raise ValueError('source acquisition hash mismatch')


def excerpt_labels(records, labels):
    """Keep the keys of a corpus that was cut out of a larger one (catalog field "corpus": "excerpt").

    alpha.bst letters AB24a, AB24b depend on every work present, so a part of the corpus would lose
    them. An existing key stays when only that letter differs; a new work takes the next free letter."""
    def stem(key):
        return re.sub(r'(?<=\d)[a-z]$', '', key)
    result = {r['id']: r['key'] for r in records if stem(r['key']) == stem(labels[r['id']])}
    used = set(result.values())
    for r in records:
        if r['id'] not in result:
            label = labels[r['id']]
            free = [label] + [stem(label) + letter for letter in 'abcdefghijklmnopqrstuvwxyz']
            result[r['id']] = next(key for key in free if key not in used)
            used.add(result[r['id']])
    return result


def bibliography(records, papers, *, excerpt=False):
    by_id = {r['id']: r for r in records}

    def render(identity, key):
        paper = papers[identity]
        return canonical_bib(_raw_bib_path(paper, by_id[identity]).read_bytes(), key, load_corrections(paper))

    temporary = {r['id']: render(r['id'], r['id']) for r in records}
    labels = compute_alpha_labels(list(temporary.values())) if records else {}
    if excerpt:
        labels = excerpt_labels(records, labels)
    text = '\n'.join(render(r['id'], labels[r['id']]).rstrip() for r in records)
    problems = style_problems(text)
    if problems:
        raise ValueError('bibliography rendering is not uniform; extend the renderer or record a correction:\n  '
                         + '\n  '.join(problems))
    return labels, (text + '\n' if text else '% Add papers with scripts/references.py add.\n')


def verify(root, *, alpha=True):
    refs = root / 'references'
    catalog = json.loads((refs / 'catalog.json').read_text())
    lock = json.loads((refs / 'lock.json').read_text())
    if catalog.get('schema_version') != 1 or lock.get('schema_version') != 1:
        raise ValueError('unsupported reference schema')
    records = catalog['records']
    if len({r['id'] for r in records}) != len(records) or len({r['key'] for r in records}) != len(records):
        raise ValueError('duplicate reference ID or key')
    locked = {r['id']: r for r in lock['records']}
    if set(locked) != {r['id'] for r in records}:
        raise ValueError('catalog/lock mismatch')
    actual_dirs = {p.name for p in refs.iterdir() if p.is_dir()}
    if actual_dirs != {r['key'] for r in records}:
        raise ValueError('paper directories must match catalog keys exactly')
    for r in records:
        if not safe_alpha_key(r['key']) or r['id'] != record_identity(r):
            raise ValueError('invalid paper identity/key')
        saved = locked[r['id']]
        if saved['record'] != r or saved['files'] != manifest(refs / r['key']):
            raise ValueError(f"retained source or catalog changed: {r['key']}; restore locked bytes, never bless edits")
        directory = refs / r['key']
        if is_non_doi(r):
            if (directory / 'metadata/doi.json').exists() or (directory / 'metadata/doi-response.bib').exists():
                raise ValueError('non-DOI record must not contain DOI metadata files')
            meta = json.loads((directory / 'metadata/non-doi.json').read_text())
            data = (directory / 'metadata/non-doi.bib').read_bytes()
            _validate_non_doi_meta(meta, r['non_doi'], data)
            _validate_non_doi_bib(data)
        else:
            if (directory / 'metadata/non-doi.json').exists() or (directory / 'metadata/non-doi.bib').exists():
                raise ValueError('DOI record must not contain non-DOI metadata files')
            meta = json.loads((directory / 'metadata/doi.json').read_text())
            data = (directory / 'metadata/doi-response.bib').read_bytes()
            if meta['sha256'] != sha(data) or meta['doi'] != r['doi']:
                raise ValueError('DOI provenance mismatch')
        source = json.loads((directory / 'metadata/source.json').read_text())
        excerpt = directory / 'metadata/payload.json'
        if excerpt.is_file():
            # The paper is described and quoted (scripts/cited_excerpts.py), not redistributed.
            kept = {name for name in saved['files'] if not name.startswith(('metadata/', 'audit/'))}
            if kept - {'cited.tex', 'tags.json'}:
                raise ValueError(f"excerpted paper retains payload files: {r['key']}")
            described = json.loads(excerpt.read_text())
            if r.get('arxiv') and source.get('sha256') and \
                    described.get('metadata/source.archive', {}).get('sha256') != source['sha256']:
                raise ValueError('source acquisition hash mismatch')
        elif source.get('kind') == 'inherited-source-tree':
            # A migration may retain an exact, per-file-locked tree whose original
            # acquisition archive is unavailable. This is an explicit provenance
            # gap, never a fabricated archive hash or a fresh acquisition receipt.
            if not source.get('acquisition_gap') or not r.get('source_gap'):
                raise ValueError('inherited source tree requires an explicit acquisition gap')
            inherited = source.get('inherited_file_sha256')
            if not isinstance(inherited, dict) or not inherited:
                raise ValueError('inherited source tree requires original per-file hashes')
            payload = {name: digest for name, digest in saved['files'].items()
                       if not name.startswith(('metadata/', 'audit/'))}
            if not payload:
                raise ValueError('inherited source tree is empty')
            exclusions = set(source.get('excluded_files', []))
            # Imports may have additional provenance transcripts; every retained
            # file covered by the inherited lock must still match it exactly.
            matched = 0
            for name, expected in inherited.items():
                if name in exclusions:
                    continue
                if name not in payload:
                    raise ValueError('inherited source file missing without a recorded exclusion')
                if name in payload:
                    if payload[name] != expected:
                        raise ValueError('inherited source file hash mismatch')
                    matched += 1
            if not matched:
                raise ValueError('inherited source tree has no hash-matched original files')
        elif source.get('kind') == 'web-resource':
            _validate_https_url(source.get('url'), 'web-resource source url')
            if 'retrieved_on' in source:
                _validate_iso_date(source['retrieved_on'], 'web-resource retrieved_on')
            payload = {name: digest for name, digest in saved['files'].items()
                       if not name.startswith(('metadata/', 'audit/'))}
            if 'files' in source:
                pinned = source['files']
                if not isinstance(pinned, dict):
                    raise ValueError('web-resource files must be a map of relative path to sha256')
                for name, expected in pinned.items():
                    _verify_retained_file(directory, name, expected)
                if set(pinned) != set(payload):
                    raise ValueError('web-resource source files do not match retained payload')
            elif 'original_file' in source and 'sha256' in source:
                _verify_retained_file(directory, source['original_file'], source['sha256'])
                if set(payload) != {Path(source['original_file']).as_posix()}:
                    raise ValueError('web-resource source file does not match retained payload')
            else:
                raise ValueError('web-resource source requires a files map (or original_file and sha256)')
        elif source.get('kind') == 'metadata-only':
            if not source.get('acquisition_gap') or not r.get('source_gap'):
                raise ValueError('metadata-only source requires an explicit acquisition gap')
            payload = {name: digest for name, digest in saved['files'].items()
                       if not name.startswith(('metadata/', 'audit/'))}
            if payload:
                raise ValueError('metadata-only source must not contain retained payload files')
        else:
            original_name = ('metadata/source.archive' if r.get('arxiv')
                             else source.get('original_file', 'original.pdf'))
            relative = Path(original_name)
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('unsafe source acquisition path')
            original = directory / relative
            if not original.resolve().is_relative_to(directory.resolve()):
                raise ValueError('source acquisition path escapes retained paper')
            if not r.get('arxiv') and original.suffix.lower() != '.pdf':
                raise ValueError('PDF source acquisition path must identify a PDF')
            if source['sha256'] != sha(original.read_bytes()):
                raise ValueError('source acquisition hash mismatch')
            if 'extra_files' in source:
                extra_files = source['extra_files']
                if not isinstance(extra_files, dict):
                    raise ValueError('source extra_files must be a map of relative path to sha256')
                for name, expected in extra_files.items():
                    _verify_retained_file(directory, name, expected)
    if alpha:
        labels, text = bibliography(records, {r['id']: refs / r['key'] for r in records},
                                    excerpt=catalog.get('corpus') == 'excerpt')
        if any(labels[r['id']] != r['key'] for r in records):
            raise ValueError('alpha keys changed; run sync to inspect migration')
        if (refs / 'references.bib').read_text() != text:
            raise ValueError('bibliography differs from retained metadata')
    return records


def rewrite_tokens(content, mapping):
    if not mapping:
        return content
    # A key is a whole token: not inside a longer word, label or path component.
    token = re.compile(r'(?<![\w+.-])(' + '|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)) + r')(?![\w+])')
    return token.sub(lambda m: mapping[m[1]], content)


SF_DATALESS = 0x40000000  # macOS: contents offloaded by a file provider; reading blocks on download


def replacements(root, mapping, skipped=None):
    """Rewrite structured key/locator tokens simultaneously, including collision chains."""
    changes = {}
    if not mapping:
        return changes
    for base in ('draft', 'notes', 'agents', '.agents/skills', 'docs', 'workflow'):
        for p in (root / base).rglob('*'):
            if not p.is_file() or p.suffix not in {'.tex', '.md', '.json'} or p.is_symlink():
                continue
            if getattr(p.stat(), 'st_flags', 0) & SF_DATALESS:
                if skipped is not None:
                    skipped.append(p)
                continue
            old = p.read_text()
            new = rewrite_tokens(old, mapping)
            if new != old:
                changes[p] = (old, new)
    return changes


def _publish_references(refs, scratch, moves, updates):
    """Keep the corpus directory and untouched papers stable for file providers."""
    files = []
    for i, (path, data) in enumerate(updates.items()):
        backup = None
        if path.exists():
            if path.read_bytes() == data:
                continue
            backup = scratch / f'old-{i}'
            shutil.copy2(path, backup)
        staged = scratch / f'new-{i}'
        staged.write_bytes(data)
        if backup:
            shutil.copymode(backup, staged)
        files.append((path, staged, backup))

    with ExitStack() as rollback:
        # Rewrite locators at their original paths. Rollback reverses the moves
        # first so even a swap restores each audit to the right paper.
        for path, staged, backup in files:
            os.replace(staged, path)
            if backup:
                rollback.callback(os.replace, backup, path)
            else:
                rollback.callback(path.unlink)

        def move(source, target):
            if target.exists() or target.is_symlink():
                raise FileExistsError(target)
            os.rename(source, target)
            rollback.callback(os.rename, target, source)

        # Only changed keys move. Keep originals out of temporary storage
        # (which is cleaned automatically), even while breaking a rename cycle.
        for source, target, identity in moves:
            if source.parent == refs:
                move(source, refs / ('.rekey-' + identity))
        for source, target, identity in moves:
            if source.parent == refs:
                source = refs / ('.rekey-' + identity)
            move(source, target)
        rollback.pop_all()


def synchronize(root, new=None, *, apply_rekeys=False):
    build = root / 'build'
    build.mkdir(exist_ok=True)
    # Serialize the read/modify/write sequence, including the collision check.
    with (build / 'references.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with tempfile.TemporaryDirectory(prefix='references-', dir=build) as scratch:
            _synchronize_locked(root, Path(scratch), new, apply_rekeys)


def _synchronize_locked(root, scratch, new, apply_rekeys):
    refs = root / 'references'
    records = verify(root, alpha=False)
    corpus = json.loads((refs / 'catalog.json').read_text()).get('corpus')
    papers = {r['id']: refs / r['key'] for r in records}
    if new:
        record, paper = new
        if record['id'] != record_identity(record):
            raise ValueError('invalid paper identity')
        if is_non_doi(record):
            if any(r.get('non_doi') == record['non_doi'] for r in records):
                raise ValueError('non-DOI record already retained; version changes require a deliberate migration')
        else:
            if any(r.get('doi') == record['doi'] for r in records):
                raise ValueError('DOI already retained; version changes require a deliberate migration')
        papers[record['id']] = shutil.copytree(paper, scratch / 'incoming')
        records.append(record.copy())
    records.sort(key=record_sort_key)
    labels, text = bibliography(records, papers, excerpt=corpus == 'excerpt')
    existing = {r['key']: labels[r['id']] for r in records
                if papers[r['id']].parent == refs and r['key'] != labels[r['id']]}
    if existing and not apply_rekeys:
        raise ValueError('alpha collision changes existing keys: ' + json.dumps(existing) +
                         '; rerun with --apply-rekeys to migrate tracked locators; inspect git diff afterwards')
    offloaded = []
    changes = replacements(root, existing, offloaded)
    updates = {path: content.encode() for path, (_, content) in changes.items()}
    if existing:
        # Migrate cross-paper audit links and corpus guides, never the retained payload.
        authored = list(refs.glob('*.md')) + [refs / 'gaps.json']
        for paper in papers.values():
            authored += [p for p in (paper / 'audit').rglob('*') if p.suffix in {'.md', '.tex', '.json'}]
            authored.append(paper / CORRECTIONS)
        for path in authored:
            if path.is_file():
                content = path.read_text()
                updated = rewrite_tokens(content, existing)
                if updated != content:
                    updates[path] = updated.encode()
    moves = []
    for r in records:
        identity = r['id']
        r['key'] = labels[identity]
        if papers[identity] != refs / r['key']:
            moves.append((papers[identity], refs / r['key'], identity))
        if 'relevance' in r:
            r['relevance'] = rewrite_tokens(r['relevance'], existing)
    updates[refs / 'references.bib'] = text.encode()
    updates[refs / 'catalog.json'] = json_bytes(
        {'schema_version': 1, **({'corpus': corpus} if corpus else {}), 'records': records})
    updates[refs / 'lock.json'] = json_bytes({'schema_version': 1, 'records': [
        {'id': r['id'], 'record': r, 'files': manifest(papers[r['id']])} for r in records]})
    _publish_references(refs, scratch, moves, updates)
    report = {'keys': {record_ref_id(r): r['key'] for r in records}, 'migrated_keys': existing,
              'updated_locators': [p.relative_to(root).as_posix() for p in changes]}
    if offloaded:
        # Not rewritten: check them with `git show HEAD:PATH` for the migrated keys.
        report['skipped_offloaded_files'] = [p.relative_to(root).as_posix() for p in offloaded]
    case_only = {old: new for old, new in existing.items() if old.lower() == new.lower()}
    if case_only:
        # On a case-insensitive checkout git does not see a case-only directory rename.
        report['case_only_renames_need_git_index_update'] = [
            f'git rm -r -q --cached references/{old} && git add references/{new}' for old, new in case_only.items()]
    print(json.dumps(report, indent=2, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='command', required=True)
    doi = sub.add_parser('doi', help='DOI-derived BibTeX; response is cached and hash checked')
    doi.add_argument('doi')
    doi.add_argument('--key', default='doi_record')
    alpha = sub.add_parser('alpha', help='compute actual alpha.bst labels for a BibTeX file')
    alpha.add_argument('bib', type=Path)
    arxiv = sub.add_parser('arxiv', help='download exact pinned arXiv source into a NEW directory')
    arxiv.add_argument('identifier')
    arxiv.add_argument('--dest', type=Path, required=True)
    add = sub.add_parser('add', help='retain one relevant paper and synchronize the corpus')
    add.add_argument('--doi')
    source = add.add_mutually_exclusive_group(required=True)
    source.add_argument('--arxiv')
    source.add_argument('--pdf', help='HTTPS PDF URL when TeX is unavailable')
    source.add_argument('--local-pdf', type=Path)
    source.add_argument('--metadata-only', action='store_true', help='retain DOI metadata only (background monograph; requires --reason)')
    add.add_argument('--reason', help='why no TeX is available (required for PDF fallback or metadata-only)')
    add.add_argument('--relevance', required=True)
    add.add_argument('--apply-rekeys', action='store_true')
    add_non_doi = sub.add_parser('add-non-doi', help='retain a pinned non-DOI manuscript/book/web resource and synchronize')
    add_non_doi.add_argument('--non-doi-id', required=True, help='stable slug, e.g. kerodon, lurie-ha-2017-09-18, hatcher-at-2002')
    add_non_doi.add_argument('--bib', type=Path, required=True, help='path to raw pinned BibTeX entry (without a doi field)')
    add_non_doi.add_argument('--url', required=True, help='canonical HTTPS URL of the manuscript or resource')
    add_non_doi.add_argument('--edition', required=True, help='edition, date, or snapshot identifier')
    add_non_doi.add_argument('--relevance', required=True)
    non_doi_source = add_non_doi.add_mutually_exclusive_group(required=True)
    non_doi_source.add_argument('--local-pdf', type=Path)
    non_doi_source.add_argument('--pdf', help='HTTPS PDF URL')
    non_doi_source.add_argument('--web-resource', action='store_true', help='retain a pinned online resource (with optional --extra-file)')
    add_non_doi.add_argument('--extra-file', type=Path, action='append', default=[], help='pinned metadata/payload file (e.g. tags.json); repeatable')
    add_non_doi.add_argument('--reason', help='optional source gap / format note')
    add_non_doi.add_argument('--retrieved-on', help='ISO retrieval date YYYY-MM-DD (defaults to UTC today)')
    add_non_doi.add_argument('--notes', help='optional provenance notes for metadata/non-doi.json')
    add_non_doi.add_argument('--apply-rekeys', action='store_true')
    sync = sub.add_parser('sync', help='rebuild from retained evidence without network access')
    sync.add_argument('--apply-rekeys', action='store_true')
    sub.add_parser('verify', help='verify hashes, corpus coverage and deterministic bibliography')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == 'doi':
        if not safe_alpha_key(args.key):
            raise ValueError('unsafe BibTeX key')
        data, _ = doi_metadata(root, normalize_doi(args.doi))
        print(canonical_bib(data, args.key), end='')
    elif args.command == 'alpha':
        text = args.bib.read_text()
        entries = [text] if text.strip() else []
        # alpha.bst processes the whole file to resolve collisions globally.
        if entries:
            count = len(ENTRY.findall(text))
            # compute_alpha_labels expects one list element per bibliographic record.
            # Split at entry starts, retaining the exact provider contents.
            starts = [m.start() for m in ENTRY.finditer(text)] + [len(text)]
            entries = [text[a:b] for a, b in zip(starts, starts[1:])]
            if not count:
                raise ValueError('no BibTeX entries found')
        print(json.dumps(compute_alpha_labels(entries) if entries else {}, indent=2, ensure_ascii=False))
    elif args.command == 'arxiv':
        target = args.dest.resolve()
        if target.exists():
            raise ValueError('destination must not exist')
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            staged = Path(temp) / 'source'
            staged.mkdir()
            info = acquire_arxiv(args.identifier, staged)
            os.replace(staged, target)
        print(json.dumps(info, indent=2))
    elif args.command == 'add':
        if args.arxiv and not ARXIV.fullmatch(args.arxiv):
            raise ValueError('arXiv identifier must include a pinned vN')
        doi = args.doi or ('10.48550/arxiv.' + re.sub(r'v\d+$', '', args.arxiv) if args.arxiv else '')
        doi = normalize_doi(doi)
        if not args.arxiv and not args.reason:
            raise ValueError('--reason is required for a PDF fallback or metadata-only record')
        data, metadata = doi_metadata(root, doi)
        identity = 'r' + sha(doi.encode())[:16]
        with tempfile.TemporaryDirectory() as temp:
            paper = Path(temp)
            (paper / 'metadata').mkdir()
            (paper / 'metadata/doi-response.bib').write_bytes(data)
            write_json(paper / 'metadata/doi.json', metadata)
            if args.arxiv:
                info = acquire_arxiv(args.arxiv, paper)
            elif args.metadata_only:
                info = {'kind': 'metadata-only', 'acquisition_gap': args.reason}
                write_json(paper / 'metadata/source.json', info)
            else:
                if args.local_pdf:
                    payload = args.local_pdf.read_bytes()
                    info = {'kind': 'local-pdf', 'sha256': sha(payload)}
                else:
                    payload, info = download(args.pdf)
                if not payload.startswith(b'%PDF'):
                    raise ValueError('PDF fallback is not a PDF')
                (paper / 'original.pdf').write_bytes(payload)
                write_json(paper / 'metadata/source.json', info)
            (paper / 'audit').mkdir()
            (paper / 'audit/README.md').write_text('# Source audit\n\nRelevance: ' + args.relevance + '\n\nStatus: acquired; not yet audited.\n\nRecord exact claims, version, locators, matched hypotheses, gaps and errata here.\n')
            record = {'id': identity, 'key': identity, 'doi': doi, 'relevance': args.relevance}
            if args.arxiv:
                record['arxiv'] = args.arxiv
            if args.reason:
                record['source_gap'] = args.reason
            if not any(paper.rglob('*.tex')) and not args.reason:
                raise ValueError('arXiv returned PDF-only; provide --reason documenting the TeX gap')
            synchronize(root, (record, paper), apply_rekeys=args.apply_rekeys)
    elif args.command == 'add-non-doi':
        non_doi = normalize_non_doi(args.non_doi_id)
        url = _validate_https_url(args.url, '--url')
        edition = args.edition.strip()
        if not edition:
            raise ValueError('--edition must be non-empty')
        relevance = args.relevance.strip()
        if not relevance:
            raise ValueError('--relevance must be non-empty')
        retrieved_on = (_validate_iso_date(args.retrieved_on, '--retrieved-on')
                        if args.retrieved_on
                        else datetime.datetime.now(datetime.timezone.utc).date().isoformat())
        data = args.bib.read_bytes()
        _validate_non_doi_bib(data)
        identity = 'r' + sha(('non-doi:' + non_doi).encode())[:16]
        meta = {
            'non_doi': non_doi,
            'url': url,
            'edition': edition,
            'retrieved_on': retrieved_on,
            'sha256': sha(data),
        }
        if args.notes is not None:
            meta['notes'] = args.notes
        with tempfile.TemporaryDirectory() as temp:
            paper = Path(temp)
            (paper / 'metadata').mkdir()
            (paper / 'metadata/non-doi.bib').write_bytes(data)
            write_json(paper / 'metadata/non-doi.json', meta)
            extra_hashes = {}
            for extra in args.extra_file:
                if extra.is_symlink() or not extra.is_file():
                    raise ValueError(f'--extra-file must be a regular file: {extra}')
                name = extra.name
                if name in {'', '.', '..', 'metadata', 'audit'} or name in extra_hashes:
                    raise ValueError(f'invalid or duplicate --extra-file name: {name!r}')
                if not args.web_resource and name == 'original.pdf':
                    raise ValueError('--extra-file cannot collide with original.pdf')
                extra_bytes = extra.read_bytes()
                (paper / name).write_bytes(extra_bytes)
                extra_hashes[name] = sha(extra_bytes)
            if args.web_resource:
                info = {
                    'kind': 'web-resource',
                    'url': url,
                    'retrieved_on': retrieved_on,
                    'files': extra_hashes,
                }
                write_json(paper / 'metadata/source.json', info)
            else:
                if args.local_pdf:
                    payload = args.local_pdf.read_bytes()
                    info = {'kind': 'local-pdf', 'original_file': 'original.pdf', 'sha256': sha(payload)}
                else:
                    payload, info = download(args.pdf)
                    info['original_file'] = 'original.pdf'
                if not payload.startswith(b'%PDF'):
                    raise ValueError('PDF source is not a PDF')
                (paper / 'original.pdf').write_bytes(payload)
                if extra_hashes:
                    info['extra_files'] = extra_hashes
                write_json(paper / 'metadata/source.json', info)
            (paper / 'audit').mkdir()
            (paper / 'audit/README.md').write_text(
                '# Source audit\n\nRelevance: ' + relevance + '\n\nStatus: acquired; not yet audited.\n\n'
                'Record exact claims, version, locators, matched hypotheses, gaps and errata here.\n'
            )
            record = {
                'id': identity,
                'key': identity,
                'non_doi': non_doi,
                'edition': edition,
                'relevance': relevance,
            }
            if args.reason:
                record['source_gap'] = args.reason
            synchronize(root, (record, paper), apply_rekeys=args.apply_rekeys)
    elif args.command == 'sync':
        synchronize(root, apply_rekeys=args.apply_rekeys)
    else:
        print(f'Verified {len(verify(root))} retained references and their deterministic bibliography.')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print('error: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
