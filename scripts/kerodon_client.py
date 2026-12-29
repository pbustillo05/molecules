"""Stdlib-only Kerodon tag reader, local cache, HTML fallback, and LaTeX formatter.

Reads cached MathJax-LaTeX statements from ``build/kerodon-cache/kerodon-full-index.json``
or ``build/kerodon-cache/tags/<TAG>.json`` and falls back to polite HTTPS retrieval
from ``https://kerodon.net/tag/<TAG>`` on cache miss.
"""
from __future__ import annotations

import html as html_lib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://kerodon.net"
USER_AGENT = "semantex-kerodon/1.0 (+https://kerodon.net; academic citation reader)"
TAG_RE = re.compile(r"^[0-9A-Z]{4}$")
STRUCTURAL_KINDS = frozenset({"part", "chapter", "section", "subsection", "subsubsection"})

KERODON_TO_SEMANTEX_KIND = {
    "theorem": "thm",
    "lemma": "lem",
    "proposition": "prop",
    "corollary": "cor",
    "definition": "def",
    "convention": "conv",
    "notation": "not",
    "example": "ex",
    "remark": "rem",
    "construction": "construction",
    "variant": "variant",
    "warning": "warning",
    "question": "question",
    "exercise": "exercise",
    "equation": "eq",
    "part": "part",
    "chapter": "chap",
    "section": "sec",
    "subsection": "subsec",
    "subsubsection": "subsec",
}

# In-process file caches keyed by resolved Path -> ((mtime_ns, size), parsed_data).
_FULL_INDEX_CACHE: dict[Path, tuple[tuple[int, int], dict[str, dict]]] = {}
_TAG_INDEX_CACHE: dict[Path, tuple[tuple[int, int], dict]] = {}


def validate_tag(tag: str) -> str:
    """Validate that a tag is strictly 4 uppercase alphanumeric characters."""
    if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
        raise ValueError(f"invalid tag {tag!r}; expected 4 uppercase alphanumeric characters")
    return tag


def _file_stamp(path: Path) -> tuple[int, int]:
    info = path.stat()
    return info.st_mtime_ns, info.st_size


def _load_full_index(root: Path) -> dict[str, dict]:
    """Load and cache ``build/kerodon-cache/kerodon-full-index.json`` in-process."""
    path = (Path(root) / "build" / "kerodon-cache" / "kerodon-full-index.json").resolve()
    if not path.is_file():
        return {}
    try:
        stamp = _file_stamp(path)
    except OSError:
        return {}
    cached = _FULL_INDEX_CACHE.get(path)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    _FULL_INDEX_CACHE[path] = (stamp, data)
    return data


def load_tag_index(root: Path, key: str) -> dict | None:
    """Load and cache ``references/<key>/tags.json`` metadata if present.

    Returns ``{"source_url": str, "tags": dict[str, dict]}`` or ``None`` if absent.
    """
    if not key or "/" in key or "\\" in key or key in {".", ".."}:
        return None
    base = Path(root) / "references" / key
    path = base / "tags.json"
    if not path.exists():
        return None
    relative = f"references/{key}/tags.json"
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"unsafe tag index path: {relative}")
    resolved = path.resolve()
    stamp = _file_stamp(resolved)
    cached = _TAG_INDEX_CACHE.get(resolved)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    try:
        data = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid tag index {relative}: {exc}") from exc

    source_url = DEFAULT_BASE_URL
    if isinstance(data, dict) and "tags" in data:
        raw_tags = data["tags"]
        if not isinstance(raw_tags, (dict, list)):
            raise ValueError(f"invalid tag index {relative}: 'tags' must be a JSON object or list")
        if isinstance(data.get("source_url"), str) and data["source_url"].strip():
            source_url = data["source_url"].strip().rstrip("/")
    elif isinstance(data, dict) and "schema_version" in data:
        raise ValueError(f"invalid tag index {relative}: missing 'tags' map or list")
    elif isinstance(data, (dict, list)):
        raw_tags = data
    else:
        raise ValueError(f"invalid tag index {relative}: expected a JSON object or list of tags")

    tags: dict[str, dict] = {}
    if isinstance(raw_tags, dict):
        for k, meta in raw_tags.items():
            if isinstance(k, str):
                tags[k] = dict(meta) if isinstance(meta, dict) else {}
    else:
        if not all(isinstance(k, str) for k in raw_tags):
            raise ValueError(f"invalid tag index {relative}: tag entries must be strings")
        for k in raw_tags:
            tags[k] = {}

    result = {"source_url": source_url, "tags": tags}
    _TAG_INDEX_CACHE[resolved] = (stamp, result)
    return result


class _LatexHTMLParser(HTMLParser):
    """Convert Kerodon HTML fragments to clean readable MathJax-LaTeX text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._skip_depth = 0
        self._eq_label_depth = 0
        self._after_li = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag in ("script", "style"):
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "span" and "equation-label" in (attr_map.get("class") or "").split():
            self._eq_label_depth += 1
            return
        if self._eq_label_depth:
            if tag == "span":
                self._eq_label_depth += 1
            return
        if tag == "li":
            self.chunks.append("\n- ")
            self._after_li = True
        elif tag == "dt":
            self.chunks.append("\n")
            self._after_li = False
        elif tag == "dd":
            self.chunks.append(" ")
            self._after_li = False
        elif tag == "p":
            if self._after_li:
                self._after_li = False
            else:
                self.chunks.append("\n")
        elif tag in ("div", "blockquote", "tr"):
            self.chunks.append("\n")
            self._after_li = False
        elif tag == "br":
            self.chunks.append("\n")
            self._after_li = False

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if self._eq_label_depth:
            if tag == "span":
                self._eq_label_depth -= 1
            return
        if tag in ("p", "div", "blockquote", "dl", "ul", "ol", "li"):
            self.chunks.append("\n")
            self._after_li = False

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and not self._eq_label_depth:
            if self._after_li and data.strip():
                self._after_li = False
            self.chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self.chunks)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        out_lines: list[str] = []
        prev_blank = False
        for line in lines:
            if not line:
                if not prev_blank and out_lines:
                    out_lines.append("")
                prev_blank = True
            else:
                out_lines.append(line)
                prev_blank = False
        return _clean_body_text("\n".join(out_lines))


def _html_to_latex_text(fragment: str) -> str:
    parser = _LatexHTMLParser()
    parser.feed(fragment)
    parser.close()
    return parser.get_text()


def _clean_body_text(text: str) -> str:
    """Normalize minor HTML-extraction artifacts while preserving LaTeX content."""
    cleaned = text.strip()
    # Collapse `-\n\nItem text` produced by `<li><p>...</p></li>` in cached scrapes.
    cleaned = re.sub(r"(?m)^-\n\n(?=\S)", "- ", cleaned)
    cleaned = re.sub(r"(?m)^-\n(?=\S)", "- ", cleaned)
    return cleaned.strip()


def _extract_main_tag_div(page_html: str) -> str:
    m = re.search(r'<div\s+class="html"\s+id="tag"\s*>', page_html)
    if not m:
        return ""
    body = page_html[m.end():]
    end_candidates = [em.start() for pat in (r"<script\b", r"</section>")
                      if (em := re.search(pat, body))]
    if end_candidates:
        body = body[:min(end_candidates)]
    return body


def _find_article_blocks(html_text: str) -> list[tuple[str, str]]:
    """Return `(open_tag, inner_html)` for each `<article>` block."""
    results: list[tuple[str, str]] = []
    open_re = re.compile(r"<article\b[^>]*>", re.I)
    close_re = re.compile(r"</article>", re.I)
    opens = list(open_re.finditer(html_text))
    for idx, m in enumerate(opens):
        next_open = opens[idx + 1].start() if idx + 1 < len(opens) else len(html_text)
        cm = close_re.search(html_text, m.end(), next_open)
        inner_end = cm.start() if cm else next_open
        results.append((m.group(0), html_text[m.end():inner_end]))
    return results


def _is_retired_page(page_html: str, tag: str) -> bool:
    if tag in ("00FP", "00FN"):
        return True
    crumb_m = re.search(r'<div\s+id="breadcrumb">(.*?)</div>', page_html, re.S)
    if not crumb_m:
        return False
    crumb = crumb_m.group(1)
    if 'href="/tag/00FP"' in crumb or 'href="/tag/00FN"' in crumb:
        return True
    if re.search(r'Chapter\s+<a\s+href="/tag/[0-9A-Z]{4}"[^>]*>11</a>', crumb):
        return True
    return False


def _parse_page_title(page_html: str) -> tuple[str, str, str]:
    """Extract fallback ``(kind, number, title)`` from ``<title>``."""
    m = re.search(r"<title>(.*?)</title>", page_html, re.S | re.I)
    if not m:
        return "unknown", "", ""
    raw = html_lib.unescape(m.group(1)).strip()
    raw = re.sub(r"\s*[—–-]\s*Kerodon\s*$", "", raw).strip()
    raw = re.sub(r"\s*\([0-9A-Z]{4}\)\s*$", "", raw).strip()
    km = re.match(r"^([A-Za-z]+)\s+([0-9]+(?:\.[0-9]+)*)(?:\s*[:(]\s*(.*?)\s*\)?)?$", raw)
    if km:
        return km.group(1).lower(), km.group(2), (km.group(3) or "").strip()
    return "unknown", "", raw


def parse_kerodon_tag_html(
    page_html: str,
    tag: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
) -> dict:
    """Parse a Kerodon ``/tag/<TAG>`` HTML page into a normalized tag record."""
    tag = validate_tag(tag)
    base = base_url.rstrip("/")
    url = f"{base}/tag/{tag}"
    retired = _is_retired_page(page_html, tag)
    main_html = _extract_main_tag_div(page_html)
    toc_m = re.search(r'<ul[^>]*>\s*<li\s+id="[0-9A-Z]{4}">', main_html)
    body_html = main_html[:toc_m.start()] if toc_m else main_html

    # 1. Article environments (`<article class="env-..." id="XXXX">`) + optional following proof.
    articles = _find_article_blocks(body_html)
    found_idx: int | None = None
    for idx, (open_tag, _) in enumerate(articles):
        if re.search(rf'\bid="{tag}"', open_tag):
            found_idx = idx
            break

    if found_idx is not None:
        open_tag, inner_html = articles[found_idx]
        cls_m = re.search(r'class="([^"]+)"', open_tag)
        cls_str = cls_m.group(1) if cls_m else ""
        env_m = re.search(r"\benv-([a-zA-Z0-9_-]+)", cls_str)
        kind = env_m.group(1).lower() if env_m else "unknown"
        number = ""
        title = ""
        ident_m = re.search(r'<a\s+class="environment-identifier"[^>]*>(.*?)</a>', inner_html, re.S)
        if ident_m:
            ident_html = ident_m.group(1)
            num_m = (re.search(rf'<span\s+data-tag="{tag}">([^<]*)</span>', ident_html)
                     or re.search(r'<span\s+data-tag="[0-9A-Z]{4}">([^<]*)</span>', ident_html))
            if num_m:
                number = html_lib.unescape(num_m.group(1)).strip()
            named_m = re.search(r'<span\s+class="named">(.*?)</span>', ident_html, re.S)
            if named_m:
                raw_named = _html_to_latex_text(named_m.group(1)).strip()
                if raw_named.startswith("(") and raw_named.endswith(")"):
                    raw_named = raw_named[1:-1].strip()
                title = raw_named
            if kind == "unknown":
                lead = _html_to_latex_text(ident_html).split()
                if lead:
                    kind = lead[0].lower()

        statement_latex = _html_to_latex_text(inner_html)

        proofs: list[str] = []
        for next_open, next_inner in articles[found_idx + 1:]:
            next_cls_m = re.search(r'class="([^"]+)"', next_open)
            next_cls = next_cls_m.group(1) if next_cls_m else ""
            next_id = re.search(r'\bid="([0-9A-Z]{4})"', next_open)
            if "env-proof" in next_cls and not next_id:
                explicit = re.search(
                    r"<strong>\s*Proof\s+of\b.*?data-tag=\"([0-9A-Z]{4})\".*?</strong>",
                    next_inner,
                    re.S | re.I,
                )
                if explicit and explicit.group(1) != tag:
                    break
                proof_text = _html_to_latex_text(next_inner)
                if proof_text:
                    proofs.append(proof_text)
            else:
                break

        return _normalize_record(
            tag,
            {
                "kind": kind,
                "number": number,
                "title": title,
                "retired": retired,
                "url": url,
                "statement_latex": statement_latex,
                "proof_latex": "\n\n".join(proofs),
            },
            base_url=base,
        )

    # 2. Structural heading (`part`, `chapter`, `section`, `subsection`, `subsubsection`).
    head_m = re.search(
        r'<h[1-6][^>]*class="tex-(part|chapter|section|subsection|subsubsection)"[^>]*>(.*?)</h[1-6]>',
        body_html,
        re.S,
    )
    if head_m:
        hkind = head_m.group(1).lower()
        inner = head_m.group(2)
        tm = re.search(rf'<span\s+data-tag="{tag}">([^<]*)</span>', inner)
        if tm:
            number = html_lib.unescape(tm.group(1)).strip()
            title = _html_to_latex_text(inner[tm.end():]).strip()
            first_art = re.search(r"<article\b", body_html)
            intro_html = body_html[:first_art.start()] if first_art else body_html
            return _normalize_record(
                tag,
                {
                    "kind": hkind,
                    "number": number,
                    "title": title,
                    "retired": retired or (hkind == "chapter" and number == "11"),
                    "url": url,
                    "statement_latex": _html_to_latex_text(intro_html),
                    "proof_latex": "",
                },
                base_url=base,
            )

    # 3. Tagged equation (`<div class="...equation..." id="XXXX">`).
    eq_m = re.search(
        rf'<div\b[^>]*class="[^"]*\bequation\b[^"]*"[^>]*\bid="{tag}"[^>]*>(.*?)</div>',
        body_html,
        re.S | re.I,
    )
    if eq_m:
        eq_inner = eq_m.group(1)
        lbl_m = re.search(
            r'<span\s+class="equation-label">\s*<a[^>]*data-tag="[0-9A-Z]{4}"[^>]*>([^<]*)</a>\s*</span>',
            eq_inner,
            re.S,
        )
        eq_num = html_lib.unescape(lbl_m.group(1)).strip() if lbl_m else ""
        return _normalize_record(
            tag,
            {
                "kind": "equation",
                "number": eq_num,
                "title": "",
                "retired": retired,
                "url": url,
                "statement_latex": _html_to_latex_text(eq_inner),
                "proof_latex": "",
            },
            base_url=base,
        )

    # 4. Fallback: `<title>` + main tag div text.
    kind, number, title = _parse_page_title(page_html)
    return _normalize_record(
        tag,
        {
            "kind": kind,
            "number": number,
            "title": title,
            "retired": retired,
            "url": url,
            "statement_latex": _html_to_latex_text(body_html or main_html),
            "proof_latex": "",
        },
        base_url=base,
    )


def _normalize_record(
    tag: str,
    raw: dict,
    *,
    base_url: str = DEFAULT_BASE_URL,
    fallback_meta: dict | None = None,
) -> dict:
    meta = fallback_meta if isinstance(fallback_meta, dict) else {}
    kind = str(raw.get("kind") or meta.get("kind") or "unknown").strip().lower()
    number = str(raw.get("number") if raw.get("number") is not None else (meta.get("number") or "")).strip()
    title = str(raw.get("title") if raw.get("title") is not None else (meta.get("title") or "")).strip()
    retired = bool(raw["retired"]) if "retired" in raw else bool(meta.get("retired", False))
    url = str(raw.get("url") or f"{base_url.rstrip('/')}/tag/{tag}")
    statement_latex = str(raw.get("statement_latex") or "")
    proof_latex = str(raw.get("proof_latex") or "")
    return {
        "tag": tag,
        "kind": kind,
        "number": number,
        "title": title,
        "retired": retired,
        "url": url,
        "statement_latex": statement_latex,
        "proof_latex": proof_latex,
    }


def _fetch_html_https(url: str, *, timeout: float = 20.0, retries: int = 3) -> str:
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 404, 410):
                raise ValueError(f"Kerodon tag page not found at {url} (HTTP {exc.code})") from exc
            last_err = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
        if attempt + 1 < retries:
            time.sleep(min(4.0, 0.5 * (2 ** attempt)))
    raise ValueError(f"failed to fetch Kerodon tag from {url}: {last_err}") from last_err


def _write_tag_cache(path: Path, record: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(tmp_name, path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
    except OSError:
        # Read-only checkouts or sandboxed caches still return the fetched record.
        pass


def fetch_kerodon_tag(
    root: Path,
    tag: str,
    *,
    allow_network: bool = True,
    base_url: str = DEFAULT_BASE_URL,
    fallback_meta: dict | None = None,
) -> dict:
    """Retrieve a Kerodon tag record from local cache, falling back to HTTPS.

    Lookup order:
      1. ``root / "build/kerodon-cache/kerodon-full-index.json"`` (cached in-process).
      2. ``root / "build/kerodon-cache/tags/<TAG>.json"``.
      3. Live HTTPS GET of ``<base_url>/tag/<TAG>`` (when ``allow_network=True``),
         caching the parsed record to ``build/kerodon-cache/tags/<TAG>.json``.
    """
    tag = validate_tag(tag)
    root = Path(root)

    full_index = _load_full_index(root)
    if tag in full_index and isinstance(full_index[tag], dict):
        return _normalize_record(tag, full_index[tag], base_url=base_url, fallback_meta=fallback_meta)

    tag_cache = root / "build" / "kerodon-cache" / "tags" / f"{tag}.json"
    if tag_cache.is_file():
        try:
            raw = json.loads(tag_cache.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"invalid cached Kerodon tag file {tag_cache}: {exc}") from exc
        if isinstance(raw, dict):
            return _normalize_record(tag, raw, base_url=base_url, fallback_meta=fallback_meta)

    if not allow_network:
        raise ValueError(
            f"Kerodon tag {tag} is not in local cache ({tag_cache.relative_to(root)}) "
            "and network access is disabled"
        )

    url = f"{base_url.rstrip('/')}/tag/{tag}"
    page_html = _fetch_html_https(url)
    record = parse_kerodon_tag_html(page_html, tag, base_url=base_url)
    if fallback_meta:
        record = _normalize_record(tag, record, base_url=base_url, fallback_meta=fallback_meta)
    _write_tag_cache(tag_cache, record)
    return record


def _strip_statement_heading(text: str, kind: str, number: str, title: str) -> str:
    body = _clean_body_text(text)
    if kind in STRUCTURAL_KINDS:
        head = f"{number} {title}".strip()
        if head and body.startswith(head):
            body = body[len(head):].lstrip()
        return body
    if kind == "equation":
        return body
    if number and kind:
        m = re.match(rf"^{re.escape(kind)}\s+{re.escape(number)}", body, re.I)
        if m:
            rest = body[m.end():]
            if title:
                tm = re.match(rf"\s*\(\s*{re.escape(title)}\s*\)", rest)
                if tm:
                    rest = rest[tm.end():]
            return re.sub(r"^\s*\.?\s*", "", rest)
    return body


def _header_label(record: dict) -> str:
    tag = record["tag"]
    number = record.get("number") or ""
    title = record.get("title") or ""
    tag_note = f"Kerodon Tag {tag}, retired" if record.get("retired") else f"Kerodon Tag {tag}"
    if number and title:
        return f"{number} ({tag_note}): {title}"
    if number:
        return f"{number} ({tag_note})"
    if title:
        return f"{title} ({tag_note})"
    return tag_note


def format_kerodon_description(record: dict) -> str:
    """Return a concise one-line description for a Kerodon tag."""
    tag = record["tag"]
    kind = (record.get("kind") or "").strip()
    number = (record.get("number") or "").strip()
    title = (record.get("title") or "").strip()
    retired = bool(record.get("retired", False))
    tag_note = f"Kerodon Tag {tag}, retired" if retired else f"Kerodon Tag {tag}"
    lead = " ".join(part for part in (kind.capitalize() if kind and kind != "unknown" else "", number) if part)
    if lead and title:
        return f"{lead}: {title} ({tag_note})"
    if lead:
        return f"{lead} ({tag_note})"
    if title:
        return f"{title} ({tag_note})"
    return tag_note


def format_statement_latex(record: dict) -> str:
    """Format a Kerodon statement record as clean readable LaTeX."""
    kind = (record.get("kind") or "remark").strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", kind) or kind == "unknown":
        kind = "remark"
    tag = record["tag"]
    number = record.get("number") or ""
    title = record.get("title") or ""
    body = _strip_statement_heading(record.get("statement_latex") or "", kind, number, title)

    if kind == "equation":
        comment = f"% Equation {_header_label(record)}"
        if body.startswith(("\\begin{", r"\[")):
            return f"{comment}\n{body}"
        return f"{comment}\n\\begin{{equation}}\n{body}\n\\end{{equation}}"

    if kind in STRUCTURAL_KINDS:
        tag_note = f"Kerodon Tag {tag}, retired" if record.get("retired") else f"Kerodon Tag {tag}"
        heading_parts = " ".join(part for part in (number, title) if part)
        heading = f"{heading_parts} ({tag_note})" if heading_parts else tag_note
        cmd = f"\\{kind}*{{{heading}}}"
        return f"{cmd}\n\n{body}" if body else cmd

    header = _header_label(record)
    if body:
        return f"\\begin{{{kind}}}[{header}]\n{body}\n\\end{{{kind}}}"
    return f"\\begin{{{kind}}}[{header}]\n\\end{{{kind}}}"


def format_proof_latex(record: dict) -> str:
    """Format a Kerodon proof record as clean ``\\begin{proof}...\\end{proof}``."""
    raw = _clean_body_text(record.get("proof_latex") or "")
    if not raw:
        return ""
    heading: str | None = None
    m_of = re.match(r"^(Proof\s+of\s+[^\n]+?)\.\s*(?:\n|$|(?=[A-Z\\$]))", raw)
    if m_of:
        heading = m_of.group(1).strip()
        body = raw[m_of.end():].lstrip()
    else:
        m_plain = re.match(r"^Proof\.\s*", raw)
        body = raw[m_plain.end():].lstrip() if m_plain else raw
    body = re.sub(r"\s*(?:\$\\square\$|\\square)\s*$", "", body).strip()
    open_env = f"\\begin{{proof}}[{heading}]" if heading else "\\begin{proof}"
    return f"{open_env}\n{body}\n\\end{{proof}}"


def format_kerodon_latex(record: dict, *, include_proof: bool = False) -> str:
    """Format a Kerodon tag record as clean LaTeX, optionally including its proof."""
    stmt = format_statement_latex(record)
    if not include_proof:
        return stmt
    proof = format_proof_latex(record)
    return f"{stmt}\n\n{proof}" if proof else stmt


def format_kerodon_blocks(record: dict, *, node_id: str, file: str) -> list[dict]:
    """Build SemanTeX block dicts for a Kerodon tag (statement + optional proof)."""
    blocks = [
        {
            "id": node_id,
            "role": "statement",
            "file": file,
            "start_line": 1,
            "end_line": 1,
            "url": record["url"],
            "latex": format_statement_latex(record),
        }
    ]
    proof = format_proof_latex(record)
    if proof:
        blocks.append(
            {
                "id": f"{node_id}:proof",
                "role": "proof",
                "file": file,
                "start_line": 1,
                "end_line": 1,
                "url": record["url"],
                "latex": proof,
            }
        )
    return blocks


def _matches_kind_filter(kerodon_kind: str, wanted: str | None) -> bool:
    if not wanted:
        return True
    target = wanted.strip().lower()
    raw = (kerodon_kind or "").strip().lower()
    mapped = KERODON_TO_SEMANTEX_KIND.get(raw, "external")
    return target in {raw, mapped}


def _score_tag_entry(
    tag: str,
    kind: str,
    number: str,
    title: str,
    statement: str,
    query_lower: str,
    terms: list[str],
) -> float:
    if not query_lower:
        return 1.0
    tag_l = tag.lower()
    num_l = number.lower()
    title_l = title.lower()
    stmt_l = statement.lower()
    if query_lower == tag_l or (num_l and query_lower == num_l):
        return 1000.0
    score = 0.0
    if query_lower in title_l:
        score += 40.0
    if stmt_l and query_lower in stmt_l:
        score += 20.0
    matched = 0
    for term in terms:
        in_title = term in title_l
        in_stmt = bool(stmt_l and term in stmt_l)
        in_id = term == tag_l or term == num_l
        if in_title or in_stmt or in_id:
            matched += 1
            if in_id:
                score += 25.0
            if in_title:
                score += 8.0
            if in_stmt:
                score += 2.0 + 0.5 * min(stmt_l.count(term), 5)
    if terms and matched < len(terms):
        return 0.0
    if score <= 0.0:
        return 0.0
    bonus = {
        "theorem": 3.0,
        "proposition": 2.5,
        "corollary": 2.2,
        "lemma": 2.0,
        "definition": 2.0,
        "construction": 1.5,
        "variant": 1.2,
        "remark": 1.0,
        "subsection": 1.5,
        "section": 1.5,
    }.get(kind, 0.0)
    return score + bonus


def search_kerodon_tags(
    root: Path,
    key: str,
    query: str,
    *,
    kind: str | None = None,
    limit: int = 16,
    show: str = "description",
    include_retired: bool = False,
) -> list[dict]:
    """Offline lexical search over ``references/<key>/tags.json`` and local Kerodon cache.

    Never performs network requests.
    """
    root = Path(root)
    index_data = load_tag_index(root, key)
    if index_data is None:
        return []
    base_url = index_data["source_url"]
    tag_meta = index_data["tags"]
    full_index = _load_full_index(root)
    tags_cache_dir = root / "build" / "kerodon-cache" / "tags"
    per_tag_cache: dict[str, dict] = {}
    if not full_index and tags_cache_dir.is_dir():
        for p in tags_cache_dir.glob("*.json"):
            if TAG_RE.fullmatch(p.stem):
                try:
                    raw = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        per_tag_cache[p.stem] = raw
                except (OSError, ValueError):
                    pass

    query_clean = (query or "").strip()
    query_lower = query_clean.lower()
    terms = [t for t in re.split(r"\s+", query_lower) if t]
    file_rel = f"references/{key}/tags.json"

    scored: list[tuple[float, str, dict]] = []
    for tag, meta in tag_meta.items():
        cached = full_index.get(tag) or per_tag_cache.get(tag) or {}
        rec = _normalize_record(tag, cached, base_url=base_url, fallback_meta=meta)
        if not include_retired and rec["retired"] and query_lower != tag.lower():
            continue
        if not _matches_kind_filter(rec["kind"], kind):
            continue
        sc = _score_tag_entry(
            tag, rec["kind"], rec["number"], rec["title"], rec["statement_latex"], query_lower, terms
        )
        if sc > 0.0:
            scored.append((sc, tag, rec))

    scored.sort(key=lambda item: (-item[0], item[2].get("number") or "", item[1]))
    results: list[dict] = []
    for rank, (sc, tag, rec) in enumerate(scored[:limit], 1):
        sem_kind = KERODON_TO_SEMANTEX_KIND.get(rec["kind"], "external")
        row: dict = {
            "rank": rank,
            "score": round(sc, 6),
            "id": f"{key}:{tag}",
            "kind": sem_kind,
            "scope": "references",
            "file": file_rel,
            "line": 1,
            "url": rec["url"],
            "status": "source-unreviewed",
        }
        if show != "labels":
            desc = format_kerodon_description(rec)
            snippet = _strip_statement_heading(
                rec["statement_latex"], rec["kind"], rec["number"], rec["title"]
            )
            if snippet:
                flat = re.sub(r"\s+", " ", snippet).strip()
                if len(flat) > 160:
                    flat = flat[:159].rsplit(" ", 1)[0] + "…"
                desc = f"{desc} — {flat}"
            row["description"] = desc
        if show == "content":
            row["blocks"] = format_kerodon_blocks(rec, node_id=f"tag:{key}:{tag}", file=file_rel)
        results.append(row)
    return results


def allow_network_default() -> bool:
    """Return True unless ``SEMANTEX_KERODON_OFFLINE`` disables HTTPS fallback."""
    return os.environ.get("SEMANTEX_KERODON_OFFLINE", "").strip().lower() not in {"1", "true", "yes"}


def has_retained_tex(root: Path, key: str) -> bool:
    """Return True if ``references/<key>/`` contains any non-audit retained ``.tex`` payload."""
    base = Path(root) / "references" / key
    if not base.is_dir():
        return False
    for path in base.rglob("*.tex"):
        rel_parts = path.relative_to(base).parts
        if "audit" not in rel_parts and "metadata" not in rel_parts and "archived" not in rel_parts:
            return True
    return False


def resolve_tag_target(root: Path, node: str) -> dict | None:
    """Resolve ``<KEY>:<TAG>`` or ``tag:<KEY>:<TAG>`` against ``references/<KEY>/tags.json``.

    Returns ``None`` if ``<KEY>`` has no ``tags.json`` index. Raises ``ValueError`` if
    ``<KEY>`` has a ``tags.json`` index but ``<TAG>`` is syntactically invalid or absent.
    """
    if not isinstance(node, str) or ":" not in node:
        return None
    if node.startswith("tag:"):
        parts = node.split(":", 2)
        if len(parts) != 3:
            return None
        _, key, tag = parts
    else:
        key, tag = node.split(":", 1)

    index_data = load_tag_index(Path(root), key)
    if index_data is None:
        return None
    validate_tag(tag)
    if tag not in index_data["tags"]:
        raise ValueError(f"unknown tag {tag} in references/{key}/tags.json")

    base_url = index_data["source_url"] or DEFAULT_BASE_URL
    meta = index_data["tags"].get(tag, {})
    return {
        "id": f"tag:{key}:{tag}",
        "requested_id": node,
        "bib_key": key,
        "tag": tag,
        "file": f"references/{key}/tags.json",
        "line": 1,
        "page": False,
        "base_url": base_url,
        "url": f"{base_url.rstrip('/')}/tag/{tag}",
        "meta": meta,
    }


def locate_tag_target(tag_info: dict) -> dict:
    """Build a ``semantex locate`` location record from a resolved tag target."""
    result: dict = {
        "id": tag_info["id"],
        "bib_key": tag_info["bib_key"],
        "tag": tag_info["tag"],
        "file": tag_info["file"],
        "line": tag_info["line"],
        "page": tag_info["page"],
        "url": tag_info["url"],
    }
    if tag_info["requested_id"] != tag_info["id"]:
        result["requested_id"] = tag_info["requested_id"]
    for field in ("kind", "number", "title", "retired"):
        if field in tag_info["meta"]:
            result[field] = tag_info["meta"][field]
    return result


def fetch_tag_blocks(
    root: Path,
    tag_info: dict,
    proof: str | None = None,
    *,
    allow_network: bool | None = None,
) -> tuple[list[dict], dict]:
    """Fetch a resolved tag target's record and SemanTeX statement/proof blocks."""
    record = fetch_kerodon_tag(
        Path(root),
        tag_info["tag"],
        allow_network=allow_network_default() if allow_network is None else allow_network,
        base_url=tag_info["base_url"],
        fallback_meta=tag_info["meta"],
    )
    blocks = format_kerodon_blocks(record, node_id=tag_info["id"], file=tag_info["file"])
    if proof and proof != "all":
        proof_ids = {b["id"] for b in blocks if b.get("role") == "proof"}
        accepted = proof_ids | {f"{tag_info['bib_key']}:{tag_info['tag']}:proof"}
        if proof not in accepted or not proof_ids:
            raise ValueError(f"{proof} is not an attached proof of {tag_info['requested_id']}")
    return blocks, record


def describe_tag_target(
    tag_info: dict,
    kerodon_rec: dict | None = None,
    *,
    base_node: dict | None = None,
) -> dict:
    """Build a ``semantex get --json`` node description for a resolved tag target."""
    canonical = tag_info["id"]
    meta = dict(tag_info["meta"])
    if kerodon_rec is not None:
        for field in ("kind", "number", "title", "retired", "url"):
            meta[field] = kerodon_rec[field]
    summary_rec = {
        "tag": tag_info["tag"],
        "kind": meta.get("kind", ""),
        "number": meta.get("number", ""),
        "title": meta.get("title", ""),
        "retired": bool(meta.get("retired", False)),
    }
    description = format_kerodon_description(summary_rec)
    if base_node is not None:
        data = dict(base_node)
        if not data.get("description"):
            data["description"] = description
    else:
        kerodon_kind = str(summary_rec["kind"] or "").lower()
        has_proof = bool(kerodon_rec and kerodon_rec.get("proof_latex"))
        proof_id = f"{canonical}:proof" if has_proof else None
        data = {
            "id": canonical,
            "bib_key": tag_info["bib_key"],
            "source_label": tag_info["tag"],
            "scope": "references",
            "origin": "retained",
            "kind": KERODON_TO_SEMANTEX_KIND.get(kerodon_kind, "external"),
            "file": tag_info["file"],
            "line": tag_info["line"],
            "page": False,
            "url": meta.get("url") or tag_info["url"],
            "description": description,
            "metadata": {},
            "ancestors": [],
            "children": [],
            "dependencies": [],
            "direct_dependencies": [],
            "dependents": [],
            "proofs": [proof_id] if proof_id else [],
            "selected_proof": proof_id,
            "proof_of": None,
            "status": "source-unreviewed",
            "source_audits": [],
            "citations": [],
        }
    data["tag"] = tag_info["tag"]
    data["url"] = meta.get("url") or tag_info["url"]
    if meta.get("kind"):
        data["kerodon_kind"] = str(meta["kind"]).lower()
    if "number" in meta:
        data["number"] = str(meta.get("number") or "")
    if "title" in meta:
        data["title"] = str(meta.get("title") or "")
    if "retired" in meta:
        data["retired"] = bool(meta.get("retired", False))
    if tag_info["requested_id"] != canonical:
        data["requested_id"] = tag_info["requested_id"]
        data["canonical_id"] = canonical
    return data

