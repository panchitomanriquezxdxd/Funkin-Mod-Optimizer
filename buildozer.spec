[app]
title = Funkin Mod Optimizer
package.name = fnfoptimizer
package.domain = org.panchito
version = 1.0.0

source.dir = .
source.include_exts = py,png,ttf,txt
source.exclude_dirs = tests,scripts,libs,bin,dist,build,.github,.buildozer,.ffmpeg-build
source.exclude_patterns = pc.py,requirements.txt

requirements = python3,kivy,pillow,pyjnius,android,charset-normalizer==3.4.4
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #14101f

android.permissions = MANAGE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.api = 35
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so
android.add_libs_armeabi_v7a = libs/armeabi-v7a/*.so

p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 0
