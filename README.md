# snowvault

Turn a few seed papers into an Obsidian literature map. You give it `.bib` files of papers you care about; it finds related work through OpenAlex semantic search (a "snowball": the seed's abstract is the query, then each hit's abstract, and so on) and writes one note per paper, plus linked notes for institutions and topics.

Plain Python 3.11+, standard library only. Needs a free [OpenAlex API key](https://openalex.org/settings/api).

## Install

```bash
git clone <this repo> ~/code/snowvault
uv tool install -e ~/code/snowvault      # or: pipx install -e ~/code/snowvault
snowvault install-skill                  # optional: teach Claude Code about snowvault
```

`-e` (editable) means changes to the checkout apply immediately. Without installing anything, `python3 snowvault/lr.py <command>` works the same.

## Quick start

In a repo you already work in (code + paper):

```bash
cd my-project
snowvault init "My Project"       # .snowvault/ (hidden: config, state) + vault at paper/My Project/
snowvault library ~/research-library   # once per machine: your shared topic library
snowvault topics                  # numbered list; ● = used here
snowvault add 2 5               # or by id: snowvault add some-topic
snowvault snowball --dry-run
snowvault snowball
```

Or a standalone project with the interactive wizard: `snowvault setup`. It asks where the project lives, which Obsidian vault to write into (new or existing), where your `.bib` seeds are (e.g. a Zotero Better BibTeX auto-export folder), your OpenAlex key, and a few defaults. It writes `snowvault.toml`, optional editable templates, a Dataview dashboard note, and can run `git init`. For a non-interactive standalone scaffold: `snowvault init --standalone DIR [NAME]`.

## Concepts

- **Tool vs. project.** The `snowvault/` package (scripts, `templates/`, `snowvault.example.toml`, `skills/`) is the tool. A *project* is a directory with `snowvault.toml`, `bibfiles/`, `state/`, `misc/` and a vault. One checkout serves any number of projects. The project is found like git finds a repo: `--project DIR`, else `SNOWVAULT_PROJECT`, else the nearest `snowvault.toml` or `.snowvault/snowvault.toml` above the current directory.
- **Embedding in an existing repo.** To add a vault to a code/paper repo you already work in, run `snowvault init NAME` at its root. The vault goes to `paper/NAME/`; NAME defaults to the repo's folder name, and since a vault's folder name is its name in Obsidian, give each project its own. `--vault PATH` puts it elsewhere, `--bib-dir` seeds from elsewhere. The machinery goes into a hidden `.snowvault/`; only the vault is visible, and `snowvault` works from any subdirectory.
- **Topic library.** Keep seeds you reuse across projects in one central folder of topic files (`<library>/<topic>.bib`, e.g. `artist-positions.bib`), ideally its own git repo. Set it once with `snowvault library DIR` (stored in `~/.config/snowvault/config.toml`, next to the API key). In a project, `snowvault topics` shows them numbered (● = used here), `snowvault add TOPIC` / `snowvault remove TOPIC` (ids or numbers: `snowvault add 1 3 5-7`) edit the project's `[seeds] topics`, and `snowvault snowball --topic TOPIC` uses one for a single run. A topic's name becomes the `origin:` of the notes it brings in. Start a topic file with `% topic: Title` and `% description: ...` lines for the listing.
- **Links inbox.** Paste URLs into `<library>/links.txt` under `[topic-id]` headings (`[a, b]` for several topics; `URL | Title | Author | YYYY-MM-DD` for pages that can't be fetched) and run `snowvault links` (`--dry-run` first), or skip the inbox: `snowvault links --topic ID 'URL' ...` (`--dry-run` without a topic just shows what the links are). DOI and arXiv links get BibTeX from doi.org and become snowballable works; YouTube, Vimeo, Reddit, X, TikTok and SoundCloud links are read via their oEmbed endpoints (which work where the page blocks scripts); other pages become resource entries from their own metadata (citation/OpenGraph/JSON-LD tags). A blocked or generic page counts as failed, never as metadata. Links already in the library are only copied into new topics. Whatever can't be resolved stays in the inbox with the reason; `--new-topics` creates files for unknown topic ids.
- **Topic tags.** Notes get `tags: [topic/<origin>]` from the topic/.bib they came from, so Obsidian can filter and color the graph by topic. Prefix in `[notes] tag_prefix` (`""` = off). Only new notes get them (paper notes are never rewritten).
- **Claude Code.** `snowvault install-skill` links the bundled skill into `~/.claude/skills/`, so a Claude Code session in any repo knows the commands, the library and the rules (e.g. "add these links to generative-cinema and snowball").
- **Tiers.** Mark a `.bib` entry with `% tier: 1|2|3` to set how far it snowballs (default tier 3 = save only). The hop counts per tier are configurable, and a project can override tiers per topic or per bib key in `[seeds.tiers]` (the same topic can matter more to one project than another).
- **Works vs. resources.** Scholarly entries (`@article`, `@book`, `@inproceedings`, anything with an arXiv id, ...) are looked up on OpenAlex and can be snowballed. Everything else (`@online`, `@misc`, `@artwork`, `@audio`, `@video`, `@software`, `@dataset`, ...) is a *resource*: it gets a note in `vault/resources/` built from its own `.bib` fields, and is never sent to OpenAlex title search or snowballed -- even if it has a DOI (kept as metadata). The type list is `[resources].types`; force either way per entry with `% kind: work` / `% kind: resource`.
- **Cross-references.** A resource note has a "Mentioned in" list of the papers that refer to it (papers see the link through Obsidian's backlinks). Sources: a `% mentioned-in: bibkey1, bibkey2` comment in the entry (bib keys, DOIs or OpenAlex ids), and, for resources with a DOI, any paper whose OpenAlex reference list includes it. A web page cited without a DOI is only linked via `mentioned-in` or your own `[[links]]`.
- **Templates.** Note layout lives in `snowvault/templates/*.md`. Copy one into `<project>/templates/` and edit (`snowvault init --copy-templates` does it); see `snowvault/templates/README.md` for the placeholders.
- **One Obsidian look for all vaults.** `snowvault obsidian save VAULT` stores that vault's theme, CSS snippets, plugins, hotkeys and settings as a template in `~/.config/snowvault/obsidian/`; `snowvault init` applies it to every new vault, and `snowvault obsidian apply` brings an existing one in line (close the vault in Obsidian first; window layout and bookmarks stay per vault). Each vault gets its own random accent color from a curated palette (one your other vaults don't use yet), shown in titles, headings and the active file via a small CSS snippet; `snowvault obsidian color [name|#rrggbb]` changes it. Use a theme built around the accent color, e.g. Minimal.
- **Starting over.** `snowvault destroy` deletes the project's vault and `.snowvault/` after listing what goes (including files you wrote yourself) and asking you to type the vault's name; `--keep-config` deletes only the vault and state, so `snowvault snowball` rebuilds with the same topics. It runs only in an interactive terminal and never deletes outside the project (a vault pointed elsewhere is left alone) or anything in the topic library.
- **Safe to re-run.** Paper notes are never overwritten, so your hand-written notes survive. Institution/topic notes only rewrite the block between the AUTO markers. Progress is tracked in `state/`.

## Scripts (in `snowvault/`)

| script | what it does |
|---|---|
| `lr.py` | the `snowvault <command>` entry point (run it without arguments for the list), plus `install-skill` |
| `setup.py` | interactive project wizard |
| `init_project.py` | non-interactive scaffold (`--embed` for an existing repo) |
| `topics.py` | the shared topic library: `library`, `topics`, `add`, `remove` |
| `links.py` | `links`: file the library's links inbox into topic `.bib` files |
| `obsidian.py` | `obsidian`: shared Obsidian theme/settings template (`save`, `apply`) |
| `destroy.py` | `destroy`: delete a project's vault and setup, confirmed by typing the vault name |
| `snowball_to_vault.py` | seeds -> OpenAlex snowball -> vault notes |
| `flag_blacklisted.py` | mark notes whose journal/publisher/institution/author is on your blacklists (never auto-deletes) |
| `delete_titles.py` | permanently delete notes listed in a text file, and drop them from state so they aren't recreated |

Settings: see `snowvault/snowvault.example.toml` (every key optional).

## Notes

- Don't put a person's name into a semantic query; it matches on the name text, not their work.
- A bare OpenAlex request without a key gets a tiny daily quota.
