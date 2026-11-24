#!/usr/bin/env python3
"""
One shared Obsidian look (theme, CSS snippets, plugins, hotkeys, settings) for all
your vaults, kept as a template in ~/.config/snowvault/obsidian/.

    snowvault obsidian                 show the template (theme, snippets, plugins)
    snowvault obsidian save [VAULT]    copy VAULT's .obsidian/ into the template
                                       (default: the current project's vault)
    snowvault obsidian apply [VAULT]   copy the template into VAULT's .obsidian/
                                       (default: the current project's vault)
    snowvault obsidian color [C] [VAULT]   give the vault a new random accent color,
                                       or C: a palette name (red, teal, ...) or #rrggbb

`snowvault init` applies the template to every new vault automatically, with a
random accent color of its own (one your other vaults don't use yet). `apply`
keeps a vault's existing color. The template's own accent color is ignored: the
color is per vault, the rest of the look is shared. Pick a theme that is built
around the accent color (e.g. Minimal) so the color shows.

Copied: appearance/app/core-plugins/community-plugins/hotkeys/graph settings,
themes/, snippets/, plugins/. Never copied: window layout (workspace*.json),
bookmarks, caches and backups -- those belong to each vault. `apply` overwrites
those settings files in the vault and keeps everything else there.

Obsidian rewrites its config when it closes, so close the vault (or the app)
before `apply`, then reopen it.
"""
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from snowvault_config import USER_CONFIG_DIR, load_config  # noqa: E402

TEMPLATE = USER_CONFIG_DIR / "obsidian"
SKIP = re.compile(r"^(workspace.*\.json|workspaces\.json|bookmarks\.json|.*\.bak|.*-bak|.*\.styler-bak|cache|"
                  r"\.DS_Store)$")


def copy_config(src, dest):
    """Copy an .obsidian folder's shareable parts from src into dest; returns copied top-level names."""
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for item in sorted(src.iterdir()):
        if SKIP.match(item.name):
            continue
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.bak", ".DS_Store"))
        else:
            shutil.copy2(item, target)
        copied.append(item.name + ("/" if item.is_dir() else ""))
    return copied


# Accent colors that read well on light and dark backgrounds; each vault gets its own.
PALETTE = {
    "red": "#e06c75", "orange": "#e5954b", "gold": "#cfa93a", "green": "#7fb35a", "teal": "#3fae94",
    "cyan": "#3aa9c4", "blue": "#5b9bea", "indigo": "#7f86f0", "purple": "#b07ad9", "pink": "#de6fa8",
    "brown": "#b5835a", "slate": "#7d8fa8",
}
SNIPPET = "snowvault-accent"
SNIPPET_CSS = """/* snowvault: make the vault's accent color (Settings > Appearance) visible beyond links,
   so each vault is recognisable at a glance. Change the color: `snowvault obsidian color`. */
body {
  --inline-title-color: var(--color-accent);
  --h1-color: var(--color-accent);
  --h2-color: var(--color-accent);
  --graph-node-focused: var(--color-accent);
}
.nav-file-title.is-active, .tree-item-self.is-active {
  color: var(--color-accent);
}
.workspace-ribbon.mod-left {
  border-left: 3px solid var(--color-accent);
}
"""


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def colors_in_use(exclude=None):
    """Accent colors of the vaults Obsidian knows about (so a new vault gets a fresh one)."""
    registry = read_json(Path.home() / ".config" / "obsidian" / "obsidian.json")
    used = set()
    for v in registry.get("vaults", {}).values():
        p = Path(v.get("path", ""))
        if exclude and p.resolve() == Path(exclude).resolve():
            continue
        c = read_json(p / ".obsidian" / "appearance.json").get("accentColor")
        if c:
            used.add(c.lower())
    return used


def pick_color(exclude_vault=None, avoid=()):
    import random
    used = colors_in_use(exclude_vault) | {a.lower() for a in avoid}
    free = [c for c in PALETTE.values() if c not in used] or list(PALETTE.values())
    return random.choice(free)


def set_color(vault, color):
    """Set the vault's accent color and make sure the accent snippet is installed and enabled."""
    obs = Path(vault) / ".obsidian"
    (obs / "snippets").mkdir(parents=True, exist_ok=True)
    (obs / "snippets" / f"{SNIPPET}.css").write_text(SNIPPET_CSS, encoding="utf-8")
    ap_path = obs / "appearance.json"
    ap = read_json(ap_path)
    ap["accentColor"] = color
    snippets = ap.get("enabledCssSnippets", [])
    if SNIPPET not in snippets:
        ap["enabledCssSnippets"] = snippets + [SNIPPET]
    ap_path.write_text(json.dumps(ap, indent=2) + "\n", encoding="utf-8")


def color_name(color):
    return next((n for n, c in PALETTE.items() if c == color.lower()), color)


def apply_template(vault, quiet=False, recolor=False):
    """Copy the template into a vault, keeping the vault's own accent color (a random fresh
    one if it has none, or with recolor). Used by `snowvault init`; no-op without a template."""
    if not TEMPLATE.is_dir() or not any(TEMPLATE.iterdir()):
        return False
    vault = Path(vault)
    own = read_json(vault / ".obsidian" / "appearance.json").get("accentColor")
    copy_config(TEMPLATE, vault / ".obsidian")
    color = own if own and not recolor else pick_color(vault, avoid=[own] if own else ())
    set_color(vault, color)
    if not quiet:
        print(f"  Obsidian: applied your shared look from {TEMPLATE}, accent {color_name(color)}")
    return color


def describe(d):
    def load(name):
        try:
            return json.loads((d / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    ap = load("appearance.json")
    theme = ap.get("cssTheme") or "default"
    mode = {"moonstone": "light", "obsidian": "dark", "system": "follows system"}.get(ap.get("theme", ""), "")
    snippets = sorted(p.stem for p in (d / "snippets").glob("*.css") if p.stem != SNIPPET) \
        if (d / "snippets").is_dir() else []
    enabled = set(ap.get("enabledCssSnippets", []))
    plugins = load("community-plugins.json") or []
    lines = [f"  theme     {theme}" + (f" ({mode})" if mode else "")
             + ("   (accent color: random per vault)" if d == TEMPLATE else
                f", accent {ap['accentColor']}" if ap.get("accentColor") else "")]
    if snippets:
        lines.append("  snippets  " + ", ".join(s + (" ✓" if s in enabled else "") for s in snippets))
    if plugins:
        lines.append("  plugins   " + ", ".join(plugins))
    return "\n".join(lines)


def project_vault():
    cfg = load_config([])
    if cfg.config_path is None:
        sys.exit("Not inside a snowvault project: give the vault folder explicitly.")
    return cfg.vault_dir


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "show"
    if cmd in ("-h", "--help"):
        print(__doc__)
        return
    if cmd == "show":
        if not TEMPLATE.is_dir() or not any(TEMPLATE.iterdir()):
            print(f"No shared Obsidian template yet ({TEMPLATE}).\n"
                  "Make one from the vault whose look you like:  snowvault obsidian save /path/to/vault")
            return
        print(f"Shared Obsidian template: {TEMPLATE}\n{describe(TEMPLATE)}")
        return
    if cmd == "color":
        rest = args[1:]
        want = None
        if rest and (rest[0].lower() in PALETTE or re.fullmatch(r"#[0-9a-fA-F]{6}", rest[0]) or rest[0] == "random"):
            want = rest.pop(0).lower()
        if rest and not Path(rest[0]).expanduser().is_dir():
            sys.exit(f"{rest[0]!r} is neither a palette color ({', '.join(PALETTE)}), #rrggbb, "
                     f"nor a vault folder.")
        vault = Path(rest[0]).expanduser().resolve() if rest else project_vault()
        if not vault.is_dir():
            sys.exit(f"Vault folder {vault} does not exist.")
        old = read_json(vault / ".obsidian" / "appearance.json").get("accentColor")
        color = PALETTE.get(want, want) if want and want != "random" else \
            pick_color(vault, avoid=[old] if old else ())
        set_color(vault, color)
        print(f"{vault.name}: accent color {color_name(color)} ({color})"
              + (f", was {color_name(old)}" if old else "") +
              "\nIf the vault is open in Obsidian: close and reopen it (or set it in Settings > Appearance).")
        print("Palette: " + ", ".join(PALETTE))
        return
    if cmd not in ("save", "apply"):
        sys.exit(__doc__)
    vault = Path(args[1]).expanduser().resolve() if len(args) > 1 else project_vault()
    if vault.name == ".obsidian":
        vault = vault.parent
    if cmd == "save":
        src = vault / ".obsidian"
        if not src.is_dir():
            sys.exit(f"{vault} has no .obsidian/ folder (open it in Obsidian once first).")
        if TEMPLATE.exists():
            shutil.rmtree(TEMPLATE)          # the template mirrors exactly one vault's look
        copied = copy_config(src, TEMPLATE)
        print(f"Saved the look of {vault.name} as your shared Obsidian template ({TEMPLATE}):\n"
              f"{describe(TEMPLATE)}\n  files     {', '.join(copied)}\n"
              "New vaults get it automatically; existing ones with `snowvault obsidian apply`.")
    else:
        if not TEMPLATE.is_dir():
            sys.exit("No shared Obsidian template yet: `snowvault obsidian save /path/to/vault` first.")
        if not vault.is_dir():
            sys.exit(f"{vault} does not exist.")
        color = apply_template(vault, quiet=True)
        print(f"Applied the shared Obsidian look to {vault}:\n{describe(TEMPLATE)}\n"
              f"  accent    {color_name(color)} ({color}) for this vault\n"
              "If the vault is open in Obsidian: close and reopen it (Obsidian rewrites its config on close).")


if __name__ == "__main__":
    main()
