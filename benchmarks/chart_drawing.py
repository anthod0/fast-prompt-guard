"""Draw benchmark figures in Pillow and export matching SVG with outlined fonts."""

from functools import cache
from html import escape
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

S = 4


@cache
def face(path):
    return TTFont(path)


class Chart(ImageDraw.ImageDraw):
    def __init__(self, height, title):
        self.image = Image.new("RGB", (1600 * S, height * S), "white")
        super().__init__(self.image)
        w, h = self.image.size
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w // 2}" height="{h // 2}" viewBox="0 0 {w} {h}" role="img">',
            f"<title>{escape(title)}</title>",
            '<rect width="100%" height="100%" fill="white"/>',
        ]

    def line(self, xy, fill, width):
        super().line(xy, fill, width)
        x, y, a, b = xy
        self.svg.append(
            f'<path d="M{x} {y}L{a} {b}" stroke="{fill}" stroke-width="{width}"/>'
        )

    def ellipse(self, xy, fill):
        super().ellipse(xy, fill)
        x, y, a, b = xy
        self.svg.append(
            f'<ellipse cx="{(x + a) / 2}" cy="{(y + b) / 2}" rx="{(a - x) / 2}" ry="{(b - y) / 2}" fill="{fill}"/>'
        )

    def box(self, xy, fill, radius=0, bar=False):
        x, y, a, b = xy
        if radius:
            super().rounded_rectangle(
                xy, radius, fill, corners=(True, True, not bar, not bar)
            )
        else:
            super().rectangle(xy, fill)
        self.svg.append(
            f'<rect x="{x}" y="{y}" width="{a - x}" height="{b - y}" rx="{radius}" fill="{fill}"/>'
        )
        if bar:
            self.svg.append(
                f'<rect x="{x}" y="{b - radius}" width="{a - x}" height="{radius}" fill="{fill}"/>'
            )

    def label(self, xy, value, font, fill, anchor, stroke=0):
        self.text(
            xy,
            value,
            font=font,
            fill=fill,
            anchor=anchor,
            stroke_width=stroke,
            stroke_fill="white",
        )
        # Use Pillow's anchor and kerning even when the viewer lacks the fonts.
        x, y = xy
        left, top, *_ = font.getbbox(value, anchor=anchor)
        dx, dy, *_ = font.getbbox(value, anchor="ls")
        font_file = face(font.path)
        scale = font.size / font_file["head"].unitsPerEm
        glyphs = font_file.getGlyphSet()
        cmap = font_file.getBestCmap()
        self.svg.append(
            f'<g transform="translate({x + left - dx} {y + top - dy}) scale({scale} {-scale})" fill="{fill}" aria-label="{escape(value)}">'
        )
        paths = []
        for i, char in enumerate(value):
            if char == " ":
                continue
            pen = SVGPathPen(glyphs)
            glyphs[cmap[ord(char)]].draw(pen)
            offset = (font.getlength(value[: i + 1]) - font.getlength(char)) / scale
            paths.append(
                f'<path transform="translate({offset:.2f})" d="{pen.getCommands()}"/>'
            )
        if stroke:
            self.svg.extend(
                [
                    f'<g stroke="white" stroke-width="{2 * stroke / scale}" stroke-linejoin="round">',
                    *paths,
                    "</g>",
                ]
            )
        self.svg.extend([*paths, "</g>"])

    def save(self, name):
        path = Path(f"docs/benchmark-{name}")
        w, h = self.image.size
        self.image.resize((w // 2, h // 2), Image.Resampling.LANCZOS).save(
            path.with_suffix(".png")
        )
        path.with_suffix(".svg").write_text("\n".join([*self.svg, "</svg>\n"]))
