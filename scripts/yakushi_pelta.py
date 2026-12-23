"""The lights of the ASUS ROG Pelta headset, for yakushi-lightsctl.py.

OpenRGB does not know this headset, so it is spoken to directly, over the HID
interface of its 2.4 GHz receiver (0b05:1b84) or its USB cable (0b05:1b82).
Reports of 64 bytes with the id 0xCC, both ways; an answer starts with the
bytes that asked for it, and what it says starts at byte 5:

    cc 12 00 00 01    receiver: 1 while the headset is there
    cc 12 13          lights on (1) or off (0)
    cc 12 03          effect, brightness (0 to 100), red, green, blue
    cc 51 28 00 00 <effect> <brightness> <red> <green> <blue>
                      sets the lights; the only thing ever changed here

A headset that sleeps answers ff aa and takes no colours. By itself it sends
cc 12 0e when it falls asleep or wakes up; switching it off or on is not
announced. Its battery is read by yakushi-headsetctl.py, and the same udev rule
(packaging/70-yakushi-headset.rules) lets both of them in.

Standard library only.
"""
from __future__ import annotations

import os
import select
import time
from pathlib import Path

HIDRAW = Path("/sys/class/hidraw")
DEV = Path("/dev")
CABLE, RECEIVER = (0x0B05, 0x1B82), (0x0B05, 0x1B84)

STATIC, BREATHING, STROBING, CYCLE = 1, 2, 3, 4
OFF = (STATIC, 0, 0, 0, 0)       # no brightness: this is how it is switched off

SIZE = 64
GET, SET = b"\xcc\x12", b"\xcc\x51"
LINK, LIT, LIGHTS, SLEEP = b"\x00\x00\x01", b"\x13", b"\x03", b"\x0e"
ASLEEP = b"\xff\xaa"
ANSWER = 0.6                     # seconds to wait for an answer (it takes about 0.02)


class Pelta:
    """One open device file. Raises OSError once it is unplugged."""

    def __init__(self, node: Path, receiver: bool) -> None:
        self.receiver = receiver
        self.fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)

    def __del__(self) -> None:
        if hasattr(self, "fd"):
            os.close(self.fd)

    def fileno(self) -> int:
        return self.fd

    def read(self) -> bytes:
        try:
            report = os.read(self.fd, SIZE)
        except BlockingIOError:
            return b""
        if not report:
            raise OSError("unplugged")
        return report

    def turned(self) -> bool:
        """Read what it sent by itself: True when it woke up or fell asleep."""
        return self.read().startswith(GET + SLEEP)

    def ask(self, what: bytes) -> bytes | None:
        """What it says about this, None without an answer."""
        while select.select([self.fd], [], [], 0)[0]:
            self.read()                          # from before: of no interest any more
        os.write(self.fd, (GET + what).ljust(SIZE, b"\0"))
        end = time.monotonic() + ANSWER
        while (left := end - time.monotonic()) > 0:
            if select.select([self.fd], [], [], left)[0]:
                report = self.read()
                if len(report) >= 10 and report.startswith(GET + what):
                    return report[5:10]
        return None

    def lights(self) -> tuple[int, ...] | None:
        """(effect, brightness, red, green, blue), None while it sleeps or is off."""
        if self.receiver and (self.ask(LINK) or b"\0")[0] != 1:
            return None
        lit = self.ask(LIT)
        now = self.ask(LIGHTS) if lit else None
        if not lit or not now or ASLEEP in (lit[:2], now[:2]):
            return None
        return tuple(now) if lit[0] and now[1] else OFF

    def set(self, lights: tuple[int, ...]) -> None:
        effect, brightness, *colour = lights
        if not STATIC <= effect <= CYCLE or not 0 <= brightness <= 100:
            raise ValueError(lights)
        os.write(self.fd, (SET + b"\x28\0\0" + bytes((effect, brightness, *colour))).ljust(SIZE, b"\0"))


def find() -> Pelta | None:
    """The headset, on its cable if it has both. It is several HID devices;
    the one that answers is the right one."""
    nodes = []
    for entry in HIDRAW.glob("hidraw*"):
        try:
            text = (entry / "device/uevent").read_text()
            ids = next(line for line in text.splitlines() if line.startswith("HID_ID="))
            vendor, product = (int(part, 16) for part in ids.split(":")[1:3])
        except (OSError, StopIteration, ValueError):
            continue
        if (vendor, product) in (CABLE, RECEIVER):
            nodes.append(((vendor, product) == RECEIVER, entry.name))
    for receiver, name in sorted(nodes):
        try:
            headset = Pelta(DEV / name, receiver)
            if headset.ask(LINK):
                return headset
        except OSError:                          # no permission yet, or just unplugged
            continue
    return None
