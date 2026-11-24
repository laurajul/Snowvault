#!/usr/bin/env python3
"""
Post-hoc blacklist flagging pass over the Obsidian vault.

Does NOT touch discovery (snowball_to_vault.py) and does NOT delete or
regenerate paper notes. It walks whatever paper notes currently exist on
disk under <vault>/papers/ -- so anything you've manually deleted or
hand-edited stays exactly as it is -- checks each one's journal, publisher,
institutions, and authors against the blacklists below, and writes only two
frontmatter keys (predatory_flag, predatory_reasons) into each note.
Everything else in the file, including any hand-written sections, is left
untouched. Safe to re-run any time the blacklists change; flags are
recomputed fresh each run, not just appended.

All matching is exact (case/whitespace-normalized) -- deliberately never
fuzzy or substring, so a short/common author or institution name can't
silently flag an unrelated person. This is a *review* tool, not an
auto-deleter: check predatory_flag: true notes by hand before removing
anything.

Blacklists -- file names are set in snowvault.toml under [blacklist], all
relative to misc_dir and all optional:
    journals_csv / publishers_csv   imported lists, "index,name", no header
                                    (e.g. a predatory-journal list; any number of files)
    institutions_csv / authors_csv  hand-maintained, "name,reason,added_at" with header

Purely local -- no network calls, no API key needed. journal/publisher/
institutions/authors all come straight out of state/vault_state.json, which
snowball_to_vault.py populates at discovery time. 

After flagging, this also runs delete_titles.py, which permanently removes
any note (paper, institution, or topic) whose title is listed in
the project's delete_titles file -- for junk that isn't a blacklist match (a bad paper,
or a topic OpenAlex misassigned) but that you've reviewed and decided just
doesn't belong in the vault. See delete_titles.py's docstring for details;
--dry-run here passes through to it too.

Usage:
    python3 flag_blacklisted.py             # scan + flag, then run deletions, print a report
    python3 flag_blacklisted.py --dry-run   # report only, no file writes
"""

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import add_project_arg, load_config  # noqa: E402

CFG = load_config()
REPO_ROOT = CFG.project_dir


VAULT_DIR = CFG.vault_dir
PAPERS_DIR = CFG.papers_dir

STATE_DIR = CFG.state_dir
STATE_JSON = CFG.state_json


# ---------------------------------------------------------------------------
# Blacklist loading
# ---------------------------------------------------------------------------

def normalize(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def load_imported_list(paths):
    """index,name CSVs, no header."""
    names = set()
    for path in paths:
        if not path.exists():
            continue
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f):
                if len(row) >= 2 and row[1].strip():
                    names.add(normalize(row[1]))
    return names


def load_hand_list(paths):
    """name,reason,added_at CSVs, with header."""
    names = set()
    for path in paths:
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            names |= {normalize(r["name"]) for r in csv.DictReader(f) if r.get("name", "").strip()}
    return names


# ---------------------------------------------------------------------------
# State I/O
# ---------------------------------------------------------------------------

def load_state():
    if not STATE_JSON.exists():
        print(f"ERROR: {STATE_JSON} not found -- run snowball_to_vault.py first.", file=sys.stderr)
        sys.exit(1)
    return json.loads(STATE_JSON.read_text(encoding="utf-8"))


def paper_path(rec):
    year_dir = str(rec["year"]) if rec.get("year") is not None else "unknown"
    return PAPERS_DIR / year_dir / f'{rec["note_name"]}.md'


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def match_reasons(rec, publisher, journals, publishers_bl, bl_institutions, bl_authors):
    reasons = []

    venue = rec.get("venue") or ""
    if venue and normalize(venue) in journals:
        reasons.append(f"journal: {venue}")

    if publisher and normalize(publisher) in publishers_bl:
        reasons.append(f"publisher: {publisher}")

    for iname in (rec.get("institutions") or {}).values():
        if normalize(iname) in bl_institutions:
            reasons.append(f"institution: {iname}")

    for a in rec.get("authorships") or []:
        if normalize(a["name"]) in bl_authors:
            reasons.append(f"author: {a['name']}")

    return reasons


# ---------------------------------------------------------------------------
# Frontmatter update (only predatory_flag / predatory_reasons keys)
# ---------------------------------------------------------------------------

def yaml_escape(s):
    return (s or "").replace('"', "'").replace("\n", " ")


def update_frontmatter_flags(path, flagged, reasons):
    lines = path.read_text(encoding="utf-8").split("\n")
    if not lines or lines[0].strip() != "---":
        print(f"    WARNING: {path} has no frontmatter, skipping", file=sys.stderr)
        return False
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        print(f"    WARNING: {path} frontmatter not closed, skipping", file=sys.stderr)
        return False

    cleaned, skip_list = [], False
    for line in lines[1:end]:
        if line.startswith("predatory_flag:"):
            continue
        if line.startswith("predatory_reasons:"):
            skip_list = True
            continue
        if skip_list:
            if line.startswith("  - "):
                continue
            skip_list = False
        cleaned.append(line)

    cleaned.append(f'predatory_flag: {"true" if flagged else "false"}')
    if reasons:
        cleaned.append("predatory_reasons:")
        for r in reasons:
            cleaned.append(f'  - "{yaml_escape(r)}"')

    new_text = "\n".join(["---"] + cleaned + ["---"] + lines[end + 1:])
    old_text = "\n".join(lines)
    if new_text == old_text:
        return False
    path.write_text(new_text, encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_project_arg(parser)
    parser.add_argument("--dry-run", action="store_true",
                         help="Report matches without writing to notes")
    parser.add_argument("--no-delete", action="store_true",
                         help="Skip the automatic delete_titles.py pass at the end (run it separately instead)")
    args = parser.parse_args()

    journals = load_imported_list(CFG.blacklist_journals)
    publishers_bl = load_imported_list(CFG.blacklist_publishers)
    bl_institutions = load_hand_list(CFG.blacklist_institutions)
    bl_authors = load_hand_list(CFG.blacklist_authors)
    print(f"Loaded blacklists: {len(journals)} journals, {len(publishers_bl)} publishers, "
          f"{len(bl_institutions)} institutions, {len(bl_authors)} authors.", file=sys.stderr)

    state = load_state()
    checked = flagged_count = updated = 0
    report = []

    for rec in state["papers"].values():
        path = paper_path(rec)
        if not path.exists():
            continue
        checked += 1

        publisher = rec.get("publisher") or ""
        reasons = match_reasons(rec, publisher, journals, publishers_bl, bl_institutions, bl_authors)
        flagged = bool(reasons)
        if flagged:
            flagged_count += 1
            report.append((rec["title"], reasons))

        if not args.dry_run and update_frontmatter_flags(path, flagged, reasons):
            updated += 1

    print(f"\nChecked {checked} paper note(s) on disk.", file=sys.stderr)
    if report:
        print(f"{flagged_count} flagged as suspicious:\n", file=sys.stderr)
        for title, reasons in report:
            print(f"  - {title}", file=sys.stderr)
            for r in reasons:
                print(f"      {r}", file=sys.stderr)
    else:
        print("Nothing matched the blacklists.", file=sys.stderr)
    if not args.dry_run:
        print(f"\n{updated} note file(s) updated.", file=sys.stderr)
    else:
        print("(dry-run -- no files or state written)", file=sys.stderr)

    if args.no_delete:
        print("\n(--no-delete: skipping delete_titles.py -- run it separately)", file=sys.stderr)
    else:
        print("\n--- delete_titles.py ---", file=sys.stderr)
        cmd = [sys.executable, str(HERE / "delete_titles.py"), "--project", str(CFG.project_dir)]
        if args.dry_run:
            cmd.append("--dry-run")
        subprocess.run(cmd, check=False)


if __name__ == "__main__":
    main()
