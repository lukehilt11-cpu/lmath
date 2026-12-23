#!/usr/bin/env python3
"""
make_macapp.py — wraps the PyInstaller output (dist/lmath) into dist/lmath.app for the Mac disk image.

    python source/make_macapp.py dist 4.0.1

lmath is a text program, so the app is a small launcher that opens Terminal and runs it.
Everything the program needs sits inside the app (Contents/Resources/lmath); the student's saved
functions live in ~/Library/Application Support/lmath, so updating or deleting the app never loses them.
build.sh then puts the app in a .dmg.
"""
import re
import os
import plistlib
import shutil
import stat
import sys

LAUNCHER = """#!/bin/bash
# Opens __NAME__ in a Terminal window (it is a text program).
APP="$(cd "$(dirname "$0")/../.." && pwd)"
BIN="$APP/Contents/Resources/__BIN__"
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


def _bundle(dist, app_name, bundle_id, version, icon, copy_into, bin_rel):
    app = os.path.join(dist, app_name + ".app")
    shutil.rmtree(app, ignore_errors=True)
    macos = os.path.join(app, "Contents", "MacOS")
    res = os.path.join(app, "Contents", "Resources")
    os.makedirs(macos)
    os.makedirs(res)
    copy_into(res)
    launcher = os.path.join(macos, "lmath-launcher")
    with open(launcher, "w", encoding="utf-8", newline="\n") as f:
        f.write(LAUNCHER.replace("__NAME__", app_name).replace("__BIN__", bin_rel))
    os.chmod(launcher, os.stat(launcher).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if icon and os.path.exists(icon):
        shutil.copy(icon, os.path.join(res, "lmath.icns"))
    info = {
        "CFBundleName": app_name, "CFBundleDisplayName": app_name, "CFBundleIdentifier": bundle_id,
        "CFBundleVersion": (re.match(r"\d+(?:\.\d+){0,2}", version) or re.match(r".*", "1.0")).group(0), "CFBundleShortVersionString": version, "CFBundleExecutable": "lmath-launcher",
        "CFBundleIconFile": "lmath", "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
        "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True,
        "NSAppleEventsUsageDescription": "%s opens a Terminal window to run." % app_name,
    }
    with open(os.path.join(app, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    return app


def build(dist: str, version: str, icon: str = None) -> str:
    """dist/lmath (the PyInstaller folder) → dist/lmath.app"""
    return _bundle(dist, "lmath", "com.lmath.app", version, icon,
                   lambda res: shutil.copytree(os.path.join(dist, "lmath"), os.path.join(res, "lmath"), symlinks=True),
                   "lmath/lmath")


def build_remote(dist: str, version: str, icon: str = None) -> str:
    """dist/remote/lmath-remote (a single file) → dist/lmath remote.app"""
    def put(res):
        target = os.path.join(res, "lmath-remote")
        shutil.copy2(os.path.join(dist, "remote", "lmath-remote"), target)
        os.chmod(target, os.stat(target).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return _bundle(dist, "lmath remote", "com.lmath.remote", version, icon, put, "lmath-remote")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icon = os.path.join(root, "icons", "lmath.icns")
    print(build(argv[0], argv[1], icon))
    if os.path.exists(os.path.join(argv[0], "remote", "lmath-remote")):
        print(build_remote(argv[0], argv[1], icon))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
