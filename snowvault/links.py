#!/usr/bin/env python3
"""
File the links in the library's inbox (<library>/links.txt) into topic .bib files.

    snowvault links              process the inbox
    snowvault links URL... --topic T[,T2]   file these URLs directly (no inbox)
    snowvault links URL... --dry-run        just show what they resolve to
    snowvault links --dry-run    resolve and show what would be written; change nothing
    snowvault links --new-topics create topic files for unknown [topic] headings
    snowvault links --file F     use another inbox file

Inbox format (one inbox for all topics):

    # comment
    [generative-cinema]                     topic id = <library>/<id>.bib
    https://example.org/article
    https://paywalled.example/x | Title | Author | 2024-05-01
    [topic-a, topic-b]                      file the same entry in several topics

How a link is resolved:
  * DOI in the URL (doi.org, publisher /doi/ paths) or an arXiv link: BibTeX from
    doi.org content negotiation -> a scholarly work that snowball can expand from.
  * YouTube, Vimeo, Reddit, X/Twitter, TikTok, SoundCloud: their oEmbed endpoint
    (works where the page itself blocks scripts) -> a @misc resource.
  * any other page: its own metadata (citation_* / OpenGraph / JSON-LD tags). A
    citation_doi there is followed as above; citation_title without DOI gives an
    @article/@inproceedings; everything else becomes a @misc resource.
  * already in the library (same URL or DOI): not added again, only copied into
    topics it isn't in yet.
Handled links are removed from the inbox; failed links, links without a heading
and unknown topics (without --new-topics) stay, with the reason printed. A
blocked or generic page ("Just a moment...", a bare site name) counts as failed,
never as metadata. In direct mode, failed URLs are added to the inbox under
their topic heading so nothing is lost.
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import library_dir  # noqa: E402

UA = "Mozilla/5.0 (X11; Linux x86_64) snowvault-links"
TIMEOUT = 20
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
TRACKING = re.compile(r"^(utm_\w+|ref|ref_src|fbclid|gclid|mc_cid|mc_eid|igshid|si|share|source)$", re.I)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s?#&\"'<>]+)", re.I)
ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
HEADING_RE = re.compile(r"^\[([^\]]+)\]\s*$")
KEEP_FIELDS = ["author", "editor", "title", "journal", "booktitle", "howpublished", "volume", "number",
               "pages", "year", "month", "publisher", "address", "doi", "eprint", "archiveprefix",
               "url", "urldate", "note"]
STOPWORDS = set("a an the of on in for and or to with from by at as is are be how what why when "
                "der die das ein eine und".split())


# ---------------------------------------------------------------- bib parsing

def bib_entries(text):
    """[(type, key, start, end)] for every @type{key, ...} with balanced braces."""
    out = []
    for m in re.finditer(r"^\s*@(\w+)\s*\{\s*([^,\s]+)\s*,", text, re.M):
        if m.group(1).lower() in ("comment", "string", "preamble"):
            continue
        depth, i = 0, text.index("{", m.start())
        for j in range(i, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    out.append((m.group(1).lower(), m.group(2), m.start(), j + 1))
                    break
    return out


def bib_fields(entry):
    """{field: raw value without outer braces/quotes} of one entry."""
    body = entry[entry.index(",") + 1: entry.rindex("}")]
    fields, i = {}, 0
    while True:
        m = re.compile(r"\s*,?\s*([A-Za-z][\w-]*)\s*=\s*").match(body, i)
        if not m:
            break
        name, i = m.group(1).lower(), m.end()
        if i < len(body) and body[i] == "{":
            depth, j = 0, i
            while j < len(body):
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                if depth == 0:
                    break
                j += 1
            val, i = body[i + 1:j], j + 1
        elif i < len(body) and body[i] == '"':
            j = body.index('"', i + 1)
            val, i = body[i + 1:j], j + 1
        else:
            j = i
            while j < len(body) and body[j] not in ",}\n":
                j += 1
            val, i = body[i:j].strip(), j
        fields[name] = val.strip()
    return fields


def norm_url(u):
    p = urllib.parse.urlsplit(u.strip())
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k)]
    return urllib.parse.urlunsplit((p.scheme or "https", p.netloc, p.path, urllib.parse.urlencode(q), ""))


def url_id(u):
    p = urllib.parse.urlsplit(u)
    host = p.netloc.lower().removeprefix("www.")
    return host + p.path.rstrip("/") + ("?" + p.query if p.query else "")


class Library:
    """Index of every entry in the library, for dedupe and unique keys."""

    def __init__(self, root):
        self.root = root
        self.keys, self.by_url, self.by_doi, self.in_topic = set(), {}, {}, {}
        for f in sorted(root.glob("*.bib")):
            text = f.read_text(encoding="utf-8", errors="replace")
            for _, key, a, b in bib_entries(text):
                self.add(f.stem, key, text[a:b].strip())

    def add(self, topic, key, entry):
        self.keys.add(key)
        self.in_topic.setdefault(key, set()).add(topic)
        flds = bib_fields(entry)
        if flds.get("url"):
            self.by_url.setdefault(url_id(norm_url(flds["url"])), (key, entry))
        if flds.get("doi"):
            self.by_doi.setdefault(flds["doi"].lower(), (key, entry))

    def find(self, url, doi):
        return (self.by_doi.get(doi.lower()) if doi else None) or self.by_url.get(url_id(url))

    def unique_key(self, base):
        key, n = base, 0
        while key in self.keys:
            n += 1
            key = base + chr(ord("a") + n)
        return key


# ---------------------------------------------------------------- fetching

def http_get(url, accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.8", limit=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Language": "en,de;q=0.8"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        raw = r.read(limit)
        charset = r.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace"), r.geturl()


def doi_bibtex(doi):
    text, _ = http_get(f"https://doi.org/{urllib.parse.quote(doi, safe='/')}", accept="application/x-bibtex")
    if not text.lstrip().startswith("@"):
        raise ValueError("doi.org returned no BibTeX")
    return text


class MetaParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.title, self.jsonld = {}, "", []
        self._in_title = self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            name = (a.get("name") or a.get("property") or a.get("itemprop") or "").lower()
            if name and a.get("content"):
                self.meta.setdefault(name, []).append(html.unescape(a["content"]).strip())
        elif tag == "title":
            self._in_title = True
        elif tag == "script" and "ld+json" in a.get("type", ""):
            self._in_ld = True
            self.jsonld.append("")

    def handle_endtag(self, tag):
        self._in_title = self._in_title and tag != "title"
        self._in_ld = self._in_ld and tag != "script"

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_ld:
            self.jsonld[-1] += data


def jsonld_article(blobs):
    """First JSON-LD object that looks like a page/article/work."""
    def walk(o):
        if isinstance(o, list):
            for x in o:
                yield from walk(x)
        elif isinstance(o, dict):
            yield o
            yield from walk(o.get("@graph", []))
    for b in blobs:
        try:
            data = json.loads(b)
        except ValueError:
            continue
        for o in walk(data):
            if o.get("headline") or (o.get("name") and o.get("datePublished")):
                return o
    return {}


def ld_names(v):
    if isinstance(v, list):
        return [n for x in v for n in ld_names(x)]
    if isinstance(v, dict):
        return [v["name"]] if isinstance(v.get("name"), str) else []
    return [v] if isinstance(v, str) else []


# ---------------------------------------------------------------- formatting

def ascii_slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tex(s):
    """Plain text -> BibTeX value: escape specials, brace-protect acronyms/camelcase."""
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"([&%#_$])", r"\\\1", s)
    s = re.sub(r"(?<![\w{])([A-Za-z]*[A-Z][a-z]*[A-Z][\w]*)", r"{\1}", s)   # AI, LoRA, iPhone, GPT-4
    return s.replace("’", "'").replace("“", "``").replace("”", "''")


def person(name):
    """'First Last' / 'Last, First' -> 'Last, First'."""
    name = re.sub(r"\s+", " ", name).strip()
    if "," in name or " " not in name:
        return name
    first, last = name.rsplit(" ", 1)
    return f"{last}, {first}"


def first_surname(author_field):
    a = author_field.split(" and ")[0].strip("{} ")
    return a.split(",")[0] if "," in a else a.split(" ")[-1]


def make_key(lib, author, year, title, fallback):
    who = ascii_slug(first_surname(author)) if author else ""
    word = next((w for w in (ascii_slug(x) for x in re.findall(r"[^\W\d_]+", title or "")) if w and w not in STOPWORDS), "")
    return lib.unique_key(f"{who or ascii_slug(fallback) or 'web'}{year or ''}{word}")


def parse_date(s):
    m = re.search(r"(\d{4})(?:-(\d{1,2}))?", s or "")
    if not m:
        return None, None
    month = int(m.group(2)) if m.group(2) else None
    return m.group(1), MONTHS[month - 1] if month and 1 <= month <= 12 else None


def render_entry(etype, key, fields):
    names = [f for f in KEEP_FIELDS if fields.get(f)]
    w = max(len(n) for n in names)
    lines = [f"@{etype}{{{key},"]
    for n in names:
        v = fields[n]
        val = v if n == "month" and v in MONTHS else f"{{{v}}}"
        lines.append(f"  {n:<{w}} = {val},")
    return "\n".join(lines) + "\n}"


# ---------------------------------------------------------------- resolving

def from_doi(lib, doi, url):
    raw = doi_bibtex(doi)
    etype, _, a, b = bib_entries(raw)[0]
    f = bib_fields(raw[a:b])
    f["doi"] = f.get("doi") or doi
    f["url"] = url if "doi.org" not in url else f.get("url", "")
    if f.get("month", "").lower()[:3] in MONTHS:
        f["month"] = f["month"].lower()[:3]
    key = make_key(lib, f.get("author", ""), f.get("year"), re.sub(r"[{}]", "", f.get("title", "")), "")
    return etype, key, f


OEMBED = [   # (host regex, endpoint taking the URL)
    (r"(^|\.)(youtube\.com|youtu\.be)$", "https://www.youtube.com/oembed?format=json&url={}"),
    (r"(^|\.)vimeo\.com$", "https://vimeo.com/api/oembed.json?url={}"),
    (r"(^|\.)reddit\.com$", "https://www.reddit.com/oembed?url={}"),
    (r"(^|\.)(twitter\.com|x\.com)$", "https://publish.twitter.com/oembed?omit_script=1&url={}"),
    (r"(^|\.)tiktok\.com$", "https://www.tiktok.com/oembed?url={}"),
    (r"(^|\.)soundcloud\.com$", "https://soundcloud.com/oembed?format=json&url={}"),
]
MONTH_NAMES = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                            "august", "september", "october", "november", "december"], 1)}
JUNK_TITLES = re.compile(r"just a moment|access denied|attention required|are you a robot|verify you are|"
                         r"captcha|log ?in|sign ?in|page not found|404|403|forbidden|blocked|"
                         r"enable javascript|^(home|untitled|loading\.*)$", re.I)


def looks_generic(title, site, host):
    """A block page or a bare site name, not the page's real title."""
    t = re.sub(r"\W+", "", (title or "").lower())
    names = {re.sub(r"\W+", "", x.lower()) for x in (site, host, host.split(".")[0],
                                                      host.rsplit(".", 2)[-2] if host.count(".") else host) if x}
    return not t or t in names or bool(JUNK_TITLES.search(title or ""))


def from_oembed(lib, url, endpoint):
    data = json.loads(http_get(endpoint.format(urllib.parse.quote(url, safe="")), accept="application/json")[0])
    snippet = html.unescape(re.sub(r"<[^>]+>", " ", data.get("html", "")))
    title = data.get("title") or ""
    if not title:   # reddit/X: title is the first link text / the tweet text in the embed html
        m = re.search(r"<a [^>]*>([^<]{3,})</a>", data.get("html", ""))
        title = html.unescape(m.group(1)) if m else ""
        if not m or "twitter" in endpoint:
            p = re.search(r"<p[^>]*>(.*?)</p>", data.get("html", ""), re.S)
            title = html.unescape(re.sub(r"<[^>]+>", "", p.group(1))).strip() if p else title
            title = title[:120] + ("..." if len(title) > 120 else "")
    host = urllib.parse.urlsplit(url).netloc.removeprefix("www.")
    site = data.get("provider_name") or host
    sub = re.search(r"reddit\.com/(r/[^/]+)", url)
    if sub:
        site = f"Reddit, {sub.group(1)}"
    if looks_generic(title, data.get("provider_name", ""), host):
        raise ValueError("oEmbed gave no usable title")
    d = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                  r"\s+(\d{1,2}),\s+(\d{4})", snippet)
    year, month = (d.group(3), MONTHS[MONTH_NAMES[d.group(1).lower()] - 1]) if d else (None, None)
    author = data.get("author_name")
    # channel names / handles: keep verbatim (braced), never flip into "Surname, First"
    f = {"title": tex(title), "author": f"{{{tex(author or site)}}}",
         "howpublished": tex(site), "year": year, "month": month,
         "url": norm_url(url), "urldate": dt.date.today().isoformat()}
    return "misc", make_key(lib, author or site, year, title, site), f


def from_page(lib, url, given):
    title, author, date = (given + [None, None, None])[:3]
    meta, site, final = {}, "", url
    if not title:
        page, final = http_get(url)
        p = MetaParser()
        p.feed(page)
        meta = p.meta
        g = lambda *ks: next((meta[k][0] for k in ks if meta.get(k)), "")   # noqa: E731
        doi = g("citation_doi", "dc.identifier", "prism.doi", "bepress_citation_doi")
        m = DOI_RE.search(doi or "")
        if m:
            return from_doi(lib, m.group(1).rstrip("."), url)
        ld = jsonld_article(p.jsonld)
        title = g("citation_title", "og:title", "twitter:title", "dc.title") or ld.get("headline") or p.title
        authors = (meta.get("citation_author") or meta.get("dc.creator")
                   or ld_names(ld.get("author")) or [a for a in meta.get("author", []) + meta.get("article:author", [])
                                                     if not a.startswith("http")])
        author = " and ".join(tex(person(a)) for a in dict.fromkeys(authors)) or None
        date = (g("citation_publication_date", "citation_date", "article:published_time", "dc.date",
                  "date", "pubdate") or ld.get("datePublished") or "")
        site = g("og:site_name", "citation_journal_title", "citation_conference_title") or \
            (ld_names(ld.get("publisher")) or [""])[0]
    else:
        author = " and ".join(tex(person(a)) for a in re.split(r"\s*;\s*|\s+and\s+", author)) if author else None
    host = urllib.parse.urlsplit(final).netloc.removeprefix("www.")
    site = site or host
    title = (title or "").strip()
    if not (given and given[0]) and looks_generic(title, site, host):
        raise ValueError(f"page looks blocked or generic (title {title!r})")
    year, month = parse_date(date)
    f = {"title": tex(title), "author": author or f"{{{tex(site)}}}", "year": year, "month": month,
         "url": norm_url(final), "urldate": dt.date.today().isoformat()}
    journal = meta.get("citation_journal_title", [""])[0]
    conf = meta.get("citation_conference_title", [""])[0]
    if meta.get("citation_title") and (journal or conf):      # scholarly page without DOI
        etype = "article" if journal else "inproceedings"
        f["journal" if journal else "booktitle"] = tex(journal or conf)
        f.pop("urldate")
    else:
        etype = "misc"
        f["howpublished"] = tex(site)
    key = make_key(lib, author or "", year, title, site.split(".")[0])
    return etype, key, f


def resolve(lib, url, given):
    m = ARXIV_RE.search(url)
    if m and not given:
        return from_doi(lib, f"10.48550/arXiv.{m.group(1)}", url)
    m = DOI_RE.search(urllib.parse.unquote(url))
    if m and not given:
        return from_doi(lib, m.group(1).rstrip("."), url)
    host = urllib.parse.urlsplit(url).netloc.lower().removeprefix("www.")
    if not any(given):
        for pat, endpoint in OEMBED:
            if re.search(pat, host):
                return from_oembed(lib, url, endpoint)
    return from_page(lib, url, given)


# ---------------------------------------------------------------- main

def parse_inbox(lines):
    """[(line index, url, given fields, [topics] or None)]"""
    items, topics = [], None
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        h = HEADING_RE.match(s)
        if h:
            topics = [t.strip().removesuffix(".bib") for t in h.group(1).split(",") if t.strip()]
        elif re.match(r"https?://", s):
            parts = [x.strip() for x in s.split("|")]
            items.append((i, norm_url(parts[0]), [x or None for x in parts[1:4]], topics))
    return items


def append_entry(path, entry):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(text.rstrip("\n") + ("\n\n" if text.strip() else "") + entry + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*", metavar="URL", help="file these URLs directly instead of the inbox")
    ap.add_argument("--topic", help="direct mode: topic id(s), comma-separated")
    ap.add_argument("--file", help="inbox file (default: <library>/links.txt)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--new-topics", action="store_true", help="create topic files for unknown topic ids")
    args = ap.parse_args()

    root = library_dir()
    if root is None or not root.is_dir():
        sys.exit("No library set. Run `snowvault library DIR` first.")
    inbox = Path(args.file).expanduser() if args.file else root / "links.txt"
    direct = bool(args.urls)
    if direct:
        topics = [t.strip().removesuffix(".bib") for t in (args.topic or "").split(",") if t.strip()]
        if not topics and not args.dry_run:
            sys.exit("Direct mode needs --topic ID[,ID2] (or --dry-run to just see what the URLs are).")
        missing = [t for t in topics if not (root / f"{t}.bib").exists()]
        if missing and not args.new_topics:
            sys.exit(f"Unknown topic(s): {', '.join(missing)}. `snowvault topics` lists them; "
                     f"--new-topics creates them.")
        lines = []
        items = [(None, norm_url(u), [], topics) for u in args.urls]
    else:
        if not inbox.exists():
            sys.exit(f"No inbox at {inbox}.")
        lines = inbox.read_text(encoding="utf-8").splitlines()
        items = parse_inbox(lines)
    if not items:
        print(f"{inbox}: no links.")
        return
    failed_direct = []
    lib = Library(root)
    done, counts = set(), {"added": 0, "copied": 0, "known": 0, "kept": 0}

    for i, url, given, topics in items:
        def keep(reason):
            counts["kept"] += 1
            print(f"  {'FAILED' if direct else 'KEPT  '}  {url}\n          {reason}")
            if direct:
                failed_direct.append(url)
        if not topics and not direct:
            keep("no [topic] heading above it")
            continue
        missing = [t for t in topics if not (root / f"{t}.bib").exists()]
        if missing and not args.new_topics:
            keep(f"unknown topic(s) {', '.join(missing)}: fix the heading or rerun with --new-topics")
            continue
        ax = ARXIV_RE.search(url)
        doi = f"10.48550/arXiv.{ax.group(1)}" if ax else (DOI_RE.search(urllib.parse.unquote(url)) or [None, None])[1]
        hit = lib.find(url, doi)
        if hit:
            key, entry = hit
            new = [t for t in topics if t not in lib.in_topic.get(key, set())]
            for t in new:
                if not args.dry_run:
                    append_entry(root / f"{t}.bib", entry)
                lib.in_topic[key].add(t)
            counts["copied" if new else "known"] += 1
            print(f"  {'COPIED' if new else 'KNOWN '}  {key}" + (f" -> {', '.join(new)}" if new else
                                                                 " (already in the library)"))
            done.add(i)
            continue
        try:
            etype, key, fields = resolve(lib, url, given)
        except (urllib.error.URLError, ValueError, OSError, IndexError) as e:
            keep(f"could not resolve ({e}); add ' | Title | Author | YYYY-MM-DD' after the URL")
            continue
        entry = render_entry(etype, key, fields)
        for t in topics:
            path = root / f"{t}.bib"
            if not args.dry_run:
                if not path.exists():
                    path.write_text(f"% topic: {t.replace('-', ' ').capitalize()}\n% description: \n\n",
                                    encoding="utf-8")
                append_entry(path, entry)
            lib.add(t, key, entry)
        counts["added"] += 1
        arxiv = fields.get("doi", "").lower().startswith("10.48550/arxiv")
        kind = "resource" if etype == "misc" and not arxiv else "work"
        where = ", ".join(topics) or "(no topic given)"
        nodate = "" if fields.get("year") else "  [no date found]"
        print(f"  ADDED   {key} ({kind}) -> {where}: {re.sub(r'[{}]', '', fields.get('title', ''))[:70]}{nodate}")
        if args.dry_run:
            print("\n".join("          " + l for l in entry.splitlines()))
        done.add(i)

    if direct and failed_direct and not args.dry_run and topics:
        text = inbox.read_text(encoding="utf-8") if inbox.exists() else ""
        block = f"[{', '.join(topics)}]\n" + "\n".join(failed_direct)
        inbox.write_text(text.rstrip("\n") + ("\n\n" if text.strip() else "") + block + "\n", encoding="utf-8")
        print(f"\n{len(failed_direct)} failed URL(s) added to {inbox} under [{', '.join(topics)}].")
    if not direct and not args.dry_run and done:
        kept = [l for j, l in enumerate(lines) if j not in done]
        # drop headings left with nothing under them
        out = []
        for j, l in enumerate(kept):
            if HEADING_RE.match(l.strip()):
                nxt = next((x.strip() for x in kept[j + 1:] if x.strip() and not x.strip().startswith("#")), "")
                if not nxt or HEADING_RE.match(nxt):
                    continue
            out.append(l)
        inbox.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    print(f"\n{counts['added']} added, {counts['copied']} copied to more topics, {counts['known']} already known, "
          f"{counts['kept']} {'failed' if direct else 'left in the inbox'}" + (" (dry run: nothing written)" if args.dry_run else "") + ".")


if __name__ == "__main__":
    main()
