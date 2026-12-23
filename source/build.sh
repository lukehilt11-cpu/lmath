#!/usr/bin/env bash
# source/build.sh — builds lmath for macOS or Linux (quiet). Normally run through:  python3 build.py
# Result: releases/lmath-<version>-macos.dmg  (or -linux.tar.gz)
set -u
cd "$(dirname "$0")/.."
export PYTHONWARNINGS=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
ERR="$(mktemp)"
fail() { echo; echo "The build did not finish. Details:"; cat "$ERR"; rm -f "$ERR"; exit 1; }

VER="$($PY -c "import sys;sys.path.insert(0,'source');from lmath import __version__ as v;print(v)" 2>/dev/null)" \
  || { echo "Python 3 was not found. Install it from python.org and try again."; exit 1; }
OS="$(uname -s)"
echo "Building lmath $VER for $OS ..."

echo "[1/5] Installing build tools"
VPY=$PY
$VPY -m pip install -q -r requirements/runtime.txt -r requirements/build.txt >/dev/null 2>"$ERR" \
  || $VPY -m pip install -q --break-system-packages -r requirements/runtime.txt -r requirements/build.txt >/dev/null 2>"$ERR" \
  || fail      # (the second try is for Pythons that protect themselves, like Homebrew's)

echo "[2/5] Drawing icons"
$VPY source/make_icons.py >/dev/null 2>"$ERR" || fail

echo "[3/5] Packaging lmath"
rm -rf build dist
$VPY -m PyInstaller --noconfirm --clean --log-level ERROR --distpath dist --workpath build source/lmath.spec >/dev/null 2>"$ERR" || fail
[ -x dist/lmath/lmath ] || fail

echo "[4/5] Packaging lmath Remote"
$VPY -m PyInstaller --noconfirm --clean --log-level ERROR --distpath dist/remote --workpath build/remote source/remote.spec >/dev/null 2>"$ERR" || fail
[ -x dist/remote/lmath-remote ] || fail

echo "[5/5] Making the download"
mkdir -p releases
if [ "$OS" = "Darwin" ]; then
  $VPY source/make_macapp.py dist "$VER" >/dev/null 2>"$ERR" || fail
  DMG="releases/lmath-$VER-macos.dmg"
  rm -f "$DMG"
  STAGE="$(mktemp -d)"
  cp -R dist/lmath.app "dist/lmath remote.app" "$STAGE/"
  if command -v create-dmg >/dev/null 2>&1; then                               # nicer window if create-dmg is installed
    create-dmg --volname "lmath" --volicon icons/lmath.icns --window-size 640 340 --icon-size 104 \
      --icon "lmath.app" 130 165 --icon "lmath remote.app" 290 165 --app-drop-link 500 165 --no-internet-enable "$DMG" "$STAGE" >/dev/null 2>&1 || rm -f "$DMG"
  fi
  if [ ! -f "$DMG" ]; then
    ln -s /Applications "$STAGE/Applications"
    hdiutil create -volname "lmath" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null 2>"$ERR" || fail
  fi
  rm -rf "$STAGE"
else
  (cd dist && tar -czf "../releases/lmath-$VER-linux.tar.gz" lmath remote/lmath-remote) 2>"$ERR" || fail
fi

rm -rf build dist "$ERR"
find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
echo
echo "Done. Your files are in the releases folder:"
ls releases
