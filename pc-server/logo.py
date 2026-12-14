from pathlib import Path

from PIL import Image, ImageDraw

from appearance import ACCENT, CARD, CONTROL, ON_ACCENT


def brand_image(size):
    """Draw the same two subtitle bubbles as Android's brand_symbol."""
    scale = 4
    image = Image.new("RGBA", (108 * scale, 108 * scale))
    glyph = ImageDraw.Draw(image)

    def rounded(box, radius, fill):
        glyph.rounded_rectangle(tuple(point * scale for point in box), radius * scale, fill=fill)

    def tail(points, fill):
        glyph.polygon([(x * scale, y * scale) for x, y in points], fill=fill)

    rounded((0, 0, 107, 107), 18, CARD)
    blue = "#9eb3d8"
    rounded((46, 29, 81, 58), 7, blue)
    tail(((62, 57), (71, 57), (71, 65)), blue)
    rounded((54, 36, 73, 40), 2, CONTROL)
    rounded((26, 45, 72, 76), 8, ACCENT)
    tail(((36, 75), (48, 75), (36, 84)), ACCENT)
    rounded((35, 55, 63, 59), 2, ON_ACCENT)
    rounded((35, 64, 56, 68), 2, ON_ACCENT)
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build the Windows application icon.")
    parser.add_argument("output", type=Path)
    path = parser.parse_args().output
    brand_image(256).save(path, format="ICO", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
