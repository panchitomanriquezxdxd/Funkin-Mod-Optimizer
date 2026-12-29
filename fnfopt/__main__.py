"""Uso: python -m fnfopt MOD [-o SALIDA] [-p seguro|equilibrado|agresivo] [--zip]"""
import argparse
import sys

from . import PROFILES, Optimizer, Options, __version__


def main(argv=None):
    p = argparse.ArgumentParser(prog="fnfopt", description="Optimizador de mods de FNF")
    p.add_argument("mod", help="carpeta del mod o archivo .zip")
    p.add_argument("-o", "--salida")
    p.add_argument("-p", "--perfil", choices=PROFILES, default="equilibrado")
    p.add_argument("--zip", action="store_true", help="guardar el resultado como .zip")
    p.add_argument("-j", "--hilos", type=int, default=0)
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    def progress(done, total, name):
        print(f"[{done}/{total}] {name}", file=sys.stderr)

    options = Options(profile=a.perfil, workers=a.hilos, zip_output=a.zip)
    try:
        report = Optimizer(options, progress).run(a.mod, a.salida)
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(report.text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
