#!/usr/bin/env python3
"""Draw the Simple Chess icon.

Only needed when the icon must change.  Requirements: pillow.

    python3 packaging/make_icon.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SIZE = 1024
RADIUS = 210

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    str(Path.home() / ".local/share/fonts/DejaVuSans.ttf"),
]

TOP_COLOR = (58, 110, 74)
BOTTOM_COLOR = (20, 47, 32)
PIECE_COLOR = (245, 234, 211)


def find_font() -> Path:
    for name in FONT_CANDIDATES:
        path = Path(name)
        if path.is_file():
            return path
    raise SystemExit("DejaVuSans.ttf was not found.  Pass a font path in FONT_CANDIDATES.")


def gradient(size: int) -> Image.Image:
    strip = Image.new("RGB", (1, size))
    pixels = strip.load()
    for y in range(size):
        mix = y / (size - 1)
        pixels[0, y] = tuple(
            int(TOP_COLOR[channel] * (1 - mix) + BOTTOM_COLOR[channel] * mix)
            for channel in range(3)
        )
    return strip.resize((size, size))


def main() -> None:
    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    background = gradient(SIZE).convert("RGBA")

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), RADIUS, fill=255)
    icon.paste(background, (0, 0), mask)

    # Soft checker board texture, very light.
    squares = 8
    step = SIZE // squares
    texture = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(texture)
    for row in range(squares):
        for column in range(squares):
            if (row + column) % 2 == 0:
                draw.rectangle(
                    (column * step, row * step, (column + 1) * step, (row + 1) * step),
                    fill=(255, 255, 255, 10),
                )
    icon.alpha_composite(Image.composite(texture, Image.new("RGBA", (SIZE, SIZE)), mask))

    # Inner border.
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle(
        (18, 18, SIZE - 19, SIZE - 19), RADIUS - 12, outline=(255, 255, 255, 55), width=6
    )

    font = ImageFont.truetype(str(find_font()), 700)
    glyph = "\u265e"  # black knight
    text_layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    text_draw = ImageDraw.Draw(text_layer)
    text_draw.text((SIZE / 2, SIZE / 2 - 20), glyph, font=font, fill=PIECE_COLOR, anchor="mm")

    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.text(
        (SIZE / 2 + 6, SIZE / 2 + 6), glyph, font=font, fill=(0, 0, 0, 140), anchor="mm"
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    icon.alpha_composite(shadow)
    icon.alpha_composite(text_layer)

    assets = ROOT / "simple_chess" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    icon.resize((512, 512), Image.LANCZOS).save(assets / "simple-chess.png")
    icon.resize((256, 256), Image.LANCZOS).save(ROOT / "packaging" / "simple-chess.png")
    print("Wrote simple_chess/assets/simple-chess.png and packaging/simple-chess.png")


if __name__ == "__main__":
    main()
