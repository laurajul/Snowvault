#!/usr/bin/env python3
"""
Single entry point:  snowvault <command> [args...]

    snowvault setup      interactive project wizard
    snowvault init DIR   non-interactive scaffold
    snowvault snowball   seeds -> OpenAlex -> vault notes   (snowball_to_vault.py)
    snowvault flag       flag blacklisted notes, then delete (flag_blacklisted.py)
    snowvault delete     delete notes listed in delete_titles (delete_titles.py)

    snowvault library [DIR]     show / set the shared topic library  (topics.py)
    snowvault topics            list library topics (* = used by this project)
    snowvault add TOPIC...      seed this project from library topics
    snowvault remove TOPIC...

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
}
TOPIC_CMDS = {"library", "topics", "add", "remove"}   # topics.py needs the command name


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") else 2)
    script = str(HERE / COMMANDS[sys.argv[1]])
    rest = sys.argv[1:] if sys.argv[1] in TOPIC_CMDS else sys.argv[2:]
    os.execv(sys.executable, [sys.executable, script, *rest])


if __name__ == "__main__":
    main()
