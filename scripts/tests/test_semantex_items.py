"""Clause containment, contextual retrieval, renaming and actual PDF links."""
from pathlib import Path
from contextlib import nullcontext
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manuscript_graph import Graph, ROLES, sha
from semantex_cache import load_graph
from semantex_rag import VectorIndex, context_bundle, embedding_inputs, lexical_rank
from semantex_rename import rename_labels
from semantex_runtime import (generate_runtime, plan_contexts, runtime_key,
                              record_main_presentation, main_presentation,
                              item_display_parents, write_runtime)

ROOT = Path(__file__).resolve().parents[2]


class ItemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="semantex-items-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for folder in ("notes", "workflow", "preamble"):
            (self.root / folder).mkdir()
        self.source = self.root / "notes/items.tex"
        self.source.write_text(r"""\documentclass{article}
\usepackage{amsmath,amsthm,enumitem,hyperref}
\usepackage{semantex}
\newtheorem{lemma}{Lemma}
\newtheorem{definition}{Definition}
\begin{document}
\begin{definition}\label[The input object.]{def:input}An input.\end{definition}
\begin{lemma}\label[Three requirements under a common hypothesis.]{lem:parent}
Assume the common hypothesis. \hiddenuse{def:input}
\begin{enumerate}[label=(\roman*)]
\item\label[The first requirement.]{item:first}First.
\begin{enumerate}[label=(\alph*)]
\item\label[A nested requirement.]{item:nested}Nested.
\end{enumerate}
The first requirement resumes here.
\item[(P)]\label[A named requirement.]{item:named}Named.
\item An intentionally unlabelled item.
\end{enumerate}
\end{lemma}
\begin{proof}[label={prf:parent},proves={lem:parent},description={A simultaneous proof.}]
Proof in the common setup.\end{proof}
\begin{lemma}\label[A consequence of the nested requirement.]{lem:use}
\use{item:nested}.\end{lemma}
References: \mention{item:first}; \mention{item:nested}; \mention{item:named}.
\end{document}
""")

    def graph(self):
        graph = Graph(self.root)
        self.assertEqual(graph.errors, [])
        return graph

    def test_nested_items_have_exact_spans_and_distinct_containment(self):
        graph = self.graph()
        self.assertEqual(graph.nodes["item:first"]["parent"], "lem:parent")
        self.assertEqual(graph.nodes["item:nested"]["parent"], "item:first")
        self.assertEqual(graph.nodes["item:named"]["parent"], "lem:parent")
        self.assertIn("resumes here", graph.source("item:first"))
        self.assertNotIn("Named.", graph.source("item:first"))
        self.assertNotIn("resumes here", graph.source("item:nested"))
        self.assertEqual(graph.direct_edges["lem:parent"], {"def:input"})
        self.assertNotIn("lem:parent", graph.edges["item:nested"])
        self.assertIn("def:input", graph.closure("lem:use"))
        self.assertEqual(graph.status("item:nested"), "subordinate")
        self.assertEqual(len(graph.item_inventory["notes/items.tex"]), 4)
        self.assertEqual(graph.nodes["item:named"]["item_tag"], "(P)")

    def test_retrieval_and_fingerprint_include_hypotheses_and_parent_proof(self):
        graph = self.graph()
        blocks = graph.blocks("item:nested")
        self.assertEqual(blocks[0]["id"], "item:nested")
        self.assertIn(("lem:parent", "parent-context"), [(b["id"], b["role"]) for b in blocks])
        self.assertIn(("prf:parent", "parent-proof-context"), [(b["id"], b["role"]) for b in blocks])
        self.assertNotIn("item:nested", graph.selected_proofs)
        context = context_bundle(graph, ["item:nested"], 0, 10000, set(graph.nodes))
        self.assertIn("common hypothesis", "".join(b["latex"] for b in context["blocks"]))
        before = graph.fingerprint("item:nested")
        self.source.write_text(self.source.read_text().replace("common hypothesis", "different hypothesis"))
        self.assertNotEqual(before, self.graph().fingerprint("item:nested"))

    def test_parent_queries_find_clause_consumers_without_logical_containment_edges(self):
        graph = self.graph()
        self.assertEqual(graph.direct_edges["lem:use"], {"item:nested"})
        self.assertNotIn("lem:parent", graph.edges["item:nested"])
        self.assertIn("lem:use", graph.distances("lem:parent", reverse=True, depth=1))
        self.assertIn("lem:use", graph.dependents["lem:parent"])
        self.assertTrue(any(ref["target"] == "item:nested" and ref.get("contained_in") == "lem:parent"
                            for ref in graph.references("lem:parent", reverse=True)))
        path = graph.why("lem:use", "lem:parent")
        self.assertEqual(path["path"], ["lem:use", "item:nested", "item:first", "lem:parent"])
        self.assertEqual([step["relation"] for step in path["steps"]],
                         ["uses", "contained-in", "contained-in"])
        self.assertTrue(path["steps"][0]["uses"])
        self.assertIn("lem:parent", graph.closure("lem:use"))
        self.assertIn("prf:parent", graph.closure("lem:use"))
        self.assertIn("lem:parent", graph.closure("lem:use", support=False))
        self.assertNotIn("prf:parent", graph.closure("lem:use", support=False))
        self.assertEqual(graph.order(graph.closure("lem:use", support=False))[-1], "lem:use")

    def test_equation_labels_inside_items_remain_equation_anchors(self):
        self.source.write_text(self.source.read_text().replace("First.", r"First.\begin{equation}\label[An equation.]{eq:first}1=1\end{equation}"))
        graph = self.graph()
        self.assertEqual(graph.nodes["item:first"]["parent"], "lem:parent")
        self.assertNotIn("parent", graph.nodes["eq:first"])
        self.assertEqual(graph.nodes["eq:first"]["kind"], "eq")
        self.assertEqual(graph.source("eq:first"), r"\label[An equation.]{eq:first}")

    def test_dedicated_item_proof_is_explicit(self):
        self.source.write_text(self.source.read_text().replace(r"\end{document}", r"""
\begin{proof}[label={prf:item},proves={item:nested},description={A dedicated clause argument.}]
Dedicated argument.\end{proof}
\end{document}"""))
        graph = self.graph()
        self.assertEqual(graph.selected_proofs["item:nested"], "prf:item")
        self.assertEqual(graph.status("item:nested"), "unreviewed")

    def test_acceptance_uses_parent_support_without_accepting_item_independently(self):
        self.source.write_text(self.source.read_text().replace("Proof in the common setup.",
            r"\begin{enumerate}\item\label[A step in the parent proof.]{item:proof-support}Step.\end{enumerate}").replace(r"\end{document}", r"""
\begin{proof}[label={prf:use},proves={lem:use},description={Uses the established clause.}]
\use{item:nested}.\end{proof}
\end{document}"""))
        graph = self.graph()
        records = {}
        for node, record in graph.nodes.items():
            if record["kind"] == "item":
                continue
            reviews = []
            for role, verdict in ROLES.items():
                report = f"workflow/{node.replace(':', '-')}-{role}.md"
                (self.root / report).write_text("Independent fixture review.")
                reviews.append(dict(role=role, reviewer=role, verdict=verdict,
                    fingerprint=graph.fingerprint(node), report=report,
                    report_sha256=sha((self.root / report).read_bytes())))
            records[node] = dict(status="accepted", author="fixture-author", reviews=reviews)
        (self.root / "workflow/reviews.json").write_text(json.dumps(dict(schema_version=1, records=records)))
        accepted = self.graph()
        self.assertEqual(accepted.status("lem:parent"), "accepted")
        self.assertEqual(accepted.status("item:nested"), "subordinate")
        self.assertEqual(accepted.support_status("item:nested"), "accepted")
        self.assertEqual(accepted.describe("item:nested")["support_status"], "accepted")
        self.assertEqual(accepted.status("lem:use"), "accepted")
        self.assertEqual(accepted.support_status("item:proof-support"), "accepted")
        records["lem:parent"]["status"] = "disputed"
        (self.root / "workflow/reviews.json").write_text(json.dumps(dict(schema_version=1, records=records)))
        disputed = self.graph()
        self.assertEqual(disputed.support_status("item:proof-support"), "disputed")
        self.assertEqual(disputed.status("lem:use"), "stale")

    def test_own_condition_cannot_be_an_unproved_premise(self):
        self.source.write_text(self.source.read_text().replace("Proof in the common setup.", r"\use{item:first}."))
        graph = Graph(self.root)
        self.assertTrue(any("own contained clause item:first" in error for error in graph.errors))

    def test_parent_and_item_renames_preserve_cached_containment(self):
        before = load_graph(Graph, self.root)
        self.assertEqual(before.errors, [])
        rename_labels(self.root, {"lem:parent": "lem:renamed", "item:first": "item:renamed"})
        graph = load_graph(Graph, self.root)
        self.assertEqual(graph.errors, [])
        self.assertEqual(graph.nodes["item:renamed"]["parent"], "lem:renamed")
        self.assertEqual(graph.nodes["item:nested"]["parent"], "item:renamed")
        self.assertEqual(graph.nodes["item:nested"]["context_dependencies"], ["def:input"])
        self.assertEqual(graph.edges["item:nested"], {"def:input"})
        rebuilt = Graph(self.root)
        self.assertEqual(graph.nodes["item:nested"], rebuilt.nodes["item:nested"])
        self.assertEqual(graph.item_inventory, rebuilt.item_inventory)

    def test_short_references_keep_identity_and_rename_in_tex_and_markdown(self):
        self.source.write_text(self.source.read_text().replace(r"\use{item:nested}", r"\use[short]{item:nested}"))
        note = self.root / "notes/links.md"
        note.write_text(r"See `\mention[short]{item:nested}`.")
        graph = self.graph()
        short = [occ for occ in graph.occurrences if occ.get("display") == "short"]
        self.assertEqual(len(short), 2)
        self.assertEqual({occ["target"] for occ in short}, {"item:nested"})
        self.assertEqual(graph.direct_edges["lem:use"], {"item:nested"})
        rename_labels(self.root, {"item:nested": "item:renamed"})
        self.assertIn(r"\use[short]{item:renamed}", self.source.read_text())
        self.assertIn(r"\mention[short]{item:renamed}", note.read_text())
        self.assertEqual(self.graph().errors, [])
        self.source.write_text(self.source.read_text().replace("[short]", "[unknown]"))
        self.assertTrue(any("display modifier" in error for error in Graph(self.root).errors))

    def test_native_item_names_in_historical_versions_keep_distinct_parents(self):
        graph = self.graph()
        names = list(graph.nodes)
        copied = self.root / "notes/version.tex"
        copied.write_text(self.source.read_text())
        mappings = {}
        for file, version in (("notes/items.tex", "a"), ("notes/version.tex", "b")):
            mappings[file] = {name: name + "-" + version for name in names}
        (self.root / "workflow/label-namespaces.json").write_text(json.dumps(dict(files=mappings)))
        graph = self.graph()
        for version in ("a", "b"):
            self.assertEqual(graph.nodes["item:first-" + version]["parent"], "lem:parent-" + version)
            self.assertEqual(graph.nodes["item:nested-" + version]["parent"], "item:first-" + version)

    def test_semantic_items_are_searchable_and_embedded_with_context(self):
        self.source.write_text(self.source.read_text().replace(r"\end{document}", r"""
\section{Navigation}\label{sec:nav}
\begin{enumerate}\item\label[A planning link.]{item:nav}Navigation.\end{enumerate}
\end{document}"""))
        graph = self.graph()
        inputs = dict(embedding_inputs(graph))
        self.assertIn("item:nested", inputs)
        self.assertNotIn("item:nav", inputs)
        self.assertIn("Three requirements under a common hypothesis", inputs["item:nested"])
        self.assertIn("The first requirement", inputs["item:nested"])
        self.assertTrue(any(label == "item:nested" for label, _ in lexical_rank(graph, "nested", set(graph.nodes))))
        class Backend:
            signature = {"fixture": "items"}
            def running(self):
                return nullcontext(self)
            def vector(self, text, query=False):
                return [1.0, float("nested" in text.lower()), .5]
        backend = Backend()
        index = VectorIndex(self.root, "fixture", 3)
        index.build(graph, backend)
        self.assertEqual(index.rank(graph, {"item:nested"}, query="nested", backend=backend)[0][0], "item:nested")
        self.assertEqual(index.build(graph, backend)["embedded"], 0)

    def test_same_item_alias_is_semantic_but_navigation_aliases_remain_forbidden(self):
        self.source.write_text(self.source.read_text().replace(
            r"\label[The first requirement.]{item:first}",
            r"\label[The first requirement.]{item:first}\label[Historical name.]{item:old}"))
        (self.root / "workflow/label-aliases.json").write_text(json.dumps(dict(schema_version=1,
            files={"notes/items.tex": {"item:old": "item:first"}})))
        graph = self.graph()
        self.assertEqual(graph.resolve_id("item:old"), "item:first")
        self.assertEqual(graph.describe("item:old")["parent"], "lem:parent")

    def test_unlabelled_lists_and_nested_statements_restore_the_right_parent(self):
        self.source.write_text(self.source.read_text().replace(
            r"\label[The first requirement.]{item:first}", "").replace(
            "The first requirement resumes here.", r"""
\begin{lemma}\label[An inner statement.]{lem:inner}
\begin{enumerate}\item\label[An inner condition.]{item:inner}Inner condition.\end{enumerate}
\end{lemma}
The first requirement resumes here.""").replace(r"\mention{item:first};", ""))
        graph = self.graph()
        self.assertEqual(graph.nodes["item:nested"]["parent"], "lem:parent")
        self.assertEqual(graph.nodes["item:inner"]["parent"], "lem:inner")
        self.assertEqual(graph.nodes["item:named"]["parent"], "lem:parent")
        # The outer list is roman and the nested one alphabetic, so no number repeats
        # and the nested list needs no name of its own.
        self.assertEqual(graph.nodes["item:nested"]["list_count"], 1)
        self.source.write_text(self.source.read_text().replace(r"label=(\alph*)", r"label=(\roman*)"))
        self.assertEqual(self.graph().nodes["item:nested"]["list_count"], 2)
        cold = load_graph(Graph, self.root)
        warm = load_graph(Graph, self.root)
        self.assertEqual(cold.item_inventory, warm.item_inventory)
        self.assertEqual(cold.nodes["item:nested"], warm.nodes["item:nested"])

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX tools unavailable")
    def test_sibling_lists_proof_items_and_empty_tags_have_unambiguous_references(self):
        self.source.write_text(self.source.read_text().replace(
            r"\usepackage{amsmath,amsthm,enumitem,hyperref}",
            r"\usepackage{amsmath,amsthm,hyperref}\usepackage[inline]{enumitem}").replace(r"\end{lemma}", r"""
\begin{enumerate*}[label=(\roman*)]
\item\label[A condition in a second list.]{item:second-list}Other list.
\item[]\label[A deliberately unprinted marker.]{item:empty-tag}No printed marker.
\end{enumerate*}
\end{lemma}""", 1).replace("Proof in the common setup.", r"""
\begin{enumerate}[label=(\roman*)]
\item\label[A step under the original hypotheses.]{item:proof-step}Proof step.
\end{enumerate}""").replace("References:", r"References: \mention{item:second-list}; \mention{item:empty-tag}; \mention{item:proof-step};"))
        graph, text, aux = self.compile_fixture()
        self.assertIn("Lemma 1 list 1, item (i)", text)
        self.assertIn("Lemma 1 list 2, item (i)", text)
        self.assertIn("Lemma 1 item 5", text)
        self.assertIn("Proof of Lemma 1 (i)", text)
        self.assertEqual(graph.nodes["item:proof-step"]["parent"], "prf:parent")
        self.assertIn("def:input", graph.edges["item:proof-step"])
        blocks = graph.blocks("item:proof-step")
        self.assertIn("lem:parent", [block["id"] for block in blocks])
        self.assertEqual(len([block for block in blocks if block["id"] == "prf:parent"]), 1)
        before = graph.fingerprint("item:proof-step")
        self.source.write_text(self.source.read_text().replace("common hypothesis", "altered hypothesis"))
        self.assertNotEqual(before, self.graph().fingerprint("item:proof-step"))

    def compile_fixture(self):
        graph = self.graph()
        registry, plan = plan_contexts(graph)
        for record in plan["files"]:
            path = self.root / record["file"]
            text = path.read_text()
            for edit in reversed(record["insertions"]):
                text = text[:edit["offset"]] + edit["text"] + text[edit["offset"]:]
            path.write_text(text)
        (self.root / "workflow/document-contexts.json").write_text(json.dumps(registry))
        graph = self.graph()
        runtime = generate_runtime(graph, registry)
        (self.root / "semantex-runtime.tex").write_text(runtime)
        env = dict(os.environ, TEXINPUTS=f"{ROOT / 'preamble'}:{self.root}:")
        for _ in range(2):
            result = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", str(self.source)],
                                    cwd=self.root, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout[-6000:])
        extracted = subprocess.check_output(["pdftotext", str(self.root / "items.pdf"), "-"], text=True)
        return graph, extracted, (self.root / "items.aux").read_text()

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX tools unavailable")
    def test_named_and_nested_references_compile_with_own_destinations(self):
        self.source.write_text(self.source.read_text().replace(r"\end{lemma}", r"""
\begin{itemize}
\item\label[A bullet requirement.]{item:bullet-first}One bullet.
\item\label[Another bullet requirement.]{item:bullet-second}Another bullet.
\end{itemize}
\begin{clause}[(C)]\label[A named block.]{clause:named}Named block.\end{clause}
\end{lemma}""", 1).replace("References:", r"References: \mention{item:bullet-first}; \mention{item:bullet-second}; \mention{clause:named}; Short range: \mention{lem:parent}~\mention[short]{item:first}--\mention[short]{item:named}. Ordinary short: \mention[short]{lem:parent}. Nested short: \mention[short]{item:nested}."))
        graph, extracted, aux = self.compile_fixture()
        self.assertIn("Lemma 1 (i)", extracted)
        self.assertIn("Lemma 1 (i) (a)", extracted)
        self.assertIn("Lemma 1 (P)", extracted)
        self.assertIn("Lemma 1 item 4", extracted)
        self.assertIn("Lemma 1 item 5", extracted)
        self.assertIn("Lemma 1 (C)", extracted)
        self.assertIn("Short range: Lemma 1 (i)", " ".join(extracted.split()))
        self.assertIn("Ordinary short: Lemma 1", extracted)
        self.assertIn("Nested short: (i) (a)", " ".join(extracted.split()))
        aux = (self.root / "items.aux").read_text()
        self.assertIn("{(i)}", aux)
        self.assertIn("{(a)}", aux)
        self.assertIn("{(P)}", aux)
        destinations = []
        for label in ("item:first", "item:nested", "item:named", "item:bullet-first", "clause:named"):
            line = next(line for line in aux.splitlines() if line.startswith(r"\newlabel{semantex@" + runtime_key(label)))
            destinations.append(re.search(r"\{(section\*\.[^{}]+)\}", line)[1])
        self.assertEqual(len(set(destinations)), len(destinations))
        self.assertNotIn("multiply defined", (self.root / "items.log").read_text())

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX tools unavailable")
    def test_external_items_use_checked_book_numbers_and_own_pdf_destinations(self):
        graph, _, aux = self.compile_fixture()
        (self.root / "draft").mkdir()
        pdf = self.root / "draft/main.pdf"
        shutil.copyfile(self.root / "items.pdf", pdf)
        record_main_presentation(self.root, self.root / "items.aux", pdf)
        labels, signature = main_presentation(self.root)
        self.assertTrue(signature)
        registry = json.loads((self.root / "workflow/document-contexts.json").read_text())
        runtime = generate_runtime(graph, registry)
        self.assertIn("{Lemma 1 (i) (a)}", runtime)
        self.assertIn(f"\\SemanTeXDeclareExternalShortKey{{{runtime_key('item:nested')}}}{{(i) (a)}}", runtime)
        (self.root / "semantex-runtime.tex").write_text(runtime)
        (self.root / "reader.tex").write_text(r"""\documentclass{article}
\usepackage{amsmath,amsthm,hyperref,semantex}
\pdfcompresslevel=0\pdfobjcompresslevel=0
\begin{document}
Full: \mention{item:nested}. Short: \mention[short]{item:nested}.
Parent: \mention{lem:parent}. Ordinary short: \mention[short]{lem:parent}.
\end{document}""")
        env = dict(os.environ, TEXINPUTS=f"{ROOT / 'preamble'}:{self.root}:")
        result = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "reader.tex"],
                                cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-4000:])
        extracted = subprocess.check_output(["pdftotext", str(self.root / "reader.pdf"), "-"], text=True)
        self.assertIn("Full: Lemma 1 (i) (a). Short: (i) (a).", " ".join(extracted.split()))
        self.assertIn("Parent: Lemma 1. Ordinary short: Lemma 1.", " ".join(extracted.split()))
        raw = (self.root / "reader.pdf").read_bytes()
        self.assertIn(b"/S/GoToR", raw.replace(b" ", b""))
        self.assertIn(labels[runtime_key("item:nested")][1].encode(), raw)
        self.assertNotIn("Unresolved reference", (self.root / "reader.log").read_text())
        # Main generation has no dependence on the presentation snapshot;
        # standalones invalidate when the matching published PDF changes.
        graph.cache_signature = "fixture-signature"
        main_runtime = self.root / "main-runtime.tex"
        external_runtime = self.root / "external-runtime.tex"
        registry_bytes = json.dumps(registry).encode()
        write_runtime(graph, registry_bytes, main_runtime, include_book=False)
        write_runtime(graph, registry_bytes, external_runtime)
        before_main, before_external = main_runtime.read_bytes(), external_runtime.read_bytes()
        pdf.write_bytes(pdf.read_bytes() + b"\n%different publication")
        self.assertEqual(main_presentation(self.root), ({}, None))
        write_runtime(graph, registry_bytes, main_runtime, include_book=False)
        write_runtime(graph, registry_bytes, external_runtime)
        self.assertEqual(main_runtime.read_bytes(), before_main)
        self.assertNotEqual(external_runtime.read_bytes(), before_external)
        self.assertNotIn("{Mathematical unit: " + r"\SemanTeXLiteralID{item:nested}", external_runtime.read_text())

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX tools unavailable")
    def test_explicit_dotted_child_marker_does_not_repeat_parent(self):
        self.source.write_text(self.source.read_text().replace(r"label=(\roman*)", r"label=(\alph*)")
            .replace("\\begin{enumerate}[label=(\\alph*)]\n\\item\\label[A nested", "\\begin{enumerate}[label=\\textup{(a.\\arabic*)}]\n\\item\\label[A nested")
            .replace("References:", r"Short: \mention[short]{item:nested}. References:"))
        graph, extracted, _ = self.compile_fixture()
        self.assertEqual(graph.nodes["item:nested"]["parent"], "item:first")
        self.assertEqual(item_display_parents(graph), {"item:nested": "lem:parent"})
        self.assertIn("Lemma 1 (a.1)", " ".join(extracted.split()))
        self.assertIn("Short: (a.1).", " ".join(extracted.split()))
        self.assertNotIn("(a) (a.1)", " ".join(extracted.split()))
        self.assertIn("Lemma 1 (P)", " ".join(extracted.split()))


if __name__ == "__main__":
    unittest.main()
