"""Every terminal Yakushi knows, in one table.

Which one is yours (hyprland.lua, $TERMINAL, xdg-terminals.list, else what is
installed), how each one takes a program to run, and its Hyprland window
classes. Used by the terminal colours (yakushi-termctl.py), terminal apps in
the launcher (yakushi-launchctl.py) and the starter config
(yakushi-setup-hyprland.py). A terminal that is not in the table still works:
its desktop entry says how it takes a program (X-TerminalArgExec), or it gets
the usual -e.

Standard library only.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path

import yakushi_paths as paths

HYPR_CONF = paths.HYPR / "hyprland.lua"

# How a terminal takes the program to run
PLAIN = ""             # kitty htop
DASH_E = "-e"          # alacritty -e htop
DASH_X = "-x"          # xfce4-terminal -x htop (its -e wants one quoted string)
DASH_DASH = "--"       # gnome-terminal -- htop
STRING = "string"      # terminology -e "htop -d 5"
WEZTERM = "start"      # wezterm start -- htop
ASK = "ask"            # not known here: the desktop entry says it
CANNOT = "cannot"      # has no way to


@dataclass(frozen=True)
class Terminal:
    name: str                          # the command
    run: str = ASK
    classes: tuple[str, ...] = ()      # Hyprland window classes
    other: tuple[str, ...] = ()        # other commands and desktop / Flatpak ids of it
    procs: tuple[str, ...] = ()        # process names that start its shells, besides the commands
    colours: bool = True               # follows the colour escape codes (OSC 4, 10, 11)

    @property
    def commands(self) -> tuple[str, ...]:
        return (self.name, *(o for o in self.other if "." not in o))

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(o for o in self.other if "." in o)


# In the order they are picked when nothing says which one is yours.
TERMINALS = (
    Terminal("kitty", PLAIN, ("kitty",), ("net.kovidgoyal.kitty",)),
    Terminal("ghostty", DASH_E, ("com.mitchellh.ghostty", "ghostty"), ("com.mitchellh.ghostty",)),
    Terminal("foot", PLAIN, ("foot", "footclient"), ("footclient", "org.codeberg.dnkl.foot")),
    Terminal("alacritty", DASH_E, ("Alacritty", "alacritty"), ("org.alacritty.Alacritty", "io.alacritty.Alacritty")),
    Terminal("wezterm", WEZTERM, ("org.wezfurlong.wezterm", "wezterm"), ("wezterm-gui", "org.wezfurlong.wezterm")),
    Terminal("konsole", DASH_E, ("org.kde.konsole", "konsole"), ("org.kde.konsole",)),
    Terminal("gnome-terminal", DASH_DASH, ("org.gnome.Terminal", "gnome-terminal-server"),
             ("org.gnome.Terminal",), ("gnome-terminal-server",)),
    Terminal("ptyxis", DASH_DASH, ("org.gnome.Ptyxis", "app.devsuite.Ptyxis"),
             ("org.gnome.Ptyxis", "app.devsuite.Ptyxis"), ("ptyxis-agent",)),
    Terminal("kgx", DASH_E, ("org.gnome.Console",), ("gnome-console", "org.gnome.Console")),
    Terminal("cosmic-term", DASH_E, ("com.system76.CosmicTerm",), ("com.system76.CosmicTerm",)),
    Terminal("xfce4-terminal", DASH_X, ("xfce4-terminal", "Xfce4-terminal"), ("org.xfce.terminal",)),
    Terminal("rio", DASH_E, ("rio", "Rio"), ("com.rioterm.Rio",)),
    Terminal("contour", ASK, ("contour", "org.contourterminal.Contour"), ("org.contourterminal.Contour",)),
    Terminal("tilix", DASH_E, ("com.gexperts.Tilix", "tilix"), ("com.gexperts.Tilix",)),
    Terminal("terminator", DASH_X, ("terminator", "Terminator"), ("net.tenshu.Terminator",)),
    Terminal("mate-terminal", DASH_X, ("mate-terminal", "Mate-terminal")),
    Terminal("lxterminal", DASH_E, ("lxterminal", "Lxterminal")),
    Terminal("qterminal", DASH_E, ("qterminal",)),
    Terminal("deepin-terminal", DASH_E, ("deepin-terminal",)),
    Terminal("terminology", STRING, ("terminology",)),
    Terminal("sakura", DASH_E, ("sakura", "Sakura")),
    Terminal("blackbox", ASK, ("com.raggesilver.BlackBox",), ("blackbox-terminal", "com.raggesilver.BlackBox")),
    Terminal("cool-retro-term", DASH_E, ("cool-retro-term",)),
    Terminal("st", DASH_E, ("st-256color", "st")),
    Terminal("urxvt", DASH_E, ("URxvt", "urxvt"), ("urxvtc", "rxvt-unicode"), ("urxvtd",)),
    Terminal("xterm", DASH_E, ("XTerm", "xterm"), ("uxterm",)),
    Terminal("yakuake", CANNOT, ("org.kde.yakuake", "yakuake"), ("org.kde.yakuake",)),
    Terminal("guake", CANNOT, ("guake", "Guake")),
    Terminal("tilda", CANNOT, ("tilda", "Tilda")),
    # these draw their own colours
    Terminal("warp-terminal", CANNOT, ("dev.warp.Warp",), ("warp", "dev.warp.Warp"), colours=False),
    Terminal("tabby", CANNOT, ("tabby", "Tabby"), colours=False),
    Terminal("hyper", CANNOT, ("hyper", "Hyper"), colours=False),
    Terminal("waveterm", CANNOT, ("Wave", "waveterm"), ("dev.commandline.waveterm",), colours=False),
)

BY_NAME = {t.name: t for t in TERMINALS}
_ALIASES = {alias.lower(): t.name for t in TERMINALS for alias in (t.name, *t.other)}

WRAPPERS = {"uwsm", "app", "uwsm-app", "--", "env", "exec", "setsid", "nohup", "runapp", "app2unit",
            "flatpak", "run"}


def split(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:                 # a quote that never closes
        return command.split()


def first_program(command: str) -> str:
    """`uwsm app -- kitty -1` -> kitty;  `env FOO=1 foot` -> foot;
    `flatpak run --branch=stable org.wezfurlong.wezterm` -> org.wezfurlong.wezterm"""
    tokens = split(command)
    if tokens and Path(tokens[0]).name in WRAPPERS and "--" in tokens:
        tokens = tokens[tokens.index("--") + 1:]        # the wrapper's own options end here
    for token in tokens:
        name = Path(token).name
        if name in WRAPPERS or token.startswith("-") or "=" in token:
            continue
        return name
    return ""


def canonical(program: str) -> str:
    """The table's name for a command, desktop id or Flatpak id (else as it is)."""
    name = program.removesuffix(".desktop")
    return _ALIASES.get(name.lower(), name)


def installed(name: str) -> bool:
    """On $PATH, or as a Flatpak."""
    known = BY_NAME.get(name)
    if known is None:
        return shutil.which(name) is not None
    if any(shutil.which(c) for c in known.commands):
        return True
    return any((base / "flatpak/exports/bin" / i).exists()
               for i in known.ids for base in (paths.DATA_HOME, Path("/var/lib")))


def found() -> list[str]:
    return [t.name for t in TERMINALS if installed(t.name)]


def hypr_command() -> str:
    """What SUPER + Q opens: `terminal = "..."` in hyprland.lua."""
    try:
        match = re.search(r"""^\s*(?:local\s+)?terminal\s*=\s*(["'])(.+?)\1""",
                          HYPR_CONF.read_text(encoding="utf-8"), re.M)
    except (OSError, ValueError):
        return ""
    return match.group(2) if match else ""


def _xdg_choice() -> str:
    for path in (paths.CONFIG_HOME / "hyprland-xdg-terminals.list", paths.CONFIG_HOME / "xdg-terminals.list"):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            continue
        for line in map(str.strip, lines):
            if line and line[0] not in "#-/":
                return canonical(line.lstrip("+").split(":", 1)[0])
    return ""


def preferred() -> str:
    """Your terminal's name: the one Hyprland opens, else $TERMINAL, else the
    xdg-terminal-exec choice, else the first known one installed ("" if none)."""
    for command in (hypr_command(), os.environ.get("TERMINAL", "")):
        name = canonical(first_program(command))
        if name and name != "xdg-terminal-exec":
            return name
    return _xdg_choice() or next(iter(found()), "")


def start(name: str) -> list[str]:
    """The command that starts a known terminal: its own, or its Flatpak's."""
    known = BY_NAME.get(name)
    for command in known.commands if known else (name,):
        if shutil.which(command):
            return [command]
    for app_id in known.ids if known else ():
        for base in (paths.DATA_HOME, Path("/var/lib")):
            if (base / "flatpak/exports/bin" / app_id).exists():
                return ["flatpak", "run", app_id]
    return []


def _desktop_flag(name: str) -> str:
    """X-TerminalArgExec of the terminal's desktop entry (xdg-terminal-exec's
    spec); -e, the custom, when it says nothing."""
    dirs = [paths.DATA_HOME, paths.DATA_HOME / "flatpak/exports/share", Path("/var/lib/flatpak/exports/share")]
    dirs += [Path(p) for p in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if p]
    for folder in dirs:
        for path in sorted((folder / "applications").glob("*.desktop")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "TerminalEmulator" not in text:
                continue
            exec_line = re.search(r"^Exec=(.*)$", text, re.M)
            if exec_line is None or canonical(first_program(exec_line.group(1))) != name:
                continue
            flag = re.search(r"^(?:X-)?(?:TerminalArgExec|ExecArg)=(.*)$", text, re.M)
            return flag.group(1).strip() if flag else DASH_E
    return DASH_E


def command_for(argv: list[str], wait: bool = False) -> list[str]:
    """The command that runs `argv` in your terminal. When yours cannot run a
    program (Warp, ...), another one that is installed does. [] if none."""
    own = [split(c) for c in (hypr_command(), os.environ.get("TERMINAL", "")) if c.strip()]
    own += [start(n) for n in (_xdg_choice(), *found()) if n]
    for term in own:
        if not term or shutil.which(term[0]) is None:
            continue
        name = canonical(first_program(shlex.join(term)))
        if name == "xdg-terminal-exec":
            return term + argv
        known = BY_NAME.get(name)
        how = known.run if known else ASK
        if how == CANNOT:
            continue
        if how == ASK:
            how = _desktop_flag(name)
        if how == PLAIN:
            return term + argv
        if how == STRING:
            return term + ["-e", shlex.join(argv)]
        if how == WEZTERM:
            return term + ([] if "start" in term else ["start"]) + ["--"] + argv
        if name == "gnome-terminal" and wait:
            term = term + ["--wait"]                # else it hands over and returns at once
        return term + [how] + argv
    return []
