#!/usr/bin/env bash
# Compila FFmpeg (libvorbis + libx264) para Android y lo deja en libs/<abi>/libffmpeg.so
set -euo pipefail

NDK="${ANDROID_NDK_LATEST_HOME:-${ANDROID_NDK_HOME:?Define ANDROID_NDK_HOME}}"
API=24
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/.ffmpeg-build"
TOOL="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
JOBS="$(nproc)"
mkdir -p "$WORK/src"

fetch() { [ -d "$WORK/src/$1" ] || git clone --depth 1 --branch "$3" "$2" "$WORK/src/$1"; }
fetch ogg    https://github.com/xiph/ogg.git        v1.3.5
fetch vorbis https://github.com/xiph/vorbis.git     v1.3.7
fetch x264   https://code.videolan.org/videolan/x264.git stable
fetch ffmpeg https://github.com/FFmpeg/FFmpeg.git   n7.1.1

for ABI in arm64-v8a armeabi-v7a; do
  case "$ABI" in
    arm64-v8a)   TRIPLE=aarch64-linux-android;    HOST=aarch64-linux; ARCH=aarch64; CPU=armv8-a; X264_ASM="" ;;
    armeabi-v7a) TRIPLE=armv7a-linux-androideabi; HOST=arm-linux;     ARCH=arm;     CPU=armv7-a; X264_ASM="--disable-asm" ;;
  esac
  CC="$TOOL/${TRIPLE}${API}-clang"
  B="$WORK/$ABI"; PREFIX="$B/prefix"
  rm -rf "$B"; mkdir -p "$PREFIX"

  CMAKE=(-DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
         -DANDROID_ABI="$ABI" -DANDROID_PLATFORM="android-$API"
         -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_INSTALL_LIBDIR=lib
         -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF
         -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_FIND_ROOT_PATH="$PREFIX")
  cmake -S "$WORK/src/ogg" -B "$B/ogg" "${CMAKE[@]}"
  cmake --build "$B/ogg" -j "$JOBS" --target install
  cmake -S "$WORK/src/vorbis" -B "$B/vorbis" "${CMAKE[@]}"
  cmake --build "$B/vorbis" -j "$JOBS" --target install

  cp -r "$WORK/src/x264" "$B/x264"
  (cd "$B/x264"
   CC="$CC" AR="$TOOL/llvm-ar" RANLIB="$TOOL/llvm-ranlib" STRIP="$TOOL/llvm-strip" \
     ./configure --prefix="$PREFIX" --host="$HOST" --enable-static --enable-pic --disable-cli $X264_ASM
   make -j "$JOBS" install)

  mkdir -p "$B/ffmpeg"
  (cd "$B/ffmpeg"
   PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig" "$WORK/src/ffmpeg/configure" \
     --target-os=android --arch="$ARCH" --cpu="$CPU" --enable-cross-compile \
     --cc="$CC" --ar="$TOOL/llvm-ar" --nm="$TOOL/llvm-nm" \
     --ranlib="$TOOL/llvm-ranlib" --strip="$TOOL/llvm-strip" \
     --pkg-config=pkg-config --pkg-config-flags=--static \
     --extra-cflags="-I$PREFIX/include" \
     --extra-ldflags="-L$PREFIX/lib -Wl,-z,max-page-size=16384" --extra-libs=-lm \
     --enable-gpl --enable-libx264 --enable-libvorbis --enable-static --disable-shared \
     --disable-autodetect --enable-zlib --disable-network --disable-doc \
     --disable-avdevice --disable-ffplay --disable-ffprobe \
     || { tail -50 ffbuild/config.log; exit 1; }
   make -j "$JOBS" ffmpeg)

  mkdir -p "$ROOT/libs/$ABI"
  cp "$B/ffmpeg/ffmpeg" "$ROOT/libs/$ABI/libffmpeg.so"
  "$TOOL/llvm-strip" "$ROOT/libs/$ABI/libffmpeg.so"
done
ls -lh "$ROOT"/libs/*/libffmpeg.so
