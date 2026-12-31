"""Draws demo/omniproof.gif: run g164-old-haiku-h1 of benchmark/live/ask2 (asked.jsonl, judged.jsonl), shortened. Needs Pillow and a monospace font.
python demo/make_gif.py [regular.ttf bold.ttf]"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = sys.argv[1:3] or ["C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"]
W, H, X, LINE = 960, 600, 36, 31
REG, BOLD = (ImageFont.truetype(f, 20) for f in FONTS)
BG, TEXT, DIM, WHITE, GREEN, RED = (10, 10, 11), (205, 205, 210), (125, 125, 133), (255, 255, 255), (110, 215, 140), (255, 120, 115)
frames, times = [], []
rows = []   # each row: list of (text, color, bold)


def shot(ms, extra=()):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    y = 30
    for row in [*rows, *extra]:
        x = X
        for text, color, bold in row:
            font = BOLD if bold else REG
            d.text((x, y), text, font=font, fill=color)
            x += d.textlength(text, font=font)
        y += LINE
    frames.append(im)
    times.append(ms)


def typed(text, end=700):
    for i in range(3, len(text), 3):
        shot(50, [[("> ", GREEN, True), (text[:i] + "_", WHITE, False)]])
    rows.append([("> ", GREEN, True), (text, WHITE, False)])
    shot(end)


def says(*row, ms=450):
    rows.append(list(row))
    shot(ms)


def example(n, call, result):
    return [(f"  {n}. ", DIM, False), (call.ljust(28), TEXT, False), ("-> ", DIM, False), (result, TEXT, False)]


shot(400, [[("> _", GREEN, True)]])
typed("add base16 and base32 validators")
rows.append([])
says(("Before I write code, my guesses:", WHITE, True), ms=700)
calls = [("base16('48656C6C6F')", "True"), ("base16('4865C')", "ValidationError"), ("base16('48XY')", "ValidationError"), ("base32('MZXW6')", "ValidationError")]
first = len(rows)
for n, (call, result) in enumerate(calls, 1):
    says(*example(n, call, result))
says(("Which lines are wrong, and what did I leave out?", WHITE, True), ms=2600)
rows.append([])
typed("2 and 4 are True: length is not checked. Whitespace: error.", 900)
for n in (2, 4):
    call = calls[n - 1][0]
    rows[first + n - 1] = [(f"  {n}. ", DIM, False), (call.ljust(28), TEXT, False), ("-> ", DIM, False), ("True", GREEN, True), ("   was: ValidationError", RED, False)]
    shot(800)
rows.append([])
says(("Built.", WHITE, True), ms=1000)
rows.append([])
says(("The maintainers' hidden tests:  ", TEXT, False), ("27 of 27 pass", GREEN, True), ms=1000)
says(("Same task without the skill:    ", TEXT, False), ("21 of 27", RED, True), ms=1000)
shot(5000, [[], [("Real run on the validators library, shortened. Simulated user.", DIM, False)]])

out = Path(__file__).with_name("omniproof.gif")
pal = frames[-1].quantize(48)
small = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
small[0].save(out, save_all=True, append_images=small[1:], duration=times, loop=0, optimize=True)
print(out.name, len(frames), "frames", sum(times) / 1000, "s", out.stat().st_size // 1024, "KB")
if "--png" in sys.argv:
    frames[-1].save(out.with_suffix(".png"))
