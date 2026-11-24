"""
Shared project configuration for the literature-review scripts.

The scripts (this directory) are the *tool*; a *project* is a directory that
holds one review's data: its .bib seeds, state, blacklists, and the Obsidian
vault the notes are written into. Point any script at a project with

    --project DIR            (or the SNOWVAULT_PROJECT env var)

If neither is given, the nearest snowvault.toml or .snowvault/snowvault.toml
above the current directory is used (like git), else the current directory.

A project's snowvault.toml is optional and every key is optional -- see
snowvault.example.toml for the full list and defaults. Relative paths are
resolved against the project directory.

Seeds come from the project's own bib_dir plus any *topics* it selects from
the shared *library*: one directory of topic .bib files (<topic>.bib), set
once per user in ~/.config/snowvault/config.toml (`library = "DIR"`) or with
$SNOWVAULT_LIBRARY.
"""

import argparse
import os
import sys
import tomllib
from pathlib import Path

# the package dir: scripts + templates/ + snowvault.example.toml + skills/ (same in a checkout and installed)
TOOL_ROOT = Path(__file__).resolve().parent
CONFIG_NAME = "snowvault.toml"
USER_CONFIG_DIR = Path.home() / ".config" / "snowvault"
USER_KEY_FILE = USER_CONFIG_DIR / "openalex-api-key.txt"
USER_CONFIG_FILE = USER_CONFIG_DIR / "config.toml"   # per-user settings shared by all projects


def load_user_config():
    if USER_CONFIG_FILE.is_file():
        with open(USER_CONFIG_FILE, "rb") as f:
            return tomllib.load(f)
    return {}


def library_dir():
    """The shared topic library: $SNOWVAULT_LIBRARY > user config `library`; None if unset."""
    v = os.environ.get("SNOWVAULT_LIBRARY") or load_user_config().get("library")
    return Path(v).expanduser().resolve() if v else None


DEFAULTS = {
    "seeds": {
        "topics": [],     # library topics (<library>/<topic>.bib) this project snowballs from
        "tiers": {},      # tier overrides: {topic or bib key: 1|2|3}; beat '% tier:' comments
    },
    "paths": {
        "vault": "vault",
        "bib_dir": "bibfiles",
        "state_dir": "state",
        "misc_dir": "misc",
        "api_key_file": "misc/api-key.txt",
        "delete_titles": "<misc>/delete_titles.txt",
        "templates": "templates",
    },
    "resources": {
        # .bib entry types treated as non-scholarly "resources" (web pages, artworks,
        # podcasts, software, ...): they get a note but are never sent to OpenAlex or
        # snowballed. Override per entry with a "% kind: work|resource" comment.
        # (@misc entries with an arXiv id are always treated as works.)
        "types": ["online", "www", "electronic", "webpage", "post", "misc", "artwork", "image",
                  "audio", "video", "movie", "music", "performance", "software", "dataset"],
        # look up a resource's DOI on OpenAlex (free) only to match it against papers'
        # reference lists for automatic cross-references; it is never snowballed.
        "lookup_doi": True,
    },
    "notes": {
        "embed_iframe": True,   # embed the paper's landing page in its note
        "tag_prefix": "topic",  # origin .bib/topic -> tag "topic/<name>" in notes; "" = no tags
    },
    "blacklist": {
        # all relative to misc_dir; every file optional
        "journals_csv": [],       # "index,name" CSVs, no header (e.g. a predatory-journal list)
        "publishers_csv": [],     # same format
        "institutions_csv": "blacklist_institutions.csv",   # "name,reason,added_at" with header
        "authors_csv": "blacklist_authors.csv",
    },
    "snowball": {
        "default_tier": 3,
        "results_per_search": 5,
        "cap_per_seed": 40,
        "topics_per_paper": 5,
        # hops of semantic-search expansion per tier
        "tier_hops": {"1": 3, "2": 2, "3": 0},
    },
}

# No snowvault.toml found: use the defaults above, relative to the project dir.
LEGACY_OVERRIDES = {}


def add_project_arg(parser):
    parser.add_argument(
        "--project", default=None, metavar="DIR",
        help="Project directory holding snowvault.toml, bibfiles/, state/, misc/ and the vault "
             "(default: $SNOWVAULT_PROJECT, else the current directory)")


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


EMBED_DIR = ".snowvault"   # project embedded in another repo: <repo>/.snowvault/snowvault.toml


def find_project_dir(start):
    """Walk up from `start` (like git) to the nearest snowvault.toml or
    .snowvault/snowvault.toml; return its directory, or None."""
    start = Path(start).resolve()
    for d in (start, *start.parents):
        if (d / CONFIG_NAME).is_file():
            return d
        if (d / EMBED_DIR / CONFIG_NAME).is_file():
            return d / EMBED_DIR
    return None


def resolve_project_dir(arg):
    """--project > $SNOWVAULT_PROJECT > nearest config above cwd > cwd.
    An explicit DIR may also be a repo holding .snowvault/."""
    explicit = arg or os.environ.get("SNOWVAULT_PROJECT")
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not (p / CONFIG_NAME).is_file() and (p / EMBED_DIR / CONFIG_NAME).is_file():
            return p / EMBED_DIR
        return p
    return find_project_dir(Path.cwd()) or Path.cwd()


class Config:
    def __init__(self, project_dir):
        self.project_dir = Path(project_dir)
        cfg_path = self.project_dir / CONFIG_NAME
        if cfg_path.exists():
            with open(cfg_path, "rb") as f:
                user = tomllib.load(f)
            raw = _merge(DEFAULTS, user)
        else:
            raw = _merge(DEFAULTS, LEGACY_OVERRIDES)
        self.raw = raw
        self.config_path = cfg_path if cfg_path.exists() else None

        p = raw["paths"]
        self.vault_dir = self._path(p["vault"])
        self.bib_dir = self._path(p["bib_dir"])
        self.state_dir = self._path(p["state_dir"])
        self.misc_dir = self._path(p["misc_dir"])
        self.api_key_file = self._path(p["api_key_file"])
        self.delete_titles_file = self._path(p["delete_titles"])
        self.templates_dir = self._path(p["templates"])
        self.default_templates_dir = TOOL_ROOT / "templates"

        self.resource_types = {t.lower() for t in raw["resources"]["types"]}
        self.resource_lookup_doi = bool(raw["resources"]["lookup_doi"])
        self.resources_dir = self.vault_dir / "resources"

        self.embed_iframe = bool(raw["notes"]["embed_iframe"])
        self.tag_prefix = str(raw["notes"]["tag_prefix"]).strip("/ ")
        b = raw["blacklist"]
        as_list = lambda v: [v] if isinstance(v, str) else list(v)
        self.blacklist_journals = [self.misc_dir / f for f in as_list(b["journals_csv"])]
        self.blacklist_publishers = [self.misc_dir / f for f in as_list(b["publishers_csv"])]
        self.blacklist_institutions = [self.misc_dir / f for f in as_list(b["institutions_csv"])]
        self.blacklist_authors = [self.misc_dir / f for f in as_list(b["authors_csv"])]

        self.papers_dir = self.vault_dir / "papers"
        self.institutions_dir = self.vault_dir / "institutions"
        self.topics_dir = self.vault_dir / "topics"
        self.state_json = self.state_dir / "vault_state.json"
        self.seeds_processed_csv = self.state_dir / "vault_seeds_processed.csv"

        s = raw["snowball"]
        self.default_tier = int(s["default_tier"])
        self.results_per_search = int(s["results_per_search"])
        self.cap_per_seed = int(s["cap_per_seed"])
        self.topics_per_paper = int(s["topics_per_paper"])
        self.tier_hops = {int(k): int(v) for k, v in s["tier_hops"].items()}

        sd = raw["seeds"]
        self.topics = [str(t) for t in sd["topics"]]
        self.tier_overrides = {str(k): int(v) for k, v in sd["tiers"].items()}
        self.library_dir = library_dir()

    def topic_path(self, topic):
        if self.library_dir is None:
            raise SystemExit(f"Topic {topic!r} requested but no library is set: run "
                             f"`snowvault library DIR` (writes {USER_CONFIG_FILE}) or set $SNOWVAULT_LIBRARY.")
        p = self.library_dir / f"{topic}.bib"
        if not p.is_file():
            raise SystemExit(f"Topic {topic!r} not found: {p} does not exist (`snowvault topics` lists them).")
        return p

    def seed_bib_paths(self, bib_dir=None, extra_topics=()):
        """Every seed .bib: all *.bib in bib_dir (default: the project's), then
        each selected library topic. A note's `origin:` is the file's stem."""
        bib_dir = Path(bib_dir) if bib_dir else self.bib_dir
        paths = sorted(bib_dir.glob("*.bib")) if bib_dir.is_dir() else []
        for t in dict.fromkeys([*self.topics, *extra_topics]):
            p = self.topic_path(t)
            if p not in paths:
                paths.append(p)
        return paths

    def _path(self, value):
        p = Path(value).expanduser()
        return p if p.is_absolute() else Path(os.path.normpath(self.project_dir / p))

    def load_api_key(self):
        """env var > project key file > per-user key file (shared by all projects)."""
        env = os.environ.get("OPENALEX_API_KEY")
        if env:
            return env
        for f in (self.api_key_file, USER_KEY_FILE):
            if f.exists():
                key = f.read_text(encoding="utf-8").strip()
                if key:
                    return key
        return None

    def rel(self, path):
        try:
            return Path(path).relative_to(self.project_dir)
        except ValueError:
            return Path(path)


def load_config(argv=None):
    """Pre-parse --project only (so each script's own argparse is unaffected
    and can still add_project_arg() for --help), then build the Config."""
    pre = argparse.ArgumentParser(add_help=False)
    add_project_arg(pre)
    known, _ = pre.parse_known_args(argv)
    return Config(resolve_project_dir(known.project))
