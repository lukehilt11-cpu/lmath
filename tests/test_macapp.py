"""The Mac app bundle that goes into the .dmg (built here on any OS; only the packaging step needs a Mac)."""
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest

import helpers  # noqa: F401
from helpers import SRC

sys.path.insert(0, SRC)
import make_macapp  # noqa: E402


class MacAppTests(unittest.TestCase):
    def setUp(self):
        self.dist = tempfile.mkdtemp(prefix="lmath-dist-")
        os.makedirs(os.path.join(self.dist, "lmath", "_internal"))
        with open(os.path.join(self.dist, "lmath", "lmath"), "w") as f:
            f.write("#!/bin/sh\necho hi\n")
        os.chmod(os.path.join(self.dist, "lmath", "lmath"), 0o755)
        self.icon = os.path.join(self.dist, "x.icns")
        open(self.icon, "wb").write(b"icns")
        self.app = make_macapp.build(self.dist, "4.0.1", self.icon)

    def test_layout_and_plist(self):
        for rel in ("Contents/MacOS/lmath-launcher", "Contents/Resources/lmath/lmath", "Contents/Resources/lmath.icns", "Contents/Info.plist"):
            self.assertTrue(os.path.exists(os.path.join(self.app, rel)), rel)
        with open(os.path.join(self.app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        self.assertEqual(info["CFBundleExecutable"], "lmath-launcher")
        self.assertEqual(info["CFBundleShortVersionString"], "4.0.1")
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        self.assertIn("NSAppleEventsUsageDescription", info)

    def test_a_beta_version_keeps_its_label_but_the_bundle_version_stays_numeric(self):
        """macOS wants CFBundleVersion to be digits and dots; the label ("-beta.1") belongs only in the display version."""
        app = make_macapp.build(self.dist, "1.4.0-beta.1", self.icon)
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        self.assertEqual(info["CFBundleShortVersionString"], "1.4.0-beta.1")
        self.assertEqual(info["CFBundleVersion"], "1.4.0")

    def test_launcher_is_executable_valid_shell(self):
        launcher = os.path.join(self.app, "Contents", "MacOS", "lmath-launcher")
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertEqual(subprocess.run(["bash", "-n", launcher]).returncode, 0)
        text = open(launcher).read()
        self.assertIn("Contents/Resources/lmath/lmath", text)
        self.assertIn('quoted form of', text)                      # survives spaces in the path

    def test_second_app_for_the_remote_client(self):
        os.makedirs(os.path.join(self.dist, "remote"))
        with open(os.path.join(self.dist, "remote", "lmath-remote"), "w") as f:
            f.write("#!/bin/sh\necho remote\n")
        app = make_macapp.build_remote(self.dist, "4.0.1", self.icon)
        self.assertTrue(app.endswith("lmath remote.app"))
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        self.assertEqual(info["CFBundleIdentifier"], "com.lmath.remote")
        self.assertTrue(os.access(os.path.join(app, "Contents", "Resources", "lmath-remote"), os.X_OK))
        launcher = os.path.join(app, "Contents", "MacOS", "lmath-launcher")
        self.assertIn("Contents/Resources/lmath-remote", open(launcher).read())
        self.assertEqual(subprocess.run(["bash", "-n", launcher]).returncode, 0)

    def test_program_binary_keeps_its_executable_bit(self):
        self.assertTrue(os.access(os.path.join(self.app, "Contents", "Resources", "lmath", "lmath"), os.X_OK))

    def test_data_folder_moves_out_of_the_app_bundle_on_mac(self):
        from lmath import paths
        home = tempfile.mkdtemp()
        saved = (sys.executable, sys.platform, getattr(sys, "frozen", None), os.environ.pop("LMATH_DATA", None))
        real_expand = os.path.expanduser
        try:
            sys.executable = os.path.join(self.app, "Contents", "Resources", "lmath", "lmath")
            sys.platform = "darwin"
            sys.frozen = True
            os.path.expanduser = lambda p: p.replace("~", home)
            got = paths.data_dir()
        finally:
            sys.executable, sys.platform = saved[0], saved[1]
            if saved[2] is None:
                del sys.frozen
            os.path.expanduser = real_expand
        self.assertEqual(got, os.path.join(home, "Library", "Application Support", "lmath", "data"))
        self.assertNotIn(".app", got)


if __name__ == "__main__":
    unittest.main()
