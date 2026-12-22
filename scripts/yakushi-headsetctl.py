#!/usr/bin/env python3
"""The battery of wireless headsets that Linux does not know.

    yakushi-headsetctl.py stream    one JSON line now and one at every change:
                                    {"headsets": [{"name", "level", "charging", "minutes", "access"}]}

`level` is 0 to 100, or null while the headset is asleep or off; `minutes` is
the time until it is full or empty, 0 when it does not say; `access` is false
when its device file may not be opened (see below). Settings -> Network ->
Device Batteries runs this while the page is open and stops it with the page.

Most devices tell the kernel or BlueZ their battery and UPower passes it on.
Some headsets tell it only to their maker's own program, through the HID
interface of their USB receiver. Those are asked here, and only asked: nothing
below changes anything on a headset.

HeadsetControl (the package headsetcontrol) knows most of them: SteelSeries,
HyperX, Corsair, Logitech, Sony... It is run when something is plugged in or
out, and every half minute while it finds a headset. The ones it does not know
are asked directly:

ASUS ROG Pelta (0b05:1b84 its receiver, 0b05:1b82 the headset on a cable).
Reports of 64 bytes with the id 0xCC, both ways; the answer starts with the
bytes that asked for it:

    cc 12 00 00 01    receiver only: byte 5 is 1 while the headset is there
    cc 12 07          byte 6: battery in percent
    cc 12 08          byte 5: 1 while charging

A headset that sleeps answers ff aa from byte 5 on. By itself it sends
cc 12 08 (cable in or out), cc 12 09 (new level, in byte 5) and cc 12 0e
(woke up or fell asleep), so the level is not polled; only the receiver is
asked now and then whether the headset is there, since switching it off or on
is not announced.

Device files of HID devices belong to root. The package installs a udev rule
(packaging/70-yakushi-headset.rules) that gives the Pelta to the person at the
computer, and headsetcontrol brings the same for its headsets; they count from
the next time the receiver is plugged in.
"""
from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

HIDRAW = Path("/sys/class/hidraw")

# (vendor, product) -> name, is it a receiver (the headset may be away)
HEADSETS = {
    (0x0B05, 0x1B84): ("ROG Pelta", True),
    (0x0B05, 0x1B82): ("ROG Pelta", False),
}

REPORT = 0xCC
SIZE = 64
GET = 0x12
LINK, POWER, CHARGING, LEVEL, SLEEP = 0x00, 0x07, 0x08, 0x09, 0x0E
ASLEEP = b"\xff\xaa"

ANSWER = 0.6          # seconds to wait for an answer (it takes about 0.02)
LOOK = 4              # seconds between looks at what is plugged in and there
REFRESH = 120         # ask the level again after this long, whatever was sent
CONTROL = 30          # seconds between runs of headsetcontrol, while it finds a headset
CONTROL_LIMIT = 20    # it is stopped when it takes longer


class Headset:
    def __init__(self, node: str, name: str, receiver: bool) -> None:
        self.node = node
        self.name = name
        self.receiver = receiver
        self.fd = -1
        self.access = True
        self.level: int | None = None
        self.charging = False
        self.read_at = 0.0

    def open(self) -> bool:
        if self.fd >= 0:
            return True
        try:
            self.fd = os.open(self.node, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
            self.access = True
        except PermissionError:
            self.access = False
        except OSError:                  # unplugged just now
            pass
        return self.fd >= 0

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
        self.fd = -1
        self.level = None

    def receive(self) -> bytes:
        """The next report waiting, b"" when there is none."""
        try:
            return os.read(self.fd, SIZE)
        except BlockingIOError:
            return b""

    def ask(self, *command: int) -> bytes | None:
        """The answer to a command, None without one. What the headset sent by
        itself meanwhile is heard too."""
        request = bytes((REPORT, GET, *command))
        os.write(self.fd, request.ljust(SIZE, b"\0"))
        end = time.monotonic() + ANSWER
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.fd], [], [], left)[0]:
                break
            report = self.receive()
            if report.startswith(request) and len(report) > 8:
                return report
            self.hear(report)
        return None

    def hear(self, report: bytes) -> bool:
        """Take in a report nobody asked for; True when it says something new."""
        if len(report) < 9 or report[0] != REPORT or report[1] != GET:
            return False
        before = (self.level, self.charging)
        kind, value = report[2], report[5]
        if kind == SLEEP:
            self.read_at = 0             # the next look, now, asks for everything
            return True
        if report[5:7] == ASLEEP:
            return False
        if kind == LEVEL and value <= 100:
            self.level = value
        elif kind == CHARGING and value <= 1:
            self.charging = value == 1
        return before != (self.level, self.charging)

    def look(self) -> None:
        """Is it there, and (when that changed, or after a while) how full?"""
        if not self.open():
            return
        try:
            if self.receiver:
                link = self.ask(LINK, 0, 1)
                if link is not None and link[5] != 1:
                    self.level = None
                    return
            now = time.monotonic()
            if self.level is not None and self.read_at and now - self.read_at < REFRESH:
                return
            power = self.ask(POWER)
            if power is None or power[5:7] == ASLEEP or power[6] > 100:
                self.level = None
                return
            charging = self.ask(CHARGING)
            self.level = power[6]
            self.charging = charging is not None and charging[5] == 1
            self.read_at = now
        except OSError:                  # unplugged while asking
            self.close()


def hid_devices() -> set[tuple[str, int, int]]:
    """Every HID device: its device file, vendor and product."""
    found = set()
    for entry in sorted(HIDRAW.glob("hidraw*")):
        try:
            text = (entry / "device/uevent").read_text()
            ids = next(line for line in text.splitlines() if line.startswith("HID_ID="))
            vendor, product = (int(part, 16) for part in ids.split(":")[1:3])
        except (OSError, StopIteration, ValueError):
            continue
        found.add(("/dev/" + entry.name, vendor, product))
    return found


class HeadsetControl:
    """What headsetcontrol says, without waiting for it: it may take seconds
    when a headset does not answer."""

    def __init__(self) -> None:
        self.job: subprocess.Popen | None = None
        self.started = 0.0
        self.output = b""
        self.devices: set[tuple[str, int, int]] | None = None
        self.headsets: list[dict] = []

    def look(self, devices: set[tuple[str, int, int]]) -> None:
        """Run it when it is due."""
        since = time.monotonic() - self.started
        if self.job:
            if since > CONTROL_LIMIT:
                self.job.kill()                  # its pipe closes: take() ends it
            return
        # one that may not be opened yet: its udev rule can be a moment late
        pause = CONTROL if all(h["access"] for h in self.headsets) else LOOK
        if devices == self.devices and not (self.headsets and since > pause):
            return
        self.devices = devices
        self.started = time.monotonic()
        self.output = b""
        try:
            self.job = subprocess.Popen(["headsetcontrol", "--battery", "--output", "json", "--timeout", "1000"],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:                          # not installed
            self.headsets = []

    def fd(self) -> int:
        return self.job.stdout.fileno() if self.job else -1

    def take(self) -> bool:
        """Read what it printed; True once it is done."""
        part = os.read(self.fd(), 65536)
        if part:
            self.output += part
            return False
        self.job.stdout.close()
        self.job.wait()
        self.job = None
        try:
            self.headsets = [h for h in map(self.describe, json.loads(self.output)["devices"]) if h]
        except (ValueError, KeyError, TypeError, AttributeError):
            self.headsets = []
        return True

    def describe(self, device: dict) -> dict | None:
        battery = device.get("battery")
        ids = int(device["id_vendor"], 16), int(device["id_product"], 16)
        if not battery or ids in HEADSETS:
            return None
        status, level = battery.get("status"), battery.get("level", -1)
        charging = status == "BATTERY_CHARGING"
        known = status != "BATTERY_UNAVAILABLE" and 0 <= level <= 100
        nodes = [node for node, *rest in self.devices or () if tuple(rest) == ids]
        return {
            "name": device.get("product") or device.get("device") or "Headset",
            "level": level if known else None,
            "charging": charging,
            "minutes": battery.get("time_to_full_min" if charging else "time_to_empty_min") or 0,
            "access": known or not nodes or any(os.access(node, os.R_OK | os.W_OK) for node in nodes),
        }


def summary(headsets: list[Headset], others: list[dict]) -> str:
    """One entry for each headset: on a cable it is there twice, once itself
    and once as the receiver that misses it; the one that knows more wins."""
    best: dict[str, Headset] = {}
    for h in sorted(headsets, key=lambda h: (h.level is None, not h.access)):
        best.setdefault(h.name, h)
    return json.dumps({"headsets": [
        {"name": h.name, "level": h.level, "charging": h.level is not None and h.charging,
         "minutes": 0, "access": h.access}
        for h in best.values()] + others})


def listen(headsets: list[Headset], control: HeadsetControl, seconds: float) -> None:
    """Wait for the next look, or until there is something new."""
    poll = select.poll()
    poll.register(sys.stdout.fileno(), 0)        # only tells that nobody reads any more
    by_fd = {h.fd: h for h in headsets if h.fd >= 0}
    for fd in by_fd:
        poll.register(fd, select.POLLIN)
    if control.job:
        poll.register(control.fd(), select.POLLIN)
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        for fd, _ in poll.poll(left * 1000):
            if control.job and fd == control.fd():
                if control.take():
                    return
                continue
            if fd not in by_fd:
                raise BrokenPipeError
            try:
                if by_fd[fd].hear(by_fd[fd].receive()):
                    return
            except OSError:                      # unplugged
                by_fd[fd].close()
                return


def stream() -> None:
    known: dict[tuple[str, int, int], Headset] = {}
    control = HeadsetControl()
    shown = ""
    while True:
        devices = hid_devices()
        for key in known.keys() - devices:
            known.pop(key).close()
        for key in sorted(devices - known.keys()):
            if key[1:] in HEADSETS:
                known[key] = Headset(key[0], *HEADSETS[key[1:]])
        control.look(devices)
        for headset in known.values():
            headset.look()
        line = summary(list(known.values()), control.headsets)
        if line != shown:
            print(line, flush=True)
            shown = line
        listen(list(known.values()), control, LOOK)


def main() -> None:
    if sys.argv[1:] != ["stream"]:
        raise SystemExit("usage: yakushi-headsetctl.py stream")
    try:
        stream()
    except (BrokenPipeError, KeyboardInterrupt):
        os._exit(0)                              # the page closed


if __name__ == "__main__":
    main()
