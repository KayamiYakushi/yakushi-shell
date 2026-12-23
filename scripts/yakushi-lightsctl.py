#!/usr/bin/env python3
"""The lights of your devices: keyboard, mouse, mainboard, memory, graphics
card, LED strips... For Settings -> Appearance -> Lights and `yakushi lights`.

    stream          the page's link: one JSON object per line, both ways (below)
    on | off | toggle
                    every light on (as it was) or dark
    accent | #rrggbb
                    every light in the shell's accent (and following it), or
                    in one colour
    restore         at login: put back what was set here
    resume          the same after sleep, when many devices have forgotten it
    sync            the accent changed: recolour the lights that follow it

OpenRGB (the package openrgb, in extra) knows the devices; this file touches
only one itself, which OpenRGB does not know: the ASUS ROG Pelta headset
(yakushi_pelta.py). `openrgb --server` has no window and listens only on
this computer (127.0.0.1:6742); it is spoken to in its own network protocol,
version 6 (Documentation/OpenRGBSDK.md in its source).

The server runs only while someone here needs it: as the user unit
yakushi-lights, started by the first and stopped by the last (a shared lock
in $XDG_RUNTIME_DIR/yakushi/lights.lock tells who is last); after the page a
minute later, in case you come back. With "keep" it stays until you log out,
for lights that go back to their own effect when no program talks to them. A
server of your own (the OpenRGB program with its server on, or its system
service) is used as it is and never stopped.

What was set lives in the "lights" section of ~/.config/yakushi/config.json:

    { "on": true, "restore": true, "keep": false,
      "devices": { "<name, serial, address>":
        { "mode": "Breathing", "speed": 2, "brightness": 4, "direction": 0,
          "random": false, "colours": "accent", "leds": "ff0000*12 accent*92" } } }

Speeds and brightnesses are the device's own numbers. Colours are lists of
"rrggbb" or "accent", each with *n when it repeats.

The page writes:
    {"do": "change", "device": id or null (all), "live": true while dragging,
     and any of "mode": name, "speed": 0..1, "brightness": 0..1,
     "direction": n, "random": bool, "slots": [colour, ...]}
    {"do": "paint", "device": id or null, "leds": [n, ...] or null (all),
     "colour": "accent" or "#rrggbb", "live": ...}
    {"do": "resize", "device": id, "zone": n, "count": n}
    {"do": "store", "device": id}        keep the look in the device's memory
    {"do": "set", "on" | "restore" | "keep": bool}
    {"do": "accent", "colour": "#rrggbb"}
    {"do": "rescan"}
and reads "status", "settings", "devices" (what they are) and "looks" (how
they look now).

Standard library only.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import yakushi_config as config
import yakushi_paths as paths
import yakushi_pelta as pelta

ADDRESS = ("127.0.0.1", 6742)
UNIT = "yakushi-lights"
PROTOCOL = 6                     # OpenRGB 1.0 and newer

# packets (NetworkProtocol.h)
COUNT, DATA, ACK, VERSION, NAME, FLAGS = 0, 1, 10, 40, 50, 52
LIST_CHANGED, DETECT_START, DETECT_PROGRESS, DETECT_DONE, RESCAN = 100, 101, 102, 103, 140
RESIZE, UPDATE_LEDS, UPDATE_MODE, SAVE_MODE, CHANGED = 1000, 1050, 1101, 1102, 1150
HEADER = struct.Struct("<4sIII")
LARGEST = 32 << 20               # no real answer comes near this

# mode flags and colour modes (RGBControllerInterface.h)
HAS_SPEED, LEFT_RIGHT, UP_DOWN, ACROSS_DOWN, HAS_BRIGHTNESS = 1, 2, 4, 8, 16
HAS_LEDS, HAS_SLOTS, HAS_RANDOM, CAN_STORE, STORES_ITSELF = 32, 64, 128, 256, 512
NO_COLOUR, BY_LED, BY_SLOT, RANDOM = 0, 1, 2, 3
RESIZABLE = 1 | 2                # zone flags
HIDDEN = 8                       # device flag: hidden in OpenRGB
NO_LED = 0xFFFFFFFF              # a gap in a keyboard's map

START = 15                       # seconds the server may take to answer
DETECT = 90                      # ... and to find the devices
PACE = 0.04                      # seconds between two updates of one device while dragging
WRITING = 1.5                    # seconds slow devices (memory) need to take in the last update
SAVE_AFTER = 0.6                 # config.json is written this long after the last change
AWAKE = 4                        # seconds between looks whether a sleeping headset is back
HEADSET = 1 << 30                # its number among the devices; the server counts from 0
LINGER = 60                      # a page that comes back within this finds everything still there

TOKEN = re.compile(r"^(accent|[0-9a-f]{6})(?:\*([0-9]{1,5}))?$")
HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")
BLACK = "000000"


class Missing(Exception):
    """openrgb is not installed."""


class Lost(Exception):
    """No server, or it went away."""


# ---------------------------------------------------------------------------
# Colours: "accent" or "rrggbb" here, 0x00bbggrr on the wire
# ---------------------------------------------------------------------------

def clean(colour: object) -> str | None:
    if colour == "accent":
        return "accent"
    found = HEX.match(colour) if isinstance(colour, str) else None
    return found[1].lower() if found else None


def number(token: str, accent: str) -> int:
    value = int(accent if token == "accent" else token, 16)
    return value >> 16 | value & 0xFF00 | (value & 0xFF) << 16


def token_of(value: int) -> str:
    return f"{value & 0xFF:02x}{value >> 8 & 0xFF:02x}{value >> 16 & 0xFF:02x}"


def pack(tokens: list[str]) -> str:
    """ff0000 ff0000 accent -> "ff0000*2 accent" """
    runs: list[list] = []
    for token in tokens:
        if runs and runs[-1][0] == token:
            runs[-1][1] += 1
        else:
            runs.append([token, 1])
    return " ".join(token if times == 1 else f"{token}*{times}" for token, times in runs)


def unpack(text: object) -> list[str]:
    tokens: list[str] = []
    for part in text.split() if isinstance(text, str) else ():
        found = TOKEN.match(part)
        if found:
            tokens += [found[1]] * int(found[2] or 1)
    return tokens


def fit(tokens: list[str], count: int) -> list[str]:
    """Exactly `count` colours: cut, or the last one goes on."""
    return tokens[:count] + [tokens[-1] if tokens else BLACK] * (count - len(tokens))


def current_accent() -> str:
    return clean(config.section("appearance").get("accent")) or "ffffff"


# ---------------------------------------------------------------------------
# What the server tells about a device
# ---------------------------------------------------------------------------

class Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.at = 0

    def take(self, layout: str) -> tuple:
        values = struct.unpack_from("<" + layout, self.data, self.at)
        self.at += struct.calcsize("<" + layout)
        return values

    def one(self, layout: str) -> int:
        return self.take(layout)[0]

    def raw(self) -> bytes:
        return self.one(f"{self.one('H')}s")

    def text(self) -> str:
        return self.raw().split(b"\0")[0].decode("utf-8", "replace").strip()

    def grid(self) -> tuple[int, list[int]]:
        """(width, the LED at each place) of a keyboard's map"""
        size = self.one("H")
        if not size:
            return 0, []
        end = self.at + size
        height, width = self.take("II")
        cells = list(self.take(f"{(size - 8) // 4}I"))
        self.at = end
        return width, cells[:height * width]


class Mode:
    def __init__(self, reader: Reader) -> None:
        self.raw = reader.raw()                  # sent back as it came: the server compares it
        self.name = self.raw.split(b"\0")[0].decode("utf-8", "replace").strip()
        (self.flags, self.speed_min, self.speed_max, self.brightness_min, self.brightness_max,
         self.slots_min, self.slots_max, self.speed, self.brightness, self.direction,
         self.colouring) = reader.take("11I")
        self.slots = [token_of(c) for c in reader.take(f"{reader.one('H')}I")]

    def has(self, flag: int) -> bool:
        return bool(self.flags & flag)

    @property
    def directions(self) -> list[int]:
        return ([0, 1] if self.has(LEFT_RIGHT) else []) + ([2, 3] if self.has(UP_DOWN) else []) \
            + ([4, 5] if self.has(ACROSS_DOWN) else [])

    @property
    def coloured(self) -> bool:
        return self.has(HAS_LEDS | HAS_SLOTS)

    def tidy(self) -> None:
        """The server silently refuses a mode with one value out of range,
        and some devices report such values themselves."""
        def within(value: int, a: int, b: int) -> int:
            return max(min(a, b), min(max(a, b), value))

        self.speed = within(self.speed, self.speed_min, self.speed_max)
        self.brightness = within(self.brightness, self.brightness_min, self.brightness_max)
        if self.direction not in (self.directions or [0]):
            self.direction = (self.directions or [0])[0]
        allowed = [kind for kind, flag in ((BY_SLOT, HAS_SLOTS), (BY_LED, HAS_LEDS), (RANDOM, HAS_RANDOM))
                   if self.has(flag)] or [NO_COLOUR]
        if self.colouring not in allowed:
            self.colouring = allowed[0]
        if self.has(HAS_SLOTS):
            low, high = min(self.slots_min, self.slots_max), max(self.slots_min, self.slots_max)
            self.slots = fit(self.slots, max(low, min(high, len(self.slots))))

    def packed(self, accent: str) -> bytes:
        return struct.pack("<H", len(self.raw)) + self.raw + struct.pack(
            f"<11IH{len(self.slots)}I", self.flags, self.speed_min, self.speed_max, self.brightness_min,
            self.brightness_max, self.slots_min, self.slots_max, self.speed, self.brightness, self.direction,
            self.colouring, len(self.slots), *(number(t, accent) for t in self.slots))


def share(value: int, low: int, high: int) -> float:
    """Where a value is on its scale, 0..1. Some scales run backwards (a
    speed that is a delay): their minimum is the larger number."""
    return round((value - low) / (high - low), 4) if high != low else 0


class Device:
    asleep = False

    def __init__(self, ident: int, data: bytes) -> None:
        self.id = ident
        self.due: set[str] = set()               # "mode", "leds": to be sent
        self.sent = 0.0                          # when something was sent last
        self.check = 0.0                         # when to ask whether it was taken
        self.new = True                          # its saved look is not on it yet
        self.read(data)
        self.key = self.base

    def read(self, data: bytes) -> None:
        r = Reader(data)
        self.kind = r.one("i")
        self.name, self.vendor, _description, _version, serial, location = (r.text() for _ in range(6))
        count, self.active = r.take("Hi")
        self.modes = [Mode(r) for _ in range(count)]
        self.zones = [self.zone(r) for _ in range(r.one("H"))]
        start = 0
        for zone in self.zones:
            zone["start"] = start
            start += zone["count"]
        names = [r.text() for _ in range(r.one("H"))]
        self.leds = [token_of(c) for c in r.take(f"{r.one('H')}I")]
        nicer = [r.text() for _ in range(r.one("H"))]
        self.names = [(nicer[i] if i < len(nicer) else "") or name for i, name in enumerate(names)]
        self.flags = r.one("I")
        self.name = r.text() or self.name        # the name you gave it in OpenRGB
        # the same after a restart: /dev/hidraw3 and the bus number are not
        address = location.rsplit(", ", 1)[-1] if location.startswith("I2C: ") else ""
        self.base = " | ".join(part for part in (self.name, serial, address) if part)

    @staticmethod
    def zone(r: Reader) -> dict:
        name = r.text()
        kind, low, high, count = r.take("i3I")
        width, cells = r.grid()
        for _ in range(r.one("H")):              # segments: shown as the one strip they are
            r.raw()
            r.take("iII")
            r.grid()
            r.take("I")
        flags, _mode = r.take("Ii")
        for _ in range(r.one("H")):              # effects of a single zone: not offered
            Mode(r)
        name = r.text() or name
        return {"name": name, "type": kind, "count": count,
                "sizes": [low, high] if flags & RESIZABLE or low != high else None,
                "width": width, "map": [-1 if c == NO_LED else c for c in cells]}

    @property
    def mode(self) -> Mode | None:
        return self.modes[self.active] if 0 <= self.active < len(self.modes) else None

    def find(self, name: object, needs: int = 0) -> int:
        for i, mode in enumerate(self.modes):
            if mode.name == name and (not needs or mode.has(needs)):
                return i
        return -1

    def plain(self, single: bool = False) -> int:
        """The mode that just shows colours: for the whole device Static, which
        most devices go on showing by themselves; for single LEDs Direct."""
        needs = HAS_LEDS if single else HAS_LEDS | HAS_SLOTS
        for name in ("Direct", "Custom", "Static") if single else ("Static", "Direct", "Custom"):
            if (i := self.find(name, needs)) >= 0:
                return i
        return next((i for i, mode in enumerate(self.modes) if mode.has(needs)), -1)

    # ---- what the page and config.json call a look

    def look(self) -> dict:
        mode = self.mode
        if not mode:
            return {}
        look: dict = {"mode": mode.name}
        if mode.has(HAS_SPEED):
            look["speed"] = mode.speed
        if mode.has(HAS_BRIGHTNESS):
            look["brightness"] = mode.brightness
        if mode.directions:
            look["direction"] = mode.direction
        if mode.has(HAS_RANDOM):
            look["random"] = mode.colouring == RANDOM
        if mode.has(HAS_SLOTS):
            look["colours"] = pack(mode.slots)
        if mode.colouring == BY_LED:
            look["leds"] = pack(self.leds)
        return look

    def wear(self, look: dict) -> None:
        """Take on a look; what this device does not have is left out."""
        i = self.find(look.get("mode"))
        if i < 0:
            return
        self.active = i
        mode = self.modes[i]
        for name in ("speed", "brightness", "direction"):
            if type(look.get(name)) is int and 0 <= look[name] < 1 << 32:
                setattr(mode, name, look[name])
        slots, leds = unpack(look.get("colours")), unpack(look.get("leds"))
        if slots and mode.has(HAS_SLOTS):
            mode.slots, mode.colouring = slots, BY_SLOT
        if leds and mode.has(HAS_LEDS):
            self.leds, mode.colouring = fit(leds, len(self.leds)), BY_LED
        if look.get("random") and mode.has(HAS_RANDOM):
            mode.colouring = RANDOM
        self.changed("mode")

    def dark(self) -> None:
        if (off := self.find("Off")) >= 0:
            self.active = off
        elif (plain := self.plain()) >= 0:
            self.active = plain
            mode = self.modes[plain]
            mode.colouring = BY_SLOT if mode.has(HAS_SLOTS) else BY_LED
            mode.slots = [BLACK] * len(mode.slots)
            self.leds = [BLACK] * len(self.leds)
        self.changed("mode")

    def changed(self, what: str) -> None:
        mode = self.mode
        if mode:
            mode.tidy()
            self.due |= {what, "leds"} if mode.colouring == BY_LED else {what}

    def relink(self, slots: list[str], leds: list[str], accent: str) -> None:
        """A device knows only colours: those that were the accent still are,
        as long as they look like it."""
        def linked(now: list[str], before: list[str]) -> list[str]:
            return ["accent" if i < len(before) and before[i] == "accent" and token == accent else token
                    for i, token in enumerate(now)]

        self.leds = linked(self.leds, leds)
        if self.mode:
            self.mode.slots = linked(self.mode.slots, slots)

    def refill(self, zones: list[dict], leds: list[str]) -> None:
        """The colours of before, zone by zone, for zones of another size."""
        if len(zones) != len(self.zones) or not self.mode or not leds:
            return
        self.leds = [token for old, new in zip(zones, self.zones)
                     for token in fit(leds[old["start"]:old["start"] + old["count"]] or leds[-1:], new["count"])]
        self.changed("mode")

    # ---- changes

    def change(self, order: dict) -> None:
        if "mode" in order:
            i = self.find(order["mode"])
            if i < 0:
                return
            if i != self.active:
                colour = self.first_colour()
                self.active = i
                self.carry(colour)
        mode = self.mode
        if not mode:
            return
        for name, flag in (("speed", HAS_SPEED), ("brightness", HAS_BRIGHTNESS)):
            if isinstance(order.get(name), (int, float)) and mode.has(flag):
                low, high = getattr(mode, name + "_min"), getattr(mode, name + "_max")
                setattr(mode, name, round(low + max(0, min(1, order[name])) * (high - low)))
        if order.get("direction") in mode.directions:
            mode.direction = order["direction"]
        if "random" in order and mode.has(HAS_RANDOM):
            mode.colouring = RANDOM if order["random"] else BY_SLOT if mode.has(HAS_SLOTS) else BY_LED
        if isinstance(order.get("slots"), list) and mode.has(HAS_SLOTS):
            mode.slots = [t for t in map(clean, order["slots"]) if t] or mode.slots
            mode.colouring = BY_SLOT
        self.changed("mode")

    def carry(self, colour: str) -> None:
        """A new effect starts in the colour that was there; the device would
        show the one it had for this effect long ago, or none at all."""
        mode = self.modes[self.active]
        if mode.has(HAS_SLOTS) and mode.slots:
            if colour in ("", BLACK):
                colour = mode.slots[0] if set(mode.slots) > {BLACK} else "accent"
            mode.slots = [colour if t in (BLACK, mode.slots[0]) else t for t in mode.slots]
        elif mode.has(HAS_LEDS) and set(self.leds) <= {BLACK}:
            self.leds = [colour if colour not in ("", BLACK) else "accent"] * len(self.leds)

    def paint(self, colour: str, leds: list | None) -> None:
        mode = self.mode
        if leds is None:
            if not mode or not mode.coloured:
                if (plain := self.plain()) < 0:
                    return
                self.active, mode = plain, self.modes[plain]
            before = self.active, mode.colouring
            if mode.has(HAS_SLOTS):
                mode.slots, mode.colouring = [colour] * max(1, len(mode.slots)), BY_SLOT
            else:
                mode.colouring = BY_LED
            self.leds = [colour] * len(self.leds)
            same = mode.colouring == BY_LED == before[1] and not self.due
            self.changed("leds" if same and self.sent else "mode")
            return
        if not mode or not mode.has(HAS_LEDS):
            if (plain := self.plain(True)) < 0:
                return
            # the others keep the one colour the device had
            self.leds = [self.first_colour() or BLACK] * len(self.leds)
            self.active, mode = plain, self.modes[plain]
            self.changed("mode")
        if mode.colouring != BY_LED:
            mode.colouring = BY_LED
            self.changed("mode")
        for i in leds:
            if type(i) is int and 0 <= i < len(self.leds):
                self.leds[i] = colour
        self.changed("leds")

    def first_colour(self) -> str:
        """The one colour it shows now, "" when that is not to be told."""
        mode = self.mode
        shown = [] if not mode else mode.slots if mode.colouring == BY_SLOT \
            else self.leds if mode.colouring == BY_LED else []
        return shown[0] if shown else ""

    # ---- for the page

    def told(self) -> dict:
        return {"id": self.id, "name": self.name or "Device", "vendor": self.vendor, "kind": self.kind,
                "asleep": self.asleep,
                "zones": self.zones, "leds": self.names,
                "modes": [{"name": m.name, "speed": m.has(HAS_SPEED) and m.speed_min != m.speed_max,
                           "brightness": m.has(HAS_BRIGHTNESS) and m.brightness_min != m.brightness_max,
                           "directions": m.directions, "random": m.has(HAS_RANDOM), "leds": m.has(HAS_LEDS),
                           "slots": [m.slots_min, m.slots_max] if m.has(HAS_SLOTS) else None,
                           "store": m.has(CAN_STORE)} for m in self.modes]}

    def shown(self, accent: str) -> dict:
        mode = self.mode
        look: dict = {"id": self.id, "mode": self.active}
        if mode:
            leds = self.leds if mode.colouring == BY_LED else []
            look |= {"colours": "".join(accent if t == "accent" else t for t in leds),
                     "linked": bool(leds) and set(leds) == {"accent"},
                     "speed": share(mode.speed, mode.speed_min, mode.speed_max),
                     "brightness": share(mode.brightness, mode.brightness_min, mode.brightness_max),
                     "direction": mode.direction, "colouring": mode.colouring,
                     "slots": [t if t == "accent" else "#" + t for t in mode.slots]}
        return look


class HeadsetMode(Mode):
    def __init__(self, name: str, effect: int, flags: int) -> None:
        self.name, self.effect, self.flags = name, effect, flags
        self.speed_min = self.speed_max = self.speed = self.direction = 0
        self.brightness_min, self.brightness_max, self.brightness = 1, 100, 100
        self.slots_min = self.slots_max = 1
        self.colouring = BY_SLOT if flags & HAS_SLOTS else NO_COLOUR
        self.slots = [BLACK] if flags & HAS_SLOTS else []


class Headset(Device):
    """The ROG Pelta, made to look like one of the server's devices. It keeps
    its lights itself, so it is written to only when they are to change."""

    def __init__(self, link: pelta.Pelta) -> None:
        self.link = link
        self.id, self.kind, self.flags = HEADSET, 8, 0
        self.due, self.sent, self.check, self.new = set(), 0.0, 0.0, True
        self.name = self.base = self.key = "ROG Pelta"
        self.vendor = "ASUS"
        one_colour = HAS_BRIGHTNESS | HAS_SLOTS | STORES_ITSELF
        self.modes = [HeadsetMode("Static", pelta.STATIC, one_colour),
                      HeadsetMode("Breathing", pelta.BREATHING, one_colour),
                      HeadsetMode("Strobing", pelta.STROBING, one_colour),
                      # what OpenRGB calls it on other ASUS devices: "All devices" has it once
                      HeadsetMode("Spectrum Cycle", pelta.CYCLE, HAS_BRIGHTNESS | STORES_ITSELF),
                      HeadsetMode("Off", 0, STORES_ITSELF)]
        self.active = -1                         # not known while it sleeps
        self.zones = [{"name": "Headset", "type": 0, "count": 1, "sizes": None, "width": 0, "map": [], "start": 0}]
        self.names, self.leds = ["Headset"], [BLACK]
        self.asleep = True
        self.look_at = 0.0                       # when to speak to it next, if nothing changes

    def share_brightness(self, brightness: int) -> None:
        for mode in self.modes:                  # it has one, not one for each effect
            mode.brightness = brightness

    def change(self, order: dict) -> None:
        super().change(order)
        if self.mode and self.mode.has(HAS_BRIGHTNESS):
            self.share_brightness(self.mode.brightness)

    def wanted(self, accent: str) -> tuple[int, ...]:
        mode = self.mode
        if not mode or not mode.effect:
            return pelta.OFF
        colour = mode.slots[0] if mode.slots else BLACK
        return mode.effect, mode.brightness, *bytes.fromhex(accent if colour == "accent" else colour)

    def attend(self, accent: str) -> None:
        """Give it what is due, or see how it looks. What is due while it
        sleeps stays due."""
        now = self.link.lights()
        self.asleep = now is None
        self.look_at = time.monotonic() + AWAKE if self.asleep else float("inf")
        if now is None:
            return
        if self.due:
            wanted = self.wanted(accent)
            same = now[:2] == wanted[:2] if now[0] == pelta.CYCLE else now == wanted
            if not same:
                self.link.set(wanted)
            self.due, self.sent = set(), time.monotonic()
            return
        slots = self.mode.slots if self.mode else []
        self.active = next((i for i, mode in enumerate(self.modes) if mode.effect == now[0]), 0)
        if now == pelta.OFF:
            self.active = self.find("Off")
            return
        self.share_brightness(max(1, min(100, now[1])))
        if self.mode.has(HAS_SLOTS):
            self.mode.slots = [bytes(now[2:5]).hex()]
            self.relink(slots, [], accent)


# ---------------------------------------------------------------------------
# The server
# ---------------------------------------------------------------------------

class Link:
    """One connection. What arrives is handed on as (packet, device, data)."""

    def __init__(self) -> None:
        self.socket = socket.create_connection(ADDRESS, timeout=5)
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.waiting = b""

    def send(self, packet: int, device: int = 0, data: bytes = b"") -> None:
        try:
            self.socket.sendall(HEADER.pack(b"ORGB", device, packet, len(data)) + data)
        except OSError as error:
            raise Lost(str(error)) from error

    def receive(self) -> Iterator[tuple[int, int, bytes]]:
        try:
            part = self.socket.recv(1 << 18)
        except OSError as error:
            raise Lost(str(error)) from error
        if not part:
            raise Lost("the server closed the connection")
        self.waiting += part
        while len(self.waiting) >= HEADER.size:
            magic, device, packet, size = HEADER.unpack_from(self.waiting)
            if magic != b"ORGB" or size > LARGEST:
                raise Lost("this is not an OpenRGB server")
            if len(self.waiting) < HEADER.size + size:
                return
            data = self.waiting[HEADER.size:HEADER.size + size]
            self.waiting = self.waiting[HEADER.size + size:]
            yield packet, device, data


def quiet(command: list[str], timeout: float = 15) -> bool:
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=timeout).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def start_server() -> None:
    if not shutil.which("openrgb"):
        raise Missing
    folder = os.environ.get("XDG_CONFIG_HOME")
    # fails when someone else has just started it: that one is as good
    quiet(["systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}",
           "--description=The lights of your devices (Yakushi)",
           "--property=NoNewPrivileges=yes", "--property=TimeoutStopSec=5",
           *([f"--setenv=XDG_CONFIG_HOME={folder}"] if folder else []),
           "openrgb", "--server", "--server-host", ADDRESS[0], "--noautoconnect"])


@contextmanager
def in_use() -> Iterator[None]:
    """While this is held the server is not stopped; the last one out stops it."""
    fd = os.open(paths.runtime() / "lights.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        try:
            yield
        finally:
            if not settings()["keep"]:
                try:
                    # a failed try gives up the shared lock too, so of two
                    # leaving at once exactly one is the last
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    quiet(["systemctl", "--user", "stop", UNIT + ".service"])
                except BlockingIOError:
                    pass
    finally:
        os.close(fd)


def complain(error: Exception) -> None:
    """Into the shell's log; nobody reads it any more once the page closed."""
    try:
        print(f"yakushi lights: {error}", file=sys.stderr, flush=True)
    except OSError:
        pass


def settings() -> dict:
    """The "lights" section, whole and of the right types."""
    section = config.section("lights")
    devices = section.get("devices")
    return {"on": section.get("on") is not False, "restore": section.get("restore") is not False,
            "keep": section.get("keep") is True,
            "devices": {key: look for key, look in devices.items() if isinstance(look, dict)}
            if isinstance(devices, dict) else {}}


def follows(look: dict) -> bool:
    return any("accent" in str(look.get(part, "")) for part in ("colours", "leds"))


class Lights:
    """The devices, as the server has them and as they are to be."""

    def __init__(self, wait: Callable[[float], None] = time.sleep,
                 tell: Callable[[dict], None] = lambda news: None, putting: bool = True) -> None:
        self.wait = wait                         # sleeps, and stops everything when nobody waits any more
        self.tell = tell
        self.putting = putting                   # a device that is new to the server gets its saved look
        self.settings = settings()
        self.accent = current_accent()
        self.devices: dict[int, Device] = {}
        self.headset: Headset | None = None      # not one of the server's
        self.order: list[int] = []
        self.missing: set[int] = set()           # listed, not described yet
        self.touched: set[str] = set()           # looks to be saved
        self.save_at = 0.0
        self.connect()

    def connect(self) -> None:
        self.tell({"status": "starting"})
        try:
            self.link = Link()
            self.fresh = False
        except OSError:
            start_server()
            self.fresh = True                    # it has yet to look for the devices
            end = time.monotonic() + START
            while True:
                self.wait(0.1)
                try:
                    self.link = Link()
                    break
                except OSError as error:
                    if time.monotonic() > end:
                        raise Lost("OpenRGB does not start") from error
        self.detecting = self.fresh
        self.detected_at = time.monotonic()      # the last sign of it
        self.said_at = 0.0                       # when the page was told
        self.unknown = self.fresh                # the server does not know how the devices look
        self.version = 0
        self.devices, self.order, self.missing = {}, [], set()
        self.link.send(VERSION, data=struct.pack("<I", PROTOCOL))
        self.link.send(FLAGS, data=struct.pack("<I", 1))      # speaks about devices, nothing else
        self.link.send(NAME, data=b"Yakushi\0")
        self.link.send(COUNT)

    # ---- hearing

    def fileno(self) -> int:
        return self.link.socket.fileno()

    def hear(self) -> None:
        for packet, ident, data in self.link.receive():
            try:
                self.take(packet, ident, data)
            except struct.error as error:
                raise Lost("OpenRGB said something this version does not understand") from error

    def take(self, packet: int, ident: int, data: bytes) -> None:
        if packet == VERSION:
            self.version = struct.unpack("<I", data)[0]
            if self.version < PROTOCOL:
                raise Lost("The OpenRGB that is running is too old: 1.0 or newer is needed")
        elif packet == COUNT:
            count = struct.unpack_from("<I", data)[0]
            listed = list(struct.unpack_from(f"<{count}I", data, 4))
            self.order = listed
            self.devices = {i: d for i, d in self.devices.items() if i in listed}
            self.missing = set(listed) - self.devices.keys()
            for i in self.missing:
                self.ask(i)
            if not self.missing:
                self.arrived()
        elif packet == DATA:
            self.described(ident, data[4:])
        elif packet == CHANGED:
            reason = struct.unpack_from("<I", data, 4)[0]
            device = self.devices.get(ident)
            # the echo of what was just sent from here says nothing new
            if device and not device.due and time.monotonic() - device.sent > 0.7:
                if not self.touched:             # `yakushi lights off` from a terminal
                    self.settings = settings()
                    self.tell_settings()
                    if self.headset:             # it does not say so itself
                        self.headset.look_at = min(self.headset.look_at, time.monotonic() + 0.5)
                if reason == 0:                  # only its colours
                    self.ask(ident)
                else:
                    self.described(ident, data[8:])
        elif packet == LIST_CHANGED:
            self.link.send(COUNT)
        elif packet in (DETECT_START, DETECT_PROGRESS):
            if packet == DETECT_START:
                self.unknown = True              # looked for again: nothing is known any more
                self.order, self.devices, self.missing = [], {}, set()
            self.detecting = True
            self.detected_at = time.monotonic()
            r = Reader(data[4:])
            # hundreds of kinds of devices a second: a few names are enough
            if packet == DETECT_PROGRESS and self.detected_at - self.said_at > 0.15:
                self.said_at = self.detected_at
                self.tell({"status": "looking", "percent": min(100, r.one("I")), "what": r.text()})
        elif packet == DETECT_DONE:
            self.found()

    def ask(self, ident: int) -> None:
        self.link.send(DATA, ident, struct.pack("<I", PROTOCOL))

    def found(self) -> None:
        self.detecting = False
        self.link.send(COUNT)

    def described(self, ident: int, data: bytes) -> None:
        if ident not in self.order:
            return
        device = self.devices.get(ident)
        if device:
            if device.due:                       # already on its way to look different
                return
            slots, leds = device.mode.slots if device.mode else [], device.leds
            before, zones = device.told(), device.zones
            device.read(data)
            if self.settings["on"] and [z["count"] for z in zones] != [z["count"] for z in device.zones]:
                device.refill(zones, leds)       # a zone has a new size: the server made it all black
                self.remember(device)
            else:
                device.relink(slots, leds, self.accent)
            if device.told() != before:
                self.tell_devices()
            self.tell_looks()
            return
        device = Device(ident, data)
        self.devices[ident] = device
        self.missing.discard(ident)
        if not self.missing:
            self.arrived()

    def arrived(self) -> None:
        """Every device in the list is described."""
        if self.detecting:                       # the list still grows
            return
        if not self.headset:
            self.find_headset()
        seen: dict[str, int] = {}
        for device in self.all():                # two of the same kind: the second is "... #2"
            seen[device.base] = times = seen.get(device.base, 0) + 1
            device.key = device.base if times == 1 else f"{device.base} #{times}"
            if not device.new:
                continue
            device.new = False
            look = self.settings["devices"].get(device.key, {})
            device.relink(unpack(look.get("colours")), unpack(look.get("leds")), self.accent)
            # a sleeping one is shown as it was left, and gets it when it wakes up
            if self.putting and (self.unknown or device.asleep):
                self.put_back(device)
        self.unknown = True                      # whatever is plugged in from here on
        self.tell_devices()
        self.tell_looks()

    def all(self) -> list[Device]:
        """The ones to be shown: not those hidden in OpenRGB, or with nothing to choose."""
        found = [self.devices[i] for i in self.order if i in self.devices] + ([self.headset] if self.headset else [])
        return [device for device in found if device.modes and not device.flags & HIDDEN]

    @property
    def ready(self) -> bool:
        return self.version > 0 and not self.detecting and not self.missing

    def doubt(self) -> None:
        """Nothing was heard of the search for a while: it was done before
        this end listened."""
        if self.detecting and time.monotonic() - self.detected_at > (8 if self.order else 25):
            self.found()

    # ---- the headset

    def find_headset(self) -> None:
        link = pelta.find()
        if link:
            self.headset = Headset(link)
            try:
                self.headset.attend(self.accent)
            except OSError:                      # unplugged just now
                self.headset = None

    def hear_headset(self) -> None:
        try:
            if self.headset and self.headset.link.turned():
                self.headset.look_at = 0
        except OSError:
            self.headset.look_at = 0

    def attend_headset(self, headset: Headset) -> None:
        before = headset.told(), headset.shown(self.accent)
        try:
            if headset.asleep:                   # it may be on its cable by now
                link = pelta.find()
                if not link:
                    raise OSError("unplugged")
                headset.link = link
            headset.attend(self.accent)
        except OSError:
            self.headset = None
            self.arrived()                       # looks once more: the receiver takes over from the cable
            return
        if before != (headset.told(), headset.shown(self.accent)):
            self.tell_devices()
            self.tell_looks()

    @property
    def sources(self) -> list:
        """What may have something to say."""
        return [self, *([self.headset.link] if self.headset else [])]

    # ---- telling the page

    def tell_settings(self) -> None:
        self.tell({"settings": {key: self.settings[key] for key in ("on", "restore", "keep")}})

    def tell_devices(self) -> None:
        if not self.detecting and not self.missing:
            self.tell_settings()
            self.tell({"devices": [device.told() for device in self.all()]})
            self.tell({"status": "ready"})

    def tell_looks(self) -> None:
        if not self.detecting and not self.missing:
            self.tell({"looks": [device.shown(self.accent) for device in self.all()]})

    # ---- changing

    def flush(self, everything: bool = False) -> float:
        """Send what is due; how long until there is more to do."""
        now, later = time.monotonic(), 60.0
        for device in self.devices.values():
            if device.due:
                left = device.sent + PACE - now
                if left > 0 and not everything:
                    later = min(later, left)
                    continue
                self.push(device)
            elif device.check:
                if now >= device.check:          # was it taken? The server refuses in silence
                    device.check = 0
                    self.ask(device.id)
                else:
                    later = min(later, device.check - now)
        if headset := self.headset:
            if now >= headset.look_at or headset.due and (everything or not headset.asleep):
                self.attend_headset(headset)
            if self.headset:
                later = min(later, max(0.0, self.headset.look_at - now))
        if self.save_at:
            if now >= self.save_at or everything:
                self.save()
            else:
                later = min(later, self.save_at - now)
        return later

    def push(self, device: Device) -> None:
        mode = device.mode
        if mode and "mode" in device.due:
            body = struct.pack("<i", device.active) + mode.packed(self.accent)
            self.link.send(UPDATE_MODE, device.id, struct.pack("<I", len(body) + 4) + body)
        if "leds" in device.due and device.leds:
            body = struct.pack(f"<H{len(device.leds)}I", len(device.leds),
                               *(number(t, self.accent) for t in device.leds))
            self.link.send(UPDATE_LEDS, device.id, struct.pack("<I", len(body) + 4) + body)
        device.due = set()
        device.sent = time.monotonic()
        device.check = device.sent + 0.8

    def remember(self, device: Device) -> None:
        look = device.look()
        if look and look != self.settings["devices"].get(device.key):
            self.settings["devices"][device.key] = look
            self.touched.add(device.key)
            self.save_at = time.monotonic() + SAVE_AFTER

    def save(self, **change: bool) -> None:
        """Only what changed here is written: `sync` or a second Settings may
        have saved something else meanwhile."""
        looks = {key: self.settings["devices"][key] for key in self.touched}
        self.touched, self.save_at = set(), 0

        def merge(section: dict) -> None:
            section |= change
            if looks:
                known = section.get("devices")
                section["devices"] = (known if isinstance(known, dict) else {}) | looks

        self.settings |= change
        try:
            config.update("lights", merge)
        except (OSError, config.NewerConfig) as error:
            complain(error)

    def put_back(self, *devices: Device) -> None:
        """The saved looks on these devices (on all), or the dark."""
        for device in devices or self.all():
            if not self.settings["on"]:
                device.dark()
            elif look := self.settings["devices"].get(device.key):
                device.wear(look)

    def follow(self) -> None:
        """Only the ones that follow the accent."""
        for device in self.all():
            if self.settings["on"] and follows(self.settings["devices"].get(device.key, {})):
                self.put_back(device)

    def switch(self, on: bool) -> None:
        if not on and self.settings["on"]:
            for device in self.all():            # also the ones never set here: they come back the same
                self.remember(device)
        self.save(on=on)
        self.put_back()

    def recolour(self, accent: str) -> None:
        self.accent = accent
        for device in self.all():
            if self.settings["on"] and "accent" in device.leds + (device.mode.slots if device.mode else []):
                device.changed("mode")

    def order_all(self, order: dict) -> None:
        """One order of the page (see the top of this file)."""
        what = order.get("do")
        if what == "set":
            if isinstance(order.get("on"), bool):
                self.switch(order["on"])
            if change := {key: order[key] for key in ("restore", "keep") if isinstance(order.get(key), bool)}:
                self.save(**change)
            self.tell_settings()
        elif what == "accent" and (accent := clean(order.get("colour"))) and accent != "accent":
            if accent != self.accent:
                self.recolour(accent)
        elif what == "rescan":
            self.flush(everything=True)
            self.detecting, self.detected_at = True, time.monotonic()
            self.unknown = True
            self.order, self.devices, self.missing = [], {}, set()
            self.tell({"status": "looking", "percent": 0, "what": ""})
            self.link.send(RESCAN)
        elif what in ("change", "paint", "resize", "store") and self.settings["on"]:
            wanted = order.get("device")
            for device in [d for d in self.all() if wanted is None or d.id == wanted]:
                self.order_one(device, what, order)
        self.tell_looks()

    def order_one(self, device: Device, what: str, order: dict) -> None:
        if what == "resize":
            zone, count = order.get("zone"), order.get("count")
            if type(zone) is int and 0 <= zone < len(device.zones) and type(count) is int:
                low, high = device.zones[zone]["sizes"] or (1, 0)
                if low <= count <= high:
                    # OpenRGB keeps the size itself, and answers with the new device
                    self.link.send(RESIZE, device.id, struct.pack("<ii", zone, count))
                    device.sent = 0
            return
        if what == "store":
            if device.mode and device.mode.has(CAN_STORE):
                self.push(device)
                body = struct.pack("<i", device.active) + device.mode.packed(self.accent)
                self.link.send(SAVE_MODE, device.id, struct.pack("<I", len(body) + 4) + body)
            return
        if what == "change":
            device.change(order)
        elif colour := clean(order.get("colour")):
            leds = order.get("leds")
            device.paint(colour, leds if isinstance(leds, list) else None)
        # a mode that writes itself into the device's memory waits for the end
        # of a drag: that memory wears out
        if order.get("live") and device.mode and device.mode.has(STORES_ITSELF):
            device.due = set()
            return
        if not order.get("live"):
            if device.mode and device.mode.has(STORES_ITSELF):
                device.changed("mode")
            self.remember(device)

    # ---- without a page

    def until_ready(self) -> None:
        end = time.monotonic() + DETECT
        quiet_since = time.monotonic()
        while time.monotonic() < end:
            if select.select([self], [], [], 0.25)[0]:
                self.hear()
                quiet_since = time.monotonic()
            self.doubt()
            # a server that is looking for devices says so all the time
            if self.ready and time.monotonic() - quiet_since > 0.2:
                return
        raise Lost("OpenRGB does not finish looking for devices")

    def finish(self) -> None:
        """Everything out, and time for the slowest device to take it."""
        self.flush(everything=True)
        end = max((d.sent for d in self.devices.values()), default=0) + WRITING
        while (left := end - time.monotonic()) > 0:
            if select.select([self], [], [], left)[0]:
                self.hear()
        self.link.socket.close()


def once(work: Callable[[Lights], None], putting: bool = True) -> None:
    """Do one thing with the devices, without a page. Tried again when the
    server goes away meanwhile (you closed your OpenRGB)."""
    with in_use():
        for attempt in (1, 2):
            try:
                lights = Lights(putting=putting)
                lights.until_ready()
                work(lights)
                lights.finish()
                return
            except Lost as error:
                if attempt == 2:
                    raise SystemExit(f"yakushi lights: {error}") from error
                time.sleep(1)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def restore(slept: bool = False) -> None:
    now = settings()
    wanted = now["restore"] and (now["devices"] or not now["on"])
    if not wanted and not now["keep"]:
        return                                   # nothing was ever set here: OpenRGB is not even started
    if not shutil.which("openrgb"):
        return
    if slept:
        time.sleep(2)                            # USB devices come back one by one

    def work(lights: Lights) -> None:
        if slept and not lights.fresh:           # the server's devices are from before the sleep
            lights.order_all({"do": "rescan"})
            lights.until_ready()
        if wanted:
            lights.put_back()

    once(work, bool(wanted))


def sync() -> None:
    """Follow the accent. The changes of someone trying colours come quickly:
    one runs at a time, and those that waited while the newest colour was
    already on its way find their work done."""
    asked = time.monotonic()                     # the same clock for every process
    now = settings()
    if not now["on"] or not any(map(follows, now["devices"].values())):
        return
    with open(paths.runtime() / "lights-accent", "a+", encoding="utf-8") as done:
        fcntl.flock(done, fcntl.LOCK_EX)
        done.seek(0)
        accent, _, begun = done.read().strip().partition(" ")
        if accent == current_accent() and begun and float(begun) >= asked:
            return
        accent, begun = current_accent(), str(time.monotonic())
        once(Lights.follow)
        done.truncate(0)
        done.write(f"{accent} {begun}\n")


def command(word: str) -> None:
    colour = clean(word)

    def work(lights: Lights) -> None:
        if colour:
            if not lights.settings["on"]:
                lights.switch(True)
            lights.order_all({"do": "paint", "device": None, "leds": None, "colour": colour})
        else:
            lights.switch({"on": True, "off": False}.get(word, not lights.settings["on"]))

    once(work)


class Page:
    """The other end of `stream`."""

    def __init__(self) -> None:
        self.waiting = b""
        self.orders: list[dict] = []
        self.last: dict[str, str] = {}

    def tell(self, news: dict) -> None:
        line = json.dumps(news)
        name = next(iter(news))
        if self.last.get(name) != line:          # nothing is said twice
            self.last[name] = line
            print(line, flush=True)

    def read(self, seconds: float, *others: object) -> list:
        """Wait for orders, or for some of `others`: which ones."""
        ready = select.select([sys.stdin, *others], [], [], max(0, seconds))[0]
        if sys.stdin in ready:
            part = os.read(sys.stdin.fileno(), 65536)
            if not part:
                raise EOFError
            *lines, self.waiting = (self.waiting + part).split(b"\n")
            for line in lines:
                try:
                    order = json.loads(line)
                except ValueError:
                    continue
                if isinstance(order, dict):
                    self.add(order)
        return [other for other in others if other in ready]

    def add(self, order: dict) -> None:
        """While dragging only the newest place of the pointer counts."""
        def same(a: dict) -> dict:
            return {k: v for k, v in a.items() if k not in ("colour", "speed", "brightness", "slots")}

        if self.orders and self.orders[-1].get("live") and order.get("live") and same(self.orders[-1]) == same(order) \
                and self.orders[-1].keys() == order.keys():
            self.orders[-1] = order
        else:
            self.orders.append(order)


def stream() -> None:
    # Quickshell ends the programs of a closed page with SIGKILL. The one it
    # knows only waits; its child reads the same stdin, sees it close, saves
    # and hands the server back.
    if child := os.fork():
        os.waitpid(child, 0)
        return
    os.setsid()

    page = Page()
    lights = None
    with in_use():
        try:
            for attempt in range(4):             # your own OpenRGB may go away; one of ours takes over
                try:
                    lights = Lights(page.read, page.tell)
                    while True:
                        lights.doubt()
                        while page.orders:
                            lights.order_all(page.orders.pop(0))
                        wait = min(lights.flush(), 2 if lights.detecting else 60)
                        for source in page.read(wait, *lights.sources):
                            lights.hear() if source is lights else lights.hear_headset()
                except Lost as error:
                    complain(error)
                    if attempt == 3 or lights is None or not lights.version:
                        page.tell({"status": "failed", "what": str(error)})
                        break
                    lights = None
                    page.read(1)
            while True:
                page.read(3600)
        except Missing:
            page.tell({"status": "missing"})
            try:
                while True:
                    page.read(3600)
            except EOFError:
                pass
        except (EOFError, BrokenPipeError):      # the page closed
            if lights:
                lights.tell = lambda news: None
                try:
                    lights.finish()
                    if not settings()["keep"]:
                        time.sleep(LINGER)       # no new search for the devices when you only looked elsewhere
                except Lost:
                    lights.save()
    os._exit(0)


USAGE = "usage: yakushi-lightsctl.py stream | on | off | toggle | accent | #rrggbb | restore | resume | sync"


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(USAGE)
    word = sys.argv[1]
    try:
        if word == "stream":
            stream()
        elif word in ("restore", "resume"):
            restore(word == "resume")
        elif word == "sync":
            sync()
        elif word in ("on", "off", "toggle") or clean(word):
            command(word)
        else:
            raise SystemExit(USAGE)
    except Missing:
        raise SystemExit("yakushi lights: openrgb is not installed (sudo pacman -S openrgb)") from None
    except KeyboardInterrupt:
        os._exit(130)


if __name__ == "__main__":
    main()
