#!/usr/bin/env python3
"""
Interactive setup wizard: creates a new literature-review project.

    snowvault setup          (or, without installing:  python3 snowvault/setup.py)

Asks where the project lives, which Obsidian vault to write into, where your
.bib seeds come from (e.g. a Zotero auto-export folder), your OpenAlex API key,
and a few defaults, then writes snowvault.toml and the folder structure.
Press Enter to accept the [default] shown for each question. Nothing existing is
overwritten.
"""
import getpass
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import TOOL_ROOT, USER_KEY_FILE  # noqa: E402
from init_project import BIB_STUB  # noqa: E402

DASHBOARD = '''# Literature dashboard

Needs the Dataview plugin. Folder names assume the default layout.

## To review
```dataview
TABLE WITHOUT ID file.link AS Paper, year, hop, cited_by_count AS cited
FROM "papers"
WHERE status = "unreviewed"
SORT year DESC
LIMIT 50
```

## Papers by status
```dataview
TABLE length(rows) AS n
FROM "papers"
GROUP BY status
```

## Papers by year
```dataview
TABLE length(rows) AS n
FROM "papers"
GROUP BY year
SORT year DESC
```

## Seeds (hop 0)
```dataview
TABLE WITHOUT ID file.link AS Seed, year, origin
FROM "papers"
WHERE hop = 0
SORT year DESC
```

## Resources (web, artworks, audio, software, ...)
```dataview
TABLE WITHOUT ID file.link AS Resource, resource_type AS type, year, status
FROM "resources"
SORT resource_type ASC
```

## Unresolved .bib entries (no OpenAlex match)
```dataview
LIST
FROM "papers"
WHERE status = "unresolved-stub"
```
'''


def ask(question, default=""):
    suffix = f" [{default}]" if default != "" else ""
    try:
        answer = input(f"{question}{suffix}: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def ask_yn(question, default=True):
    d = "Y/n" if default else "y/N"
    while True:
        a = ask(f"{question} ({d})", "").lower()
        if not a:
            return default
        if a in ("y", "yes"):
            return True
        if a in ("n", "no"):
            return False


def ask_choice(question, options, default=1):
    print(question)
    for i, o in enumerate(options, 1):
        print(f"  {i}) {o}")
    while True:
        a = ask("Choose", str(default))
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a)


def toml_str(s):
    return json.dumps(str(s))


def rel_or_abs(path, root):
    try:
        return str(Path(path).relative_to(root))
    except ValueError:
        return str(path)


def main():
    print("snowvault setup -- press Enter to accept the [default].\n")

    print("The project folder holds your data (.bib files, notes, state, config) and is kept\n"
          "separate from this tool's own folder, so one tool copy can serve many projects.")
    # the repo checkout (or the installed package dir): projects must live outside it
    tool_root = TOOL_ROOT.parent if (TOOL_ROOT.parent / "pyproject.toml").exists() else TOOL_ROOT
    while True:
        root = Path(ask("Where should the new project folder be created", "~/snowvault/my-review")).expanduser().resolve()
        if root == tool_root or tool_root in root.parents:
            print(f"  That is inside the tool folder ({tool_root}). Please choose a location outside it.")
            continue
        break
    if (root / "snowvault.toml").exists():
        sys.exit(f"{root}/snowvault.toml already exists -- edit it directly, or pick another directory.")

    # --- vault
    v = ask_choice("\nWhere should notes go?", ["a new vault folder inside the project",
                                                 "an existing Obsidian vault"])
    if v == 1:
        vault = root / ask("Vault folder name (Obsidian lists vaults by this name)", root.name)
    else:
        vault = Path(ask("Path to your vault")).expanduser().resolve()
        if not vault.is_dir():
            sys.exit(f"{vault} is not a directory.")
        if not (vault / ".obsidian").exists():
            print("  (note: no .obsidian folder there -- it will still work, Obsidian just hasn't opened it yet)")
        print(f"  Notes will be created in {vault}/{{papers,institutions,topics,resources}}/")

    # --- bib source
    b = ask_choice("\nWhere are your seed .bib files?", ["in the project's bibfiles/ folder (I'll add them there)",
                                                          "in an existing folder (e.g. a Zotero Better BibTeX auto-export)"])
    if b == 1:
        bib_dir = root / "bibfiles"
    else:
        bib_dir = Path(ask("Path to the folder with .bib files")).expanduser().resolve()
        if not bib_dir.is_dir():
            sys.exit(f"{bib_dir} is not a directory.")
        print(f"  Found {len(list(bib_dir.glob('*.bib')))} .bib file(s).")

    # --- api key
    key_where = None
    key = None
    if os.environ.get("OPENALEX_API_KEY") or USER_KEY_FILE.exists():
        print("\nOpenAlex API key: already available (environment or ~/.config/snowvault) -- skipping.")
    else:
        print("\nOpenAlex needs a free API key: https://openalex.org/settings/api")
        key = getpass.getpass("Paste it (hidden, Enter to skip): ").strip() if sys.stdin.isatty() else ask("Paste it")
        if key:
            key_where = ask_choice("Store the key", [f"for all projects ({USER_KEY_FILE})",
                                                     "in this project only (misc/api-key.txt)"])

    # --- defaults
    tier = ask("\nDefault tier for .bib entries without '% tier: N' (1 = deepest snowball, 3 = save only)", "3")
    if tier not in ("1", "2", "3"):
        tier = "3"
    embed = ask_yn("Embed each paper's web page in its note?", True)
    copy_tpl = ask_yn("Copy the note templates into the project so you can edit them?", True)
    dash = ask_yn("Create a Dataview dashboard note in the vault?", True)
    git = ask_yn("Run 'git init' in the project?", True)
    installed = shutil.which("snowvault")   # e.g. via `uv tool install -e .`
    launcher = bool(installed) or ask_yn("Install a 'snowvault' command in ~/.local/bin so you can run it from anywhere?\n"
                                         "  (alternative: `uv tool install -e <tool repo>`)", True)

    # --- do it
    print("\nCreating project...")
    for d in (root, root / "state", root / "misc", vault, bib_dir):
        d.mkdir(parents=True, exist_ok=True)
    cfg = [
        "# Generated by setup.py. All settings: see snowvault.example.toml in the tool repo.",
        "[paths]",
        f"vault = {toml_str(rel_or_abs(vault, root))}",
        f"bib_dir = {toml_str(rel_or_abs(bib_dir, root))}",
        "",
        "[snowball]",
        f"default_tier = {tier}",
        "",
        "[notes]",
        f"embed_iframe = {'true' if embed else 'false'}",
        "",
    ]
    (root / "snowvault.toml").write_text("\n".join(cfg), encoding="utf-8")
    seeds = bib_dir / "seeds.bib"
    if b == 1 and not seeds.exists():
        seeds.write_text(BIB_STUB, encoding="utf-8")
    ignore = root / ".gitignore"
    if not ignore.exists():
        ignore.write_text("misc/api-key.txt\n__pycache__/\n", encoding="utf-8")
    if copy_tpl:
        shutil.copytree(TOOL_ROOT / "templates", root / "templates", dirs_exist_ok=True)
    if dash:
        d = vault / "Literature dashboard.md"
        if d.exists():
            print(f"  (kept existing {d.name})")
        else:
            d.write_text(DASHBOARD, encoding="utf-8")
    if key and key_where == 1:
        USER_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        USER_KEY_FILE.write_text(key + "\n", encoding="utf-8")
        USER_KEY_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)
    elif key:
        kf = root / "misc" / "api-key.txt"
        kf.write_text(key + "\n", encoding="utf-8")
        kf.chmod(stat.S_IRUSR | stat.S_IWUSR)
    if git and not (root / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=root, check=False)

    on_path = True
    if launcher and not installed:
        bindir = Path.home() / ".local" / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        target = bindir / "snowvault"
        if target.exists():
            print(f"  (kept existing {target})")
        else:
            target.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "lr.py"}" "$@"\n', encoding="utf-8")
            target.chmod(0o755)
        on_path = str(bindir) in os.environ.get("PATH", "").split(os.pathsep)
        if not on_path:
            print(f"  NOTE: {bindir} is not on your PATH -- add it to your shell profile.")

    run = "snowvault" if launcher else f"python3 {HERE / 'lr.py'}"
    print(f"\nDone. Project: {root}\n\nNext:\n"
          f"  cd {root}\n"
          f"  # add .bib files to {bib_dir} ('% tier: 1' above an entry = snowball deeply)\n"
          f"  {run} snowball --dry-run\n"
          f"  {run} snowball\n"
          f"Open {vault} in Obsidian.")
    if not (key or os.environ.get("OPENALEX_API_KEY") or USER_KEY_FILE.exists()):
        print("\nReminder: no API key configured yet -- set OPENALEX_API_KEY or save it to "
              f"{USER_KEY_FILE}.")


if __name__ == "__main__":
    main()
