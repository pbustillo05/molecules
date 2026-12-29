"""The installed command selects its checkout without changing shell paths."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from install_semantex import install
from semantex_cli import discover_root, extract_root


class SemantexCliTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()

    def project(self, name, text):
        root = self.root / name
        (root / "notes/deep").mkdir(parents=True)
        (root / "workflow").mkdir()
        (root / "workflow/document-contexts.json").write_text(
            json.dumps({"schema_version": 1, "contexts": {"ctx:cli-fixture": {
                "file": "notes/unit.tex", "labels": {"def:fixture": "def:fixture"},
                "references": {}}}}))
        # Copy the tools, so __file__ belongs to this checkout just as it does
        # in a real worktree. Corpus and caches stay confined to the fixture.
        (root / "scripts").mkdir()
        for source in (ROOT / "scripts").iterdir():
            if source.suffix == ".py" or source.name in {"semantex", "unroll"}:
                shutil.copy2(source, root / "scripts" / source.name)
        (root / "notes/unit.tex").write_text(
            r"\SemanTeXContext{ctx:cli-fixture}" + "\n" +
            r"\begin{definition}\label[A CLI fixture.]{def:fixture}" + text + r"\end{definition}")
        return root

    def run_cli(self, executable, cwd, *args):
        environment = dict(os.environ, SEMANTEX_ONESHOT="1", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([str(executable), *args], cwd=cwd, env=environment,
                              text=True, capture_output=True, timeout=40)

    def test_installed_launcher_selects_nearest_checkout_and_preserves_output_path(self):
        first = self.project("first", "First checkout.")
        second = self.project("second", "Second checkout.")
        command = install(self.root / "bin", source=first / "scripts/semantex")
        nested = second / "notes/deep"
        result = self.run_cli(command, nested, "root")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(second))
        result = self.run_cli(command, nested, "get", "def:fixture", "--latex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Second checkout.", result.stdout)
        self.assertNotIn("First checkout.", result.stdout)
        result = self.run_cli(command, nested, "export", "--output", "local.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((nested / "local.json").is_file())
        self.assertFalse((second / "local.json").exists())
        # Explicit selection changes the corpus, not the caller's directory.
        result = self.run_cli(command, nested, "--root", str(first), "export", "--output", "explicit.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((nested / "explicit.json").is_file())
        self.assertFalse((first / "explicit.json").exists())
        result = self.run_cli(command, nested, "--root", str(first), "get", "def:fixture", "--latex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("First checkout.", result.stdout)

    def test_relative_input_path_and_repository_script_remain_usable(self):
        project = self.project("project", "Fixture.")
        nested = project / "notes/deep"
        plan = nested / "rename.json"
        plan.write_text(json.dumps({"def:fixture": "def:renamed"}))
        result = self.run_cli(project / "scripts/semantex", nested,
                              "rename", "--map", "rename.json", "--dry-run", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("def:renamed", result.stdout)
        result = self.run_cli(project / "scripts/semantex", self.root, "root")
        self.assertEqual(result.stdout.strip(), str(project))

    def test_installer_is_idempotent_and_protects_existing_commands(self):
        directory = self.root / "bin"
        target = install(directory)
        self.assertEqual(target.resolve(), ROOT / "scripts/semantex")
        unroll = directory / "unroll"
        self.assertEqual(unroll.resolve(), ROOT / "scripts/unroll")
        self.assertEqual(install(directory), target)
        target.unlink()
        target.write_text("existing command")
        with self.assertRaisesRegex(ValueError, "already exists"):
            install(directory)
        self.assertEqual(target.read_text(), "existing command")
        install(directory, replace=True)
        self.assertTrue(target.is_symlink())
        unroll.unlink()
        unroll.write_text("existing unroll")
        with self.assertRaisesRegex(ValueError, "unroll already exists"):
            install(directory)
        self.assertEqual(unroll.read_text(), "existing unroll")

    def test_installed_unroll_uses_the_nearest_checkout(self):
        first = self.project("first", "First checkout.")
        second = self.project("second", "Second checkout.")
        (second / "scripts/export_draft.py").write_text(
            "from pathlib import Path\nprint(Path(__file__).resolve().parents[1])\n")
        command = install(self.root / "bin", source=first / "scripts/semantex").with_name("unroll")
        result = self.run_cli(command, second / "notes/deep")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(second))

    def test_root_discovery_global_options_and_error_messages(self):
        project = self.project("outer", "Outer.")
        nested_project = self.project("outer/notes/inner", "Inner.")
        self.assertEqual(discover_root(nested_project / "notes/deep"), nested_project)
        selected, args = extract_root(["--rebuild", "--root", str(project), "get", "def:fixture"])
        self.assertEqual(selected, project)
        self.assertEqual(args, ["--rebuild", "get", "def:fixture"])
        self.assertEqual(extract_root(["search", "--root"]), (None, ["search", "--root"]))
        result = self.run_cli(project / "scripts/semantex", project, "--root")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--root requires a project directory", result.stderr)
        result = self.run_cli(project / "scripts/semantex", project, "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("semantex root", result.stdout)
        self.assertIn("--root ROOT", result.stdout)


if __name__ == "__main__":
    unittest.main()
