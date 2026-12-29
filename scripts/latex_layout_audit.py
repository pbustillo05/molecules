#!/usr/bin/env python3
"""Map TeX overfull-box diagnostics to units from a SemanTeX CLI export.

This reads the compiler log and semantic metadata, never searches TeX source.
Pass an export from the same source revision as the compilation.
"""
from pathlib import Path
import argparse
import json
import os
import re

ROOT = Path(__file__).resolve().parents[1]
FILE_OPEN = re.compile(
    r"\((?P<path>[A-Za-z0-9_./:+~\-\n\r]+?\.(?:tex|sty|cls|clo|fd|cfg|def|aux|bbl|out|map|enc))(?=[\s)])"
)
OVERFULL = re.compile(
    r"^Overfull \\(?P<box>[hv])box \((?P<amount>[0-9.]+)pt [^)]+\)"
    r"(?P<detail>[^\n]*(?:\n(?!\n)[^\n]*)?)", re.M,
)
BOX_DIAGNOSTIC = re.compile(r"^(?:Overfull|Underfull) \\[hv]box[^\n]*", re.M)
LINE_RANGE = re.compile(r"(?:at lines? |detected at line )(?P<first>\d+)(?:--(?P<last>\d+))?")


def diagnostic_end(log, start):
    ends = [len(log)]
    empty_box = re.search(r"\n \[\][ \t]*(?=\n|$)", log[start:])
    if empty_box:
        ends.append(start + empty_box.end())
    blank = log.find("\n\n", start)
    if blank >= 0:
        ends.append(blank + 2)
    return min(ends)


def layout_warnings(log, nodes, root, source):
    root, source = Path(root).resolve(), Path(source)
    source = source if source.is_absolute() else root / source
    compiler_cwd = source.parent
    by_file = {}
    for node in nodes:
        by_file.setdefault(node.get("file"), []).append(node)
    stack = []
    warnings = []
    diagnostics = {match.start(): match for match in OVERFULL.finditer(log)}
    index = 0
    while index < len(log):
        if index in diagnostics:
            match = diagnostics[index]
            location = LINE_RANGE.search(match.group("detail"))
            filename = next((path for path in reversed(stack) if path in by_file), None)
            first = int(location.group("first")) if location else None
            last = int(location.group("last") or first) if location else None
            candidates = [] if first is None else [
                node for node in by_file.get(filename, [])
                if node.get("start_line", node.get("line", 0)) <= first
                <= node.get("end_line", node.get("line", 0))
            ]
            candidates.sort(key=lambda node:
                            node.get("end_line", node.get("line", 0))
                            - node.get("start_line", node.get("line", 0)))
            container = next((node for node in candidates if node.get("kind") not in ("item", "clause")), None)
            end = diagnostic_end(log, match.end())
            warnings.append({
                "box": match.group("box"), "amount_pt": float(match.group("amount")),
                "file": filename, "line": first, "end_line": last,
                "unit": candidates[0]["id"] if candidates else None,
                "container": container["id"] if container else None,
                "context": log[match.start():min(end, match.end() + 1800)],
            })
            # Font-box dumps can contain unmatched printed parentheses; they
            # are diagnostic payload, not TeX's file nesting notation.
            index = end
            continue
        diagnostic = BOX_DIAGNOSTIC.match(log, index)
        if diagnostic:
            index = diagnostic_end(log, diagnostic.end())
            continue
        if log[index] == "(":
            opened = FILE_OPEN.match(log, index)
            if opened:
                raw = opened.group("path").replace("\n", "").replace("\r", "")
                path = Path(raw)
                if not path.is_absolute():
                    path = compiler_cwd / path
                relative = os.path.relpath(os.path.normpath(path), root)
                stack.append(relative)
                index = opened.end()
                continue
            stack.append(None)
        elif log[index] == ")" and stack:
            stack.pop()
        index += 1
    return warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True,
                        help="JSON produced by semantex export from the compiled revision")
    parser.add_argument("--source", type=Path, default=Path("draft/main.tex"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    graph = json.loads(args.graph.read_text())
    rows = layout_warnings(args.log.read_text(errors="replace"), graph["nodes"], args.root, args.source)
    encoded = json.dumps(rows, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded)
        print(f"Mapped {sum(row['unit'] is not None for row in rows)}/{len(rows)} overfull boxes to semantic units.")
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
