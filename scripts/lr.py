#!/usr/bin/env python3
"""
Single entry point:  litreview <command> [args...]

    litreview setup      interactive project wizard
    litreview init DIR   non-interactive scaffold
    litreview snowball   seeds -> OpenAlex -> vault notes   (snowball_to_vault.py)
    litreview flag       flag blacklisted notes, then delete (flag_blacklisted.py)
    litreview delete     delete notes listed in delete_titles (delete_titles.py)

Run from inside a project directory (or pass --project DIR). All remaining
arguments are handed to the underlying script, e.g. `litreview snowball --dry-run`.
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
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") else 2)
    script = str(HERE / COMMANDS[sys.argv[1]])
    os.execv(sys.executable, [sys.executable, script, *sys.argv[2:]])


if __name__ == "__main__":
    main()
