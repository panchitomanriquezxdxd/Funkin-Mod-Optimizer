"""Genera el icono, la pantalla de carga y el banner (diseño propio)."""
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from fnfopt import theme  # noqa: E402

ASSETS = os.path.join(ROOT, "assets")
FONT = os.path.join(ASSETS, "Bungee-Regular.ttf")
S = 2048  # lienzo de trabajo (se reduce a 512 para suavizar bordes)


def arrow(color, angle, size):
    """Flecha gruesa apuntando hacia abajo, girada 'angle' grados."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = [(.33, .10), (.67, .10), (.67, .46), (.90, .46), (.50, .90), (.10, .46), (.33, .46)]
    pts = [(x * size, y * size) for x, y in pts]
    for width, fill in ((int(size * .15), "#07050d"), (int(size * .07), "#ffffff")):
        d.line(pts + pts[:2], fill=fill, width=width, joint="curve")
    d.polygon(pts, fill=color)
    return layer.rotate(angle, resample=Image.BICUBIC)


def radial_background():
    top = Image.new("RGB", (S, S), "#4a1d7a")
    bottom = Image.new("RGB", (S, S), "#0d0818")
    mask = Image.radial_gradient("L").resize((S, S))
    bg = Image.composite(bottom, top, mask).convert("RGBA")
    rays = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(rays)
    for start in range(0, 360, 30):
        d.pieslice((-S, -S, 2 * S, 2 * S), start, start + 13, fill=(255, 255, 255, 14))
    return Image.alpha_composite(bg, rays)


def emblem():
    """Cuatro flechas que empujan hacia el centro: comprimir."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    size = int(S * .36)
    far = int(S * .07)
    mid = (S - size) // 2
    # ángulo de PIL: antihorario
    for color, angle, pos in ((theme.GREEN, 0, (mid, far)),
                              (theme.CYAN, 180, (mid, S - far - size)),
                              (theme.PURPLE, 90, (far, mid)),
                              (theme.PINK, -90, (S - far - size, mid))):
        layer.alpha_composite(arrow(color, angle, size), pos)
    d = ImageDraw.Draw(layer)
    c, r = S // 2, int(S * .075)
    d.polygon([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], fill=theme.YELLOW,
              outline="#07050d", width=S // 90)
    glow = layer.filter(ImageFilter.GaussianBlur(S // 50))
    return Image.alpha_composite(glow, layer)


def icon():
    img = Image.alpha_composite(radial_background(), emblem())
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=S // 5, fill=255)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img.resize((512, 512), Image.LANCZOS)


def title(draw, xy, text, size, fill):
    font = ImageFont.truetype(FONT, size)
    x, y = xy
    draw.text((x + size // 10, y + size // 10), text, font=font, fill="#000000")
    draw.text((x, y), text, font=font, fill=fill, stroke_width=max(2, size // 14),
              stroke_fill="#07050d")


def main():
    os.makedirs(ASSETS, exist_ok=True)
    ic = icon()
    ic.save(os.path.join(ASSETS, "icon.png"), optimize=True)
    ic.save(os.path.join(ASSETS, "icon.ico"), sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])

    splash = Image.new("RGBA", (1024, 1024), theme.BG)
    splash.alpha_composite(ic.resize((480, 480), Image.LANCZOS), (272, 190))
    d = ImageDraw.Draw(splash)
    font = ImageFont.truetype(FONT, 76)
    for text, y, color in (("FUNKIN MOD", 720, theme.PINK), ("OPTIMIZER", 815, theme.CYAN)):
        title(d, ((1024 - d.textlength(text, font=font)) / 2, y), text, 76, color)
    splash.convert("RGB").save(os.path.join(ASSETS, "presplash.png"), optimize=True)

    banner = Image.new("RGBA", (1440, 260), theme.BG)
    banner.alpha_composite(ic.resize((210, 210), Image.LANCZOS), (20, 25))
    d = ImageDraw.Draw(banner)
    title(d, (270, 40), "FUNKIN MOD", 92, theme.PINK)
    title(d, (270, 140), "OPTIMIZER", 92, theme.CYAN)
    banner.resize((720, 130), Image.LANCZOS).convert("RGB").save(
        os.path.join(ASSETS, "banner.png"), optimize=True)


if __name__ == "__main__":
    main()
