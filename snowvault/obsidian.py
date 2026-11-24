#!/usr/bin/env python3
"""
One shared Obsidian look (theme, CSS snippets, plugins, hotkeys, settings) for all
your vaults, kept as a template in ~/.config/snowvault/obsidian/.

    snowvault obsidian                 show the template (theme, snippets, plugins)
    snowvault obsidian save [VAULT]    copy VAULT's .obsidian/ into the template
                                       (default: the current project's vault)
    snowvault obsidian apply [VAULT]   copy the template into VAULT's .obsidian/
                                       (default: the current project's vault)

`snowvault init` applies the template to every new vault automatically.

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


def apply_template(vault, quiet=False):
    """Used by `snowvault init`: copy the template into a vault; no-op if there is no template."""
    if not TEMPLATE.is_dir() or not any(TEMPLATE.iterdir()):
        return False
    copy_config(TEMPLATE, Path(vault) / ".obsidian")
    if not quiet:
        print(f"  Obsidian: applied your shared look from {TEMPLATE}")
    return True


def describe(d):
    def load(name):
        try:
            return json.loads((d / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    ap = load("appearance.json")
    theme = ap.get("cssTheme") or "default"
    mode = {"moonstone": "light", "obsidian": "dark", "system": "follows system"}.get(ap.get("theme", ""), "")
    snippets = sorted(p.stem for p in (d / "snippets").glob("*.css")) if (d / "snippets").is_dir() else []
    enabled = set(ap.get("enabledCssSnippets", []))
    plugins = load("community-plugins.json") or []
    lines = [f"  theme     {theme}" + (f" ({mode})" if mode else "")
             + (f", accent {ap['accentColor']}" if ap.get("accentColor") else "")]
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
        copied = copy_config(TEMPLATE, vault / ".obsidian")
        print(f"Applied the shared Obsidian look to {vault}:\n{describe(TEMPLATE)}\n"
              f"  files     {', '.join(copied)}\n"
              "If the vault is open in Obsidian: close and reopen it (Obsidian rewrites its config on close).")


if __name__ == "__main__":
    main()
