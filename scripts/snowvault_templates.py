"""
Tiny template engine for generated notes.

Templates are plain Markdown files containing {{placeholders}}. Lookup order
for each template name (paper.md, stub.md, institution.md, topic.md):

    <project>/templates/<name>   (your override -- copy a default and edit it)
    <tool>/templates/<name>      (shipped defaults)

Rules:
  * {{name}} is replaced by the variable's string value.
  * A line that contains placeholders and renders to nothing but whitespace
    is dropped entirely -- so optional frontmatter blocks (e.g. {{origin_yaml}})
    leave no blank line behind when empty.
  * An unknown placeholder is an error (catches typos), listed with the
    variables that are available for that template.

Available variables per template are documented in templates/README.md.
"""
import re
from pathlib import Path

PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


class TemplateError(Exception):
    pass


def find_template(cfg, name):
    for d in (cfg.templates_dir, cfg.default_templates_dir):
        p = d / name
        if p.exists():
            return p
    raise TemplateError(f"template {name!r} not found in {cfg.templates_dir} or {cfg.default_templates_dir}")


def render(cfg, name, variables):
    path = find_template(cfg, name)
    out = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        names = PLACEHOLDER.findall(line)
        if not names:
            out.append(line)
            continue
        unknown = [n for n in names if n not in variables]
        if unknown:
            raise TemplateError(f"{path}: unknown placeholder(s) {unknown}; available: {sorted(variables)}")
        rendered = PLACEHOLDER.sub(lambda m: str(variables[m.group(1)]), line)
        if rendered.strip() == "":
            continue
        out.append(rendered)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def yaml_list(key, items):
    """'key:\\n  - "a"\\n  - "b"' or '' when there are no items."""
    if not items:
        return ""
    return key + ":\n" + "\n".join(f'  - "{i}"' for i in items)
