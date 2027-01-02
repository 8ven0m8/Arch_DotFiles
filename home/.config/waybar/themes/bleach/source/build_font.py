"""Build the two small fonts of the Bleach theme.

  BleachIcons.ttf     own drawings, at the code points of the Nerd Font symbols they replace
  BleachNumerals.ttf  1-9 as kanji, and [ ] as Japanese brackets, from Reggae One (OFL)

Usage: build_font.py REGGAE_ONE.ttf OUTPUT_FOLDER   (needs fonttools and skia-pathops)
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
KANJI = "千年血戦死神瀞霊廷北東南西門懺罪宮十番隊世界"
UNION, DIFF, BOTH = pathops.PathOp.UNION, pathops.PathOp.DIFFERENCE, pathops.PathOp.INTERSECTION


# --- drawing, on a grid of 24 with y going down -------------------------------
def fill(d):
    p = pathops.Path()
    parse_path(d, p.getPen(glyphSet=None))
    return p


def line(d, width, cap=pathops.LineCap.BUTT_CAP):
    p = fill(d)
    p.stroke(width, cap, pathops.LineJoin.MITER_JOIN, 4)
    p.simplify(fix_winding=True)
    return p


def circle(x, y, r):
    k = r * 0.5523
    return fill(f"M{x - r} {y} C{x - r} {y - k} {x - k} {y - r} {x} {y - r} C{x + k} {y - r} {x + r} {y - k} {x + r} {y} "
                f"C{x + r} {y + k} {x + k} {y + r} {x} {y + r} C{x - k} {y + r} {x - r} {y + k} {x - r} {y}Z")


def flip(p):
    return p.transform(-1, 0, 0, 1, 24, 0)


def join(*parts):
    out = parts[0]
    for p in parts[1:]:
        out = pathops.op(out, p, UNION, fix_winding=True)
    return out


def cut(base, *parts):
    for p in parts:
        base = pathops.op(base, p, DIFF, fix_winding=True)
    return base


def both(a, b):
    return pathops.op(a, b, BOTH, fix_winding=True)


def slashed(p):
    """Crossed out by a sword cut that is thin at its ends."""
    return join(cut(p, fill("M0 0.5 L3 0 L24 21 L23.5 24 L21 24 L0 3Z")), fill("M1 1 L13.4 10.8 L23 23 L10.8 13.4Z"))


def mask():
    face = fill("M12 1 C18 1 21 5 21 10 C21 14 19.4 17 17.4 19.4 L16 23 H8 L6.6 19.4 C4.6 17 3 14 3 10 C3 5 6 1 12 1Z")
    eye = fill("M4.8 9 L10.8 11.4 C10.8 13.8 8.8 14.8 7 13.8 C5.6 13 4.8 11 4.8 9Z")
    teeth = [line(f"M{x} 16.8 V21.4", 0.9) for x in (9.4, 12, 14.6)]
    marks = [fill("M13 0 H15 L15.4 8.6Z"), fill("M17 1.6 L19 3.4 L17.6 9.4Z")]
    return cut(face, eye, flip(eye), line("M7 19 H17", 1), *teeth, *marks)


def almighty():
    lid = cut(fill("M0.6 12 C5 4.6 19 4.6 23.4 12 C19 19.4 5 19.4 0.6 12Z"), fill("M3.4 12 C7 7 17 7 20.6 12 C17 17 7 17 3.4 12Z"))
    return join(lid, cut(circle(9.1, 12, 2.7), circle(9.1, 12, 0.9)), cut(circle(14.9, 12, 2.7), circle(14.9, 12, 0.9)))


def closed_eye():
    lashes = [line(d, 1.7) for d in ("M12 14 V19", "M6.6 13 L4.4 17", "M17.4 13 L19.6 17")]
    return join(fill("M0.8 9 C6 14 18 14 23.2 9 C18 17.4 6 17.4 0.8 9Z"), *lashes)


def butterfly():
    upper = cut(fill("M11.2 12 C10 5.4 5 1.6 0.6 2.4 C0.4 8.4 4 13 11.2 12.8Z"), circle(5.2, 6.8, 1.25))
    lower = fill("M11.2 13.4 C6.6 13 3.8 15 4.4 18 C4.8 20 6.2 20.6 6.4 23.4 C8.8 21.4 11.2 18 11.2 14Z")
    feeler = line("M11.8 8.6 C11.4 5.6 10.4 3.6 8.8 2.4", 0.9)
    return join(upper, flip(upper), lower, flip(lower), feeler, flip(feeler), fill("M12 7 L13 10 L12.5 19 H11.5 L11 10Z"))


def sword(level):
    """A blade that is filled from the hilt on."""
    blade = fill("M5.6 8.4 H17.2 C20 9.4 22.4 12 24 15.8 H5.6Z")
    inside = fill("M6.8 9.8 H16.8 C18.8 10.6 20.4 12.2 21.6 14.4 H6.8Z")
    end = 6.8 + (21.6 - 6.8) * level
    parts = [cut(blade, inside), fill("M4 6.6 H5.6 V17.4 H4Z"), fill("M0 10.4 H4 V13.8 H0Z")]
    if level:
        parts.append(both(inside, fill(f"M6 8 H{end} V17 H6Z")))
    return join(*parts)


def waves(level):
    """Getsuga: crescents that fly up, one more for each step of the signal."""
    wedge = fill("M12 23 L-6 3 V-6 H30 V3Z")
    parts = [fill("M12 17.4 L14.4 20.4 L12 23.4 L9.6 20.4Z") if level else line("M12 18.4 L13.8 20.6 L12 22.8 L10.2 20.6Z", 0.8)]
    for i, r in enumerate((8.4, 13.6, 18.8), 2):
        thick = 3.4 if level >= i else 1
        parts.append(both(cut(circle(12, 21, r), circle(12, 21 + thick, r)), wedge))
    return join(*parts)


def quincy():
    """The five-armed star of the Quincy, on a ring."""
    spots = []
    for i in range(10):
        r, a = (11.8, 2.5)[i % 2], math.pi * (i / 5 - 0.5)
        spots.append(f"{12 + r * math.cos(a):.2f} {12.6 + r * math.sin(a):.2f}")
    return join(fill("M" + " L".join(spots) + "Z"), cut(circle(12, 12.6, 7.4), circle(12, 12.6, 5.9)))


def hogyoku():
    frame = cut(fill("M12 0.4 L23.6 12 L12 23.6 L0.4 12Z"), fill("M12 3.4 L20.6 12 L12 20.6 L3.4 12Z"))
    return join(frame, cut(circle(12, 12, 4.8), fill("M9.2 11.6 C9.4 10 10.4 9 12 8.8 C11 9.8 10.4 10.6 10.2 11.8Z")))


def bow():
    return join(fill("M5 0.6 C20 4 20 20 5 23.4 C15 19 15 5 5 0.6Z"), line("M5.4 1 V23", 0.9), line("M1 12 H19", 1.6),
                fill("M23.8 12 L17.6 8.6 L19 12 L17.6 15.4Z"), fill("M0 9.4 L3.4 12 L0 14.6Z"))


ICONS = {
    0xF08C7: mask(),
    0xF06E: almighty(), 0xF070: closed_eye(),
    0xF0F3: butterfly(), 0xF1F6: slashed(butterfly()),
    0xF244: sword(0), 0xF243: sword(0.25), 0xF242: sword(0.5), 0xF241: sword(0.75), 0xF240: sword(1),
    0xF0079: sword(1),
    0xF092F: waves(0), 0xF091F: waves(1), 0xF0922: waves(2), 0xF0925: waves(3), 0xF0928: waves(4),
    0xF05AA: slashed(waves(4)),
    0xF4BC: quincy(), 0xEFC5: hogyoku(),
    0xF0E51: bow(),
}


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


def main(reggae, folder):
    nerd = TTFont(NERD)
    upm, top, bottom = nerd["head"].unitsPerEm, nerd["hhea"].ascent, nerd["hhea"].descent
    icons = {}
    for code, shape in ICONS.items():
        old, advance = outline(nerd, code)
        x0, y0, x1, y1 = old.bounds
        size = max(x1 - x0, y1 - y0)
        if code in (0xF244, 0xF243, 0xF242, 0xF241, 0xF240):  # wide and flat, like the battery
            size = (x1 - x0) * 1.06
        k = size / 24
        # In the middle of the symbol it replaces, and as large.
        icons[code] = (shape.transform(k, 0, 0, -k, (x0 + x1) / 2 - 12 * k, (y0 + y1) / 2 + 12 * k), advance)
        print(hex(code), "old", [round(v) for v in old.bounds], "new", [round(v) for v in icons[code][0].bounds], advance)
    save(folder + "/BleachIcons.ttf", "Bleach Icons", icons, upm, top, bottom, "Drawn for the Bleach theme of Arch_DotFiles")

    font = TTFont(reggae)
    k = upm / font["head"].unitsPerEm
    marks = {}
    for char, source in zip("123456789[]", "一二三四五六七八九「」"):
        p, advance = outline(font, ord(source))
        x0, _y0, x1, _y1 = p.bounds
        if char in "[]":  # as narrow as the brackets they replace
            width = nerd["hmtx"][nerd.getBestCmap()[ord(char)]][0]
            q = k * 0.92
            marks[ord(char)] = (p.transform(q, 0, 0, q, width / 2 - (x0 + x1) / 2 * q, -10), width)
        else:
            marks[ord(char)] = (p.transform(k, 0, 0, k, 0, 0), advance * k)
    for char in KANJI:
        p, advance = outline(font, ord(char))
        marks[ord(char)] = (p.transform(k, 0, 0, k, 0, 0), advance * k)
    save(folder + "/BleachNumerals.ttf", "Bleach Numerals", marks, upm, top, bottom,
         "Shapes from Reggae One, Copyright 2020 The Reggae Project Authors. SIL Open Font License 1.1")


def pictures(reggae, folder):
    """The same drawings as SVG files: the lock screen's logo, the power menu, the watermark."""
    def svg(name, path, color, box="0 0 24 24", size='width="96" height="96"'):
        pen = SVGPathPen(None)
        path.draw(pen)
        with open(f"{folder}/{name}.svg", "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="{box}" fill="{color}">'
                    f'<path d="{pen.getCommands()}"/></svg>\n')

    svg("mask", mask(), "#FFFFFF", "3 1 18 22", 'width="540" height="660"')
    for name, shape in (("lock", sword(1)), ("logout", butterfly()), ("suspend", closed_eye()),
                        ("hibernate", quincy()), ("shutdown", mask()), ("reboot", hogyoku())):
        svg("power-" + name, shape, "#F1EEE6")
        svg(f"power-{name}-hover", shape, "#6CC7FF")
    font = TTFont(reggae)
    k, column = 100 / font["head"].unitsPerEm, []
    for i, char in enumerate(KANJI[:4]):
        p, advance = outline(font, ord(char))
        column.append(p.transform(k, 0, 0, -k, 50 - advance * k / 2, 88 + 100 * i))
    svg("watermark", join(*column), "#F1EEE6", "-10 -10 120 420", 'width="360" height="1260" opacity="0.08"')


main(*sys.argv[1:])
pictures(*sys.argv[1:])
