#!/usr/bin/env python3
"""Deny Everything: the cat on the keyboard.

Draws one 1024x1024 picture with the Python standard library only:
a hand-rolled supersampled raster canvas (scanline spans, ellipses,
polygons, capsules, a tiny 5x7 block font) plus a zlib PNG writer.
No network, no randomness: the same bytes come out every run.

The gag, in one frame: a huge orange tabby sits on the keyboard,
one paw raised in a solemn oath under a slipping halo, the other
paw still planted on a giant red ENTER key, while the monitor
behind it glows with the gibberish it just typed -- already SENT.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor, box-downsampled at the end

# Palette
INK = (23, 36, 46)
BG_TOP = (13, 42, 58)
BG_BOT = (24, 92, 102)
SCREEN = (191, 238, 242)
SCREEN_BAR = (140, 205, 218)
FRAME = (30, 42, 54)
CAT = (245, 154, 60)
CAT_DARK = (201, 106, 30)
CREAM = (255, 241, 214)
PINK = (244, 130, 150)
BLUSH = (250, 178, 140)
KEY = (232, 237, 242)
KEY_ALT = (205, 216, 228)
BOARD = (38, 49, 61)
RED = (226, 59, 59)
RED_DARK = (168, 32, 40)
HALO = (255, 217, 77)
WHITE = (255, 255, 255)
SWEAT = (110, 200, 240)


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.buf = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self.span(yy, x * s, (x + w) * s - 1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        if rot:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(72):
                t = 2 * math.pi * i / 72
                px, py = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + px * ca - py * sa, cy + px * sa + py * ca))
            self.poly(pts, color)
            return
        s = self.ss
        for yy in range(int((cy - ry) * s), int((cy + ry) * s) + 1):
            dy = (yy / s - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, (cx - dx) * s, (cx + dx) * s, color)

    def poly(self, pts, color):
        s = self.ss
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * s), int(max(ys) * s) + 1):
            y = yy / s
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * s, xs[i + 1] * s, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, color)

    def capsule(self, p1, p2, width, color):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                   (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], color)
        self.ellipse(p1[0], p1[1], width / 2, width / 2, color)
        self.ellipse(p2[0], p2[1], width / 2, width / 2, color)

    def curve(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.capsule(a, b, width, color)

    def ellipse_ring(self, cx, cy, rx, ry, width, color, rot=0.0):
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(90):
            t = 2 * math.pi * i / 90
            px, py = rx * math.cos(t), ry * math.sin(t)
            self.ellipse(cx + px * ca - py * sa, cy + px * sa + py * ca,
                         width / 2, width / 2, color)

    def outlined_ellipse(self, cx, cy, rx, ry, color, ow=7, rot=0.0):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, color, rot)

    def outlined_capsule(self, p1, p2, width, color, ow=7):
        self.capsule(p1, p2, width + 2 * ow, INK)
        self.capsule(p1, p2, width, color)

    def downsample_png(self):
        s = self.ss
        out = bytearray(W * H * 3)
        src, sw = self.buf, self.w
        for y in range(H):
            for x in range(W):
                o = (y * W + x) * 3
                r = g = b = 0
                for dy in range(s):
                    i = ((y * s + dy) * sw + x * s) * 3
                    for dx in range(s):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                n = s * s
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        raw = b"".join(b"\x00" + bytes(out[y * W * 3:(y + 1) * W * 3])
                       for y in range(H))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        return (b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9))
                + chunk(b"IEND", b""))


# Tiny 5x7 block font (only the glyphs the picture needs, plus A-Z).
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 01010 00100 00100 00100 01010 10001",
    "Y": "10001 01010 00100 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11110 00001 00001 01110 00001 00001 11110",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    ";": "00000 00100 00100 00000 00100 00100 01000",
    "?": "01110 10001 00001 00010 00100 00000 00100",
    ".": "00000 00000 00000 00000 00000 00000 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def text(c, s, x, y, scale, color, rot=0.0, cx=None, cy=None):
    """Block text; (x, y) is the top-left, optionally rotated about (cx, cy)."""
    ca, sa = math.cos(rot), math.sin(rot)

    def place(px, py):
        if not rot:
            return px, py
        dx, dy = px - cx, py - cy
        return cx + dx * ca - dy * sa, cy + dx * sa + dy * ca

    for n, ch in enumerate(s.upper()):
        rows = FONT.get(ch, FONT[" "]).split()
        for r, row in enumerate(rows):
            for col, bit in enumerate(row):
                if bit != "1":
                    continue
                bx = x + (n * 6 + col) * scale
                by = y + r * scale
                pts = [place(bx, by), place(bx + scale, by),
                       place(bx + scale, by + scale), place(bx, by + scale)]
                c.poly(pts, color)


def text_width(s, scale):
    return (len(s) * 6 - 1) * scale


def draw():
    c = Canvas(W, H, SS)

    # Background: night-room gradient with a soft glow behind the monitor.
    for y in range(H):
        t = y / H
        col = tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, W, 1, col)
    c.rrect(46, 26, 932, 436, 36, (38, 110, 120))

    # Monitor and the glowing gibberish.
    c.rrect(70, 48, 884, 392, 28, FRAME)
    c.rrect(96, 74, 832, 340, 16, SCREEN)
    c.rect(96, 74, 832, 34, SCREEN_BAR)
    for i, col in enumerate((RED, HALO, (90, 200, 120))):
        c.ellipse(128 + i * 34, 91, 10, 10, col)
    text(c, "ASDFGHJKL;;;;", 124, 128, 7, INK)
    text(c, "QWERTYUIOP!!", 124, 196, 7, INK)
    text(c, "ZXCVBNM????", 124, 264, 7, INK)

    # The damage is already done: a red SENT stamp, slapped on crooked.
    ang = math.radians(-10)
    scx, scy = 782, 330
    ca, sa = math.cos(ang), math.sin(ang)
    corners = []
    for px, py in ((-150, -52), (150, -52), (150, 52), (-150, 52)):
        corners.append((scx + px * ca - py * sa, scy + px * sa + py * ca))
    for a, b in zip(corners, corners[1:] + corners[:1]):
        c.capsule(a, b, 11, RED)
    tw = text_width("SENT!", 10)
    text(c, "SENT!", scx - tw / 2, scy - 35, 10, RED, rot=ang, cx=scx, cy=scy)

    # Keyboard in perspective, filling the foreground.
    top_y, bot_y = 628, 1024
    top_l, top_r, bot_l, bot_r = 150, 874, 24, 1000
    c.poly([(top_l, top_y), (top_r, top_y), (bot_r, bot_y), (bot_l, bot_y)],
           BOARD)

    def edge_x(y, side):
        t = (y - top_y) / (bot_y - top_y)
        if side == 0:
            return top_l + (bot_l - top_l) * t
        return top_r + (bot_r - top_r) * t

    rows = ["QWERTYUIOP", "ASDFGHJKL;", "ZXCVBNM?!."]
    row_h = [78, 86, 94]
    y = top_y + 16
    for ri, letters in enumerate(rows):
        hh = row_h[ri]
        for ci, ch in enumerate(letters):
            def cell(yy, frac):
                return edge_x(yy, 0) + (edge_x(yy, 1) - edge_x(yy, 0)) * frac
            f0, f1 = ci / 10, (ci + 1) / 10
            pts = [(cell(y, f0) + 5, y), (cell(y, f1) - 5, y),
                   (cell(y + hh, f1) - 5, y + hh), (cell(y + hh, f0) + 5, y + hh)]
            c.poly(pts, KEY if (ri + ci) % 2 == 0 else KEY_ALT)
            mx = sum(p[0] for p in pts) / 4
            text(c, ch, mx - 7.5, y + hh / 2 - 10.5, 3, (90, 105, 120))
        y += hh + 12
    # Spacebar, bottom left of centre.
    c.poly([(190, 952), (560, 952), (548, 1012), (176, 1012)], KEY_ALT)

    # Giant red ENTER key, bottom right, already pressed down.
    enter = [(688, 848), (952, 848), (976, 982), (668, 982)]
    c.poly([(x, y + 14) for x, y in enter], RED_DARK)
    c.poly(enter, RED)
    for a, b in zip(enter, enter[1:] + enter[:1]):
        c.capsule(a, b, 8, INK)
    text(c, "ENTER", 822 - text_width("ENTER", 6) / 2, 938, 6, WHITE)

    # Tail curling up behind the body, tip twitching.
    tail = [(615, 885), (748, 812), (808, 698), (792, 578), (728, 508)]
    c.curve(tail, 74, INK)
    c.curve(tail, 58, CAT)
    for p in ((772, 758), (806, 652), (778, 548)):
        c.capsule((p[0] - 27, p[1] + 10), (p[0] + 27, p[1] - 10), 16, CAT_DARK)
    c.ellipse(728, 508, 27, 27, CAT)

    # Raised paw: the solemn oath. "I swear, it wasn't me."
    c.outlined_capsule((245, 715), (146, 505), 96, CAT, ow=8)
    c.outlined_ellipse(134, 446, 70, 84, CREAM, ow=8)
    c.ellipse(134, 470, 30, 24, PINK)
    for px, py in ((98, 416), (134, 402), (170, 416)):
        c.ellipse(px, py, 15, 19, PINK)
    # Denial wave ticks beside the raised paw.
    for r in (98, 130):
        pts = []
        for i in range(11):
            t = math.radians(192 + i * 6)
            pts.append((134 + r * math.cos(t), 446 + r * math.sin(t)))
        c.curve(pts, 9, HALO)

    # Planted paw: still on the ENTER key. The evidence.
    c.outlined_capsule((555, 725), (788, 846), 102, CAT, ow=8)
    c.capsule((640, 772), (700, 818), 18, CAT_DARK)
    # Body sitting squarely on the keys.
    c.outlined_ellipse(405, 775, 248, 235, CAT, ow=8)
    c.ellipse(405, 822, 142, 152, CREAM)
    for sx in (215, 595):  # body stripes peeking at the sides
        c.capsule((sx, 700), (sx + (26 if sx < 405 else -26), 760), 18, CAT_DARK)
    # Hind feet splayed on the keys.
    for fx in (205, 582):
        c.outlined_ellipse(fx, 955, 108, 54, CREAM, ow=7)
        for tx in (-38, 0, 38):
            c.capsule((fx + tx, 922), (fx + tx, 952), 7, INK)

    collar = [(405 + 152 * math.cos(math.radians(a)),
               636 + 76 * math.sin(math.radians(a))) for a in range(15, 166, 10)]
    c.curve(collar, 34, INK)
    c.curve(collar, 24, RED)
    c.outlined_ellipse(405, 716, 27, 27, HALO, ow=6)
    c.capsule((388, 724), (422, 724), 7, INK)

    c.outlined_ellipse(812, 866, 98, 58, CREAM, ow=8)
    for tx in (-46, 0, 46):
        c.capsule((812 + tx, 832), (812 + tx, 866), 8, INK)
    # Impact lines where the paw meets the key.
    for angd in (-150, -105, -60, -15):
        a = math.radians(angd)
        c.capsule((812 + 118 * math.cos(a), 866 + 80 * math.sin(a)),
                  (812 + 152 * math.cos(a), 866 + 106 * math.sin(a)), 10, HALO)

    # Ears, then the huge innocent head.
    for ear, inner in (
            ([(238, 352), (272, 158), (398, 262)], [(282, 318), (298, 212), (362, 268)]),
            ([(572, 352), (538, 158), (412, 262)], [(528, 318), (512, 212), (448, 268)])):
        c.poly(ear, CAT)
        for a, b in zip(ear, ear[1:] + ear[:1]):
            c.capsule(a, b, 13, INK)
        c.poly(inner, PINK)
    c.outlined_ellipse(405, 462, 218, 198, CAT, ow=8)
    for sx, tilt in ((350, -8), (405, 0), (460, 8)):  # forehead stripes
        c.capsule((sx + tilt, 286), (sx, 330), 16, CAT_DARK)
    c.ellipse(405, 552, 100, 66, CREAM)  # muzzle
    c.ellipse(268, 540, 42, 26, BLUSH)
    c.ellipse(542, 540, 42, 26, BLUSH)

    # Wide eyes glancing away from the crime scene, brows up in innocence.
    for ex in (322, 488):
        c.outlined_ellipse(ex, 452, 54, 64, WHITE, ow=7)
        c.ellipse(ex - 20, 442, 25, 32, INK)
        c.ellipse(ex - 28, 428, 9, 12, WHITE)
    for ex in (322, 488):
        brow = [(ex + 58 * math.cos(math.radians(a)),
                 392 + 30 * math.sin(math.radians(a)))
                for a in range(205, 336, 10)]
        c.curve(brow, 14, CAT_DARK)

    # Tiny nose and a small caught-in-the-act "o" mouth.
    c.poly([(386, 522), (424, 522), (405, 546)], PINK)
    c.outlined_ellipse(405, 580, 17, 22, INK, ow=4)
    c.ellipse(405, 588, 9, 11, PINK)
    # Whiskers.
    for wy, tilt in ((528, -14), (552, 0), (576, 14)):
        c.capsule((300, wy), (168, wy + tilt), 6, INK)
        c.capsule((510, wy), (642, wy + tilt), 6, INK)

    # One big sweat drop: the denial is not holding up.
    c.poly([(168, 238), (138, 306), (198, 306)], SWEAT)
    c.ellipse(168, 308, 31, 31, SWEAT)
    c.ellipse(156, 298, 9, 14, WHITE)

    # The halo, slipping off at an angle.
    c.ellipse_ring(452, 138, 118, 30, 20, INK, rot=math.radians(-13))
    c.ellipse_ring(452, 138, 118, 30, 13, HALO, rot=math.radians(-13))

    return c.downsample_png()


def main():
    png = draw()
    out = "/output/entry.png"
    if not os.path.isdir("/output"):
        out = os.path.join(os.getcwd(), "entry.png")
    with open(out, "wb") as fh:
        fh.write(png)
    print(f"wrote {out} ({len(png)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
