"""Localiza y ejecuta FFmpeg (PC y Android)."""
import os
import shutil
import subprocess
import sys
from functools import lru_cache


def _android_binary():
    """En el APK, FFmpeg viaja como libffmpeg.so dentro de nativeLibraryDir."""
    try:
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        lib_dir = activity.getApplicationInfo().nativeLibraryDir
    except Exception:
        return None
    path = os.path.join(lib_dir, "libffmpeg.so")
    return path if os.path.isfile(path) else None


@lru_cache(maxsize=None)
def find_ffmpeg():
    env = os.environ.get("FNFOPT_FFMPEG")
    if env and os.path.isfile(env):
        return env
    if "ANDROID_ARGUMENT" in os.environ:
        return _android_binary()
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


@lru_cache(maxsize=None)
def has_encoder(name):
    exe = find_ffmpeg()
    if not exe:
        return False
    try:
        out = _run([exe, "-hide_banner", "-encoders"], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return name.encode() in out.stdout


def _run(cmd, timeout):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout,
                          creationflags=flags)


def run(args, timeout=1800):
    """Ejecuta FFmpeg con los argumentos dados. Lanza RuntimeError si falla."""
    result = _run([find_ffmpeg(), "-nostdin", "-v", "error", "-y", *args], timeout)
    if result.returncode != 0:
        msg = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(msg[-1] if msg else "FFmpeg falló")
