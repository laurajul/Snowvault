#!/usr/bin/env python3
"""
Scaffold a new literature-review project.

Standalone project directory:

    snowvault init ~/snowvault/my-topic [--vault NAME]

Embedded in an existing repo (machinery hidden in <repo>/.snowvault/, only the
vault visible):

    snowvault init --embed [REPO] [--vault paper/vault] [--bib-dir DIR]

REPO defaults to the current directory. --vault / --bib-dir are relative to
the project dir (standalone) or the repo root (--embed); absolute paths work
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", nargs="?", default=None,
                    help="project dir (standalone, required) or repo root (--embed, default: cwd)")
    ap.add_argument("--embed", action="store_true",
                    help=f"put the project in DIR/{EMBED_DIR}/ (for an existing code/paper repo)")
    ap.add_argument("--vault", default=None,
                    help="vault location (default: the project folder's name, or paper/vault with --embed)")
    ap.add_argument("--bib-dir", default=None,
                    help="seed .bib directory (default: bibfiles/ inside the project)")
    ap.add_argument("--vault-name", default=None, help=argparse.SUPPRESS)  # old spelling of --vault
    ap.add_argument("--copy-templates", action="store_true",
                    help="copy the default note templates into the project's templates/ for editing")
    args = ap.parse_args()

    if args.embed:
        base = Path(args.dir or ".").expanduser().resolve()   # paths given relative to the repo
        root = base / EMBED_DIR
        vault = args.vault or args.vault_name or "paper/vault"
    else:
        if not args.dir:
            ap.error("DIR is required (or use --embed inside a repo)")
        base = root = Path(args.dir).expanduser().resolve()
        # default: the project folder's name, so vaults are distinguishable in Obsidian
        vault = args.vault or args.vault_name or root.name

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
    gi = root / ".gitignore"
    if not gi.exists():
        gi.write_text("misc/api-key.txt\n__pycache__/\n", encoding="utf-8")

    print(f"Created project at {root}\n  vault: {resolve(vault)}\n  seeds: {bib_dir}\n"
          f"Next: add .bib seeds, then from anywhere inside {base}:\n"
          f"  snowvault snowball --dry-run")


if __name__ == "__main__":
    main()
