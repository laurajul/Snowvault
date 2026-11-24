# snowvault

Turn a few seed papers into an Obsidian literature map. You give it `.bib` files of papers you care about; it finds related work through OpenAlex semantic search (a "snowball": the seed's abstract is the query, then each hit's abstract, and so on) and writes one note per paper, plus linked notes for institutions and topics.

Plain Python 3.11+, standard library only. Needs a free [OpenAlex API key](https://openalex.org/settings/api).

## Quick start

```bash
python3 scripts/setup.py        # interactive wizard
```

It asks where the project lives, which Obsidian vault to write into (new or existing), where your `.bib` seeds are (e.g. a Zotero Better BibTeX auto-export folder), your OpenAlex key, and a few defaults. It writes `snowvault.toml`, optional editable templates, a Dataview dashboard note, and can run `git init` and install a `snowvault` command in `~/.local/bin`. Then:

```bash
cd <project>
snowvault snowball --dry-run
snowvault snowball
```

Without the launcher, use `python3 /path/to/scripts/lr.py snowball`. For a non-interactive scaffold: `snowvault init DIR`.

## Concepts

- **Tool vs. project.** `scripts/` and `templates/` are the tool. A *project* is a directory with `snowvault.toml`, `bibfiles/`, `state/`, `misc/` and a vault. One checkout serves any number of projects. The project is found like git finds a repo: `--project DIR`, else `SNOWVAULT_PROJECT`, else the nearest `snowvault.toml` or `.snowvault/snowvault.toml` above the current directory.
- **Embedding in an existing repo.** To add a vault to a code/paper repo you already work in, run `snowvault init --embed` at its root (`--vault paper/vault` is the default; `--bib-dir` to seed from elsewhere). The machinery goes into a hidden `.snowvault/`; only the vault is visible, and `snowvault` works from any subdirectory.
- **Topic library.** Keep seeds you reuse across projects in one central folder of topic files (`<library>/<topic>.bib`, e.g. `artist-positions.bib`), ideally its own git repo. Set it once with `snowvault library DIR` (stored in `~/.config/snowvault/config.toml`, next to the API key). In a project, `snowvault topics` lists them (`*` = used here), `snowvault add TOPIC` / `snowvault remove TOPIC` edit the project's `[seeds] topics`, and `snowvault snowball --topic TOPIC` uses one for a single run. A topic's name becomes the `origin:` of the notes it brings in. Start a topic file with `% topic: Title` and `% description: ...` lines for the listing.
- **Tiers.** Mark a `.bib` entry with `% tier: 1|2|3` to set how far it snowballs (default tier 3 = save only). The hop counts per tier are configurable, and a project can override tiers per topic or per bib key in `[seeds.tiers]` (the same topic can matter more to one project than another).
- **Works vs. resources.** Scholarly entries (`@article`, `@book`, `@inproceedings`, anything with an arXiv id, ...) are looked up on OpenAlex and can be snowballed. Everything else (`@online`, `@misc`, `@artwork`, `@audio`, `@video`, `@software`, `@dataset`, ...) is a *resource*: it gets a note in `vault/resources/` built from its own `.bib` fields, and is never sent to OpenAlex title search or snowballed -- even if it has a DOI (kept as metadata). The type list is `[resources].types`; force either way per entry with `% kind: work` / `% kind: resource`.
- **Cross-references.** A resource note has a "Mentioned in" list of the papers that refer to it (papers see the link through Obsidian's backlinks). Sources: a `% mentioned-in: bibkey1, bibkey2` comment in the entry (bib keys, DOIs or OpenAlex ids), and, for resources with a DOI, any paper whose OpenAlex reference list includes it. A web page cited without a DOI is only linked via `mentioned-in` or your own `[[links]]`.
- **Templates.** Note layout lives in `templates/*.md`. Copy one into `<project>/templates/` and edit; see `templates/README.md` for the placeholders.
- **Safe to re-run.** Paper notes are never overwritten, so your hand-written notes survive. Institution/topic notes only rewrite the block between the AUTO markers. Progress is tracked in `state/`.

## Scripts

| script | what it does |
|---|---|
| `lr.py` | the `snowvault <setup\|init\|snowball\|flag\|delete\|library\|topics\|add\|remove>` entry point |
| `setup.py` | interactive project wizard |
| `init_project.py` | non-interactive scaffold (`--embed` for an existing repo) |
| `topics.py` | the shared topic library: `library`, `topics`, `add`, `remove` |
| `snowball_to_vault.py` | seeds -> OpenAlex snowball -> vault notes |
| `flag_blacklisted.py` | mark notes whose journal/publisher/institution/author is on your blacklists (never auto-deletes) |
| `delete_titles.py` | permanently delete notes listed in a text file, and drop them from state so they aren't recreated |

Settings: see `snowvault.example.toml` (every key optional).

## Notes

- Don't put a person's name into a semantic query; it matches on the name text, not their work.
- A bare OpenAlex request without a key gets a tiny daily quota.
