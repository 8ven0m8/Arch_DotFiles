"""The hanging scroll on the lock screen: build_scroll.py YUJI_BOKU.ttf OUTPUT.png   (needs pillow)"""
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 780, 1100
rng = random.Random(4)
yuji, out = sys.argv[1:]
INK, RED = (30, 20, 16), (184, 28, 24)

scroll = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(scroll)
d.line((W // 2, 6, 150, 64), fill=(217, 166, 58), width=6)  # the cord
d.line((W // 2, 6, W - 150, 64), fill=(217, 166, 58), width=6)
d.rectangle((60, 60, W - 60, H - 56), fill=(38, 84, 56))  # the cloth
for y in range(76, H - 60, 44):
    for x in range(76 + (y // 44 % 2) * 22, W - 60, 44):
        d.arc((x - 12, y - 12, x + 12, y + 12), 20, 300, fill=(58, 112, 78), width=3)
d.rectangle((104, 150, W - 104, H - 140), fill=(217, 166, 58))

w, h = W - 224, H - 306
grain = Image.effect_noise((w, h), 30).filter(ImageFilter.GaussianBlur(1.4))
paper = Image.composite(Image.new("RGB", (w, h), (249, 240, 216)), Image.new("RGB", (w, h), (226, 208, 166)), grain)
scroll.paste(paper, (112, 158))
for y in (52, H - 66):  # the rods
    d.rounded_rectangle((20, y, W - 20, y + 34), 10, fill=(96, 32, 18), outline=(48, 14, 8), width=4)
    for x in (8, W - 48):
        d.rounded_rectangle((x, y - 6, x + 40, y + 46), 8, fill=(217, 166, 58), outline=(96, 60, 14), width=4)


def text(x, y, words, size, color):
    d.text((x, y), words, font=ImageFont.truetype(yuji, size), fill=color, anchor="mm")


text(W / 2, 410, "忍", 440, INK)
for i in range(46):  # splashes of ink
    x, y, r = W / 2 + rng.gauss(0, 170), 420 + rng.gauss(0, 150), rng.uniform(1, 4.5)
    if 122 < x < W - 122 and 170 < y < 680:
        d.ellipse((x - r, y - r, x + r, y + r), fill=INK)
d.line((190, 690, W - 190, 690), fill=INK, width=4)
# the name goes here: hyprlock.conf writes it
d.rounded_rectangle((W / 2 - 62, 812, W / 2 + 62, 936), 14, fill=RED)  # the seal
text(W / 2, 872, "火影", 54, (249, 240, 216))
scroll.save(out, optimize=True)
