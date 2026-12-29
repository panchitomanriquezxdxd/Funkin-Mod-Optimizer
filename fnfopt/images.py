"""Optimización de PNG. Nunca cambia las dimensiones (los atlas XML siguen válidos)."""
import io
import re

from PIL import Image, ImageChops, ImageStat

Image.MAX_IMAGE_PIXELS = 16384 * 16384

try:
    import oxipng  # opcional (PC)
except ImportError:
    oxipng = None

# Texturas que los shaders recolorean por canal exacto: solo sin pérdida.
SHADER_SENSITIVE = re.compile(r"(note_?skins?|note_?splash|note_assets|notes?/|shader|lut|mask)", re.I)

FASTOCTREE = getattr(getattr(Image, "Quantize", Image), "FASTOCTREE", 2)


def _save(img, **extra):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True, compress_level=9, **extra)
    return buf.getvalue()


def _is_16bit(data):
    return len(data) > 25 and data[24] == 16


def _premultiplied(rgba):
    """Compara como se ve en pantalla: el color de píxeles transparentes no cuenta."""
    r, g, b, a = rgba.split()
    return Image.merge("RGBA", (ImageChops.multiply(r, a), ImageChops.multiply(g, a),
                                ImageChops.multiply(b, a), a))


def _error(original, candidate):
    diff = ImageChops.difference(_premultiplied(original), _premultiplied(candidate))
    rms = ImageStat.Stat(diff).rms
    return sum(rms) / len(rms)


def optimize_png(data, rel_path, max_error):
    """Devuelve (bytes, tamaño). max_error=0 significa solo sin pérdida."""
    with Image.open(io.BytesIO(data)) as img:
        size = img.size
        animated = getattr(img, "n_frames", 1) > 1
        if animated or _is_16bit(data):
            return data, size
        img.load()
        best = data
        extra = {}
        if img.info.get("icc_profile"):
            extra["icc_profile"] = img.info["icc_profile"]

        lossless = _save(img, **extra)
        if len(lossless) < len(best):
            best = lossless

        lossy_ok = max_error > 0 and not SHADER_SENSITIVE.search(rel_path)
        if lossy_ok and img.mode in ("RGB", "RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            # Color a cero donde alfa == 0: invisible y comprime mucho mejor.
            mask = rgba.getchannel("A").point(lambda v: 255 if v else 0)
            clean = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
            clean.paste(rgba, mask=mask)

            candidate = _save(clean, **extra)
            if len(candidate) < len(best):
                best = candidate

            quantized = clean.quantize(colors=256, method=FASTOCTREE)
            if _error(clean, quantized.convert("RGBA")) <= max_error:
                candidate = _save(quantized, **extra)
                if len(candidate) < len(best):
                    best = candidate

    if oxipng is not None:
        try:
            candidate = oxipng.optimize_from_memory(best, level=2)
            if len(candidate) < len(best):
                best = candidate
        except Exception:
            pass
    return best, size
