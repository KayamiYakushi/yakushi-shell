"""Writing the config files of other programs.

Standard library only.
"""
from __future__ import annotations

import os


def write_safely(path, text: str) -> None:
    """Write a config file in place (same file, so watchers and symlinks keep
    working), but only after a trial copy proved the disk has room for it: on
    a full disk the old file stays whole instead of ending up empty."""
    real = os.path.realpath(path)
    data = text.encode()
    trial = os.path.join(os.path.dirname(real), "." + os.path.basename(real) + ".yakushi-new")
    try:
        with open(trial, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    finally:
        try:
            os.unlink(trial)
        except OSError:
            pass
    try:
        with open(real, "rb") as f:
            old = f.read()
    except FileNotFoundError:
        old = None
    try:
        with open(real, "r+b" if old is not None else "wb") as f:
            f.write(data)
            f.truncate()
    except OSError:
        if old is not None:                      # put the old one back
            with open(real, "r+b") as f:
                f.write(old)
                f.truncate()
        raise


def write_if_changed(path, text: str) -> bool:
    """write_safely, unless the file already says exactly this. True when it
    was written, so the caller only wakes programs that have news to read."""
    try:
        with open(path, "rb") as f:
            if f.read() == text.encode():
                return False
    except OSError:
        pass
    write_safely(path, text)
    return True
