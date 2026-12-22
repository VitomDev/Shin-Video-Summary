#!/usr/bin/env bash
# Builds "Shin Video Summary.app" and ShinVideoSummary-<version>.dmg on macOS.
# Usage: ./build_mac.sh [python]   (use the python of a clean virtual environment)
set -euo pipefail
cd "$(dirname "$0")"
PY="${1:-python3}"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' shin/__init__.py)
echo "Building Shin Video Summary $VERSION for macOS"

"$PY" -m pip install -q --disable-pip-version-check -r requirements.txt pyinstaller pillow
"$PY" -m unittest discover -s tests -t .
"$PY" tools/gen_notices.py
# Deno solves YouTube's JS challenges for yt-dlp; shipped in bin/ so it works without Node or Deno installed.
DENO=$("$PY" -c "import deno; print(deno.find_deno_bin())")

# macOS app icon from the PNG.
ICONSET=build/icon.iconset
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s assets/icon.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) assets/icon.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o build/icon.icns

"$PY" -m PyInstaller --noconfirm --clean --windowed --name "Shin Video Summary" \
  --icon build/icon.icns --osx-bundle-identifier com.vitomdev.shin \
  --add-data "assets/icon.png:assets" --add-data "THIRD_PARTY_NOTICES.md:." --add-data "LICENSE:." \
  --collect-data faster_whisper --collect-binaries ctranslate2 --collect-all yt_dlp_ejs \
  --add-binary "$DENO:bin" \
  --exclude-module torch --exclude-module tensorflow --exclude-module matplotlib \
  --exclude-module PIL --exclude-module PyInstaller \
  shin.pyw

hdiutil create -volname "Shin Video Summary" -srcfolder "dist/Shin Video Summary.app" -ov -format UDZO \
  "dist/ShinVideoSummary-$VERSION.dmg"
echo "dist/ShinVideoSummary-$VERSION.dmg"
