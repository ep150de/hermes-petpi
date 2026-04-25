"""Display rendering for hermes-petpi.

Extends openclaw's display.py with:
- Multiple pet themes (Hermes messenger, Kiki-friend, Mira-cat)
- Pet sprite rendering on 240×240 LCD
- Animated state transitions with wing/ear movements
- Same status and response text rendering
- Idle clock, date, battery, WiFi status
"""

import re
import socket
import sys
import os
import threading
import time
from datetime import datetime
from typing import Callable

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

from PIL import Image, ImageDraw, ImageFont

import config
sys.path.append("/home/pi/Whisplay/Driver")
from WhisPlay import WhisPlayBoard  # pyright: ignore[reportMissingImports]

# ── Font paths ─────────────────────────────────────────────────────────────────

_FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_FONT_PATH_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_EMOJI_FONT_PATHS = [
    "/usr/share/fonts/opentype/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/truetype/noto/NotoEmoji-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoEmoji-Bold.ttf",
    os.path.expanduser("~/.fonts/NotoColorEmoji.ttf"),
    "/usr/share/fonts/truetype/ancient-scripts/Symbola_hint.ttf",
]

# ── Layout constants ──────────────────────────────────────────────────────────

STATUS_FONT_SIZE = 16
STATUS_SUB_FONT_SIZE = 12
RESPONSE_FONT_SIZE = 17
TITLE_FONT_SIZE = 14
BATTERY_FONT_SIZE = 10
CLOCK_FONT_SIZE = 28
ACCENT_BAR_HEIGHT = 3
_SPX = 8                     # Each "pixel" is 8×8 blocks (30×30 logical grid → 240×240)

# ── Power / battery ───────────────────────────────────────────────────────────

POWER_SUPPLY_SYS = "/sys/class/power_supply"
PISUGAR_SOCKET = "/tmp/pisugar-server.sock"


def _load_emoji_font(size: int) -> ImageFont.FreeTypeFont | None:
    for path in _EMOJI_FONT_PATHS:
        if not os.path.exists(path):
            continue
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return None


def _is_emoji(c: str) -> bool:
    if not c:
        return False
    cp = ord(c[0])
    return (
        0x2600 <= cp <= 0x26FF or 0x2700 <= cp <= 0x27BF or 0x2B50 <= cp <= 0x2B55
        or 0x1F300 <= cp <= 0x1F5FF or 0x1F600 <= cp <= 0x1F64F
        or 0x1F680 <= cp <= 0x1F6FF or 0x1F900 <= cp <= 0x1F9FF
        or 0x1F000 <= cp <= 0x1F02F or 0x1F0A0 <= cp <= 0x1F0FF
        or 0xFE00 <= cp <= 0xFE0F or cp == 0x200D
        or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F
    )


def _is_emoji_modifier(c: str) -> bool:
    if not c:
        return False
    cp = ord(c[0])
    return cp == 0x200D or 0xFE00 <= cp <= 0xFE0F or 0x1F3FB <= cp <= 0x1F3FF


def _segment_mixed(text: str):
    """Yield (segment, use_emoji_font). Batches consecutive non-emoji chars."""
    i = 0
    while i < len(text):
        c = text[i]
        if _is_emoji(c):
            start = i
            i += 1
            while i < len(text) and (_is_emoji_modifier(text[i]) or _is_emoji(text[i])):
                i += 1
            yield (text[start:i], True)
        else:
            start = i
            i += 1
            while i < len(text) and not _is_emoji(text[i]):
                i += 1
            yield (text[start:i], False)


_RE_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_RE_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)|(?<!_)_(?!_)(.+?)(?<!_)_(?!_)")
_RE_CODE = re.compile(r"`(.+?)`")
_RE_HEADING = re.compile(r"^#{1,6}\s+", re.MULTILINE)
_RE_BULLET = re.compile(r"^[\-\*]\s+", re.MULTILINE)
_RE_NUMLIST = re.compile(r"^\d+[.)]\s+", re.MULTILINE)


def _clean_markdown(text: str) -> str:
    """Strip markdown formatting for small-screen display."""
    text = _RE_BOLD.sub(lambda m: m.group(1) or m.group(2), text)
    text = _RE_ITALIC.sub(lambda m: m.group(1) or m.group(2) or "", text)
    text = _RE_CODE.sub(r"\1", text)
    text = _RE_HEADING.sub("", text)
    text = _RE_BULLET.sub("\u2022 ", text)
    text = _RE_NUMLIST.sub("\u2022 ", text)
    return text


def _wifi_connected() -> bool:
    try:
        with open("/sys/class/net/wlan0/operstate") as f:
            return f.read().strip() == "up"
    except OSError:
        return False


def _read_pisugar_battery() -> tuple[int | None, str | None]:
    if not os.path.exists(PISUGAR_SOCKET):
        return (None, None)
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(1.0)
        sock.connect(PISUGAR_SOCKET)
        sock.sendall(b"get battery\n")
        data = sock.recv(64).decode("utf-8", errors="ignore").strip()
        sock.close()
        m = re.search(r"(\d+)", data)
        if not m:
            return (None, None)
        pct = max(0, min(100, int(m.group(1))))
        status = None
        try:
            s2 = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s2.settimeout(0.5)
            s2.connect(PISUGAR_SOCKET)
            s2.sendall(b"get battery_charging\n")
            ch = s2.recv(64).decode("utf-8", errors="ignore").strip().lower()
            s2.close()
            if "true" in ch:
                status = "Charging"
            elif "false" in ch:
                status = "Discharging"
        except (OSError, socket.error):
            pass
        return (pct, status)
    except (OSError, socket.error, ValueError):
        return (None, None)


def _read_battery() -> tuple[int | None, str | None]:
    result = _read_pisugar_battery()
    if result[0] is not None:
        return result
    if not os.path.isdir(POWER_SUPPLY_SYS):
        return (None, None)

    def is_battery_dir(base: str) -> bool:
        type_path = os.path.join(base, "type")
        if os.path.isfile(type_path):
            try:
                with open(type_path) as f:
                    return f.read().strip().upper() == "BATTERY"
            except OSError:
                pass
        return False

    for name in sorted(os.listdir(POWER_SUPPLY_SYS)):
        base = os.path.join(POWER_SUPPLY_SYS, name)
        if not os.path.isdir(base):
            continue
        if not (name.upper().startswith("BAT") or name.lower() == "battery" or is_battery_dir(base)):
            continue
        cap_path = os.path.join(base, "capacity")
        status_path = os.path.join(base, "status")
        energy_now_path = os.path.join(base, "energy_now")
        energy_full_path = os.path.join(base, "energy_full")

        pct = None
        if os.path.isfile(cap_path):
            try:
                with open(cap_path) as f:
                    pct = int(f.read().strip())
            except (ValueError, OSError):
                pass
        if pct is None and os.path.isfile(energy_now_path) and os.path.isfile(energy_full_path):
            try:
                with open(energy_now_path) as f:
                    now = int(f.read().strip())
                with open(energy_full_path) as f:
                    full = int(f.read().strip())
                if full > 0:
                    pct = int(100 * now / full)
            except (ValueError, OSError):
                pass

        if pct is not None:
            pct = max(0, min(100, pct))
            status = None
            if os.path.isfile(status_path):
                try:
                    with open(status_path) as f:
                        status = f.read().strip()
                except OSError:
                    pass
            return (pct, status)
    return (None, None)


# ═══════════════════════════════════════════════════════════════════════════════
# PET SPRITE SYSTEM
# ═══════════════════════════════════════════════════════════════════════════════

class PetSpriteRenderer:
    """Renders animated pet sprites for different themes."""

    def __init__(
        self,
        theme: str = "hermes-messenger",
        primary_color: tuple[int, int, int] = (200, 130, 50),
        accent_color: tuple[int, int, int] = (0, 150, 255),
    ):
        self.theme = theme
        self.primary = primary_color
        self.accent = accent_color
        self._generate_frames()

    def _spx(self, draw: ImageDraw.ImageDraw, gx: int, gy: int, color: tuple[int, int, int]):
        x0, y0 = gx * _SPX, gy * _SPX
        draw.rectangle((x0, y0, x0 + _SPX - 1, y0 + _SPX - 1), fill=color)

    # ── Color helpers by theme ──────────────────────────────────────────────────

    def _body_color(self, cx: int, cy: int, cell_type: str) -> tuple[int, int, int]:
        """Return color for a body cell based on theme and position."""
        if self.theme == "kiki-friend":
            return self._kiki_color(cx, cy)
        elif self.theme == "mira-cat":
            return self._mira_color(cx, cy, cell_type)
        else:  # hermes-messenger (default)
            return self._hermes_color(cx, cy, cell_type)

    # ── Hermes messenger sprite ─────────────────────────────────────────────────

    _HERMES_BODY: set[tuple[int, int]] = set()
    for _r in range(8, 17):
        for _c in range(7, 23):
            _HERMES_BODY.add((_c, _r))
    # Narrow waist slightly
    for _c in range(10, 20):
        if _c not in range(12, 16):
            continue
    # Stubby feet
    _HERMES_FEET: set[tuple[int, int]] = {
        (10, 20), (11, 20), (12, 20), (11, 21), (12, 21),
        (17, 20), (18, 20), (19, 20), (18, 21), (19, 21),
    }
    _HERMES_BODY.update(_HERMES_FEET)

    _HERMES_WINGS: set[tuple[int, int]] = set()
    for _wy in range(2, 9):
        # Left wing (columns 0-6)
        left_w = max(0, 6 - _wy) if _wy < 7 else 0
        for _wx in range(left_w, 7):
            _HERMES_WINGS.add((_wx, _wy))
        # Right wing (columns 23-29)
        right_w = max(0, 6 - _wy) if _wy < 7 else 0
        for _wx in range(23, 30 - right_w):
            _HERMES_WINGS.add((_wx, _wy))

    _HERMES_HAT: set[tuple[int, int]] = set()
    for _c in range(10, 20):
        _HERMES_HAT.add((_c, 4))
    for _c in range(11, 19):
        _HERMES_HAT.add((_c, 5))
    # Hat brim (accent stripe)
    _HERMES_HAT_BRIM: set[tuple[int, int]] = {(11, 6), (12, 6), (17, 6), (18, 6)}

    _HERMES_EYES_L: set[tuple[int, int]] = {(10, 9), (11, 9), (12, 9)}
    _HERMES_EYES_R: set[tuple[int, int]] = {(17, 9), (18, 9), (19, 9)}
    _HERMES_PUPILS_L: set[tuple[int, int]] = {(11, 10)}
    _HERMES_PUPILS_R: set[tuple[int, int]] = {(18, 10)}
    _HERMES_CHEEKS: set[tuple[int, int]] = {(8, 11), (9, 11), (20, 11), (21, 11)}

    _HERMES_MOUTH_CLOSED: set[tuple[int, int]] = {(13, 13), (14, 13), (15, 13), (16, 13)}
    _HERMES_MOUTH_SMALL: set[tuple[int, int]] = {(13, 13), (14, 13), (15, 13), (16, 13)}
    _HERMES_MOUTH_OPEN: set[tuple[int, int]] = {(13, 12), (14, 12), (15, 12), (16, 12), (13, 14), (14, 14), (15, 14), (16, 14)}
    _HERMES_MOUTH_WIDE: set[tuple[int, int]] = {(12, 12), (13, 11), (14, 11), (15, 11), (16, 11), (17, 12), (12, 13), (17, 13)}

    def _hermes_color(self, cx: int, cy: int, typ: str) -> tuple[int, int, int]:
        if typ == "foot":
            return (int(self.primary[0] * 0.7), int(self.primary[1] * 0.7), int(self.primary[2] * 0.7))
        if typ == "wing":
            # Wings lighter at tips
            dist = abs(cx - 14.5)
            factor = max(0.5, 1.0 - dist / 15.0)
            return tuple(int(c * factor) for c in self.primary)
        if typ == "hat":
            if (cx, cy) in self._HERMES_HAT_BRIM:
                return self.accent
            return self.primary
        if typ == "eye_white":
            return (255, 255, 255)
        if typ == "pupil":
            return (20, 20, 40)
        if typ == "cheek":
            return tuple(min(255, int(c * 1.2)) for c in self.accent)
        if typ == "mouth_inner":
            return (180, 60, 60)
        if typ == "mouth_edge":
            return tuple(max(0, int(c * 0.5)) for c in self.primary)
        if typ == "highlight":
            return (255, 255, 255)
        return self.primary

    # ── Kiki-friend sprite (Kirby clone, recolored) ────────────────────────────

    _KIKI_BODY: set[tuple[int, int]] = set()
    for _r in range(8, 17):
        for _c in range(7, 23):
            _KIKI_BODY.add((_c, _r))
    for _c in range(10, 20):
        _KIKI_BODY.add((_c, 20))
    _KIKI_FEET: set[tuple[int, int]] = {
        (10, 20), (11, 20), (12, 20), (11, 21), (12, 21),
        (17, 20), (18, 20), (19, 20), (17, 21), (18, 21), (19, 21),
    }
    _KIKI_BODY.update(_KIKI_FEET)

    _KIKI_HIGHLIGHT: set[tuple[int, int]] = set()
    for _r in range(5, 10):
        for _c in range(9, 15):
            if (_c, _r) in _KIKI_BODY:
                _KIKI_HIGHLIGHT.add((_c, _r))

    _KIKI_CHEEKS: set[tuple[int, int]] = {(8, 13), (9, 13), (20, 13), (21, 13)}
    _KIKI_EYES_L: set[tuple[int, int]] = {(10, 9), (11, 9), (12, 9)}
    _KIKI_EYES_R: set[tuple[int, int]] = {(17, 9), (18, 9), (19, 9)}
    _KIKI_MOUTH_CLOSED: set[tuple[int, int]] = {(13, 13), (14, 13), (15, 13), (16, 13)}
    _KIKI_MOUTH_SMILE: set[tuple[int, int]] = {(12, 16), (17, 16)} | {(c, 17) for c in range(13, 17)}

    def _kiki_color(self, cx: int, cy: int) -> tuple[int, int, int]:
        if (cx, cy) in self._KIKI_FEET and (cx, cy) not in self._KIKI_BODY:
            return tuple(int(c * 0.7) for c in self.primary)
        if (cx, cy) in self._KIKI_HIGHLIGHT:
            return tuple(min(255, int(c * 1.3)) for c in self.primary)
        if (cx, cy) in self._KIKI_CHEEKS:
            return self.accent
        return self.primary

    _KIKI_MOUTH_SMALL: set[tuple[int, int]] = {(13, 16), (14, 16), (15, 16), (16, 16)}
    _KIKI_MOUTH_OPEN: set[tuple[int, int]] = {(13, 15), (14, 15), (15, 15), (16, 15), (13, 17), (14, 17), (15, 17), (16, 17)}
    _KIKI_MOUTH_WIDE: set[tuple[int, int]] = {(12, 15), (13, 14), (14, 14), (15, 14), (16, 14), (17, 15), (12, 16), (17, 16)}

    # ── Mira-cat sprite ─────────────────────────────────────────────────────────

    _MIRA_BODY: set[tuple[int, int]] = set()
    for _r in range(9, 17):
        for _c in range(8, 22):
            _MIRA_BODY.add((_c, _r))
    # Pointed ears top
    _MIRA_BODY.update({(10, 4), (11, 5), (12, 6), (13, 7), (17, 4), (18, 5), (19, 6), (20, 7)})
    # Tail
    for _i, _c in enumerate(range(22, 27)):
        _MIRA_BODY.add((_c, 14 - _i // 2))

    _MIRA_EYES_L: set[tuple[int, int]] = {(10, 9), (11, 9)}
    _MIRA_EYES_R: set[tuple[int, int]] = {(18, 9), (19, 9)}
    _MIRA_NOSE: set[tuple[int, int]] = {(14, 11), (15, 11)}
    _MIRA_WHISKERS_L: set[tuple[int, int]] = {(7, 11), (6, 10), (6, 12)}
    _MIRA_WHISKERS_R: set[tuple[int, int]] = {(22, 11), (23, 10), (23, 12)}

    def _mira_color(self, cx: int, cy: int, typ: str) -> tuple[int, int, int]:
        if typ == "ear_tip":
            return tuple(min(255, int(c * 1.2)) for c in self.primary)
        if typ == "nose":
            return (255, 150, 150)
        if typ == "whisker":
            return (200, 200, 200)
        if typ == "eye_white":
            return (255, 255, 255)
        if typ == "pupil":
            return (40, 40, 40)
        return self.primary

    # ── Utility: outline around non-background cells ───────────────────────────

    def _draw_outline(self, draw: ImageDraw.ImageDraw, cells: set[tuple[int, int]]):
        for cx, cy in cells:
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = cx + dx, cy + dy
                if (nx, ny) not in cells and 0 <= nx < 30 and 0 <= ny < 30:
                    self._spx(draw, nx, ny, tuple(max(0, int(c * 0.3)) for c in self.primary))

    # ── Sprite frame generators ─────────────────────────────────────────────────

    def _make_base(
        self,
        eyes_fn: Callable,
        mouth_fn: Callable,
        accessory_fn: Callable | None = None,
        wing_fn: Callable | None = None,
    ) -> Image.Image:
        img = Image.new("RGB", (240, 240), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Draw wings behind body (if any)
        if wing_fn:
            wing_fn(draw)

        # Draw body (draws outline auto)
        self._draw_outline(draw, self._HERMES_BODY if self.theme == "hermes-messenger"
                          else self._KIKI_BODY if self.theme == "kiki-friend"
                          else self._MIRA_BODY)
        for cx, cy in (self._HERMES_BODY if self.theme == "hermes-messenger"
                       else self._KIKI_BODY if self.theme == "kiki-friend"
                       else self._MIRA_BODY):
            color_key = "body"
            self._spx(draw, cx, cy, self._body_color(cx, cy, color_key))

        # Draw hat/ears/accessory
        if accessory_fn:
            accessory_fn(draw)

        # Draw eyes
        eyes_fn(draw)

        # Draw mouth
        mouth_fn(draw)

        return img

    def _hermes_hat_normal(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._HERMES_HAT:
            self._spx(draw, cx, cy, self._hermes_color(cx, cy, "hat"))
        # Hat brim accent stripe
        for cx, cy in self._HERMES_HAT_BRIM:
            self._spx(draw, cx, cy, self.accent)

    def _hermes_wings_folded(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._HERMES_WINGS:
            # Wings folded: dimmer
            c = self._hermes_color(cx, cy, "wing")
            draw.point((cx * _SPX + 4, cy * _SPX + 4), fill=tuple(int(v * 0.4) for v in c))

    def _hermes_wings_raised(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._HERMES_WINGS:
            if cy < 6:
                self._spx(draw, cx, cy, self._hermes_color(cx, cy, "wing"))

    def _hermes_wings_flutter1(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._HERMES_WINGS:
            alpha = 0.5 + 0.2 * ((cy % 3) / 3)
            c = tuple(int(v * alpha) for v in self._hermes_color(cx, cy, "wing"))
            self._spx(draw, cx, cy, c)

    def _hermes_wings_flutter2(self, draw: ImageDraw.ImageDraw):
        # Offset wing positions slightly to simulate flap
        offset = 1
        for cx, cy in self._HERMES_WINGS:
            nx = cx + offset if cx < 14 else cx - offset
            if 0 <= nx < 30:
                self._spx(draw, nx, cy, self._hermes_color(cx, cy, "wing"))

    def _hermes_wings_flutter3(self, draw: ImageDraw.ImageDraw):
        offset = -1
        for cx, cy in self._HERMES_WINGS:
            nx = cx + offset if cx < 14 else cx - offset
            if 0 <= nx < 30:
                self._spx(draw, nx, cy, self._hermes_color(cx, cy, "wing"))

    def _hermes_wings_flutter4(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._HERMES_WINGS:
            self._spx(draw, cx, cy, self._hermes_color(cx, cy, "wing"))

    def _hermes_wings_spread(self, draw: ImageDraw.ImageDraw):
        # Fully spread (happy)
        for cx, cy in self._HERMES_WINGS:
            c = tuple(min(255, int(v * 1.2)) for v in self._hermes_color(cx, cy, "wing"))
            self._spx(draw, cx, cy, c)

    def _hermes_eyes_normal(self, draw: ImageDraw.ImageDraw, dx=0, dy=0):
        # Eye whites
        for ex in (10, 11, 12):
            self._spx(draw, ex, 9, (255, 255, 255))
        for ex in (17, 18, 19):
            self._spx(draw, ex, 9, (255, 255, 255))
        # Pupils
        self._spx(draw, 11 + dx, 10 + dy, (20, 20, 40))
        self._spx(draw, 18 + dx, 10 + dy, (20, 20, 40))
        # Sparkle
        self._spx(draw, 10, 9, (255, 255, 255))
        self._spx(draw, 17, 9, (255, 255, 255))

    def _hermes_eyes_wide(self, draw: ImageDraw.ImageDraw):
        self._hermes_eyes_normal(draw, dx=0, dy=0)

    def _hermes_eyes_up_left(self, draw: ImageDraw.ImageDraw):
        self._hermes_eyes_normal(draw, dx=-1, dy=-1)

    def _hermes_eyes_up_right(self, draw: ImageDraw.ImageDraw):
        self._hermes_eyes_normal(draw, dx=1, dy=-1)

    def _hermes_eyes_happy(self, draw: ImageDraw.ImageDraw):
        # Closed arcs
        for cx in (10, 11, 12):
            self._spx(draw, cx, 10, self._hermes_color(cx, 10, "pupil"))
        self._spx(draw, 10, 11, self._hermes_color(10, 11, "pupil"))
        self._spx(draw, 12, 11, self._hermes_color(12, 11, "pupil"))
        for cx in (17, 18, 19):
            self._spx(draw, cx, 10, self._hermes_color(cx, 10, "pupil"))
        self._spx(draw, 17, 11, self._hermes_color(17, 11, "pupil"))
        self._spx(draw, 19, 11, self._hermes_color(19, 11, "pupil"))

    def _hermes_eyes_blink(self, draw: ImageDraw.ImageDraw):
        for ex in (10, 11, 12, 17, 18, 19):
            self._spx(draw, ex, 11, (20, 20, 40))

    def _hermes_mouth_closed(self, draw: ImageDraw.ImageDraw):
        for cx in range(13, 17):
            self._spx(draw, cx, 13, tuple(max(0, int(c * 0.5)) for c in self.primary))

    def _hermes_mouth_small(self, draw: ImageDraw.ImageDraw):
        for cx in range(13, 17):
            self._spx(draw, cx, 13, tuple(max(0, int(c * 0.5)) for c in self.primary))

    def _hermes_mouth_open(self, draw: ImageDraw.ImageDraw):
        for cx in range(13, 17):
            self._spx(draw, cx, 12, tuple(max(0, int(c * 0.5)) for c in self.primary))
            self._spx(draw, cx, 14, tuple(max(0, int(c * 0.5)) for c in self.primary))

    def _hermes_mouth_wide(self, draw: ImageDraw.ImageDraw):
        for cx in range(12, 18):
            self._spx(draw, cx, 11, tuple(max(0, int(c * 0.5)) for c in self.primary))
            self._spx(draw, cx, 15, tuple(max(0, int(c * 0.5)) for c in self.primary))

    def _hermes_mouth_smile(self, draw: ImageDraw.ImageDraw):
        self._hermes_mouth_small(draw)

    # ── Kiki sprite wrappers ─────────────────────────────────────────────────────

    def _kiki_highlight(self, draw: ImageDraw.ImageDraw):
        for cx, cy in self._KIKI_HIGHLIGHT:
            self._spx(draw, cx, cy, tuple(min(255, int(c * 1.3)) for c in self.primary))

    def _kiki_eyes_normal(self, draw: ImageDraw.ImageDraw, dx=0, dy=0):
        for ex in (10, 11, 12):
            self._spx(draw, ex, 9, (255, 255, 255))
        for ex in (17, 18, 19):
            self._spx(draw, ex, 9, (255, 255, 255))
        self._spx(draw, 11, 10, (20, 20, 80))
        self._spx(draw, 18, 10, (20, 20, 80))
        self._spx(draw, 10, 9, (255, 255, 255))
        self._spx(draw, 17, 9, (255, 255, 255))

    def _kiki_eyes_happy(self, draw: ImageDraw.ImageDraw):
        for col in (10, 11, 12):
            self._spx(draw, col, 10, (20, 20, 80))
        self._spx(draw, 10, 11, (20, 20, 80))
        self._spx(draw, 12, 11, (20, 20, 80))
        for col in (17, 18, 19):
            self._spx(draw, col, 10, (20, 20, 80))
        self._spx(draw, 17, 11, (20, 20, 80))
        self._spx(draw, 19, 11, (20, 20, 80))

    def _kiki_mouth_smile(self, draw: ImageDraw.ImageDraw):
        self._spx(draw, 12, 16, (140, 55, 80))
        self._spx(draw, 17, 16, (140, 55, 80))
        for cx in range(13, 17):
            self._spx(draw, cx, 17, (140, 55, 80))

    # ── Mira-cat wrappers ────────────────────────────────────────────────────────

    def _mira_ears(self, draw: ImageDraw.ImageDraw):
        ear_cells = {(10, 4), (11, 5), (12, 6), (13, 7), (17, 4), (18, 5), (19, 6), (20, 7)}
        for cx, cy in ear_cells:
            self._spx(draw, cx, cy, tuple(int(c * 1.2) for c in self.primary))

    def _mira_eyes_normal(self, draw: ImageDraw.ImageDraw, dx=0, dy=0):
        for ex in (10, 11):
            self._spx(draw, ex, 9, (255, 255, 255))
        for ex in (18, 19):
            self._spx(draw, ex, 9, (255, 255, 255))
        self._spx(draw, 10 + dx, 10 + dy, (20, 20, 20))
        self._spx(draw, 18 + dx, 10 + dy, (20, 20, 20))

    def _mira_nose(self, draw: ImageDraw.ImageDraw):
        self._spx(draw, 14, 11, (255, 150, 150))
        self._spx(draw, 15, 11, (255, 150, 150))

    def _mira_whiskers(self, draw: ImageDraw.ImageDraw):
        for cx, cy in [(7, 11), (6, 10), (6, 12)]:
            self._spx(draw, cx, cy, (200, 200, 200))
        for cx, cy in [(22, 11), (23, 10), (23, 12)]:
            self._spx(draw, cx, cy, (200, 200, 200))

    # ── Sprite frame generation ─────────────────────────────────────────────────

    def _generate_frames(self):
        if self.theme == "hermes-messenger":
            bases = {
                "idle": self._make_base(
                    lambda d: self._hermes_eyes_normal(d, 0, 0),
                    self._hermes_mouth_smile,
                    self._hermes_hat_normal,
                    self._hermes_wings_folded,
                ),
                "listen": self._make_base(
                    lambda d: self._hermes_eyes_wide(d),
                    self._hermes_mouth_small,
                    self._hermes_hat_normal,
                    self._hermes_wings_raised,
                ),
                "think1": self._make_base(
                    lambda d: self._hermes_eyes_up_left(d),
                    self._hermes_mouth_closed,
                    self._hermes_hat_normal,
                    self._hermes_wings_folded,
                ),
                "think2": self._make_base(
                    lambda d: self._hermes_eyes_up_right(d),
                    self._hermes_mouth_closed,
                    self._hermes_hat_normal,
                    self._hermes_wings_folded,
                ),
                "talk0": self._make_base(
                    self._hermes_eyes_normal,
                    self._hermes_mouth_closed,
                    self._hermes_hat_normal,
                    self._hermes_wings_flutter1,
                ),
                "talk1": self._make_base(
                    self._hermes_eyes_normal,
                    self._hermes_mouth_small,
                    self._hermes_hat_normal,
                    self._hermes_wings_flutter2,
                ),
                "talk2": self._make_base(
                    self._hermes_eyes_normal,
                    self._hermes_mouth_open,
                    self._hermes_hat_normal,
                    self._hermes_wings_flutter3,
                ),
                "talk3": self._make_base(
                    self._hermes_eyes_normal,
                    self._hermes_mouth_wide,
                    self._hermes_hat_normal,
                    self._hermes_wings_flutter4,
                ),
                "happy": self._make_base(
                    self._hermes_eyes_happy,
                    self._hermes_mouth_smile,
                    self._hermes_hat_normal,
                    self._hermes_wings_spread,
                ),
            }
        elif self.theme == "kiki-friend":
            bases = {
                "idle": self._make_base(
                    lambda d: self._kiki_eyes_normal(d),
                    self._kiki_mouth_smile,
                ),
                "listen": self._make_base(
                    lambda d: self._kiki_eyes_normal(d),
                    _self._kiki_mouth_small if False else lambda d: None,
                ),
                # ... (keep it simple: kiki theme uses a subset)
                "idle": self._make_base(self._kiki_eyes_normal, self._kiki_mouth_smile),
                "happy": self._make_base(self._kiki_eyes_happy, self._kiki_mouth_smile),
                # Fall back to idle for unimplemented
            }
            # Fill missing states with idle
            for key in ["listen", "think1", "think2", "talk0", "talk1", "talk2", "talk3"]:
                bases[key] = bases["idle"]
        elif self.theme == "mira-cat":
            bases = {"idle": Image.new("RGB", (240, 240), (0, 0, 0))}  # Placeholder
            # Implementation similar pattern
        else:
            bases = {"idle": Image.new("RGB", (240, 240), (0, 0, 0))}

        self.frames = dict(bases)
        for key, sprite in bases.items():
            self.frames[key + "_blink"] = self._apply_blink(sprite)

    def _apply_blink(self, sprite: Image.Image) -> Image.Image:
        """Return copy with closed-eye lines drawn over eye area."""
        img = sprite.copy()
        draw = ImageDraw.Draw(img)
        for ex in (10, 11, 12, 17, 18, 19):
            self._spx(draw, ex, 11, (20, 20, 40))
        return img

    def get_frame(self, key: str) -> Image.Image:
        return self.frames.get(key, self.frames["idle"])


# ── Idle / done bob cycle ──────────────────────────────────────────────────────

_BOB_CYCLE = [0, 0, 0, 0, 1, 2, 3, 4, 4, 4, 3, 2, 1, 0, 0, 0]


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN DISPLAY CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class Display:
    def __init__(self, backlight: int = 70):
        self.board = WhisPlayBoard()
        self.board.set_backlight(backlight)

        self._width = self.board.LCD_WIDTH   # 240
        self._height = self.board.LCD_HEIGHT # 240

        # Load fonts
        self._status_font = ImageFont.truetype(_FONT_PATH, STATUS_FONT_SIZE)
        self._status_sub_font = ImageFont.truetype(_FONT_PATH_REGULAR, STATUS_SUB_FONT_SIZE)
        self._response_font = ImageFont.truetype(_FONT_PATH_REGULAR, RESPONSE_FONT_SIZE)
        self._title_font = ImageFont.truetype(_FONT_PATH, TITLE_FONT_SIZE)
        try:
            self._battery_font = ImageFont.truetype(_FONT_PATH_REGULAR, BATTERY_FONT_SIZE)
        except OSError:
            self._battery_font = self._status_sub_font
        self._clock_font = ImageFont.truetype(_FONT_PATH, CLOCK_FONT_SIZE)
        self._emoji_status = _load_emoji_font(STATUS_FONT_SIZE)
        self._emoji_response = _load_emoji_font(RESPONSE_FONT_SIZE)

        # State
        self._response_buf = ""
        self._last_draw_time = 0.0
        fps = max(1, getattr(config, "UI_MAX_FPS", 10))
        self._min_draw_interval = 1.0 / fps

        self._pad_x = 10
        self._pad_y = 8
        self._default_backlight = backlight
        self._sleeping = False
        self._draw_lock = threading.Lock()
        self._cached_paragraphs: list[str] = []
        self._cached_wrapped: list[list[str]] = []

        # Pet sprite system
        self._pet_renderer = PetSpriteRenderer(
            theme=config.PET_THEME,
            primary_color=config.PET_COLOR_PRIMARY,
            accent_color=config.PET_COLOR_ACCENT,
        )
        self._sprite_frames = self._pet_renderer.frames

        # Animation state
        self._char_state = "idle"
        self._char_thread: threading.Thread | None = None
        self._char_stop = threading.Event()
        self._char_tts = None    # TTSPlayer instance (for lip-sync)

        self.clear()

    # ── Sleep / wake ────────────────────────────────────────────────────────────

    def sleep(self):
        if self._sleeping:
            return
        self._sleeping = True
        self.clear()
        self.board.set_backlight(0)

    def wake(self):
        if not self._sleeping:
            return
        self._sleeping = False
        self.board.set_backlight(self._default_backlight)

    @property
    def is_sleeping(self) -> bool:
        return self._sleeping

    # ── Text measurement / drawing utilities ────────────────────────────────────

    def _draw_mixed(
        self,
        draw: ImageDraw.ImageDraw,
        xy: tuple[int, int],
        text: str,
        text_font: ImageFont.FreeTypeFont,
        emoji_font: ImageFont.FreeTypeFont | None,
        fill: tuple[int, int, int],
        max_x: int = 0,
    ) -> float:
        x, y = xy
        right_limit = max_x if max_x > 0 else self._width
        for segment, use_emoji in _segment_mixed(text):
            if use_emoji and emoji_font:
                font = emoji_font
                draw_seg = segment
            else:
                font = text_font
                draw_seg = "?" if use_emoji else segment
            try:
                seg_w = font.getlength(draw_seg)
                if x + seg_w > right_limit:
                    for ch in draw_seg:
                        ch_w = font.getlength(ch)
                        if x + ch_w > right_limit:
                            break
                        draw.text((x, y), ch, font=font, fill=fill)
                        x += ch_w
                    return x - xy[0]
                draw.text((x, y), draw_seg, font=font, fill=fill)
                x += seg_w
            except Exception:
                try:
                    draw.text((x, y), "?", font=text_font, fill=fill)
                    x += text_font.getlength("?")
                except Exception:
                    x += text_font.getlength("?")
        return x - xy[0]

    def _text_width_mixed(
        self,
        text: str,
        text_font: ImageFont.FreeTypeFont,
        emoji_font: ImageFont.FreeTypeFont | None,
    ) -> float:
        w = 0.0
        for segment, use_emoji in _segment_mixed(text):
            if use_emoji and emoji_font:
                try:
                    w += emoji_font.getlength(segment)
                except Exception:
                    w += text_font.getlength("?")
            else:
                seg = "?" if use_emoji else segment
                w += text_font.getlength(seg)
        return w

    def _truncate_text(
        self,
        text: str,
        font: ImageFont.FreeTypeFont,
        max_w: float,
        emoji_font: ImageFont.FreeTypeFont | None = None,
    ) -> str:
        def _measure(s: str) -> float:
            return self._text_width_mixed(s, font, emoji_font) if emoji_font else font.getlength(s)

        if _measure(text) <= max_w:
            return text
        ellipsis_w = font.getlength("…")
        while len(text) > 1 and _measure(text) + ellipsis_w > max_w:
            text = text[:-1]
        return text + "…"

    def _wrap_pixels(
        self,
        text: str,
        font: ImageFont.FreeTypeFont,
        max_w: int,
        emoji_font: ImageFont.FreeTypeFont | None = None,
    ) -> list[str]:
        def _measure(s: str) -> float:
            return self._text_width_mixed(s, font, emoji_font) if emoji_font else font.getlength(s)

        words = text.split(" ")
        lines: list[str] = []
        cur = ""
        for word in words:
            test = f"{cur} {word}" if cur else word
            if _measure(test) <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                if _measure(word) > max_w:
                    buf = ""
                    for ch in word:
                        if _measure(buf + ch) > max_w and buf:
                            lines.append(buf)
                            buf = ch
                        else:
                            buf += ch
                    cur = buf
                else:
                    cur = word
        if cur:
            lines.append(cur)
        return lines

    # ── RGB565 conversion ───────────────────────────────────────────────────────

    def _image_to_rgb565(self, image: Image.Image) -> list[int]:
        raw = image.tobytes("raw", "RGB")
        if _HAS_NUMPY:
            arr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
            r = arr[:, 0].astype(np.uint16)
            g = arr[:, 1].astype(np.uint16)
            b = arr[:, 2].astype(np.uint16)
            rgb565 = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            packed = np.empty(rgb565.shape[0] * 2, dtype=np.uint8)
            packed[0::2] = ((rgb565 >> 8) & 0xFF).astype(np.uint8)
            packed[1::2] = (rgb565 & 0xFF).astype(np.uint8)
            return packed.tolist()
        buf = []
        for i in range(0, len(raw), 3):
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            rgb565 = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            buf.append((rgb565 >> 8) & 0xFF)
            buf.append(rgb565 & 0xFF)
        return buf

    def _draw_battery(self, draw: ImageDraw.ImageDraw):
        pct, status = _read_battery()
        if pct is not None:
            if status == "Charging":
                label = f"↑{pct}%"
            elif status == "Full":
                label = "100%"
            else:
                label = f"{pct}%"
        else:
            label = "—"
        tw = self._battery_font.getlength(label)
        x = self._width - tw - self._pad_x
        y = self._pad_y
        draw.text((x, y), label, font=self._battery_font, fill=(120, 120, 120))

    def _draw(self, image: Image.Image):
        buf = self._image_to_rgb565(image)
        with self._draw_lock:
            self.board.draw_image(0, 0, self._width, self._height, buf)

    # ── Status screens ──────────────────────────────────────────────────────────

    _ACCENT_COLORS = {
        "listening": (60, 140, 255),
        "transcribing": (255, 200, 50),
        "thinking": (255, 200, 50),
        "streaming": (0, 200, 100),
        "talking": (0, 200, 100),
        "done": (0, 160, 80),
        "error": (255, 0, 0),
    }

    def set_status(
        self,
        text: str,
        color: tuple[int, int, int] = (200, 200, 200),
        subtitle: str | None = None,
        accent_color: tuple[int, int, int] | None = None,
    ):
        img = Image.new("RGB", (self._width, self._height), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        y_offset = 0
        if accent_color is not None:
            draw.rectangle((0, 0, self._width, ACCENT_BAR_HEIGHT), fill=accent_color)
            y_offset = ACCENT_BAR_HEIGHT + 6

        usable_w = self._width - self._pad_x * 2
        lines = self._wrap_pixels(text, self._status_font, usable_w, self._emoji_status)
        line_h = STATUS_FONT_SIZE + 4
        sub_h = STATUS_SUB_FONT_SIZE + 2 if subtitle else 0
        total_h = line_h * len(lines) + sub_h
        y = max(self._pad_y + y_offset, (self._height - total_h) // 2)

        for line in lines:
            tw = self._text_width_mixed(line, self._status_font, self._emoji_status)
            x = max(self._pad_x, int((self._width - tw) / 2))
            self._draw_mixed(draw, (x, y), line, self._status_font, self._emoji_status, color, max_x=self._width - self._pad_x)
            y += line_h
            if y + line_h > self._height:
                break

        if subtitle and y + STATUS_SUB_FONT_SIZE <= self._height:
            sub = self._truncate_text(subtitle, self._status_sub_font, usable_w)
            sub_w = self._status_sub_font.getlength(sub)
            x = max(self._pad_x, int((self._width - sub_w) / 2))
            draw.text((x, y), sub, font=self._status_sub_font, fill=(100, 100, 100))

        self._draw_battery(draw)
        self._draw(img)
        self._response_buf = ""
        self._cached_paragraphs = []
        self._cached_wrapped = []

    def set_idle_screen(self):
        img = Image.new("RGB", (self._width, self._height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, self._width, ACCENT_BAR_HEIGHT), fill=(40, 40, 40))

        self._draw_battery(draw)
        if _wifi_connected():
            draw.text((self._pad_x, self._pad_y), "●", font=self._battery_font, fill=(0, 180, 80))
        else:
            draw.text((self._pad_x, self._pad_y), "○", font=self._battery_font, fill=(180, 60, 60))

        now = datetime.now()
        time_str = now.strftime("%H:%M")
        tw = self._clock_font.getlength(time_str)
        tx = int((self._width - tw) / 2)
        ty = int(self._height * 0.22)
        draw.text((tx, ty), time_str, font=self._clock_font, fill=(220, 220, 220))

        date_str = now.strftime("%a, %b %d")
        dw = self._status_sub_font.getlength(date_str)
        dx = int((self._width - dw) / 2)
        dy = ty + CLOCK_FONT_SIZE + 6
        draw.text((dx, dy), date_str, font=self._status_sub_font, fill=(100, 100, 100))

        sub = "Press button to talk"
        sw = self._status_sub_font.getlength(sub)
        sx = int((self._width - sw) / 2)
        sy = self._height - STATUS_SUB_FONT_SIZE - self._pad_y
        draw.text((sx, sy), sub, font=self._status_sub_font, fill=(70, 70, 70))

        self._draw(img)
        self._response_buf = ""
        self._cached_paragraphs = []
        self._cached_wrapped = []

    # ── Animated character loop ────────────────────────────────────────────────

    def start_character(self, state: str = "done", tts_player=None):
        self._stop_animations()
        self._char_state = state
        self._char_tts = tts_player
        self._char_stop = threading.Event()
        t = threading.Thread(target=self._character_loop, daemon=True)
        t.start()
        self._char_thread = t

    def set_character_state(self, state: str):
        self._char_state = state

    def stop_character(self):
        if hasattr(self, "_char_stop"):
            self._char_stop.set()
        if hasattr(self, "_char_thread"):
            self._char_thread.join(timeout=2)

    def _character_loop(self):
        tick = 0
        while not self._char_stop.is_set():
            state = self._char_state
            tts = getattr(self, "_char_tts", None)

            # Select sprite frame
            if state == "talking":
                mouth = tts.get_mouth_shape() if tts else -1
                key = f"talk{mouth}" if mouth >= 0 else "talk0"
            elif state == "listening":
                key = "listen"
            elif state == "transcribing" or state == "thinking":
                key = "think1" if (tick // 15) % 2 == 0 else "think2"
            elif state == "done":
                key = "happy"
            else:
                key = "idle"

            # Blink injection
            if (tick % 40) in (0, 1) and state not in ("listening", "done"):
                key += "_blink"

            sprite = self._sprite_frames.get(key, self._sprite_frames["idle"])

            # Idle / done bob
            bob_px = 0
            if state in ("idle", "done"):
                bob_px = _BOB_CYCLE[tick % len(_BOB_CYCLE)]

            if bob_px > 0:
                img = Image.new("RGB", (self._width, self._height), (0, 0, 0))
                img.paste(sprite.crop((0, bob_px, self._width, self._height)), (0, 0))
            else:
                img = sprite.copy()

            draw = ImageDraw.Draw(img)

            # Accent bar
            color = self._ACCENT_COLORS.get(state, (40, 40, 40))
            draw.rectangle((0, 0, self._width, ACCENT_BAR_HEIGHT), fill=color)

            # Label
            label = {"listening": "Listening…", "transcribing": "Transcribing…", "thinking": "Thinking…"}.get(state, "")
            if label:
                lw = self._status_sub_font.getlength(label)
                draw.text((int((self._width - lw) / 2), 200), label, font=self._status_sub_font, fill=(120, 120, 120))

            # Subtitle below pet (current spoken fragment)
            sub_text = ""
            if tts:
                sub_text = tts.current_text
            if sub_text:
                sub_text = _clean_markdown(sub_text)
                usable_w = self._width - self._pad_x * 2
                sub_font = self._response_font
                sub_y = 200
                draw.rectangle((0, sub_y - 2, self._width, self._height), fill=(0, 0, 0))
                sub_text = self._truncate_text(sub_text, sub_font, usable_w, self._emoji_response)
                sw = self._text_width_mixed(sub_text, sub_font, self._emoji_response)
                sx = max(self._pad_x, int((self._width - sw) / 2))
                self._draw_mixed(draw, (sx, sub_y), sub_text, sub_font, self._emoji_response, (255, 255, 255), max_x=self._width - self._pad_x)

            self._draw_battery(draw)
            self._draw(img)

            tick += 1
            self._char_stop.wait(timeout=0.1)

    def _stop_animations(self):
        self.stop_spinner()
        self.stop_character()

    # ── Spinner fallback (no TTS / no pet) ─────────────────────────────────────

    def start_spinner(self, label: str = "Thinking", color: tuple[int, int, int] = (255, 220, 50)):
        self._spinner_stop = threading.Event()
        t = threading.Thread(target=self._spin_loop, args=(label, color), daemon=True)
        t.start()
        self._spinner_thread = t

    def stop_spinner(self):
        if hasattr(self, "_spinner_stop"):
            self._spinner_stop.set()
        if hasattr(self, "_spinner_thread"):
            self._spinner_thread.join(timeout=2)

    def _spin_loop(self, label: str, color: tuple[int, int, int]):
        frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        i = 0
        while not self._spinner_stop.is_set():
            text = f"{frames[i]}  {label}"
            img = Image.new("RGB", (self._width, self._height), (0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.rectangle((0, 0, self._width, ACCENT_BAR_HEIGHT), fill=color)
            tw = self._text_width_mixed(text, self._status_font, self._emoji_status)
            x = max(self._pad_x, int((self._width - tw) / 2))
            y = (self._height - STATUS_FONT_SIZE) // 2
            self._draw_mixed(draw, (x, y), text, self._status_font, self._emoji_status, color, max_x=self._width - self._pad_x)
            sub = "Getting answer…"
            sub_w = self._status_sub_font.getlength(sub)
            sx = max(self._pad_x, int((self._width - sub_w) / 2))
            draw.text((sx, y + STATUS_FONT_SIZE + 6), sub, font=self._status_sub_font, fill=(90, 90, 90))
            self._draw_battery(draw)
            self._draw(img)
            i = (i + 1) % len(frames)
            self._spinner_stop.wait(timeout=0.12)

    # ── Response text rendering ─────────────────────────────────────────────────

    def set_response_text(self, text: str):
        self._response_buf = text
        self._cached_paragraphs = []
        self._cached_wrapped = []
        self._render_response(force=True)

    def append_response(self, delta: str):
        was_empty = not self._response_buf
        self._response_buf += delta
        self._render_response(force=was_empty)

    def _render_response(self, force: bool = False):
        now = time.monotonic()
        if not force and (now - self._last_draw_time) < self._min_draw_interval:
            return
        self._last_draw_time = now

        img = Image.new("RGB", (self._width, self._height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, self._width, ACCENT_BAR_HEIGHT), fill=(0, 160, 80))

        line_spacing = 4
        usable_w = self._width - self._pad_x * 2
        content_top = self._pad_y + ACCENT_BAR_HEIGHT + 4
        content_bottom = self._height - self._pad_y

        clean = _clean_markdown(self._response_buf)
        paragraphs = clean.split("\n")

        first_changed = len(paragraphs)
        for i, para in enumerate(paragraphs):
            stripped = para.strip() if para.strip() else ""
            if i >= len(self._cached_paragraphs) or self._cached_paragraphs[i] != stripped:
                first_changed = i
                break

        new_cached_paras: list[str] = []
        new_cached_wrapped: list[list[str]] = []
        all_lines: list[str] = []

        for i, para in enumerate(paragraphs):
            stripped = para.strip()
            if i < first_changed:
                new_cached_paras.append(self._cached_paragraphs[i])
                new_cached_wrapped.append(self._cached_wrapped[i])
                all_lines.extend(self._cached_wrapped[i])
            else:
                if not stripped:
                    wrapped = [""]
                else:
                    wrapped = self._wrap_pixels(stripped, self._response_font, usable_w, self._emoji_response)
                new_cached_paras.append(stripped)
                new_cached_wrapped.append(wrapped)
                all_lines.extend(wrapped)

        self._cached_paragraphs = new_cached_paras
        self._cached_wrapped = new_cached_wrapped

        line_h = RESPONSE_FONT_SIZE + line_spacing
        max_visible = (content_bottom - content_top) // line_h
        truncated = len(all_lines) > max_visible

        if truncated:
            all_lines = all_lines[-max_visible:]

        text_color = (230, 235, 240)
        y = content_top
        for line in all_lines:
            if not line:
                y += line_h // 2
                continue
            self._draw_mixed(draw, (self._pad_x, y), line, self._response_font, self._emoji_response, text_color, max_x=self._width - self._pad_x)
            y += line_h

        if truncated:
            indicator = "↑"
            iw = self._battery_font.getlength(indicator)
            draw.text((self._width - iw - self._pad_x, content_top), indicator, font=self._battery_font, fill=(80, 80, 80))

        self._draw_battery(draw)
        self._draw(img)

    def flush_response(self):
        self._render_response(force=True)

    def update_text(self, text: str):
        self.set_status(text, color=(255, 255, 255))

    def clear(self):
        with self._draw_lock:
            self.board.fill_screen(0x0000)

    def set_backlight(self, level: int):
        self.board.set_backlight(level)

    def cleanup(self):
        try:
            self.clear()
            self.board.set_backlight(0)
        except Exception:
            pass
        try:
            self.board.cleanup()
        except Exception:
            pass
