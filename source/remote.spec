# PyInstaller spec for the standalone lmath remote client.
# Run through python build.py, not directly.
import os

SRC = os.path.abspath(SPECPATH)

a = Analysis([os.path.join(SRC, "remote", "lmath_remote.py")],
             pathex=[SRC],
             binaries=[],
             datas=[],
             hiddenimports=[],
             hookspath=[],
             hooksconfig={},
             runtime_hooks=[],
             excludes=[],
             noarchive=False)
pyz = PYZ(a.pure)

exe = EXE(pyz, a.scripts, a.binaries, a.datas,
          [], name="lmath-remote", debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=True)
