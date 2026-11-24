#!/usr/bin/env python3
"""
The shared topic library: one directory of topic .bib files (<topic>.bib),
used by every project that selects them.

    snowvault library               show the library directory
    snowvault library DIR           set it (writes ~/.config/snowvault/config.toml)
    snowvault topics                numbered list of topics; ● = used by the current project
    snowvault add TOPIC...          add topics to the project's [seeds] topics
    snowvault remove TOPIC...       remove them (existing notes are kept)

TOPIC is a topic id or its number from `snowvault topics`; ranges work too:
    snowvault add 1 3 5-7

A topic file may start with a header the listing shows:

    % topic: Artist positions
    % description: Artists' statements, open letters, interviews on generative AI

Then `snowvault snowball` seeds from the project's own bib_dir plus its topics;
`snowvault snowball --topic X` adds one for a single run.
"""
import os
import re
import shutil
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import CONFIG_NAME, EMBED_DIR, USER_CONFIG_FILE, library_dir, load_config  # noqa: E402

ENTRY_RE = re.compile(r'^\s*@(?!comment|string|preamble)\w+\s*\{', re.I | re.M)
HEADER_RE = re.compile(r'^%\s*(topic|description)\s*:\s*(.+?)\s*$', re.I)


def topic_info(path):
    """(title, description, entry count) from a topic file's leading % comments."""
    text = path.read_text(encoding="utf-8", errors="replace")
    head = text.split("@", 1)[0]
    meta, first = {}, None
    for line in head.splitlines():
        m = HEADER_RE.match(line)
        if m:
            meta[m.group(1).lower()] = m.group(2)
        elif first is None and line.startswith("%"):
            body = line.lstrip("%").strip()
            if body and not set(body) <= set("=-*~#_ "):
                first = body
    return (meta.get("topic") or path.stem, meta.get("description") or first or "",
            len(ENTRY_RE.findall(text)))


def write_user_library(path):
    """Set `library = "..."` in the user config, keeping its other lines."""
    USER_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    text = USER_CONFIG_FILE.read_text(encoding="utf-8") if USER_CONFIG_FILE.exists() else ""
    line = f'library = "{path}"'
    if re.search(r'^library\s*=.*$', text, re.M):
        text = re.sub(r'^library\s*=.*$', line, text, count=1, flags=re.M)
    else:
        # top-level key: must come before any [table]
        text = line + "\n" + text
    USER_CONFIG_FILE.write_text(text, encoding="utf-8")


def write_project_topics(cfg_path, topics):
    """Rewrite `topics = [...]` under [seeds] in snowvault.toml, creating the key or
    section if needed; the rest of the file (comments included) is left untouched."""
    text = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    new = "topics = [" + ", ".join(f'"{t}"' for t in topics) + "]"
    sec = re.search(r'^\[seeds\][ \t]*(#[^\n]*)?$', text, re.M)   # header may carry a comment
    if not sec:
        text = text.rstrip("\n") + ("\n\n" if text else "") + f"[seeds]\n{new}\n"
    else:
        nxt = re.search(r'^\[', text[sec.end():], re.M)
        end = sec.end() + nxt.start() if nxt else len(text)
        body = text[sec.end():end]
        key = re.compile(r'^topics\s*=\s*\[[^\]]*\]', re.M)   # single- or multi-line array
        body = key.sub(lambda _: new, body, count=1) if key.search(body) else "\n" + new + body
        text = text[:sec.end()] + body + text[end:]
    cfg_path.write_text(text, encoding="utf-8")


def cmd_library(args):
    if args:
        p = Path(args[0]).expanduser().resolve()
        if not p.is_dir():
            sys.exit(f"{p} is not a directory (create it first).")
        write_user_library(p)
        print(f"library = {p}  (saved in {USER_CONFIG_FILE})")
    else:
        lib = library_dir()
        print(lib if lib else f"No library set. Run `snowvault library DIR` (writes {USER_CONFIG_FILE}).")


def _style():
    """ANSI styling only on a real terminal (and not with NO_COLOR / TERM=dumb)."""
    on = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
    def s(code):
        return (lambda t: f"\033[{code}m{t}\033[0m") if on else (lambda t: t)
    return s("1"), s("2"), s("1;36"), s("32"), s("33")   # bold, dim, topic, green, yellow


def library_files(lib):
    """Topic files in listing order; their 1-based position is the topic's number."""
    return sorted(lib.glob("*.bib"))


def require_library(cfg):
    lib = cfg.library_dir
    if lib is None or not lib.is_dir():
        sys.exit(f"No library {'at ' + str(lib) if lib else 'set'}. Run `snowvault library DIR`.")
    return lib


def project_label(cfg):
    d = cfg.project_dir
    return d.parent.name if d.name == EMBED_DIR else d.name


def cmd_topics(cfg):
    bold, dim, topic, green, yellow = _style()
    lib = require_library(cfg)
    used = set(cfg.topics)
    files = library_files(lib)
    print(f"{bold('Library')}  {dim(str(lib))}")
    if cfg.config_path:
        n_used = len(used & {f.stem for f in files})
        print(f"{bold('Project')}  {project_label(cfg)}  {dim(f'· {n_used} of {len(files)} topics in use')}")
    print()
    if not files:
        print(dim("  (empty: add <topic>.bib files)"))
    width = shutil.get_terminal_size((100, 20)).columns
    numw = len(str(len(files)))
    indent = " " * (numw + 5)                     # descriptions start under the topic id
    idw = max((len(f.stem) for f in files), default=0)
    for i, f in enumerate(files, 1):
        title, desc, n = topic_info(f)
        mark = green("●") if f.stem in used else dim("○")
        label = f"{title}  " if title != f.stem else ""
        print(f"  {dim(str(i).rjust(numw))} {mark} {topic(f.stem.ljust(idw))}  {label}{dim(f'({n})')}")
        for line in textwrap.wrap(desc, max(30, width - len(indent))):
            print(indent + dim(line))
        print()
    for t in sorted(used - {f.stem for f in files}):
        print(f"  {yellow('!')} {topic(t)}  {yellow('used by this project but missing from the library')}\n")
    hint = "snowvault add 1 3 5-7   ·   snowvault remove 2"
    print(dim(f"{green('●')} in use   ○ not in use   (n) entries   ·   {hint}" if cfg.config_path
              else f"(n) entries   ·   run inside a project to add topics: {hint}"))


def resolve_topic_args(cfg, args):
    """Topic ids, 'foo.bib', numbers from `snowvault topics` (3) and ranges (5-7) -> ids."""
    files = None
    out = []
    for a in args:
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", a)
        if not m:
            out.append(Path(a).stem)
            continue
        files = files or library_files(require_library(cfg))
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if not (1 <= lo <= hi <= len(files)):
            sys.exit(f"{a}: no such topic number (1-{len(files)}; see `snowvault topics`).")
        out += [f.stem for f in files[lo - 1:hi]]
    return out


def cmd_add_remove(cfg, names, add):
    if cfg.config_path is None:
        sys.exit(f"No {CONFIG_NAME} found here or above. Run inside a project "
                 f"(or `snowvault init NAME` at the repo root).")
    if not names:
        sys.exit(f"usage: snowvault {'add' if add else 'remove'} TOPIC|NUMBER...  (numbers from `snowvault topics`)")
    topics = list(cfg.topics)
    for n in resolve_topic_args(cfg, names):
        if add:
            cfg.topic_path(n)                     # exits with a hint if unknown
            if n not in topics:
                topics.append(n)
        elif n in topics:
            topics.remove(n)
        else:
            print(f"  {n}: not in this project's topics", file=sys.stderr)
    before = list(cfg.topics)
    write_project_topics(cfg.config_path, topics)
    bold, dim, topic, green, _ = _style()
    changed = [t for t in topics if t not in before] if add else [t for t in before if t not in topics]
    verb = "Added" if add else "Removed"
    if changed:
        print(f"{bold(verb)}  " + ", ".join(topic(t) for t in changed))
    else:
        print(dim("Nothing changed (" + ("already in" if add else "not in") + " this project)."))
    print(f"{bold('Project topics')} {dim('(' + project_label(cfg) + ')')}  "
          + (", ".join(topics) if topics else dim("none")))
    if add and changed:
        print(dim("Next: snowvault snowball --dry-run"))


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, rest = sys.argv[1], sys.argv[2:]
    project = None
    if "--project" in rest:
        i = rest.index("--project")
        project = rest[i + 1]
        rest = rest[:i] + rest[i + 2:]
    if cmd == "library":
        return cmd_library(rest)
    cfg = load_config(["--project", project] if project else [])
    if cmd == "topics":
        return cmd_topics(cfg)
    if cmd in ("add", "remove"):
        return cmd_add_remove(cfg, rest, cmd == "add")
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
