#!/usr/bin/env python3
"""MOON IN A BOTTLE, No. 26 - a shop whose building is a giant glass bottle.

Pure standard library, fully deterministic. Draws a 600x800 portrait PNG
with a small hand-written rasteriser and PNG encoder.
Output: $MAKEFUN_OUTPUT_DIR/entry.png, else /output/entry.png.
"""
import math
import os
import struct
import zlib

W, H = 600, 800  # canvas size in pixels (portrait shopfront)

# ---------------------------------------------------------------- palette
INK = (16, 24, 48)          # deep navy outlines
SKY_TOP = (6, 32, 58)
SKY_BOT = (10, 84, 96)
GLASS_TOP = (24, 110, 118)
GLASS_BOT = (16, 66, 92)
GLOW = (255, 196, 92)       # amber interior light
CREAM = (255, 240, 205)
CORAL = (222, 62, 58)       # sign board
CORAL_DK = (168, 36, 44)
TEAL_DOOR = (10, 92, 96)
CORK = (214, 158, 96)
CORK_DK = (166, 112, 62)
PAVE = (52, 58, 86)
PAVE_DK = (36, 40, 64)
MOON = (255, 224, 130)
CYAN = (140, 230, 225)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, col, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(col)
            else:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - alpha) + col[k] * alpha + 0.5)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self.set(x, y, col, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        span = max(1, y1 - y0 - 1)
        for y in range(max(0, y0), min(self.h, y1)):
            self.rect(x0, y, x1, y + 1, mix(top, bot, (y - y0) / span))

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    self.set(x, y, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, r, thick, col, alpha=1.0):
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                d = math.hypot(x - cx, y - cy)
                if r - thick <= d <= r:
                    self.set(x, y, col, alpha)

    def crescent(self, cx, cy, r, col, alpha=1.0):
        """Crescent moon: disc minus an offset disc, horns pointing right."""
        ox, oy, orr = cx + r * 0.48, cy - r * 0.22, r * 0.86
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                if math.hypot(x - cx, y - cy) <= r and math.hypot(x - ox, y - oy) > orr:
                    self.set(x, y, col, alpha)

    def line(self, x0, y0, x1, y1, thick, col, alpha=1.0):
        pad = thick + 2
        for y in range(int(min(y0, y1) - pad), int(max(y0, y1) + pad) + 1):
            for x in range(int(min(x0, x1) - pad), int(max(x0, x1) + pad) + 1):
                dx, dy = x1 - x0, y1 - y0
                t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
                if math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)) <= thick / 2:
                    self.set(x, y, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for x in range(int(math.ceil(nodes[i])), int(nodes[i + 1]) + 1):
                    self.set(x, y, col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        for y in range(y0, y1):
            for x in range(x0, x1):
                cx = min(max(x, x0 + r), x1 - r - 1)
                cy = min(max(y, y0 + r), y1 - r - 1)
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    self.set(x, y, col, alpha)

    def rrect_outline(self, x0, y0, x1, y1, r, thick, col):
        self.rrect(x0, y0, x1, y1, r, col)
        # caller redraws interior; this helper only used that way


# ------------------------------------------------------------------- font
# 5x7 block glyphs, rows top to bottom, '#' = filled.
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": [".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    "&": [".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    " ": ["....."] * 7,
}


def text_width(s, scale, tracking=None):
    tracking = scale if tracking is None else tracking
    return len(s) * (5 * scale + tracking) - tracking


def draw_text(c, s, cx, y_top, scale, col, bold=1, tracking=None):
    """Centred block text; bold fattens each block by extra pixels."""
    tracking = scale if tracking is None else tracking
    x = int(cx - text_width(s, scale, tracking) / 2)
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, cell in enumerate(row):
                if cell == "#":
                    c.rect(x + gx * scale, y_top + gy * scale,
                           x + gx * scale + scale + bold,
                           y_top + gy * scale + scale + bold, col)
        x += 5 * scale + tracking


def star4(c, cx, cy, r, col, alpha=1.0):
    """Four-point sparkle star."""
    c.poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
            (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
            (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
            (cx - r * 0.28, cy - r * 0.28)], col, alpha)


def mini_bottle(c, cx, base_y, w, h, body, contents):
    """Small shelf bottle with a glowing moon/star trapped inside."""
    neck_w = max(4, w // 3)
    c.rect(cx - w // 2, base_y - h + h // 3, cx + w // 2, base_y, body)
    c.rect(cx - neck_w // 2, base_y - h, cx + neck_w // 2, base_y - h + h // 3 + 2, body)
    c.rect(cx - neck_w // 2 - 1, base_y - h - 4, cx + neck_w // 2 + 2, base_y - h, CORK)
    c.ellipse(cx, base_y - h // 3, max(3, w // 4), max(3, h // 6), contents)
    c.rect(cx - w // 2 + 2, base_y - h + h // 3 + 3, cx - w // 2 + 5, base_y - 4, CYAN, 0.55)


def bottle_halfwidth(y):
    """Half-width of the giant bottle building at height y."""
    if y < 128:
        return 0
    if y < 238:                      # neck
        return 66
    if y < 362:                      # shoulders, smoothstep flare
        t = (y - 238) / 124.0
        t = t * t * (3 - 2 * t)
        return 66 + (186 - 66) * t
    if y < 668:                      # body
        return 186
    if y < 700:                      # rounded base corners
        t = (y - 668) / 32.0
        return 186 - 34 * t * t
    return 0


def draw():
    c = Canvas(W, H)
    cx = W // 2

    # --- night sky -------------------------------------------------------
    c.vgrad(0, 0, W, 706, SKY_TOP, SKY_BOT)
    # deterministic star field (fixed arithmetic scatter, no randomness)
    for i in range(150):
        x = (i * 173 + 41) % W
        y = (i * 97 + 23) % 640
        r = 1 + (i % 3 == 0)
        c.circle(x, y, r, CREAM, 0.35 + 0.2 * (i % 4))
    for (x, y, r) in [(62, 96, 11), (536, 150, 13), (88, 300, 9),
                      (520, 356, 10), (48, 470, 8), (556, 500, 9)]:
        star4(c, x, y, r, MOON, 0.9)
    # low hedge mounds at the far edges only: one shop building, nothing else
    for hx in (-30, W - 70):
        c.ellipse(hx + 50, 706, 86, 40, (8, 52, 58))
        c.ellipse(hx + 34, 688, 46, 26, (10, 66, 66))
        c.ellipse(hx + 72, 692, 40, 22, (12, 76, 72))
    for (x, y) in [(36, 676), (74, 690), (528, 682), (562, 694)]:
        star4(c, x, y, 6, MOON, 0.8)

    # --- pavement --------------------------------------------------------
    c.vgrad(0, 700, W, H, PAVE, PAVE_DK)
    c.rect(0, 700, W, 706, INK)
    for i, y in enumerate(range(722, H, 24)):          # cobble rows
        c.line(0, y, W, y, 3, PAVE_DK, 0.9)
        off = 34 if i % 2 else 0
        for x in range(off, W, 68):
            c.line(x, y, x - 12, y + 24, 3, PAVE_DK, 0.7)
    for x in range(-160, W + 161, 80):                 # perspective joints
        c.line(cx + (x - cx) // 3, 706, x, H, 3, PAVE_DK, 0.45)
    c.ellipse(cx, 738, 238, 40, GLOW, 0.17)            # warm pool of light
    c.ellipse(cx, 734, 156, 26, GLOW, 0.16)
    for rx in (184, 300, 416):                         # window-light streaks
        for i in range(5):
            c.line(rx - 26 + i * 13, 716 + i * 3, rx - 34 + i * 16, 772, 5,
                   GLOW, 0.13)

    # --- the bottle building ---------------------------------------------
    # faint halo hugging the glass only, so the sky and stars stay visible
    c.ellipse(cx, 430, 216, 292, GLOW, 0.07)
    # glass body: per-row span, teal glass warmed by a central amber glow
    for y in range(128, 700):
        hw = bottle_halfwidth(y)
        if hw <= 0:
            continue
        base = mix(GLASS_TOP, GLASS_BOT, (y - 128) / 572.0)
        for x in range(int(cx - hw), int(cx + hw) + 1):
            d = math.hypot((x - cx) / 210.0, (y - 430) / 330.0)
            glow_t = max(0.0, 1.0 - d) ** 1.6
            c.set(x, y, mix(base, (255, 178, 84), glow_t * 0.62))
    # bottle outline, both edges
    for side in (-1, 1):
        pts = [(cx + side * bottle_halfwidth(y), y) for y in range(132, 700, 4)]
        for i in range(len(pts) - 1):
            c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 7, INK)
    c.line(cx - bottle_halfwidth(696), 698, cx + bottle_halfwidth(696), 698, 7, INK)
    # glass highlight streak down the left side
    for y in range(250, 650, 6):
        hw = bottle_halfwidth(y)
        c.line(cx - hw + 26, y, cx - hw + 26, y + 6, 11, CYAN, 0.30)
    c.line(cx + 128, 400, cx + 128, 560, 7, CYAN, 0.16)

    # cork roof / chimney
    c.poly([(cx - 52, 132), (cx - 44, 58), (cx + 44, 58), (cx + 52, 132)], CORK)
    c.poly([(cx - 52, 132), (cx - 44, 58), (cx - 20, 58), (cx - 26, 132)], CORK_DK)
    for (x0, y0, x1, y1) in [(cx - 34, 84, cx + 30, 78), (cx - 38, 106, cx + 36, 100)]:
        c.line(x0, y0, x1, y1, 5, CORK_DK, 0.8)
    c.line(cx - 44, 58, cx + 44, 58, 7, INK)
    c.line(cx - 44, 58, cx - 52, 132, 7, INK)
    c.line(cx + 44, 58, cx + 52, 132, 7, INK)
    # bottle lip ring under the cork
    c.rrect(cx - 78, 126, cx + 78, 152, 10, INK)
    c.rrect(cx - 72, 131, cx + 72, 147, 8, (32, 140, 146))
    c.rect(cx - 72, 131, cx + 72, 136, CYAN, 0.5)
    c.crescent(cx - 2, 94, 15, CORAL_DK, 0.85)  # moon stamped into the cork
    # tiny crescent finial sparkle above the cork
    star4(c, cx + 74, 52, 13, MOON)
    star4(c, cx - 82, 84, 9, CREAM, 0.9)

    # bubbles rising inside the glass, so it reads as a bottle at a glance
    for i in range(26):
        bx = cx - 150 + (i * 53) % 300
        by = 210 + (i * 71) % 430
        if abs(bx - cx) < bottle_halfwidth(by) - 24 and not (352 < by < 478):
            c.ring(bx, by, 3 + i % 4, 2, CYAN, 0.35)

    # --- big crescent moon glowing inside the upper bottle ----------------
    c.circle(cx - 6, 272, 74, GLOW, 0.14)
    c.circle(cx - 6, 272, 58, GLOW, 0.14)
    c.crescent(cx - 1, 275, 53, INK, 0.45)     # offset rim for definition
    c.crescent(cx - 4, 272, 52, MOON)
    c.crescent(cx - 10, 268, 44, CREAM, 0.55)  # bright inner edge
    star4(c, cx + 52, 238, 13, CREAM)
    star4(c, cx + 66, 292, 9, MOON)
    star4(c, cx - 78, 316, 8, CREAM, 0.9)
    for (x, y) in [(cx - 92, 262), (cx + 88, 330), (cx - 60, 222), (cx + 40, 206)]:
        c.circle(x, y, 3, CREAM, 0.9)

    # string of festoon lights from the neck out to both sides
    for side in (-1, 1):
        for i in range(9):
            t = i / 8.0
            x = cx + side * (70 + 168 * t)
            y = 196 + 96 * t + 34 * math.sin(t * math.pi)
            if i:
                pt = (i - 1) / 8.0
                px_ = cx + side * (70 + 168 * pt)
                py_ = 196 + 96 * pt + 34 * math.sin(pt * math.pi)
                c.line(px_, py_, x, y, 3, INK, 0.85)
            c.circle(x, y + 7, 8, GLOW, 0.35)
            c.circle(x, y + 7, 4.5, MOON)

    # --- sign board across the bottle --------------------------------------
    sx0, sx1, sy0, sy1 = 78, 522, 352, 478
    c.rrect(sx0, sy0 + 8, sx1, sy1 + 8, 18, INK)              # drop shadow
    c.rrect(sx0, sy0, sx1, sy1, 18, INK)
    c.rrect(sx0 + 7, sy0 + 7, sx1 - 7, sy1 - 7, 13, CORAL)
    c.rrect(sx0 + 16, sy0 + 16, sx1 - 16, sy1 - 16, 9, CORAL_DK)
    c.rrect(sx0 + 21, sy0 + 21, sx1 - 21, sy1 - 21, 7, CORAL)
    # little moons in the sign corners, clear of the lettering
    c.crescent(sx0 + 36, 415, 16, MOON)
    c.crescent(sx1 - 36, 415, 16, MOON)
    star4(c, sx0 + 36, 380, 8, CREAM, 0.9)
    star4(c, sx1 - 36, 380, 8, CREAM, 0.9)
    draw_text(c, "MOON IN A", cx, 372, 6, INK, bold=2)        # shadow pass
    draw_text(c, "MOON IN A", cx, 369, 6, CREAM, bold=2)
    draw_text(c, "BOTTLE", cx, 424, 7, INK, bold=2)
    draw_text(c, "BOTTLE", cx, 421, 7, CREAM, bold=2)

    # --- shopfront below the sign -------------------------------------------
    # display windows with shelves of bottled moons, flanking the door
    shelf_cols = [(255, 214, 120), (150, 225, 255), (255, 160, 170), (190, 255, 205)]
    for wx0 in (138, 372):
        wx1 = wx0 + 92
        c.rrect(wx0 - 6, 494, wx1 + 6, 652, 14, INK)
        c.rrect(wx0, 500, wx1, 646, 10, (20, 52, 78))
        c.rrect(wx0, 500, wx1, 646, 10, GLOW, 0.20)
        for row, shelf_y in enumerate((566, 632)):
            for j in range(3):
                bx = wx0 + 18 + j * 29
                mini_bottle(c, bx, shelf_y, 22, 44,
                            mix((30, 110, 130), shelf_cols[(row + j) % 4], 0.35),
                            shelf_cols[(row * 2 + j + 1) % 4])
            c.rect(wx0 + 4, shelf_y, wx1 - 4, shelf_y + 6, CORK_DK)
            c.rect(wx0 + 4, shelf_y, wx1 - 4, shelf_y + 2, CORK)
        c.line(wx0 + 14, 640, wx0 + 44, 508, 7, CYAN, 0.20)   # glass sheen

    # arched door, centre
    dx0, dx1, dtop, dbot = 252, 348, 522, 698
    for y in range(dtop, dbot):
        if y < dtop + 48:  # arch
            t = (y - dtop) / 48.0
            hw = 48 * math.sin(math.acos(max(-1.0, 1 - t))) if t < 1 else 48
            hw = 48 * math.sqrt(max(0.0, 1 - (1 - t) ** 2))
        else:
            hw = 48
        c.rect(int(cx - hw - 6), y, int(cx + hw + 7), y + 1, INK)
    for y in range(dtop + 7, dbot):
        if y < dtop + 55:
            t = (y - dtop - 7) / 48.0
            hw = 41 * math.sqrt(max(0.0, 1 - (1 - min(t, 1.0)) ** 2))
        else:
            hw = 41
        c.rect(int(cx - hw), y, int(cx + hw + 1), y + 1, TEAL_DOOR)
    # door planks + round moon window + knob
    for x in (cx - 20, cx, cx + 20):
        c.line(x, 586, x, 694, 3, (8, 64, 70), 0.8)
    c.circle(cx, 578, 27, INK)
    c.circle(cx, 578, 22, (255, 214, 130))
    c.crescent(cx - 2, 578, 15, CORAL)
    star4(c, cx + 11, 568, 6, CORAL_DK)
    c.circle(cx + 30, 640, 6, MOON)
    c.circle(cx + 30, 640, 6, INK, 0.0)
    c.ring(cx + 30, 640, 6, 2, INK)
    # step
    c.rrect(238, 692, 362, 708, 6, INK)
    c.rrect(244, 694, 356, 704, 5, (96, 104, 140))

    # number plaque above the door, big and unmissable
    c.rrect(cx - 52, 484, cx + 52, 540, 12, INK)
    c.rrect(cx - 46, 490, cx + 46, 534, 9, CREAM)
    draw_text(c, "26", cx, 496, 5, CORAL_DK, bold=2)

    # crates of spare bottled moons + planters on the pavement
    for gx in (96, 452):
        c.rrect(gx, 646, gx + 56, 700, 5, INK)
        c.rrect(gx + 5, 651, gx + 51, 695, 4, CORK_DK)
        c.line(gx + 5, 668, gx + 51, 668, 4, CORK)
        c.line(gx + 5, 684, gx + 51, 684, 4, CORK)
        mini_bottle(c, gx + 17, 652, 20, 40, (36, 120, 140), MOON)
        mini_bottle(c, gx + 39, 652, 20, 34, (36, 120, 140), (150, 225, 255))
    for gx in (168, 396):
        c.poly([(gx, 700), (gx + 8, 668), (gx + 40, 668), (gx + 48, 700)], CORAL_DK)
        c.poly([(gx, 700), (gx + 8, 668), (gx + 40, 668), (gx + 48, 700)], INK, 0.0)
        for i in range(5):
            lx = gx + 8 + i * 8
            c.line(gx + 24, 672, lx, 656 - (i % 3) * 5, 5, (38, 150, 96))
            c.circle(lx, 654 - (i % 3) * 5, 6, (52, 180, 110))
        star4(c, gx + 24, 646, 7, MOON)

    # foreground vignette corners to seat the scene
    for (vx, vy) in [(0, H), (W, H)]:
        for r in range(150, 0, -10):
            c.circle(vx, vy, r, INK, 0.05)

    return c


def encode_png(c):
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)  # filter: none
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(encode_png(draw()))
    print(path)


if __name__ == "__main__":
    main()
