#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

Deterministic, standard-library-only cartoon renderer. Draws one square
1024x1024 PNG to /output/entry.png: a prim orange tabby sitting beside a
tipped coffee mug, wearing its most convincing innocent face while a trail
of coffee paw prints leads straight to its stained paw.

The scene is built from flat vector shapes (scanline polygon fills) rendered
at 2x and box-downsampled, so edges stay clean without any imaging library.
No randomness, no clock, no network, no model calls: same bytes every run.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor
W = SIZE * SS
H = SIZE * SS


def rgb(hexstr):
    return bytes((int(hexstr[0:2], 16), int(hexstr[2:4], 16), int(hexstr[4:6], 16)))


# Palette -----------------------------------------------------------------
WALL_TOP = rgb("f6e3c2")
WALL_BOT = rgb("eed3ac")
TILE_LINE = rgb("e2c491")
WINDOW = rgb("fdf3d8")
WINDOW_FRAME = rgb("b98a52")
COUNTER = rgb("9c683c")
COUNTER_DARK = rgb("7d5128")
COUNTER_LINE = rgb("86582f")
SHADOW = rgb("7a4e26")
CAT = rgb("e8873a")
CAT_DARK = rgb("c96a24")
STRIPE = rgb("b95d1e")
CREAM = rgb("f9e3bc")
PINK = rgb("e58a8a")
NOSE = rgb("d96a6a")
INK = rgb("33231a")
EYE_WHITE = rgb("fffaf0")
MUG = rgb("1f7a78")
MUG_DARK = rgb("17605e")
MUG_BAND = rgb("f4e3bb")
COFFEE = rgb("3b2113")
SPILL = rgb("38200f")
SPILL_HI = rgb("6e4525")
GOLD = rgb("f2c230")
GOLD_SOFT = rgb("f7d774")
STEAM = rgb("e9d8b4")
CAPTION_BG = rgb("2e1c10")
CAPTION_TX = rgb("f9e3bc")
TAG = rgb("f7ead0")


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _row_span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.buf[start:start + (x1 - x0 + 1) * 3] = color * (x1 - x0 + 1)

    def fill_poly(self, pts, color):
        """Scanline even-odd polygon fill. pts in 1024-space."""
        scaled = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in scaled]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(H - 1, int(math.ceil(max(ys))))
        n = len(scaled)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1 = scaled[i]
                x2, y2 = scaled[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._row_span(y, int(math.ceil(nodes[i] - 0.5)),
                               int(math.floor(nodes[i + 1] - 0.5)), color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, steps=72):
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.fill_poly(pts, color)

    def ring(self, cx, cy, rx, ry, width, color, rot=0.0):
        """Ellipse outline: outer ellipse minus inner, drawn as a band polygon."""
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        outer, inner = [], []
        steps = 72
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            outer.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            ix, iy = (rx - width) * math.cos(t), (ry - width * 0.55) * math.sin(t)
            inner.append((cx + ix * ca - iy * sa, cy + ix * sa + iy * ca))
        self.fill_poly(outer + inner[::-1], color)

    def rect(self, x0, y0, x1, y1, color):
        self.fill_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)

    def rounded_rect(self, x0, y0, x1, y1, r, color, rot=0.0):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for i in range(9):
                t = math.radians(a0 + 90 * i / 8)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        if rot:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            a = math.radians(rot)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(mx + (x - mx) * ca - (y - my) * sa,
                    my + (x - mx) * sa + (y - my) * ca) for x, y in pts]
        self.fill_poly(pts, color)

    def thick_line(self, pts, width, color):
        """Polyline with round joints/caps, stamped with discs."""
        r = width / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(1.0, r * 0.6)))
            for s in range(steps + 1):
                t = s / steps
                self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                             r, r, color, steps=20)

    def bezier(self, p0, p1, p2, p3, width, color, samples=48):
        pts = []
        for i in range(samples + 1):
            t = i / samples
            u = 1 - t
            x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.thick_line(pts, width, color)

    def blob(self, cx, cy, radii, color, rot=0.0):
        """Closed organic blob from per-angle radii (deterministic list)."""
        pts = []
        n = len(radii)
        for i, r in enumerate(radii):
            t = 2 * math.pi * i / n + math.radians(rot)
            pts.append((cx + r[0] * math.cos(t), cy + r[1] * math.sin(t)))
        # smooth with a couple of Chaikin passes
        for _ in range(2):
            new = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                new.append((x1 * 0.75 + x2 * 0.25, y1 * 0.75 + y2 * 0.25))
                new.append((x1 * 0.25 + x2 * 0.75, y1 * 0.25 + y2 * 0.75))
            pts = new
        self.fill_poly(pts, color)


# Stroke font (5x7 grid, y down) ------------------------------------------
GLYPHS = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    "B": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1.5), (3, 3), (0, 3)],
          [(3, 3), (4, 4.5), (3, 6), (0, 6)]],
    "C": [[(4, 1), (2.5, 0), (1, 0.5), (0, 2), (0, 4), (1, 5.5), (2.5, 6), (4, 5)]],
    "D": [[(0, 0), (0, 6)], [(0, 0), (2.5, 0), (4, 2), (4, 4), (2.5, 6), (0, 6)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "F": [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3, 3)]],
    "G": [[(4, 1), (2.5, 0), (1, 0.5), (0, 2), (0, 4), (1, 5.5), (2.5, 6),
           (4, 5.5), (4, 3.5), (2.5, 3.5)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(0.5, 0), (3.5, 0)], [(0.5, 6), (3.5, 6)]],
    "L": [[(0, 0), (0, 6), (4, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [[(1, 0), (3, 0), (4, 1.5), (4, 4.5), (3, 6), (1, 6), (0, 4.5),
           (0, 1.5), (1, 0)]],
    "P": [[(0, 6), (0, 0), (3, 0), (4, 1.2), (4, 2.8), (3, 4), (0, 4)]],
    "R": [[(0, 6), (0, 0), (3, 0), (4, 1.2), (4, 2.8), (3, 4), (0, 4)],
          [(2.5, 4), (4, 6)]],
    "S": [[(4, 1), (2.5, 0), (1, 0.5), (0.5, 2), (1.5, 3), (3, 3.5),
           (3.5, 5), (2.5, 6), (0, 5.5)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 4.5), (1, 6), (3, 6), (4, 4.5), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "W": [[(0, 0), (1, 6), (2, 2.5), (3, 6), (4, 0)]],
    "X": [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    ".": [[(2, 6), (2, 6.01)]],
    "'": [[(2, 0), (1.6, 1.6)]],
    "!": [[(2, 0), (2, 4.2)], [(2, 6), (2, 6.01)]],
    " ": [],
}


def draw_text(cv, text, cx, cy, size, color, width=None, rot=0.0,
              max_width=None):
    """Centered stroke text; size = cap height in px, shrunk to fit."""
    if max_width:
        est = (5.2 * len(text) - 1.2) * size / 6.0
        if est > max_width:
            size *= max_width / est
    unit = size / 6.0
    advance = 5.2 * unit
    total = advance * len(text) - 1.2 * unit
    x_start = cx - total / 2.0
    y_start = cy - size / 2.0
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    w = width if width else max(2.0, size * 0.13)
    for i, ch in enumerate(text.upper()):
        for stroke in GLYPHS.get(ch, []):
            pts = []
            for gx, gy in stroke:
                x = x_start + i * advance + gx * unit
                y = y_start + gy * unit
                pts.append((cx + (x - cx) * ca - (y - cy) * sa,
                            cy + (x - cx) * sa + (y - cy) * ca))
            if len(pts) == 1:
                pts.append(pts[0])
            cv.thick_line(pts, w, color)


def paw_print(cv, cx, cy, scale, rot, color):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    px, py = place(0, 6 * scale)
    cv.ellipse(px, py, 11 * scale, 9 * scale, color, rot=rot)
    for dx, dy in ((-13, -6), (-4.5, -11), (4.5, -11), (13, -6)):
        px, py = place(dx * scale, dy * scale)
        cv.ellipse(px, py, 4.6 * scale, 6 * scale, color, rot=rot)


def draw_scene(cv, variant="halo"):
    # --- room -------------------------------------------------------------
    for y in range(0, 700, 4):
        t = y / 700.0
        col = bytes(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        cv.rect(0, y, SIZE, y + 4, col)
    for x in range(0, SIZE + 1, 128):  # faint kitchen tiles
        cv.rect(x, 0, x + 3, 700, TILE_LINE)
    for y in range(0, 701, 128):
        cv.rect(0, y, SIZE, y + 3, TILE_LINE)
    # window, top left, morning light
    cv.rounded_rect(56, 64, 300, 330, 10, WINDOW_FRAME)
    cv.rounded_rect(72, 80, 284, 314, 6, WINDOW)
    cv.rect(172, 80, 184, 314, WINDOW_FRAME)
    cv.rect(72, 188, 284, 200, WINDOW_FRAME)
    cv.ellipse(228, 128, 30, 30, GOLD_SOFT)  # sun
    # crooked picture frame, top right: something already went wrong here
    cv.rounded_rect(742, 84, 952, 252, 8, WINDOW_FRAME, rot=7)
    cv.rounded_rect(760, 102, 934, 234, 5, rgb("fdf6e0"), rot=7)
    cv.ellipse(847, 168, 46, 34, rgb("b7d3c8"), rot=7)  # placid landscape
    cv.ellipse(820, 150, 16, 16, GOLD_SOFT)
    # counter
    cv.rect(0, 700, SIZE, SIZE, COUNTER)
    cv.rect(0, 700, SIZE, 716, COUNTER_DARK)
    for y in (792, 884, 968):
        cv.rect(0, y, SIZE, y + 4, COUNTER_LINE)
    for x, y in ((120, 750), (560, 838), (300, 928), (880, 930)):
        cv.ellipse(x, y, 42, 7, COUNTER_LINE)  # wood grain knots

    # soft shadows
    cv.ellipse(408, 896, 262, 40, SHADOW)
    cv.ellipse(782, 884, 190, 34, SHADOW)

    # --- coffee spill (under mug, reaching toward the cat) ----------------
    cv.blob(700, 862, [(190, 46), (150, 62), (90, 70), (40, 58), (-30, 50),
                       (-110, 40), (-180, 30), (-205, 8), (-170, -22),
                       (-90, -34), (10, -40), (110, -38), (180, -24)],
            SPILL)
    cv.blob(648, 848, [(95, 20), (60, 30), (10, 30), (-50, 22), (-95, 8),
                       (-70, -12), (0, -18), (70, -14)], SPILL_HI)
    for dx, dy, r in ((452, 828, 10), (486, 884, 7), (905, 812, 9),
                      (928, 862, 6), (560, 902, 6)):
        cv.ellipse(dx, dy, r, r * 0.62, SPILL)
    # paw-print trail: from the spill, straight to the suspect

    # --- tipped mug ---------------------------------------------------------
    # body: trapezoid lying on its side, rim toward the cat (lower left)
    cv.fill_poly([(668, 742), (852, 690), (896, 838), (700, 884)], MUG)
    cv.fill_poly([(700, 884), (896, 838), (884, 872), (712, 912)], MUG_DARK)
    # handle arcing up off the top side
    cv.bezier((800, 700), (838, 618), (936, 622), (922, 716), 26, MUG_DARK)
    cv.bezier((800, 700), (838, 618), (936, 622), (922, 716), 15, MUG)
    # rim + coffee still inside
    cv.ellipse(682, 812, 40, 76, MUG_BAND, rot=14)
    cv.ellipse(682, 812, 30, 64, COFFEE, rot=14)
    cv.ellipse(672, 788, 10, 26, SPILL_HI, rot=14)
    # drip running from rim into the puddle
    cv.bezier((668, 862), (650, 884), (638, 892), (624, 898), 13, SPILL)
    draw_text(cv, "NOT IT", 798, 798, 34, MUG_BAND, rot=-14)
    # steam curls off the fresh spill
    if variant == "evidence":
        # exhibit tag tied to the handle
        cv.thick_line([(884, 664), (918, 724)], 4, INK)
        cv.rounded_rect(856, 724, 1006, 792, 10, TAG, rot=8)
        draw_text(cv, "EXHIBIT A", 931, 758, 34, INK, rot=8, max_width=132)

    # --- the cat ------------------------------------------------------------
    # tail curled neatly around the left side, tip striped
    cv.bezier((238, 742), (128, 790), (128, 884), (268, 900), 52, CAT)
    cv.bezier((238, 742), (128, 790), (128, 884), (268, 900), 52, CAT)
    for t, wdt in ((0.78, 54), (0.9, 54)):
        pass
    cv.ellipse(178, 876, 24, 18, STRIPE, rot=24)
    cv.ellipse(238, 896, 24, 17, STRIPE, rot=8)
    # haunches + chest: sitting up very straight, very proper
    cv.ellipse(404, 726, 238, 196, CAT)
    cv.ellipse(404, 612, 172, 196, CAT)
    cv.ellipse(404, 648, 104, 150, CREAM)  # chest bib
    # side stripes
    for sx, sy, rot in ((228, 640, 24), (216, 712, 14), (580, 640, -24),
                        (592, 712, -14)):
        cv.ellipse(sx, sy, 44, 13, STRIPE, rot=rot)
    # front legs together, paws side by side like a good citizen
    raised = variant == "raised"
    cv.rounded_rect(322, 640, 388, 884, 30, CAT)
    if raised:
        # one paw still hovering by the scene of the crime
        cv.bezier((452, 660), (520, 640), (566, 690), (580, 748), 58, CAT)
        cv.ellipse(584, 764, 40, 34, CAT, rot=24)
        cv.ellipse(596, 782, 26, 18, COFFEE, rot=24)  # dipped in evidence
    else:
        cv.rounded_rect(420, 640, 486, 884, 30, CAT)
    cv.ellipse(355, 884, 46, 26, CREAM)
    if not raised:
        cv.ellipse(453, 884, 46, 26, CREAM)
        cv.ellipse(472, 892, 30, 17, COFFEE)  # coffee-stained paw
    for px in (338, 355, 372):
        cv.thick_line([(px, 868), (px, 892)], 4, CAT_DARK)
    if not raised:
        for px in (436, 453, 470):
            cv.thick_line([(px, 868), (px, 892)], 4, CAT_DARK)

    # ears
    cv.fill_poly([(262, 268), (300, 108), (404, 206)], CAT)
    cv.fill_poly([(546, 268), (508, 108), (404, 206)], CAT)
    cv.fill_poly([(292, 238), (312, 150), (368, 208)], PINK)
    cv.fill_poly([(516, 238), (496, 150), (440, 208)], PINK)
    # head
    cv.ellipse(404, 356, 196, 178, CAT)
    # forehead stripes
    for sx, sy, rot in ((356, 206, -14), (404, 196, 0), (452, 206, 14)):
        cv.ellipse(sx, sy, 11, 34, STRIPE, rot=rot)
    for sx, sy, rot in ((238, 392, 18), (570, 392, -18)):
        cv.ellipse(sx, sy, 38, 11, STRIPE, rot=rot)
    # muzzle
    cv.ellipse(404, 446, 102, 66, CREAM)
    cv.fill_poly([(386, 420), (422, 420), (404, 442)], NOSE)
    cv.bezier((404, 442), (404, 458), (388, 466), (374, 458), 6, INK)
    cv.bezier((404, 442), (404, 458), (420, 466), (434, 458), 6, INK)
    # blush: the picture of innocence
    cv.ellipse(272, 438, 34, 18, PINK, rot=-8)
    cv.ellipse(536, 438, 34, 18, PINK, rot=8)
    # eyes: enormous, wide, looking pointedly AWAY from the mug
    deadpan = variant == "evidence"
    for ex in (322, 486):
        cv.ellipse(ex, 344, 56, 66, EYE_WHITE)
        if deadpan:
            cv.ellipse(ex, 300, 58, 30, CAT)  # heavy lids
            cv.thick_line([(ex - 52, 330), (ex + 52, 330)], 7, INK)
        cv.ellipse(ex - 22, 322, 27, 34, INK)  # pupils up-left, away
        cv.ellipse(ex - 32, 308, 10, 12, EYE_WHITE)
        cv.ellipse(ex - 12, 338, 5, 6, EYE_WHITE)
    # raised brows: who, me?
    cv.bezier((272, 262), (306, 238), (344, 238), (372, 258), 9, STRIPE)
    cv.bezier((436, 258), (464, 238), (502, 238), (536, 262), 9, STRIPE)
    # whiskers, perfectly still
    for wy, tilt in ((424, -16), (448, 0), (472, 16)):
        cv.thick_line([(306, wy), (168, wy + tilt)], 5, rgb("fff6e2"))
        cv.thick_line([(502, wy), (640, wy + tilt)], 5, rgb("fff6e2"))

    # paw-print trail in front: puddle -> stained paw, case closed
    paw_print(cv, 656, 894, 1.25, -35, SPILL_HI)
    paw_print(cv, 582, 882, 1.25, -28, SPILL_HI)
    paw_print(cv, 514, 898, 1.1, -48, SPILL_HI)
    if variant == "halo":
        # a halo, slightly crooked
        cv.ring(404, 96, 104, 30, 20, GOLD_SOFT, rot=-7)
        cv.ring(404, 96, 98, 27, 13, GOLD, rot=-7)

    # --- caption ------------------------------------------------------------
    if variant != "raised":
        cv.rect(0, 916, SIZE, SIZE, CAPTION_BG)
        cv.rect(0, 916, SIZE, 922, GOLD)
        text = ("I HAVE NEVER SEEN THAT MUG BEFORE."
                if variant == "halo" else "THE SUSPECT DECLINES TO COMMENT.")
        draw_text(cv, text, 512, 972, 46, CAPTION_TX, max_width=950)


def downsample(buf):
    """Box-downsample the supersampled buffer to SIZE x SIZE RGB rows."""
    rows = []
    stride = W * 3
    for y in range(SIZE):
        top = (2 * y) * stride
        bot = top + stride
        row = bytearray(SIZE * 3)
        for x in range(SIZE):
            i = top + 6 * x
            j = bot + 6 * x
            o = 3 * x
            row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            row[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2
            row[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def render(variant="halo"):
    cv = Canvas()
    draw_scene(cv, variant)
    return downsample(cv.buf)


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    size = write_png(out, render("halo"))
    print(f"wrote {out}: {SIZE}x{SIZE} PNG, {size} bytes")


if __name__ == "__main__":
    main()
