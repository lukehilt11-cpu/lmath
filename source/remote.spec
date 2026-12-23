# PyInstaller spec for lmath Remote (the small client). Don't run this directly — use  python build.py
# Standard library only, so this is a small single-file program.
import os

SRC = os.path.abspath(SPECPATH)                       # .../source
ROOT = os.path.dirname(SRC)

excludes = ["tkinter", "sympy", "mpmath", "numpy", "scipy", "matplotlib", "PIL", "pytest", "IPython", "pandas", "setuptools", "pip"]
icon = None
path = os.path.join(ROOT, "icons", "lmath.ico" if os.name == "nt" else "lmath.icns")
if os.path.exists(path):
    icon = path

a = Analysis([os.path.join(SRC, "remote", "lmath_remote.py")], pathex=[os.path.join(SRC, "remote")], excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="lmath-remote", console=True, icon=icon, upx=False)
