# Funkin Mod Optimizer

Reduce el peso de mods de **Friday Night Funkin'** (Psych, V-Slice, Codename, Kade y derivados).
Para **Android (APK)** y **Windows (EXE)**. El mod original **nunca se modifica**: se crea una copia.

## Descargar

Pestaña **Actions** → última compilación correcta → **Artifacts**:

| Archivo | Para |
|---|---|
| `android-apk` | Android 7 o superior (ARM de 32 y 64 bits) |
| `windows-x86` | Cualquier Windows (32 bits, 64 bits y ARM) |
| `windows-x64` | Windows de 64 bits (mejor con texturas muy grandes) |

Para publicar una *Release*, sube una etiqueta: `git tag v1.0.0 && git push origin v1.0.0`.

## Modos

| | Seguro | Equilibrado | Agresivo |
|---|---|---|---|
| PNG | sin pérdida | 256 colores si casi no se nota | 256 colores, más tolerante |
| OGG | no se toca | calidad 4 | calidad 2 |
| MP4 | no se toca | CRF 28 | CRF 32 |
| JSON / XML | minificado | minificado | minificado |
| Basura (`Thumbs.db`, `.DS_Store`, `.bak`...) | se quita | se quita | se quita |
| Fuentes (PSD, FLA, FLP...) | se conservan | se conservan | se quitan |

Audio y video solo se reemplazan si bajan al menos un 15 %.
Las texturas de notas, splashes y shaders nunca reducen colores. No se cambian resoluciones,
nombres ni formatos, así las referencias del mod siguen funcionando.

**Importante:** esto reduce el tamaño en disco y de descarga. No reduce la RAM que usan las
texturas dentro del juego, porque eso depende de su resolución.

## Uso

En Android, concede el permiso de "Todos los archivos". Android no permite entrar a
`Android/data` de otras apps: copia el mod a una carpeta normal o usa un `.zip`.

Desde Python:

```bash
pip install -r requirements.txt
python pc.py                                   # interfaz
python -m fnfopt MiMod -p equilibrado --zip    # terminal
```

## Desarrollo

```bash
pip install pytest && python -m pytest
python scripts/make_assets.py                  # regenera icono y banner
scripts/build_ffmpeg_android.sh && buildozer android debug
```

## Créditos

FFmpeg, x264 (el APK y el EXE incluyen FFmpeg con licencia GPL), libvorbis, Pillow, Kivy,
oxipng y la fuente [Bungee](assets/Bungee-OFL.txt) (OFL). Proyecto de fans, sin relación con
los creadores de Friday Night Funkin'.
