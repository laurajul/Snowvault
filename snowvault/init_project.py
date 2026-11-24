#!/usr/bin/env python3
"""
Scaffold a new literature-review project.

In an existing repo (the usual case; machinery hidden in <repo>/.snowvault/,
only the vault visible):

    snowvault init [NAME]          vault at paper/NAME/ (default NAME: the repo's folder name)
        --repo DIR                 repo root (default: current directory)
        --vault PATH               put the vault somewhere else (relative to the repo)
        --bib-dir DIR              local seed .bib dir (default: .snowvault/bibfiles/)

The vault folder's name is the vault's name in Obsidian, so give every project
its own (e.g. `snowvault init "Drawing ImageNet"`).

Standalone project directory (no repo):

    snowvault init --standalone ~/snowvault/my-topic [NAME]

Paths are relative to the repo root (or the standalone dir); absolute paths work
too. Creates snowvault.toml, bibfiles/ (unless --bib-dir points elsewhere),
state/, misc/ (with a .gitignore that keeps the API key out of git) and the
vault folder; --copy-templates adds editable note templates. Afterwards every
`snowvault` command run anywhere inside the repo finds the project.
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import CONFIG_NAME, EMBED_DIR, TOOL_ROOT  # noqa: E402

TEMPLATE = TOOL_ROOT / "snowvault.example.toml"

BIB_STUB = """% Seed entries. Add '% tier: 1|2|3' above an entry to control snowball depth
% (1 = deepest, 3 = save the paper only). Untagged entries use default_tier.
"""


def set_path(cfg, key, value):
    """Replace the value of `key = "..."` in the [paths] block, keeping the comment."""
    return re.sub(rf'^({re.escape(key)}\s*=\s*)"[^"]*"', lambda m: f'{m.group(1)}"{value}"',
                  cfg, count=1, flags=re.M)


def resolve_dir(base, p):
    p = Path(p).expanduser()
    return p if p.is_absolute() else (base / p).resolve()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", nargs="?", default=None,
                    help="vault name = its folder name = its name in Obsidian (default: the repo/project folder's name)")
    ap.add_argument("--repo", default=None, help=f"repo root to embed into (default: cwd); project goes in {EMBED_DIR}/")
    ap.add_argument("--standalone", metavar="DIR", default=None,
                    help="create a standalone project directory instead of embedding into a repo")
    ap.add_argument("--embed", action="store_true", help=argparse.SUPPRESS)   # old flag; embedding is the default now
    ap.add_argument("--vault", default=None,
                    help="vault path, overriding NAME (default: paper/NAME in a repo, NAME standalone)")
    ap.add_argument("--bib-dir", default=None,
                    help="seed .bib directory (default: bibfiles/ inside the project)")
    ap.add_argument("--vault-name", default=None, help=argparse.SUPPRESS)  # old spelling of --vault
    ap.add_argument("--copy-templates", action="store_true",
                    help="copy the default note templates into the project's templates/ for editing")
    args = ap.parse_args()

    if args.name and ("/" in args.name or args.name in (".", "..")):
        ap.error(f"NAME is a folder name, not a path ({args.name!r}); use --vault PATH, "
                 f"--repo DIR or --standalone DIR")
    if args.standalone:
        base = root = Path(args.standalone).expanduser().resolve()
        vault = args.vault or args.vault_name or args.name or root.name
    else:
        base = Path(args.repo or ".").expanduser().resolve()   # paths given relative to the repo
        root = base / EMBED_DIR
        vault = args.vault or args.vault_name or f"paper/{args.name or base.name}"
    if Path(vault).name.lower() == "vault":
        print("Note: a vault folder called 'vault' shows up as 'vault' in Obsidian; "
              "a unique NAME is easier to tell apart.", file=sys.stderr)
    if resolve_dir(base, vault).exists() and any(resolve_dir(base, vault).iterdir()):
        print(f"Note: {resolve_dir(base, vault)} already exists; using it as the vault.", file=sys.stderr)

    if (root / CONFIG_NAME).exists():
        sys.exit(f"{root / CONFIG_NAME} already exists; not overwriting.")

    def resolve(p):          # absolute target on disk
        p = Path(p).expanduser()
        return p if p.is_absolute() else (base / p).resolve()

    def for_config(p):       # how the target is written into the toml (relative to root)
        p = Path(p).expanduser()
        return str(p) if p.is_absolute() else os.path.relpath(base / p, root)

    for d in ("state", "misc"):
        (root / d).mkdir(parents=True, exist_ok=True)
    resolve(vault).mkdir(parents=True, exist_ok=True)

    cfg = set_path(TEMPLATE.read_text(encoding="utf-8"), "vault", for_config(vault))
    if args.bib_dir:
        resolve(args.bib_dir).mkdir(parents=True, exist_ok=True)
        cfg = set_path(cfg, "bib_dir", for_config(args.bib_dir))
        bib_dir = resolve(args.bib_dir)
    else:
        bib_dir = root / "bibfiles"
        bib_dir.mkdir(exist_ok=True)
    if not any(bib_dir.glob("*.bib")):
        (bib_dir / "seeds.bib").write_text(BIB_STUB, encoding="utf-8")
    (root / CONFIG_NAME).write_text(cfg, encoding="utf-8")
    if args.copy_templates:
        shutil.copytree(TOOL_ROOT / "templates", root / "templates", dirs_exist_ok=True)
    from obsidian import apply_template          # shared theme/settings, if you saved one
    has_look = apply_template(resolve(vault), quiet=True)
    gi = root / ".gitignore"
    if not gi.exists():
        gi.write_text("misc/api-key.txt\n__pycache__/\n", encoding="utf-8")

    from obsidian import color_name
    look = (f"shared Obsidian look, accent {color_name(has_look)}" if has_look
            else "tip: `snowvault obsidian save VAULT` makes every new vault look like VAULT")
    print(f"Created project at {root}\n  vault: {resolve(vault)}   (Obsidian: 'Open folder as vault'; {look})\n"
          f"  seeds: {bib_dir}\n"
          f"Next, from anywhere inside {base}:\n"
          f"  snowvault topics          pick library topics: snowvault add 1 3\n"
          f"  snowvault snowball --dry-run")


if __name__ == "__main__":
    main()
