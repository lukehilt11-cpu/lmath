"""The HTTP API (needs Flask; skipped when it isn't installed): keys, sessions, structured vs text output, limits."""
import os
import shutil
import sys
import tempfile
import unittest

import helpers  # noqa: F401
from helpers import SRC

try:
    from flask import Flask
except ImportError:                                           # pragma: no cover
    Flask = None


@unittest.skipIf(Flask is None, "Flask not installed")
class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.mkdtemp(prefix="lmath-api-test-")
        os.environ.update(LMATH_API_DATA=cls.data, LMATH_SRC=SRC, LMATH_RATE_PER_MIN="1000", LMATH_TIMEOUT="20")
        from lmath_api import store
        from lmath_api import api_bp
        cls.store = store
        cls.key = store.create_key("tests")
        cls.key2 = store.create_key("other")
        app = Flask(__name__)
        app.register_blueprint(api_bp, url_prefix="/cas/api")
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.data, ignore_errors=True)

    def call(self, body, key=None, path="/cas/api/run", method="post", **kw):
        headers = {"Authorization": f"Bearer {key or self.key}"} if key != "none" else {}
        return getattr(self.client, method)(path, json=body, headers=headers, **kw)

    # ── auth ──
    def test_health_is_public(self):
        self.assertEqual(self.client.get("/cas/api/health").json["ok"], True)

    def test_key_required_and_stored_hashed(self):
        self.assertEqual(self.call({"command": "1+1"}, key="none").status_code, 401)
        self.assertEqual(self.call({"command": "1+1"}, key="lm_deadbeef_" + "x" * 30).status_code, 401)
        with open(os.path.join(self.data, "keys.json")) as fh:
            text = fh.read()
        self.assertNotIn(self.key.split("_", 2)[2], text)               # only the hash is on disk

    def test_revoked_key_stops_working(self):
        k = self.store.create_key("temp")
        self.assertEqual(self.call({"command": "1+1", "stateless": True}, key=k).status_code, 200)
        self.store.revoke_key(k.split("_")[1])
        self.assertEqual(self.call({"command": "1+1"}, key=k).status_code, 401)

    # ── structured by default, text on request ──
    def test_structured_by_default(self):
        r = self.call({"command": "solve x^2-5x+6=0", "stateless": True}).json
        self.assertTrue(r["ok"])
        self.assertEqual(r["command"], "solve")
        self.assertEqual([s["exact"] for s in r["data"]["solutions"]], ["2", "3"])
        self.assertEqual(r["data"]["solutions"][1]["decimal"], 3.0)
        self.assertIn("latex", r["data"]["solutions"][0])
        self.assertEqual(r["blocks"][0]["kind"], "steps")
        self.assertGreaterEqual(len(r["blocks"][0]["steps"]), 3)
        self.assertNotIn("text", r)

    def test_text_output_is_the_normal_printout(self):
        r = self.call({"command": "solve x^2-5x+6=0", "output": "text", "stateless": True}).json
        self.assertIn("x = 2  or  x = 3", r["text"])
        self.assertIn("┌", r["text"])
        self.assertNotIn("data", r)

    def test_both_and_query_parameter(self):
        r = self.call({"command": "3/4+5/6", "stateless": True}, query_string={"output": "both"}).json
        self.assertEqual(r["data"]["value"]["exact"], "19/12")
        self.assertIn("19/12", r["text"])

    def test_errors_are_structured_not_http_errors(self):
        resp = self.call({"command": "solve", "stateless": True})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json["ok"])
        self.assertIn("message", resp.json["error"])

    def test_graph_only_when_asked(self):
        self.assertIsNone(self.call({"command": "plot x^2", "stateless": True}).json["graph"])
        g = self.call({"command": "plot x^2", "stateless": True, "graph": True}).json["graph"]
        self.assertEqual(g["series"][0]["type"], "fn")

    # ── sessions ──
    def test_session_keeps_variables_and_functions(self):
        first = self.call({"command": "f(x) = 3x+1"}).json
        sid = first["session"]
        self.assertTrue(sid)
        r = self.call({"command": "f(2)+r", "session": sid}).json
        self.assertEqual(r["data"]["value"]["exact"], "r + 7")        # r isn't defined yet, so it stays a symbol
        self.call({"command": "r = 5", "session": sid})
        r = self.call({"command": "f(2)+r", "session": sid}).json
        self.assertEqual(r["data"]["value"]["exact"], "12")
        info = self.client.get(f"/cas/api/session/{sid}", headers={"Authorization": f"Bearer {self.key}"}).json
        self.assertEqual(info["variables"], {"r": "5"})
        self.assertEqual(info["functions"], ["f(x) = 3x+1"])

    def test_sessions_belong_to_their_key(self):
        sid = self.call({"command": "a = 1"}).json["session"]
        self.assertEqual(self.call({"command": "a", "session": sid}, key=self.key2).status_code, 404)

    def test_delete_session_and_unknown_ids(self):
        sid = self.client.post("/cas/api/session", headers={"Authorization": f"Bearer {self.key}"}).json["session"]
        h = {"Authorization": f"Bearer {self.key}"}
        self.assertEqual(self.client.delete(f"/cas/api/session/{sid}", headers=h).status_code, 200)
        self.assertEqual(self.call({"command": "1", "session": sid}).status_code, 404)
        self.assertEqual(self.call({"command": "1", "session": "../../etc/passwd"}).status_code, 404)

    def test_stateless_leaves_nothing_behind(self):
        before = set(os.listdir(os.path.join(self.data, "sessions")))
        r = self.call({"command": "q = 9", "stateless": True}).json
        self.assertIsNone(r["session"])
        self.assertEqual(set(os.listdir(os.path.join(self.data, "sessions"))), before)

    def test_expired_sessions_are_removed(self):
        import json, time
        sid = self.call({"command": "z0 = 1"}).json["session"]
        meta = os.path.join(self.data, "sessions", sid, "meta.json")
        with open(meta) as fh:
            m = json.load(fh)
        m["last"] = int(time.time()) - 10 ** 7
        with open(meta, "w") as fh:
            json.dump(m, fh)
        self.assertEqual(self.call({"command": "1", "session": sid}).status_code, 404)
        self.assertFalse(os.path.exists(os.path.join(self.data, "sessions", sid)))

    # ── batches and validation ──
    def test_batch_runs_in_order_in_one_session(self):
        r = self.call({"commands": ["k = 4", "k^2", "solve x^2=k"]}).json
        self.assertEqual([x["ok"] for x in r["results"]], [True, True, True])
        self.assertEqual(r["results"][1]["data"]["value"]["exact"], "16")
        self.assertEqual([s["exact"] for s in r["results"][2]["data"]["solutions"]], ["-2", "2"])

    def test_bad_requests(self):
        self.assertEqual(self.call({"nothing": 1}).status_code, 400)
        self.assertEqual(self.call({"commands": []}).status_code, 400)
        self.assertEqual(self.call({"commands": ["1"] * 21}).status_code, 400)
        self.assertEqual(self.call({"command": "x" * 3000}).status_code, 400)
        self.assertEqual(self.call({"command": "1", "output": "xml"}).status_code, 400)
        h = {"Authorization": f"Bearer {self.key}"}
        self.assertEqual(self.client.post("/cas/api/run", data="not json", headers=h, content_type="application/json").status_code, 400)

    def test_commands_catalog(self):
        r = self.client.get("/cas/api/commands", headers={"Authorization": f"Bearer {self.key}"}).json
        names = [c["name"] for g in r["groups"] for c in g["commands"]]
        self.assertIn("solve", names)

    # ── protection ──
    def test_runaway_calculation_is_stopped(self):
        os.environ["LMATH_TIMEOUT"] = "2"
        os.environ["LMATH_WORKER_SLEEP"] = "5"
        try:
            resp = self.call({"command": "1+1", "stateless": True})
        finally:
            os.environ["LMATH_TIMEOUT"] = "20"
            del os.environ["LMATH_WORKER_SLEEP"]
        self.assertEqual(resp.status_code, 504)
        self.assertEqual(resp.json["error"]["code"], "timeout")

    def test_rate_limit(self):
        os.environ["LMATH_RATE_PER_MIN"] = "3"
        key = self.store.create_key("limited")
        try:
            codes = [self.client.get("/cas/api/session/" + "a" * 24, headers={"Authorization": f"Bearer {key}"}).status_code for _ in range(5)]
        finally:
            os.environ["LMATH_RATE_PER_MIN"] = "1000"
        self.assertEqual(codes[:3], [404, 404, 404])
        self.assertEqual(codes[3:], [429, 429])

    def test_busy_when_all_slots_taken(self):
        os.environ["LMATH_MAX_CONCURRENCY"] = "1"
        held = self.store.Slot()
        self.assertTrue(held.acquire())
        try:
            resp = self.call({"command": "1+1", "stateless": True})
        finally:
            held.release()
            del os.environ["LMATH_MAX_CONCURRENCY"]
        self.assertEqual(resp.status_code, 503)

    def test_desktop_only_commands_are_blocked(self):
        r = self.call({"commands": ["export ../../escape.csv", "history", "ask hello", "quiz linear", "clear"], "stateless": True}).json
        self.assertTrue(all(not x["ok"] for x in r["results"]))
        self.assertTrue(all("isn't available through the API" in x["error"]["message"] for x in r["results"]))

    def test_no_tracebacks_leak(self):
        r = self.call({"commands": ["solve x^2+y^2", "plot", "inv [[1,2],[2,4]]", "))(("], "stateless": True, "output": "both"}).json
        self.assertNotIn("Traceback", str(r))


if __name__ == "__main__":
    unittest.main()
