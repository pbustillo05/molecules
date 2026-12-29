"""Comprehensive tests for SemanTeX label linting, deterministic renaming, and cache preservation."""
from __future__ import annotations

from contextlib import nullcontext, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manuscript_graph import Graph, main
from semantex_cache import load_graph
from semantex_links import add_link
from semantex_rag import VectorIndex
from semantex_rename import lint_labels, rename_labels, validate_label
from semantex_runtime import generate_runtime


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeEmbedder:
    signature = {"fixture": "rename-test", "dims": 4}

    def __init__(self, dimensions: int = 4):
        self.dimensions = dimensions
        self.calls: list[str] = []

    def running(self):
        return nullcontext(self)

    def vector(self, text: str, query: bool = False):
        self.calls.append(text)
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vals = [1.0 + (digest[i] / 255.0) for i in range(self.dimensions)]
        return vals


class LabelValidationTests(unittest.TestCase):
    def test_canonical_standard_and_special_labels(self):
        valid_cases = [
            ("thm:compact-moduli", "theorem", "draft"),
            ("thm:conditional-main", "conditionaltheorem", "notes"),
            ("lem:paste-unique", "lemma", "notes"),
            ("prop:segal-slice", "proposition", "notes"),
            ("cor:base-change", "corollary", "notes"),
            ("def:pasting-diagram", "definition", "draft"),
            ("con:pasting-diagram", "definition", "notes"),
            ("not:globular-boundaries", "notation", "notes"),
            ("conv:strict-units", "convention", "notes"),
            ("conj:v1bp-strata", "conjecture", "notes"),
            ("conj:escprog-dualities-v4", "conjecture", "notes"),
            ("rem:historical-note", "remark", "notes"),
            ("obs:dimension-drop", "observation", "notes"),
            ("warn:non-functorial", "warning", "notes"),
            ("ex:planar-tree", "example", "notes"),
            ("cex:non-collarable", "counterexample", "notes"),
            ("cex:bad-lemma", "lemma", "notes"),
            ("src:akin-pair-collars", "theorem", "notes"),
            ("src:pl-input", "manuscriptinput", "draft"),
            ("input:pl-input", "manuscriptinput", "notes"),
            ("prf:compact-moduli", "proof", "draft"),
            ("prf:compact-moduli-v2", "proof", "notes"),
            ("claim:local-step", "claim", "notes"),
            ("hyp:regularity", "hypothesis", "notes"),
            ("assump:finite-strata", "assumption", "notes"),
            ("question:open-cut", "question", "notes"),
            ("question:open-cut-2", "openquestion", "notes"),
            ("prob:pl-isotopy", "problem", "notes"),
            ("exercise:simplicial-check", "exercise", "notes"),
            ("obl:seam-descent", "obligation", "notes"),
            ("tool:collar-transport", "tool", "notes"),
            ("scope:chapter-one", "scope", "notes"),
            ("proposal:new-section", "proposal", "notes"),
            ("clause:transverse-open", "clause", "notes"),
            ("chap:moduli-book", "chapter", "draft"),
            ("app:pl-background", "chapter", "draft"),
            ("sec:overview", "section", "draft"),
            ("subsec:details", "subsection", "draft"),
            ("app:extra-lemmas", "section", "draft"),
            ("part:algebra", "anchor", "draft"),
            ("eq:excess-sum", "proof", "notes"),
            ("eq:conj-identity", "conjecture", "notes"),
            ("fig:cone-diagram", "section", "notes"),
            ("tab:stratification", "theorem", "notes"),
            ("item:first-case", "theorem", "notes"),
            ("item:list-entry", "item", "notes"),
            # Special non-standard authored prefixes
            ("ref:BdBW18:boundary-composition", "lemma", "references"),
            ("prf:ref:BdBW18:boundary-composition", "proof", "references"),
            ("loc:ha-2017:prop-3.1.3.13", "pdf-locator", "references"),
            ("loc:ha-2017:prop-3.1.3.13", None, "notes"),
            ("gap:missing-version-step", "unresolved", "notes"),
            ("gap:missing-version-step", None, "notes"),
        ]
        for label, env, scope in valid_cases:
            with self.subTest(label=label, env=env, scope=scope):
                self.assertEqual(validate_label(label, env, scope=scope), [])

    def test_rejects_bad_prefixes_nested_colons_hashes_and_env_mismatches(self):
        invalid_cases = [
            ("v1bp:obl-rebase", "obligation", "notes", "non-standard prefix"),
            ("current-lem:foo", "lemma", "notes", "non-standard prefix"),
            ("prf:v1bp:thm-foo", "proof", "notes", "nested colons"),
            ("prf:complete:thm:foo", "proof", "notes", "nested colons"),
            ("thm:v7f875cc00c:foo", "theorem", "notes", "hash-like"),
            ("scope:supp-d9a6b03613-51", "scope", "notes", "hash-like"),
            ("ex:v4680943764-foo", "example", "notes", "hash-like"),
            ("thm:MainResult", "theorem", "notes", "lowercase"),
            ("barelabel", "lemma", "notes", "missing <kind>:"),
            ("lem:sec-collision", "lemma", "notes", "navigation token"),
            ("thm:wrong-for-proof", "proof", "notes", "incompatible"),
            ("prf:wrong-for-thm", "theorem", "notes", "incompatible"),
            ("thm:wrong-for-conj", "conjecture", "notes", "incompatible"),
            ("lem:wrong-for-thm", "theorem", "notes", "incompatible"),
            ("ref:BdBW18:in-notes", "lemma", "notes", "references/<KEY>/audit/"),
            ("prf:ref:BdBW18:in-draft", "proof", "draft", "references/<KEY>/audit/"),
            ("ref:BdBW18:wrong-proof", "proof", "references", "prf:ref:"),
            ("prf:ref:BdBW18:wrong-lem", "lemma", "references", "proof environment"),
            ("gap:in-theorem", "theorem", "notes", "reserved"),
            ("loc:ha-2017:in-theorem", "theorem", "notes", "reserved"),
        ]
        for label, env, scope, expected_substr in invalid_cases:
            with self.subTest(label=label, env=env, scope=scope):
                errs = validate_label(label, env, scope=scope)
                self.assertTrue(errs, f"expected violation for {label}")
                self.assertTrue(
                    any(expected_substr in e for e in errs),
                    f"expected {expected_substr!r} in {errs}",
                )
        # Principal proof cannot have subordinate anchor prefix eq:
        self.assertTrue(validate_label("eq:bad-proof", "proof", scope="notes", is_principal=True))


class RenameEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="semantex-rename-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def write(self, relative: str, content: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def cli_json(self, *args: str):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--root", str(self.root), *args])
        self.assertEqual(code, 0)
        return json.loads(buf.getvalue())

    def assert_graph_matches_fresh(self):
        cached = load_graph(Graph, self.root)
        fresh = Graph(self.root)
        self.assertEqual(fresh.errors, [])
        self.assertEqual(cached.errors, [])
        self.assertEqual(cached.export(), fresh.export())
        return fresh

    def test_single_rename_dry_run_registries_and_snapshot_patch(self):
        self.write(
            "draft/main.tex",
            r"""\SemanTeXContext{ctx:main}
\begin{definition}\label[A base object.]{def:base-old}Base.\end{definition}
\begin{theorem}\label[Main result using \mention{def:base-old} and~def:base-old.]{thm:main-old}
By \use{def:base-old}, the result holds.
\end{theorem}
\begin{proof}[label={prf:main-old}, proves={thm:main-old}, heading={Proof of \mention{thm:main-old}}, description={Applies \mention{def:base-old} directly.}]
Invoke \use{def:base-old}.
\end{proof}
""",
        )
        self.write(
            "notes/extra.tex",
            r"""\SemanTeXContext{ctx:extra}
% @related: thm:main-old
\begin{lemma}\label[Equivalent version of~thm:main-old.]{lem:twin}
Twin statement using \use{def:base-old}.
\end{lemma}
""",
        )
        self.write(
            "notes/README.md",
            "See `\\mention{thm:main-old}` and `def:base-old` and \\hiddenmention{prf:main-old}.\n",
        )
        self.write(
            "workflow/document-contexts.json",
            json.dumps({
                "schema_version": 1,
                "contexts": {
                    "ctx:main": {
                        "file": "draft/main.tex",
                        "labels": {
                            "def:base-old": "def:base-old",
                            "thm:main-old": "thm:main-old",
                            "prf:main-old": "prf:main-old",
                        },
                        "references": {},
                    },
                    "ctx:extra": {
                        "file": "notes/extra.tex",
                        "labels": {"lem:twin": "lem:twin"},
                        "references": {},
                    },
                },
            }),
        )
        self.write(
            "workflow/reviews.json",
            json.dumps({
                "schema_version": 1,
                "records": {"thm:main-old": {"status": "unreviewed", "reviews": []}},
            }),
        )
        self.write(
            "workflow/unresolved.json",
            json.dumps({
                "schema_version": 1,
                "records": {
                    "gap:old-ref": {
                        "original_label": "thm:ancient",
                        "source_document": "old.tex",
                        "source_sha256": "a" * 64,
                        "reason": "Missing historical statement.",
                        "status": "unresolved",
                        "mathematical_statement": None,
                        "candidates": ["thm:main-old", "lem:twin"],
                    }
                },
            }),
        )
        # Add both equivalent and derived-from links
        g0 = load_graph(Graph, self.root)
        self.assertEqual(g0.errors, [])
        add_link(g0, "thm:main-old", "lem:twin", "equivalent")
        add_link(g0, "lem:twin", "thm:main-old", "derived-from")
        # Rebuild snapshot with links included
        g0 = load_graph(Graph, self.root)
        self.assertEqual(g0.errors, [])

        before_bytes = {
            p.relative_to(self.root).as_posix(): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and "build/" not in p.relative_to(self.root).as_posix()
        }
        mapping = {
            "def:base-old": "def:base",
            "thm:main-old": "thm:main",
            "prf:main-old": "prf:main",
        }

        # Dry run must leave every file byte-for-byte untouched
        dry = rename_labels(self.root, mapping, dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertIn("draft/main.tex", dry["tex_files_modified"])
        self.assertIn("notes/README.md", dry["md_files_modified"])
        for rel, data in before_bytes.items():
            self.assertEqual((self.root / rel).read_bytes(), data)

        # Real rename
        res = rename_labels(self.root, mapping)
        self.assertFalse(res["dry_run"])
        self.assertEqual(res["graph_cache"], "patched")

        # Verify patched snapshot == fresh Graph(root)
        fresh = self.assert_graph_matches_fresh()
        self.assertIn("thm:main", fresh.nodes)
        self.assertNotIn("thm:main-old", fresh.nodes)
        self.assertEqual(fresh.proofs["prf:main"], "thm:main")
        self.assertEqual(fresh.edges["thm:main"], {"def:base"})

        # Descriptions and heading updated
        main_tex = (self.root / "draft/main.tex").read_text()
        self.assertIn(r"\mention{def:base} and~def:base.", main_tex)
        self.assertIn(r"heading={Proof of \mention{thm:main}}", main_tex)
        self.assertIn(r"description={Applies \mention{def:base} directly.}", main_tex)
        self.assertIn("% @related: thm:main", (self.root / "notes/extra.tex").read_text())

        # Markdown updated
        md = (self.root / "notes/README.md").read_text()
        self.assertEqual(
            md,
            "See `\\mention{thm:main}` and `def:base` and \\hiddenmention{prf:main}.\n",
        )

        # Registries updated
        reviews = json.loads((self.root / "workflow/reviews.json").read_text())
        self.assertIn("thm:main", reviews["records"])
        self.assertNotIn("thm:main-old", reviews["records"])

        unresolved = json.loads((self.root / "workflow/unresolved.json").read_text())
        self.assertEqual(
            unresolved["records"]["gap:old-ref"]["candidates"],
            ["thm:main", "lem:twin"],
        )

        # Equivalence link remains current (not falsely staled) with sorted endpoints!
        links_report = self.cli_json("links", "thm:main", "--json")
        equiv = [l for l in links_report if l["relation"] == "equivalent"]
        self.assertEqual(len(equiv), 1)
        self.assertEqual((equiv[0]["from"], equiv[0]["to"]), ("lem:twin", "thm:main"))
        self.assertEqual(equiv[0]["status"], "current")

        # Runtime generation succeeds cleanly
        registry = json.loads((self.root / "workflow/document-contexts.json").read_text())
        runtime_tex = generate_runtime(fresh, registry)
        self.assertIn("SemanTeXDeclareProofTargetKey", runtime_tex)

    def test_bulk_swap_and_chain_renames_via_map_cli(self):
        self.write(
            "notes/swap_a.tex",
            r"""\begin{lemma}\label[First lemma.]{lem:alpha}Uses \mention{lem:beta}.\end{lemma}
\begin{definition}\label[Step one.]{def:step-one}One.\end{definition}
\begin{definition}\label[Step two.]{def:step-two}Two using \use{def:step-one}.\end{definition}
""",
        )
        self.write(
            "notes/swap_b.tex",
            r"""\begin{lemma}\label[Second lemma.]{lem:beta}Uses \use{lem:alpha} and \use{def:step-two}.\end{lemma}
""",
        )
        load_graph(Graph, self.root)

        map_file = self.root / "rename-plan.json"
        map_file.write_text(
            json.dumps({
                "lem:alpha": "lem:beta",
                "lem:beta": "lem:alpha",
                "def:step-one": "def:step-two",
                "def:step-two": "def:step-three",
            })
        )
        res = self.cli_json("rename", "--map", str(map_file), "--json")
        self.assertEqual(res["graph_cache"], "patched")

        fresh = self.assert_graph_matches_fresh()
        self.assertEqual(fresh.nodes["lem:beta"]["file"], "notes/swap_a.tex")
        self.assertEqual(fresh.nodes["lem:alpha"]["file"], "notes/swap_b.tex")
        self.assertEqual(fresh.edges["lem:alpha"], {"lem:beta", "def:step-three"})
        self.assertEqual(fresh.edges["def:step-three"], {"def:step-two"})

    def test_context_scoped_duplicate_native_labels_and_shadowing_safety(self):
        self.write(
            "notes/v1.tex",
            r"""\SemanTeXContext{ctx:v1}
\begin{theorem}\label[Historical theorem.]{thm:foo}Old.\end{theorem}
\begin{proof}[label={prf:foo}, proves={thm:foo}, description={Old proof.}]Done.\end{proof}
""",
        )
        self.write(
            "notes/live.tex",
            r"""\SemanTeXContext{ctx:live}
\begin{theorem}\label[Current theorem.]{thm:foo}Live.\end{theorem}
""",
        )
        self.write(
            "notes/consumer.tex",
            r"""\SemanTeXContext{ctx:consumer}
\begin{lemma}\label[Uses both versions.]{lem:both}
Old: \use{thm:v1-ref}; Live: \use{thm:foo}; External direct: \mention{thm:other}.
\end{lemma}
\begin{theorem}\label[Local shadowed name.]{thm:shadow}Shadow.\end{theorem}
""",
        )
        self.write(
            "notes/other.tex",
            r"""\SemanTeXContext{ctx:other}
\begin{theorem}\label[Another theorem.]{thm:other}Other.\end{theorem}
""",
        )
        self.write(
            "workflow/document-contexts.json",
            json.dumps({
                "schema_version": 1,
                "contexts": {
                    "ctx:v1": {
                        "file": "notes/v1.tex",
                        "labels": {
                            "thm:foo": "thm:v1234567890:foo",
                            "prf:foo": "prf:v1234567890:foo",
                        },
                        "references": {},
                    },
                    "ctx:live": {
                        "file": "notes/live.tex",
                        "labels": {"thm:foo": "thm:foo"},
                        "references": {},
                    },
                    "ctx:consumer": {
                        "file": "notes/consumer.tex",
                        "labels": {
                            "lem:both": "lem:both",
                            "thm:shadow": "thm:local-shadow",
                        },
                        "references": {"thm:v1-ref": "thm:v1234567890:foo"},
                    },
                    "ctx:other": {
                        "file": "notes/other.tex",
                        "labels": {"thm:other": "thm:other"},
                        "references": {},
                    },
                },
            }),
        )
        load_graph(Graph, self.root)
        live_before = (self.root / "notes/live.tex").read_bytes()

        # 1. Default rename (without --sync-native): keeps clean native thm:foo in notes/v1.tex
        res = rename_labels(
            self.root,
            {
                "thm:v1234567890:foo": "thm:foo-v1",
                "prf:v1234567890:foo": "prf:foo-v1",
            },
        )
        self.assertNotIn("notes/v1.tex", res["tex_files_modified"])
        self.assertEqual((self.root / "notes/live.tex").read_bytes(), live_before)
        fresh = self.assert_graph_matches_fresh()
        self.assertEqual(fresh.edges["lem:both"], {"thm:foo-v1", "thm:foo"})
        self.assertEqual(fresh.proofs["prf:foo-v1"], "thm:foo-v1")
        ctx = json.loads((self.root / "workflow/document-contexts.json").read_text())
        self.assertEqual(ctx["contexts"]["ctx:v1"]["labels"]["thm:foo"], "thm:foo-v1")
        self.assertEqual(ctx["contexts"]["ctx:consumer"]["references"]["thm:v1-ref"], "thm:foo-v1")
        generate_runtime(fresh, ctx)

        # 2. Rename WITH --sync-native rewrites notes/v1.tex natively without touching notes/live.tex
        res2 = rename_labels(self.root, {"thm:foo-v1": "thm:foo-legacy"}, sync_native=True)
        self.assertIn("notes/v1.tex", res2["tex_files_modified"])
        self.assertIn("{thm:foo-legacy}", (self.root / "notes/v1.tex").read_text())
        self.assertEqual((self.root / "notes/live.tex").read_bytes(), live_before)
        fresh2 = self.assert_graph_matches_fresh()
        self.assertEqual(fresh2.edges["lem:both"], {"thm:foo-legacy", "thm:foo"})
        generate_runtime(fresh2, json.loads((self.root / "workflow/document-contexts.json").read_text()))

        # 3. Shadowing protection: rename thm:other -> thm:shadow (notes/consumer.tex has local
        # native thm:shadow -> thm:local-shadow, so consumer must NOT rewrite \mention{thm:other}
        # to \mention{thm:shadow}, which would silently point to thm:local-shadow!).
        rename_labels(self.root, {"thm:other": "thm:shadow"})
        fresh3 = self.assert_graph_matches_fresh()
        refs = [r for r in fresh3.references("lem:both") if r["command"] == "mention"]
        self.assertEqual(refs[0]["target"], "thm:shadow")
        ctx3 = json.loads((self.root / "workflow/document-contexts.json").read_text())
        self.assertEqual(ctx3["contexts"]["ctx:consumer"]["references"]["thm:other"], "thm:shadow")
        generate_runtime(fresh3, ctx3)

    def test_proof_metadata_descriptions_and_tilde_boundaries(self):
        self.write(
            "notes/meta.tex",
            r"""\begin{definition}\label[First def.]{def:old}A.\end{definition}
\begin{definition}\label[Extended def.]{def:old-ext}B.\end{definition}
% @proof: prf:old-two
% @related: def:old, def:old-ext
% @supersedes: def:old
\begin{lemma}\label[Uses \mention{def:old} and~def:old, not~def:old-ext.]{lem:old}
Claim using \use{def:old}.
\end{lemma}
\begin{proof}[label={prf:old-one}, proves={lem:old}, description={First proof of~lem:old.}]
One.
\end{proof}
\begin{proof}[label={prf:old-two}, proves={lem:old}, description={Second proof of \mention{lem:old}.}]
Two using \use{def:old}.
\end{proof}
""",
        )
        load_graph(Graph, self.root)
        rename_labels(
            self.root,
            {
                "def:old": "def:new",
                "lem:old": "lem:new",
                "prf:old-two": "prf:new-two",
            },
        )
        text = (self.root / "notes/meta.tex").read_text()
        self.assertIn("% @proof: prf:new-two", text)
        self.assertIn("% @related: def:new, def:old-ext", text)
        self.assertIn("% @supersedes: def:new", text)
        self.assertIn(r"\mention{def:new} and~def:new, not~def:old-ext.", text)
        self.assertIn("description={First proof of~lem:new.}", text)
        self.assertIn(r"description={Second proof of \mention{lem:new}.}", text)
        fresh = self.assert_graph_matches_fresh()
        self.assertEqual(fresh.selected_proofs["lem:new"], "prf:new-two")

    def test_markdown_updates_and_exclusions(self):
        self.write(
            "notes/unit.tex",
            r"""\begin{conjecture}\label[Gray conjecture.]{conj:uni-gray-old}Conjecture.\end{conjecture}
\begin{conjecture}\label[Other conjecture.]{conj:uni-gray-old-2}Other.\end{conjecture}
""",
        )
        md_content = (
            "Active: `\\mention{conj:uni-gray-old}` and \\hiddenmention{conj:uni-gray-old}.\n"
            "Bound: `\\mention{conj:bound-alias}`.\n"
            "| Label | Status |\n"
            "| --- | --- |\n"
            "| `conj:uni-gray-old` | Open |\n"
            "| `conj:uni-gray-old-2` | Open |\n"
            "Inline non-label code: `scripts/semantex get conj:uni-gray-old`\n"
            "<!-- \\mention{conj:uni-gray-old} `conj:uni-gray-old` -->\n"
            "```python\n"
            'x = "`conj:uni-gray-old`"  # \\mention{conj:uni-gray-old}\n'
            "```\n"
            "~~~\n"
            "\\mention{conj:uni-gray-old} `conj:uni-gray-old`\n"
            "~~~\n"
            "10. **Nested list test**\n"
            "    - Nested bullet: `\\mention{conj:uni-gray-old}` and `conj:uni-gray-old`.\n"
            "    indented `conj:uni-gray-old` \\mention{conj:uni-gray-old}\n"
        )
        self.write("notes/README.md", md_content)
        self.write("workflow/CURRENT.md", "Frontier: `\\mention{conj:uni-gray-old}` (`conj:uni-gray-old`).\n")
        self.write("AGENTS.md", "Target: `\\mention{conj:uni-gray-old}`.\n")
        self.write("migration/snapshot.md", "Frozen: `\\mention{conj:uni-gray-old}` and `conj:uni-gray-old`.\n")
        self.write("notes/archived/old.md", "Archived: `\\mention{conj:uni-gray-old}` and `conj:uni-gray-old`.\n")
        self.write(
            "workflow/reference-bindings.json",
            json.dumps({
                "schema_version": 1,
                "files": {"notes/README.md": {"conj:bound-alias": "conj:uni-gray-old"}},
            }),
        )
        load_graph(Graph, self.root)

        res = rename_labels(self.root, {"conj:uni-gray-old": "conj:uni-gray"})
        self.assertIn("notes/README.md", res["md_files_modified"])
        self.assertIn("workflow/CURRENT.md", res["md_files_modified"])
        self.assertIn("AGENTS.md", res["md_files_modified"])
        self.assertNotIn("migration/snapshot.md", res["md_files_modified"])
        self.assertNotIn("notes/archived/old.md", res["md_files_modified"])

        readme = (self.root / "notes/README.md").read_text()
        self.assertIn("Active: `\\mention{conj:uni-gray}` and \\hiddenmention{conj:uni-gray}.", readme)
        self.assertIn("Bound: `\\mention{conj:uni-gray}`.", readme)
        self.assertIn("| `conj:uni-gray` | Open |", readme)
        self.assertIn("| `conj:uni-gray-old-2` | Open |", readme)
        self.assertIn("`scripts/semantex get conj:uni-gray-old`", readme)
        self.assertIn("<!-- \\mention{conj:uni-gray-old} `conj:uni-gray-old` -->", readme)
        self.assertIn('x = "`conj:uni-gray-old`"  # \\mention{conj:uni-gray-old}', readme)
        self.assertIn("    - Nested bullet: `\\mention{conj:uni-gray}` and `conj:uni-gray`.", readme)
        self.assertIn("    indented `conj:uni-gray-old` \\mention{conj:uni-gray-old}", readme)

        # Bound alias dropped from reference-bindings.json
        rb = json.loads((self.root / "workflow/reference-bindings.json").read_text())
        self.assertEqual(rb["files"], {})

        # Excluded files byte-for-byte untouched
        self.assertIn("conj:uni-gray-old", (self.root / "migration/snapshot.md").read_text())
        self.assertIn("conj:uni-gray-old", (self.root / "notes/archived/old.md").read_text())
        self.assert_graph_matches_fresh()

    def test_unit_redirects_target_and_canonical_sha256_preservation(self):
        old_tex = (
            r"\begin{definition}\label[An object.]{def:old}Object.\end{definition}" "\n"
            r"\begin{lemma}\label[A claim.]{lem:old}Claim.\end{lemma}" "\n"
            r"\begin{proof}[label={prf:old},proves={lem:old},description={Uses object.}]\use{def:old}\end{proof}"
        )
        self.write("notes/old.tex", old_tex)
        old_g = Graph(self.root)
        self.assertEqual(old_g.errors, [])
        self.write("workflow/history/old.tex", old_tex)
        (self.root / "notes/old.tex").unlink()

        cur_tex = old_tex.replace(":old", ":cur")
        self.write("notes/cur.tex", cur_tex)
        self.write("migration/equiv.md", "Editorial equivalence checked.\n")
        cur_g = Graph(self.root)
        self.assertEqual(cur_g.errors, [])

        records = {}
        for k in ("def:old", "lem:old", "prf:old"):
            n = old_g.nodes[k]
            target = k.replace(":old", ":cur")
            records[k] = {
                "target": target,
                "canonical_unit_sha256": cur_g.unit_identity_hash(target),
                "original": {
                    "source_label": k,
                    "kind": n["kind"],
                    "file": "notes/old.tex",
                    "evidence_file": "workflow/history/old.tex",
                    "source_sha256": sha(old_tex.encode()),
                    "unit_sha256": sha(old_g.source(k).encode()),
                    "start": n["start"],
                    "end": n["end"],
                    "line": n["line"],
                    "end_line": n["end_line"],
                    "column": n["column"],
                    "context": {"labels": {k: k}},
                    "historical_status": "Historical",
                    "review_status": "unreviewed",
                    **({"proof_of": "lem:old"} if k == "prf:old" else {}),
                },
                "review": {
                    "status": "reviewed-equivalent",
                    "reviewer": "rev",
                    "report": "migration/equiv.md",
                    "report_sha256": sha((self.root / "migration/equiv.md").read_bytes()),
                    "basis": "Identical modulo labels.",
                },
            }
        self.write("workflow/unit-redirects.json", json.dumps({"schema_version": 1, "redirects": records}))
        self.write("notes/user.tex", r"\begin{lemma}\label[Uses retired.]{lem:user}\use{lem:old}\end{lemma}")
        load_graph(Graph, self.root)

        orig_evidence = (self.root / "migration/equiv.md").read_bytes()
        orig_hist = (self.root / "workflow/history/old.tex").read_bytes()

        # Refuses renaming a retired redirect key itself
        with self.assertRaisesRegex(ValueError, "retired redirect"):
            rename_labels(self.root, {"lem:old": "lem:nope"})

        # Refuses changing kind of redirect target
        with self.assertRaisesRegex(ValueError, "preserve kind"):
            rename_labels(self.root, {"def:cur": "con:cur"})

        # Renaming canonical targets updates target AND canonical_unit_sha256 cleanly!
        res = rename_labels(
            self.root,
            {"def:cur": "def:canonical", "lem:cur": "lem:canonical", "prf:cur": "prf:canonical"},
        )
        self.assertEqual(res["graph_cache"], "patched")
        self.assertEqual(set(res["redirects_updated"]), {"def:old", "lem:old", "prf:old"})
        self.assertEqual((self.root / "migration/equiv.md").read_bytes(), orig_evidence)
        self.assertEqual((self.root / "workflow/history/old.tex").read_bytes(), orig_hist)

        ur = json.loads((self.root / "workflow/unit-redirects.json").read_text())["redirects"]
        self.assertEqual(ur["lem:old"]["target"], "lem:canonical")
        self.assertEqual(ur["lem:old"]["original"], records["lem:old"]["original"])
        self.assertEqual(ur["lem:old"]["review"], records["lem:old"]["review"])

        fresh = self.assert_graph_matches_fresh()
        self.assertEqual(fresh.resolve_id("lem:old"), "lem:canonical")
        self.assertEqual(fresh.edges["lem:user"], {"lem:canonical"})

    def test_audit_semantex_json_and_live_aliases(self):
        paper_tex = r"\begin{theorem}\label{main}Published claim.\end{theorem}" "\n"
        self.write("references/P/paper.tex", paper_tex)
        self.write("references/P/audit/app.md", "Checked specialization.\n")
        self.write(
            "references/P/audit/overlay.tex",
            r"""\begin{theorem}\label[Overlay claim.]{ref:P:old-claim}
Restates \cite[text={Thm 1}, label={main}]{P}.
\end{theorem}
\begin{proof}[label={prf:ref:P:old-claim}, proves={ref:P:old-claim}, description={Restated proof.}]
Verified from \cite[text={Thm 1}, label={main}]{P}.
\end{proof}
""",
        )
        self.write(
            "notes/src_use.tex",
            r"""\begin{theorem}\label[Checked application.]{src:old-app}
\label[Same frame alias.]{thm:old-alias}
By \cite[text={Thm 1}, label={main}]{P}.
\end{theorem}
\begin{lemma}\label[Uses alias.]{lem:client}Uses \use{thm:old-alias}.\end{lemma}
""",
        )
        self.write(
            "workflow/label-aliases.json",
            json.dumps({
                "schema_version": 1,
                "files": {"notes/src_use.tex": {"thm:old-alias": "src:old-app"}},
            }),
        )
        paper_sha = sha(paper_tex.encode())
        self.write(
            "references/P/audit/semantex.json",
            json.dumps({
                "schema_version": 1,
                "applications": {"src:old-app": "app.md"},
                "units": {
                    "ref:P:old-claim": {
                        "representation": "restatement",
                        "coverage": "statement",
                        "dependencies": "partial",
                        "source_sha256": paper_sha,
                    },
                    "prf:ref:P:old-claim": {
                        "representation": "restatement",
                        "coverage": "proof",
                        "dependencies": "partial",
                        "source_sha256": paper_sha,
                    },
                },
            }),
        )
        load_graph(Graph, self.root)

        # Must preserve ref:P: prefix and src: prefix on registered applications
        with self.assertRaisesRegex(ValueError, "provenance overlay prefix"):
            rename_labels(self.root, {"ref:P:old-claim": "thm:bad"})
        with self.assertRaisesRegex(ValueError, "src: prefix"):
            rename_labels(self.root, {"src:old-app": "thm:bad-app"})

        rename_labels(
            self.root,
            {
                "src:old-app": "src:new-app",
                "thm:old-alias": "thm:new-alias",
                "ref:P:old-claim": "ref:P:new-claim",
                "prf:ref:P:old-claim": "prf:ref:P:new-claim",
            },
        )
        audit = json.loads((self.root / "references/P/audit/semantex.json").read_text())
        self.assertEqual(audit["applications"], {"src:new-app": "app.md"})
        self.assertEqual(sorted(audit["units"]), ["prf:ref:P:new-claim", "ref:P:new-claim"])
        aliases = json.loads((self.root / "workflow/label-aliases.json").read_text())
        self.assertEqual(aliases["files"]["notes/src_use.tex"], {"thm:new-alias": "src:new-app"})

        fresh = self.assert_graph_matches_fresh()
        self.assertEqual(fresh.resolve_id("thm:new-alias"), "src:new-app")
        self.assertEqual(fresh.edges["lem:client"], {"src:new-app"})
        self.assertIn("provenance", fresh.nodes["ref:P:new-claim"])

    def test_rag_sqlite_in_place_rename_zero_vector_recompute(self):
        self.write(
            "draft/main.tex",
            r"""\begin{lemma}\label[A projection fixes its image.]{lem:alpha}Alpha.\end{lemma}
\begin{lemma}\label[An idempotent splits.]{lem:beta}Beta.\end{lemma}
\begin{definition}\label[A linear operator.]{def:old-op}Operator.\end{definition}
""",
        )
        g_before = load_graph(Graph, self.root)
        self.assertEqual(g_before.errors, [])

        index = VectorIndex(self.root, "light", 4)
        backend = FakeEmbedder(4)
        build_info = index.build(g_before, backend)
        self.assertEqual(build_info["units"], 3)

        # Insert an orphaned stale unit row colliding with a future target to test robustness
        with sqlite3.connect(index.path) as db:
            db.execute("INSERT INTO units VALUES (?, ?)", ("def:new-op", "0" * 64))
            vectors_before = dict(db.execute("SELECT digest, v FROM vectors ORDER BY digest"))
            units_before = dict(db.execute("SELECT id, digest FROM units"))

        res = rename_labels(
            self.root,
            {
                "lem:alpha": "lem:beta",
                "lem:beta": "lem:alpha",
                "def:old-op": "def:new-op",
            },
        )
        self.assertEqual(res["rag_patched"], {"light": 3})

        with sqlite3.connect(index.path) as db:
            vectors_after = dict(db.execute("SELECT digest, v FROM vectors ORDER BY digest"))
            units_after = dict(db.execute("SELECT id, digest FROM units"))

        # Vectors table is byte-for-byte untouched!
        self.assertEqual(vectors_after, vectors_before)
        # Units table mapped exact digests across swap & rename!
        self.assertEqual(units_after["lem:beta"], units_before["lem:alpha"])
        self.assertEqual(units_after["lem:alpha"], units_before["lem:beta"])
        self.assertEqual(units_after["def:new-op"], units_before["def:old-op"])
        self.assertNotIn("def:old-op", units_after)

        # VectorIndex.status reports 100% current, 0 stale, 0 removed!
        g_after = self.assert_graph_matches_fresh()
        status = index.status(g_after, set(g_after.nodes), {"draft"})
        self.assertEqual(status["coverage"]["draft"]["eligible"], 3)
        self.assertEqual(status["coverage"]["draft"]["current"], 3)
        self.assertEqual(status["removed"], [])

        # Neighbor ranking runs directly against patched DB without StaleIndex!
        ranked = index.rank(g_after, set(g_after.nodes), label="def:new-op")
        self.assertEqual({nid for nid, _ in ranked}, {"lem:alpha", "lem:beta"})

    def test_safety_refusals_and_lint_labels_cli(self):
        self.write(
            "draft/main.tex",
            r"""\begin{theorem}\label[Clean theorem.]{thm:clean}Clean.\end{theorem}
\begin{proof}[label={prf:clean}, proves={thm:clean}, description={Clean proof.}]Done.\end{proof}
\begin{lemma}\label[Existing lemma.]{lem:existing}Existing.\end{lemma}
\begin{section}\label{sec:intro}\end{section}
""",
        )
        self.write(
            "notes/messy.tex",
            r"""\begin{lemma}\label[Bad hash label.]{lem:v7f875cc00c:bad}Bad.\end{lemma}
\begin{conjecture}\label[Wrong prefix.]{thm:not-a-conj}Wrong.\end{conjecture}
""",
        )
        self.write(
            "notes/history/old.tex",
            r"\begin{lemma}\label[Historical bad label.]{v1bp:old}Old.\end{lemma}",
        )
        self.write(
            "references/P/paper.tex",
            r"\begin{theorem}\label{upstream}Upstream.\end{theorem}",
        )
        self.write(
            "workflow/unresolved.json",
            json.dumps({
                "schema_version": 1,
                "records": {
                    "gap:missing": {
                        "original_label": "lem:gone",
                        "source_document": "gone.tex",
                        "source_sha256": "b" * 64,
                        "reason": "Missing.",
                        "status": "unresolved",
                        "mathematical_statement": None,
                        "candidates": [],
                    }
                },
            }),
        )

        # lint-labels CLI tests
        all_lint = self.cli_json("lint-labels", "--scope", "draft,notes", "--json")
        self.assertEqual(all_lint["violation_count"], 3)
        active_lint = self.cli_json("lint-labels", "--scope", "draft,notes", "--active-only", "--json")
        self.assertEqual(active_lint["violation_count"], 2)
        draft_lint = self.cli_json("lint-labels", "--scope", "draft", "--json")
        self.assertEqual(draft_lint["violation_count"], 0)

        with redirect_stdout(io.StringIO()):
            strict_code = main(["--root", str(self.root), "lint-labels", "--scope", "notes", "--strict"])
        self.assertEqual(strict_code, 1)

        # Safety refusals
        with self.assertRaisesRegex(ValueError, "non-authored|retained"):
            rename_labels(self.root, {"P:upstream": "thm:steal"})
        with self.assertRaisesRegex(ValueError, "special non-authored"):
            rename_labels(self.root, {"gap:missing": "lem:fake"})
        with self.assertRaisesRegex(ValueError, "collides"):
            rename_labels(self.root, {"lem:v7f875cc00c:bad": "lem:existing"})
        with self.assertRaisesRegex(ValueError, "prf: prefix"):
            rename_labels(self.root, {"prf:clean": "lem:not-a-proof"})
        with self.assertRaisesRegex(ValueError, "navigation"):
            rename_labels(self.root, {"thm:clean": "sec:not-a-thm"})
        with self.assertRaisesRegex(ValueError, "invalid target label"):
            rename_labels(self.root, {"thm:not-a-conj": "lem:still-wrong"})

        # --allow-nonstandard permits non-standard target while keeping structural checks
        rename_labels(self.root, {"thm:not-a-conj": "v1bp:kept"}, allow_nonstandard=True)
        self.assertIn("v1bp:kept", Graph(self.root).nodes)

        # Refuses when graph already has structural errors
        self.write("notes/broken.tex", r"\begin{lemma}\label[Broken.]{lem:broken}\use{lem:does-not-exist}\end{lemma}")
        with self.assertRaisesRegex(ValueError, "structural errors"):
            rename_labels(self.root, {"thm:clean": "thm:cleaner"})

    def test_unresolved_dict_candidates_remapping(self):
        self.write(
            "notes/old.tex",
            r"\begin{lemma}\label[Candidate lemma.]{lem:v7f875cc00c:cand}Body.\end{lemma}" "\n",
        )
        self.write(
            "workflow/unresolved.json",
            json.dumps({
                "schema_version": 1,
                "records": {
                    "gap:version-demo": {
                        "original_label": "lem:cand",
                        "source_document": "old.tex",
                        "source_sha256": "c" * 64,
                        "reason": "Ambiguous version.",
                        "status": "unresolved",
                        "mathematical_statement": None,
                        "candidates": [
                            {
                                "source": "orig/old.tex",
                                "target": "notes/old.tex",
                                "id": "lem:v7f875cc00c:cand",
                                "original_label": "lem:cand",
                            },
                            "lem:v7f875cc00c:cand",
                        ],
                    }
                },
            }),
        )
        load_graph(Graph, self.root)

        res = rename_labels(self.root, {"lem:v7f875cc00c:cand": "lem:cand-v1"})
        self.assertIn("workflow/unresolved.json", res["json_files_modified"])
        updated = json.loads((self.root / "workflow/unresolved.json").read_text())
        cands = updated["records"]["gap:version-demo"]["candidates"]
        self.assertEqual(cands[0]["id"], "lem:cand-v1")
        self.assertEqual(cands[0]["original_label"], "lem:cand")
        self.assertEqual(cands[1], "lem:cand-v1")
        self.assert_graph_matches_fresh()


if __name__ == "__main__":
    unittest.main()
