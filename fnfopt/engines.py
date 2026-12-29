"""Detección orientativa del engine. La optimización funciona igual con cualquiera."""


def detect(paths):
    """paths: rutas relativas con '/' de todos los archivos del mod."""
    low = [p.lower() for p in paths]

    def any_end(*ends):
        return any(p.endswith(ends) for p in low)

    def any_in(*parts):
        return any(part in "/" + p for p in low for part in parts)

    found = []
    if any_end("_polymod_meta.json"):
        found.append("V-Slice (juego base)")
    if any_end("data/config/modpack.ini") or (any_in("/songs/") and any_in("/charts/") and any_end("meta.json")
                                             and not any_end("_polymod_meta.json")):
        found.append("Codename Engine")
    if any_in("/custom_events/", "/custom_notetypes/") or any_end("pack.json") or (
            any_in("/weeks/") and any_in("/characters/") and any_end(".lua")):
        found.append("Psych Engine o derivado")
    if not found and any_in("/preload/data/", "assets/data/"):
        found.append("Kade / Vanilla antiguo o derivado")
    return ", ".join(found) or "No identificado (se optimiza igual)"
