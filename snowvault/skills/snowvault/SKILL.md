---
name: snowvault
description: Literature research with the `snowvault` CLI - topic .bib library, OpenAlex snowball, Obsidian vault. Use when the user pastes a paper or web link (arXiv, DOI, Reddit, YouTube, article...) to file or collect, wants to add papers, links or sources to a research topic, process the links inbox, start or extend a literature vault in a repo, list/select topics, snowball related work, or asks about .snowvault/, the project's vault, the research library or tiers.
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
| Vault | path in the project's `snowvault.toml`, usually `<repo>/paper/<NAME>/` | open in Obsidian |

## Common tasks

**The user pastes one or more links (papers, posts, videos, articles), with or without a topic.**
You don't decide paper vs. web source: the tool does (DOI/arXiv -> snowballable work; Reddit,
YouTube, X, news, blogs... -> resource note). Your job is the topic:

1. `snowvault links --dry-run URL...` shows what each link is (title, author, work/resource)
   without writing anything. `snowvault topics` lists topic ids with descriptions.
2. Choose topic(s) per link: the ones the user named, else the best match between the link's
   title/content and the topic descriptions. A link may fit several topics (`--topic a,b`).
   If nothing fits well, propose a new topic id (kebab-case) + one-line description and ask; with
   the OK use `--new-topics` and then fill that file's `% description:` line. Ask only when the
   choice is genuinely unclear; otherwise file it and say where it went.
3. File them, grouped by topic: `snowvault links --topic ID[,ID2] URL...`
4. `FAILED` links (paywall, bot block) were saved to the inbox (`<library>/links.txt`) under
   their topic heading. Read the page yourself (WebFetch); if you get the real title, author and
   date, edit that inbox line to `URL | Title | Author | YYYY-MM-DD` and run `snowvault links`.
   Never invent metadata; if the page can't be read, tell the user.
5. `[no date found]` (common for Reddit/YouTube): if the page shows a date, add `year`/`month`
   to that entry in the topic file.
6. Report one line per link: key, work/resource, topic(s). If the user wants it in a project now,
   remind them of `snowvault add <topic>` + `snowvault snowball --dry-run` in that project.

Quote URLs in shell commands (`?` and `&` break in zsh).

**Process the inbox.** The user can also paste links into the library's `links.txt` under
`[topic-id]` headings and ask you to process it: `snowvault links --dry-run`, then
`snowvault links`; handle `KEPT` lines as in step 4 (no heading -> choose a topic as in step 2 and
add the heading; unknown topic -> ask, then `--new-topics`).

**Add a paper as BibTeX.** Prefer its DOI/arXiv URL via the steps above. If writing BibTeX by
hand, append it to `<library>/<topic>.bib`, include `doi =` when known, keep the bib key unique
across the library, and put `% tier: N` above it only if the user gave a depth.

**Start a vault in a repo.** At the repo root: `snowvault init "NAME"` (creates `.snowvault/` and
the vault `paper/NAME/`; `--vault PATH` to put it elsewhere). The folder name is the vault's name in
Obsidian, so ask the user for a distinctive one if they didn't give it (default: the repo's name).
If the user saved a shared Obsidian look (`snowvault obsidian`), init applies it; for an existing
vault: `snowvault obsidian apply` (ask them to close the vault in Obsidian first). Each vault gets a
random accent color; `snowvault obsidian color [name|#rrggbb]` changes it. Then `snowvault topics` (numbered list) and `snowvault add 1 3 5-7` (numbers or topic ids).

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
- Never run `snowvault destroy` yourself (it needs a typed confirmation in a terminal anyway). If the
  user wants to start over, tell them to run `! snowvault destroy` (or `--keep-config` to keep the
  topics and settings and just rebuild) and explain what it deletes.
- Never print, commit or move the OpenAlex API key (`~/.config/snowvault/openalex-api-key.txt`).
- Notes carry `origin:` (the seed's topic) and `tags: [topic/<id>]`, useful for Obsidian queries.
