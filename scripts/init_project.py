#!/usr/bin/env python3
"""
Scaffold a new literature-review project directory.

    python3 scripts/init_project.py ~/snowvault/my-topic [--vault-name vault]

Creates <dir>/snowvault.toml, bibfiles/, state/, misc/ (with a .gitignore
that keeps the API key out of git) and an empty vault folder (add --copy-templates to also get
editable note templates). Then:

    python3 scripts/snowball_to_vault.py --project <dir> --dry-run

To use an existing Obsidian vault, set `vault = "/path/to/vault"` in the
generated snowvault.toml.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "snowvault.example.toml"

BIB_STUB = """% Seed entries. Add '% tier: 1|2|3' above an entry to control snowball depth
% (1 = deepest, 3 = save the paper only). Untagged entries use default_tier.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--vault-name", default="vault")
    ap.add_argument("--copy-templates", action="store_true",
                    help="copy the default note templates into <dir>/templates/ for editing")
    args = ap.parse_args()

    root = Path(args.dir).expanduser().resolve()
    if (root / "snowvault.toml").exists():
        sys.exit(f"{root}/snowvault.toml already exists; not overwriting.")
    for d in ("bibfiles", "state", "misc", args.vault_name):
        (root / d).mkdir(parents=True, exist_ok=True)
    cfg = TEMPLATE.read_text(encoding="utf-8").replace('vault         = "vault" ', f'vault         = "{args.vault_name}" ')
    (root / "snowvault.toml").write_text(cfg, encoding="utf-8")
    if args.copy_templates:
        import shutil
        shutil.copytree(HERE.parent / "templates", root / "templates", dirs_exist_ok=True)
    (root / "bibfiles" / "seeds.bib").write_text(BIB_STUB, encoding="utf-8")
    (root / ".gitignore").write_text("misc/api-key.txt\n__pycache__/\n", encoding="utf-8")
    print(f"Created project at {root}\nNext: add .bib seeds to {root}/bibfiles/, then\n"
          f"  python3 {HERE / 'snowball_to_vault.py'} --project {root} --dry-run")


if __name__ == "__main__":
    main()
