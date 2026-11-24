#!/usr/bin/env python3
"""
Single entry point:  snowvault <command> [args...]

    snowvault setup      interactive project wizard
    snowvault init NAME  set up a project in this repo, vault at paper/NAME/
    snowvault snowball   seeds -> OpenAlex -> vault notes   (snowball_to_vault.py)
    snowvault flag       flag blacklisted notes, then delete (flag_blacklisted.py)
    snowvault delete     delete notes listed in delete_titles (delete_titles.py)

    snowvault library [DIR]     show / set the shared topic library  (topics.py)
    snowvault topics            numbered list of library topics (● = used by this project)
    snowvault add TOPIC...      seed this project from library topics (ids or numbers: add 1 3 5-7)
    snowvault remove TOPIC...
    snowvault links             file <library>/links.txt into topic .bib files  (links.py)
    snowvault obsidian [save|apply]   one shared Obsidian look (theme, snippets, plugins) for all vaults
    snowvault destroy           delete this project's vault + .snowvault/ (asks you to type the vault name;
                                --keep-config keeps config and topics so snowball can rebuild)

    snowvault install-skill     teach Claude Code about snowvault (~/.claude/skills/snowvault)

Run from anywhere inside a project (or pass --project DIR). All remaining
arguments are handed to the underlying script, e.g. `snowvault snowball --dry-run`.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMANDS = {
    "setup": "setup.py",
    "init": "init_project.py",
    "snowball": "snowball_to_vault.py",
    "flag": "flag_blacklisted.py",
    "delete": "delete_titles.py",
    "library": "topics.py",
    "topics": "topics.py",
    "add": "topics.py",
    "remove": "topics.py",
    "links": "links.py",
    "destroy": "destroy.py",
    "obsidian": "obsidian.py",
}
TOPIC_CMDS = {"library", "topics", "add", "remove"}   # topics.py needs the command name


def install_skill(args):
    """Symlink (or --copy) the bundled Claude Code skill into ~/.claude/skills/."""
    import shutil
    src = HERE / "skills" / "snowvault"
    dest = Path.home() / ".claude" / "skills" / "snowvault"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() or dest.exists():
        if dest.is_symlink() and dest.resolve() == src.resolve():
            print(f"{dest} already links to {src}")
            return
        if "--force" not in args:
            sys.exit(f"{dest} already exists; rerun with --force to replace it.")
        shutil.rmtree(dest) if dest.is_dir() and not dest.is_symlink() else dest.unlink()
    if "--copy" in args:
        shutil.copytree(src, dest)
    else:
        dest.symlink_to(src, target_is_directory=True)
    print(f"Installed Claude Code skill: {dest} -> {src}" + (" (copy)" if "--copy" in args else ""))


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "install-skill":
        return install_skill(sys.argv[2:])
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") else 2)
    script = str(HERE / COMMANDS[sys.argv[1]])
    rest = sys.argv[1:] if sys.argv[1] in TOPIC_CMDS else sys.argv[2:]
    os.execv(sys.executable, [sys.executable, script, *rest])


if __name__ == "__main__":
    main()
