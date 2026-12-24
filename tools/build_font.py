"""Draws web/fonts/tala-pixel.ttf from the 5x7 dots below. Run it only after changing a letter.

    pip install fonttools
    python tools/build_font.py

Each letter is 5 columns, left to right. In a column, bit 0 is the top dot and bit 7 hangs below the line.
"""
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

DOT = 128
OUT = Path(__file__).resolve().parent.parent / "web" / "fonts" / "tala-pixel.ttf"

ASCII = """
0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0000070000
001C224100 0041221C00 2A1C7F1C2A 08083E0808 0080703000 0808080808 0000606000 2010080402
3E5149453E 00427F4000 7249494946 2141494D33 1814127F10 2745454539 3C4A494931 4121110907
3649494936 464949291E 0036360000 0080763600 0008142241 1414141414 4122140800 0201590906
3E415D594E 7C1211127C 7F49494936 3E41414122 7F4141413E 7F49494941 7F09090901 3E41415173
7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F021C027F 7F0408107F 3E4141413E
7F09090906 3E4151215E 7F09192946 2649494932 03017F0103 3F4040403F 1F2040201F 3F4038403F
6314081463 0304780403 6159494D43 007F414100 0204081020 0041417F00 0402010204 4040404040
0003040000 2054547840 7F28444438 3844444428 384444287F 3854545418 00087E0902 18A4A49C78
7F08040478 00447D4000 2040403D00 7F10284400 00417F4000 7C04780478 7C08040478 3844444438
FC18242418 18242418FC 7C08040408 4854545424 04043F4424 3C4040207C 1C2040201C 3C4030403C
4428102844 4C9090907C 4464544C44 0008364100 0000770000 0041360800 0201020402
""".split()

EXTRA = {
    "ñ": "7C0A050679", "Ñ": "7D0911227D", "á": "2054567940", "é": "3854565518", "í": "00447E4100",
    "ó": "3844464538", "ú": "3C4042217C", "‘": "0000070000", "’": "0000070000", "“": "0007000700",
    "”": "0007000700", "–": "0808080808", "—": "0808080808", "…": "4000400040", "•": "0018180000",
    "·": "0000080000", "●": "1C3E3E3E1C", "♪": "60703F020C", "₱": "157F151E04",
}


def dots(code):
    return [int(code[i:i + 2], 16) for i in range(0, 10, 2)]


def draw(columns):
    pen = TTGlyphPen(None)
    grow = 3        # dots overlap a little, so no hairline shows between them
    for x, column in enumerate(columns):
        bit = 0
        while bit < 8:
            if not column >> bit & 1:
                bit += 1
                continue
            start = bit
            while bit < 8 and column >> bit & 1:
                bit += 1
            left, right = x * DOT - grow, (x + 1) * DOT + grow
            top, bottom = (7 - start) * DOT + grow, (7 - bit) * DOT - grow
            pen.moveTo((left, bottom))
            pen.lineTo((left, top))
            pen.lineTo((right, top))
            pen.lineTo((right, bottom))
            pen.closePath()
    return pen.glyph()


def main():
    assert len(ASCII) == 95, len(ASCII)
    letters = {chr(32 + i): dots(code) for i, code in enumerate(ASCII)} | {k: dots(v) for k, v in EXTRA.items()}
    glyphs, widths, cmap = {".notdef": draw([127, 65, 65, 65, 127])}, {".notdef": 6 * DOT}, {}
    for letter, columns in letters.items():
        name = f"uni{ord(letter):04X}"
        cmap[ord(letter)] = name
        if letter == " ":
            columns, width = [], 4
        elif letter.isdigit():
            width = 6                       # digits share one width, so countdowns do not jump
        else:
            while columns and not columns[0]:
                columns = columns[1:]
            while columns and not columns[-1]:
                columns = columns[:-1]
            width = len(columns) + 1
        glyphs[name], widths[name] = draw(columns), width * DOT
    cmap[0xA0] = cmap[32]

    font = FontBuilder(8 * DOT, isTTF=True)
    font.setupGlyphOrder(list(glyphs))
    font.setupCharacterMap(cmap)
    font.setupGlyf(glyphs)
    table = font.font["glyf"]
    font.setupHorizontalMetrics({n: (w, getattr(table[n], "xMin", 0)) for n, w in widths.items()})
    font.setupHorizontalHeader(ascent=7 * DOT, descent=-DOT)
    font.setupNameTable({"familyName": "Tala Pixel", "styleName": "Regular"})
    font.setupOS2(sTypoAscender=7 * DOT, sTypoDescender=-DOT, sTypoLineGap=0,
                  usWinAscent=7 * DOT, usWinDescent=DOT, sCapHeight=7 * DOT, sxHeight=5 * DOT)
    font.setupPost()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    font.save(OUT)
    print(f"{OUT} ({OUT.stat().st_size} bytes, {len(letters)} letters)")


if __name__ == "__main__":
    main()
