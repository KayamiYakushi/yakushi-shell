#!/usr/bin/env python3
"""Match the terminal and the shell to the Yakushi accent colour.

Commands:
    status      Detected terminals / shell and whether matching is on (JSON).
    enable      Turn matching on and apply the current accent.
    disable     Turn matching off and undo every change.
    sync        Re-apply after the accent changed (no-op while off).
    opacity <0.30..1.00>
                Terminal background opacity. Until set here, your own
                opacity setting stays.
    padding <0..40>
                Space between the text and the window edge, in pixels
                (the terminals with a config of their own below). Until set
                here, your own padding setting stays.
    blur on|off Blur behind terminal windows (done by Hyprland, so it works
                for every terminal). Turning it on below ~97% opacity
                lowers the opacity to 85% so the blur can be seen.
    blur-strength <1..10>
                Blur radius (Hyprland's blur size/passes; this also affects
                other blurred surfaces such as the launcher and the file
                manager, so it applies while matching is off too).

What it touches (only for programs that are installed):
    kitty     ~/.config/kitty/yakushi-theme.conf + one `include` line in
              kitty.conf; running kitty windows reload instantly (SIGUSR1).
    alacritty ~/.config/alacritty/yakushi-theme.toml + an `import` entry;
              alacritty reloads it by itself.
    foot      ~/.config/foot/yakushi-theme.ini + an `include=` line.
    ghostty   ~/.config/ghostty/yakushi-theme + a `config-file =` line;
              running windows reload (SIGUSR2).
    wezterm   ~/.config/wezterm/yakushi-theme.lua + one line before the
              `return config` of wezterm.lua; wezterm reloads it by itself.
    konsole   ~/.local/share/konsole/yakushi-theme.{colorscheme,profile}: a
              profile on top of your own, made the default in konsolerc.
    the rest  GNOME Terminal, Ptyxis, Console, Xfce, Rio, xterm, st, ...
              (yakushi_terminals.py): the colours are told to the terminal
              itself with the standard escape codes (OSC 4, 10, 11, ...), at
              once in open windows and by the shell in new ones: fish through
              its file below, bash and zsh through one line in ~/.bashrc or
              ~/.zshrc. Their opacity is a Hyprland window rule.
    Hyprland  ~/.config/hypr/terminal.local.lua (blur strength, a no-blur
              rule for terminals when blur is off, the opacity rule above) +
              one `dofile` line in hyprland.lua.
    fish      ~/.config/fish/conf.d/yakushi-colors.fish applies the colours as
              global variables (they win over fish's default theme and a
              theme set in config.fish), fed from one universal variable so
              open fish sessions follow later accent changes instantly. Your
              own fish colour settings are never modified.

Every line it adds to a config file contains "yakushi-theme" (the include
names the theme file), so `disable` can find and remove exactly those lines.
Runs only when called: no daemon, no timers.
"""
from __future__ import annotations

import colorsys
import json
import os
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yakushi_config as config
import yakushi_paths as paths
import yakushi_terminals as terminals
from yakushi_files import write_if_changed, write_safely


HOME = paths.HOME
CONFIG = paths.CONFIG_HOME
HYPR_CONF = terminals.HYPR_CONF

MARK = "yakushi-theme"

FISH_VARS = (
    "fish_color_command", "fish_color_keyword", "fish_color_param",
    "fish_color_quote", "fish_color_redirection", "fish_color_end",
    "fish_color_error", "fish_color_comment", "fish_color_autosuggestion",
    "fish_color_operator", "fish_color_escape", "fish_color_valid_path",
    "fish_color_selection", "fish_color_search_match", "fish_color_cancel",
    "fish_pager_color_prefix", "fish_pager_color_completion",
    "fish_pager_color_description", "fish_pager_color_progress",
    "fish_pager_color_selected_background",
)


def emit(obj: dict) -> None:
    print(json.dumps(obj), flush=True)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

# The "terminal" section of ~/.config/yakushi/config.json (yakushi_config.py).

def load_state() -> dict:
    return config.section("terminal")


def save_state(state: dict) -> None:
    config.replace("terminal", state)


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

# These get a config file of their own; every other terminal is told its
# colours through its shell (see "Any other terminal").
NATIVE = ("kitty", "alacritty", "foot", "ghostty", "wezterm", "konsole")


def others_installed() -> list[str]:
    """the installed terminals that follow the colour escape codes instead"""
    return [n for n in terminals.found() if n not in NATIVE and terminals.BY_NAME[n].colours]


def login_shell() -> str:
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_shell).name
    except (KeyError, OSError):
        return Path(os.environ.get("SHELL", "")).name


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

def rgb(hex_colour: str) -> tuple[float, float, float]:
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore


def to_hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02x}" for c in (r, g, b))


def mix(a: str, b: str, t: float) -> str:
    ra, rb = rgb(a), rgb(b)
    return to_hex(*(x + (y - x) * t for x, y in zip(ra, rb)))


def lighten(colour: str, amount: float) -> str:
    h, l, s = colorsys.rgb_to_hls(*rgb(colour))
    return to_hex(*colorsys.hls_to_rgb(h, min(1, l + amount), s))


OPACITY_MIN = 0.30
PADDING_MAX = 40          # px
PT_PER_PX = 0.75          # kitty and ghostty take points (96 dpi: 1 pt = 4/3 px)


def ghostty_conf() -> Path:
    """config.ghostty (Ghostty 1.2.3 and later), or the older name `config`"""
    new = CONFIG / "ghostty/config.ghostty"
    return new if new.exists() else CONFIG / "ghostty/config"


def wezterm_conf() -> Path:
    """The file WezTerm reads: its config folder comes before ~/.wezterm.lua."""
    main, home = CONFIG / "wezterm/wezterm.lua", HOME / ".wezterm.lua"
    return home if home.exists() and not main.exists() else main


def own_padding(term: str) -> int:
    """The padding your own terminal config sets (px), shown until Settings
    sets one. Only the first value of the main file is read; 0 if none."""
    pattern, path, per_px = {
        "kitty": (r"^\s*window_padding_width\s+([\d.]+)", CONFIG / "kitty/kitty.conf", PT_PER_PX),
        "ghostty": (r"^\s*window-padding-x\s*=\s*([\d.]+)", ghostty_conf(), PT_PER_PX),
        "foot": (r"^\s*pad\s*=\s*(\d+)", CONFIG / "foot/foot.ini", 1.0),
        "alacritty": (r"^\s*padding\s*=\s*\{[^}]*\bx\s*=\s*(\d+)", CONFIG / "alacritty/alacritty.toml", 1.0),
        "wezterm": (r"window_padding\s*=\s*\{[^}]*?\bleft\s*=\s*(\d+)\s*[,}\n]", wezterm_conf(), 1.0),
    }.get(term, (None, None, 1.0))
    if pattern is None:
        return 0
    try:
        match = re.search(pattern, path.read_text(), re.M)
    except OSError:
        return 0
    return max(0, min(PADDING_MAX, round(float(match.group(1)) / per_px))) if match else 0


def palette(acc: str) -> dict:
    # Near-black with a visible hint of the accent, so the terminal itself
    # changes colour with the theme (not just the cursor).
    bg = mix("#0b0b0b", acc, 0.10)
    fg = "#e4e4e4"
    # Muted, readable ANSI colours that sit well on near-black; magenta is
    # the accent slot, so prompts and tools that use it follow the theme.
    return {
        "bg": bg,
        "fg": fg,
        "accent": acc,
        "cursor": acc,
        "selection": mix(bg, acc, 0.38),
        "ansi": [
            "#1c1c1c", "#ff5f6d", "#9ece6a", "#e6c07b",
            "#7aa2f7", acc, "#7dcfff", "#c8c8c8",
            "#4a4a4a", "#ff7b86", "#b5e48c", "#f2d49b",
            "#9ab8ff", lighten(acc, 0.12), "#a4e0ff", "#ffffff",
        ],
    }


# ---------------------------------------------------------------------------
# Config file helpers
# ---------------------------------------------------------------------------

def strip_marked(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True) if MARK not in line)


def ensure_line(path: Path, line: str, at_top: bool = False) -> None:
    """Add a marked line once; create the file if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text() if path.exists() else ""
    if MARK in text:
        return
    if path.exists():
        backup = path.with_name(path.name + ".yakushi-before")
        if not backup.exists():
            shutil.copy2(path, backup)
    if at_top:
        text = line + "\n" + text
    else:
        if text and not text.endswith("\n"):
            text += "\n"
        text += line + "\n"
    write_safely(path, text)


def put(path: Path, lines: list[str]) -> bool:
    """Write one of our own theme files; True when it is new or changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_if_changed(path, "\n".join(lines) + "\n")


def signal_all(program: str, name: str) -> None:
    """Send your running `program` windows a signal (they read their config again)."""
    try:
        subprocess.run(["pkill", "-u", str(os.getuid()), f"-{name}", "-x", program],
                       capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def remove_lines(path: Path) -> None:
    if path.exists():
        text = path.read_text()
        cleaned = strip_marked(text)
        if cleaned.strip() == "":
            path.unlink()          # we created it; nothing of the user's in it
        elif cleaned != text:
            write_safely(path, cleaned)


# ---------------------------------------------------------------------------
# Terminals
# ---------------------------------------------------------------------------

def apply_kitty(p: dict) -> str:
    d = CONFIG / "kitty"
    a = p["ansi"]
    lines = [
        f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal",
        f"foreground {p['fg']}",
        f"background {p['bg']}",
        f"cursor {p['cursor']}",
        f"cursor_text_color {p['bg']}",
        f"selection_foreground {p['fg']}",
        f"selection_background {p['selection']}",
        f"url_color {p['accent']}",
        f"active_border_color {p['accent']}",
        f"inactive_border_color {mix(p['bg'], p['fg'], 0.18)}",
        f"active_tab_foreground {p['bg']}",
        f"active_tab_background {p['accent']}",
        f"inactive_tab_foreground {mix(p['bg'], p['fg'], 0.6)}",
        f"inactive_tab_background {p['bg']}",
        f"mark1_background {p['accent']}",
    ] + [f"color{i} {c}" for i, c in enumerate(a)]
    if p.get("opacity") is not None:
        lines += [
            "dynamic_background_opacity yes",
            f"background_opacity {p['opacity']:.2f}",
        ]
    if p.get("padding") is not None:
        lines.append(f"window_padding_width {p['padding'] * PT_PER_PX:g}")
    changed = put(d / "yakushi-theme.conf", lines)
    # Last include wins, so ours goes at the end of kitty.conf.
    ensure_line(d / "kitty.conf", "include yakushi-theme.conf")
    if changed:
        signal_all("kitty", "USR1")
    if changed and p.get("opacity") is not None:
        set_kitty_opacity(p["opacity"])
    return "kitty"


def set_kitty_opacity(value: float) -> None:
    """Live change for open windows (needs kitty remote control); the config
    value above covers new windows either way."""
    if shutil.which("kitten") is None:
        return
    # kitty's sockets live wherever your listen_on points; look in the two
    # usual places, the temp folder ($TMPDIR) and the runtime folder.
    places = [Path(tempfile.gettempdir()), Path(os.environ.get("XDG_RUNTIME_DIR") or "/nonexistent")]
    for sock in (s for place in places for s in place.glob("kitty*") if s.is_socket()):
        try:
            subprocess.run(["kitten", "@", "--to", f"unix:{sock}", "set-background-opacity",
                            "--all", f"{value:.2f}"], capture_output=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            pass


def apply_alacritty(p: dict) -> str:
    d = CONFIG / "alacritty"
    a = p["ansi"]
    names = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
    lines = [
        f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal",
        "[colors.primary]",
        f'background = "{p["bg"]}"',
        f'foreground = "{p["fg"]}"',
        "[colors.cursor]",
        f'cursor = "{p["cursor"]}"',
        f'text = "{p["bg"]}"',
        "[colors.selection]",
        f'background = "{p["selection"]}"',
        f'text = "{p["fg"]}"',
        "[colors.normal]",
    ] + [f'{n} = "{a[i]}"' for i, n in enumerate(names)] + ["[colors.bright]"] + [
        f'{n} = "{a[i + 8]}"' for i, n in enumerate(names)
    ]
    window = []
    if p.get("opacity") is not None:
        window.append(f"opacity = {p['opacity']:.2f}")
    if p.get("padding") is not None:
        window.append(f"padding = {{ x = {p['padding']}, y = {p['padding']} }}")
    if window:
        lines += ["[window]"] + window
    theme = d / "yakushi-theme.toml"
    put(theme, lines)

    conf = d / "alacritty.toml"
    entry = f'import = ["{theme}"]  # {MARK}'
    text = conf.read_text() if conf.exists() else ""
    if MARK in text:
        return "alacritty"
    if re.search(r"^\s*import\s*=", text, re.M):
        return "alacritty (add yakushi-theme.toml to your existing import list)"
    if re.search(r"^\s*\[general\]\s*$", text, re.M):
        if conf.exists():
            shutil.copy2(conf, conf.with_name(conf.name + ".yakushi-before"))
        text = re.sub(r"^(\s*\[general\]\s*)$", r"\1\n" + entry.replace("\\", "\\\\"), text, count=1, flags=re.M)
        write_safely(conf, text)
    else:
        ensure_line(conf, f"[general]  # {MARK}\n{entry}", at_top=True)
    return "alacritty"


def foot_version() -> tuple[int, int]:
    """(1, 27); a recent one when foot does not say"""
    try:
        out = subprocess.run(["foot", "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    match = re.search(r"(\d+)\.(\d+)", out)
    return (int(match.group(1)), int(match.group(2))) if match else (99, 0)


def apply_foot(p: dict) -> str:
    d = CONFIG / "foot"
    a = [c.lstrip("#") for c in p["ansi"]]
    # [colors] became [colors-dark] in 1.26 (and is an error since 1.28); the
    # cursor's colour moved in with the others in 1.23
    version = foot_version()
    cursor = f"{p['bg'].lstrip('#')} {p['cursor'].lstrip('#')}"
    lines = [
        f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal",
    ]
    if p.get("padding") is not None:
        lines.append(f"pad={p['padding']}x{p['padding']}")      # main section: before any [section]
    if version < (1, 23):
        lines += ["[cursor]", f"color={cursor}"]
    lines.append("[colors-dark]" if version >= (1, 26) else "[colors]")
    if version >= (1, 23):
        lines.append(f"cursor={cursor}")
    lines += [
        f"foreground={p['fg'].lstrip('#')}",
        f"background={p['bg'].lstrip('#')}",
        f"selection-foreground={p['fg'].lstrip('#')}",
        f"selection-background={p['selection'].lstrip('#')}",
    ] + [f"regular{i}={a[i]}" for i in range(8)] + [f"bright{i}={a[i + 8]}" for i in range(8)]
    if p.get("opacity") is not None:
        lines.append(f"alpha={p['opacity']:.2f}")
    theme = d / "yakushi-theme.ini"
    put(theme, lines)
    # include= belongs to the main section, i.e. before any [section].
    ensure_line(d / "foot.ini", f"include={theme}", at_top=True)
    return "foot"


def apply_ghostty(p: dict) -> str:
    d = CONFIG / "ghostty"
    lines = [
        f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal",
        f"background = {p['bg']}",
        f"foreground = {p['fg']}",
        f"cursor-color = {p['cursor']}",
        f"selection-background = {p['selection']}",
        f"selection-foreground = {p['fg']}",
    ] + [f"palette = {i}={c}" for i, c in enumerate(p["ansi"])]
    if p.get("opacity") is not None:
        lines.append(f"background-opacity = {p['opacity']:.2f}")
    if p.get("padding") is not None:
        pt = round(p["padding"] * PT_PER_PX)            # whole numbers only
        lines += [f"window-padding-x = {pt}", f"window-padding-y = {pt}"]
    css = d / "yakushi-theme-blur.css"
    changed = False
    if p["blur"]:
        # GTK 4.24+: Ghostty gets no compositor blur unless its CSS asks for it
        changed = put(css, ["window { backdrop-filter: blur(20px); }"])
        lines.append(f"gtk-custom-css = {css.name}")
    changed = put(d / "yakushi-theme", lines) or changed
    ensure_line(ghostty_conf(), "config-file = yakushi-theme")
    if changed:
        signal_all("ghostty", "USR2")
    return "ghostty"


def lua_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apply_wezterm(p: dict) -> str:
    theme = CONFIG / "wezterm/yakushi-theme.lua"
    a = p["ansi"]

    def colours(values: list[str]) -> str:
        return "{ " + ", ".join(f'"{c}"' for c in values) + " }"

    lines = [
        f"-- {MARK}: written by Yakushi Settings -> Appearance -> Terminal",
        "return function(config)",
        "    config.colors = {",
        f'        foreground = "{p["fg"]}", background = "{p["bg"]}",',
        f'        cursor_bg = "{p["cursor"]}", cursor_border = "{p["cursor"]}", cursor_fg = "{p["bg"]}",',
        f'        selection_bg = "{p["selection"]}", selection_fg = "{p["fg"]}",',
        f"        ansi = {colours(a[:8])},",
        f"        brights = {colours(a[8:])},",
        "    }",
    ]
    if p.get("opacity") is not None:
        lines.append(f"    config.window_background_opacity = {p['opacity']:.2f}")
    if p.get("padding") is not None:
        lines.append("    config.window_padding = { "
                     + ", ".join(f"{side} = {p['padding']}" for side in ("left", "right", "top", "bottom")) + " }")
    lines.append("end")
    put(theme, lines)

    conf = wezterm_conf()
    path = lua_string(str(theme))
    # pcall: with the theme file gone, your config still loads

    def call(name: str) -> str:
        return (f'pcall(function() require("wezterm").add_to_config_reload_watch_list({path});'
                f' dofile({path})({name}) end)  -- {MARK}\n')

    text = conf.read_text() if conf.exists() else ""
    if MARK in text:
        return "wezterm"
    if not text.strip():
        conf.parent.mkdir(parents=True, exist_ok=True)
        write_safely(conf, f'local config = require("wezterm").config_builder()  -- {MARK}\n'
                     + call("config") + f"return config  -- {MARK}\n")
        return "wezterm"
    last = None
    for last in re.finditer(r"^return[ \t]+([A-Za-z_]\w*)[ \t]*;?[ \t]*(?:--[^\n]*)?$", text, re.M):
        pass
    if last is None:
        return "wezterm (not yet: its wezterm.lua must end with `return config`)"
    shutil.copy2(conf, conf.with_name(conf.name + ".yakushi-before"))
    write_safely(conf, text[:last.start()] + call(last.group(1)) + text[last.start():])
    return "wezterm"


KONSOLE = paths.DATA_HOME / "konsole"
KONSOLERC = CONFIG / "konsolerc"
KONSOLE_PROFILE = "yakushi-theme.profile"


def konsole_default(new: str | None = None) -> str:
    """DefaultProfile in konsolerc; with `new`, set it ("" takes the line
    away). Returns what it was."""
    text = KONSOLERC.read_text() if KONSOLERC.exists() else ""
    section = re.search(r"^\[Desktop Entry\][ \t]*\n((?:(?!\[).*(?:\n|\Z))*)", text, re.M)
    line = re.search(r"^DefaultProfile=(.*)(?:\n|\Z)", section.group(1), re.M) if section else None
    old = line.group(1).strip() if line else ""
    if new is None or new == old:
        return old
    entry = f"DefaultProfile={new}\n" if new else ""
    if line:
        at = section.start(1)
        text = text[:at + line.start()] + entry + text[at + line.end():]
    elif section:
        text = text[:section.start(1)] + entry + text[section.start(1):]
    else:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + "[Desktop Entry]\n" + entry
    if text.strip() == "[Desktop Entry]":
        KONSOLERC.unlink()                 # nothing else was in it
    else:
        write_safely(KONSOLERC, text)
    return old


def konsole_parent() -> str:
    """The profile ours stands on: your default before (kept as its Parent)."""
    try:
        match = re.search(r"^Parent=(.*)$", (KONSOLE / KONSOLE_PROFILE).read_text(), re.M)
    except OSError:
        return ""
    return match.group(1).strip() if match else ""


def apply_konsole(p: dict) -> str:
    def block(name: str, colour: str) -> list[str]:
        h = colour.lstrip("#")
        return [f"[{name}]", "Color=" + ",".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))]

    head = f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal"
    a = p["ansi"]
    scheme = [head]
    for suffix in ("", "Intense"):
        scheme += block("Background" + suffix, p["bg"]) + block("Foreground" + suffix, p["fg"])
    for i in range(8):
        scheme += block(f"Color{i}", a[i]) + block(f"Color{i}Intense", a[i + 8])
    scheme += ["[General]", "Description=Yakushi", f"Opacity={p.get('opacity', 1.0):.2f}"]
    put(KONSOLE / "yakushi-theme.colorscheme", scheme)

    current = konsole_default()
    parent = konsole_parent() if current == KONSOLE_PROFILE else current
    profile = [head, "[Appearance]", "ColorScheme=yakushi-theme", "[Cursor Options]", "UseCustomCursorColor=true",
               "CustomCursorColor=" + ",".join(str(round(c * 255)) for c in rgb(p["cursor"])),
               "[General]", "Name=Yakushi"]
    if parent:
        profile.append(f"Parent={parent}")
    if p.get("padding") is not None:
        profile.append(f"TerminalMargin={p['padding']}")
    put(KONSOLE / KONSOLE_PROFILE, profile)
    CONFIG.mkdir(parents=True, exist_ok=True)
    konsole_default(KONSOLE_PROFILE)
    return "konsole"


def remove_terminals() -> None:
    if konsole_default() == KONSOLE_PROFILE:
        konsole_default(konsole_parent())
    # both files of the ones that have two: the other one may have come later
    for path in (
        CONFIG / "kitty/kitty.conf", CONFIG / "foot/foot.ini", CONFIG / "alacritty/alacritty.toml",
        CONFIG / "ghostty/config", CONFIG / "ghostty/config.ghostty",
        CONFIG / "wezterm/wezterm.lua", HOME / ".wezterm.lua",
    ):
        remove_lines(path)
    for path in (
        CONFIG / "kitty/yakushi-theme.conf", CONFIG / "alacritty/yakushi-theme.toml",
        CONFIG / "foot/yakushi-theme.ini", CONFIG / "ghostty/yakushi-theme",
        CONFIG / "ghostty/yakushi-theme-blur.css", CONFIG / "wezterm/yakushi-theme.lua",
        KONSOLE / "yakushi-theme.colorscheme", KONSOLE / KONSOLE_PROFILE,
    ):
        path.unlink(missing_ok=True)
    signal_all("kitty", "USR1")
    signal_all("ghostty", "USR2")
    if SEQUENCES.exists():
        tell_open_windows(RESET)
    remove_shell_hook()


# ---------------------------------------------------------------------------
# Any other terminal: colour escape codes
# ---------------------------------------------------------------------------

SEQUENCES = paths.CONFIG / "terminal-colors"          # the codes themselves
HOOK = paths.CONFIG / "terminal-colors.sh"            # prints them in a new bash / zsh

# palette, text, background, cursor, selection: back to the terminal's own
RESET = "".join(f"\033]{n}\033\\" for n in (104, 110, 111, 112, 117, 119))

# A terminal with a config of its own is left out (its variable is set), and so
# is anything that is not a terminal window: tmux, ssh, an editor's terminal.
HOOK_SKIP = ("TMUX", "STY", "ZELLIJ", "SSH_CONNECTION", "NVIM", "VIM", "INSIDE_EMACS", "KITTY_WINDOW_ID",
             "ALACRITTY_WINDOW_ID", "GHOSTTY_RESOURCES_DIR", "WEZTERM_PANE", "KONSOLE_VERSION")
HOOK_TEXT = (
    f"# {MARK}: written by Yakushi Settings -> Appearance -> Terminal.\n"
    "# Tells a new terminal window the shell's colours. Turning matching off\n"
    "# removes this file and the line that reads it.\n"
    "case $- in *i*) ;; *) return 0 ;; esac\n"
    '[ -t 1 ] && [ -z "' + "".join("${" + v + "-}" for v in HOOK_SKIP) + '" ] || return 0\n'
    'case "${TERM-}:${TERM_PROGRAM-}:${TERMINAL_EMULATOR-}" in\n'
    "    linux:*|dumb:*|foot*|*:vscode:*|*:JetBrains*) return 0 ;;\n"
    "esac\n"
    f"cat -- {shlex.quote(str(SEQUENCES))} 2>/dev/null || return 0\n"
)


def sequences(p: dict) -> str:
    codes = [f"4;{i};{c}" for i, c in enumerate(p["ansi"])]
    codes += [f"10;{p['fg']}", f"11;{p['bg']}", f"12;{p['cursor']}", f"17;{p['selection']}", f"19;{p['fg']}"]
    return "".join(f"\033]{code}\033\\" for code in codes)


def open_windows() -> list[str]:
    """The /dev/pts/N of every shell a terminal started that does not read a
    changed config by itself. Only direct children of a terminal: a tmux pane
    or an ssh session inside one is not touched."""
    themselves = {"kitty", "alacritty", "ghostty", "wezterm"}
    # the kernel keeps 15 letters of a process name
    names = {c[:15] for t in terminals.TERMINALS if t.colours and t.name not in themselves
             for c in (*t.commands, *t.procs)}
    owners, children = set(), []
    try:
        folders = [e.name for e in os.scandir("/proc") if e.name.isdigit()]
    except OSError:
        return []
    for pid in folders:
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
                stat = f.read()
        except OSError:
            continue
        name = stat[stat.find("(") + 1:stat.rfind(")")]
        rest = stat[stat.rfind(")") + 2:].split()
        ppid, tty = rest[1], int(rest[4])
        if name in names:
            owners.add(pid)
        if 136 <= (tty >> 8 & 0xfff) <= 143:
            children.append((ppid, ((tty >> 8 & 0xfff) - 136) * 256 + (tty & 0xff | tty >> 12 & 0xfff00)))
    return sorted({f"/dev/pts/{n}" for ppid, n in children if ppid in owners})


def tell_open_windows(codes: str) -> None:
    for tty in open_windows():
        try:
            fd = os.open(tty, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError:                      # closed meanwhile, or not yours
            continue
        try:
            os.write(fd, codes.encode())
        except OSError:                      # a stopped window: its next shell tells it
            pass
        finally:
            os.close(fd)


def shell_rc(shell: str) -> Path | None:
    if shell == "bash":
        return HOME / ".bashrc"
    if shell == "zsh":
        folder = os.environ.get("ZDOTDIR", "")
        return (Path(folder) if os.path.isabs(folder) else HOME) / ".zshrc"
    return None


def remove_shell_hook() -> None:
    for rc in {shell_rc("bash"), HOME / ".zshrc", shell_rc("zsh")}:
        remove_lines(rc)
    HOOK.unlink(missing_ok=True)
    SEQUENCES.unlink(missing_ok=True)


def apply_others(p: dict) -> list[str]:
    """The terminals without a config file of ours; also repaints open foot
    and konsole windows, which only read theirs when they start."""
    names = others_installed()
    codes = sequences(p)
    changed = False
    if names:
        changed = put(SEQUENCES, [codes])
        rc = shell_rc(login_shell())
        if rc is not None:
            put(HOOK, [HOOK_TEXT.rstrip("\n")])
            ensure_line(rc, f"[ -r {shlex.quote(str(HOOK))} ] && . {shlex.quote(str(HOOK))}  # {MARK}")
    elif SEQUENCES.exists():                 # the last one was removed
        remove_shell_hook()
    if changed or terminals.installed("foot") or terminals.installed("konsole"):
        tell_open_windows(codes)
    return names


# ---------------------------------------------------------------------------
# Hyprland: blur + opacity fallback (works for any terminal)
# ---------------------------------------------------------------------------

HYPR_LOCAL = CONFIG / "hypr/terminal.local.lua"
HYPR_INCLUDE = ('pcall(dofile, (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config"))'
                ' .. "/hypr/terminal.local.lua")')
BLUR_DEFAULT_STRENGTH = 3     # = Hyprland's size 5, passes 1 (hyprland.lua default)


def blur_params(strength: int) -> tuple[int, int]:
    strength = max(1, min(10, strength))
    size = strength + 2
    passes = 1 if strength <= 3 else 2 if strength <= 7 else 3
    return size, passes


def terminal_classes(names) -> list[str]:
    known = terminals.BY_NAME
    return list(dict.fromkeys(c for n in names if n for c in (known[n].classes if n in known else (n,))))


def class_regex(classes: list[str]) -> str:
    escaped = [re.sub(r"([.+*?()\[\]{}|^$\\])", r"\\\1", c) for c in classes]
    return "^(" + "|".join(escaped) + ")$"


def hypr_lua(state: dict) -> tuple[str, str]:
    """(config part, rules part) of terminal.local.lua."""
    matching = state.get("enabled") is True
    blur = not matching or state.get("blur", True) is not False
    size, passes = blur_params(int(state.get("blur_strength", BLUR_DEFAULT_STRENGTH)))
    config = (
        "hl.config({ decoration = { blur = { "
        + ("enabled = true, " if blur else "")
        + f"size = {size}, passes = {passes} }} }} }})\n"
    )
    rules = ""
    if not matching:            # only the strength, for the file manager
        return config, rules
    names = [*terminals.BY_NAME, terminals.preferred()]
    if not blur:
        rules += (
            "hl.window_rule({\n"
            '    name = "yakushi-terminal-no-blur",\n'
            f"    match = {{ class = {lua_string(class_regex(terminal_classes(names)))} }},\n"
            "    no_blur = true,\n"
            "})\n"
        )
    opacity = state.get("opacity")
    if isinstance(opacity, (int, float)) and opacity < 0.995:
        # No opacity setting we could write for these: Hyprland makes the
        # whole window translucent instead.
        names = [n for n in names if n not in NATIVE]
        rules += (
            "hl.window_rule({\n"
            '    name = "yakushi-terminal-opacity",\n'
            f"    match = {{ class = {lua_string(class_regex(terminal_classes(names)))} }},\n"
            f'    opacity = "{max(OPACITY_MIN, min(1.0, float(opacity))):.2f} override",\n'
            "})\n"
        )
    return config, rules


def ensure_hypr_include() -> None:
    try:
        text = HYPR_CONF.read_text()
    except OSError:
        return
    if "terminal.local.lua" in text:
        return
    line = ("-- Terminal blur/opacity from Settings -> Appearance -> Terminal (machine-local)\n"
            + HYPR_INCLUDE + "\n")
    match = re.search(r'^require\(\s*["\']rules["\']\s*\)[^\n]*\n', text, re.M)
    if match:
        text = text[:match.end()] + line + text[match.end():]
    else:
        text = text.rstrip("\n") + "\n\n" + line
    write_safely(HYPR_CONF, text)


def hyprctl(*args: str) -> bool:
    try:
        proc = subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False      # not in a Hyprland session: applies at next login
    out = (proc.stdout + proc.stderr).lower()
    return proc.returncode == 0 and "error" not in out and "unknown" not in out


def apply_hypr(state: dict) -> None:
    config, rules = hypr_lua(state)
    header = (f"-- {MARK}: terminal blur/opacity, written by Settings -> Appearance ->\n"
              "-- Terminal (yakushi-termctl.py). Machine-local; safe to delete.\n")
    new = header + config + rules
    old = HYPR_LOCAL.read_text() if HYPR_LOCAL.exists() else None
    if new == old:
        return
    HYPR_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    write_safely(HYPR_LOCAL, new)
    ensure_hypr_include()
    old_rules = old.split(")\n", 1)[1] if old and ")\n" in old else None
    if old is None or old_rules != rules:
        hyprctl("reload")       # window rules need a config reload
        return
    # Only the blur strength changed: apply live, no reload.
    if not hyprctl("eval", config):
        blur = state.get("blur", True) is not False
        size, passes = blur_params(int(state.get("blur_strength", BLUR_DEFAULT_STRENGTH)))
        hyprctl("keyword", "decoration:blur:size", str(size))
        hyprctl("keyword", "decoration:blur:passes", str(passes))
        if blur:
            hyprctl("keyword", "decoration:blur:enabled", "true")


def files_blurred() -> bool:
    """The file manager is blurred (yakushi-gtkctl.py), so the strength is
    needed even while the terminal is left alone."""
    apps = config.section("apps")
    return apps.get("colours") is True and apps.get("filesBlur") is not False


def remove_hypr() -> None:
    if HYPR_LOCAL.exists():
        HYPR_LOCAL.unlink()
        hyprctl("reload")


# ---------------------------------------------------------------------------
# fish
# ---------------------------------------------------------------------------

FISH_CONF = CONFIG / "fish/conf.d/yakushi-colors.fish"

FISH_SNIPPET = """# yakushi-theme: written by Yakushi Settings -> Appearance -> Terminal.
# Applies the theme colours as *global* variables: they win over fish's
# default theme, and they follow the universal list `yakushi_colors`, so every
# open fish updates the moment Settings changes the accent. Turning matching
# off in Settings removes this file and the list; your own colour settings
# are never touched.

function __yakushi_apply_colors --on-variable yakushi_colors
    if set -q yakushi_colors[1]
        for pair in $yakushi_colors
            set -l kv (string split -m 1 = -- $pair)
            set -g $kv[1] (string split ' ' -- $kv[2])
        end
    else if set -q __yakushi_color_names[1]
        for name in $__yakushi_color_names
            set -e -g $name
        end
    end
    set -g __yakushi_color_names (string replace -r '=.*' '' -- $yakushi_colors)
end

__yakushi_apply_colors

# A terminal without a config file of its own is told its colours here.
if status is-interactive; and isatty stdout; and test -r %SEQUENCES%
    set -l skip
    for name in %SKIP%
        set -q $name; and set skip $name
    end
    string match -qr '^(linux|dumb|foot)' -- "$TERM"; and set skip TERM
    string match -q vscode -- "$TERM_PROGRAM"; and set skip TERM_PROGRAM
    string match -q 'JetBrains*' -- "$TERMINAL_EMULATOR"; and set skip TERMINAL_EMULATOR
    set -q skip[1]; or cat %SEQUENCES%
end

# Once more after config.fish, in case it sets colours of its own.
function __yakushi_after_config --on-event fish_prompt
    functions -e __yakushi_after_config
    __yakushi_apply_colors
end
"""


def fish(script: str) -> None:
    try:
        # Not --no-config: that also skips universal variables.
        subprocess.run(["fish", "-c", script], capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


def fish_quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def fish_values(p: dict) -> dict:
    acc = p["accent"].lstrip("#")
    sel = p["selection"].lstrip("#")
    return {
        "fish_color_command": f"{acc}",
        "fish_color_keyword": f"{acc} --bold",
        "fish_color_param": "e4e4e4",
        "fish_color_quote": "9ece6a",
        "fish_color_redirection": "7dcfff",
        "fish_color_end": f"{acc}",
        "fish_color_error": "ff5f6d",
        "fish_color_comment": "6b6b6b --italics",
        "fish_color_autosuggestion": "5a5a5a",
        "fish_color_operator": "7dcfff",
        "fish_color_escape": "e6c07b",
        "fish_color_valid_path": "--underline",
        "fish_color_selection": f"e4e4e4 --background={sel}",
        "fish_color_search_match": f"--background={sel}",
        "fish_color_cancel": "ff5f6d",
        "fish_pager_color_prefix": f"{acc} --bold",
        "fish_pager_color_completion": "e4e4e4",
        "fish_pager_color_description": "8a8a8a",
        "fish_pager_color_progress": f"{acc}",
        "fish_pager_color_selected_background": f"--background={sel}",
    }


def undo_old_fish(state: dict) -> None:
    """Earlier versions wrote universal fish_color_* directly; put them back."""
    backup = state.pop("fishBackup", None)
    if backup is None:
        return
    cmds = []
    for name in FISH_VARS:
        if backup.get(name):
            cmds.append(f"set -U {name} {backup[name]}")
        else:
            cmds.append(f"set -eU {name}")
    fish("; ".join(cmds))


def apply_fish(p: dict, state: dict) -> str:
    undo_old_fish(state)
    FISH_CONF.parent.mkdir(parents=True, exist_ok=True)
    write_if_changed(FISH_CONF, FISH_SNIPPET.replace("%SEQUENCES%", fish_quote(str(SEQUENCES)))
                     .replace("%SKIP%", " ".join(HOOK_SKIP)))
    pairs = " ".join(fish_quote(f"{k}={v}") for k, v in fish_values(p).items())
    fish(f"set -U yakushi_colors {pairs}")
    return "fish"


def restore_fish(state: dict) -> None:
    undo_old_fish(state)
    fish("set -eU yakushi_colors")
    try:
        FISH_CONF.unlink()
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

APPLIERS = {
    "kitty": apply_kitty,
    "alacritty": apply_alacritty,
    "foot": apply_foot,
    "ghostty": apply_ghostty,
    "wezterm": apply_wezterm,
    "konsole": apply_konsole,
}


def detected() -> dict:
    term = terminals.preferred()
    known = terminals.BY_NAME.get(term)
    return {
        "terminal": term,
        "terminalColours": known.colours if known else False,
        "terminalPadding": term in NATIVE,
        "terminals": terminals.found(),
        "shell": login_shell(),
        "fish": terminals.installed("fish"),
    }


def settings(state: dict) -> dict:
    return {
        "enabled": state.get("enabled") is True,
        "opacity": state.get("opacity", 1.0),
        "opacitySet": isinstance(state.get("opacity"), (int, float)),
        "padding": state["padding"] if isinstance(state.get("padding"), int)
        else own_padding(terminals.preferred()),
        "blur": state.get("blur", True) is not False,
        "blurStrength": int(state.get("blur_strength", BLUR_DEFAULT_STRENGTH)),
    }


def apply_all(state: dict, colours: bool = True, windows: bool = True) -> list[str]:
    """`colours` False: only the opacity, padding or blur changed, so fish and
    the terminals that know nothing but colours are left alone. `windows`
    False: nothing changed for Hyprland either (padding)."""
    p = palette(config.accent())
    p["blur"] = state.get("blur", True) is not False
    if isinstance(state.get("opacity"), (int, float)):
        p["opacity"] = max(OPACITY_MIN, min(1.0, float(state["opacity"])))
    if isinstance(state.get("padding"), int):
        p["padding"] = max(0, min(PADDING_MAX, state["padding"]))
    done = []
    for name, apply in APPLIERS.items():
        if terminals.installed(name):
            try:
                done.append(apply(p))
            except (OSError, ValueError) as exc:
                done.append(f"{name} (failed: {exc})")
    if colours:
        try:
            done += apply_others(p)
        except (OSError, ValueError) as exc:
            done.append(f"other terminals (failed: {exc})")
        if terminals.installed("fish"):
            done.append(apply_fish(p, state))
    if windows:
        apply_hypr(state)
    return done


def main() -> None:
    args = sys.argv[1:]
    state = load_state()

    if args == ["status"]:
        emit({"ok": True, **settings(state), **detected()})

    elif len(args) == 2 and args[0] == "opacity":
        try:
            value = max(OPACITY_MIN, min(1.0, float(args[1])))
        except ValueError:
            emit({"ok": False, "message": "Invalid opacity."})
            raise SystemExit(1)
        state["opacity"] = round(value, 2)
        if state.get("enabled") is True:
            apply_all(state, colours=False)
        save_state(state)
        emit({"ok": True, **settings(state),
              "message": f"Terminal opacity {round(value * 100)}%."})

    elif len(args) == 2 and args[0] == "padding":
        try:
            value = max(0, min(PADDING_MAX, int(args[1])))
        except ValueError:
            emit({"ok": False, "message": "Invalid padding."})
            raise SystemExit(1)
        state["padding"] = value
        if state.get("enabled") is True:
            apply_all(state, colours=False, windows=False)
        save_state(state)
        emit({"ok": True, **settings(state), "message": f"Terminal padding {value} px."})

    elif len(args) == 2 and args[0] == "blur" and args[1] in ("on", "off"):
        state["blur"] = args[1] == "on"
        note = ""
        if state["blur"]:
            current = state.get("opacity")
            if not isinstance(current, (int, float)) or current >= 0.97:
                state["opacity"] = 0.85
                note = " Opacity set to 85% so the blur shows."
        if state.get("enabled") is True:
            apply_all(state, colours=False)
        save_state(state)
        emit({"ok": True, **settings(state),
              "message": ("Terminal blur on." + note) if state["blur"] else "Terminal blur off."})

    elif len(args) == 2 and args[0] == "blur-strength":
        try:
            value = max(1, min(10, int(round(float(args[1])))))
        except ValueError:
            emit({"ok": False, "message": "Invalid blur strength."})
            raise SystemExit(1)
        state["blur_strength"] = value
        apply_hypr(state)
        save_state(state)
        emit({"ok": True, **settings(state), "message": f"Blur strength {value}."})

    elif args == ["enable"]:
        state["enabled"] = True
        done = apply_all(state)
        save_state(state)
        message = ("Colours applied to " + ", ".join(done) + ".") if done else \
            "No terminal found."
        info = detected()
        if info["terminal"] and not info["terminalColours"]:
            message += f" {info['terminal']}: draws its own colours, so blur and opacity only (via Hyprland)."
        emit({"ok": True, **settings(state), "applied": done, "message": message, **info})

    elif args == ["disable"]:
        remove_terminals()
        restore_fish(state)
        state["enabled"] = False
        if "blur_strength" in state and files_blurred():
            apply_hypr(state)
        else:
            remove_hypr()
        save_state(state)
        emit({"ok": True, **settings(state), "message": "Terminal colours restored.", **detected()})

    elif args == ["sync"]:
        if state.get("enabled") is True:
            apply_all(state)
            save_state(state)
        emit({"ok": True})

    else:
        emit({"ok": False, "message": "Usage: status | enable | disable | sync | opacity <0.3-1> | padding <0-40> | blur on|off | blur-strength <1-10>"})
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except config.NewerConfig as error:
        emit({"ok": False, "message": str(error)})
        raise SystemExit(1)
