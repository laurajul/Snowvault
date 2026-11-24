#!/usr/bin/env python3
"""
Permanent deletion pass, driven by a plain-text list of note titles.

Some vault entries aren't wrong because of a blacklisted journal/publisher/
institution/author (that's flag_blacklisted.py's job) -- they're just noise:
a bad paper, or a topic OpenAlex misassigned (e.g. a humanities paper getting
tagged "Particle accelerators and beam dynamics"). <misc>/delete_titles.txt is
a hand-maintained list of exact note titles -- papers, institutions, or
topics -- that don't belong in the vault at all.

Matching is by note title (== filename stem, normalized: trimmed, whitespace
collapsed, casefolded) against every *.md file under <vault>/papers/,
<vault>/institutions/, <vault>/topics/, <vault>/resources/ -- so it also catches
stray/manually-created notes with no state entry. A line ending in `*` is a
prefix match instead of exact -- e.g. "Kunstchronik. Monatsschrift für
Kunstwissenschaft*" deletes every note whose title starts with that string
(handy for a journal that publishes one note per issue, "..., Bd. 78 Nr. 2
(2025)", "..., Nr. 3 (2025)", etc.).

Deletion is permanent in a way flag_blacklisted.py's flagging isn't: matched
records are also removed from state/vault_state.json (not just the .md file),
so snowball_to_vault.py won't silently recreate them on a future run just
because the file is gone. References to a deleted paper are pruned from any
institution/topic/author record that listed it; references to a deleted
institution/topic are left as dangling [[wikilinks]] in any paper notes that
cite it (paper notes are write-once and not touched here).

Usage:
    python3 delete_titles.py             # delete + report
    python3 delete_titles.py --dry-run   # report only, no file/state writes
    python3 delete_titles.py --list other_list.txt
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import add_project_arg, load_config  # noqa: E402

CFG = load_config()
REPO_ROOT = CFG.project_dir
MISC_DIR = CFG.misc_dir
DEFAULT_LIST = CFG.delete_titles_file

VAULT_DIR = CFG.vault_dir
PAPERS_DIR = CFG.papers_dir
INSTITUTIONS_DIR = CFG.institutions_dir
TOPICS_DIR = CFG.topics_dir
RESOURCES_DIR = CFG.resources_dir

STATE_DIR = CFG.state_dir
STATE_JSON = CFG.state_json


def normalize(s):
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()


def load_titles(list_path):
    """Each entry: {"raw": original line, "key": normalized match string,
    "wildcard": True if the line ended with '*', meaning "key" is a prefix
    to match rather than the whole (normalized) title}."""
    if not list_path.exists():
        return []
    entries = []
    for line in list_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        wildcard = line.endswith("*")
        prefix = line[:-1].rstrip() if wildcard else line
        key = normalize(prefix)
        if wildcard and not key:
            print(f"    WARNING: skipping bare '*' entry (would match every note)", file=sys.stderr)
            continue
        entries.append({"raw": line, "key": key, "wildcard": wildcard})
    return entries


def title_matches(stem_norm, entry):
    return stem_norm.startswith(entry["key"]) if entry["wildcard"] else stem_norm == entry["key"]


def load_state():
    if not STATE_JSON.exists():
        return {"papers": {}, "authors": {}, "institutions": {}, "topics": {}}
    return json.loads(STATE_JSON.read_text(encoding="utf-8"))


def save_state(state):
    STATE_JSON.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def prune_paper_from_state(state, wid):
    """Remove a paper record and strip references to it from every bucket
    that lists papers, so institution/topic notes stop citing it next
    regeneration."""
    state["papers"].pop(wid, None)
    for bucket_name in ("authors", "institutions", "topics", "resources"):
        for rec in state.get(bucket_name, {}).values():
            if wid in rec.get("papers", []):
                rec["papers"].remove(wid)


def find_vault_md_files():
    if PAPERS_DIR.exists():
        for path in PAPERS_DIR.rglob("*.md"):
            yield path
    for d in (INSTITUTIONS_DIR, TOPICS_DIR, RESOURCES_DIR):
        if d.exists():
            for path in d.glob("*.md"):
                yield path


def state_record_for_path(state, path):
    """Best-effort reverse lookup: path -> (bucket_name, wid/id) so we can
    also purge state, not just the file on disk."""
    stem_norm = normalize(path.stem)
    if PAPERS_DIR in path.parents:
        for bucket in ("papers", "stubs"):
            for wid, rec in state.get(bucket, {}).items():
                if normalize(rec.get("note_name", "")) == stem_norm:
                    return bucket, wid
    elif path.parent == RESOURCES_DIR:
        for rid, rec in state.get("resources", {}).items():
            if normalize(rec.get("note_name", "")) == stem_norm:
                return "resources", rid
    elif path.parent == INSTITUTIONS_DIR:
        for iid, rec in state["institutions"].items():
            if normalize(rec.get("note_name", "")) == stem_norm:
                return "institutions", iid
    elif path.parent == TOPICS_DIR:
        for tid, rec in state["topics"].items():
            if normalize(rec.get("note_name", "")) == stem_norm:
                return "topics", tid
    return None, None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_project_arg(parser)
    parser.add_argument("--list", default=str(DEFAULT_LIST),
                         help="Path to the plain-text title list (default: delete_titles in config)")
    parser.add_argument("--dry-run", action="store_true",
                         help="Report matches without deleting files or writing state")
    args = parser.parse_args()

    list_path = Path(args.list)
    titles = load_titles(list_path)
    if not titles:
        print(f"No titles in {list_path}. Nothing to delete.", file=sys.stderr)
        return
    n_wildcard = sum(t["wildcard"] for t in titles)
    print(f"Loaded {len(titles)} title(s) to delete from {list_path}"
          f"{f' ({n_wildcard} prefix pattern(s))' if n_wildcard else ''}.", file=sys.stderr)

    state = load_state()
    matched_entries = set()
    deleted = []

    for path in find_vault_md_files():
        stem_norm = normalize(path.stem)
        hits = [i for i, t in enumerate(titles) if title_matches(stem_norm, t)]
        if not hits:
            continue
        matched_entries.update(hits)

        bucket_name, key = state_record_for_path(state, path)
        deleted.append((path, bucket_name is not None))

        if args.dry_run:
            continue

        if bucket_name == "papers":
            prune_paper_from_state(state, key)
        elif bucket_name in ("institutions", "topics", "stubs", "resources"):
            state[bucket_name].pop(key, None)

        path.unlink()

    if not args.dry_run:
        save_state(state)

    if deleted:
        verb = "Would delete" if args.dry_run else "Deleted"
        print(f"\n{verb} {len(deleted)} note(s):", file=sys.stderr)
        for path, had_state in deleted:
            tag = "" if had_state else "  (no matching state record -- file only)"
            print(f"  - {path.relative_to(REPO_ROOT)}{tag}", file=sys.stderr)
    else:
        print("\nNo vault notes matched the list.", file=sys.stderr)

    missing = [t for i, t in enumerate(titles) if i not in matched_entries]
    if missing:
        print(f"\n{len(missing)} title(s)/pattern(s) in the list matched no note (check spelling):",
              file=sys.stderr)
        for t in missing:
            print(f"  - {t['raw']}", file=sys.stderr)

    if args.dry_run:
        print("\n(dry-run -- no files or state written)", file=sys.stderr)


if __name__ == "__main__":
    main()
