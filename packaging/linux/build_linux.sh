#!/usr/bin/env bash
# Build RetroX Win Linux packages: portable tar.gz, AppImage and .deb.
# Intended to run on Debian 11 / glibc 2.31 (or newer) with python3, pip and:
#   pyinstaller, pillow, pypinyin (pip)  +  dpkg-deb, curl, xz-utils, squashfs-tools
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
VERSION="$("$PY" -c "import re,sys;print(re.search(r'APP_VERSION\s*=\s*\"([^\"]+)\"', open(sys.argv[1],encoding='utf-8').read()).group(1))" "$ROOT/backend/config.py")"
ARCH="x86_64"
DIST="$ROOT/dist/RetroXWin"
OUT="$ROOT/release"
BUILD="${TMPDIR:-/tmp}/retrox_build"
mkdir -p "$OUT" "$BUILD"

"$PY" -c "import PIL, pypinyin, PyInstaller" 2>/dev/null || {
  echo "Missing build dependencies. Install with: pip install pyinstaller pillow pypinyin" >&2
  exit 1
}

echo "== RetroX Win Linux build: version $VERSION ($ARCH) =="

# 1) PyInstaller onedir
rm -rf "$ROOT/dist/RetroXWin" "$BUILD/work" "$BUILD/spec"
"$PY" -m PyInstaller --noconfirm --clean --onedir --windowed --name RetroXWin \
  --icon "$ROOT/web/icon.png" \
  --exclude-module numpy \
  --add-data "$ROOT/web:web" \
  --distpath "$ROOT/dist" \
  --workpath "$BUILD/work" \
  --specpath "$BUILD" \
  "$ROOT/backend/main.py"
test -x "$DIST/RetroXWin"

# 2) Portable tar.gz
PORT_ROOT="$ROOT/dist/portable"
PORT="$PORT_ROOT/RetroXWin-Portable"
rm -rf "$PORT_ROOT"
mkdir -p "$PORT"
cp -a "$DIST/." "$PORT/"
cp "$ROOT/packaging/linux/retroxwin.desktop" "$PORT/RetroXWin.desktop"
cp "$ROOT/web/icon.png" "$PORT/RetroXWin.png"
tar -C "$PORT_ROOT" -czf "$OUT/RetroXWin-$VERSION-linux-$ARCH.tar.gz" "RetroXWin-Portable"
echo "-- portable: $OUT/RetroXWin-$VERSION-linux-$ARCH.tar.gz"

# 3) AppImage
APPDIR="$ROOT/dist/appimage/RetroXWin.AppDir"
rm -rf "$ROOT/dist/appimage"
mkdir -p "$APPDIR/usr/lib/retroxwin" \
         "$APPDIR/usr/bin" \
         "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$DIST/." "$APPDIR/usr/lib/retroxwin/"
cp "$ROOT/packaging/linux/AppRun" "$APPDIR/AppRun"
chmod 755 "$APPDIR/AppRun"
cp "$ROOT/packaging/linux/retroxwin.desktop" "$APPDIR/retroxwin.desktop"
cp "$ROOT/packaging/linux/retroxwin.desktop" "$APPDIR/usr/share/applications/retroxwin.desktop"
cp "$ROOT/web/icon.png" "$APPDIR/retroxwin.png"
cp "$ROOT/web/icon.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/retroxwin.png"
cat > "$APPDIR/usr/bin/retroxwin" <<'EOF'
#!/bin/sh
exec /usr/lib/retroxwin/RetroXWin "$@"
EOF
chmod 755 "$APPDIR/usr/bin/retroxwin"

APPIMAGETOOL="${APPIMAGETOOL:-$BUILD/appimagetool-x86_64.AppImage}"
if [ ! -x "$APPIMAGETOOL" ]; then
  curl -fsSL -o "$APPIMAGETOOL" "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage"
  chmod +x "$APPIMAGETOOL"
fi
APPIMAGE_OUT="$OUT/RetroXWin-$VERSION-$ARCH.AppImage"
rm -f "$APPIMAGE_OUT"
ARCH=$ARCH "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "$APPIMAGE_OUT" || {
  # Fallback: extract appimagetool manually when FUSE / extract-and-run is unavailable
  rm -rf "$BUILD/appimagetool-extract" && mkdir -p "$BUILD/appimagetool-extract"
  (cd "$BUILD/appimagetool-extract" && "$APPIMAGETOOL" --appimage-extract >/dev/null)
  ARCH=$ARCH "$BUILD/appimagetool-extract/squashfs-root/AppRun" "$APPDIR" "$APPIMAGE_OUT"
}
test -f "$APPIMAGE_OUT"
echo "-- appimage: $APPIMAGE_OUT"

# 4) .deb
DEB_ROOT="$ROOT/dist/deb/retroxwin_${VERSION}_amd64"
rm -rf "$ROOT/dist/deb"
mkdir -p "$DEB_ROOT/DEBIAN" \
         "$DEB_ROOT/opt/retroxwin" \
         "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" \
         "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps"
cp -a "$DIST/." "$DEB_ROOT/opt/retroxwin/"
cat > "$DEB_ROOT/usr/bin/retroxwin" <<'EOF'
#!/bin/sh
exec /opt/retroxwin/RetroXWin "$@"
EOF
chmod 755 "$DEB_ROOT/usr/bin/retroxwin"
cp "$ROOT/packaging/linux/retroxwin.desktop" "$DEB_ROOT/usr/share/applications/retroxwin.desktop"
cp "$ROOT/web/icon.png" "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/retroxwin.png"
SIZE_KB="$(du -sk "$DEB_ROOT/opt/retroxwin" | cut -f1)"
cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: retroxwin
Version: $VERSION
Section: games
Priority: optional
Architecture: amd64
Installed-Size: $SIZE_KB
Depends: libc6 (>= 2.31), libglib2.0-0
Recommends: xdg-utils, retroarch
Maintainer: RetroX Win <noreply@localhost>
Description: RetroX Win - local offline emulator frontend
 Local offline emulator frontend powered by RetroArch / libretro cores.
EOF
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$OUT/RetroXWin-${VERSION}-amd64.deb"
echo "-- deb: $OUT/RetroXWin-${VERSION}-amd64.deb"

# 5) SHA256 manifest
(
  cd "$OUT"
  sha256sum "RetroXWin-$VERSION-linux-$ARCH.tar.gz" "RetroXWin-$VERSION-$ARCH.AppImage" "RetroXWin-${VERSION}-amd64.deb" > SHA256-linux.txt
)
echo "-- checksums: $OUT/SHA256-linux.txt"
cat "$OUT/SHA256-linux.txt"
echo "== done =="
