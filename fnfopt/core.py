"""Recorre el mod, optimiza cada archivo y escribe una copia. El original no se modifica."""
import hashlib
import os
import shutil
import sys
import tempfile
import threading
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from . import engines, ffmpeg
from .images import optimize_png
from .textfiles import minify_json, minify_xml

PROFILES = {
    "seguro": dict(png_error=0.0, ogg_quality=None, video_crf=None, remove_sources=False),
    "equilibrado": dict(png_error=2.5, ogg_quality=4, video_crf=28, remove_sources=False),
    "agresivo": dict(png_error=6.0, ogg_quality=2, video_crf=32, remove_sources=True),
}

JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}
JUNK_DIRS = {"__macosx"}
JUNK_EXT = (".bak", "~", ".tmp")
SOURCE_EXT = (".psd", ".fla", ".aup", ".aup3", ".flp", ".xcf", ".kra", ".als", ".blend")
# Ahorro mínimo para aceptar una recompresión con pérdida.
MIN_GAIN = 0.15


@dataclass
class Options:
    profile: str = "equilibrado"
    workers: int = 0            # 0 = automático
    zip_output: bool = False


@dataclass
class Report:
    output: str = ""
    engine: str = ""
    before: int = 0
    after: int = 0
    files: int = 0
    by_type: dict = field(default_factory=lambda: defaultdict(lambda: [0, 0, 0]))
    removed: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    cancelled: bool = False

    @property
    def saved_percent(self):
        return 100.0 * (self.before - self.after) / self.before if self.before else 0.0

    def text(self):
        lines = [
            "Cancelado" if self.cancelled else "Terminado",
            f"Engine: {self.engine}",
            f"Archivos: {self.files}",
            f"Antes: {human(self.before)}  Después: {human(self.after)}  "
            f"Ahorro: {self.saved_percent:.1f}%",
        ]
        for kind, (count, before, after) in sorted(self.by_type.items()):
            lines.append(f"  {kind}: {count} archivos, {human(before)} -> {human(after)}")
        for title, items in (("Eliminados", self.removed), ("Avisos", self.warnings),
                             ("Errores (se copió el original)", self.errors)):
            if items:
                lines.append(f"{title} ({len(items)}):")
                lines += [f"  {i}" for i in items[:40]]
                if len(items) > 40:
                    lines.append(f"  ... y {len(items) - 40} más")
        if self.output:
            lines.append(f"Salida: {self.output}")
        return "\n".join(lines)


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def is_junk(rel):
    parts = rel.lower().split("/")
    return (parts[-1] in JUNK_NAMES or parts[-1].endswith(JUNK_EXT)
            or parts[-1].startswith("._") or any(p in JUNK_DIRS for p in parts[:-1]))


def free_path(path):
    """Devuelve una ruta que no exista, añadiendo un número si hace falta."""
    stem, ext = os.path.splitext(path) if path.lower().endswith(".zip") else (path, "")
    candidate, i = path, 2
    while os.path.exists(candidate):
        candidate = f"{stem}_{i}{ext}"
        i += 1
    return candidate


def safe_extract(zip_path, dest):
    """Extrae un zip rechazando rutas que escapen de la carpeta destino."""
    root = os.path.realpath(dest)
    with zipfile.ZipFile(zip_path) as z:
        total = sum(i.file_size for i in z.infolist())
        if total > shutil.disk_usage(dest).free * 0.9:
            raise ValueError("No hay espacio suficiente para extraer el zip")
        for info in z.infolist():
            target = os.path.realpath(os.path.join(root, info.filename))
            if os.path.commonpath([root, target]) != root:
                raise ValueError(f"Zip inseguro, ruta fuera de la carpeta: {info.filename}")
        z.extractall(root)


def list_files(root):
    result = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(folder, d))]
        for name in names:
            full = os.path.join(folder, name)
            if not os.path.islink(full):
                result.append(os.path.relpath(full, root).replace(os.sep, "/"))
    return sorted(result)


class Optimizer:
    def __init__(self, options=None, on_progress=None):
        self.options = options or Options()
        if self.options.profile not in PROFILES:
            raise ValueError(f"Perfil desconocido: {self.options.profile}")
        self.settings = PROFILES[self.options.profile]
        self.on_progress = on_progress or (lambda done, total, name: None)
        self.cancel = threading.Event()

    # -- proceso completo -------------------------------------------------
    def run(self, source, output=None):
        source = os.path.abspath(source)
        is_zip = os.path.isfile(source) and zipfile.is_zipfile(source)
        if not is_zip and not os.path.isdir(source):
            raise ValueError("Elige una carpeta de mod o un archivo .zip")

        base = os.path.splitext(source)[0] if is_zip else source.rstrip("/\\")
        zip_out = is_zip or self.options.zip_output
        if not output:
            output = base + "_optimizado" + (".zip" if zip_out else "")
        output = free_path(os.path.abspath(output))
        if not is_zip:
            src, out = os.path.realpath(source), os.path.realpath(output)
            if out == src or out.startswith(src + os.sep):
                raise ValueError("La salida no puede estar dentro del mod original")

        parent = os.path.dirname(output)
        os.makedirs(parent, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".fnfopt-", dir=parent) as tmp:
            if is_zip:
                root = os.path.join(tmp, "in")
                os.mkdir(root)
                safe_extract(source, root)
            else:
                root = source
            dest = os.path.join(tmp, "out")
            os.mkdir(dest)
            report = self._process(root, dest, tmp)
            if report.cancelled:
                return report
            if zip_out:
                self._zip(dest, output)
            else:
                os.rename(dest, output)
        report.output = output
        return report

    def _process(self, root, dest, tmp):
        files = list_files(root)
        report = Report(files=len(files), engine=engines.detect(files))
        self._check_tools(report)
        workers = self.options.workers
        if workers <= 0:
            limit = 2 if ("ANDROID_ARGUMENT" in os.environ or sys.maxsize < 2**32) else 4
            workers = max(1, min(limit, os.cpu_count() or 1))

        hashes = defaultdict(list)
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            jobs = {pool.submit(self._one, root, dest, tmp, rel): rel for rel in files}
            for job in as_completed(jobs):
                rel = jobs[job]
                done += 1
                if self.cancel.is_set():
                    report.cancelled = True
                    for other in jobs:
                        other.cancel()
                    break
                res = job.result()
                report.before += res["before"]
                report.after += res["after"]
                if res["removed"]:
                    report.removed.append(rel)
                if res["error"]:
                    report.errors.append(f"{rel}: {res['error']}")
                report.warnings += res["warnings"]
                if res["hash"]:
                    hashes[res["hash"]].append(rel)
                ext = os.path.splitext(rel)[1].lower() or "(otros)"
                row = report.by_type[ext]
                row[0] += 1
                row[1] += res["before"]
                row[2] += res["after"]
                self.on_progress(done, len(files), rel)

        for group in hashes.values():
            if len(group) > 1:
                report.warnings.append("Duplicados (no se borran): " + " = ".join(sorted(group)[:4]))
        return report

    def _check_tools(self, report):
        s = self.settings
        if s["ogg_quality"] is not None and not ffmpeg.has_encoder("libvorbis"):
            report.warnings.append("Sin FFmpeg con libvorbis: el audio no se recomprime")
        if s["video_crf"] is not None and not ffmpeg.has_encoder("libx264"):
            report.warnings.append("Sin FFmpeg con libx264: los videos no se recomprimen")

    # -- un archivo -------------------------------------------------------
    def _one(self, root, dest, tmp, rel):
        src = os.path.join(root, rel)
        before = os.path.getsize(src)
        res = dict(before=before, after=before, removed=False, error="", warnings=[], hash="")
        low = rel.lower()
        if self.cancel.is_set():
            return res
        if is_junk(rel) or (self.settings["remove_sources"] and low.endswith(SOURCE_EXT)):
            res.update(after=0, removed=True)
            return res

        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        written = False
        try:
            if low.endswith(".png"):
                written = self._png(src, out, rel, res)
            elif low.endswith((".json", ".xml")):
                written = self._text(src, out, low)
            elif low.endswith(".ogg") and self.settings["ogg_quality"] is not None:
                written = self._media(src, out, tmp, "libvorbis", [
                    "-map", "0:a:0", "-c:a", "libvorbis",
                    "-q:a", str(self.settings["ogg_quality"])], ".ogg")
            elif low.endswith(".mp4") and self.settings["video_crf"] is not None:
                written = self._media(src, out, tmp, "libx264", [
                    "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264",
                    "-crf", str(self.settings["video_crf"]), "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-c:a", "copy", "-movflags", "+faststart"], ".mp4")
            elif low.endswith(".wav") and before > 1024 * 1024:
                res["warnings"].append(f"{rel}: WAV pesado; convertirlo requiere editar el código del mod")
        except Exception as e:  # un archivo dañado no detiene el resto
            res["error"] = str(e) or type(e).__name__
            written = False
        if not written:
            shutil.copy2(src, out)
        res["after"] = os.path.getsize(out)
        if before > 4096 and low.endswith((".png", ".ogg", ".mp4")):
            res["hash"] = _sha1(src)
        return res

    def _png(self, src, out, rel, res):
        with open(src, "rb") as f:
            data = f.read()
        new, (w, h) = optimize_png(data, rel, self.settings["png_error"])
        if max(w, h) > 4096:
            res["warnings"].append(f"{rel}: textura {w}x{h}, puede fallar en teléfonos de gama baja")
        if len(new) >= len(data):
            return False
        with open(out, "wb") as f:
            f.write(new)
        return True

    def _text(self, src, out, low):
        with open(src, "rb") as f:
            data = f.read()
        new = (minify_json if low.endswith(".json") else minify_xml)(data)
        if len(new) >= len(data):
            return False
        with open(out, "wb") as f:
            f.write(new)
        return True

    def _media(self, src, out, tmp, encoder, args, ext):
        if not ffmpeg.has_encoder(encoder):
            return False
        fd, candidate = tempfile.mkstemp(suffix=ext, dir=tmp)
        os.close(fd)
        try:
            ffmpeg.run(["-i", src, *args, candidate])
            size = os.path.getsize(candidate)
            if 0 < size <= os.path.getsize(src) * (1 - MIN_GAIN):
                os.replace(candidate, out)
                return True
            return False
        finally:
            if os.path.exists(candidate):
                os.remove(candidate)

    def _zip(self, folder, output):
        partial = output + ".part"
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for rel in list_files(folder):
                    stored = rel.lower().endswith((".png", ".ogg", ".mp4", ".mp3"))
                    z.write(os.path.join(folder, rel), rel,
                            compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
            os.replace(partial, output)
        finally:
            if os.path.exists(partial):
                os.remove(partial)


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
