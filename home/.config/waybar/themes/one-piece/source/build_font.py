"""Build the two small fonts and the pictures of the One Piece theme.

  PirateIcons.ttf    own drawings, at the code points of the Nerd Font symbols they replace
  PirateLetters.ttf  letters and numbers like on a wanted poster, from Rye (OFL), and [ ] as bones

Usage: build_font.py RYE.ttf OUTPUT_FOLDER   (needs fonttools and skia-pathops)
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


def jolly_roger():
    """Skull, crossed bones and the straw hat with its band."""
    bones = join(bone(2.2, 9.6, 21.8, 21.6, 2, 1.55), bone(21.8, 9.6, 2.2, 21.6, 2, 1.55))
    head = join(oval(12, 13.4, 6.7, 6.3), fill("M8 17 H16 V21 Q16 22.6 14.4 22.6 H9.6 Q8 22.6 8 21Z"))
    halo = join(oval(12, 13.4, 7.7, 7.3), fill("M7 17 H17 V21 Q17 23.6 14.4 23.6 H9.6 Q7 23.6 7 21Z"), oval(12, 9.4, 11.6, 2.7))
    face = cut(head, oval(9.1, 14.2, 2, 2.2), oval(14.9, 14.2, 2, 2.2), oval(12, 17, 0.8, 0.65),
               line("M8.4 19.3 H15.6", 0.7), *(line(f"M{x} 18.4 V22.6", 0.7) for x in (10.2, 12, 13.8)))
    crown = fill("M6 8.2 C6 3 8.6 0.8 12 0.8 C15.4 0.8 18 3 18 8.2Z")
    hat = join(cut(crown, fill("M5.8 5.9 Q12 7.3 18.2 5.9 L18.3 7.7 Q12 9.1 5.7 7.7Z")), cut(oval(12, 9.2, 10.8, 1.9), fill("M5 6 H19 V8.3 Q12 9.7 5 8.3Z")))
    return join(cut(bones, halo), cut(face, oval(12, 9.2, 11.4, 2.5)), hat)


def snail(awake):
    """A Den Den Mushi, the telephone snail."""
    shell = cut(circle(15, 11.4, 7.6), line("M15 11.4 C15 10 17.2 10.2 17.2 12 C17.2 14.6 12 14.6 12 11 C12 6.6 20 6.6 20 11.6", 1.5, ROUND))
    foot = fill("M1.4 22.6 C0.6 20.6 2.4 20.4 3 18.6 C3.6 16.6 2 15 2.2 12.8 H7.4 C7.2 15.6 8 18.6 11 18.8 H21 C23 19.2 23.6 21 23.2 22.6Z")
    handset = join(line("M10.8 2.6 H19.2", 2.2, ROUND), line("M10.4 2.6 V4", 2.8, ROUND), line("M19.6 2.6 V4", 2.8, ROUND))
    if awake:
        eyes = join(line("M3.4 13 L2.8 8", 1.1), line("M6.2 13 L6.8 8", 1.1), circle(2.6, 6.4, 2.4), circle(7, 6.4, 2.4))
        eyes = cut(eyes, circle(2.9, 6.6, 0.95), circle(6.7, 6.6, 0.95))
    else:
        eyes = join(line("M3.4 13.4 L2.9 11", 1.1), line("M6.2 13.4 L6.7 11", 1.1), circle(2.6, 9.8, 2.3), circle(7, 9.8, 2.3))
        eyes = cut(eyes, line("M0.9 9.8 Q2.6 11.4 4.3 9.8", 0.9), line("M5.4 9.8 Q7 11.4 8.7 9.8", 0.9))
    return join(cut(shell, line("M10.4 3.4 H19.6", 3.6)), cut(foot, circle(15, 11.4, 8.3)), handset, eyes)


def news_coo():
    """The gull that brings the paper, with its cap and bag."""
    wing = fill("M10.4 12.4 C8.6 6.4 5 3.4 0.4 3 C1 5 1.8 6 3 6.8 C2.4 7 1.8 7 1.4 6.8 C2.2 9 3.4 10 4.8 10.4 L3.8 10.8 C5.4 13 8 14 10.4 14Z")
    body = fill("M12 6.6 C15.4 6.6 15.8 9.4 15.4 12 C15 15 14.2 18 12 21.4 C9.8 18 9 15 8.6 12 C8.2 9.4 8.6 6.6 12 6.6Z")
    cap = join(fill("M8.4 6.2 C8.4 3 10 2 12 2 C14 2 15.6 3 15.6 6.2Z"), line("M7.4 6.6 H16.6", 1.3, ROUND))
    bag = join(fill("M8.4 15.8 H15.6 V22.4 H8.4Z"))
    wing = cut(wing, line("M12 6 V20", 7.6))
    return beside(wing, flip(wing), join(cut(body, circle(10.5, 9, 0.8), circle(13.5, 9, 0.8), fill("M10.8 10.6 H13.2 L12 13Z"),
                fill("M7.4 14.8 H16.6 V23 H7.4Z")), cap, cut(bag, line("M9.8 18 H14.2", 0.9), line("M9.8 20.2 H14.2", 0.9))))


def meat(level):
    """A drumstick, eaten from the thick end."""
    def hunk(k):
        def p(x, y):
            return f"{8.6 + (x - 8.6) * k:.2f} {12 + (y - 12) * k:.2f}"
        return fill(f"M{p(0.4, 12)} C{p(0.4, 6.6)} {p(4.2, 3.6)} {p(8.4, 3.8)} C{p(12.6, 4)} {p(14.4, 8.8)} {p(17.4, 10.2)} "
                    f"L{p(17.4, 13.8)} C{p(14.4, 15.2)} {p(12.6, 20)} {p(8.4, 20.2)} C{p(4.2, 20.4)} {p(0.4, 17.4)} {p(0.4, 12)}Z")
    grip = join(line("M17 12 H21.4", 2.3), circle(21.6, 10.1, 2.2), circle(21.6, 13.9, 2.2))
    inside = hunk(0.8)
    parts = [cut(grip, fill("M0 0 H18.3 V24 H0Z")), cut(hunk(1), inside)]
    if level:
        parts.append(both(inside, fill(f"M{15.8 - 13.9 * level} 0 H18 V24 H{15.8 - 13.9 * level}Z")))
    whole = beside(*parts[:1], join(*parts[1:]))
    return cut(whole, line("M4 9.6 C5 7.4 6.6 6.8 8.4 6.9", 1.1, ROUND)) if level > 0.9 else whole


def sea(level):
    """Waves, one more for each step of the signal."""
    parts = []
    for i in range(4):
        y, thick = 21 - i * 5.6, 3 if level > i else 0.9
        parts.append(line(f"M1 {y} Q3.8 {y - 4.6} 6.6 {y} T12 {y} T17.4 {y} T23 {y}", thick, ROUND))
    return join(*parts)


def helm():
    spokes = [turn(line("M12 1.4 V22.6", 1.7, ROUND), a) for a in (0, 45, 90, 135)]
    grips = [turn(line("M12 1.3 V3.6", 2.7, ROUND), a) for a in range(0, 360, 45)]
    return join(ring(12, 12, 8, 2.5), *spokes, *grips, cut(circle(12, 12, 3.2), circle(12, 12, 1.2)))


def chest():
    lid = fill("M1 10.4 V8.6 C1 4.6 3.4 2.4 6.6 2.4 H17.4 C20.6 2.4 23 4.6 23 8.6 V10.4Z")
    box = fill("M1 12 H23 V21.6 H1Z")
    bands = [line(f"M{x} 2 V22", 0.9) for x in (5.6, 18.4)]
    lock = fill("M9.4 9 H14.6 V15 Q14.6 17 12 17 Q9.4 17 9.4 15Z")
    return join(cut(join(lid, box), *bands, fill("M8.4 8 H15.6 V15 Q15.6 18 12 18 Q8.4 18 8.4 15Z")), cut(lock, circle(12, 12.6, 1.1), line("M12 12.6 V15.2", 0.9)))


def spyglass():
    tube = join(fill("M0.8 9 H8 V15 H0.8Z"), fill("M9.2 7.8 H15.6 V16.2 H9.2Z"), fill("M16.8 6.2 H23.2 V17.8 H16.8Z"))
    return turn(join(cut(tube, line("M18.6 5 V19", 0.9), line("M2.6 8 V16", 0.9)), line("M7 12 H18", 3)), -35)


def dial(level, mute=False):
    """A tone dial, the shell that keeps sounds."""
    shell = cut(fill("M8.4 21 C3.6 21 0.6 17.4 0.6 12.8 C0.6 7.4 4.4 3.4 9.2 3.4 C13 3.4 15.4 6 15.4 9.4 V21Z"),
                line("M8.4 12.6 C8.4 11.4 10.2 11.4 10.2 13 C10.2 15.4 5.8 15.2 5.8 12 C5.8 7.6 12.6 7.6 12.6 13 V18", 1.4, ROUND))
    arcs = [line(d, 1.7, ROUND) for d in ("M17.8 10.2 Q19 12.4 17.8 14.6", "M20 7.8 Q22.4 12.4 20 17")][:level]
    return join(shell, *arcs, *([line("M18 9.6 L23 14.8", 1.8, ROUND), line("M23 9.6 L18 14.8", 1.8, ROUND)] if mute else []))


def ship():
    """The Thousand Sunny, more or less."""
    hull = fill("M1.4 15.4 L4 16.4 H20 L23 14.4 C22.8 19 20.6 22.4 17.4 22.4 H7.2 C4 22.4 2 19.4 1.4 15.4Z")
    mane = cut(circle(3.4, 13.6, 3), circle(3.4, 13.6, 1.3))
    sails = join(fill("M6.6 4.4 H17.8 Q20 9 17.8 13.2 H6.6 Q8.6 9 6.6 4.4Z"))
    skull = join(circle(12.8, 8.2, 2.1), fill("M11.6 9 H14 V11.6 H11.6Z"))
    flag = fill("M12.6 0.4 L17 1.6 L12.6 2.8Z")
    return join(cut(hull, line("M5 19 H20", 0.8)), mane, cut(sails, skull), line("M12.4 0.4 V16.6", 0.9), flag)


def anchor():
    return join(ring(12, 3.6, 3, 1.5), line("M12 6 V21", 2.2), line("M6.6 9 H17.4", 2, ROUND), line("M2.8 13.6 C3.4 19 7 21.6 12 21.6 C17 21.6 20.6 19 21.2 13.6", 2.3),
                fill("M0.4 15.8 L2.6 11.2 L6 15Z"), fill("M23.6 15.8 L21.4 11.2 L18 15Z"))


def rose():
    """A compass rose."""
    long = join(*(turn(fill("M12 0.4 L13.7 10.3 L12 12 L10.3 10.3Z"), a) for a in range(0, 360, 90)))
    short = join(*(turn(fill("M12 5 L13 10.4 L12 12 L11 10.4Z"), a) for a in range(45, 360, 90)))
    return join(long, short, ring(12, 12, 7.4, 0.7), ring(12, 12, 8.6, 0.35))


ICONS = {
    0xF08C7: jolly_roger(),
    0xF06E: snail(True), 0xF070: snail(False),
    0xF0F3: news_coo(), 0xF1F6: slashed(news_coo()),
    0xF244: meat(0), 0xF243: meat(0.27), 0xF242: meat(0.5), 0xF241: meat(0.75), 0xF240: meat(1),
    0xF0079: meat(1),
    0xF092F: sea(0), 0xF091F: sea(1), 0xF0922: sea(2), 0xF0925: sea(3), 0xF0928: sea(4),
    0xF05AA: slashed(sea(4)),
    0xF4BC: helm(), 0xEFC5: chest(),
    0xF0E51: spyglass(),
    0xF057F: dial(0), 0xF0580: dial(1), 0xF057E: dial(2), 0xF075F: dial(0, True),
}
WIDE = (0xF244, 0xF243, 0xF242, 0xF241, 0xF240)  # like the battery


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


def fonts(rye, folder):
    nerd = TTFont(NERD)
    upm, top, bottom = nerd["head"].unitsPerEm, nerd["hhea"].ascent, nerd["hhea"].descent
    icons = {}
    for code, shape in ICONS.items():
        old, advance = outline(nerd, code)
        x0, y0, x1, y1 = old.bounds
        size = (x1 - x0) * 1.06 if code in WIDE else max(x1 - x0, y1 - y0)
        k = size / 24  # in the middle of the symbol it replaces, and as large
        icons[code] = (shape.transform(k, 0, 0, -k, (x0 + x1) / 2 - 12 * k, (y0 + y1) / 2 + 12 * k), advance)
    save(folder + "/PirateIcons.ttf", "Pirate Icons", icons, upm, top, bottom, "Drawn for the One Piece theme of Arch_DotFiles")

    font = TTFont(rye)
    k = upm / font["head"].unitsPerEm
    letters = {}
    for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -,.'!?:&":
        p, advance = outline(font, ord(char))
        letters[ord(char)] = (p.transform(k, 0, 0, k, 0, 0), advance * k)
    width = nerd["hmtx"][nerd.getBestCmap()[ord("[")]][0]
    upright = bone(12, 2.6, 12, 21.4, 2.6, 2.4).transform(upm / 26, 0, 0, -upm / 26, width / 2 - 12 * upm / 26, 0.79 * upm)
    letters[ord("[")] = letters[ord("]")] = (upright, width)
    save(folder + "/PirateLetters.ttf", "Pirate Letters", letters, upm, top, bottom,
         "Shapes from Rye, Copyright (c) 2011 Nicole Fally, with Reserved Font Name Rye. SIL Open Font License 1.1")


def pictures(folder):
    """The same drawings as SVG files: the lock screen's logo, the power menu, the watermark."""
    def svg(name, path, color, box="0 0 24 24", size='width="96" height="96"'):
        pen = SVGPathPen(None)
        path.draw(pen)
        with open(f"{folder}/{name}.svg", "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="{box}" fill="{color}">'
                    f'<path d="{pen.getCommands()}"/></svg>\n')

    svg("mask", jolly_roger(), "#FFFFFF", size='width="720" height="720"')
    for name, shape in (("lock", chest()), ("logout", ship()), ("suspend", snail(False)),
                        ("hibernate", anchor()), ("shutdown", jolly_roger()), ("reboot", helm())):
        svg("power-" + name, shape, "#F3E3C3")
        svg(f"power-{name}-hover", shape, "#FFD166")
    svg("watermark", rose(), "#F3E3C3", "-2 -2 28 28", 'width="600" height="600" opacity="0.08"')


fonts(*sys.argv[1:])
pictures(sys.argv[2])
