"""The wanted poster on the lock screen: build_poster.py RYE.ttf MASK.png OUTPUT.png   (needs pillow)"""
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 780, 1100
rng = random.Random(3)
rye, mask, out = sys.argv[1:]
INK = (58, 34, 18)

grain = Image.effect_noise((W, H), 34).filter(ImageFilter.GaussianBlur(1.2))
paper = Image.composite(Image.new("RGB", (W, H), (240, 217, 168)), Image.new("RGB", (W, H), (205, 163, 98)), grain)
edge = Image.new("L", (W, H), 0)
ImageDraw.Draw(edge).rectangle((46, 46, W - 46, H - 46), fill=255)
paper = Image.composite(paper, Image.eval(paper, lambda v: int(v * 0.62)), edge.filter(ImageFilter.GaussianBlur(34)))
d = ImageDraw.Draw(paper)


def text(y, words, width, spread=1.0):
    """Centred, as wide as asked."""
    size = 10
    while ImageFont.truetype(rye, size + 2).getlength(words) < width:
        size += 2
    font = ImageFont.truetype(rye, size)
    box = d.textbbox((0, 0), words, font=font)
    d.text(((W - box[2] + box[0]) / 2 - box[0], y - box[1]), words, font=font, fill=INK)


text(62, "WANTED", 600)
d.rectangle((76, 236, W - 76, 742), fill=(29, 58, 104), outline=INK, width=8)
for y in range(262, 700, 34):  # the sea behind the skull
    for x in range(84, W - 90, 68):
        d.arc((x, y, x + 60, y + 50), 180, 360, fill=(63, 110, 165), width=3)
skull = Image.open(mask).convert("RGBA").resize((430, 430), Image.LANCZOS)
paper.paste(Image.new("RGB", skull.size, (250, 243, 226)), (W // 2 - 215, 276), skull.getchannel("A"))
d.rectangle((76, 236, W - 76, 742), outline=INK, width=8)
text(768, "DEAD OR ALIVE", 520)
text(968, "3,000,000,000-", 590)  # the name goes above this: hyprlock.conf writes it

shape = Image.new("L", (W, H), 0)  # torn edges
points = [(x, 8 + rng.uniform(0, 9)) for x in range(8, W - 8, 16)] + [(W - 8 - rng.uniform(0, 9), y) for y in range(8, H - 8, 16)]
points += [(x, H - 8 - rng.uniform(0, 9)) for x in range(W - 8, 8, -16)] + [(8 + rng.uniform(0, 9), y) for y in range(H - 8, 8, -16)]
ImageDraw.Draw(shape).polygon(points, fill=255)
for x, y in ((W // 2, 34),):  # the hole of the nail
    ImageDraw.Draw(shape).ellipse((x - 7, y - 7, x + 7, y + 7), fill=0)
paper.putalpha(ImageChops.multiply(shape, Image.new("L", (W, H), 255)).filter(ImageFilter.GaussianBlur(0.7)))
paper.save(out, optimize=True)
