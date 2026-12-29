"""Checkout discovery and the installed SemanTeX command-line entry point.

Keep the caller's working directory: user-supplied input/output paths belong to
the shell that invoked the command, whereas corpus paths belong to the project.
"""
from contextlib import contextmanager
from pathlib import Path
import os
import sqlite3
import subprocess
import sys


CHECKOUT = Path(__file__).resolve().parents[1]


def project_at(path):
    """Recognize the project layout, including ordinary Git worktrees."""
    return ((path / "scripts/manuscript_graph.py").is_file()
            and (path / "workflow/document-contexts.json").is_file())


def discover_root(cwd, fallback=CHECKOUT):
    directory = Path(cwd).resolve()
    for candidate in (directory, *directory.parents):
        if project_at(candidate):
            return candidate
    return Path(fallback).resolve()


def extract_root(argv):
    """Remove a leading global --root while leaving command arguments intact."""
    args = list(argv)
    root = None
    index = 0
    while index < len(args):
        argument = args[index]
        if argument == "--root":
            if index + 1 == len(args) or args[index + 1].startswith("-"):
                raise ValueError("--root requires a project directory")
            root = Path(args[index + 1]).expanduser().resolve()
            del args[index:index + 2]
        elif argument.startswith("--root="):
            value = argument.partition("=")[2]
            if not value:
                raise ValueError("--root requires a project directory")
            root = Path(value).expanduser().resolve()
            del args[index]
        elif argument == "--overlays":
            index += 2
        elif argument.startswith("-"):
            index += 1
        else:
            break
    return root, args


def dispatch(argv, *, cwd=None, fallback=CHECKOUT):
    explicit, args = extract_root(argv)
    root = explicit or discover_root(cwd or Path.cwd(), fallback)
    if not root.is_dir():
        raise ValueError(f"project directory does not exist: {root}")
    if args == ["root"]:
        print(root)
        return 0

    # Use the selected checkout's implementation, even when the installed
    # command points at another worktree. Explicit fixture roots may contain
    # corpus data only, in which case the installed implementation is used.
    implementation = root / "scripts" if (root / "scripts/manuscript_graph.py").is_file() else Path(fallback) / "scripts"
    sys.path.insert(0, str(implementation))
    from semantex_service import query
    from manuscript_graph import argument_parser, main as graph_main

    parser = argument_parser()
    parser.prog = "semantex"
    parser.epilog = ("Run from any directory inside the project. 'semantex root' "
                     "prints the selected checkout. Outside a project, the "
                     "installed checkout is used. File arguments are relative "
                     "to the current directory; --root does not change it.")
    for action in parser._actions:
        if action.dest == "root":
            action.help = "select a project explicitly (default: nearest enclosing checkout)"
    if not args:
        parser.print_help()
        return 0

    # The worker's parser defaults to the implementation's own checkout.
    # Corpus-only explicit roots must therefore use the one-shot path.
    result = query(root, args) if root == implementation.parent.resolve() else None
    if result is None:
        with resource_slots(root, args):
            result = graph_main(["--root", str(root), *args])
    return result


# Machine-wide limits for one-shot runs, since several AI sessions may share one
# machine: each run loads the whole graph (0.3-0.5 GB when the cache is stale),
# and each semantic search starts its own llama-server with a 640 MB model.
GRAPH_SLOTS = int(os.environ.get("SEMANTEX_GRAPH_SLOTS", "2"))
EMBEDDING_SLOTS = int(os.environ.get("SEMANTEX_EMBEDDING_SLOTS", "1"))


def uses_embeddings(args):
    if not args or args[0] not in {"search", "neighbors", "rag"}:
        return False
    if args[0] == "search":
        modes = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "--mode"]
        modes += [a.split("=", 1)[1] for a in args if a.startswith("--mode=")]
        return not modes or modes[-1] != "lexical"
    return True


@contextmanager
def resource_slots(root, args):
    import fcntl
    import time

    directory = root / "build/semantex/slots"
    directory.mkdir(parents=True, exist_ok=True)
    held = []

    def acquire(prefix, count):
        waited = False
        while True:
            for index in range(max(1, count)):
                handle = (directory / f"{prefix}-{index}.lock").open("a")
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(handle)
                    return
                except BlockingIOError:
                    handle.close()
            if not waited:
                print(f"semantex: waiting for a free {prefix} slot (other sessions are running semantex)",
                      file=sys.stderr)
                waited = True
            time.sleep(0.5)

    try:
        if uses_embeddings(args):
            acquire("embedding", EMBEDDING_SLOTS)
        acquire("graph", GRAPH_SLOTS)
        yield
    finally:
        for handle in held:
            handle.close()


def main(argv=None):
    try:
        return dispatch(sys.argv[1:] if argv is None else argv)
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
