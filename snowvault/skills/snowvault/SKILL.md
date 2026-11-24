---
name: snowvault
description: Literature research with the `snowvault` CLI - topic .bib library, OpenAlex snowball, Obsidian vault. Use when the user wants to add papers, links or sources to a research topic, process the links inbox, start or extend a literature vault in a repo, list/select topics, snowball related work, or asks about .snowvault/, paper/vault/, the research library or tiers.
---

# snowvault

`snowvault` turns `.bib` seeds into an Obsidian vault: each seed is looked up on OpenAlex, related
work is found by semantic search (the "snowball"), and every paper, institution and OpenAlex topic
gets a note. Run `snowvault` with no arguments for the command list; `snowvault <cmd> --help` for
details.

## The three places

| What | Where | Notes |
|---|---|---|
| Topic library | `snowvault library` prints it | one `<topic>.bib` per topic, shared by all projects, its own git repo; `links.txt` there is the inbox |
| Project config + state | `<repo>/.snowvault/` (or a standalone dir with `snowvault.toml`) | found by walking up from cwd, like git |
| Vault | path in the project's `snowvault.toml`, usually `<repo>/paper/vault/` | open in Obsidian |

## Common tasks

**Add links / sources to topics.** Append them to the library's `links.txt` under a `[topic-id]`
heading (`[a, b]` = several topics; `URL | Title | Author | YYYY-MM-DD` for pages that can't be
fetched), then run `snowvault links --dry-run`, then `snowvault links`. It resolves DOIs/arXiv via
doi.org, other pages from their metadata, dedupes against the whole library, and prints `KEPT` for
what it couldn't handle. For each KEPT link: fetch the page yourself and re-add it with
`| Title | Author | Date`, or fix the heading; an unknown topic id needs the user's OK, then
`snowvault links --new-topics` (and fill in that file's `% description:` line).

**Add a paper you already know.** Prefer putting its DOI/arXiv URL into `links.txt` as above. If
writing BibTeX by hand, append it to `<library>/<topic>.bib`, include `doi =` when known, keep the
bib key unique across the library, and put `% tier: N` above it only if the user gave a depth.

**Start a vault in a repo.** At the repo root: `snowvault init --embed` (creates `.snowvault/` and
`paper/vault/`; `--vault DIR` to change). Then `snowvault topics` (numbered list) and `snowvault add 1 3 5-7` (numbers or topic ids).

**Run the snowball.** Always `snowvault snowball --dry-run` first and show the user what would
run (seed count, tiers); then `snowvault snowball`. It costs OpenAlex API calls and can take
minutes for tier-1 seeds. `--topic X` uses a topic for one run without adding it.

## Tiers

`% tier: 1|2|3` above an entry: 1 = widest snowball, 2 = classic, 3 = save the paper only (default).
A project can override in `.snowvault/snowvault.toml`:

```toml
[seeds.tiers]
some-topic = 2        # whole topic
smith2024key = 1      # one entry by bib key
```

## Rules

- Paper notes are write-once and hand-edited by the user: never regenerate, overwrite or bulk-edit
  them. Institution/topic notes are rewritten only between their AUTO markers.
- Don't edit `.snowvault/state/` by hand. To drop papers, list their titles in the delete list and
  run `snowvault delete` (ask first; it's permanent).
- Never print, commit or move the OpenAlex API key (`~/.config/snowvault/openalex-api-key.txt`).
- Notes carry `origin:` (the seed's topic) and `tags: [topic/<id>]`, useful for Obsidian queries.
