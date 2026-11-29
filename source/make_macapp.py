#!/usr/bin/env python3
"""
make_macapp.py — wraps the PyInstaller output (dist/lmath) into dist/lmath.app for the Mac disk image.

    python source/make_macapp.py dist 4.0.1

lmath is a text program, so the app is a small launcher that opens Terminal and runs it.
Everything the program needs sits inside the app (Contents/Resources/lmath); the student's saved
functions live in ~/Library/Application Support/lmath, so updating or deleting the app never loses them.
build.sh then puts the app in a .dmg.
"""
import os
import plistlib
import shutil
import stat
import sys

LAUNCHER = """#!/bin/bash
# Opens lmath in a Terminal window (lmath is a text program).
APP="$(cd "$(dirname "$0")/../.." && pwd)"
BIN="$APP/Contents/Resources/lmath/lmath"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null
/usr/bin/osascript - "$BIN" <<'OSA'
on run argv
  set binPath to quoted form of (item 1 of argv)
  tell application "Terminal"
    activate
    do script "clear; " & binPath & "; exit"
  end tell
end run
OSA
"""


def build(dist: str, version: str, icon: str = None) -> str:
    app = os.path.join(dist, "lmath.app")
    shutil.rmtree(app, ignore_errors=True)
    macos = os.path.join(app, "Contents", "MacOS")
    res = os.path.join(app, "Contents", "Resources")
    os.makedirs(macos)
    os.makedirs(res)
    shutil.copytree(os.path.join(dist, "lmath"), os.path.join(res, "lmath"), symlinks=True)

    launcher = os.path.join(macos, "lmath-launcher")
    with open(launcher, "w", encoding="utf-8", newline="\n") as f:
        f.write(LAUNCHER)
    os.chmod(launcher, os.stat(launcher).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    if icon and os.path.exists(icon):
        shutil.copy(icon, os.path.join(res, "lmath.icns"))
    info = {
        "CFBundleName": "lmath", "CFBundleDisplayName": "lmath", "CFBundleIdentifier": "com.lmath.app",
        "CFBundleVersion": version, "CFBundleShortVersionString": version, "CFBundleExecutable": "lmath-launcher",
        "CFBundleIconFile": "lmath", "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
        "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True,
        "NSAppleEventsUsageDescription": "lmath opens a Terminal window to run.",
    }
    with open(os.path.join(app, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    return app


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(build(argv[0], argv[1], os.path.join(root, "icons", "lmath.icns")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
