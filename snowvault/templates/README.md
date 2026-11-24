# Note templates

Generated notes are rendered from these files. To customize for one project, copy a file into `<project>/templates/` and edit it; project templates win over these defaults, file by file. Use `{{placeholder}}`; a line that renders empty is dropped. Unknown placeholders are an error.

Keep YAML-list placeholders (`{{authors_yaml}}` etc.) on their own line, unindented.

## paper.md
`title doi openalex_id year venue publisher url seed_doi hop cited_by_count abstract bibtex`
`authors_yaml institutions_yaml topics_yaml origin_yaml tags_yaml antecedent_yaml` (whole frontmatter blocks, empty if none; `tags_yaml` = `topic/<origin>` tags, see `[notes] tag_prefix`)
`source_section` (iframe/link block, empty if no URL or `embed_iframe = false`), `links` (bullet list)

## stub.md (a .bib entry with no OpenAlex match)
`title year venue publisher url tier bibtex origin_yaml tags_yaml authors_raw_yaml editors_raw_yaml links_section bib_note_section`

## resource.md (non-scholarly .bib entries: web, artwork, audio, software...)
`title resource_type year date venue publisher doi url urldate bibtex origin_yaml tags_yaml authors_raw_yaml editors_raw_yaml links_section bib_note_section auto_block`
`auto_block` holds the "Mentioned in" list and is rewritten every run (keep it in the template).

## institution.md / topic.md
`name openalex_id auto_block`
`auto_block` is the machine-maintained section between the AUTO markers; it is rewritten on every run. Everything outside it is yours and is never touched. Keep `{{auto_block}}` in the template.
