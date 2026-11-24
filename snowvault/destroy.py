#!/usr/bin/env python3
"""
Delete a project's snowvault setup so you can start over.

    snowvault destroy                 delete the vault and .snowvault/ (config, state, local seeds)
    snowvault destroy --keep-config   delete the vault and state only; keep the config and topics,
                                      so `snowvault snowball` rebuilds everything from scratch

Shows exactly what will be deleted, then asks you to type the vault's name.
It only runs in an interactive terminal (never from scripts or agents), and only
deletes inside the project: a vault configured outside the repo/project folder
(e.g. an existing Obsidian vault you pointed it at) is never touched. The topic
library is never touched either.

For a standalone project (snowvault.toml not in .snowvault/), only snowvault.toml,
state/ and the vault are deleted; bibfiles/, misc/ and templates/ stay.
"""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import EMBED_DIR, load_config  # noqa: E402

GENERATED_DIRS = ("papers", "institutions", "topics", "resources", ".obsidian")


def inside(path, base):
    """path is strictly inside base (not base itself, not an ancestor of it)."""
    path, base = path.resolve(), base.resolve()
    return path != base and base in path.parents


def count_files(d):
    return sum(1 for p in d.rglob("*") if p.is_file()) if d.is_dir() else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=None, help=argparse.SUPPRESS)   # handled by load_config
    ap.add_argument("--keep-config", action="store_true",
                    help="keep the config (topics, settings): delete only the vault and state/")
    args = ap.parse_args()

    cfg = load_config()
    if cfg.config_path is None:
        sys.exit(f"No snowvault project found at or above {Path.cwd()}. Nothing to delete.\n"
                 "(If you deleted .snowvault/ by hand, remove the vault folder yourself, or just run "
                 "`snowvault init NAME` again.)")
    embedded = cfg.project_dir.name == EMBED_DIR
    base = cfg.project_dir.parent if embedded else cfg.project_dir
    vault = cfg.vault_dir.resolve()

    targets, kept = [], []
    # the vault: only if it lives inside the project and isn't (or doesn't contain) a repo
    if not vault.exists():
        kept.append(f"vault {vault} (does not exist)")
    elif not inside(vault, base) or (vault / ".git").exists() or (vault / EMBED_DIR).exists():
        kept.append(f"vault {vault} (outside the project or contains a repo: never deleted here)")
    else:
        targets.append(("vault", vault))
    if args.keep_config:
        if cfg.state_dir.exists() and inside(cfg.state_dir, base):
            targets.append(("state", cfg.state_dir.resolve()))
        kept.append(f"config {cfg.config_path}")
    elif embedded:
        targets.append(("project", cfg.project_dir.resolve()))
    else:
        targets.append(("config", cfg.config_path.resolve()))
        if cfg.state_dir.exists() and inside(cfg.state_dir, base):
            targets.append(("state", cfg.state_dir.resolve()))
        kept.append(f"bibfiles/, misc/, templates/ in {base} (standalone project: your files)")

    if not targets:
        sys.exit("Nothing to delete.")

    print(f"Project: {base}\n\nThis will permanently delete:")
    for kind, p in targets:
        if kind == "vault":
            n_notes = sum(1 for _ in p.rglob("*.md"))
            own = sorted(str(x.relative_to(p)) for x in p.iterdir()
                         if x.name not in GENERATED_DIRS and not x.name.startswith("."))
            print(f"  vault    {p}   ({n_notes} notes)")
            if own:
                print("           including files snowvault did not generate (your own writing?):")
                for o in own[:15]:
                    print(f"             - {o}")
                if len(own) > 15:
                    print(f"             ... and {len(own) - 15} more")
            print("           paper notes may contain your hand-written notes, too.")
        elif kind == "project":
            seeds = sorted(cfg.bib_dir.glob("*.bib")) if inside(cfg.bib_dir, p) else []
            print(f"  project  {p}   (config, state, {count_files(p)} files)")
            if seeds:
                print(f"           including local seed files: {', '.join(s.name for s in seeds)}")
        else:
            print(f"  {kind:<8} {p}")
    for k in kept:
        print(f"  (kept)   {k}")
    print("\nLibrary topics are not affected. Files tracked in git can be restored with git.")

    # confirm with the vault's name; if the vault isn't being deleted, with the project folder's name
    name = vault.name if any(kind == "vault" for kind, _ in targets) else base.name
    if not sys.stdin.isatty():
        sys.exit("\nRefusing: `snowvault destroy` must be confirmed interactively in a terminal.")
    try:
        what = "vault" if name == vault.name else "project folder"
        typed = input(f"\nType the {what} name '{name}' to delete, anything else to cancel: ")
    except (EOFError, KeyboardInterrupt):
        print()
        typed = None
    if typed != name:
        sys.exit("Cancelled. Nothing was deleted.")

    for kind, p in targets:
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        print(f"  deleted {p}")
    if args.keep_config:
        print("\nDone. Config kept: run `snowvault snowball --dry-run` to rebuild.")
    else:
        print(f"\nDone. Start over with `snowvault init NAME` in {base}.")


if __name__ == "__main__":
    main()
