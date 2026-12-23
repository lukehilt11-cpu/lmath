"""
worker.py — runs lmath commands in a separate process so a slow or runaway calculation
can be stopped without touching the website. Started by blueprint.py; not meant to be run by hand.

stdin : {"state_dir": "...", "commands": ["solve x^2=4", ...], "output": "structured", "graph": false}
stdout: {"results": [...], "session": {"variables": {...}, "functions": [...]}}
"""
import json
import os
import re
import sys
import time


def main():
    req = json.load(sys.stdin)
    from lmath import boxes
    boxes.set_width(req.get("width"))                                  # boxes fit the caller's window
    time.sleep(float(os.environ.get("LMATH_WORKER_SLEEP", "0")))          # test hook for the timeout test
    import lmath.commands  # noqa: F401  (registers every command)
    from lmath import __version__
    from lmath.registry import COMMANDS, catalog
    from lmath.results import run_structured
    from lmath.session import Context

    if req.get("catalog"):
        json.dump({"version": __version__, "groups": catalog()}, sys.__stdout__)
        return
    ctx = Context(data_dir=req["state_dir"], interactive=False)
    results = []
    for line in req["commands"]:
        m = re.match(r"^\s*([A-Za-z_]\w*)", line)
        cmd = COMMANDS.get(m.group(1).lower()) if m else None
        if cmd is not None and not cmd.web:               # desktop-only commands (files, keyboard prompts, AI) stay off the API
            results.append({"ok": False, "command": cmd.name, "input": line, "result": None,
                            "error": {"message": f"'{cmd.name}' isn't available through the API (it needs the desktop app)."}})
            continue
        try:
            res = run_structured(ctx, line, output=req.get("output", "structured"))
        except Exception as exc:                                              # never leak a traceback to callers
            res = {"ok": False, "command": None, "input": line, "result": None, "error": {"message": f"Internal error ({type(exc).__name__})."}}
        want = req.get("graph")
        if want == "html" and res.get("graph"):
            from lmath.commands.graph import render_html
            res["graph_html"], res["graph"] = render_html(res["graph"]), None
        elif not want and "graph" in res:
            res["graph"] = None
        results.append(res)
    ctx.save()
    json.dump({"version": __version__, "results": results,
               "session": {"variables": {k: str(v) for k, v in ctx.vars.items()}, "functions": list(ctx.fn_src.values())}},
              sys.__stdout__)


if __name__ == "__main__":
    main()
