"""blueprint.py — the Flask routes. Register with:  app.register_blueprint(api_bp, url_prefix="/cas/api")"""
import json
import os
import subprocess
import sys
import tempfile
import shutil

from flask import Blueprint, jsonify, request

from . import store

api_bp = Blueprint("lmath_api", __name__)

MAX_COMMANDS = 20
MAX_LINE = 2000
_catalog_cache = None


def _err(status, code, message, **extra):
    resp = jsonify({"ok": False, "error": {"code": code, "message": message}})
    resp.status_code = status
    for k, v in extra.items():
        resp.headers[k] = str(v)
    return resp


def _src_dir():
    return os.environ.get("LMATH_SRC") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _python():
    """The Python that runs calculations. Under uWSGI (PythonAnywhere) sys.executable can be the uwsgi
    program, so LMATH_PYTHON lets you point at your virtualenv's python explicitly."""
    chosen = os.environ.get("LMATH_PYTHON")
    if chosen:
        return chosen
    if os.path.basename(sys.executable).lower().startswith("python"):
        return sys.executable
    return shutil.which("python3") or "/usr/bin/python3"


def _limits(timeout, memory_mb):
    def apply():
        try:
            import resource
            mem = memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_CPU, (timeout + 2, timeout + 2))
        except (ImportError, ValueError, OSError):
            pass
    return apply


def _run_worker(payload):
    """→ (parsed JSON, None) or (None, (status, code, message))."""
    cfg = store.settings()
    env = dict(os.environ, PYTHONPATH=_src_dir(), PYTHONIOENCODING="utf-8", PYTHONWARNINGS="ignore")
    try:
        proc = subprocess.run([_python(), "-m", "lmath_api.worker"], input=json.dumps(payload), capture_output=True,
                              text=True, encoding="utf-8", timeout=cfg["timeout"], env=env, cwd=_src_dir(),
                              preexec_fn=_limits(cfg["timeout"], cfg["memory_mb"]) if os.name == "posix" else None)
    except subprocess.TimeoutExpired:
        return None, (504, "timeout", f"That took longer than {cfg['timeout']} seconds, so it was stopped. Try a simpler input.")
    if proc.returncode != 0 or not proc.stdout.strip():
        return None, (500, "worker_failed", "The calculation could not be completed.")
    try:
        return json.loads(proc.stdout), None
    except ValueError:
        return None, (500, "worker_failed", "The calculation returned something unreadable.")


def _authenticate():
    """→ (key_id, None) or (None, error response)."""
    token = ""
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    token = token or request.headers.get("X-API-Key", "").strip()
    key_id = store.verify(token)
    if not key_id:
        return None, _err(401, "unauthorized", "Missing or invalid API key. Send  Authorization: Bearer <key>.")
    wait = store.rate_check(key_id)
    if wait:
        return None, _err(429, "rate_limited", f"Too many requests. Try again in {wait} seconds.", **{"Retry-After": wait})
    return key_id, None


@api_bp.after_request
def _cors(resp):
    allowed = os.environ.get("LMATH_API_CORS", "")
    if allowed:
        origin = request.headers.get("Origin", "")
        if allowed == "*" or origin in [o.strip() for o in allowed.split(",")]:
            resp.headers["Access-Control-Allow-Origin"] = origin or "*"
            resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-API-Key"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            resp.headers["Vary"] = "Origin"
    return resp


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True, "service": "lmath-api"})


@api_bp.route("/commands", methods=["GET"])
def commands():
    global _catalog_cache
    key_id, bad = _authenticate()
    if bad:
        return bad
    if _catalog_cache is None:
        data, problem = _run_worker({"catalog": True})
        if problem:
            return _err(*problem)
        _catalog_cache = data
    return jsonify({"ok": True, **_catalog_cache})


@api_bp.route("/session", methods=["POST"])
def create_session():
    key_id, bad = _authenticate()
    if bad:
        return bad
    sid = store.create_session(key_id)
    if not sid:
        return _err(429, "too_many_sessions", f"This key already has {store.settings()['max_sessions']} sessions. Delete one first.")
    return jsonify({"ok": True, "session": sid, "expires_after_idle_seconds": store.settings()["ttl"]}), 201


@api_bp.route("/session/<sid>", methods=["GET"])
def session_info(sid):
    key_id, bad = _authenticate()
    if bad:
        return bad
    path = store.open_session(sid, key_id)
    if not path:
        return _err(404, "no_such_session", "That session doesn't exist, expired, or belongs to another key.")
    state = store._read_json(os.path.join(path, "state.json"), {})
    return jsonify({"ok": True, "session": sid, "variables": state.get("variables", {}), "functions": list(state.get("functions", {}).values()),
                    "settings": state.get("settings", {})})


@api_bp.route("/session/<sid>", methods=["DELETE"])
def end_session(sid):
    key_id, bad = _authenticate()
    if bad:
        return bad
    if not store.delete_session(sid, key_id):
        return _err(404, "no_such_session", "That session doesn't exist, expired, or belongs to another key.")
    return jsonify({"ok": True})


@api_bp.route("/run", methods=["POST", "OPTIONS"])
def run():
    if request.method == "OPTIONS":
        return ("", 204)
    key_id, bad = _authenticate()
    if bad:
        return bad
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return _err(400, "bad_request", "Send a JSON body like {\"command\": \"solve x^2=4\"}.")
    if "commands" in body:
        lines, batch = body["commands"], True
    elif "command" in body:
        lines, batch = [body["command"]], False
    else:
        return _err(400, "bad_request", "Include \"command\" (one command) or \"commands\" (a list).")
    if not isinstance(lines, list) or not lines or not all(isinstance(l, str) and l.strip() for l in lines):
        return _err(400, "bad_request", "Commands must be non-empty strings.")
    if len(lines) > MAX_COMMANDS:
        return _err(400, "too_many_commands", f"At most {MAX_COMMANDS} commands per request.")
    if any(len(l) > MAX_LINE for l in lines):
        return _err(400, "too_long", f"Each command may be at most {MAX_LINE} characters.")
    output = (request.args.get("output") or body.get("output") or "structured").lower()
    if output not in ("structured", "text", "both"):
        return _err(400, "bad_request", "output must be \"structured\", \"text\", or \"both\".")

    width = body.get("width")
    width = width if isinstance(width, int) and not isinstance(width, bool) and 30 <= width <= 300 else None
    stateless = bool(body.get("stateless"))
    temp_dir = None
    sid = body.get("session")
    if stateless:
        temp_dir = tempfile.mkdtemp(prefix="lmath-api-")
        state_dir, sid = temp_dir, None
    else:
        if sid in (None, "", "new"):
            sid = store.create_session(key_id)
            if not sid:
                return _err(429, "too_many_sessions", "This key has too many sessions. Reuse one or delete old ones.")
        state_dir = store.open_session(sid, key_id)
        if not state_dir:
            return _err(404, "no_such_session", "That session doesn't exist, expired, or belongs to another key. Omit \"session\" to start a new one.")

    slot = store.Slot()
    if not slot.acquire():
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
        return _err(503, "busy", "The server is busy with other calculations. Try again in a moment.", **{"Retry-After": 2})
    try:
        data, problem = _run_worker({"state_dir": state_dir, "commands": lines, "output": output, "width": width, "graph": "html" if body.get("graph") == "html" else bool(body.get("graph"))})
    finally:
        slot.release()
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
    if problem:
        return _err(*problem)
    results = data["results"]
    out = {"ok": all(r.get("ok") for r in results), "lmath_version": data.get("version"), "session": sid}
    if batch:
        out["results"] = results
    else:
        out.update(results[0])
        out["ok"] = results[0].get("ok", False)
    if request.args.get("session_state") or body.get("include_session"):
        out["session_state"] = data.get("session")
    return jsonify(out)
