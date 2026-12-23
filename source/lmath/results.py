"""
results.py — machine-readable results for programs that call lmath (the API).

    run_structured(ctx, "solve x^2-5x+6=0")  →  {
        "ok": true, "command": "solve", "input": "...",
        "data":     {...key facts: solutions, value, factored, ...},
        "blocks":   [{"title": ..., "lines": [...]}  or  {"kind": "steps", "steps": [...], "results": [...]}],
        "messages": [...],   "graph": {...} | null
    }

`output` chooses what comes back:  "structured" (default) | "text" (the normal printed output) | "both".
"""
import contextlib
import io
import math
import re

import sympy as sp

from . import fmt


def value_json(e) -> dict:
    """One exact value in every form a program might want."""
    e = sp.sympify(e)
    out = {"exact": fmt.mstr(e), "sympy": str(e)}
    try:
        out["latex"] = sp.latex(e)
    except Exception:
        out["latex"] = out["exact"]
    dec = None
    try:
        c = complex(sp.N(e, 15))
        if abs(c.imag) < 1e-12 and math.isfinite(c.real):
            dec = c.real
        elif math.isfinite(c.real) and math.isfinite(c.imag):
            out["complex"] = [c.real, c.imag]
    except (TypeError, ValueError, OverflowError):
        pass
    out["decimal"] = dec
    return out


# ── the one-line "result" every response carries ────────────────────────────
_SPACES = re.compile(r"\s{2,}")
_APPROX_TAIL = re.compile(r"\s{2,}≈\s*-?[\d.,]+(?:e[+-]?\d+)?(?:\s*(?:rad|°))?")   # "2√3  ≈ 3.4641" → "2√3"


def _clean(text) -> str:
    return _SPACES.sub(" ", _APPROX_TAIL.sub("", str(text))).strip()


def _lines(block):
    return [l.strip() for l in block.get("lines", []) if l.strip()]


def _starts(lines, *prefixes):
    return [l for l in lines if l.startswith(prefixes)]


def _standard(lines):
    return [re.sub(r"^Standard form:\s*", "", l) for l in _starts(lines, "Standard form:")][:1]


# For commands whose box mixes working and answer: which lines are the answer.
_PICK = {
    "factorize": lambda L: L[-2:], "gcd": lambda L: L[-1:], "lcm": lambda L: L[-1:], "modexp": lambda L: L[-1:],
    "baseconv": lambda L: L[-1:], "gcd_ext": lambda L: L[:2], "totient": lambda L: L[-1:],
    "prime": lambda L: _starts(L, "Prime:", "Factors:"),
    "interest": lambda L: [l for l in L if re.match(r"^(A|P|r|t|Interest earned) = [\d.,-]+", l)],
    "amortize": lambda L: _starts(L, "Payment:", "Total paid:", "Total interest:"),
    "kine": lambda L: [re.sub(r"\s{3,}\(.*$", "", l) for l in L if re.match(r"^[suvat] = ", l)],
    "balance": lambda L: [re.sub(r"^Balanced:\s*", "", l) for l in _starts(L, "Balanced:")],
    "polygon": lambda L: _starts(L, "Interior angle", "Side", "Apothem", "Radius", "Perimeter", "Area"),
    "circle2": _standard, "parabola": _standard, "ellipsec": _standard, "hyperbolac": _standard,
    "det": lambda L: L[-1:], "inv": lambda L: [l for l in L if l.startswith(("det =", "A⁻¹ =", "["))],
    "minfo": lambda L: [l for l in L if not l.startswith("[")],
    "dot": lambda L: [re.sub(r"^(.*?) = .* = ", r"\1 = ", L[0])] + L[-1:],
}


def _ex(v) -> str:
    return v["exact"] if isinstance(v, dict) else str(v)


def make_result(command, data, blocks, messages, graph=None):
    """
    A single short string answering the command, like  "x = 2 or x = 3"  or  "19/12".
    Order: command-specific answers from `data`, then the first result of a step-by-step
    solution, then the printed box, then one-line messages.
    """
    d = data or {}
    if command in ("calc", "expand", "simplify", "deriv", "integ") and d.get("value"):
        out = _ex(d["value"])
        if command == "integ" and d.get("definite") is False:
            out += " + C"
        if command == "simplify" and d.get("restrictions"):
            out += " (for " + ", ".join(d["restrictions"]) + ")"
        return _clean(out)
    if command == "limit" and "exists" in d:
        return _clean(_ex(d["value"])) if d["exists"] else "does not exist"
    if command == "trig" and d.get("values"):
        return ", ".join(f"{k} = {_ex(v) if v else 'undefined'}" for k, v in d["values"].items())
    if command == "describe" and "mean" in d:
        parts = [f"n = {d['n']}", f"mean = {_ex(d['mean'])}", f"median = {_ex(d['median'])}"]
        if d.get("mode"):
            parts.append("mode = " + ", ".join(_ex(m) for m in d["mode"]))
        parts += [f"min = {_ex(d['min'])}", f"max = {_ex(d['max'])}", f"q1 = {_ex(d['q1'])}", f"q3 = {_ex(d['q3'])}",
                  f"σ = {_ex(d['population_sd'])}"]
        if d.get("sample_sd"):
            parts.append(f"s = {_ex(d['sample_sd'])}")
        return ", ".join(parts)
    if command == "slope" and "slope" in d:
        return "slope undefined; " + d["equation"] if d.get("vertical") else f"slope = {_ex(d['slope'])}; {d['equation']}"
    if command == "linreg":
        for b in blocks:
            for l in b.get("lines", []):
                if l.strip().startswith("Line:"):
                    out = _clean(l.split(":", 1)[1])
                    return out + (f"; r = {_ex(d['r'])}" if d.get("r") else "")
    if command in ("plot", "scatter") and graph:
        labels = [s.get("label", "") for s in graph.get("series", []) if s.get("label")]
        return "Graph of " + ", ".join(labels) if labels else "Graph"
    if command == "define" and messages:
        return _clean(re.sub(r"^(Defined|Updated)\s+", "", messages[0]))

    plain = [b for b in blocks if b.get("kind") != "steps"]
    steps = [b for b in blocks if b.get("kind") == "steps" and b.get("results")]
    if steps and plain and _standard(_lines(plain[-1])):                  # identify / circle2 from a general-form equation
        return _clean(steps[-1]["results"][0] + ": " + _standard(_lines(plain[-1]))[0])
    if steps:
        res = steps[-1]["results"]
        out = "; ".join(res[:2] if command in ("polydiv", "longdiv") else res[:1])
        return _clean(re.sub(r"^Solution:\s*", "", out))
    if plain:
        if command in _PICK and len(plain) == 1:
            chosen = _PICK[command](_lines(plain[-1])) or _lines(plain[-1])
        elif len(plain) > 1:                                              # e.g. sinlaw's two triangles
            chosen = [f"{b['title']}: " + "; ".join(_lines(b)) for b in plain]
        else:
            chosen = _lines(plain[-1])
        segs = []
        for t in chosen:
            if segs and t.startswith("[") and segs[-1].endswith(("=", ":", "]")):      # matrix rows stay together
                segs[-1] += " " + t
            else:
                segs.append(t)
        return _clean("; ".join(segs))[:1000]
    if messages:
        return _clean("; ".join(m.lstrip("= ").strip() if m.startswith("= ") else m for m in messages))[:1000]
    return ""


def run_structured(ctx, line: str, output: str = "structured") -> dict:
    from .registry import dispatch
    fmt.start_recording()
    ctx.data = {}
    graphs = []
    prev_sink = ctx.graph_sink
    ctx.graph_sink = lambda payload: (graphs.append(payload), True)[1]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            dispatch(ctx, line)
    finally:
        blocks = fmt.stop_recording()
        data, ctx.data = (ctx.data or {}), None
        ctx.graph_sink = prev_sink
    text = buf.getvalue()
    rest = text
    for b in blocks:                                    # what's left after removing boxes = one-line messages
        if b.get("text"):
            rest = rest.replace(b["text"], "", 1)
    res = {"ok": ctx.last_error is None, "command": ctx.last_command, "input": line.strip()}
    clean_blocks = [{k: v for k, v in b.items() if k != "text"} for b in blocks]
    messages = [l.strip() for l in rest.splitlines() if l.strip()]
    res["result"] = None if ctx.last_error else make_result(ctx.last_command, data, clean_blocks, messages, graphs[-1] if graphs else None)
    if ctx.last_error:
        res["error"] = {"message": ctx.last_error}
    if output in ("structured", "both"):
        res["data"] = data
        res["blocks"] = clean_blocks
        res["messages"] = messages
        res["graph"] = graphs[-1] if graphs else None
    if output in ("text", "both"):
        res["text"] = text
        if graphs:
            res["graph"] = graphs[-1]
    return res
