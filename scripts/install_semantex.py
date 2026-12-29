#!/usr/bin/env python3
"""Install the checkout-aware semantex and unroll commands."""
import argparse
import os
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def install(bin_dir, *, replace=False, source=ROOT / "scripts/semantex"):
    directory = Path(bin_dir).expanduser().resolve()
    source = Path(source).resolve()
    pending = {}
    for name, launcher in (("semantex", source), ("unroll", source.with_name("unroll"))):
        target = directory / name
        if not launcher.is_file() or not os.access(launcher, os.X_OK):
            raise ValueError(f"not an executable launcher: {launcher}")
        if target.is_symlink() and target.resolve() == launcher:
            continue
        if target.exists() or target.is_symlink():
            if not replace:
                raise ValueError(f"{target} already exists; inspect it and use --replace to replace it")
            if target.is_dir():
                raise ValueError(f"refusing to replace directory: {target}")
        pending[target] = launcher
    if pending:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".semantex-install-", dir=directory) as scratch:
            for target, launcher in pending.items():
                link = Path(scratch) / target.name
                link.symlink_to(launcher)
                os.replace(link, target)
    return directory / "semantex"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=Path.home() / ".local/bin",
                        help="directory for the executable (default: ~/.local/bin)")
    parser.add_argument("--replace", action="store_true", help="replace an existing executable or symlink")
    args = parser.parse_args()
    try:
        target = install(args.bin_dir, replace=args.replace)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")
    for command in (target, target.with_name("unroll")):
        print(f"Installed {command} -> {command.resolve()}")
    directories = {Path(item).expanduser().resolve() for item in os.environ.get("PATH", "").split(os.pathsep) if item}
    if target.parent not in directories:
        print(f"Add {target.parent} to your shell's PATH to use semantex and unroll by name.")
    else:
        print("Run 'semantex root' from inside the project to verify checkout discovery.")


if __name__ == "__main__":
    main()
