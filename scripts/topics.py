#!/usr/bin/env python3
"""
The shared topic library: one directory of topic .bib files (<topic>.bib),
used by every project that selects them.

    snowvault library               show the library directory
    snowvault library DIR           set it (writes ~/.config/snowvault/config.toml)
    snowvault topics                list topics; * = used by the current project
    snowvault add TOPIC...          add topics to the project's [seeds] topics
    snowvault remove TOPIC...       remove them (existing notes are kept)

A topic file may start with a header the listing shows:

    % topic: Artist positions
    % description: Artists' statements, open letters, interviews on generative AI

Then `snowvault snowball` seeds from the project's own bib_dir plus its topics;
`snowvault snowball --topic X` adds one for a single run.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import CONFIG_NAME, USER_CONFIG_FILE, library_dir, load_config  # noqa: E402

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
    sec = re.search(r'^\[seeds\]\s*$', text, re.M)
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


def cmd_topics(cfg):
    lib = cfg.library_dir
    if lib is None or not lib.is_dir():
        sys.exit(f"No library {'at ' + str(lib) if lib else 'set'}. Run `snowvault library DIR`.")
    used = set(cfg.topics)
    files = sorted(lib.glob("*.bib"))
    print(f"Library: {lib}" + (f"   (project: {cfg.project_dir})" if cfg.config_path else ""))
    width = max((len(f.stem) for f in files), default=0)
    for f in files:
        title, desc, n = topic_info(f)
        label = desc if title == f.stem else f"{title}: {desc}" if desc else title
        print(f" {'*' if f.stem in used else ' '} {f.stem:<{width}}  {n:>3}  {label}")
    for t in sorted(used - {f.stem for f in files}):
        print(f" ! {t:<{width}}       missing from the library")
    if not files:
        print("  (empty: add <topic>.bib files)")


def cmd_add_remove(cfg, names, add):
    if cfg.config_path is None:
        sys.exit(f"No {CONFIG_NAME} found here or above. Run inside a project "
                 f"(or `snowvault init --embed`).")
    if not names:
        sys.exit(f"usage: snowvault {'add' if add else 'remove'} TOPIC...")
    topics = list(cfg.topics)
    for n in (Path(n).stem for n in names):       # tolerate "foo.bib"
        if add:
            cfg.topic_path(n)                     # exits with a hint if unknown
            if n not in topics:
                topics.append(n)
        elif n in topics:
            topics.remove(n)
        else:
            print(f"  {n}: not in this project's topics", file=sys.stderr)
    write_project_topics(cfg.config_path, topics)
    print(f"{cfg.config_path}: topics = {topics}")
    if add:
        print("Run `snowvault snowball --dry-run` to see what's new.")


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
