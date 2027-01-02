"""Build the three small fonts and the pictures of the Naruto theme.

  NinjaIcons.ttf    own drawings, at the code points of the Nerd Font symbols they replace
  NinjaLetters.ttf  brush letters from Yuji Boku (OFL)
  NinjaSigns.ttf    for the workspaces: the keys 1-9 are hand signs, and [ ] are kunai

Usage: build_font.py YUJI_BOKU.ttf OUTPUT_FOLDER   (needs fonttools and skia-pathops)
"""
import math
import sys

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

NERD = "/usr/share/fonts/TTF/IosevkaNerdFont-Regular.ttf"
UNION, DIFF, BOTH = pathops.PathOp.UNION, pathops.PathOp.DIFFERENCE, pathops.PathOp.INTERSECTION
ROUND = pathops.LineCap.ROUND_CAP


# --- drawing, on a grid of 24 with y going down -------------------------------
def fill(d):
    p = pathops.Path()
    parse_path(d, p.getPen(glyphSet=None))
    return p


def line(d, width, cap=pathops.LineCap.BUTT_CAP):
    p = fill(d)
    p.stroke(width, cap, pathops.LineJoin.ROUND_JOIN, 4)
    p.convertConicsToQuads()
    p.simplify(fix_winding=True)
    return p


def oval(x, y, a, b):
    k = 0.5523
    return fill(f"M{x - a} {y} C{x - a} {y - b * k} {x - a * k} {y - b} {x} {y - b} C{x + a * k} {y - b} {x + a} {y - b * k} {x + a} {y} "
                f"C{x + a} {y + b * k} {x + a * k} {y + b} {x} {y + b} C{x - a * k} {y + b} {x - a} {y + b * k} {x - a} {y}Z")


def circle(x, y, r):
    return oval(x, y, r, r)


def ring(x, y, r, width):
    return cut(circle(x, y, r), circle(x, y, r - width))


def flip(p):
    return p.transform(-1, 0, 0, 1, 24, 0)


def turn(p, degrees, x=12, y=12):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return p.transform(c, s, -s, c, x - c * x + s * y, y - s * x - c * y)


def join(*parts):
    out = parts[0]
    for p in parts[1:]:
        out = pathops.op(out, p, UNION, fix_winding=True)
    return out


def beside(*parts):
    """Parts that don't touch, put together as they are."""
    out = pathops.Path()
    for p in parts:
        p.draw(out.getPen(glyphSet=None))
    return out


def cut(base, *parts):
    for p in parts:
        base = pathops.op(base, p, DIFF, fix_winding=True)
    return base


def both(a, b):
    return pathops.op(a, b, BOTH, fix_winding=True)


def slashed(p):
    return join(cut(p, line("M1 1 L23 23", 5)), line("M1.6 1.6 L22.4 22.4", 1.9, ROUND))


def bone(x0, y0, x1, y1, width, knob):
    """A bone from one place to another."""
    a = math.atan2(y1 - y0, x1 - x0)
    dx, dy = -math.sin(a) * knob * 0.85, math.cos(a) * knob * 0.85
    knobs = [circle(x + s * dx, y + s * dy, knob) for x, y in ((x0, y0), (x1, y1)) for s in (-1, 1)]
    return join(line(f"M{x0} {y0} L{x1} {y1}", width), *knobs)


def spiral(x, y, r0, r1, start, turns, width):
    """From far out to the middle, against the clock."""
    n = int(turns * 40)
    points = []
    for i in range(n + 1):
        a, r = math.radians(start - 360 * turns * i / n), r0 + (r1 - r0) * i / n
        points.append(f"{x + r * math.cos(a):.2f} {y + r * math.sin(a):.2f}")
    return line("M" + " L".join(points), width, ROUND)


def large_leaf():
    """The same with more room between the lines, for pictures made of characters."""
    swirl = spiral(13.4, 12.4, 8.8, 1.6, -48, 1.55, 1.9)
    return join(swirl, line("M19.3 5.9 L22.8 1.6", 1.9, ROUND), line("M5.6 8.4 L1.2 21.4 L12.6 21.2", 1.9, ROUND))


def leaf():
    """The sign of the Hidden Leaf."""
    swirl = spiral(13.6, 12.6, 8.6, 0.9, -48, 2.15, 2)
    return join(swirl, line("M19 6.6 L22.8 2.2", 2, ROUND), line("M6.2 8.6 L1.4 21 L12.6 21", 2, ROUND))


def tomoe():
    """One of the three marks of a Sharingan, the upper one."""
    return join(circle(12, 5.9, 2.15), fill("M14.1 5.6 C14.8 8.4 12.8 10 9.8 9.4 C11.6 9 12.2 8.2 11.9 7.4Z"))


def sharingan():
    marks = [turn(tomoe(), a) for a in (0, 120, 240)]
    return cut(circle(12, 12, 11.2), ring(12, 12, 9.9, 0.7), *marks, cut(circle(12, 12, 2.9), circle(12, 12, 1.6)))


def closed_eye():
    lashes = [line(d, 1.7, ROUND) for d in ("M12 15 V19.4", "M6.4 13.8 L4.2 17.4", "M17.6 13.8 L19.8 17.4")]
    return join(fill("M0.8 8.6 C6 13.6 18 13.6 23.2 8.6 C18 17.4 6 17.4 0.8 8.6Z"), *lashes)


def toad():
    """A toad that was summoned with news."""
    face = join(oval(12, 14.8, 11, 7.6), circle(6, 7, 4.3), circle(18, 7, 4.3))
    eyes = [cut(circle(x, 6.8, 2.7), oval(x, 6.8, 1.9, 0.9)) for x in (6, 18)]
    return cut(face, *eyes, line("M3.4 14.4 Q12 21 20.6 14.4", 1.3, ROUND), circle(10.7, 12.2, 0.6), circle(13.3, 12.2, 0.6))


def ramen(level):
    """A bowl from Ichiraku, eaten from the top."""
    bowl = fill("M1 11 H23 C22.8 16.8 20 19.8 17 20.8 V23 H7 V20.8 C4 19.8 1.2 16.8 1 11Z")
    inside = fill("M3.2 12.9 H20.8 C20.2 16.2 18 18.6 15.6 19.4 H8.4 C6 18.6 3.8 16.2 3.2 12.9Z")
    parts = [cut(bowl, inside)]
    if level:
        parts.append(both(inside, fill(f"M0 {19.6 - 6.8 * level} H24 V24 H0Z")))
    sticks = join(line("M13.4 9.4 L20.6 0.9", 1.4, ROUND), line("M17.2 9.4 L23 2.6", 1.4, ROUND))
    top = [sticks]
    if level >= 0.5:  # the slice of narutomaki
        top.append(cut(both(circle(7.6, 8.2, 4.4), fill("M0 0 H24 V10 H0Z")), spiral(7.6, 7.2, 2.3, 0.5, 60, 1.2, 0.85)))
    return beside(join(*parts), *top)


def rinnegan(level):
    """Its rings, one more for each step of the signal."""
    rings = [ring(12, 12, r, 1.6 if level > i else 0.55) for i, r in enumerate((4.7, 7.2, 9.6, 12))]
    return beside(circle(12, 12, 1.7), *rings)


def shuriken():
    blade = fill("M12 0.2 C14.8 3.8 16.2 7 15.8 10.6 L12 12 L8.4 9.4 C10.8 6.8 11.8 3.8 12 0.2Z")
    return cut(join(*(turn(blade, a) for a in (0, 90, 180, 270))), circle(12, 12, 1.9))


def scroll():
    rolls = [join(fill(f"M3.4 {y} H20.6 V{y + 4.4} H3.4Z"), line(f"M1.6 {y + 2.2} H22.4", 2, ROUND)) for y in (1, 18.6)]
    paper = cut(fill("M5 6.4 H19 V17.6 H5Z"), *(line(f"M{x} 8.2 V{y}", 1.1) for x, y in ((15.6, 15.8), (12, 13.6), (8.4, 15.8))))
    return beside(*rolls, paper)


def mangekyo():
    blade = fill("M12.6 13 C8.4 10.6 8.2 5.6 12.6 1.6 C12.4 5 15.6 7.4 15.4 11.4Z")
    return beside(ring(12, 12, 12, 1.5), cut(join(*(turn(blade, a) for a in (0, 120, 240))), circle(12, 12, 1.5)))


def note(level, mute=False):
    """The sign of the Hidden Sound."""
    sign = join(oval(5, 18.6, 4.2, 3.3), line("M8.2 18.6 V2.4", 2), fill("M7.2 1 L15 3.6 V8.6 L7.2 6Z"))
    arcs = [line(d, 1.7, ROUND) for d in ("M15.6 13 Q17 15.4 15.6 17.8", "M18.8 10.6 Q21.6 15.4 18.8 20.2")][:level]
    cross = [line("M15.4 12.6 L21.4 18.6", 1.9, ROUND), line("M21.4 12.6 L15.4 18.6", 1.9, ROUND)] if mute else []
    return beside(sign, *arcs, *([join(*cross)] if cross else []))


def kunai():
    return join(fill("M12 0.2 L16.2 9.4 L12 14.4 L7.8 9.4Z"), line("M12 13 V19.4", 2.3), ring(12, 21.3, 2.6, 1.2))


def flying_kunai():
    """The Flying Raijin kunai, with three points."""
    return turn(join(kunai(), fill("M10.6 13.6 C7 13.4 4.8 11.4 4 7.4 C6.2 10 8.4 10.8 11 10.8Z"), fill("M13.4 13.6 C17 13.4 19.2 11.4 20 7.4 C17.8 10 15.6 10.8 13 10.8Z")), 45)


def gourd():
    body = join(circle(12, 7.6, 4.6), circle(12, 16.2, 7.2), fill("M10.2 0.8 H13.8 V4 H10.2Z"))
    return cut(body, line("M3 12.6 L21 10.4", 1.2), line("M8.4 17 Q12 20.4 15.6 17", 1, ROUND))


def cloud():
    """A cloud like on the cloaks of the Akatsuki."""
    puffs = join(circle(6, 13.4, 4.8), circle(11.6, 8.8, 5.6), circle(17.6, 11.4, 4.8), fill("M4 13 H20.6 V18 H4Z"), circle(20, 15.4, 2.8), circle(5.6, 15.6, 3))
    return cut(puffs, line("M4.4 14.6 C5.2 12 8.4 12.4 8 14.8", 1, ROUND), line("M10 9.8 C11.4 7 15 8.4 13.8 11.2", 1, ROUND), line("M15.6 14.8 C16.6 12.6 19.4 13.4 18.8 15.6", 1, ROUND))


def swirl():
    return spiral(12, 12, 10.6, 0.6, 20, 2.6, 2.4)


ICONS = {
    0xF08C7: leaf(),
    0xF06E: sharingan(), 0xF070: closed_eye(),
    0xF0F3: toad(), 0xF1F6: slashed(toad()),
    0xF244: ramen(0), 0xF243: ramen(0.27), 0xF242: ramen(0.5), 0xF241: ramen(0.75), 0xF240: ramen(1),
    0xF0079: ramen(1),
    0xF092F: rinnegan(0), 0xF091F: rinnegan(1), 0xF0922: rinnegan(2), 0xF0925: rinnegan(3), 0xF0928: rinnegan(4),
    0xF05AA: slashed(rinnegan(4)),
    0xF4BC: shuriken(), 0xEFC5: scroll(),
    0xF0E51: mangekyo(),
    0xF057F: note(0), 0xF0580: note(1), 0xF057E: note(2), 0xF075F: note(0, True),
}
WIDE = (0xF244, 0xF243, 0xF242, 0xF241, 0xF240)  # like the battery
SIGNS = "子丑寅卯辰巳午未申"  # the first nine hand signs, for the workspaces 1 to 9
KANJI = "忍火水風土雷世界の国里影終末谷暁渦"


# --- the fonts ----------------------------------------------------------------
def save(path, family, glyphs, upm, ascent, descent, credit):
    """glyphs: {code point: (path with y going up, advance)}"""
    order = [".notdef"] + [f"u{c:X}" for c in glyphs]
    outlines, widths = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (upm // 2, 0)}
    for code, (shape, advance) in glyphs.items():
        pen = TTGlyphPen(None)
        shape.draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        outlines[f"u{code:X}"] = pen.glyph()
        widths[f"u{code:X}"] = (round(advance), 0)
    fb = FontBuilder(upm, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({c: f"u{c:X}" for c in glyphs})
    fb.setupGlyf(outlines)
    table = fb.font["glyf"]
    fb.setupHorizontalMetrics({n: (w, getattr(table[n], "xMin", 0)) for n, (w, _l) in widths.items()})
    fb.setupHorizontalHeader(ascent=ascent, descent=descent)
    fb.setupNameTable({"familyName": family, "styleName": "Regular", "fullName": family, "psName": family.replace(" ", ""),
                       "copyright": credit, "version": "1.0"})
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=descent, usWinAscent=ascent, usWinDescent=-descent)
    fb.setupPost()
    fb.save(path)


def outline(font, code):
    """(path, advance) of a character in a font."""
    name, glyphs = font.getBestCmap()[code], font.getGlyphSet()
    p = pathops.Path()
    glyphs[name].draw(p.getPen(glyphSet=glyphs))
    p.simplify(fix_winding=True)
    return p, glyphs[name].width


def fonts(yuji, folder):
    nerd = TTFont(NERD)
    upm, top, bottom = nerd["head"].unitsPerEm, nerd["hhea"].ascent, nerd["hhea"].descent
    icons = {}
    for code, shape in ICONS.items():
        old, advance = outline(nerd, code)
        x0, y0, x1, y1 = old.bounds
        size = (x1 - x0) * 1.06 if code in WIDE else max(x1 - x0, y1 - y0)
        k = size / 24  # in the middle of the symbol it replaces, and as large
        icons[code] = (shape.transform(k, 0, 0, -k, (x0 + x1) / 2 - 12 * k, (y0 + y1) / 2 + 12 * k), advance)
    save(folder + "/NinjaIcons.ttf", "Ninja Icons", icons, upm, top, bottom, "Drawn for the Naruto theme of Arch_DotFiles")

    font = TTFont(yuji)
    k = upm / font["head"].unitsPerEm
    letters, signs = {}, {}
    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -,.'!?:&"
    for char, source in [*zip(chars + KANJI, chars + KANJI), *zip("123456789", SIGNS)]:
        p, advance = outline(font, ord(source))
        (signs if source in SIGNS else letters)[ord(char)] = (p.transform(k, 0, 0, k, 0, 0), advance * k)
    width = nerd["hmtx"][nerd.getBestCmap()[ord("[")]][0]
    blade = kunai().transform(upm / 26, 0, 0, -upm / 26, width / 2 - 12 * upm / 26, 0.79 * upm)
    signs[ord("[")] = signs[ord("]")] = (blade, width)
    for name, glyphs in (("Letters", letters), ("Signs", signs)):
        save(f"{folder}/Ninja{name}.ttf", f"Ninja {name}", glyphs, upm, top, bottom,
             "Shapes from Yuji Boku, Copyright 2021 The Yuji Project Authors. SIL Open Font License 1.1")


def pictures(folder):
    """The same drawings as SVG files: the lock screen's logo, the power menu, the watermark."""
    def svg(name, path, color, box="0 0 24 24", size='width="96" height="96"'):
        pen = SVGPathPen(None)
        path.draw(pen)
        with open(f"{folder}/{name}.svg", "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="{box}" fill="{color}">'
                    f'<path d="{pen.getCommands()}"/></svg>\n')

    svg("mask", large_leaf(), "#FFFFFF", size='width="720" height="720"')
    for name, shape in (("lock", scroll()), ("logout", flying_kunai()), ("suspend", closed_eye()),
                        ("hibernate", gourd()), ("shutdown", cloud()), ("reboot", swirl())):
        svg("power-" + name, shape, "#F7EBD3")
        svg(f"power-{name}-hover", shape, "#FF9A2E")
    svg("watermark", swirl(), "#FF8A1F", "-2 -2 28 28", 'width="600" height="600" opacity="0.09"')


fonts(*sys.argv[1:])
pictures(sys.argv[2])
