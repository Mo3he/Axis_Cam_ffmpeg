ARG ARCH=aarch64
ARG VERSION=12.10.0
ARG UBUNTU_VERSION=24.04
ARG REPO=axisecp
ARG SDK=acap-native-sdk

FROM $REPO/$SDK:$VERSION-$ARCH-ubuntu$UBUNTU_VERSION

# ---------------------------------------------------------------------------
# Self-built, camera-focused ffmpeg (GPL-3.0) so the GPL corresponding source is
# fully described by the pins below. go2rtc drives ffmpeg over its RTSP server,
# so the RTSP muxer and libopus (#audio=opus / WebRTC audio) are mandatory.
#
# --enable-openssl links the device's OpenSSL 3 dynamically (AXIS OS ships
# libssl.so.3, CA store at /usr/lib/ssl-3); Apache-2.0 is GPL-compatible
# thanks to --enable-version3.
# --enable-indev=lavfi keeps `-f lavfi -i anullsrc` working; other devices stay off.
# --disable-libdrm is REQUIRED: libdrm is in the SDK sysroot but not on the device;
# lavfi pulls it in and the binary dies with "libdrm.so.2: cannot open shared object".
# --disable-bzlib is REQUIRED for the same reason: AXIS OS 12.11.187 has no
# libbz2.so.1, and without it ffmpeg exits with status 127 before it starts.
#
# Pins (override with --build-arg; keep in sync with THIRD_PARTY_NOTICES.md):
ARG FFMPEG_VERSION=9.1
# Official sha256 of ffmpeg-${FFMPEG_VERSION}.tar.xz; the build fails if unset or mismatched.
ARG FFMPEG_SHA256=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
# Pin x264 to an exact commit for reproducible corresponding source.
# renovate: datasource=git-refs depName=x264 packageName=https://code.videolan.org/videolan/x264.git branch=master
ARG X264_COMMIT=0480cb05fa188d37ae87e8f4fd8f1aea3711f7ee
# libopus (BSD): required by go2rtc for #audio=opus (WebRTC audio).
# renovate: datasource=github-tags depName=xiph/opus extractVersion=^v(?<version>.+)$
ARG OPUS_VERSION=1.6.1
ARG OPUS_SHA256=6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1
ARG FFARCH=aarch64

RUN apt-get update && apt-get install -y --no-install-recommends \
        git curl ca-certificates xz-utils nasm yasm pkg-config make build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# --- x264 (GPL): static, PIC, no CLI --------------------------------------
RUN . /opt/axis/acapsdk/environment-setup* && \
    test -n "$X264_COMMIT" || { echo 'ERROR: set --build-arg X264_COMMIT=<pinned commit>'; exit 1; }; \
    git clone https://code.videolan.org/videolan/x264.git && \
    cd x264 && git checkout "$X264_COMMIT" && \
    HOST="$(echo "$CROSS_COMPILE" | sed 's/-$//')" && \
    export AS="$CC" && \
    ./configure \
        --host="$HOST" \
        --cross-prefix="$CROSS_COMPILE" \
        --sysroot="$SDKTARGETSYSROOT" \
        --prefix=/build/prefix \
        --enable-static --enable-pic \
        --disable-cli --disable-opencl && \
    make -j"$(nproc)" && make install

# --- libopus (BSD): static, PIC -------------------------------------------
RUN . /opt/axis/acapsdk/environment-setup* && \
    test -n "$OPUS_SHA256" || { echo 'ERROR: set --build-arg OPUS_SHA256=<official sha256>'; exit 1; }; \
    curl -fsSLO "https://downloads.xiph.org/releases/opus/opus-$OPUS_VERSION.tar.gz" && \
    echo "$OPUS_SHA256  opus-$OPUS_VERSION.tar.gz" | sha256sum -c - && \
    tar xf "opus-$OPUS_VERSION.tar.gz" && \
    cd "opus-$OPUS_VERSION" && \
    HOST="$(echo "$CROSS_COMPILE" | sed 's/-$//')" && \
    ./configure \
        --host="$HOST" \
        --prefix=/build/prefix \
        --enable-static --disable-shared --with-pic \
        --disable-doc --disable-extra-programs && \
    make -j"$(nproc)" && make install

# The SDK sysroot ships a stripped-down FFmpeg 8.0 (no RTSP muxer, no libopus);
# if left, our ffmpeg links to it and go2rtc fails with "Requested output format
# 'rtsp' is not known". Remove it so our static libav* are used.
RUN . /opt/axis/acapsdk/environment-setup* && \
    for l in avutil avcodec avformat avfilter avdevice swscale swresample postproc; do \
        rm -f "$SDKTARGETSYSROOT/usr/lib/lib$l".so*; \
        rm -f "$SDKTARGETSYSROOT/usr/lib/pkgconfig/lib$l.pc"; \
    done

# --- ffmpeg (GPL-3.0): static, camera-focused -----------------------------
RUN . /opt/axis/acapsdk/environment-setup* && \
    test -n "$FFMPEG_SHA256" || { echo 'ERROR: set --build-arg FFMPEG_SHA256=<official sha256>'; exit 1; }; \
    curl -fsSLO "https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz" && \
    echo "$FFMPEG_SHA256  ffmpeg-$FFMPEG_VERSION.tar.xz" | sha256sum -c - && \
    tar xf "ffmpeg-$FFMPEG_VERSION.tar.xz" && \
    cd "ffmpeg-$FFMPEG_VERSION" && \
    PKG_CONFIG_PATH="/build/prefix/lib/pkgconfig:$PKG_CONFIG_PATH" \
    ./configure \
        --prefix=/build/out \
        --enable-cross-compile \
        --target-os=linux \
        --arch="$FFARCH" \
        --cross-prefix="$CROSS_COMPILE" \
        --sysroot="$SDKTARGETSYSROOT" \
        --cc="$CC" --cxx="$CXX" --ar="$AR" --nm="$NM" \
        --ranlib="$RANLIB" --strip="$STRIP" --as="$CC" \
        --host-cc=gcc \
        --pkg-config=pkg-config --pkg-config-flags=--static \
        --extra-cflags='-I/build/prefix/include -I/build/prefix/include/opus -O2' \
        --extra-ldflags=-L/build/prefix/lib \
        --enable-gpl --enable-version3 \
        --enable-libx264 \
        --enable-libopus \
        --enable-network \
        --enable-openssl \
        --disable-libdrm \
        --disable-bzlib \
        --enable-static --disable-shared \
        --enable-small \
        --disable-debug --disable-doc \
        --disable-ffplay \
        --disable-devices --enable-indev=lavfi \
        --enable-ffprobe && \
    make -j"$(nproc)" && make install && \
    make tools/qt-faststart

COPY ./app /opt/app/
RUN . /opt/axis/acapsdk/environment-setup* && \
    mkdir -p /opt/app/lib && \
    cp /build/out/bin/ffmpeg  /opt/app/lib/ffmpeg && \
    cp /build/out/bin/ffprobe /opt/app/lib/ffprobe && \
    cp /build/ffmpeg-$FFMPEG_VERSION/tools/qt-faststart /opt/app/lib/qt-faststart && \
    $STRIP /opt/app/lib/ffmpeg /opt/app/lib/ffprobe /opt/app/lib/qt-faststart || true
WORKDIR /opt/app
# The camera shows only the package's LICENSE. Say what the package contains
# and where its source is, then the GPL (app/LICENSE) and libopus's license.
RUN { printf '%s\n' \
        "This package contains FFmpeg $FFMPEG_VERSION (lib/ffmpeg, lib/ffprobe, lib/qt-faststart)," \
        "built from source with x264 (commit $X264_COMMIT) and libopus $OPUS_VERSION" \
        'linked statically. Together they are licensed under the GNU GPL 3.0, below;' \
        "libopus's own license (BSD) follows it." \
        '' \
        'Source:' \
        "  https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz" \
        "  https://code.videolan.org/videolan/x264/-/tree/$X264_COMMIT" \
        "  https://downloads.xiph.org/releases/opus/opus-$OPUS_VERSION.tar.gz" \
        '  and the build steps: https://github.com/Mo3he/Axis_Cam_ffmpeg' \
        '' \
        "The package's own files (the start script) are by Weston Blieden, under the" \
        'BSD 3-Clause license: https://github.com/Mo3he/Axis_Cam_ffmpeg/blob/main/LICENSE' \
        '' \
        '==== GNU General Public License 3.0 ====' \
        ''; \
      cat LICENSE; \
      printf '\n\n==== libopus %s ====\n\n' "$OPUS_VERSION"; \
      cat "/build/opus-$OPUS_VERSION/COPYING"; } > LICENSE.full && \
    mv LICENSE.full LICENSE
RUN . /opt/axis/acapsdk/environment-setup* && acap-build ./
