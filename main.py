#!/usr/bin/env python3
"""A Cat Secretly Running a Christmas Bakery.

Pure-stdlib flat illustration rendered on a supersampled canvas with a
hand-written PNG encoder. Writes /output/entry.png (1024x1024), falling
back to ./entry.png when /output cannot be written.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor, downsampled for anti-aliasing


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
INK = hx("#3A2118")
WALL_T, WALL_B = hx("#15332E"), hx("#2C5546")
CREAM = hx("#FFF3DC")
PAPER = hx("#F7E7C8")
WOOD_D, WOOD, WOOD_L = hx("#6B3E24"), hx("#9A6238"), hx("#C98F57")
CAT, CAT_D, CAT_L = hx("#F08A2E"), hx("#C45E14"), hx("#FFB25E")
PINK = hx("#F49BB4")
RED, RED_D = hx("#C62F3B"), hx("#96202C")
GREEN, GREEN_D = hx("#2E7D4F"), hx("#1D5A38")
GOLD = hx("#F2B33D")
NIGHT = hx("#16283F")
WHITE = hx("#FFFFFF")
FLOUR = hx("#FFF9EC")
BREAD, BREAD_D = hx("#E3A857"), hx("#B97A30")
GINGER = hx("#9C5A2E")


class Canvas:
    def __init__(self):
        self.w, self.h = W * SS, H * SS
        self.buf = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w, x1)
        if x1 <= x0:
            return
        i = (y * self.w + x0) * 3
        self.buf[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)

    def rect(self, x, y, w, h, col):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS), int((y + h) * SS)
        for yy in range(y0, y1):
            self.span(yy, x0, x1, col)

    def grad_rect(self, x, y, w, h, top, bot):
        for i in range(int(h * SS)):
            t = i / max(1, int(h * SS) - 1)
            self.span(int(y * SS) + i, int(x * SS), int((x + w) * SS),
                      mix(top, bot, t))

    def ellipse(self, cx, cy, rx, ry, col):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= y < y2p) or (y2p <= y < y1p):
                    xs.append(x1 + (y - y1p) / (y2p - y1p) * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), col)

    def line(self, x1, y1, x2, y2, width, col):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.circle(x1, y1, width / 2, col)
        self.circle(x2, y2, width / 2, col)

    def polyline(self, pts, width, col):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, col)

    def curve(self, p0, p1, p2, width, col, steps=28):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                        (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
        self.polyline(pts, width, col)
        return pts

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, steps=36):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, col)
        return pts

    def text(self, s, cx, cy, scale, col, upside_down=False, tracking=2):
        s = s.upper()
        gw = 5 * scale
        total = len(s) * gw + (len(s) - 1) * tracking * scale
        x = cx - total / 2
        chars = list(reversed(s)) if upside_down else list(s)
        for ch in chars:
            glyph = FONT.get(ch, FONT[" "])
            rows = glyph.split("/")
            if upside_down:
                rows = [r[::-1] for r in reversed(rows)]
            for ry, row in enumerate(rows):
                for rx, bit in enumerate(row):
                    if bit == "#":
                        self.rect(x + rx * scale,
                                  cy - 3.5 * scale + ry * scale,
                                  scale, scale, col)
            x += gw + tracking * scale

    def downsample(self):
        out = bytearray(W * H * 3)
        src, sw = self.buf, self.w
        for y in range(H):
            r0 = (2 * y) * sw * 3
            r1 = r0 + sw * 3
            o = y * W * 3
            for x in range(W):
                i = r0 + x * 6
                j = r1 + x * 6
                out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
                o += 3
        return bytes(out)


FONT = {
    "A": ".###./#...#/#...#/#####/#...#/#...#/#...#",
    "B": "####./#...#/#...#/####./#...#/#...#/####.",
    "C": ".####/#..../#..../#..../#..../#..../.####",
    "D": "####./#...#/#...#/#...#/#...#/#...#/####.",
    "E": "#####/#..../#..../####./#..../#..../#####",
    "F": "#####/#..../#..../####./#..../#..../#....",
    "G": ".####/#..../#..../#.###/#...#/#...#/.###.",
    "H": "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    "I": "#####/..#../..#../..#../..#../..#../#####",
    "J": "..###/...#./...#./...#./...#./#..#./.##..",
    "K": "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    "L": "#..../#..../#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    "N": "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    "O": ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    "P": "####./#...#/#...#/####./#..../#..../#....",
    "Q": ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    "R": "####./#...#/#...#/####./#.#../#..#./#...#",
    "S": ".####/#..../#..../.###./....#/....#/####.",
    "T": "#####/..#../..#../..#../..#../..#../..#..",
    "U": "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    "W": "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    "X": "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    "Y": "#...#/#...#/.#.#./..#../..#../..#../..#..",
    "Z": "#####/....#/..#../..#../.#.../#..../#####",
    "&": ".##../#..#./#.#../.#.../#.#.#/#..#./.##.#",
    "'": "..#../..#../.#.../...../...../...../.....",
    "!": "..#../..#../..#../..#../..#../...../..#..",
    ".": "...../...../...../...../...../.##../.##..",
    "-": "...../...../...../#####/...../...../.....",
    " ": "...../...../...../...../...../...../.....",
}


def dots(c, x0, y0, x1, y1, n, col, rmin=1.5, rmax=4.0, seed=1):
    for i in range(n):
        fx = abs(math.sin(i * 127.1 + seed * 311.7)) % 1
        fy = abs(math.sin(i * 269.5 + seed * 183.3)) % 1
        fr = abs(math.sin(i * 74.7 + seed * 53.1)) % 1
        c.circle(x0 + fx * (x1 - x0), y0 + fy * (y1 - y0),
                 rmin + fr * (rmax - rmin), col)


def paw_print(c, cx, cy, s, col, angle=0.0):
    ca, sa = math.cos(angle), math.sin(angle)

    def rot(dx, dy):
        return cx + dx * ca - dy * sa, cy + dx * sa + dy * ca

    px, py = rot(0, 4 * s)
    c.ellipse(px, py, 9 * s, 7 * s, col)
    for dx, dy in ((-11, -4), (-4, -9), (4, -9), (11, -4)):
        px, py = rot(dx * s, dy * s)
        c.ellipse(px, py, 3.6 * s, 4.6 * s, col)


def holly(c, cx, cy, s=1.0):
    for ang in (-0.7, 0.0, 0.7):
        tip = (cx + 26 * s * math.sin(ang), cy - 22 * s * math.cos(ang))
        c.poly([(cx, cy), (cx + 10 * s * math.cos(ang), cy + 8 * s),
                tip, (cx - 10 * s * math.cos(ang), cy + 8 * s)], GREEN)
    for dx, dy in ((-7, 4), (7, 4), (0, 11)):
        c.circle(cx + dx * s, cy + dy * s, 6.5 * s, RED)
        c.circle(cx + dx * s - 2 * s, cy + dy * s - 2 * s, 2 * s, WHITE)


def bulb_string(c, p0, p1, p2, n=9, seed=0):
    pts = c.curve(p0, p1, p2, 3.5, INK, steps=48)
    cols = [RED, GOLD, hx("#4FC3E8"), hx("#7ED957"), PINK]
    for i in range(n):
        t = (i + 0.5) / n
        idx = min(len(pts) - 1, int(t * len(pts)))
        x, y = pts[idx]
        col = cols[(i + seed) % len(cols)]
        c.circle(x, y + 13, 17, mix(col, CREAM, 0.55))
        c.rect(x - 4, y, 8, 8, INK)
        c.circle(x, y + 15, 9.5, col)
        c.circle(x - 3, y + 11, 3, WHITE)


def croissant(c, cx, cy, s=1.0):
    c.arc(cx, cy, 30 * s, 20 * s, math.pi * 0.95, math.pi * 2.05, 20 * s, BREAD)
    c.arc(cx, cy, 30 * s, 20 * s, math.pi * 0.95, math.pi * 2.05, 20 * s, BREAD)
    for ang in (1.25, 1.6, 1.95):
        x = cx + 30 * s * math.cos(math.pi * ang)
        y = cy + 20 * s * math.sin(math.pi * ang)
        c.line(x - 6 * s, y - 8 * s, x + 6 * s, y + 8 * s, 3.5 * s, BREAD_D)


def loaf(c, cx, cy, rx, ry):
    c.ellipse(cx, cy, rx, ry, BREAD)
    c.ellipse(cx, cy - ry * 0.35, rx * 0.82, ry * 0.55, hx("#F0BE74"))
    for dx in (-0.45, 0, 0.45):
        c.line(cx + dx * rx - 8, cy - ry * 0.55,
               cx + dx * rx + 8, cy - ry * 0.15, 4, BREAD_D)


def cookie(c, cx, cy, r):
    c.circle(cx, cy, r, hx("#D99A52"))
    c.circle(cx, cy, r - 3, hx("#E8B06A"))
    for dx, dy in ((-0.4, -0.3), (0.35, -0.45), (0.05, 0.1),
                   (-0.45, 0.4), (0.45, 0.35)):
        c.circle(cx + dx * r, cy + dy * r, r * 0.14, hx("#5A3319"))


def cupcake(c, cx, cy, s=1.0, frost=PINK):
    c.poly([(cx - 24 * s, cy), (cx + 24 * s, cy),
            (cx + 17 * s, cy + 34 * s), (cx - 17 * s, cy + 34 * s)], RED)
    for dx in (-12, 0, 12):
        c.line(cx + dx * s, cy + 3 * s, cx + dx * 0.7 * s, cy + 31 * s,
                3 * s, RED_D)
    c.ellipse(cx, cy - 4 * s, 27 * s, 15 * s, frost)
    c.ellipse(cx, cy - 17 * s, 18 * s, 12 * s, frost)
    c.circle(cx, cy - 30 * s, 8 * s, RED)
    c.circle(cx - 3 * s, cy - 33 * s, 2.5 * s, WHITE)


def gingerbread_man(c, cx, cy, s=1.0):
    c.circle(cx, cy - 26 * s, 15 * s, GINGER)
    c.line(cx, cy - 12 * s, cx, cy + 22 * s, 24 * s, GINGER)
    c.line(cx - 26 * s, cy - 2 * s, cx + 26 * s, cy - 2 * s, 13 * s, GINGER)
    c.line(cx, cy + 20 * s, cx - 17 * s, cy + 44 * s, 13 * s, GINGER)
    c.line(cx, cy + 20 * s, cx + 17 * s, cy + 44 * s, 13 * s, GINGER)
    c.circle(cx - 5 * s, cy - 29 * s, 2.4 * s, WHITE)
    c.circle(cx + 5 * s, cy - 29 * s, 2.4 * s, WHITE)
    c.arc(cx, cy - 27 * s, 7 * s, 6 * s, 0.3, math.pi - 0.3, 2.4 * s, WHITE)
    for dy in (2, 14):
        c.circle(cx, cy + dy * s, 3.4 * s, RED)


def draw(c):
    # ---- room -------------------------------------------------------
    c.grad_rect(0, 0, W, 800, WALL_T, WALL_B)
    # warm halo behind the cat, layered for a soft glow
    for i in range(30, 0, -1):
        t = i / 30
        c.ellipse(512, 430, 180 + 300 * t, 150 + 250 * t,
                  mix(hx("#C99A55"), WALL_B, t * 0.9))
    # wall panelling lines
    for x in range(40, W, 86):
        c.rect(x, 0, 3, 800, mix(WALL_B, INK, 0.35))
    # floor
    c.grad_rect(0, 940, W, 84, WOOD, WOOD_D)
    for x in range(-80, W + 80, 120):
        c.line(x, 1024, x + 60, 940, 4, WOOD_D)
    c.ellipse(512, 992, 360, 34, RED_D)
    c.ellipse(512, 990, 330, 28, RED)
    c.ellipse(512, 988, 280, 21, hx("#D84A52"))

    # ---- window (snowy night, left) ---------------------------------
    c.rrect(56, 96, 276, 356, 18, WOOD_D)
    c.grad_rect(76, 116, 236, 316, hx("#0E1E33"), hx("#2A4A6B"))
    c.circle(258, 172, 32, hx("#F6E7B8"))
    c.circle(276, 160, 28, hx("#12263D"))
    dots(c, 86, 126, 302, 330, 46, WHITE, 1.2, 3.2, seed=7)
    # pine silhouettes + snow bank
    for tx, th in ((110, 130), (160, 170), (286, 120)):
        for k in range(3):
            wdt = 52 - k * 13
            yb = 432 - k * th * 0.26
            c.poly([(tx - wdt, yb), (tx + wdt, yb),
                    (tx, yb - th * 0.42)], hx("#123B33"))
    c.ellipse(194, 432, 118, 18, hx("#EAF4FF"))
    dots(c, 86, 130, 302, 420, 60, WHITE, 1.6, 4.2, seed=21)  # falling snow
    # frame bars + sill
    c.rect(188, 116, 12, 316, WOOD_D)
    c.rect(76, 266, 236, 12, WOOD_D)
    c.rrect(56, 96, 276, 356, 18, WOOD_D) if False else None
    c.rect(56, 96, 276, 14, WOOD_D)
    c.rect(56, 438, 276, 14, WOOD_D)
    c.rect(56, 96, 14, 356, WOOD_D)
    c.rect(318, 96, 14, 356, WOOD_D)
    c.rrect(44, 448, 300, 22, 8, WOOD)
    c.ellipse(194, 452, 100, 6, hx("#EAF4FF"))  # snow on sill
    # garland over the window
    pts = c.curve((58, 108), (194, 168), (330, 108), 13, GREEN_D)
    for i in range(0, len(pts), 3):
        x, y = pts[i]
        c.circle(x, y, 8, GREEN)
    for i in range(2, len(pts), 6):
        x, y = pts[i]
        c.circle(x, y + 6, 5, RED)

    # ---- clock: five past midnight ----------------------------------
    c.circle(512, 122, 58, WOOD_D)
    c.circle(512, 122, 49, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        c.circle(512 + 40 * math.sin(a), 122 - 40 * math.cos(a),
                 4 if k % 3 == 0 else 2.2, INK)
    c.line(512, 122, 512, 90, 7, INK)          # hour hand at 12
    c.line(512, 122, 526, 96, 5, INK)          # minute hand just past
    c.circle(512, 122, 6, RED)
    holly(c, 512, 62, 0.9)

    # ---- oven (right) ------------------------------------------------
    for i in range(8, 0, -1):  # heat glow
        t = i / 8
        c.ellipse(838, 500, 130 + 90 * t, 170 + 90 * t,
                  mix(hx("#D9822E"), WALL_B, t * 0.9))
    c.rect(884, 150, 40, 160, hx("#4A4A52"))   # chimney pipe
    c.rrect(872, 136, 64, 22, 8, hx("#33333B"))
    c.ellipse(904, 118, 20, 13, hx("#B9C4CC"))  # smoke puffs
    c.ellipse(922, 92, 26, 17, hx("#CBD6DE"))
    c.ellipse(948, 62, 32, 20, hx("#DCE6ED"))
    c.ellipse(838, 316, 140, 78, hx("#8A4A38"))  # domed top
    c.rrect(700, 300, 276, 392, 26, hx("#8A4A38"))
    # brick courses
    for y in range(330, 685, 34):
        c.rect(704, y, 268, 4, hx("#6E3727"))
    for row, y in enumerate(range(330, 660, 34)):
        for x in range(736 + (row % 2) * 34, 970, 68):
            c.rect(x, y, 4, 30, hx("#6E3727"))
    c.rrect(688, 282, 300, 26, 10, WOOD)      # mantel shelf
    # jars on the mantel
    for jx, jc in ((792, RED), (830, GOLD)):
        c.rrect(jx, 238, 32, 46, 8, hx("#D9E6E2"))
        c.rect(jx + 3, 256, 26, 25, jc)
        c.rrect(jx - 2, 230, 36, 12, 5, WOOD_D)
    # stockings on the mantel edge
    for sx, sc in ((940, GREEN),):
        c.rrect(sx, 306, 34, 16, 6, CREAM)
        c.poly([(sx + 3, 320), (sx + 31, 320), (sx + 31, 362),
                (sx + 48, 380), (sx + 44, 402), (sx + 16, 402),
                (sx + 3, 384)], sc)
    # firebox arch
    c.ellipse(838, 452, 86, 86, INK)
    c.rect(752, 452, 172, 190, INK)
    c.ellipse(838, 470, 72, 72, hx("#7A2E10"))
    c.rect(766, 470, 148, 158, hx("#7A2E10"))
    for i in range(6, 0, -1):
        t = i / 6
        c.ellipse(838, 585, 30 + 55 * t, 22 + 42 * t,
                  mix(hx("#FFD23E"), hx("#B34A12"), t))
    # flames
    for fx, fh, fc in ((796, 74, hx("#F2762E")), (838, 98, hx("#FF9E2E")),
                       (880, 70, hx("#F2762E")), (818, 56, hx("#FFC93E")),
                       (860, 52, hx("#FFC93E"))):
        c.poly([(fx - 17, 628), (fx + 17, 628), (fx + 4, 628 - fh * 0.6),
                (fx, 628 - fh), (fx - 6, 628 - fh * 0.55)], fc)
    # logs
    c.line(788, 632, 886, 618, 17, hx("#4A2A16"))
    c.line(792, 616, 884, 634, 15, hx("#5D361D"))
    # rack + loaves baking
    c.rect(772, 512, 132, 7, hx("#2E2E36"))
    loaf(c, 806, 496, 34, 20)
    loaf(c, 872, 496, 34, 20)
    # dial + hanging mitt
    c.circle(838, 372, 27, hx("#33333B"))
    c.circle(838, 372, 21, CREAM)
    c.line(838, 372, 852, 360, 4, RED)
    c.circle(838, 372, 4, INK)

    # ---- flipped OPEN sign (the secret) ------------------------------
    c.line(128, 278, 140, 334, 4, INK)
    c.line(260, 278, 248, 334, 4, INK)
    c.rrect(88, 332, 212, 90, 12, WOOD_D)
    c.rrect(98, 342, 192, 70, 9, PAPER)
    c.text("OPEN", 194, 378, 7.5, RED_D, upside_down=True)
    c.circle(304, 432, 28, RED)                # shhh tag
    c.text("SHH!", 304, 432, 2.0, WHITE, tracking=1)

    # ---- cat: tail, body, arms ---------------------------------------
    # torso
    c.ellipse(512, 618, 188, 172, INK)
    c.ellipse(512, 618, 178, 162, CAT)
    # left arm down to the counter
    c.polyline([(368, 556), (348, 636), (398, 694)], 76, INK)
    c.polyline([(368, 556), (348, 636), (398, 694)], 62, CAT)
    c.line(340, 612, 372, 600, 12, CAT_D)
    # right arm raised, caught in the act
    c.polyline([(648, 552), (730, 472), (722, 378)], 72, INK)
    c.polyline([(648, 552), (730, 472), (722, 378)], 58, CAT)
    c.line(700, 452, 736, 472, 12, CAT_D)
    # apron
    c.line(452, 522, 512, 566, 13, RED)
    c.line(572, 522, 512, 566, 13, RED)
    c.poly([(428, 552), (596, 552), (646, 712), (378, 712)], INK)
    c.poly([(436, 560), (588, 560), (636, 706), (388, 706)], CREAM)
    c.line(436, 566, 588, 566, 9, RED)
    gingerbread_man(c, 512, 612, 0.85)
    c.ellipse(452, 668, 30, 13, FLOUR)         # flour smudges
    c.ellipse(578, 652, 24, 10, FLOUR)
    # collar + bell
    c.arc(512, 512, 92, 52, 0.25, math.pi - 0.25, 26, RED)
    c.circle(512, 566, 17, GOLD)
    c.circle(512, 572, 4, INK)
    c.line(500, 560, 524, 560, 4, INK)

    # ---- cat: head ----------------------------------------------------
    # ears
    c.poly([(372, 318), (398, 148), (512, 252)], INK)
    c.poly([(652, 318), (626, 148), (512, 252)], INK)
    c.poly([(384, 306), (406, 172), (498, 252)], CAT)
    c.poly([(640, 306), (618, 172), (526, 252)], CAT)
    c.poly([(404, 282), (418, 204), (470, 250)], PINK)
    c.poly([(620, 282), (606, 204), (554, 250)], PINK)
    # face
    c.ellipse(512, 388, 196, 170, INK)
    c.ellipse(512, 388, 186, 160, CAT)
    c.ellipse(512, 352, 150, 118, CAT_L)       # forehead light
    c.ellipse(512, 388, 186, 160, CAT) if False else None
    # forehead stripes
    for dx, ln in ((-52, 44), (0, 56), (52, 44)):
        c.line(512 + dx, 244, 512 + dx, 244 + ln, 15, CAT_D)
    # cheek stripes
    for sgn in (-1, 1):
        for dy in (0, 34):
            c.line(512 + sgn * 168, 408 + dy, 512 + sgn * 126, 418 + dy,
                   11, CAT_D)
    # muzzle
    c.ellipse(512, 462, 112, 72, CREAM)
    c.ellipse(468, 448, 52, 40, CREAM)
    c.ellipse(556, 448, 52, 40, CREAM)
    # blush + flour on cheek
    c.ellipse(392, 452, 34, 20, mix(PINK, CAT, 0.35))
    c.ellipse(632, 452, 34, 20, mix(PINK, CAT, 0.35))
    dots(c, 596, 428, 656, 478, 14, FLOUR, 2, 5, seed=5)
    # wide caught eyes, looking straight at the viewer
    for ex in (436, 588):
        c.ellipse(ex, 382, 47, 58, INK)
        c.ellipse(ex, 382, 42, 53, WHITE)
        c.ellipse(ex, 388, 25, 34, hx("#2E1B10"))
        c.circle(ex - 9, 368, 10, WHITE)
        c.circle(ex + 10, 402, 5, WHITE)
    # raised brows
    c.arc(436, 330, 44, 26, math.pi * 1.12, math.pi * 1.88, 10, CAT_D)
    c.arc(588, 330, 44, 26, math.pi * 1.12, math.pi * 1.88, 10, CAT_D)
    # nose + small shocked mouth
    c.poly([(492, 436), (532, 436), (512, 458)], hx("#E86A8A"))
    dots(c, 496, 430, 528, 446, 8, FLOUR, 1.6, 3.4, seed=9)
    c.ellipse(512, 492, 17, 22, INK)
    c.ellipse(512, 503, 11, 9, hx("#E86A8A"))
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-14, -16), (2, 0), (18, 16)):
            c.line(512 + sgn * 62, 456 + dy,
                   512 + sgn * 196, 456 + dy + tilt, 4.5, CREAM)
    # Santa hat, flopped over the right ear
    c.poly([(548, 252), (668, 292), (764, 214), (742, 128),
            (648, 168), (566, 186)], INK)
    c.poly([(556, 244), (660, 282), (750, 210), (730, 142),
            (650, 178), (574, 194)], RED)
    c.line(622, 196, 712, 168, 12, RED_D)
    c.line(552, 240, 676, 288, 58, INK)
    c.line(552, 240, 676, 288, 46, WHITE)
    c.circle(742, 132, 38, INK)
    c.circle(742, 132, 32, WHITE)
    dots(c, 716, 108, 768, 156, 10, hx("#E4EDF2"), 2, 4.5, seed=3)

    # ---- counter ------------------------------------------------------
    c.poly([(28, 668), (996, 668), (1024, 736), (0, 736)], WOOD_L)
    c.poly([(28, 668), (996, 668), (1004, 692), (20, 692)], hx("#DCA96C"))
    for x in range(90, 1000, 130):             # top plank seams
        c.line(x, 672, x - 26, 732, 4, WOOD)
    c.rect(0, 736, 1024, 228, WOOD)
    for x in range(64, 1024, 128):             # front panels
        c.rect(x, 736, 5, 228, WOOD_D)
    c.rect(0, 736, 1024, 10, WOOD_D)
    c.rect(0, 950, 1024, 14, WOOD_D)
    # flour dust + paw-print trail across the top
    for fx, fy, frx in ((210, 704, 74), (520, 722, 110), (760, 706, 84),
                        (920, 722, 58), (90, 724, 48)):
        c.ellipse(fx, fy, frx, 8, hx("#EAD9B8"))
    dots(c, 60, 682, 970, 730, 90, FLOUR, 1.4, 3.6, seed=13)
    paw_print(c, 158, 728, 1.1, WHITE, angle=0.3)
    paw_print(c, 700, 728, 1.05, WHITE, angle=-0.25)
    # name plaque
    c.rrect(336, 744, 352, 42, 12, hx("#173F36"))
    c.text("PAWS & CRUMBS", 512, 766, 3.4, CREAM, tracking=1.6)
    holly(c, 316, 762, 0.8)
    holly(c, 708, 762, 0.8)
    # glass display case with pastries
    c.rrect(72, 796, 880, 142, 16, WOOD_D)
    c.rrect(86, 808, 852, 118, 12, hx("#FFE9C4"))
    c.rect(86, 866, 852, 8, WOOD)
    for i, px in enumerate(range(150, 920, 108)):
        if i % 3 == 0:
            croissant(c, px, 854, 0.9)
        elif i % 3 == 1:
            cupcake(c, px, 840, 0.72,
                    frost=[PINK, hx("#9AD1E8"), CREAM][(i // 3) % 3])
        else:
            cookie(c, px, 840, 24)
    for i, px in enumerate(range(150, 920, 108)):
        if i % 3 == 0:
            cookie(c, px, 902, 24)
        elif i % 3 == 1:
            loaf(c, px, 902, 40, 22)
        else:
            gingerbread_man(c, px, 892, 0.55)
    # glass shine
    c.poly([(210, 808), (248, 808), (172, 926), (134, 926)],
           hx("#FFF9E8"))
    c.poly([(660, 808), (692, 808), (616, 926), (584, 926)],
           hx("#FFF9E8"))

    # ---- goodies on the counter ---------------------------------------
    # mini Christmas tree (far left)
    c.poly([(96, 676), (140, 676), (132, 712), (104, 712)], RED_D)
    for k in range(3):
        wdt = 62 - k * 15
        yb = 682 - k * 52
        c.poly([(118 - wdt, yb), (118 + wdt, yb), (118, yb - 78)], GREEN_D)
        c.poly([(118 - wdt + 8, yb - 4), (118 + wdt - 8, yb - 4),
                (118, yb - 72)], GREEN)
    for ox, oy, oc in ((96, 640, RED), (140, 624, GOLD), (112, 592, PINK),
                       (132, 562, RED), (104, 668, GOLD)):
        c.circle(ox, oy, 7, oc)
    c.poly([(118, 496), (126, 518), (149, 518), (131, 532), (138, 554),
            (118, 541), (98, 554), (105, 532), (87, 518), (110, 518)], GOLD)
    # gingerbread house
    c.rect(196, 586, 128, 96, GINGER)
    c.poly([(182, 592), (338, 592), (260, 508)], hx("#7C4423"))
    c.poly([(196, 586), (324, 586), (260, 520)], GINGER)
    c.line(196, 586, 260, 520, 10, WHITE)      # icing roof edges
    c.line(324, 586, 260, 520, 10, WHITE)
    c.line(182, 592, 338, 592, 9, WHITE)
    for gx, gc in ((214, RED), (244, GOLD), (276, hx("#7ED957")),
                   (306, PINK)):
        c.circle(gx, 604, 7, gc)
    c.rrect(240, 622, 40, 60, 16, hx("#5D361D"))   # door
    c.circle(270, 654, 4, GOLD)
    for wx in (208, 296):
        c.rrect(wx, 618, 26, 30, 6, hx("#FFD98A"))
        c.rect(wx + 11, 618, 4, 30, GINGER)
        c.rect(wx, 631, 26, 4, GINGER)
    c.rect(296, 522, 24, 40, hx("#7C4423"))    # chimney
    c.ellipse(308, 508, 13, 9, hx("#DCE6ED"))
    c.ellipse(318, 488, 17, 11, hx("#E8F0F5"))
    # plate of cookies
    c.ellipse(352, 716, 62, 17, hx("#D9E6E2"))
    c.ellipse(352, 712, 52, 13, WHITE)
    cookie(c, 330, 700, 24)
    cookie(c, 366, 696, 26)
    cookie(c, 350, 682, 23)
    # rolling pin under the left paw
    c.line(356, 714, 396, 714, 17, RED_D)
    c.line(644, 714, 684, 714, 17, RED_D)
    c.line(392, 714, 648, 714, 36, INK)
    c.line(392, 714, 648, 714, 28, hx("#E8C08A"))
    c.line(410, 706, 630, 706, 6, hx("#F6D9A8"))
    # mixing bowl with dough
    c.ellipse(756, 668, 66, 20, CREAM)        # dough
    c.poly([(690, 672), (822, 672), (796, 724), (716, 724)], RED)
    c.ellipse(756, 724, 40, 10, RED_D)
    c.line(706, 692, 806, 692, 7, CREAM)
    c.line(792, 664, 836, 612, 11, WOOD_D)     # spoon
    c.ellipse(842, 604, 15, 20, WOOD)
    # tray of croissants (right)
    c.rrect(848, 700, 140, 18, 8, hx("#8A8F98"))
    croissant(c, 884, 692, 0.9)
    croissant(c, 948, 692, 0.9)

    # ---- paws on top of everything ------------------------------------
    # left paw gripping the rolling pin
    for dx in (-26, 0, 26):
        c.circle(416 + dx, 676, 17, INK)
        c.circle(416 + dx, 676, 12, CAT)
    c.ellipse(416, 698, 46, 34, INK)
    c.ellipse(416, 696, 39, 28, CAT)
    for dx in (-22, 0, 22):
        c.line(416 + dx, 678, 416 + dx, 692, 6, CAT_D)
    dots(c, 384, 676, 448, 706, 10, FLOUR, 1.8, 4, seed=17)
    # raised paw, pads to the viewer: caught!
    c.ellipse(722, 368, 46, 54, INK)
    c.ellipse(722, 368, 39, 47, CAT)
    c.ellipse(722, 384, 19, 15, PINK)
    for dx, dy in ((-24, 350), (0, 340), (24, 350)):
        c.ellipse(722 + dx, dy, 9, 12, PINK)

    # ---- foreground dressing ------------------------------------------
    bulb_string(c, (-10, 26), (250, 118), (500, 34), n=8, seed=0)
    bulb_string(c, (524, 34), (774, 118), (1034, 26), n=8, seed=2)
    # flour-dust sparkles in the warm air
    dots(c, 300, 220, 760, 640, 42, hx("#FFE9B8"), 1.4, 3.2, seed=29)
    # paw prints sneaking across the rug
    paw_print(c, 300, 990, 1.15, FLOUR, angle=0.5)
    paw_print(c, 410, 1002, 1.15, FLOUR, angle=-0.3)
    paw_print(c, 620, 1000, 1.15, FLOUR, angle=0.4)
    # poster frame
    c.rect(0, 0, W, 16, INK)
    c.rect(0, H - 16, W, 16, INK)
    c.rect(0, 0, 16, H, INK)
    c.rect(W - 16, 0, 16, H, INK)
    c.rect(16, 16, W - 32, 4, GOLD)
    c.rect(16, H - 20, W - 32, 4, GOLD)
    c.rect(16, 16, 4, H - 32, GOLD)
    c.rect(W - 20, 16, 4, H - 32, GOLD)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw(canvas)
    data = png_bytes(canvas.downsample())
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as f:
            f.write(data)
        print("wrote /output/entry.png (%d bytes)" % len(data))
    except OSError:
        with open("entry.png", "wb") as f:
            f.write(data)
        print("wrote entry.png (%d bytes)" % len(data))


if __name__ == "__main__":
    main()
