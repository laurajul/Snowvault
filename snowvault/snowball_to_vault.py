#!/usr/bin/env python3
"""
Seed-paper snowball -> OpenAlex semantic search -> Obsidian vault notes.

Reads DOIs out of every *.bib file found in bibfiles/ (one per entry's
`doi = {...}` field, or its arXiv eprint/URL). Entries with neither fall back
to a conservative OpenAlex title(+first-author) search
(resolve_by_title_author()) -- takes the top title.search hit only if it's a
close textual match and, when an author is parseable, that author appears on
the matched work (compared with accents folded off both sides, so e.g. a
plain-ASCII "Debord" in the .bib still matches OpenAlex's "Guy Débord");
otherwise the entry is left unresolved rather than guessed. This fallback
does not require the matched work to actually have a DOI of its own -- a
bare OpenAlex id resolves and snowballs just fine -- so a pre-DOI-era book or
essay is not excluded just for lacking one. (OpenAlex has no ISBN field for
works, so that identifier can't be used even for entries that carry one.)
Every lookup (resolved or not) is cached by normalized title in
state/vault_state.json's title_lookups, so a given title is only ever
queried once.

An entry that resolves to neither a doi/arXiv id nor a confident OpenAlex
title/author match still isn't dropped: it gets a manual "stub" note (see
render_stub_note()) carrying only its own .bib fields -- title, author,
year, venue, url -- under papers/<year>/ alongside real notes, marked
`status: unresolved-stub`. It has no abstract, so it can't be
semantically expanded (no hop1+), but at least the seed itself is visible
in the vault rather than silently vanishing. Fix the underlying .bib entry
(add a doi=) and rerun to upgrade it to a real, OpenAlex-linked note later.

Not everything in a .bib is a scholarly work. Entries whose type is listed in
snowvault.toml [resources].types (default: online, misc, artwork, audio,
video, software, dataset, ...) -- or that carry a `% kind: resource` comment
(`% kind: work` forces the opposite) -- are "resources": web pages, artworks,
podcasts, etc. They are never sent to OpenAlex title search or snowballed;
each gets a note in <vault>/resources/ built from its own .bib fields (a DOI,
if present, is kept as metadata). They are cross-referenced with the papers
that mention them, in the resource note's auto-generated "Mentioned in" list
(papers see the link via Obsidian backlinks), in two ways:
  * explicit: `% mentioned-in: bibkey1, bibkey2` in the entry -- bib keys of
    seeds/stubs (or DOIs / OpenAlex ids of any paper in the vault);
  * automatic: for a resource with a DOI, any paper whose OpenAlex reference
    list contains it (OpenAlex id looked up once, free; only for papers
    fetched since references started being recorded).
Resources are not text-matched against abstracts, so a web page cited without
a DOI is only linked via `% mentioned-in:` (or by your own [[links]]).

Every paper discovered from a given seed -- the seed
itself plus its hop1/hop2/hop3 results -- is tagged with that seed's source
.bib filename (humanized, e.g. bibfiles/media_theory.bib -> "Media Theory")
in the paper note's frontmatter `origin:` list -- a plain field, not a
topic, so it doesn't join the topics graph or get its own note file, just
lets you query/filter "everything that came from media_theory.bib" in
Obsidian. A seed listed in more than one .bib file picks up every one of
those filenames in `origin:`.

Seed files are every *.bib in the project's bib_dir plus each library topic
the project selects ([seeds] topics in snowvault.toml, or --topic for one
run): <library>/<topic>.bib, so a topic's name is also its `origin:` label.

Each entry can carry a `% tier: 1|2|3` comment -- either inside the entry
(between its opening `@type{key,` line and closing `}`) or on its own line
directly above the entry. It controls how far the snowball goes for that
seed:

  tier 1  highly relevant -- fans out one hop further than tier 2: hop0 +
                             hop1 + hop2 + hop3 (below)
  tier 2  very relevant   -- the classic snowball: hop0 + hop1 + hop2, no
                             third-hop expansion
  tier 3  relevant        -- hop0 only: fetched and saved as a note, no
                             semantic search at all (for a paper you kept
                             for one specific method/detail, not because
                             its neighborhood is worth exploring)

A project can override tiers in [seeds.tiers] (by bib key or by topic);
those beat the comment. An entry with no `% tier:` comment defaults to tier 3 (--default-tier to
change). A seed DOI listed in more than one .bib file uses the lowest
(most expansive) of the tiers it's given.

For each seed DOI not yet processed, depending on its tier:

  hop 0   fetch the seed work itself
  hop 1   semantic-search using the seed's abstract as the query
  hop 2   semantic-search again, once per hop-1 result, using *that* result's
          abstract as the query
  hop 3   semantic-search again, once per hop-2 result, using *that* result's
          abstract as the query (tier 1 only)

Every work seen (seed + hop1 + hop2 + hop3, deduplicated) becomes one paper note in
<vault>/papers/<year>/ (publication year subfolder; "unknown" if
OpenAlex has none), with an embedded iframe of the paper's landing/OA page
where a URL is available. Every paper also records its "antecedent" -- the
specific paper whose abstract was used as the query that surfaced it (the
seed for hop1 results, the specific hop1 paper for hop2 results, the
specific hop2 paper for hop3 results) -- both as a frontmatter link and in
the body, so the discovery chain is traceable, not just each paper's
ultimate root seed.

Every institution and topic OpenAlex reports for those works becomes its
own note in <vault>/{institutions,topics}/, cross-linked with
[[wikilinks]] in both directions (a paper links to its
institutions/topics; an institution/topic note lists the papers it's
linked to). Authors are recorded as plain text only (frontmatter `authors:`
on papers, a plain list under institution notes' "## Authors") -- no author
note files or wikilinks -- since author counts grow much faster than
institutions/topics and were making the graph unreadable.

Per-seed unique-paper count is capped (--cap, default 40) so a single seed
can't fan out unboundedly. Paper notes are written once and never rewritten
(so any notes you add by hand under Key Findings/Relevance Notes survive
future runs). Author/institution/topic notes are regenerated inside an
auto-generated marker block on every run so newly-discovered papers keep
getting appended, while any "## Notes" section you add below the block is
left alone.

State:
    state/vault_state.json           papers/authors/institutions/topics seen so far
    state/vault_seeds_processed.csv  which seed DOIs have already been run

Usage:
    python3 snowball_to_vault.py --project ~/snowvault/foo   # run against another project
    python3 snowball_to_vault.py                  # process new seeds in <project>/bibfiles/*.bib
    python3 snowball_to_vault.py --dry-run         # show which seeds would run, with their tier
    python3 snowball_to_vault.py --force           # reprocess seeds already done
    python3 snowball_to_vault.py --n 8 --cap 60    # widen tier 1/2's snowball
    python3 snowball_to_vault.py --bib-dir other_bibs   # look elsewhere for .bib files
    python3 snowball_to_vault.py --default-tier 1  # untagged entries get the full snowball

Requires OPENALEX_API_KEY (env var, the project's api_key_file, or
~/.config/snowvault/openalex-api-key.txt). Project layout: see snowvault_config.py.
"""

import argparse
import csv
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

OPENALEX_BASE = "https://api.openalex.org"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import add_project_arg, load_config  # noqa: E402
from snowvault_templates import render, yaml_list  # noqa: E402

CFG = load_config()
REPO_ROOT = CFG.project_dir
API_KEY_FILE = CFG.api_key_file

BIB_DIR = CFG.bib_dir

VAULT_DIR = CFG.vault_dir
PAPERS_DIR = CFG.papers_dir
INSTITUTIONS_DIR = CFG.institutions_dir
TOPICS_DIR = CFG.topics_dir

STATE_DIR = CFG.state_dir
STATE_JSON = CFG.state_json
SEEDS_PROCESSED_CSV = CFG.seeds_processed_csv

TOPICS_PER_PAPER = CFG.topics_per_paper

# tier (from a "% tier: N" comment in the .bib entry) -> how many hops of
# semantic-search expansion a seed gets. See module docstring.
TIER_MAX_HOP = CFG.tier_hops
DEFAULT_TIER = CFG.default_tier

# Identifier prefix for a stub note -- an entry with no doi/arXiv id and no
# confident OpenAlex title/author match. Prefixed so it can share the
# vault_seeds_processed.csv ledger and the papers/ note-name namespace with
# real OpenAlex work ids without ever colliding with one (OpenAlex ids are
# bare alphanumeric, e.g. "W1600260168").
STUB_PREFIX = "stub:"
# Same idea for resource notes (non-scholarly items) in the shared ledger.
RESOURCE_PREFIX = "res:"

AUTO_BEGIN = "<!-- BEGIN AUTO-GENERATED (snowball_to_vault.py) -->"
AUTO_END = "<!-- END AUTO-GENERATED -->"


# ---------------------------------------------------------------------------
# Config / auth
# ---------------------------------------------------------------------------

OPENALEX_API_KEY = CFG.load_api_key()


# ---------------------------------------------------------------------------
# OpenAlex HTTP
# ---------------------------------------------------------------------------

def oa_url(path, **params):
    params = {k: v for k, v in params.items() if v is not None}
    params["api_key"] = OPENALEX_API_KEY
    return f"{OPENALEX_BASE}{path}?{urllib.parse.urlencode(params)}"


def http_get_json(url, retries=6):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "snowball-to-vault/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                wait = int(e.headers.get("Retry-After", 0)) or (5 * (attempt + 1))
                print(f"    (429 rate limited, waiting {wait}s...)", file=sys.stderr)
                time.sleep(wait)
                continue
            print(f"    ERROR: HTTP {e.code} for {url}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                return None
            time.sleep(2 * (attempt + 1))
    return None


def normalize_work_ref(ref):
    ref = ref.strip()
    if ref.startswith("http") and "doi.org" in ref:
        return "doi:" + ref.split("doi.org/", 1)[1]
    if ref.startswith("10."):
        return "doi:" + ref
    if ref.startswith("https://openalex.org/"):
        return ref.rsplit("/", 1)[-1]
    return ref


def fetch_work(ref):
    wid = normalize_work_ref(ref)
    return http_get_json(oa_url(f"/works/{wid}"))


MAX_QUERY_CHARS = 1450  # OpenAlex hard-caps search.semantic at 1500 chars


def semantic_search(query, n):
    if len(query) > MAX_QUERY_CHARS:
        query = query[:MAX_QUERY_CHARS].rsplit(" ", 1)[0]
    data = http_get_json(oa_url("/works", **{"search.semantic": query, "per-page": n}))
    return (data or {}).get("results", [])


def reconstruct_abstract(inverted_index):
    if not inverted_index:
        return None
    positions = {}
    for word, idxs in inverted_index.items():
        for i in idxs:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))


def bare_id(url):
    return url.rsplit("/", 1)[-1] if url else None


def normalize_doi(doi_field):
    if not doi_field:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", doi_field, flags=re.IGNORECASE)


# ---------------------------------------------------------------------------
# .bib parsing
# ---------------------------------------------------------------------------

def strip_arxiv_version(doi):
    """arXiv DOIs are unversioned (10.48550/arXiv.2505.04600); bibtex
    exports often carry the eprint's version suffix (v1, v2, ...) straight
    through, which 404s on OpenAlex."""
    return re.sub(r'^(10\.48550/arxiv\.[\d.]+)v\d+$', r'\1', doi, flags=re.IGNORECASE)


def extract_entry_doi(entry):
    """DOI field first; falls back to arXiv's own eprint/archivePrefix or
    abs-URL export formats, which have no `doi =` field at all but resolve
    fine on OpenAlex via 10.48550/arXiv.<id>."""
    m = re.search(r'doi\s*=\s*[{"]([^}"]+)[}"]', entry, re.IGNORECASE)
    if m:
        return strip_arxiv_version(normalize_doi(m.group(1).strip()))

    if re.search(r'archiveprefix\s*=\s*[{"]arxiv[}"]', entry, re.IGNORECASE):
        m = re.search(r'eprint\s*=\s*[{"]([^}"]+)[}"]', entry, re.IGNORECASE)
        if m:
            return strip_arxiv_version(f"10.48550/arXiv.{m.group(1).strip()}")

    m = re.search(r'url\s*=\s*[{"]https?://arxiv\.org/abs/([0-9.]+)(?:v\d+)?[}"]', entry, re.IGNORECASE)
    if m:
        return f"10.48550/arXiv.{m.group(1)}"

    return None


# ---------------------------------------------------------------------------
# Title/author fallback (entries with no doi= field and no arXiv id)
# ---------------------------------------------------------------------------

TITLE_MATCH_THRESHOLD = 0.72


def extract_field(entry, field):
    """Brace- or quote-delimited bibtex field value (brace-balanced, so it
    survives capitalization-protected titles like '{G}enesis'), or None if
    the field isn't present."""
    m = re.search(rf'\b{re.escape(field)}\s*=\s*', entry, re.IGNORECASE)
    if not m or m.end() >= len(entry):
        return None
    i = m.end()
    if entry[i] == '{':
        depth = 0
        for j in range(i, len(entry)):
            if entry[j] == '{':
                depth += 1
            elif entry[j] == '}':
                depth -= 1
                if depth == 0:
                    return entry[i + 1:j].strip()
        return None
    if entry[i] == '"':
        j = entry.find('"', i + 1)
        return entry[i + 1:j].strip() if j != -1 else None
    m2 = re.match(r'([^,\n]+)', entry[i:])
    return m2.group(1).strip() if m2 else None


def first_author_surname(author_field):
    """'Last, First and Last2, First2' or 'First Last and ...' -> 'Last'."""
    if not author_field:
        return None
    first = re.split(r'\s+and\s+', author_field, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    if ',' in first:
        return first.split(',', 1)[0].strip()
    parts = first.split()
    return parts[-1] if parts else None


def normalize_title_text(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def title_similarity(a, b):
    return difflib.SequenceMatcher(None, normalize_title_text(a), normalize_title_text(b)).ratio()


def fold_accents(s):
    """'Guy Débord' -> 'Guy Debord'. bibtex author fields are typed plain-ASCII
    surprisingly often (accents dropped, or given as {\\'e} escapes extract_field()
    doesn't unescape), while OpenAlex's display_name keeps real Unicode diacritics --
    without this, an exact author match (e.g. Debord/Débord) fails the substring
    check in resolve_by_title_author() on the accent alone."""
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")


_CYRILLIC_TO_LATIN = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s",
     "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def transliterate_cyrillic(s):
    """'Лев Манович' -> 'Lev Manovich'. OpenAlex sometimes stores a Western
    author's name in Cyrillic (e.g. Manovich's books), which fold_accents()
    would just delete outright, so the first-author check in
    resolve_by_title_author() needs this to match the plain-Latin .bib surname."""
    return "".join(_CYRILLIC_TO_LATIN.get(c, c) for c in (s or "").lower())


def search_by_title(title, n=5):
    # Punctuation breaks the filter syntax -- a ',' separates filters and a
    # stray '?' or ':' (or bibtex {\"u} escapes) gets an HTTP 400/500, which
    # then got cached as "no match" and silently turned the entry into a
    # stub. title.search is word-based anyway, so drop it.
    title = re.sub(r"[^\w\s]|_", " ", title or "")
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        return []
    data = http_get_json(oa_url("/works", **{"filter": f"title.search:{title}", "per-page": n}))
    return (data or {}).get("results", [])


def resolve_by_title_author(title, author_surname):
    """Conservative fallback for entries with no doi/arXiv field: takes the
    best OpenAlex title.search hit only if it clears TITLE_MATCH_THRESHOLD
    similarity to the bib title, and -- when the entry has a parseable first
    author -- only if that surname is the matched work's *first* author.
    (Checking any authorship, not just the first, lets book reviews through:
    OpenAlex authorship list on a review often includes the reviewed book's
    author alongside the review's real (first) author, since it's a review
    of that book -- same title, wrong work, and the reviewed author would
    still pass an "any author" check.) Returns the matched work dict, or
    None if nothing cleared the bar."""
    best, best_score = None, TITLE_MATCH_THRESHOLD
    for w in search_by_title(title):
        score = title_similarity(title, w.get("title") or "")
        if score < best_score:
            continue
        if author_surname:
            authorships = w.get("authorships") or []
            first_author = ((authorships[0].get("author") or {}).get("display_name") or "") if authorships else ""
            wanted = fold_accents(author_surname).lower()
            if wanted not in fold_accents(first_author).lower() \
                    and wanted not in transliterate_cyrillic(first_author):
                continue
        best, best_score = w, score
    return best


def resolve_entry_ref(entry, title_cache, allow_lookup, stats):
    """For an entry with no bib doi/arXiv id: resolves a ref (its real DOI,
    or -- if the matched work has none of its own -- its bare OpenAlex ID)
    via resolve_by_title_author(), cached by normalized title so a given
    title is only ever looked up once, across every .bib file and every
    future run (including a failed lookup, so unresolvable entries don't
    get retried forever). allow_lookup=False (dry-run) only consults the
    cache and never calls the API."""
    title = extract_field(entry, "title")
    if not title:
        stats["unresolved"] += 1
        return None
    key = normalize_title_text(title)
    cached = title_cache.get(key)
    if cached is None and not allow_lookup:
        stats["not_yet_looked_up"] += 1
        return None
    if cached is None:
        author_surname = first_author_surname(extract_field(entry, "author"))
        w = resolve_by_title_author(title, author_surname)
        ref = (normalize_doi(w.get("doi")) or bare_id(w.get("id"))) if w else None
        cached = title_cache[key] = {"ref": ref, "matched_title": w.get("title") if w else None}
    stats["resolved" if cached["ref"] else "unresolved"] += 1
    return cached["ref"]


TIER_COMMENT_RE = re.compile(r'%\s*tier\s*:\s*([123])\b', re.IGNORECASE)
ENTRY_CLOSE_RE = re.compile(r"\n\}[ \t]*(?:\n|$)")
BIB_KEY_RE = re.compile(r'@\w+\{\s*([^,\s]+)\s*,')


def extract_bib_key(entry):
    """'@book{mcluhan1964understanding,\\n  author = ...' -> 'mcluhan1964understanding'.
    Used as the stable identifier for a stub note (see resolve_entry_ref /
    STUB_PREFIX) when an entry has no doi/arXiv id and no confident OpenAlex
    title/author match -- there's no OpenAlex work id to key on instead."""
    m = BIB_KEY_RE.search(entry)
    return m.group(1).strip() if m else None


def split_bib_entries(text):
    """Split into one chunk per @entry{...}, each chunk carrying along any
    comment-only text that appears between it and the previous entry (a
    lone-'}' closing line marks where an entry actually ends; everything
    from there to the next '@' -- e.g. a '% tier: N' comment placed on its
    own line above an entry -- is reattached to the entry that FOLLOWS it,
    matching how you'd naturally read such a comment, rather than being
    silently absorbed into the previous entry's text)."""
    raw_chunks = re.split(r"\n(?=@)", text)
    entries, pending_prefix = [], ""
    for chunk in raw_chunks:
        if not chunk.lstrip().startswith("@"):
            pending_prefix += chunk  # preamble, or trailer after the last entry
            continue
        m = ENTRY_CLOSE_RE.search(chunk)
        body, trailer = (chunk[:m.end()], chunk[m.end():]) if m else (chunk, "")
        entries.append(pending_prefix + body)
        pending_prefix = trailer
    return entries


def extract_entry_tier(entry, default_tier):
    """A `% tier: 1|2|3` comment anywhere in the entry's text overrides
    default_tier. See TIER_MAX_HOP / module docstring for what each means."""
    m = TIER_COMMENT_RE.search(entry)
    return int(m.group(1)) if m else default_tier


def entry_tier(entry, bib_stem, default_tier):
    """Project overrides ([seeds.tiers] by bib key, then by topic/file stem)
    beat the entry's own '% tier:' comment, which beats default_tier -- the
    same library topic can matter more to one project than another."""
    ov = CFG.tier_overrides
    key = extract_bib_key(entry)
    if key and key in ov:
        return ov[key]
    if bib_stem in ov:
        return ov[bib_stem]
    return extract_entry_tier(entry, default_tier)


def build_stub_record(entry, tier):
    """For an entry with no doi/arXiv id and no confident OpenAlex
    title/author match: the .bib metadata needed to still write a manual
    stub note (see render_stub_note()), keyed by its own bibtex citation key
    since there's no OpenAlex work id to key on instead."""
    title = extract_field(entry, "title") or "(untitled)"
    key = extract_bib_key(entry) or safe_filename(normalize_title_text(title)).replace(" ", "-") or "untitled"
    year_field = extract_field(entry, "year")
    year = int(year_field) if year_field and re.fullmatch(r"\d{3,4}", year_field.strip()) else None
    return {
        "key": key,
        "tier": tier,
        "title": title,
        "author": extract_field(entry, "author"),
        "editor": extract_field(entry, "editor"),
        "year": year,
        "venue": extract_field(entry, "journal") or extract_field(entry, "booktitle"),
        "publisher": extract_field(entry, "publisher"),
        "url": extract_field(entry, "url"),
        "note": extract_field(entry, "note"),
    }


ENTRY_TYPE_RE = re.compile(r'@(\w+)\s*\{')
KIND_COMMENT_RE = re.compile(r'%\s*kind\s*:\s*(work|resource)\b', re.IGNORECASE)
# [^\n@]: split_bib_entries() glues a comment line directly onto the next '@entry'
MENTIONED_IN_RE = re.compile(r'%\s*mentioned[-_ ]in\s*:\s*([^\n@]+)', re.IGNORECASE)
NON_ENTRY_TYPES = {"comment", "string", "preamble"}


def extract_entry_type(entry):
    m = ENTRY_TYPE_RE.search(entry)
    return m.group(1).lower() if m else ""


def classify_entry(entry):
    """'work' (scholarly: snowballable via OpenAlex), 'resource' (web page,
    artwork, podcast, software... : own note, never snowballed) or 'skip'
    (@comment/@string/@preamble). Precedence: a `% kind: work|resource`
    comment in the entry > an arXiv id (always a work) > entry type listed
    in snowvault.toml [resources].types > work."""
    etype = extract_entry_type(entry)
    if etype in NON_ENTRY_TYPES:
        return "skip"
    m = KIND_COMMENT_RE.search(entry)
    if m:
        return m.group(1).lower()
    if (extract_entry_doi(entry) or "").lower().startswith("10.48550/arxiv"):
        return "work"
    return "resource" if etype in CFG.resource_types else "work"


def build_resource_record(entry):
    """Everything needed for a resource note, from the entry's own .bib fields
    (no network). mentioned_in: the `% mentioned-in: key1, key2` comment --
    bib keys (or DOIs / OpenAlex ids) of papers that refer to this resource."""
    title = extract_field(entry, "title") or extract_field(entry, "name") or "(untitled)"
    key = extract_bib_key(entry) or safe_filename(normalize_title_text(title)).replace(" ", "-") or "untitled"
    date_field = extract_field(entry, "date") or ""
    year_field = extract_field(entry, "year") or date_field[:4]
    year = int(year_field) if year_field and re.fullmatch(r"\d{3,4}", year_field.strip()) else None
    mentioned = []
    for m in MENTIONED_IN_RE.finditer(entry):
        mentioned += [x.strip() for x in m.group(1).split(",") if x.strip()]
    raw = entry[entry.index("@"):].strip() if "@" in entry else entry.strip()
    return {
        "key": key,
        "resource_type": extract_entry_type(entry) or "misc",
        "title": title,
        "author": extract_field(entry, "author"),
        "editor": extract_field(entry, "editor"),
        "year": year,
        "date": date_field,
        "venue": (extract_field(entry, "journal") or extract_field(entry, "booktitle")
                  or extract_field(entry, "howpublished") or extract_field(entry, "journaltitle")
                  or extract_field(entry, "website")),
        "publisher": (extract_field(entry, "publisher") or extract_field(entry, "organization")
                      or extract_field(entry, "institution")),
        "url": extract_field(entry, "url"),
        "urldate": extract_field(entry, "urldate") or extract_field(entry, "accessed"),
        "doi": normalize_doi(extract_field(entry, "doi") or ""),
        "note": extract_field(entry, "note"),
        "mentioned_in_raw": mentioned,
        "bibtex": raw,
    }


def parse_seed_entries(bib_path, default_tier, title_cache, allow_lookup, stats):
    """Returns (seeds, stubs, resources). resources: build_resource_record()
    dicts for non-scholarly entries (see classify_entry()). seeds is an
    ordered list of (doi, tier, title, author_surname, bib_key), one per entry that resolves to a doi
    -- via the bib doi=/arXiv fields, or failing those, the title/author
    fallback -- deduplicated within this file (first occurrence wins).
    title/author_surname are carried along even for entries that already had
    a doi=/arXiv-derived doi, so process_seed() can retry via title/author
    search if that doi turns out to 404 on OpenAlex (arXiv-derived DOIs are a
    guess -- 10.48550/arXiv.<id> -- that's wrong whenever OpenAlex indexed
    the paper under its later venue's DOI instead).

    stubs is a list of build_stub_record() dicts, one per entry that has
    neither a doi/arXiv id nor a confident OpenAlex title/author match --
    i.e. resolve_entry_ref() came back empty *and the cache now confirms
    that's final* (in --dry-run, an entry not yet looked up is left out of
    both lists rather than guessed to be a stub)."""
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    seeds, stubs, resources, seen = [], [], [], set()
    for entry in split_bib_entries(text):
        kind = classify_entry(entry)
        if kind == "skip":
            continue
        if kind == "resource":
            resources.append(build_resource_record(entry))
            stats["resource"] += 1
            continue
        title = extract_field(entry, "title")
        tier = entry_tier(entry, bib_path.stem, default_tier)
        doi = extract_entry_doi(entry)
        if doi:
            stats["doi"] += 1
        else:
            doi = resolve_entry_ref(entry, title_cache, allow_lookup, stats)
        if doi:
            if doi not in seen:
                seen.add(doi)
                author_surname = first_author_surname(extract_field(entry, "author"))
                seeds.append((doi, tier, title, author_surname, extract_bib_key(entry)))
        elif title:
            cached = title_cache.get(normalize_title_text(title))
            if cached is not None and not cached.get("ref"):
                stubs.append(build_stub_record(entry, tier))
    return seeds, stubs, resources


# ---------------------------------------------------------------------------
# Filenames
# ---------------------------------------------------------------------------

INVALID_CHARS = re.compile(r'[\\/:*?"<>|\n\r\t]')


def safe_filename(name, max_len=150):
    name = INVALID_CHARS.sub("-", name or "").strip()
    name = re.sub(r"\s+", " ", name).rstrip(". ")
    return (name or "untitled")[:max_len].rstrip()


def yaml_escape(s):
    return (s or "").replace('"', "'").replace("\n", " ")


def assign_note_name(rec, kind, used_names):
    display = rec.get("name") or rec.get("title") or "untitled"
    base = safe_filename(display)
    key = (kind, base)
    if key in used_names and used_names[key] != rec["id"]:
        name = f"{base} ({rec['id'][-8:]})"
    else:
        name = base
    used_names[(kind, name)] = rec["id"]
    rec["note_name"] = name


# ---------------------------------------------------------------------------
# Work -> record extraction + state registration
# ---------------------------------------------------------------------------

def extract_work_record(work, seed_doi, hop):
    wid = bare_id(work.get("id"))
    authorships, institutions = [], {}
    for a in work.get("authorships", []) or []:
        au = a.get("author") or {}
        aid, aname = bare_id(au.get("id")), au.get("display_name")
        if not aid or not aname:
            continue
        inst_ids = []
        for inst in a.get("institutions", []) or []:
            iid, iname = bare_id(inst.get("id")), inst.get("display_name")
            if iid and iname:
                institutions[iid] = iname
                inst_ids.append(iid)
        authorships.append({"id": aid, "name": aname, "institutions": inst_ids})

    topics = []
    for t in (work.get("topics") or [])[:TOPICS_PER_PAPER]:
        tid, tname = bare_id(t.get("id")), t.get("display_name")
        if tid and tname:
            topics.append({"id": tid, "name": tname})

    source = (work.get("primary_location") or {}).get("source") or {}
    venue = source.get("display_name") or ""
    publisher = source.get("host_organization_name") or ""
    doi = normalize_doi(work.get("doi"))
    loc = work.get("primary_location") or {}
    url = loc.get("landing_page_url") or (work.get("open_access") or {}).get("oa_url")
    if not url and doi:
        url = f"https://doi.org/{doi}"

    return {
        "id": wid,
        "title": work.get("title") or "(untitled)",
        "doi": doi,
        "url": url or "",
        "year": work.get("publication_year"),
        "venue": venue,
        "publisher": publisher,
        "abstract": reconstruct_abstract(work.get("abstract_inverted_index")) or "",
        "cited_by_count": work.get("cited_by_count", 0),
        "authorships": authorships,
        "institutions": institutions,
        "topics": topics,
        "seed_doi": seed_doi,
        "hop": hop,
        # OpenAlex ids of the works this one cites -- used to cross-reference resources
        "references": [bare_id(r) for r in (work.get("referenced_works") or []) if r],
    }


def humanize_bib_stem(stem):
    """'art_historical_grounding' -> 'Art Historical Grounding' -- used for a
    paper's `origin:` frontmatter field."""
    return " ".join(w.capitalize() for w in stem.replace("-", "_").split("_") if w)


def origin_tags_yaml(rec):
    """`tags:` frontmatter from a note's origin (its seed .bib / library topic):
    "Generative Cinema" -> "topic/generative-cinema" ([notes] tag_prefix; "" = off),
    so Obsidian can filter and color the graph by topic."""
    prefix = CFG.tag_prefix
    if not prefix:
        return ""
    tags = [f"{prefix}/" + re.sub(r"[^\w]+", "-", o.lower()).strip("-") for o in rec.get("origin") or []]
    return yaml_list("tags", list(dict.fromkeys(t for t in tags if not t.endswith("/"))))


def add_bib_origin(rec, bib_stems):
    """Record the .bib file(s) a paper's seed came from as rec["origin"]
    (humanized names, e.g. "Media Theory") -- a plain frontmatter field, not
    a topic, so it doesn't join the topics graph or get its own note file."""
    if not bib_stems:
        return
    origin = rec.setdefault("origin", [])
    for stem in bib_stems:
        label = humanize_bib_stem(stem)
        if label not in origin:
            origin.append(label)


def link_topics(state, rec, wid, used_names):
    for t in rec["topics"]:
        tid = t["id"]
        trec = state["topics"].get(tid)
        if trec is None:
            trec = {"id": tid, "name": t["name"], "papers": []}
            state["topics"][tid] = trec
            assign_note_name(trec, "topic", used_names)
        if wid not in trec["papers"]:
            trec["papers"].append(wid)


def register_work(state, work, seed_doi, hop, seed_wid, parent_wid, used_names, bib_stems=None):
    rec = extract_work_record(work, seed_doi, hop)
    wid = rec["id"]
    if not wid:
        return None
    if wid in state["papers"]:
        # Already discovered (e.g. via another seed) -- still pick up any new
        # bib-file origin tag, even though the paper's own note is
        # write-once and won't retroactively show it.
        existing = state["papers"][wid]
        add_bib_origin(existing, bib_stems)
        link_topics(state, existing, wid, used_names)
        return wid

    add_bib_origin(rec, bib_stems)

    rec["seed_wid"] = seed_wid if seed_wid is not None else wid
    rec["parent_wid"] = parent_wid
    state["papers"][wid] = rec
    assign_note_name(rec, "paper", used_names)

    for a in rec["authorships"]:
        aid = a["id"]
        arec = state["authors"].get(aid)
        if arec is None:
            arec = {"id": aid, "name": a["name"], "papers": [], "institutions": []}
            state["authors"][aid] = arec
        if wid not in arec["papers"]:
            arec["papers"].append(wid)

        for iid in a["institutions"]:
            irec = state["institutions"].get(iid)
            if irec is None:
                irec = {"id": iid, "name": rec["institutions"][iid], "papers": [], "authors": []}
                state["institutions"][iid] = irec
                assign_note_name(irec, "institution", used_names)
            if wid not in irec["papers"]:
                irec["papers"].append(wid)
            if aid not in irec["authors"]:
                irec["authors"].append(aid)
            if iid not in arec["institutions"]:
                arec["institutions"].append(iid)

    link_topics(state, rec, wid, used_names)

    return wid


def register_stub(state, stub, bib_stems, used_names):
    """Like register_work(), but for a stub (see build_stub_record()) --
    there's no institutions/authors/topics linking to do, just a note-name
    assignment and origin bookkeeping."""
    stub_id = STUB_PREFIX + stub["key"]
    if stub_id in state["stubs"]:
        add_bib_origin(state["stubs"][stub_id], bib_stems)
        return stub_id
    rec = dict(stub, id=stub_id)
    add_bib_origin(rec, bib_stems)
    state["stubs"][stub_id] = rec
    assign_note_name(rec, "paper", used_names)
    return stub_id


def register_resource(state, rec_in, bib_stems, used_names, lookup):
    """Create (once) the state record for a resource -- an entry that isn't a
    scholarly work. `lookup`: if the resource has a DOI, ask OpenAlex (free
    single-work lookup) for its id, solely so papers whose reference lists
    include it can be cross-referenced; nothing is snowballed."""
    rid = RESOURCE_PREFIX + rec_in["key"]
    if rid in state["resources"]:
        add_bib_origin(state["resources"][rid], bib_stems)
        return rid
    rec = dict(rec_in, id=rid, papers=[])
    add_bib_origin(rec, bib_stems)
    if lookup and rec["doi"]:
        work = fetch_work(rec["doi"])
        rec["openalex_id"] = bare_id(work.get("id")) if work else None
        time.sleep(0.1)
    state["resources"][rid] = rec
    assign_note_name(rec, "paper", used_names)   # shares the paper name namespace
    return rid


def resolve_mention(ref, key_to_ref, state):
    """A `% mentioned-in:` token (bib key, DOI or OpenAlex id) -> the id of a
    paper/stub record in state, or None."""
    by_ref = {}
    for wid, p in state["papers"].items():
        by_ref[wid.lower()] = wid
        if p.get("doi"):
            by_ref[p["doi"].lower()] = wid
    if STUB_PREFIX + ref in state["stubs"]:
        return STUB_PREFIX + ref
    candidate = key_to_ref.get(ref, ref)
    return by_ref.get(normalize_doi(candidate).lower())


def link_resources(state, resource_records, key_to_ref):
    """Recompute every resource's `papers` list (the notes that mention it) from
    scratch, from two sources:
      * explicit: its entry's `% mentioned-in:` comment;
      * automatic: any paper whose OpenAlex reference list contains the
        resource's OpenAlex id (resources with a DOI only).
    Returns the number of unresolvable `mentioned-in` tokens (warned about)."""
    oa_to_res = {r["openalex_id"]: rid for rid, r in state["resources"].items() if r.get("openalex_id")}
    links = {rid: [] for rid in state["resources"]}
    unresolved = 0
    for rid, rec in state["resources"].items():
        key = rid[len(RESOURCE_PREFIX):]
        if key in resource_records:
            rec["mentioned_in_raw"] = resource_records[key]["mentioned_in_raw"]
        for ref in rec.get("mentioned_in_raw", []):
            target = resolve_mention(ref, key_to_ref, state)
            if target:
                links[rid].append(target)
            else:
                unresolved += 1
                print(f"    WARNING: {rid}: mentioned-in {ref!r} matches no paper in the vault", file=sys.stderr)
    for wid, p in state["papers"].items():
        for oa in p.get("references", []):
            if oa in oa_to_res:
                links[oa_to_res[oa]].append(wid)
    for rid, ids in links.items():
        state["resources"][rid]["papers"] = list(dict.fromkeys(ids))
    return unresolved


# ---------------------------------------------------------------------------
# Snowball
# ---------------------------------------------------------------------------

def process_seed(doi, bib_stems, state, used_names, n, cap, max_hop, title=None, author_surname=None):
    """max_hop caps how far the snowball expands (see TIER_MAX_HOP):
    0 = save the seed only, 1 = + hop1, 2 = + hop2 (the classic snowball),
    3 = + hop3 too.

    If `doi` 404s (most commonly: an arXiv-derived DOI guess for a paper
    OpenAlex actually indexed under its later venue's DOI instead) and a
    title is available, retries once via the same conservative
    resolve_by_title_author() fallback used for doi-less entries, rather
    than giving up outright."""
    print(f"Seed: {doi}  [{', '.join(bib_stems)}]  (tier hop-depth {max_hop})", file=sys.stderr)
    work = fetch_work(doi)
    if not work and title:
        print(f"    {doi} not found on OpenAlex, retrying via title/author search...", file=sys.stderr)
        work = resolve_by_title_author(title, author_surname)
        if work:
            print(f"    -> matched via title search: {work.get('title')!r} ({bare_id(work.get('id'))})",
                  file=sys.stderr)
    if not work:
        print("  ERROR: could not fetch seed work, skipping", file=sys.stderr)
        return None

    seed_wid = register_work(state, work, seed_doi=doi, hop=0, seed_wid=None, parent_wid=None,
                              used_names=used_names, bib_stems=bib_stems)
    seen_ids = {seed_wid}
    hop1_added, hop2_added = [], []
    hop2_count = hop3_count = 0

    if max_hop >= 1:
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        if not abstract:
            print("  NOTE: seed has no abstract on OpenAlex, can't expand -- saved as-is", file=sys.stderr)
        else:
            hop1_results = semantic_search(abstract, n)
            time.sleep(0.1)
            for w in hop1_results:
                if len(seen_ids) >= cap:
                    break
                wid = bare_id(w.get("id"))
                if not wid or wid in seen_ids:
                    continue
                seen_ids.add(wid)
                register_work(state, w, seed_doi=doi, hop=1, seed_wid=seed_wid, parent_wid=seed_wid,
                              used_names=used_names, bib_stems=bib_stems)
                hop1_added.append(w)

    if max_hop >= 2:
        for w in hop1_added:
            if len(seen_ids) >= cap:
                break
            h1_wid = bare_id(w.get("id"))
            h1_abstract = reconstruct_abstract(w.get("abstract_inverted_index"))
            if not h1_abstract:
                continue
            hop2_results = semantic_search(h1_abstract, n)
            time.sleep(0.1)
            for w2 in hop2_results:
                if len(seen_ids) >= cap:
                    break
                wid2 = bare_id(w2.get("id"))
                if not wid2 or wid2 in seen_ids:
                    continue
                seen_ids.add(wid2)
                register_work(state, w2, seed_doi=doi, hop=2, seed_wid=seed_wid, parent_wid=h1_wid,
                              used_names=used_names, bib_stems=bib_stems)
                hop2_added.append(w2)
                hop2_count += 1

    if max_hop >= 3:
        for w2 in hop2_added:
            if len(seen_ids) >= cap:
                break
            h2_wid = bare_id(w2.get("id"))
            h2_abstract = reconstruct_abstract(w2.get("abstract_inverted_index"))
            if not h2_abstract:
                continue
            hop3_results = semantic_search(h2_abstract, n)
            time.sleep(0.1)
            for w3 in hop3_results:
                if len(seen_ids) >= cap:
                    break
                wid3 = bare_id(w3.get("id"))
                if not wid3 or wid3 in seen_ids:
                    continue
                seen_ids.add(wid3)
                register_work(state, w3, seed_doi=doi, hop=3, seed_wid=seed_wid, parent_wid=h2_wid,
                              used_names=used_names, bib_stems=bib_stems)
                hop3_count += 1

    print(f"  -> {len(hop1_added)} hop1, {hop2_count} hop2, {hop3_count} hop3, "
          f"{len(seen_ids)} unique total (cap {cap})", file=sys.stderr)
    return {"seed_wid": seed_wid, "hop1": len(hop1_added), "hop2": hop2_count, "hop3": hop3_count,
            "total": len(seen_ids)}


# ---------------------------------------------------------------------------
# Note rendering
# ---------------------------------------------------------------------------

BIBTEX_KEY_STOPWORDS = {
    "a", "an", "the", "on", "of", "in", "for", "and", "to", "is", "are", "we", "you", "i",
    "this", "that", "these", "those", "should", "towards", "with", "from", "into", "as",
}


def bibtex_key(rec):
    """'Yedid Hoshen' + 2025 + 'We Should Chart an Atlas...' -> 'hoshen2025chart'.
    Not guaranteed unique across the vault -- it's a copy-paste convenience,
    not a database key -- so collisions are fine; Obsidian doesn't care."""
    surname = re.sub(r"[^a-zA-Z]", "", rec["authorships"][0]["name"].split()[-1]) if rec["authorships"] else ""
    year = str(rec["year"]) if rec["year"] is not None else "nd"
    words = re.sub(r"[^a-zA-Z0-9 ]", "", (rec["title"] or "")).lower().split()
    word = next((w for w in words if w not in BIBTEX_KEY_STOPWORDS), words[0] if words else "untitled")
    return f"{(surname or 'anon').lower()}{year}{word}"


def render_bibtex(rec):
    """Auto-generated (not copied verbatim from any source .bib -- most
    papers here were discovered via semantic search and never had one) from
    the paper's own OpenAlex-derived record, for copy-pasting into a
    reference manager."""
    fields = [f'  title = {{{rec["title"]}}}']
    if rec["authorships"]:
        fields.append(f'  author = {{{" and ".join(a["name"] for a in rec["authorships"])}}}')
    if rec["year"] is not None:
        fields.append(f'  year = {{{rec["year"]}}}')
    if rec.get("venue"):
        fields.append(f'  journal = {{{rec["venue"]}}}')
    if rec.get("publisher"):
        fields.append(f'  publisher = {{{rec["publisher"]}}}')
    if rec["doi"]:
        fields.append(f'  doi = {{{rec["doi"]}}}')
    if rec["url"]:
        fields.append(f'  url = {{{rec["url"]}}}')
    entry_type = "article" if rec.get("venue") else "misc"
    return f'@{entry_type}{{{bibtex_key(rec)},\n' + ",\n".join(fields) + "\n}"


def render_stub_bibtex(rec):
    """Like render_bibtex(), but from a stub's own .bib fields directly --
    there's no OpenAlex record to derive it from."""
    fields = [f'  title = {{{rec["title"]}}}']
    if rec.get("author"):
        fields.append(f'  author = {{{rec["author"]}}}')
    if rec.get("editor"):
        fields.append(f'  editor = {{{rec["editor"]}}}')
    if rec["year"] is not None:
        fields.append(f'  year = {{{rec["year"]}}}')
    if rec.get("venue"):
        fields.append(f'  journal = {{{rec["venue"]}}}')
    if rec.get("publisher"):
        fields.append(f'  publisher = {{{rec["publisher"]}}}')
    if rec.get("url"):
        fields.append(f'  url = {{{rec["url"]}}}')
    entry_type = "article" if rec.get("venue") else "misc"
    return f'@{entry_type}{{{rec["key"]},\n' + ",\n".join(fields) + "\n}"


def render_stub_note(rec):
    """A manual, OpenAlex-free note for an entry with no doi/arXiv id and no
    confident OpenAlex title/author match (see build_stub_record()) -- no
    abstract, no institutions/topics, no snowball expansion possible, just
    the .bib metadata preserved so the seed isn't silently dropped from the
    vault. `status: unresolved-stub` distinguishes it from a real,
    OpenAlex-enriched paper note in Obsidian queries. Layout: templates/stub.md."""
    esc = yaml_escape
    variables = {
        "title": esc(rec["title"]),
        "year": rec["year"] if rec["year"] is not None else "null",
        "venue": esc(rec.get("venue") or ""),
        "publisher": esc(rec.get("publisher") or ""),
        "authors_raw_yaml": f'authors_raw: "{esc(rec["author"])}"' if rec.get("author") else "",
        "editors_raw_yaml": f'editors_raw: "{esc(rec["editor"])}"' if rec.get("editor") else "",
        "origin_yaml": yaml_list("origin", [esc(o) for o in rec.get("origin") or []]),
        "tags_yaml": origin_tags_yaml(rec),
        "url": rec.get("url") or "",
        "tier": rec["tier"],
        "bibtex": render_stub_bibtex(rec),
        "links_section": f'## Links\n\n- {rec["url"]}' if rec.get("url") else "",
        "bib_note_section": f'## Bib note\n\n{rec["note"]}' if rec.get("note") else "",
    }
    return render(CFG, "stub.md", variables).rstrip("\n") + "\n"


def render_paper_note(rec, state):
    """Layout: templates/paper.md (see templates/README.md for variables)."""
    esc = yaml_escape
    parent_rec = state["papers"].get(rec.get("parent_wid")) if rec.get("parent_wid") else None

    source_section = ""
    if rec["url"] and CFG.embed_iframe:
        source_section = (
            "## Source\n\n"
            f'<iframe src="{rec["url"]}" width="100%" height="640" '
            'style="border:1px solid var(--background-modifier-border);"></iframe>\n\n'
            "Some publisher pages refuse to load in an iframe (X-Frame-Options/CSP) -- "
            f'if blank, use the link instead: [{rec["url"]}]({rec["url"]})')

    links = []
    if parent_rec:
        links.append(f'- Antecedent: [[{parent_rec["note_name"]}]]')
    if rec["hop"] >= 2:
        seed_rec = state["papers"].get(rec["seed_wid"])
        if seed_rec:
            links.append(f'- Root seed: [[{seed_rec["note_name"]}]]')
    if rec["doi"]:
        links.append(f'- DOI: https://doi.org/{rec["doi"]}')
    links.append(f'- OpenAlex: https://openalex.org/{rec["id"]}')

    variables = {
        "title": esc(rec["title"]),
        "doi": rec["doi"],
        "openalex_id": rec["id"],
        "year": rec["year"] if rec["year"] is not None else "null",
        "venue": esc(rec["venue"]),
        "publisher": esc(rec.get("publisher", "")),
        "authors_yaml": yaml_list("authors", [esc(a["name"]) for a in rec["authorships"]]),
        "institutions_yaml": yaml_list(
            "institutions", [f'[[{state["institutions"][i]["note_name"]}]]' for i in rec["institutions"]]),
        "topics_yaml": yaml_list(
            "topics", [f'[[{state["topics"][t["id"]]["note_name"]}]]' for t in rec["topics"]]),
        "origin_yaml": yaml_list("origin", [esc(o) for o in rec.get("origin") or []]),
        "tags_yaml": origin_tags_yaml(rec),
        "url": rec["url"],
        "seed_doi": rec["seed_doi"],
        "antecedent_yaml": f'antecedent: "[[{parent_rec["note_name"]}]]"' if parent_rec else "",
        "hop": rec["hop"],
        "cited_by_count": rec.get("cited_by_count", 0),
        "abstract": rec["abstract"] or "(no abstract available)",
        "source_section": source_section,
        "links": "\n".join(links),
        "bibtex": render_bibtex(rec),
    }
    return render(CFG, "paper.md", variables).rstrip("\n") + "\n"


def render_resource_note(rec, state):
    """Layout: templates/resource.md. The "Mentioned in" list lives in the
    auto block (kept current on every run); papers get the reverse link via
    Obsidian's backlinks, since paper notes are write-once."""
    esc = yaml_escape
    variables = {
        "title": esc(rec["title"]),
        "resource_type": rec["resource_type"],
        "year": rec["year"] if rec["year"] is not None else "null",
        "date": esc(rec.get("date") or ""),
        "venue": esc(rec.get("venue") or ""),
        "publisher": esc(rec.get("publisher") or ""),
        "doi": rec.get("doi") or "",
        "url": rec.get("url") or "",
        "urldate": esc(rec.get("urldate") or ""),
        "authors_raw_yaml": f'authors_raw: "{esc(rec["author"])}"' if rec.get("author") else "",
        "editors_raw_yaml": f'editors_raw: "{esc(rec["editor"])}"' if rec.get("editor") else "",
        "origin_yaml": yaml_list("origin", [esc(o) for o in rec.get("origin") or []]),
        "tags_yaml": origin_tags_yaml(rec),
        "links_section": f'## Links\n\n- {rec["url"]}' if rec.get("url") else "",
        "bib_note_section": f'## Bib note\n\n{rec["note"]}' if rec.get("note") else "",
        "bibtex": "\n".join(l for l in rec["bibtex"].split("\n") if not l.lstrip().startswith("%")),
        "auto_block": render_auto_block("resource", rec, state),
    }
    return render(CFG, "resource.md", variables).rstrip("\n") + "\n"


def write_resource_notes(state):
    """New resource -> full note. Existing note -> only its auto block is
    refreshed (hand-written content untouched)."""
    CFG.resources_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for rec in state["resources"].values():
        path = CFG.resources_dir / f'{rec["note_name"]}.md'
        if not path.exists():
            path.write_text(render_resource_note(rec, state), encoding="utf-8")
            written += 1
            continue
        text = path.read_text(encoding="utf-8")
        if AUTO_BEGIN not in text or AUTO_END not in text:
            continue  # hand-made note without markers: leave alone
        pre, _, rest = text.partition(AUTO_BEGIN)
        _, _, post = rest.partition(AUTO_END)
        new_text = pre + render_auto_block("resource", rec, state) + post
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            written += 1
    return written


def render_auto_block(kind, rec, state):
    lines = [AUTO_BEGIN]

    lines.append("## Mentioned in" if kind == "resource" else "## Papers")
    for wid in rec["papers"]:
        p = state["papers"].get(wid) or state["stubs"].get(wid)
        if p:
            lines.append(f'- [[{p["note_name"]}]]')
    lines.append("")

    if kind == "institution":
        lines.append("## Authors")
        for aid in rec["authors"]:
            arec = state["authors"].get(aid)
            if arec:
                lines.append(f'- {arec["name"]}')
        lines.append("")

    if kind == "institution":
        topic_ids = []
        for wid in rec["papers"]:
            p = state["papers"].get(wid)
            if not p:
                continue
            for t in p["topics"]:
                if t["id"] not in topic_ids:
                    topic_ids.append(t["id"])
        lines.append("## Topics")
        for tid in topic_ids:
            trec = state["topics"].get(tid)
            if trec:
                lines.append(f'- [[{trec["note_name"]}]]')
        lines.append("")

    lines.append(AUTO_END)
    return "\n".join(lines)


def write_entity_note(path, kind, rec, state):
    """Returns True if it actually wrote path (new file, or auto-block
    content changed), False if there was nothing to do -- so callers that
    invoke this far more often than once per run (see write_all_notes()) can
    still report an accurate "wrote N notes" count."""
    auto_block = render_auto_block(kind, rec, state)
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if AUTO_BEGIN not in text or AUTO_END not in text:
            print(f"    WARNING: {path} missing auto-markers, leaving untouched", file=sys.stderr)
            return False
        pre, _, rest = text.partition(AUTO_BEGIN)
        _, _, post = rest.partition(AUTO_END)
        new_text = pre + auto_block + post
        if new_text == text:
            return False  # nothing changed for this institution/topic -- skip the write
    else:
        new_text = render(CFG, f"{kind}.md", {
            "name": yaml_escape(rec["name"]), "openalex_id": rec["id"], "auto_block": auto_block,
        }).rstrip("\n") + "\n"
    path.write_text(new_text, encoding="utf-8")
    return True


def paper_path(rec):
    year_dir = str(rec["year"]) if rec["year"] is not None else "unknown"
    return PAPERS_DIR / year_dir / f'{rec["note_name"]}.md'


def write_all_notes(state):
    for d in (PAPERS_DIR, INSTITUTIONS_DIR, TOPICS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    written = {"papers": 0, "institutions": 0, "topics": 0, "stubs": 0}

    for rec in state["papers"].values():
        path = paper_path(rec)
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_paper_note(rec, state), encoding="utf-8")
        written["papers"] += 1

    for rec in state.get("stubs", {}).values():
        path = paper_path(rec)
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_stub_note(rec), encoding="utf-8")
        written["stubs"] += 1

    for kind, bucket, dirpath in (
        ("institution", state["institutions"], INSTITUTIONS_DIR),
        ("topic", state["topics"], TOPICS_DIR),
    ):
        for rec in bucket.values():
            if write_entity_note(dirpath / f'{rec["note_name"]}.md', kind, rec, state):
                written[kind + "s"] += 1

    return written


# ---------------------------------------------------------------------------
# State I/O
# ---------------------------------------------------------------------------

def load_state():
    if STATE_JSON.exists():
        state = json.loads(STATE_JSON.read_text(encoding="utf-8"))
    else:
        state = {"papers": {}, "authors": {}, "institutions": {}, "topics": {}}
    state.setdefault("resources", {})  # non-scholarly items -- see register_resource()
    state.setdefault("stubs", {})  # entries with no OpenAlex match -- see register_stub()
    return state


def save_state(state):
    STATE_JSON.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def load_processed_seeds():
    if not SEEDS_PROCESSED_CSV.exists():
        return {}
    with open(SEEDS_PROCESSED_CSV, encoding="utf-8") as f:
        return {r["doi"]: r for r in csv.DictReader(f)}


def append_processed_seed(row):
    exists = SEEDS_PROCESSED_CSV.exists()
    with open(SEEDS_PROCESSED_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["doi", "title", "hop1_count", "hop2_count", "total_unique", "processed_at"])
        if not exists:
            w.writeheader()
        w.writerow(row)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def discover_seed_dois(bib_paths, default_tier, title_cache, allow_lookup):
    """Scan the given seed .bib files (CFG.seed_bib_paths()) and return (bib_paths, ordered seed
    DOI list, {doi: [bib filename stems that listed it]}, {doi: tier},
    {doi: (title, author_surname)}, {stub key: build_stub_record() dict},
    {stub key: [bib filename stems]}, a title/author-lookup stats dict). A
    DOI (or stub key) appearing in more than one .bib file collects every
    one of those filenames, and takes the lowest (most expansive) of the
    tiers given to it -- if any bib file calls it tier 1, it gets the full
    snowball (irrelevant for a stub, which never snowballs, but kept
    consistent with how a real seed's tier is resolved)."""
    seed_dois, doi_to_bibs, doi_tier, doi_meta = [], {}, {}, {}
    stub_records, stub_to_bibs = {}, {}
    resource_records, resource_to_bibs, key_to_ref = {}, {}, {}
    stats = {"doi": 0, "resolved": 0, "unresolved": 0, "not_yet_looked_up": 0, "resource": 0}
    for bib_path in bib_paths:
        seeds, stubs, resources = parse_seed_entries(bib_path, default_tier, title_cache, allow_lookup, stats)
        for res in resources:
            stems = resource_to_bibs.setdefault(res["key"], [])
            if bib_path.stem not in stems:
                stems.append(bib_path.stem)
            if res["key"] in resource_records:   # same key in several .bib files: merge mentions
                res["mentioned_in_raw"] = sorted(set(res["mentioned_in_raw"]) |
                                                 set(resource_records[res["key"]]["mentioned_in_raw"]))
            resource_records[res["key"]] = res
        for doi, tier, title, author_surname, bib_key in seeds:
            if bib_key:
                key_to_ref[bib_key] = doi
            stems = doi_to_bibs.setdefault(doi, [])
            if doi not in seed_dois:
                seed_dois.append(doi)
            if bib_path.stem not in stems:
                stems.append(bib_path.stem)
            doi_tier[doi] = min(tier, doi_tier.get(doi, tier))
            if doi not in doi_meta:
                doi_meta[doi] = (title, author_surname)
        for stub in stubs:
            key = stub["key"]
            stems = stub_to_bibs.setdefault(key, [])
            if bib_path.stem not in stems:
                stems.append(bib_path.stem)
            if key in stub_records:
                stub["tier"] = min(stub["tier"], stub_records[key]["tier"])
            stub_records[key] = stub
    return (bib_paths, seed_dois, doi_to_bibs, doi_tier, doi_meta, stub_records, stub_to_bibs, stats,
            resource_records, resource_to_bibs, key_to_ref)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_project_arg(parser)
    parser.add_argument("--bib-dir", default=str(BIB_DIR),
                         help="Directory of seed .bib files, all of them processed (default: project bib_dir)")
    parser.add_argument("--topic", action="append", default=[], metavar="TOPIC",
                         help="Also seed from this library topic for this run only (repeatable); "
                              "`snowvault add TOPIC` makes it permanent")
    parser.add_argument("--n", type=int, default=CFG.results_per_search, help="Results per semantic-search call (default from config, 5)")
    parser.add_argument("--cap", type=int, default=CFG.cap_per_seed,
                         help="Max unique papers per seed, seed+hop1+hop2+hop3 combined (default 40)")
    parser.add_argument("--force", action="store_true", help="Reprocess seeds even if already marked processed")
    parser.add_argument("--default-tier", type=int, choices=[1, 2, 3], default=DEFAULT_TIER,
                         help="Tier for entries with no '%% tier: N' comment (default 3 -- save only, "
                              "no semantic search)")
    parser.add_argument("--dry-run", action="store_true",
                         help="Show which seeds would run, without calling the API or writing files")
    args = parser.parse_args()

    if not OPENALEX_API_KEY:
        print(f"ERROR: no OpenAlex API key found. Set OPENALEX_API_KEY or put it in {API_KEY_FILE}",
              file=sys.stderr)
        sys.exit(1)

    bib_paths = CFG.seed_bib_paths(args.bib_dir, args.topic)
    topics = list(dict.fromkeys([*CFG.topics, *args.topic]))
    where = f"{Path(args.bib_dir)}" + (f" + topic(s) {', '.join(topics)}" if topics else "")

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state = load_state()
    title_cache = state.setdefault("title_lookups", {})

    (bib_paths, seed_dois, doi_to_bibs, doi_tier, doi_meta, stub_records, stub_to_bibs, lookup_stats,
     resource_records, resource_to_bibs, key_to_ref) = \
        discover_seed_dois(bib_paths, args.default_tier, title_cache, allow_lookup=not args.dry_run)
    if not args.dry_run:
        save_state(state)  # persist any new title/author lookups even if nothing else runs below

    if not bib_paths:
        print(f"No seed .bib files found ({where}). Nothing to do.")
        return
    if not seed_dois and not stub_records and not resource_records:
        print(f"No DOIs found across {len(bib_paths)} .bib file(s) ({where}). Nothing to do.")
        return

    if lookup_stats["resolved"] or lookup_stats["unresolved"] or lookup_stats["not_yet_looked_up"]:
        print(f"Title/author fallback (entries with no doi=/arXiv field): "
              f"{lookup_stats['resolved']} resolved, {lookup_stats['unresolved']} no confident match "
              f"({len(stub_records)} of those get a manual stub note instead of being dropped), "
              f"{lookup_stats['not_yet_looked_up']} not yet looked up (dry-run).", file=sys.stderr)

    processed = load_processed_seeds()
    targets = seed_dois if args.force else [d for d in seed_dois if d not in processed]
    stub_targets = list(stub_records) if args.force else [
        k for k in stub_records if (STUB_PREFIX + k) not in processed]
    resource_targets = list(resource_records) if args.force else [
        k for k in resource_records if (RESOURCE_PREFIX + k) not in processed]
    print(f"{len(seed_dois)} seed DOI(s) + {len(stub_records)} stub(s) + {len(resource_records)} resource(s) "
          f"across {len(bib_paths)} .bib file(s) ({where}); to process: {len(targets)} seed(s), "
          f"{len(stub_targets)} stub(s), {len(resource_targets)} new resource(s) "
          f"(untagged entries default to tier {args.default_tier}).", file=sys.stderr)
    if not targets and not stub_targets and not resource_targets:
        print("All seeds already processed (use --force to reprocess); refreshing resource cross-references.",
              file=sys.stderr)

    if args.dry_run:
        for d in targets:
            print(f"  would process: {d}  tier {doi_tier[d]}  [{', '.join(doi_to_bibs[d])}]")
        for k in stub_targets:
            stub = stub_records[k]
            print(f"  would create stub note: {stub['title']!r}  tier {stub['tier']}  "
                  f"[{', '.join(stub_to_bibs[k])}]")
        for k in resource_targets:
            r = resource_records[k]
            print(f"  would create resource note: {r['title']!r}  ({r['resource_type']})  "
                  f"[{', '.join(resource_to_bibs[k])}]")
        return

    used_names = {}
    for kind, bucket in (("paper", state["papers"]), ("paper", state["stubs"]),
                         ("paper", state["resources"]),
                         ("institution", state["institutions"]), ("topic", state["topics"])):
        for rec in bucket.values():
            if "note_name" in rec:
                used_names[(kind, rec["note_name"])] = rec["id"]

    total_written = {"papers": 0, "institutions": 0, "topics": 0, "stubs": 0}
    for doi in targets:
        max_hop = TIER_MAX_HOP[doi_tier[doi]]
        title, author_surname = doi_meta.get(doi, (None, None))
        result = process_seed(doi, doi_to_bibs[doi], state, used_names, args.n, args.cap, max_hop,
                               title=title, author_surname=author_surname)
        save_state(state)
        if result:
            seed_rec = state["papers"][result["seed_wid"]]
            append_processed_seed({
                "doi": doi,
                "title": seed_rec["title"],
                "hop1_count": result["hop1"],
                "hop2_count": result["hop2"],
                "total_unique": result["total"],
                "processed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
        # Write notes after every seed, not just at the very end -- so an
        # interrupted run (timeout, network hang, Ctrl+C) never leaves
        # papers/institutions/topics cross-linked into other notes' "##
        # Papers" lists without an actual .md file of their own having been
        # written yet. write_all_notes() is cheap to call repeatedly since
        # it skips any path that already exists.
        written = write_all_notes(state)
        for k in total_written:
            total_written[k] += written[k]

    # Stubs need no network call, so no per-item resiliency concern -- but
    # write_all_notes() is called after each anyway, for the same "never
    # leave state ahead of the notes on disk" reason as above.
    for key in stub_targets:
        register_stub(state, stub_records[key], stub_to_bibs[key], used_names)
        save_state(state)
        append_processed_seed({
            "doi": STUB_PREFIX + key,
            "title": stub_records[key]["title"],
            "hop1_count": 0,
            "hop2_count": 0,
            "total_unique": 1,
            "processed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        written = write_all_notes(state)
        for k in total_written:
            total_written[k] += written[k]

    # Resources: registered once (ledger-gated, so a deleted resource note isn't
    # silently recreated), then cross-references are recomputed for ALL of them
    # on every run -- papers discovered by this run may cite an older resource.
    for key in resource_targets:
        register_resource(state, resource_records[key], resource_to_bibs[key], used_names,
                          lookup=CFG.resource_lookup_doi)
        append_processed_seed({
            "doi": RESOURCE_PREFIX + key,
            "title": resource_records[key]["title"],
            "hop1_count": 0, "hop2_count": 0, "total_unique": 1,
            "processed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    link_resources(state, resource_records, key_to_ref)
    save_state(state)
    resources_written = write_resource_notes(state)

    print(f"\nDone. Wrote {total_written['papers']} new paper notes, "
          f"{total_written['institutions']} institution notes, {total_written['topics']} topic notes, "
          f"{total_written['stubs']} stub notes (no OpenAlex match), "
          f"{resources_written} resource note(s) written/updated.", file=sys.stderr)


if __name__ == "__main__":
    main()
