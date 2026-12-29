#!/usr/bin/env python3
"""Deterministic, context-safe SemanTeX label linting and renaming.

Validates canonical token-friendly label names and renames authored labels
across TeX, Markdown, workflow/audit JSON registries, RAG vector SQLite
indexes (zero vector recomputation), and the graph snapshot cache.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
import copy
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import uuid
import zlib

from manuscript_graph import (
    HEADINGS,
    ID,
    KINDS,
    MARKDOWN_REFERENCE,
    NAVIGATION,
    REFERENCE,
    TOKEN,
    Graph,
    argument,
    authored_tex_files,
    is_archived_source,
    key_options,
    literal_mask,
    mask_comments,
    optional_argument,
    reference_option,
)
from semantex_cache import (
    RECORDS,
    SET_MAPS,
    decode,
    encode,
    load_graph,
    signature,
)
from semantex_links import statement_hash as link_statement_hash
from semantex_runtime import registry_contexts, replace_document

# ---------------------------------------------------------------------------
# Canonical label naming grammar
# ---------------------------------------------------------------------------

SEMANTIC_PREFIXES: frozenset[str] = frozenset({
    "thm", "lem", "prop", "cor", "def", "conj", "rem", "ex", "cex",
    "con", "conv", "not", "obs", "warn", "claim", "hyp", "assump",
    "question", "prob", "exercise", "obl", "tool", "scope", "proposal",
    "clause", "input",
})
PROOF_PREFIX = "prf"
SRC_PREFIX = "src"
NAVIGATION_PREFIXES: frozenset[str] = frozenset({
    "part", "chap", "sec", "subsec", "app", "eq", "fig", "tab", "item",
})
SUBORDINATE_ANCHORS: frozenset[str] = frozenset({"eq", "fig", "tab", "item"})
STANDARD_PREFIXES: frozenset[str] = (
    SEMANTIC_PREFIXES | {PROOF_PREFIX, SRC_PREFIX} | NAVIGATION_PREFIXES
)

ENVIRONMENT_PREFIXES: dict[str, frozenset[str]] = {
    "proof": frozenset({"prf"}),
    "conjecture": frozenset({"conj"}),
    "theorem": frozenset({"thm", "src", "cex"}),
    "conditionaltheorem": frozenset({"thm", "src", "cex"}),
    "lemma": frozenset({"lem", "src", "cex"}),
    "proposition": frozenset({"prop", "src", "cex"}),
    "corollary": frozenset({"cor", "src", "cex"}),
    "definition": frozenset({"def", "con", "src", "not", "conv"}),
    "counterexample": frozenset({"cex"}),
    "example": frozenset({"ex", "cex"}),
    "remark": frozenset({"rem", "src", "cex", "warn", "obs"}),
    "construction": frozenset({"con", "def"}),
    "convention": frozenset({"conv"}),
    "notation": frozenset({"not"}),
    "question": frozenset({"question"}),
    "openquestion": frozenset({"question"}),
    "problem": frozenset({"prob"}),
    "obligation": frozenset({"obl"}),
    "exercise": frozenset({"exercise"}),
    "assumption": frozenset({"assump"}),
    "hypothesis": frozenset({"hyp"}),
    "claim": frozenset({"claim"}),
    "observation": frozenset({"obs"}),
    "warning": frozenset({"warn"}),
    "proposal": frozenset({"proposal"}),
    "tool": frozenset({"tool"}),
    "scope": frozenset({"scope"}),
    "clause": frozenset({"clause"}),
    "manuscriptinput": frozenset({"input", "src"}),
    "principle": frozenset({"claim", "prop", "thm", "rem"}),
    "blank": frozenset({"claim", "thm", "lem", "prop", "cor", "def", "rem", "src"}),
    "chapter": frozenset({"chap", "app"}),
    "section": frozenset({"sec", "subsec", "app"}),
    "subsection": frozenset({"sec", "subsec", "app"}),
    "subsubsection": frozenset({"sec", "subsec", "app"}),
    "item": frozenset({"item"}),
    "anchor": NAVIGATION_PREFIXES,
}

HISTORICAL_PARTS: frozenset[str] = frozenset({
    "history", "planning-history", "legacy-manuscript", "archived",
})

SLUG_RE = re.compile(r"[a-z0-9][a-z0-9._-]*\Z")
KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9._-]*\Z")
DOC_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
HASH_SEGMENT_RE = re.compile(r"v?[0-9a-f]{10,}\Z")
NAV_SLUG_PREFIX_RE = re.compile(r"(eq|sec|fig|tab)(?:-|\Z)")
META_LINE_RE = re.compile(r"(?m)^[ \t]*%[ \t]*@([\w-]+):[ \t]*(.*)$")
REFERENCE_CMD_RE = re.compile(
    r"\\(" + "|".join(sorted(REFERENCE)) + r")(?![A-Za-z@])"
)
TILDE_ID_RE = re.compile(r"(?<!\\)~([A-Za-z][A-Za-z0-9:._-]*)(?![A-Za-z0-9:._-])")
INLINE_CODE_RE = re.compile(r"(?<!`)(`+)(?!`)(.*?)(?<!`)\1(?!`)", re.S)
PURE_MD_CMD_RE = re.compile(
    r"\s*(?:\\(?:mention|hiddenmention|use|hiddenuse)\s*(?:\[short\]\s*)?\{[^{}]*\}\s*)+"
)


def label_kind(label: str) -> str:
    """Match manuscript_graph.py's label_kind classification exactly."""
    parts = label.split(":")
    if parts[0] in NAVIGATION:
        return parts[0]
    if parts[0] == "current-eq":
        return "eq"
    for part in parts[1:]:
        match = re.match(r"(eq|sec|fig|tab)(?:-|$)", part)
        if match:
            return match[1]
    return parts[0]


def _check_slug(slug: str, errors: list[str], *, check_nav_collision: bool = False) -> None:
    if not slug:
        errors.append("empty label slug")
        return
    if ":" in slug:
        errors.append("nested colons are forbidden in label slug")
    if not SLUG_RE.fullmatch(slug):
        errors.append("slug must be lowercase ASCII matching [a-z0-9][a-z0-9._-]*")
    for seg in re.split(r"[:._-]", slug):
        if seg and HASH_SEGMENT_RE.fullmatch(seg):
            errors.append(f"contains hash-like segment {seg!r}")
    if check_nav_collision and NAV_SLUG_PREFIX_RE.match(slug):
        errors.append(
            f"non-navigation slug {slug!r} begins with navigation token (eq-/sec-/fig-/tab-)"
        )


def validate_label(
    label: str,
    environment: str | None = None,
    *,
    scope: str = "notes",
    is_principal: bool = False,
) -> list[str]:
    """Validate an authored SemanTeX label against canonical naming rules.

    Returns a list of violation descriptions; an empty list means valid.
    """
    errors: list[str] = []
    if not isinstance(label, str) or not ID.fullmatch(label):
        return [f"invalid SemanTeX identifier {label!r}"]

    env = environment.rstrip("*") if isinstance(environment, str) else None
    parts = label.split(":")

    # 1. Reference provenance overlay proofs: prf:ref:<KEY>:<short-slug>
    if len(parts) >= 2 and parts[0] == "prf" and parts[1] == "ref":
        if scope != "references":
            errors.append("prf:ref: overlay labels are only allowed in references/<KEY>/audit/")
        if len(parts) != 4:
            errors.append("proof provenance overlay must have format prf:ref:<KEY>:<short-slug>")
            for part in parts[2:]:
                for seg in re.split(r"[._-]", part):
                    if seg and HASH_SEGMENT_RE.fullmatch(seg):
                        errors.append(f"contains hash-like segment {seg!r}")
        else:
            _, _, key, slug = parts
            if not KEY_RE.fullmatch(key):
                errors.append(f"invalid reference key {key!r} in prf:ref: label")
            _check_slug(slug, errors, check_nav_collision=True)
        if env is not None and env != "proof":
            errors.append(f"prf:ref: label requires proof environment, got {env!r}")
        return errors

    # 2. Reference provenance overlay statements: ref:<KEY>:<short-slug>
    if parts[0] == "ref":
        if scope != "references":
            errors.append("ref: overlay labels are only allowed in references/<KEY>/audit/")
        if len(parts) != 3:
            errors.append("provenance overlay must have format ref:<KEY>:<short-slug>")
            for part in parts[1:]:
                for seg in re.split(r"[._-]", part):
                    if seg and HASH_SEGMENT_RE.fullmatch(seg):
                        errors.append(f"contains hash-like segment {seg!r}")
        else:
            _, key, slug = parts
            if not KEY_RE.fullmatch(key):
                errors.append(f"invalid reference key {key!r} in ref: label")
            _check_slug(slug, errors, check_nav_collision=True)
        if env == "proof":
            errors.append("proof provenance overlay must use prf:ref:<KEY>:<short-slug>")
        return errors

    # 3. Background PDF locators: loc:<doc>:<short-slug>
    if parts[0] == "loc":
        if len(parts) != 3:
            errors.append("PDF locator must have format loc:<doc>:<short-slug>")
        else:
            _, doc, slug = parts
            if not DOC_RE.fullmatch(doc):
                errors.append(f"invalid locator document id {doc!r}")
            _check_slug(slug, errors)
        if env is not None and env != "pdf-locator":
            errors.append(f"loc: prefix is reserved for PDF locators, not {env!r}")
        return errors

    # 4. Explicit unresolved gaps: gap:<short-slug>
    if parts[0] == "gap":
        if len(parts) != 2:
            errors.append("unresolved gap must have format gap:<short-slug>")
        else:
            _check_slug(parts[1], errors)
        if env is not None and env != "unresolved":
            errors.append(f"gap: prefix is reserved for workflow/unresolved.json, not {env!r}")
        return errors

    # 5. Standard authored labels: <kind>:<short-slug>
    if len(parts) < 2:
        errors.append("missing <kind>: prefix")
        return errors

    prefix = parts[0]
    if prefix not in STANDARD_PREFIXES:
        errors.append(f"non-standard prefix {prefix!r}")

    if len(parts) > 2:
        errors.append("nested colons are forbidden in standard authored labels (use <kind>:<short-slug>)")
        for part in parts[1:]:
            for seg in re.split(r"[._-]", part):
                if seg and HASH_SEGMENT_RE.fullmatch(seg):
                    errors.append(f"contains hash-like segment {seg!r}")
        slug = ":".join(parts[1:])
        if any(c.isupper() for c in slug):
            errors.append("slug must be lowercase ASCII matching [a-z0-9][a-z0-9._-]*")
    else:
        slug = parts[1]
        is_nav = prefix in NAVIGATION_PREFIXES
        _check_slug(slug, errors, check_nav_collision=not is_nav)

    # Environment compatibility check
    if env is not None and env in ENVIRONMENT_PREFIXES and prefix in STANDARD_PREFIXES:
        allowed = ENVIRONMENT_PREFIXES[env]
        if prefix not in allowed:
            # Subordinate anchors (eq:, fig:, tab:, item:) may appear inside
            # semantic or heading environments when they are not principal labels.
            subordinate_ok = (
                not is_principal
                and prefix in SUBORDINATE_ANCHORS
                and env != "item"
            )
            if not subordinate_ok:
                errors.append(
                    f"prefix {prefix!r} is incompatible with environment {env!r} "
                    f"(expected one of: {', '.join(sorted(allowed))})"
                )

    return errors


def is_historical_path(relative: str) -> bool:
    return bool(HISTORICAL_PARTS & set(Path(relative).parts))


def lint_labels(
    graph: Graph,
    *,
    scopes: set[str] | None = None,
    active_only: bool = False,
) -> dict:
    """Audit all live authored labels (and live same-frame aliases) in the graph."""
    allowed_scopes = scopes if scopes is not None else {"draft", "notes", "references"}
    violations: list[dict] = []
    by_reason: Counter[str] = Counter()
    checked = 0

    def check_entry(
        label: str,
        *,
        source_label: str,
        file: str,
        line: int,
        scope: str,
        environment: str | None,
        kind: str,
        is_alias: bool,
    ) -> None:
        nonlocal checked
        if scope not in allowed_scopes:
            return
        if active_only and is_historical_path(file):
            return
        checked += 1
        is_principal = (label in graph.proofs) or (kind not in NAVIGATION)
        reasons = validate_label(
            label, environment, scope=scope, is_principal=is_principal
        )
        if reasons:
            for reason in reasons:
                bucket = (
                    "contains hash-like segment"
                    if reason.startswith("contains hash-like segment")
                    else reason
                )
                by_reason[bucket] += 1
            violations.append({
                "id": label,
                "source_label": source_label,
                "file": file,
                "line": line,
                "scope": scope,
                "environment": environment,
                "kind": kind,
                "is_alias": is_alias,
                "reasons": reasons,
            })

    for label in sorted(graph.nodes):
        node = graph.nodes[label]
        if node.get("origin") != "authored":
            continue
        check_entry(
            label,
            source_label=node.get("source_label", label),
            file=node["file"],
            line=node["line"],
            scope=node["scope"],
            environment=node.get("environment"),
            kind=node["kind"],
            is_alias=False,
        )

    for alias in sorted(graph.alias_declarations):
        if alias in graph.unit_redirects:
            continue
        decl = graph.alias_declarations[alias]
        canonical = graph.nodes.get(decl["canonical_id"], {})
        check_entry(
            alias,
            source_label=decl.get("source_label", alias),
            file=decl["file"],
            line=decl["line"],
            scope=canonical.get("scope", decl["file"].split("/", 1)[0]),
            environment=decl.get("environment") or canonical.get("environment"),
            kind=decl.get("kind", canonical.get("kind", "")),
            is_alias=True,
        )

    violations.sort(key=lambda item: (item["file"], item["line"], item["id"]))
    return {
        "checked": checked,
        "valid": checked - len(violations),
        "violation_count": len(violations),
        "by_reason": dict(sorted(by_reason.items(), key=lambda kv: (-kv[1], kv[0]))),
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Exact span helpers for TeX and Markdown
# ---------------------------------------------------------------------------

def argument_span(text: str, pos: int) -> tuple[str, int, int, int]:
    """Parse a braced LaTeX argument and return (value, val_start, val_end, after_close)."""
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos == len(text) or text[pos] != "{":
        raise ValueError("annotation requires a literal brace argument")
    value, end = argument(text, pos)
    inner_start = pos + 1
    inner_end = end - 1
    raw_inner = text[inner_start:inner_end]
    lead = len(raw_inner) - len(raw_inner.lstrip())
    trail = len(raw_inner) - len(raw_inner.rstrip())
    val_start = inner_start + lead
    val_end = inner_end - trail
    return value, val_start, val_end, end


def option_value_span(text: str, span: tuple[int, int]) -> tuple[str, int, int]:
    """Return (trimmed_value, val_start, val_end) inside a key_options value span."""
    start, end = span
    if start < end and text[start] == "{":
        val, v_start, v_end, _ = argument_span(text, start)
        return val, v_start, v_end
    raw_val = text[start:end]
    lead = len(raw_val) - len(raw_val.lstrip())
    trail = len(raw_val) - len(raw_val.rstrip())
    return raw_val.strip(), start + lead, end - trail


def apply_edits(raw: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply non-overlapping character-offset edits right-to-left."""
    if not edits:
        return raw
    ordered = sorted(edits, key=lambda item: (item[0], item[1]))
    for i in range(1, len(ordered)):
        if ordered[i - 1][1] > ordered[i][0]:
            raise ValueError(
                f"overlapping edits detected: {ordered[i - 1]} and {ordered[i]}"
            )
    updated = raw
    for start, end, replacement in reversed(ordered):
        updated = updated[:start] + replacement + updated[end:]
    return updated


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ref_overlay_prefix(label: str) -> str | None:
    """Return 'prf:ref:<KEY>:' or 'ref:<KEY>:' if present, else None."""
    parts = label.split(":")
    if len(parts) >= 4 and parts[0] == "prf" and parts[1] == "ref":
        return f"prf:ref:{parts[2]}:"
    if len(parts) >= 3 and parts[0] == "ref":
        return f"ref:{parts[1]}:"
    return None


def _collect_md_files(root: Path) -> list[str]:
    """Collect every Markdown file to update, except under archived/."""
    found: set[str] = set()
    for subtree in ("draft", "notes", "workflow", "docs", ".agents"):
        base = root / subtree
        if base.is_dir() and not base.is_symlink():
            for path in base.rglob("*.md"):
                if path.is_symlink() or not path.is_file():
                    continue
                if is_archived_source(root, path):
                    continue
                found.add(path.relative_to(root).as_posix())
    refs_dir = root / "references"
    if refs_dir.is_dir() and not refs_dir.is_symlink():
        for audit_dir in sorted(refs_dir.glob("*/audit")):
            if audit_dir.is_symlink() or not audit_dir.is_dir():
                continue
            for path in audit_dir.rglob("*.md"):
                if path.is_symlink() or not path.is_file():
                    continue
                if is_archived_source(root, path):
                    continue
                found.add(path.relative_to(root).as_posix())
    for top_name in ("AGENTS.md", "STYLE.md", "STYLE-project.md", "STYLE-examples.md"):
        top = root / top_name
        if top.is_file() and not top.is_symlink():
            found.add(top_name)
    return sorted(found)


def _mask_markdown_blocks(raw: str) -> str:
    """Mask HTML comments, fenced code blocks, and indented code blocks (preserving offsets)."""
    chars = list(raw)

    def hide(start: int, end: int) -> None:
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "

    for comment in re.finditer(r"<!--.*?(?:-->|\Z)", raw, re.S):
        hide(comment.start(), comment.end())
    text = "".join(chars)
    fence, offset = None, 0
    for line in text.splitlines(keepends=True):
        marker = re.match(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            hide(offset, offset + len(line))
            if (
                marker
                and marker[1][0] == fence[0]
                and len(marker[1]) >= len(fence)
                and not marker[2].strip()
            ):
                fence = None
        elif marker:
            fence = marker[1]
            hide(offset, offset + len(line))
        elif line.startswith(("    ", "\t")) and not re.match(
            r"^[ \t]+(?:[-*+]|\d+[.)])\s+", line
        ):
            hide(offset, offset + len(line))
        offset += len(line)
    return "".join(chars)


def _plan_md_file(
    raw: str,
    mapping: dict[str, str],
    md_bindings: dict[str, str],
    *,
    read_only: bool = False,
) -> tuple[str, dict[str, str], bool]:
    """Plan exact Markdown edits and updated per-file reference bindings.

    Returns (updated_text, updated_bindings, bindings_changed).
    """
    new_bindings = dict(md_bindings)
    # Precompute bindings that will still point to an unrenamed or different target
    rewritten_binding_keys: set[str] = set()
    kept_binding_targets: dict[str, str] = {}

    if read_only:
        # Hash-pinned evidence file: never alter bytes; keep/add reference bindings.
        masked_text = _mask_markdown_blocks(raw)
        # Mask non-pure-SemanTeX inline code spans just like scan_markdown.
        chars = list(masked_text)
        for code in INLINE_CODE_RE.finditer(masked_text):
            if not PURE_MD_CMD_RE.fullmatch(code[2]):
                for i in range(code.start(), code.end()):
                    if chars[i] != "\n":
                        chars[i] = " "
        scan_text = "".join(chars)
        for match in MARKDOWN_REFERENCE.finditer(scan_text):
            try:
                _, after = reference_option(scan_text, match.end(), match[1])
                original, _ = argument(scan_text, after)
            except ValueError:
                continue
            target = md_bindings.get(original, original)
            if target in mapping:
                new_bindings[original] = mapping[target]
        for k, v in list(new_bindings.items()):
            if v in mapping:
                new_bindings[k] = mapping[v]
        return raw, new_bindings, (new_bindings != md_bindings)

    masked_blocks = _mask_markdown_blocks(raw)
    # Build two views:
    # 1. Inline code spans (handling pure SemanTeX command spans AND exact `old_id` spans)
    # 2. Outside inline code spans (bare \mention{...} etc.)
    edits: list[tuple[int, int, str]] = []
    outside_chars = list(masked_blocks)

    # First pass over bindings to know which binding keys are active and will remain
    # bound to a DIFFERENT target (not in mapping).
    static_bindings = {
        k: v for k, v in md_bindings.items() if v not in mapping
    }

    def rewrite_md_ref(original: str, v_start: int, v_end: int) -> None:
        target = md_bindings.get(original, original)
        if target not in mapping:
            return
        new_target = mapping[target]
        # Avoid hijacking by a static binding key in this Markdown file
        if new_target in static_bindings and static_bindings[new_target] != new_target:
            kept_binding_targets[original] = new_target
            return
        if new_target != original:
            edits.append((v_start, v_end, new_target))
        if original in md_bindings:
            rewritten_binding_keys.add(original)

    for code in INLINE_CODE_RE.finditer(masked_blocks):
        c_start, c_end = code.start(), code.end()
        for i in range(c_start, c_end):
            if outside_chars[i] != "\n":
                outside_chars[i] = " "
        inner = code[2]
        inner_offset = code.start(2)
        if PURE_MD_CMD_RE.fullmatch(inner):
            for match in MARKDOWN_REFERENCE.finditer(inner):
                try:
                    _, after = reference_option(inner, match.end(), match[1])
                    original, v_start, v_end, _ = argument_span(inner, after)
                except ValueError:
                    continue
                rewrite_md_ref(original, inner_offset + v_start, inner_offset + v_end)
        elif inner in mapping:
            edits.append((inner_offset, inner_offset + len(inner), mapping[inner]))

    outside_text = "".join(outside_chars)
    for match in MARKDOWN_REFERENCE.finditer(outside_text):
        try:
            _, after = reference_option(outside_text, match.end(), match[1])
            original, v_start, v_end, _ = argument_span(outside_text, after)
        except ValueError:
            continue
        rewrite_md_ref(original, v_start, v_end)

    updated = apply_edits(raw, edits)

    # Reconcile reference-bindings.json for this Markdown file:
    # - Drop any binding key whose active uses were rewritten directly to new_target.
    # - Update any remaining binding whose value is in mapping.
    # - Add kept_binding_targets (if shadowed by a static binding).
    # - Drop any trivial identity entry k == v.
    final_bindings: dict[str, str] = {}
    for k, v in md_bindings.items():
        if k in rewritten_binding_keys and k not in kept_binding_targets:
            continue
        nv = mapping.get(v, v)
        if nv != k:
            final_bindings[k] = nv
    for k, v in kept_binding_targets.items():
        if v != k:
            final_bindings[k] = v

    return updated, final_bindings, (final_bindings != md_bindings)


def _plan_tex_file(
    graph: Graph,
    relative: str,
    raw: str,
    mapping: dict[str, str],
    *,
    sync_native: bool,
    doc_contexts: dict[str, dict],
    label_namespaces: dict[str, dict[str, str]],
    reference_bindings: dict[str, dict[str, str]],
    label_aliases: dict[str, dict[str, str]],
) -> dict:
    """Plan exact TeX edits and registry updates for one authored .tex file."""
    literal = literal_mask(raw)
    text = mask_comments(literal)
    contexts = re.findall(r"\\SemanTeXContext\s*\{([^{}]+)\}", text)
    ctx_id = contexts[0] if contexts else None

    if ctx_id is not None and ctx_id in doc_contexts:
        ctx_rec = doc_contexts[ctx_id]
        namespace = dict(ctx_rec.get("labels", {}))
        bindings = dict(ctx_rec.get("references", {}))
        native_aliases = dict(ctx_rec.get("aliases", {}))
    else:
        namespace = dict(label_namespaces.get(relative, {}))
        bindings = dict(reference_bindings.get(relative, {}))
        native_aliases = dict(label_aliases.get(relative, {}))

    declared = dict(graph.declarations_by_file.get(relative, {}))

    def reference_target(label: str) -> str:
        return namespace.get(label, bindings.get(label, label))

    # First pass: scan external reference tokens used directly in this file
    # (not in declared) so local native rewrites never steal their spellings.
    external_direct_targets: set[str] = set()
    external_raw_spellings: set[str] = set()
    pos = 0
    while match := TOKEN.search(text, pos):
        cmd = match[1]
        if cmd == "cite":
            _, pos = optional_argument(text, match.end())
            _, pos = argument(text, pos)
            continue
        if cmd == "item":
            pos = match.end()
            continue
        star = match.end()
        if star < len(text) and text[star] == "*" and (cmd in HEADINGS or cmd in REFERENCE):
            star += 1
        if cmd in REFERENCE:
            _, star = reference_option(text, star, cmd)
        if cmd == "label" or cmd in HEADINGS:
            _, star = optional_argument(text, star)
        first, pos = argument(text, star)
        if cmd == "begin" and first in {"clause", "enumerate", "itemize", "description", "enumerate*", "itemize*", "description*"}:
            _, pos = optional_argument(text, pos)
        if cmd == "begin" and first == "proof":
            span, pos = optional_argument(text, pos)
            opts, _ = key_options(text, span, {"label", "proves", "heading", "description"})
            proves = opts.get("proves", "")
            if proves and proves not in declared:
                external_raw_spellings.add(proves)
                target = reference_target(proves)
                external_direct_targets.add(mapping.get(target, target))
        elif cmd in REFERENCE:
            if first not in declared:
                external_raw_spellings.add(first)
                target = reference_target(first)
                external_direct_targets.add(mapping.get(target, target))
    for meta in META_LINE_RE.finditer(literal):
        mkey, mval = meta[1], meta[2].strip()
        if mkey == "proof" and mval and mval not in declared:
            external_raw_spellings.add(mval)
            target = reference_target(mval)
            external_direct_targets.add(mapping.get(target, target))
        elif mkey in {"related", "supersedes"}:
            for item in (v.strip() for v in mval.split(",") if v.strip()):
                if item not in declared:
                    external_raw_spellings.add(item)
                    target = reference_target(item)
                    external_direct_targets.add(mapping.get(target, target))

    # Phase 1: decide desired native spelling for every declaration in this file.
    desired: dict[str, str] = {}
    for native, qid in declared.items():
        if qid not in mapping:
            desired[native] = native
            continue
        new_qid = mapping[qid]
        node_rec = graph.nodes.get(qid) or graph.alias_declarations.get(qid)
        canonical_id = graph.resolve_id(qid)
        canonical_rec = graph.nodes.get(canonical_id, {})
        node_env = (node_rec.get("environment") if node_rec else None) or canonical_rec.get("environment")
        node_scope = canonical_rec.get("scope", relative.split("/", 1)[0])
        node_kind = (node_rec.get("kind") if node_rec else None) or canonical_rec.get("kind", "")
        is_principal = (qid in graph.proofs) or (node_kind not in NAVIGATION)
        native_invalid = bool(
            validate_label(native, node_env, scope=node_scope, is_principal=is_principal)
        )
        want_rewrite = (native == qid) or sync_native or native_invalid
        if want_rewrite:
            bound_target = bindings.get(new_qid)
            bound_conflict = (
                bound_target is not None
                and mapping.get(bound_target, bound_target) != new_qid
            )
            ext_conflict = (
                new_qid in external_direct_targets
                and new_qid not in declared
            )
            if bound_conflict or ext_conflict:
                desired[native] = native
            else:
                desired[native] = new_qid
        else:
            desired[native] = native

    # Phase 2: resolve any simultaneous collisions among desired natives.
    while True:
        counts = Counter(desired.values())
        changed = False
        for native, target_native in list(desired.items()):
            if counts[target_native] > 1 and target_native != native:
                desired[native] = native
                changed = True
        if not changed:
            break

    # Compute the new labels map for this file so we know exact shadowing rules.
    new_labels: dict[str, str] = {}
    for native, old_qid in namespace.items():
        if native in declared:
            new_labels[desired[native]] = mapping.get(old_qid, old_qid)
        else:
            new_labels[native] = mapping.get(old_qid, old_qid)
    for native, old_qid in declared.items():
        new_native = desired[native]
        new_qid = mapping.get(old_qid, old_qid)
        if ctx_id is not None or new_native != new_qid:
            new_labels[new_native] = new_qid

    # Track reference-binding adjustments for this file.
    added_bindings: dict[str, str] = {}
    rewritten_identity_bindings: set[str] = set()

    def rewrite_ref(ref_arg: str, *, allow_add_binding: bool = True) -> str:
        # Case A: locally declared native label
        if ref_arg in declared:
            return desired[ref_arg]
        # Case B: non-declared key present in namespace or bindings
        resolved = reference_target(ref_arg)
        if resolved not in mapping:
            return ref_arg
        new_target = mapping[resolved]
        # Check if writing new_target directly in .tex would be shadowed by a
        # local native label pointing elsewhere, or by a static binding key.
        shadowed_by_local = (
            new_target in new_labels and new_labels[new_target] != new_target
        )
        static_binding_conflict = (
            new_target in bindings
            and new_target not in declared
            and mapping.get(bindings[new_target], bindings[new_target]) != new_target
        )
        if ref_arg in bindings and ref_arg != resolved:
            # Preserve local alias spelling in .tex; update references[ref_arg] = new_target.
            return ref_arg
        # Direct global spelling (ref_arg == resolved)
        if shadowed_by_local or static_binding_conflict:
            if allow_add_binding:
                added_bindings[ref_arg] = new_target
            return ref_arg
        if ref_arg in bindings:
            rewritten_identity_bindings.add(ref_arg)
        return new_target

    edits: list[tuple[int, int, str]] = []

    def scan_description(d_start: int, d_end: int) -> None:
        snippet = text[d_start:d_end]
        covered: list[tuple[int, int]] = []
        for rmatch in REFERENCE_CMD_RE.finditer(snippet):
            try:
                _, after_option = reference_option(snippet, rmatch.end(), rmatch[1])
                arg_val, v_start, v_end, after = argument_span(snippet, after_option)
            except ValueError:
                continue
            covered.append((rmatch.start(), after))
            new_val = rewrite_ref(arg_val, allow_add_binding=False)
            if new_val == arg_val and arg_val in mapping:
                new_val = mapping[arg_val]
            if new_val != arg_val:
                edits.append((d_start + v_start, d_start + v_end, new_val))
        for tmatch in TILDE_ID_RE.finditer(snippet):
            t_start, t_end = tmatch.start(1), tmatch.end(1)
            if any(cs <= t_start and t_end <= ce for cs, ce in covered):
                continue
            tok = tmatch.group(1)
            while (
                tok.endswith(".")
                and tok not in mapping
                and tok not in declared
                and tok not in bindings
            ):
                tok = tok[:-1]
                t_end -= 1
            if not tok:
                continue
            new_tok = rewrite_ref(tok, allow_add_binding=False)
            if new_tok == tok and tok in mapping:
                new_tok = mapping[tok]
            if new_tok != tok:
                edits.append((d_start + t_start, d_start + t_end, new_tok))

    # Main token walk (mirrors Graph.scan exactly)
    pos = 0
    while match := TOKEN.search(text, pos):
        cmd = match[1]
        if cmd == "cite":
            _, pos = optional_argument(text, match.end())
            _, pos = argument(text, pos)
            continue
        if cmd == "item":
            pos = match.end()
            continue
        star = match.end()
        if star < len(text) and text[star] == "*" and (cmd in HEADINGS or cmd in REFERENCE):
            star += 1
        desc_span = None
        if cmd in REFERENCE:
            _, star = reference_option(text, star, cmd)
        if cmd == "label":
            desc_span, star = optional_argument(text, star)
        elif cmd in HEADINGS:
            _, star = optional_argument(text, star)
        first, v_start, v_end, pos = argument_span(text, star)
        if cmd in HEADINGS:
            continue
        if cmd == "begin":
            if first in {"clause", "enumerate", "itemize", "description", "enumerate*", "itemize*", "description*"}:
                _, pos = optional_argument(text, pos)
            if first == "proof":
                span, pos = optional_argument(text, pos)
                opts, spans = key_options(text, span, {"label", "proves", "heading", "description"})
                if "label" in spans:
                    pval, ps, pe = option_value_span(text, spans["label"])
                    new_pval = desired.get(pval, pval)
                    if new_pval != pval:
                        edits.append((ps, pe, new_pval))
                if "proves" in spans:
                    cval, cs, ce = option_value_span(text, spans["proves"])
                    new_cval = rewrite_ref(cval)
                    if new_cval != cval:
                        edits.append((cs, ce, new_cval))
                for opt_key in ("description", "heading"):
                    if opt_key in spans:
                        os_start, os_end = spans[opt_key]
                        scan_description(os_start, os_end)
            continue
        if cmd == "end":
            continue
        if cmd in REFERENCE:
            new_ref = rewrite_ref(first)
            if new_ref != first:
                edits.append((v_start, v_end, new_ref))
            continue
        # cmd == "label"
        new_lbl = desired.get(first, first)
        if new_lbl != first:
            edits.append((v_start, v_end, new_lbl))
        if desc_span is not None:
            scan_description(desc_span[0], desc_span[1])

    # Metadata comments (% @proof:, % @related:, % @supersedes:)
    for meta in META_LINE_RE.finditer(literal):
        mkey = meta[1]
        if mkey not in {"proof", "related", "supersedes"}:
            continue
        val_raw = meta[2]
        val_offset = meta.start(2)
        if mkey == "proof":
            stripped = val_raw.strip()
            if stripped:
                lead = len(val_raw) - len(val_raw.lstrip())
                trail = len(val_raw) - len(val_raw.rstrip())
                new_val = rewrite_ref(stripped)
                if new_val != stripped:
                    edits.append(
                        (val_offset + lead, val_offset + len(val_raw) - trail, new_val)
                    )
        else:
            for piece in re.finditer(r"[^,]+", val_raw):
                chunk = piece.group(0)
                stripped = chunk.strip()
                if not stripped:
                    continue
                lead = len(chunk) - len(chunk.lstrip())
                trail = len(chunk) - len(chunk.rstrip())
                new_val = rewrite_ref(stripped)
                if new_val != stripped:
                    edits.append((
                        val_offset + piece.start() + lead,
                        val_offset + piece.end() - trail,
                        new_val,
                    ))

    updated_raw = apply_edits(raw, edits)

    # Recompute final references map for this file.
    new_references: dict[str, str] = {}
    for ref_key, old_target in bindings.items():
        new_target = mapping.get(old_target, old_target)
        if ref_key in declared:
            # Key was also a declared native label.
            if desired[ref_key] != ref_key:
                # Native was rewritten; drop obsolete binding key.
                continue
            # Native kept; labels[ref_key] already binds it identically.
            continue
        if ref_key in rewritten_identity_bindings:
            # Direct global ref rewritten in .tex; drop trivial entry.
            continue
        if ref_key == new_target and ref_key not in new_labels:
            # Now redundant identity binding.
            continue
        new_references[ref_key] = new_target
    for ref_key, new_target in added_bindings.items():
        if ref_key != new_target or ref_key in new_labels:
            new_references[ref_key] = new_target

    # Consistency invariant (semantex_runtime.py line 142)
    for key in set(new_labels) & set(new_references):
        if new_labels[key] != new_references[key]:
            raise ValueError(
                f"{relative}: internal rename conflict on {key}: "
                f"label={new_labels[key]} vs reference={new_references[key]}"
            )

    new_aliases = {
        desired.get(a, a): desired.get(p, p)
        for a, p in native_aliases.items()
    }

    native_rewrites = {k: v for k, v in desired.items() if k != v}
    tex_changed = updated_raw != raw
    context_changed = (
        new_labels != namespace
        or new_references != bindings
        or new_aliases != native_aliases
    )

    return {
        "relative": relative,
        "ctx_id": ctx_id,
        "updated_raw": updated_raw,
        "tex_changed": tex_changed,
        "context_changed": context_changed,
        "affected": tex_changed or context_changed,
        "desired": desired,
        "native_rewrites": native_rewrites,
        "new_labels": new_labels,
        "new_references": new_references,
        "new_aliases": new_aliases,
    }


# ---------------------------------------------------------------------------
# Fast in-place cache patchers (RAG SQLite + Graph SQLite)
# ---------------------------------------------------------------------------

def patch_rag_indexes(root: Path, mapping: dict[str, str]) -> dict[str, int]:
    """Rename unit IDs in-place across every existing RAG SQLite index.

    Uses a two-phase UPDATE inside a single transaction so swaps (A->B, B->A)
    and chains (A->B, B->C) succeed atomically with ZERO vector recomputation.
    """
    rag_dir = root / "build/semantex/rag"
    patched: dict[str, int] = {}
    if not rag_dir.is_dir():
        return patched
    sentinel = f"__semantex_rename_{uuid.uuid4().hex}__:"
    for index_path in sorted(rag_dir.glob("*/index.sqlite3")):
        if not index_path.is_file() or not index_path.stat().st_size:
            continue
        profile = index_path.parent.name
        db = sqlite3.connect(index_path, timeout=30)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                tables = {
                    row[0]
                    for row in db.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if "units" not in tables:
                    continue
                existing = {row[0] for row in db.execute("SELECT id FROM units")}
                to_update = [
                    (old_id, new_id)
                    for old_id, new_id in mapping.items()
                    if old_id in existing
                ]
                if not to_update:
                    patched[profile] = 0
                    continue
                # Phase 1: move all renamed IDs to collision-free sentinel IDs
                db.executemany(
                    "UPDATE units SET id = ? WHERE id = ?",
                    [(sentinel + old_id, old_id) for old_id, _ in to_update],
                )
                # Drop any dead/orphaned rows whose ID collides with a target new_id
                db.executemany(
                    "DELETE FROM units WHERE id = ?",
                    [(new_id,) for _, new_id in to_update],
                )
                # Phase 2: move sentinel IDs to final target IDs
                db.executemany(
                    "UPDATE units SET id = ? WHERE id = ?",
                    [(new_id, sentinel + old_id) for old_id, new_id in to_update],
                )
                patched[profile] = len(to_update)
        finally:
            db.close()
    return patched


def _build_mini_graph(
    root: Path,
    before_graph: Graph,
    affected_tex: list[str],
    affected_md: list[str],
    *,
    doc_contexts: dict[str, dict],
    label_namespaces: dict[str, dict[str, str]],
    reference_bindings: dict[str, dict[str, str]],
    label_aliases: dict[str, dict[str, str]],
) -> Graph:
    """Re-scan ONLY affected .tex and .md files using Graph's exact scanner."""
    mini = Graph.__new__(Graph)
    mini.__dict__.update(
        root=root,
        _scan_store=None,
        overlays={},
        label_namespaces=label_namespaces,
        reference_bindings=reference_bindings,
        label_aliases=label_aliases,
        document_contexts=doc_contexts,
        context_files={},
        nodes={},
        edges={},
        direct_edges={},
        errors=[],
        warnings=[],
        declarations_by_file={},
        native_aliases_by_file={},
        aliases={},
        alias_declarations={},
        unit_redirects={},
        redirect_evidence=set(),
        _declarations={},
        _pending_aliases={},
        occurrences=[],
        description_spans={},
        item_inventory={},
        source_audits={},
        proofs={},
        selected_proofs={},
        records={},
        files={},
        citations=[],
        pdf_pages=dict(before_graph.pdf_pages),
        papers=before_graph.papers,
        source_labels=dict(before_graph.source_labels.items()) if not isinstance(before_graph.source_labels, dict) else dict(before_graph.source_labels),
        source_spans={},
    )
    mini.reset_review_cache()
    for rel in affected_tex:
        mini.scan(root / rel)
    mini.markdown_start = len(mini.occurrences)
    for rel in affected_md:
        mini.scan_markdown(root / rel)
    mini.markdown_end = len(mini.occurrences)
    mini.finalize_aliases()
    return mini


def _canonical_tex_order(root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in authored_tex_files(root)]


def _canonical_md_order(root: Path) -> list[str]:
    paths: set[Path] = set()
    for subtree in ("draft", "notes"):
        base = root / subtree
        if base.exists():
            paths.update(base.rglob("*.md"))
    refs = root / "references"
    if refs.exists():
        for directory in refs.glob("*/audit"):
            paths.update(directory.rglob("*.md"))
    return [
        p.relative_to(root).as_posix()
        for p in sorted(paths)
        if not is_archived_source(root, p)
    ]


def _reviewed_source_from_parts(
    node: dict,
    file_bytes: bytes,
    description_spans: list[tuple[int, int]],
) -> str:
    text = file_bytes.decode("utf-8")[node["start"]:node["end"]]
    for start, end in reversed(description_spans):
        if node["start"] <= start < end <= node["end"]:
            left, right = start - node["start"], end - node["start"]
            text = text[:left] + text[right:]
    return text


def _apply_audit_provenance(
    root: Path,
    mini: Graph,
    before_graph: Graph,
    audit_jsons: dict[str, dict],
) -> None:
    """Re-apply register_source_annotation provenance fields on affected audit overlay nodes."""
    citations_by_owner: dict[str, list[dict]] = defaultdict(list)
    for citation in mini.citations:
        citations_by_owner[citation["owner"]].append(citation)

    for rel_json, data in audit_jsons.items():
        units = data.get("units", {})
        if not units:
            continue
        index_path = root / rel_json
        key = index_path.parent.parent.name
        directory = index_path.parent.relative_to(root)
        for label, annotation in units.items():
            if label not in mini.nodes:
                continue
            node = mini.nodes[label]
            prefix = f"prf:ref:{key}:" if node.get("environment") == "proof" else f"ref:{key}:"
            if not label.startswith(prefix) or not Path(node.get("file", "")).is_relative_to(directory):
                raise ValueError(f"{label}: annotations must use {prefix} IDs in this audit directory")
            targets = {
                target
                for citation in citations_by_owner.get(label, [])
                if citation["keys"] == [key]
                for target in citation["targets"]
            }
            if "source" in annotation:
                targets &= {annotation["source"]}
            if len(targets) != 1:
                raise ValueError(f"{label}: the annotation requires exactly one exact origin in {key}")
            target = before_graph.nodes[targets.pop()]
            node["provenance"] = dict(
                annotation,
                id=target["id"],
                file=target["file"],
                line=target["line"],
                page=target.get("page", False),
            )
            node["kind"] = KINDS.get(node["environment"], node["kind"])


def _compute_post_state_and_verify(
    root: Path,
    before_graph: Graph,
    mapping: dict[str, str],
    affected_tex: list[str],
    affected_md: list[str],
    *,
    doc_contexts: dict[str, dict],
    label_namespaces: dict[str, dict[str, str]],
    reference_bindings: dict[str, dict[str, str]],
    label_aliases: dict[str, dict[str, str]],
    unit_redirects: dict[str, dict],
    links_list: list[dict],
    audit_jsons: dict[str, dict],
) -> dict:
    """Re-scan affected files, validate graph isomorphism, and update redirect/link hashes."""
    mini = _build_mini_graph(
        root,
        before_graph,
        affected_tex,
        affected_md,
        doc_contexts=doc_contexts,
        label_namespaces=label_namespaces,
        reference_bindings=reference_bindings,
        label_aliases=label_aliases,
    )
    if mini.errors:
        raise ValueError("post-rename scan failed:\n" + "\n".join(mini.errors))

    affected_tex_set = set(affected_tex)
    affected_md_set = set(affected_md)

    # Re-apply audit overlay provenance on affected ref: nodes.
    _apply_audit_provenance(root, mini, before_graph, audit_jsons)

    # Build post-rename live same-frame aliases & alias declarations.
    post_live_aliases: dict[str, str] = {}
    post_live_alias_decls: dict[str, dict] = {}
    for alias, decl in before_graph.alias_declarations.items():
        if alias in before_graph.unit_redirects:
            continue
        if decl["file"] in affected_tex_set:
            continue
        post_live_aliases[alias] = before_graph.aliases[alias]
        post_live_alias_decls[alias] = decl
    post_live_aliases.update(mini.aliases)
    post_live_alias_decls.update(mini.alias_declarations)

    # Resolve redirect chains against post_live_aliases.
    def resolve_redirect(value: str) -> str:
        seen: set[str] = set()
        while value in unit_redirects:
            if value in seen:
                raise ValueError(f"redirect cycle at {value}")
            seen.add(value)
            value = unit_redirects[value]["target"]
        return post_live_aliases.get(value, value)

    post_aliases: dict[str, str] = dict(post_live_aliases)
    post_alias_decls: dict[str, dict] = dict(post_live_alias_decls)
    redirects_by_target: dict[str, list[str]] = defaultdict(list)
    for retired, record in unit_redirects.items():
        terminal = resolve_redirect(retired)
        post_aliases[retired] = terminal
        redirects_by_target[terminal].append(retired)

    def resolve_id(value: str) -> str:
        return post_aliases.get(value, value)

    # Build full set of valid post-rename node IDs.
    old_removed_nodes = {
        label
        for rel in affected_tex_set
        for label in before_graph.declarations_by_file.get(rel, {}).values()
        if label in before_graph.nodes
    }
    post_node_ids = (set(before_graph.nodes) - old_removed_nodes) | set(mini.nodes)

    # Populate aliases & redirects arrays on affected nodes, and resolve metadata['proof'].
    reverse_mapping = {new: old for old, new in mapping.items()}
    aliases_by_target: dict[str, list[str]] = defaultdict(list)
    for alias, canon in post_live_aliases.items():
        aliases_by_target[canon].append(alias)
    for nid, node in mini.nodes.items():
        if node["metadata"].get("proof"):
            node["metadata"]["proof"] = resolve_id(node["metadata"]["proof"])
        old_id = reverse_mapping.get(nid, nid)
        old_node = before_graph.nodes.get(old_id, {})
        expected_parent = mapping.get(old_node.get("parent"), old_node.get("parent"))
        if node.get("parent") != expected_parent:
            raise ValueError(f"{nid}: rename altered containment parent")
        if "context_dependencies" in old_node:
            node["context_dependencies"] = sorted(mapping.get(dep, dep) for dep in old_node["context_dependencies"])
        if nid in aliases_by_target:
            node["aliases"] = sorted(aliases_by_target[nid])
        else:
            node.pop("aliases", None)
        if nid in redirects_by_target:
            node["redirects"] = sorted(redirects_by_target[nid])
        else:
            node.pop("redirects", None)

    # Verify every affected occurrence binds cleanly to a live node.
    mini_tex_occs = [dict(o) for o in mini.occurrences[:mini.markdown_start]]
    mini_md_occs = [dict(o) for o in mini.occurrences[mini.markdown_start:mini.markdown_end]]
    mini_direct_edges: dict[str, set[str]] = {nid: set() for nid in mini.nodes}

    for occ in mini_tex_occs + mini_md_occs:
        requested = occ["target"]
        occ.setdefault("requested_target", requested)
        occ["target"] = resolve_id(requested)
        target, owner = occ["target"], occ["owner"]
        if target not in post_node_ids:
            raise ValueError(
                f"{occ['file']}:{occ['line']}:{occ['column']}: "
                f"post-rename unresolved reference {target}"
            )
        if occ["dependency"]:
            if owner is None:
                raise ValueError(
                    f"{occ['file']}:{occ['line']}:{occ['column']}: "
                    "dependency reference has no mathematical owner"
                )
            owner_rec = mini.nodes.get(owner) or before_graph.nodes.get(owner)
            target_rec = mini.nodes.get(target) or before_graph.nodes.get(target)
            if owner_rec["kind"] in NAVIGATION:
                raise ValueError(
                    f"{occ['file']}:{occ['line']}:{occ['column']}: "
                    "dependency reference owned by navigation anchor"
                )
            if target_rec["kind"] in {"sec", "eq", "fig", "tab"}:
                raise ValueError(
                    f"{occ['file']}:{occ['line']}:{occ['column']}: "
                    f"logical target {target} is only a navigation anchor"
                )
            mini_direct_edges[owner].add(target)

    # Check strict graph isomorphism on affected nodes' direct_edges & proofs!
    for nid in mini.nodes:
        old_nid = reverse_mapping.get(nid, nid)
        expected_deps = {
            mapping.get(dep, dep)
            for dep in before_graph.direct_edges.get(old_nid, ())
        }
        if mini_direct_edges[nid] != expected_deps:
            raise ValueError(
                f"{nid}: rename altered direct dependencies "
                f"(expected {sorted(expected_deps)}, got {sorted(mini_direct_edges[nid])})"
            )

    post_proofs = {
        mapping.get(p, p): mapping.get(c, c)
        for p, c in before_graph.proofs.items()
    }
    for proof, claim in mini.proofs.items():
        resolved_proof = resolve_id(proof)
        resolved_claim = resolve_id(claim)
        if post_proofs.get(resolved_proof) != resolved_claim:
            raise ValueError(
                f"{resolved_proof}: rename altered proof attachment "
                f"(expected {post_proofs.get(resolved_proof)}, got {resolved_claim})"
            )

    post_selected_proofs = {
        mapping.get(c, c): mapping.get(p, p)
        for c, p in before_graph.selected_proofs.items()
    }

    # Assemble updated occurrences list in canonical order (needed for unit_identity_hash & snapshot).
    old_occs = before_graph.occurrences
    old_tex_occs = old_occs[:before_graph.markdown_start]
    old_md_occs = old_occs[before_graph.markdown_start:before_graph.markdown_end]
    old_ret_occs = old_occs[before_graph.markdown_end:]

    tex_occs_by_file: dict[str, list[dict]] = defaultdict(list)
    for occ in old_tex_occs:
        if occ["file"] in affected_tex_set:
            continue
        if occ["target"] in mapping or occ["owner"] in mapping:
            updated_occ = dict(occ)
            updated_occ["target"] = mapping.get(occ["target"], occ["target"])
            if occ["owner"] is not None:
                updated_occ["owner"] = mapping.get(occ["owner"], occ["owner"])
            tex_occs_by_file[occ["file"]].append(updated_occ)
        else:
            tex_occs_by_file[occ["file"]].append(occ)
    for occ in mini_tex_occs:
        tex_occs_by_file[occ["file"]].append(occ)

    md_occs_by_file: dict[str, list[dict]] = defaultdict(list)
    for occ in old_md_occs:
        if occ["file"] in affected_md_set:
            continue
        if occ["target"] in mapping:
            updated_occ = dict(occ)
            updated_occ["target"] = mapping[occ["target"]]
            md_occs_by_file[occ["file"]].append(updated_occ)
        else:
            md_occs_by_file[occ["file"]].append(occ)
    for occ in mini_md_occs:
        md_occs_by_file[occ["file"]].append(occ)

    tex_order = _canonical_tex_order(root)
    md_order = _canonical_md_order(root)
    new_tex_occs = [occ for rel in tex_order for occ in tex_occs_by_file.get(rel, ())]
    new_md_occs = [occ for rel in md_order for occ in md_occs_by_file.get(rel, ())]
    new_markdown_start = len(new_tex_occs)
    new_markdown_end = new_markdown_start + len(new_md_occs)
    new_occurrences = new_tex_occs + new_md_occs + list(old_ret_occs)

    # Helper to retrieve post-rename node & reviewed_source for any node ID.
    def get_post_node(nid: str) -> dict:
        if nid in mini.nodes:
            return mini.nodes[nid]
        return before_graph.nodes[nid]

    def get_post_reviewed_source(nid: str) -> str:
        node = get_post_node(nid)
        rel = node["file"]
        if rel in affected_tex_set:
            fbytes = mini.files[rel]
            dspans = mini.description_spans.get(rel, [])
        else:
            fbytes = before_graph.files[rel]
            dspans = before_graph.description_spans.get(rel, [])
        return _reviewed_source_from_parts(node, fbytes, dspans)

    # Recompute canonical_unit_sha256 for workflow/unit-redirects.json!
    occs_by_owner: dict[str, list[dict]] = defaultdict(list)
    if unit_redirects:
        redirect_targets = {resolve_redirect(r) for r in unit_redirects}
        for occ in new_occurrences:
            if occ["owner"] in redirect_targets:
                occs_by_owner[occ["owner"]].append(occ)

    redirects_updated: list[str] = []
    for retired, record in unit_redirects.items():
        target = resolve_redirect(retired)
        node = get_post_node(target)
        if node["kind"] in NAVIGATION | {"gap"} or record["original"].get("kind") != node["kind"]:
            raise ValueError(f"{retired}: redirect target {target} changed mathematical kind")
        refs = [
            (o["command"], resolve_redirect(o["target"]), o["dependency"], o["relation"])
            for o in occs_by_owner.get(target, ())
        ]
        payload = {
            "schema": 1,
            "body": get_post_reviewed_source(target),
            "kind": node["kind"],
            "references": refs,
            "proof_of": resolve_redirect(post_proofs[target]) if target in post_proofs else None,
            "proof_choice": (
                resolve_redirect(node["metadata"]["proof"])
                if node["metadata"].get("proof")
                else None
            ),
        }
        new_hash = _sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode())
        if record.get("canonical_unit_sha256") != new_hash:
            record["canonical_unit_sha256"] = new_hash
            redirects_updated.append(retired)

    # Rebuild retired alias_declarations with finalized redirect records.
    for retired, record in unit_redirects.items():
        terminal = resolve_redirect(retired)
        original = record["original"]
        post_alias_decls[retired] = dict(
            original,
            id=retired,
            canonical_id=terminal,
            origin="retired",
            provenance={
                "id": retired,
                "file": original["evidence_file"],
                "line": original["line"],
                "page": False,
                "original_source": original["file"],
                "redirect": record,
            },
            retired=True,
        )

    # Update workflow/links.json statement_sha256 ONLY for links that were current before rename.
    links_changed = False
    new_links: list[dict] = []
    for link in links_list:
        old_from, old_to = link["from"], link["to"]
        rel_type = link["relation"]
        new_from = mapping.get(old_from, old_from)
        new_to = mapping.get(old_to, old_to)
        was_renamed = (new_from != old_from) or (new_to != old_to)
        updated_link = copy.deepcopy(link)
        if rel_type == "equivalent":
            old_hashes = link.get("statement_sha256", {})
            was_current = (
                old_from in before_graph.nodes
                and old_to in before_graph.nodes
                and old_hashes.get(old_from) == link_statement_hash(before_graph, old_from)
                and old_hashes.get(old_to) == link_statement_hash(before_graph, old_to)
            )
            ordered = sorted((new_from, new_to))
            updated_link["from"], updated_link["to"] = ordered[0], ordered[1]
            new_hashes = {}
            for old_lbl, new_lbl in ((old_from, new_from), (old_to, new_to)):
                if was_current:
                    new_hashes[new_lbl] = _sha256(get_post_reviewed_source(new_lbl).encode())
                else:
                    new_hashes[new_lbl] = old_hashes.get(old_lbl, "")
            updated_link["statement_sha256"] = {k: new_hashes[k] for k in ordered}
        else:
            updated_link["from"], updated_link["to"] = new_from, new_to
        if updated_link != link:
            links_changed = True
        new_links.append(updated_link)

    return {
        "mini": mini,
        "tex_order": tex_order,
        "old_removed_nodes": old_removed_nodes,
        "post_aliases": post_aliases,
        "post_alias_decls": post_alias_decls,
        "post_proofs": post_proofs,
        "post_selected_proofs": post_selected_proofs,
        "new_occurrences": new_occurrences,
        "new_markdown_start": new_markdown_start,
        "new_markdown_end": new_markdown_end,
        "redirects_updated": redirects_updated,
        "new_links": new_links,
        "links_changed": links_changed,
    }


def patch_graph_snapshot(
    root: Path,
    before_inputs,
    after_inputs,
    mapping: dict[str, str],
    affected_tex: list[str],
    affected_md: list[str],
    post_state: dict,
    *,
    doc_contexts: dict[str, dict],
    label_namespaces: dict[str, dict[str, str]],
    reference_bindings: dict[str, dict[str, str]],
    label_aliases: dict[str, dict[str, str]],
    unit_redirects: dict[str, dict],
    records: dict[str, dict],
    links: list[dict],
    updated_unresolved: dict[str, dict] | None = None,
    source_audits_override: dict[str, list[str]] | None = None,
) -> bool:
    """Atomically patch build/semantex/graph.sqlite3 in-place without reparsing untouched files.

    Returns True if patched successfully, False if no matching pre-rename snapshot existed.
    """
    snapshot_path = root / "build/semantex/graph.sqlite3"
    if not snapshot_path.is_file() or before_inputs is None or after_inputs is None:
        return False

    # Verify the on-disk snapshot matches our pre-rename structure before copying.
    try:
        ro = sqlite3.connect(snapshot_path.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            row = ro.execute("SELECT stamp, structure, markdown, fields FROM manifest").fetchone()
            if not row or row[1] != before_inputs.structure:
                return False
            stored_stamp, _, stored_md_blob, fields_json = row
            stored_md = decode(stored_md_blob) if stored_stamp != before_inputs.full else None
        finally:
            ro.close()
    except sqlite3.Error:
        return False

    mini: Graph = post_state["mini"]
    affected_tex_set = set(affected_tex)
    affected_md_set = set(affected_md)

    fd, temporary = tempfile.mkstemp(dir=snapshot_path.parent, prefix=".graph-patch-", suffix=".sqlite3")
    os.close(fd)
    temp_path = Path(temporary)
    try:
        shutil.copy2(snapshot_path, temp_path)
        db = sqlite3.connect(temp_path)
        try:
            db.execute("PRAGMA journal_mode = OFF")
            db.execute("PRAGMA synchronous = OFF")

            def read_field(name: str):
                r = db.execute("SELECT value FROM graph WHERE name = ?", (name,)).fetchone()
                return decode(r[0]) if r is not None else None

            def write_field(name: str, value) -> None:
                db.execute("INSERT OR REPLACE INTO graph VALUES (?, ?)", (name, encode(value)))

            # 1. Update files table for affected .tex and .md files (plus any
            # Markdown files edited between snapshot creation and this rename).
            if stored_md is not None:
                for md_rel, md_info in before_inputs.markdown.items():
                    if md_rel not in affected_md_set and tuple(stored_md.get(md_rel, ())) != md_info:
                        md_path = root / md_rel
                        if md_path.is_file():
                            db.execute(
                                "INSERT OR REPLACE INTO files VALUES (?, ?)",
                                (md_rel, zlib.compress(md_path.read_bytes(), level=1)),
                            )
            for rel in affected_tex + affected_md:
                if rel in mini.files:
                    db.execute(
                        "INSERT OR REPLACE INTO files VALUES (?, ?)",
                        (rel, zlib.compress(mini.files[rel], level=1)),
                    )

            # 2. Update nodes table: delete old affected nodes, insert newly scanned ones.
            if post_state["old_removed_nodes"]:
                db.executemany(
                    "DELETE FROM nodes WHERE key = ?",
                    [(nid,) for nid in post_state["old_removed_nodes"]],
                )
            if mini.nodes:
                db.executemany(
                    "INSERT OR REPLACE INTO nodes VALUES (?, ?)",
                    [(nid, encode(node)) for nid, node in mini.nodes.items()],
                )
            if updated_unresolved:
                for gap_id, rec in updated_unresolved.items():
                    row = db.execute("SELECT value FROM nodes WHERE key = ?", (gap_id,)).fetchone()
                    if row is not None:
                        node = decode(row[0])
                        node["gap"] = rec.copy()
                        db.execute("INSERT OR REPLACE INTO nodes VALUES (?, ?)", (gap_id, encode(node)))

            # 3. Update per-file metadata maps.
            decls_by_file = read_field("declarations_by_file") or {}
            for rel in affected_tex:
                decls_by_file[rel] = mini.declarations_by_file.get(rel, {})
            write_field("declarations_by_file", decls_by_file)

            native_aliases_by_file = read_field("native_aliases_by_file") or {}
            for rel in affected_tex:
                native_aliases_by_file[rel] = mini.native_aliases_by_file.get(rel, {})
            write_field("native_aliases_by_file", native_aliases_by_file)

            desc_spans = read_field("description_spans") or {}
            for rel in affected_tex:
                if mini.description_spans.get(rel):
                    desc_spans[rel] = mini.description_spans[rel]
                else:
                    desc_spans.pop(rel, None)
            write_field("description_spans", desc_spans)
            inventory = read_field("item_inventory") or {}
            for rel in affected_tex:
                if mini.item_inventory.get(rel):
                    inventory[rel] = mini.item_inventory[rel]
                else:
                    inventory.pop(rel, None)
            write_field("item_inventory", inventory)

            # 4. Update citations in canonical .tex order.
            old_citations = read_field("citations") or []
            cites_by_file: dict[str, list[dict]] = defaultdict(list)
            for cite in old_citations:
                if cite["file"] not in affected_tex_set:
                    cites_by_file[cite["file"]].append(cite)
            for cite in mini.citations:
                cites_by_file[cite["file"]].append(cite)
            new_citations = [
                c for rel in post_state["tex_order"] for c in cites_by_file.get(rel, ())
            ]
            write_field("citations", new_citations)

            # 5. Update occurrences & markdown slice bounds.
            write_field("occurrences", post_state["new_occurrences"])
            write_field("markdown_start", post_state["new_markdown_start"])
            write_field("markdown_end", post_state["new_markdown_end"])

            # 6. Update aliases, alias_declarations, proofs, selected_proofs, attachments.
            write_field("aliases", post_state["post_aliases"])
            write_field("alias_declarations", post_state["post_alias_decls"])
            write_field("proofs", post_state["post_proofs"])
            write_field("selected_proofs", post_state["post_selected_proofs"])

            attachments: dict[str, list[str]] = defaultdict(list)
            for proof, claim in sorted(post_state["post_proofs"].items()):
                attachments[claim].append(proof)
            write_field("attachments", dict(attachments))

            # 7. Remap direct_edges, edges, dependents, source_audits.
            for field_name in ("direct_edges", "edges", "dependents"):
                old_map = read_field(field_name) or {}
                new_map = {
                    mapping.get(k, k): sorted(mapping.get(v, v) for v in vs)
                    for k, vs in old_map.items()
                }
                write_field(field_name, new_map)

            if source_audits_override is not None:
                write_field("source_audits", source_audits_override)
            else:
                old_audits = read_field("source_audits") or {}
                write_field(
                    "source_audits",
                    {mapping.get(k, k): vs for k, vs in old_audits.items()},
                )

            # 8. Update JSON registry mirrors stored in the graph snapshot.
            write_field("document_contexts", doc_contexts)
            write_field("label_namespaces", label_namespaces)
            write_field("reference_bindings", reference_bindings)
            write_field("label_aliases", label_aliases)
            write_field("unit_redirects", unit_redirects)
            write_field("records", records)
            write_field("links", links)

            # 9. Update manifest with the post-rename signature.
            db.execute("DELETE FROM manifest")
            db.execute(
                "INSERT INTO manifest VALUES (?, ?, ?, ?)",
                (
                    after_inputs.full,
                    after_inputs.structure,
                    encode(after_inputs.markdown),
                    fields_json,
                ),
            )
            db.commit()
        finally:
            db.close()
        os.replace(temp_path, snapshot_path)
    finally:
        temp_path.unlink(missing_ok=True)

    # Clean stale scan rows for affected files from scans.sqlite3 (leaving untouched files warm!).
    scans_path = root / "build/semantex/scans.sqlite3"
    if scans_path.is_file():
        try:
            sdb = sqlite3.connect(scans_path, timeout=0.5)
            try:
                with sdb:
                    sdb.executemany(
                        "DELETE FROM scans WHERE kind = 'authored' AND path = ?",
                        [(rel,) for rel in affected_tex + affected_md],
                    )
            finally:
                sdb.close()
        except sqlite3.Error:
            pass
    return True


# ---------------------------------------------------------------------------
# Main rename orchestrator
# ---------------------------------------------------------------------------

def _stop_worker_silently(root: Path) -> None:
    """Stop any running SemanTeX resident worker without polluting stdout/stderr."""
    try:
        from semantex_service import query as service_query
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            service_query(root, ["rag", "stop"])
    except Exception:
        pass


def _read_json_optional(path: Path) -> tuple[bool, dict | None]:
    if not path.is_file():
        return False, None
    return True, json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    payload = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if path.exists():
        replace_document(path, payload)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temporary = Path(temp.name)
            try:
                temp.write(payload)
                temp.flush()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


def load_rename_map(path: Path) -> dict[str, str]:
    """Load a JSON rename map ({old: new} or {schema_version: 1, mapping: {old: new}})."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: rename map must be a JSON object")
    if "mapping" in data and isinstance(data["mapping"], dict) and set(data) <= {"schema_version", "mapping", "description"}:
        mapping = data["mapping"]
    else:
        mapping = data
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
        raise ValueError(f"{path}: rename map keys and values must be strings")
    return dict(mapping)


def rename_labels(
    root: Path,
    mapping: dict[str, str],
    *,
    dry_run: bool = False,
    allow_nonstandard: bool = False,
    sync_native: bool = False,
    skip_cache: bool = False,
) -> dict:
    """Deterministically rename one or more authored SemanTeX labels across the corpus."""
    root = Path(root).resolve()
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("rename mapping must be a non-empty dict of old_id -> new_id")
    for old_id, new_id in mapping.items():
        if not isinstance(old_id, str) or not isinstance(new_id, str):
            raise ValueError("rename keys and values must be strings")
        if old_id == new_id:
            raise ValueError(f"cannot rename {old_id!r} to itself")

    lock_dir = root / "build/semantex"
    if not dry_run:
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_file = (lock_dir / "rename.lock").open("a")
        fcntl.flock(lock_file, fcntl.LOCK_EX)
    else:
        lock_file = None

    try:
        return _rename_labels_locked(
            root,
            mapping,
            dry_run=dry_run,
            allow_nonstandard=allow_nonstandard,
            sync_native=sync_native,
            skip_cache=skip_cache,
        )
    finally:
        if lock_file is not None:
            lock_file.close()


def _rename_labels_locked(
    root: Path,
    mapping: dict[str, str],
    *,
    dry_run: bool,
    allow_nonstandard: bool,
    sync_native: bool,
    skip_cache: bool,
) -> dict:
    before_inputs = signature(root)
    graph = load_graph(Graph, root, inputs=before_inputs, save_snapshot=False)
    if graph.errors:
        raise ValueError(
            "graph has structural errors; fix them before renaming:\n"
            + "\n".join(graph.errors)
        )

    # Read raw JSON registries up front (to preserve schema keys & audit entries).
    ctx_exists, ctx_json = _read_json_optional(root / "workflow/document-contexts.json")
    ns_exists, ns_json = _read_json_optional(root / "workflow/label-namespaces.json")
    rb_exists, rb_json = _read_json_optional(root / "workflow/reference-bindings.json")
    al_exists, al_json = _read_json_optional(root / "workflow/label-aliases.json")
    ur_exists, ur_json = _read_json_optional(root / "workflow/unit-redirects.json")
    rv_exists, rv_json = _read_json_optional(root / "workflow/reviews.json")
    lk_exists, lk_json = _read_json_optional(root / "workflow/links.json")
    un_exists, un_json = _read_json_optional(root / "workflow/unresolved.json")

    audit_jsons: dict[str, dict] = {}
    audit_app_ids: set[str] = set()
    refs_dir = root / "references"
    if refs_dir.is_dir():
        for idx in sorted(refs_dir.glob("*/audit/semantex.json")):
            if is_archived_source(root, idx):
                continue
            rel = idx.relative_to(root).as_posix()
            data = json.loads(idx.read_text(encoding="utf-8"))
            audit_jsons[rel] = data
            audit_app_ids.update(data.get("applications", {}).keys())

    # ------------------------------------------------------------------
    # 1. Pre-validation (ZERO mutations before every check succeeds!)
    # ------------------------------------------------------------------
    if len(set(mapping.values())) != len(mapping):
        dups = [k for k, c in Counter(mapping.values()).items() if c > 1]
        raise ValueError("duplicate rename target(s): " + ", ".join(sorted(dups)))

    # Compute which live nodes are targeted by any unit redirect.
    redirected_targets: set[str] = {
        graph.resolve_id(retired) for retired in graph.unit_redirects
    }

    used_as_premise: set[str] = {
        dep for deps in graph.direct_edges.values() for dep in deps
    }
    proved_claims: set[str] = set(graph.proofs.values())
    aliased_targets: set[str] = set(graph.aliases.values())

    for old_id, new_id in mapping.items():
        if old_id in graph.unit_redirects:
            raise ValueError(f"cannot rename retired redirect {old_id}")
        if new_id.startswith(("gap:", "loc:")):
            raise ValueError(f"cannot rename to reserved prefix label {new_id}")
        if not ID.fullmatch(new_id):
            raise ValueError(f"invalid target SemanTeX identifier {new_id!r}")

        if old_id in graph.nodes:
            rec = graph.nodes[old_id]
            if rec.get("origin") != "authored":
                if old_id.startswith(("gap:", "loc:")):
                    raise ValueError(f"cannot rename special non-authored label {old_id}")
                raise ValueError(
                    f"cannot rename non-authored ({rec.get('origin')}) label {old_id}"
                )
            old_env = rec.get("environment")
            old_scope = rec.get("scope", "notes")
            old_kind = rec["kind"]
        elif old_id in graph.aliases and old_id in graph.alias_declarations:
            rec = graph.alias_declarations[old_id]
            canonical = graph.nodes[graph.aliases[old_id]]
            old_env = rec.get("environment") or canonical.get("environment")
            old_scope = canonical.get("scope", "notes")
            old_kind = rec.get("kind", canonical["kind"])
        elif old_id in graph.source_labels:
            raise ValueError(f"cannot rename retained upstream label {old_id}")
        else:
            if old_id.startswith(("gap:", "loc:")):
                raise ValueError(f"cannot rename special non-authored label {old_id}")
            raise ValueError(f"unknown authored label {old_id}")

        if old_env in ("unresolved", "pdf-locator"):
            raise ValueError(f"cannot rename special non-authored label {old_id}")

        # Preserve prf: iff this unit is a proof (including legacy current-prf: proof aliases)
        env_base = old_env.rstrip("*") if isinstance(old_env, str) else None
        is_proof_unit = (
            old_id in graph.proofs
            or old_id.startswith("prf:")
            or (env_base == "proof" and old_kind not in NAVIGATION)
        )
        if is_proof_unit != new_id.startswith("prf:"):
            raise ValueError(
                f"{old_id} -> {new_id}: must preserve prf: prefix iff original label is a proof"
            )

        # Preserve ref:<KEY>: / prf:ref:<KEY>: prefix if present
        old_ref_prefix = _ref_overlay_prefix(old_id)
        if old_ref_prefix is not None and not new_id.startswith(old_ref_prefix):
            raise ValueError(
                f"{old_id} -> {new_id}: must preserve provenance overlay prefix {old_ref_prefix}"
            )

        # Preserve navigation vs non-navigation (except repairing pure heading nodes
        # that previously carried a non-navigation prefix and have zero logical edges/aliases)
        new_kind = label_kind(new_id)
        if (old_kind in NAVIGATION) != (new_kind in NAVIGATION):
            safe_heading_repair = (
                old_kind not in NAVIGATION
                and new_kind in NAVIGATION
                and env_base in ("chapter", "section", "subsection", "subsubsection", "anchor", "item")
                and old_id not in used_as_premise
                and not graph.direct_edges.get(old_id)
                and old_id not in graph.proofs
                and old_id not in proved_claims
                and old_id not in graph.aliases
                and old_id not in aliased_targets
                and old_id not in redirected_targets
                and old_id not in audit_app_ids
            )
            if not safe_heading_repair:
                raise ValueError(
                    f"{old_id} -> {new_id}: cannot change navigation status "
                    f"(old kind {old_kind!r}, new kind {new_kind!r})"
                )

        # Preserve src: kind for registered audit applications
        if old_id in audit_app_ids and new_kind != "src":
            raise ValueError(
                f"{old_id} -> {new_id}: registered source application must keep src: prefix"
            )

        # Preserve mathematical kind for redirect targets
        if old_id in redirected_targets and new_kind != old_kind:
            raise ValueError(
                f"{old_id} -> {new_id}: unit-redirects.json target must preserve kind {old_kind!r}"
            )

        # Canonical naming grammar check
        if not allow_nonstandard:
            is_principal = (
                old_id in graph.proofs
                or (old_kind not in NAVIGATION and new_kind not in NAVIGATION)
            )
            lint_errors = validate_label(
                new_id, old_env, scope=old_scope, is_principal=is_principal
            )
            if lint_errors:
                raise ValueError(
                    f"invalid target label {new_id!r} for {old_id} ({old_env}): "
                    + "; ".join(lint_errors)
                )

    # Collision check (supports swaps A->B, B->A and chains A->B, B->C!)
    collisions = sorted(
        new_id
        for new_id in mapping.values()
        if new_id not in mapping
        and (
            new_id in graph.nodes
            or new_id in graph.aliases
            or new_id in graph.unit_redirects
            or new_id in graph.source_labels
            or new_id in graph.alias_declarations
        )
    )
    if collisions:
        raise ValueError(
            "rename target collides with existing label(s): " + ", ".join(collisions)
        )

    # ------------------------------------------------------------------
    # 2. Plan every TeX, Markdown, and JSON edit completely in memory
    # ------------------------------------------------------------------
    doc_contexts = copy.deepcopy(ctx_json["contexts"]) if ctx_json else {}
    label_namespaces = copy.deepcopy(ns_json.get("files", {})) if ns_json else {}
    reference_bindings = copy.deepcopy(rb_json.get("files", {})) if rb_json else {}
    label_aliases = copy.deepcopy(al_json.get("files", {})) if al_json else {}

    file_to_ctx = {path: cid for cid, path in graph.context_files.items()}
    mapping_keys = tuple(mapping.keys())
    mapping_set = set(mapping_keys)
    token_scan_re = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._/-]*") if len(mapping_keys) > 24 else None

    def has_target_text(text_body: str) -> bool:
        if token_scan_re is not None:
            for tok in token_scan_re.findall(text_body):
                if tok in mapping_set:
                    return True
                if tok.endswith(".") and tok.rstrip(".") in mapping_set:
                    return True
            return False
        return any(k in text_body for k in mapping_keys)

    tex_files = sorted(f for f in graph.files if f.endswith(".tex"))
    tex_plans: dict[str, dict] = {}
    native_rewrites_report: dict[str, dict[str, str]] = {}
    affected_tex: list[str] = []
    tex_files_modified: list[str] = []

    for rel in tex_files:
        cid = file_to_ctx.get(rel)
        if cid is not None and cid in doc_contexts:
            ns_check = doc_contexts[cid].get("labels", {})
            rb_check = doc_contexts[cid].get("references", {})
        else:
            ns_check = label_namespaces.get(rel, {})
            rb_check = reference_bindings.get(rel, {})
        meta_hit = (
            any(v in mapping for v in ns_check.values())
            or any(v in mapping for v in rb_check.values())
        )
        raw = graph.decoded_file(rel)
        if not meta_hit and not has_target_text(raw):
            continue
        plan = _plan_tex_file(
            graph,
            rel,
            raw,
            mapping,
            sync_native=sync_native,
            doc_contexts=doc_contexts,
            label_namespaces=label_namespaces,
            reference_bindings=reference_bindings,
            label_aliases=label_aliases,
        )
        tex_plans[rel] = plan
        if plan["native_rewrites"]:
            native_rewrites_report[rel] = plan["native_rewrites"]
        if plan["tex_changed"]:
            tex_files_modified.append(rel)
        if plan["affected"]:
            affected_tex.append(rel)

    # Plan Markdown updates across all active/doc/workflow/audit Markdown files.
    md_files = _collect_md_files(root)
    indexed_md_set = set(_canonical_md_order(root))
    md_updates: dict[str, str] = {}
    md_files_modified: list[str] = []
    affected_md: list[str] = []
    changed_md_bindings: dict[str, dict[str, str]] = {}

    for rel in md_files:
        old_rb = reference_bindings.get(rel, {})
        rb_hit = any(v in mapping for v in old_rb.values())
        raw = (root / rel).read_text(encoding="utf-8")
        if not rb_hit and not has_target_text(raw):
            continue
        read_only = rel in graph.redirect_evidence
        updated_md, updated_rb, rb_changed = _plan_md_file(
            raw, mapping, old_rb, read_only=read_only
        )
        if rb_changed:
            changed_md_bindings[rel] = updated_rb
        if updated_md != raw:
            md_updates[rel] = updated_md
            md_files_modified.append(rel)
            if rel in indexed_md_set:
                affected_md.append(rel)
        elif rb_changed and rel in indexed_md_set:
            affected_md.append(rel)

    # Build updated JSON registries in memory (strictly minimal diffs).
    json_updates: dict[str, dict] = {}

    # A. workflow/document-contexts.json
    new_doc_contexts = copy.deepcopy(doc_contexts)
    if ctx_exists:
        handled_cids: set[str] = set()
        for rel, plan in tex_plans.items():
            cid = plan["ctx_id"]
            if cid is not None and cid in new_doc_contexts:
                handled_cids.add(cid)
                if plan["affected"]:
                    rec = dict(new_doc_contexts[cid])
                    rec["labels"] = plan["new_labels"]
                    rec["references"] = plan["new_references"]
                    if plan["new_aliases"] or "aliases" in rec:
                        rec["aliases"] = plan["new_aliases"]
                    new_doc_contexts[cid] = rec
        # Also update any context not mapped to a scanned file (defensive)
        for cid, rec in list(new_doc_contexts.items()):
            if cid in handled_cids or cid in graph.context_files:
                continue
            labels_map = rec.get("labels", {})
            refs_map = rec.get("references", {})
            if any(v in mapping for v in labels_map.values()) or any(v in mapping for v in refs_map.values()):
                rec = dict(rec)
                rec["labels"] = {k: mapping.get(v, v) for k, v in labels_map.items()}
                rec["references"] = {k: mapping.get(v, v) for k, v in refs_map.items()}
                new_doc_contexts[cid] = rec
        new_ctx_json = dict(ctx_json, contexts=new_doc_contexts)
        registry_contexts(new_ctx_json)  # Validates strict context invariants!
        if new_ctx_json != ctx_json:
            json_updates["workflow/document-contexts.json"] = new_ctx_json

    # B. workflow/label-namespaces.json
    new_label_namespaces: dict[str, dict[str, str]] = {}
    for rel, old_map in label_namespaces.items():
        if rel in tex_plans and tex_plans[rel]["affected"]:
            plan = tex_plans[rel]
            desired = plan["desired"]
            updated_map = {}
            for native, old_qid in old_map.items():
                new_native = desired.get(native, native)
                new_qid = mapping.get(old_qid, old_qid)
                if new_native != new_qid:
                    updated_map[new_native] = new_qid
            if updated_map:
                new_label_namespaces[rel] = updated_map
        elif any(v in mapping for v in old_map.values()):
            updated_map = {k: mapping.get(v, v) for k, v in old_map.items()}
            if updated_map:
                new_label_namespaces[rel] = updated_map
        else:
            new_label_namespaces[rel] = dict(old_map)
    # Ensure legacy .tex files without SemanTeXContext have any needed non-identity mappings.
    for rel, plan in tex_plans.items():
        if plan["ctx_id"] is None and plan["affected"]:
            non_id = {k: v for k, v in plan["new_labels"].items() if k != v}
            if non_id:
                new_label_namespaces[rel] = non_id
    if ns_exists:
        new_ns_json = dict(ns_json, files=new_label_namespaces)
        if new_ns_json != ns_json:
            json_updates["workflow/label-namespaces.json"] = new_ns_json
    elif new_label_namespaces:
        json_updates["workflow/label-namespaces.json"] = {
            "schema_version": 1,
            "files": new_label_namespaces,
        }

    # C. workflow/reference-bindings.json
    new_reference_bindings: dict[str, dict[str, str]] = {}
    for rel, old_map in reference_bindings.items():
        if rel in tex_plans and tex_plans[rel]["affected"]:
            plan = tex_plans[rel]
            updated_map = {k: v for k, v in plan["new_references"].items() if k != v}
            if updated_map:
                new_reference_bindings[rel] = updated_map
        elif rel in changed_md_bindings:
            if changed_md_bindings[rel]:
                new_reference_bindings[rel] = changed_md_bindings[rel]
        elif any(v in mapping for v in old_map.values()):
            updated_map = {
                k: mapping.get(v, v)
                for k, v in old_map.items()
                if mapping.get(v, v) != k
            }
            if updated_map:
                new_reference_bindings[rel] = updated_map
        else:
            new_reference_bindings[rel] = dict(old_map)
    for rel, plan in tex_plans.items():
        if plan["ctx_id"] is None and plan["affected"] and plan["new_references"]:
            non_id = {k: v for k, v in plan["new_references"].items() if k != v}
            if non_id:
                new_reference_bindings[rel] = non_id
    for rel, bmap in changed_md_bindings.items():
        if bmap:
            new_reference_bindings[rel] = bmap
    if rb_exists:
        new_rb_json = dict(rb_json, files=new_reference_bindings)
        if new_rb_json != rb_json:
            json_updates["workflow/reference-bindings.json"] = new_rb_json
    elif new_reference_bindings:
        json_updates["workflow/reference-bindings.json"] = {
            "schema_version": 1,
            "files": new_reference_bindings,
        }

    # D. workflow/label-aliases.json
    new_label_aliases: dict[str, dict[str, str]] = {}
    for rel, old_map in label_aliases.items():
        if rel in tex_plans and tex_plans[rel]["affected"]:
            desired = tex_plans[rel]["desired"]
            new_label_aliases[rel] = {
                desired.get(k, k): desired.get(v, v)
                for k, v in old_map.items()
            }
        else:
            new_label_aliases[rel] = dict(old_map)
    if al_exists:
        new_al_json = dict(al_json, files=new_label_aliases)
        if new_al_json != al_json:
            json_updates["workflow/label-aliases.json"] = new_al_json

    # E. workflow/unit-redirects.json (targets updated now; hashes recomputed after write)
    new_unit_redirects = copy.deepcopy(ur_json["redirects"]) if ur_exists else {}
    for retired, record in new_unit_redirects.items():
        if record.get("target") in mapping:
            record["target"] = mapping[record["target"]]

    # F. workflow/reviews.json
    new_records = copy.deepcopy(rv_json["records"]) if rv_exists else {}
    if rv_exists:
        remapped_records = {
            mapping.get(k, k): v for k, v in new_records.items()
        }
        new_records = remapped_records
        new_rv_json = dict(rv_json, records=new_records)
        if new_rv_json != rv_json:
            json_updates["workflow/reviews.json"] = new_rv_json

    # G. workflow/unresolved.json
    updated_unresolved: dict[str, dict] = {}
    if un_exists:
        new_un_records = copy.deepcopy(un_json["records"])
        un_changed = False
        for gap_id, rec in new_un_records.items():
            cands = rec.get("candidates")
            if isinstance(cands, list):
                new_cands = []
                for c in cands:
                    if isinstance(c, str):
                        new_cands.append(mapping.get(c, c))
                    elif isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"] in mapping:
                        updated_cand = dict(c)
                        updated_cand["id"] = mapping[c["id"]]
                        new_cands.append(updated_cand)
                    else:
                        new_cands.append(c)
                if new_cands != cands:
                    rec["candidates"] = new_cands
                    updated_unresolved[gap_id] = rec
                    un_changed = True
        if un_changed:
            json_updates["workflow/unresolved.json"] = dict(un_json, records=new_un_records)

    # H. references/*/audit/semantex.json
    new_audit_jsons: dict[str, dict] = {}
    for rel_json, data in audit_jsons.items():
        updated_audit = copy.deepcopy(data)
        if isinstance(updated_audit.get("applications"), dict):
            updated_audit["applications"] = {
                mapping.get(k, k): v
                for k, v in updated_audit["applications"].items()
            }
        if isinstance(updated_audit.get("units"), dict):
            updated_audit["units"] = {
                mapping.get(k, k): v
                for k, v in updated_audit["units"].items()
            }
        new_audit_jsons[rel_json] = updated_audit
        if updated_audit != data:
            json_updates[rel_json] = updated_audit

    # I. workflow/links.json (preliminary check for dry-run reporting)
    links_list = copy.deepcopy(lk_json["links"]) if lk_exists else []
    prelim_links_modified = any(
        item.get("from") in mapping or item.get("to") in mapping
        for item in links_list
    )
    prelim_redirects_modified = ur_exists and (new_unit_redirects != ur_json["redirects"])

    if dry_run:
        planned_json = sorted(
            set(json_updates)
            | ({"workflow/links.json"} if prelim_links_modified else set())
            | ({"workflow/unit-redirects.json"} if prelim_redirects_modified else set())
        )
        all_files = sorted(set(tex_files_modified) | set(md_files_modified) | set(planned_json))
        return {
            "dry_run": True,
            "renamed": dict(mapping),
            "files_modified": all_files,
            "tex_files_modified": sorted(tex_files_modified),
            "md_files_modified": sorted(md_files_modified),
            "json_files_modified": planned_json,
            "native_rewrites": native_rewrites_report,
            "redirects_updated": sorted(
                r for r, rec in new_unit_redirects.items()
                if rec != ur_json["redirects"][r]
            ) if ur_exists else [],
            "rag_patched": {},
            "graph_cache": "skipped (dry-run)",
        }

    # ------------------------------------------------------------------
    # 3. Stop resident worker and write atomically with rollback safety
    # ------------------------------------------------------------------
    _stop_worker_silently(root)

    backups: dict[str, bytes | None] = {}

    def record_backup(rel: str) -> None:
        if rel not in backups:
            target = root / rel
            backups[rel] = target.read_bytes() if target.exists() else None

    def rollback() -> None:
        for rel, original in backups.items():
            target = root / rel
            if original is None:
                target.unlink(missing_ok=True)
            else:
                replace_document(target, original)

    try:
        for rel in tex_files_modified:
            record_backup(rel)
            replace_document(root / rel, tex_plans[rel]["updated_raw"].encode("utf-8"))

        for rel in md_files_modified:
            record_backup(rel)
            replace_document(root / rel, md_updates[rel].encode("utf-8"))

        for rel, data in json_updates.items():
            record_backup(rel)
            _write_json_atomic(root / rel, data)

        # Verify post-rename state on affected files and recompute redirect/link hashes!
        post_state = _compute_post_state_and_verify(
            root,
            graph,
            mapping,
            sorted(affected_tex),
            sorted(affected_md),
            doc_contexts=new_doc_contexts,
            label_namespaces=new_label_namespaces,
            reference_bindings=new_reference_bindings,
            label_aliases=new_label_aliases,
            unit_redirects=new_unit_redirects,
            links_list=links_list,
            audit_jsons=new_audit_jsons,
        )

        json_files_modified = set(json_updates)

        if ur_exists:
            new_ur_json = dict(ur_json, redirects=new_unit_redirects)
            if new_ur_json != ur_json:
                record_backup("workflow/unit-redirects.json")
                _write_json_atomic(root / "workflow/unit-redirects.json", new_ur_json)
                json_files_modified.add("workflow/unit-redirects.json")

        if lk_exists and post_state["links_changed"]:
            new_lk_json = dict(lk_json, links=post_state["new_links"])
            record_backup("workflow/links.json")
            _write_json_atomic(root / "workflow/links.json", new_lk_json)
            json_files_modified.add("workflow/links.json")
    except Exception:
        rollback()
        raise

    # ------------------------------------------------------------------
    # 4. Preserve RAG & DAG caches cleanly (zero vector recompute!)
    # ------------------------------------------------------------------
    rag_patched: dict[str, int] = {}
    graph_cache_status = "skipped"
    if not skip_cache:
        rag_patched = patch_rag_indexes(root, mapping)
        after_inputs = signature(root)
        patched_ok = patch_graph_snapshot(
            root,
            before_inputs,
            after_inputs,
            mapping,
            sorted(affected_tex),
            sorted(affected_md),
            post_state,
            doc_contexts=new_doc_contexts,
            label_namespaces=new_label_namespaces,
            reference_bindings=new_reference_bindings,
            label_aliases=new_label_aliases,
            unit_redirects=new_unit_redirects,
            records=new_records,
            links=post_state["new_links"],
            updated_unresolved=updated_unresolved,
        )
        if patched_ok:
            graph_cache_status = "patched"
        else:
            verified = load_graph(Graph, root, inputs=after_inputs, save_snapshot=True)
            if verified.errors:
                rollback()
                raise ValueError(
                    "post-rename full graph verification failed:\n"
                    + "\n".join(verified.errors)
                )
            graph_cache_status = "rebuilt"

    all_modified = sorted(
        set(tex_files_modified) | set(md_files_modified) | json_files_modified
    )
    return {
        "dry_run": False,
        "renamed": dict(mapping),
        "files_modified": all_modified,
        "tex_files_modified": sorted(tex_files_modified),
        "md_files_modified": sorted(md_files_modified),
        "json_files_modified": sorted(json_files_modified),
        "native_rewrites": native_rewrites_report,
        "redirects_updated": sorted(post_state["redirects_updated"]),
        "rag_patched": rag_patched,
        "graph_cache": graph_cache_status,
    }
