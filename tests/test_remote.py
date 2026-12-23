"""The standalone client (source/remote/lmath_remote.py) against a real local API server."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import helpers  # noqa: F401
from helpers import SRC

try:
    from flask import Flask
    from werkzeug.serving import make_server
except ImportError:                                           # pragma: no cover
    Flask = None

REMOTE_DIR = os.path.join(SRC, "remote")


@unittest.skipIf(Flask is None, "Flask not installed")
class RemoteClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.mkdtemp(prefix="lmath-remote-test-")
        os.environ.update(LMATH_API_DATA=cls.data, LMATH_SRC=SRC, LMATH_RATE_PER_MIN="1000", LMATH_TIMEOUT="30")
        from lmath_api import api_bp, store
        cls.store = store
        cls.key = store.create_key("client-tests")
        app = Flask(__name__)
        app.register_blueprint(api_bp, url_prefix="/cas/api")
        cls.server = make_server("127.0.0.1", 0, app, threaded=True)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/cas/api"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        sys.path.insert(0, REMOTE_DIR)
        import lmath_remote
        cls.R = lmath_remote

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        shutil.rmtree(cls.data, ignore_errors=True)

    def setUp(self):
        self.cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        os.environ["LMATH_REMOTE_CONFIG"] = self.cfg
        for k in ("LMATH_URL", "LMATH_KEY"):
            os.environ.pop(k, None)

    def remote(self, **kw):
        return self.R.Remote(self.url, kw.get("key", self.key), kw.get("session"))

    def run_main(self, *argv, stdin_tty=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.R.main(list(argv))
        return code, out.getvalue()

    def test_text_output_looks_like_the_desktop_app(self):
        r = self.remote().send(["solve x^2-5x+6=0"])[0]
        self.assertIn("┌", r["text"])
        self.assertIn("x = 2  or  x = 3", r["text"])
        self.assertEqual(r["result"], "x = 2 or x = 3")

    def test_session_keeps_functions_between_connections(self):
        a = self.remote()
        a.send(["f(x) = 3x+1"])
        b = self.remote(session=a.session)
        self.assertIn("= 7", b.send(["f(2)"])[0]["text"])

    def test_expired_session_is_replaced_quietly(self):
        a = self.remote(session="x" * 30)                       # a session id the server has never heard of
        self.assertIn("19/12", a.send(["3/4+5/6"])[0]["text"])
        self.assertNotEqual(a.session, "x" * 30)

    def test_boxes_fit_the_callers_window(self):
        r = self.remote().send(["help"], width=50)[0]
        for line in r["text"].splitlines():
            self.assertLessEqual(len(line), 50, line)

    def test_graph_comes_back_as_a_ready_page(self):
        r = self.remote().send(["plot x^2-4x+3"], graph=True)[0]
        self.assertIn("LmathGraph.mount", r["graph_html"])
        self.assertIsNone(r.get("graph"))

    def test_one_shot_batches_and_result_mode(self):
        code, out = self.run_main("--url", self.url, "--key", self.key, "-c", "calc 1/3", "factor x^2-9", "--result")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip().splitlines(), ["1/3", "(x - 3)(x + 3)"])

    def test_more_than_twenty_commands_are_split_up(self):
        cmds = [f"calc {i}+1" for i in range(25)]
        code, out = self.run_main("--url", self.url, "--key", self.key, "-c", *cmds, "--result")
        self.assertEqual(out.strip().splitlines(), [str(i + 1) for i in range(25)])

    def test_setup_saves_config_and_session_for_next_time(self):
        answers = iter([self.url + "/", self.key])
        self.R.setup({}, ask=lambda prompt: next(answers))
        cfg = self.R.load_config()
        self.assertEqual(cfg["url"], self.url)
        code, out = self.run_main("-c", "r = 5")                # uses the saved address and key
        self.assertEqual(code, 0)
        code, out = self.run_main("-c", "r^2", "--result")      # ...and the saved session remembers r
        self.assertEqual(out.strip(), "25")

    def test_environment_variables_work_without_a_config_file(self):
        os.environ.update(LMATH_URL=self.url, LMATH_KEY=self.key)
        code, out = self.run_main("-c", "calc 2+2", "--result")
        self.assertEqual((code, out.strip()), (0, "4"))

    def test_friendly_errors(self):
        with self.assertRaises(self.R.RemoteError) as e:
            self.remote(key="lm_deadbeef_" + "x" * 30).send(["1+1"])
        self.assertIn("rejected your key", str(e.exception))
        with self.assertRaises(self.R.RemoteError) as e:
            self.R.Remote("http://127.0.0.1:9/cas/api", self.key, timeout=3).send(["1+1"])
        self.assertIn("Couldn't reach", str(e.exception))
        code, out = self.run_main("--url", "http://127.0.0.1:9/cas/api", "--key", self.key, "-c", "1+1")
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", out)

    def test_math_mistakes_print_the_servers_plain_english(self):
        code, out = self.run_main("--url", self.url, "--key", self.key, "-c", "solve 2x+")
        self.assertEqual(code, 0)
        self.assertIn("unfinished", out)

    def test_wrappers_exist_and_are_valid(self):
        sh = os.path.join(REMOTE_DIR, "lmath-remote.sh")
        self.assertEqual(subprocess.run(["bash", "-n", sh]).returncode, 0)
        with open(os.path.join(REMOTE_DIR, "lmath-remote.bat"), "rb") as f:
            self.assertIn(b"\r\n", f.read())
        out = subprocess.run([sys.executable, os.path.join(REMOTE_DIR, "lmath_remote.py"), "--version"], capture_output=True, text=True)
        self.assertTrue(out.stdout.startswith("lmath-remote "))


if __name__ == "__main__":
    unittest.main()
