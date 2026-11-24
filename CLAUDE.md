# CLAUDE.md

`snowvault`: seed `.bib` -> OpenAlex semantic-search snowball -> Obsidian notes. Generic tool; read `README.md` first.

## Layout
- `scripts/` — stdlib-only Python >= 3.11. `snowvault_config.py` (all paths/settings, `--project DIR`; add new settings there, not as script constants), `snowvault_templates.py` (`{{placeholder}}` renderer), `snowball_to_vault.py`, `flag_blacklisted.py`, `delete_titles.py`, `init_project.py` (`--embed` puts a project in `<repo>/.snowvault/`), `setup.py` (interactive wizard), `topics.py` (shared topic library), `lr.py` (`snowvault <cmd>` dispatcher).
- `templates/` — default note templates (+ `README.md` listing variables). A project's `templates/` overrides per file.
- `snowvault.example.toml` — documents every setting and default.
- Project data (bibs, state, vault, keys) never lives in this repo; it lives in a project directory (`--project`, `$SNOWVAULT_PROJECT`, or found by walking up from cwd to `snowvault.toml` / `.snowvault/snowvault.toml`).
- Seeds = project `bib_dir` + library topics (`[seeds] topics`; library dir from `~/.config/snowvault/config.toml` or `$SNOWVAULT_LIBRARY`). See `Config.seed_bib_paths()`.

## Entry kinds
`.bib` entries are classified by `classify_entry()` in `snowball_to_vault.py`: **work** (OpenAlex, snowballable; unresolvable ones become **stub** notes) vs **resource** (own note under `<vault>/resources/`, never sent to OpenAlex). Resources are cross-linked to papers by `link_resources()` (explicit `% mentioned-in:` + OpenAlex `referenced_works`), recomputed on every run; registration is ledger-gated (`res:` prefix) so deleted resource notes stay deleted.

## Rules
- Note layout belongs in templates, not in Python. New note fields = new template variable + entry in `templates/README.md`.
- Paper notes are write-once; entity notes rewrite only between the AUTO markers. Keep that: users hand-edit notes.
- Never put personal/project-specific names, paths or data in the repo (it is meant to be published).
- OpenAlex needs an API key; never commit one.
