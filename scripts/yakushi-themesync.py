#!/usr/bin/env python3
"""Spread the Settings accent colour to everything outside Quickshell.

Called by yakushi-uistatectl.py whenever the accent changes (and safe to
run by hand). Each step is independent and best effort:

  * hyprlock   $accent in ~/.config/hypr/hyprlock.conf (the old lock, if still
               there; Yakushi's own lock reads the accent itself)
  * windows    border colour, when it follows the accent (yakushi-windowctl)
  * terminal   terminal + fish colours, when matching is on (yakushi-termctl)
  * gtk apps   GTK 3/4 colours, when matching is on (yakushi-gtkctl)

Runs once and exits: no daemon, no timers.
"""
from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import yakushi_paths as paths
from yakushi_files import write_safely

import yakushi_config as config


HYPRLOCK = paths.HYPR / "hyprlock.conf"
WINDOWS = paths.SCRIPTS / "yakushi-windowctl.py"
SIDE_BY_SIDE = (paths.SCRIPTS / "yakushi-termctl.py", paths.SCRIPTS / "yakushi-gtkctl.py")


def write_hyprlock(colour: str) -> None:
    try:
        text = HYPRLOCK.read_text()
    except OSError:
        return
    updated = re.sub(r"^\$accent\s*=.*$", f"$accent = rgba({colour[1:]}ff)", text, count=1, flags=re.M)
    if updated != text:
        write_safely(HYPRLOCK, updated)


def sync(helper) -> None:
    try:
        subprocess.run(["python3", str(helper), "sync"], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main() -> None:
    colour = config.accent()
    write_hyprlock(colour)
    sync(WINDOWS)            # first and alone: like the terminal step, it may edit hyprland.lua
    with ThreadPoolExecutor() as pool:
        list(pool.map(sync, SIDE_BY_SIDE))
    print(json.dumps({"ok": True, "accent": colour}))


if __name__ == "__main__":
    main()
