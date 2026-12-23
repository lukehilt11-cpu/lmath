"""The Windows installer lets you choose lmath, lmath Remote, or both."""
import os
import re
import unittest

import helpers  # noqa: F401
from helpers import SRC

ISS = open(os.path.join(SRC, "installer.iss"), encoding="utf-8").read()


class InstallerTests(unittest.TestCase):
    def test_components_and_types(self):
        self.assertIn("[Components]", ISS)
        self.assertRegex(ISS, r'Name: "app";.*Types: full app custom')
        self.assertRegex(ISS, r'Name: "remote";.*Types: full remote custom')
        for t in ("full", "app", "remote", "custom"):
            self.assertRegex(ISS, rf'\[Types\][\s\S]*Name: "{t}"')

    def test_each_file_and_shortcut_belongs_to_a_component(self):
        files = re.search(r"\[Files\]([\s\S]*?)\n\[", ISS).group(1)
        for line in [l for l in files.splitlines() if l.startswith("Source:")]:
            self.assertIn("Components:", line, line)
        self.assertIn(r"..\dist\remote\lmath-remote.exe", files)
        icons = re.search(r"\[Icons\]([\s\S]*?)\n\[", ISS).group(1)
        for line in [l for l in icons.splitlines() if l.startswith("Name:")]:
            self.assertIn("Components:", line, line)

    def test_run_after_install_check_function_exists(self):
        self.assertIn("Check: OnlyRemote", ISS)
        self.assertRegex(ISS, r"function OnlyRemote: Boolean;")

    def test_build_scripts_package_both_programs(self):
        bat = open(os.path.join(SRC, "build.bat"), encoding="utf-8").read()
        sh = open(os.path.join(SRC, "build.sh"), encoding="utf-8").read()
        for text in (bat, sh):
            self.assertIn("remote.spec", text)
        self.assertIn("lmath-remote.exe", bat)
        self.assertIn("lmath remote.app", sh)
        self.assertTrue(os.path.exists(os.path.join(SRC, "remote.spec")))


if __name__ == "__main__":
    unittest.main()
