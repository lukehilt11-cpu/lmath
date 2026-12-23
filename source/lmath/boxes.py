"""
boxes.py — draws the framed result boxes.

  • wraps long lines to the window (with a hanging indent, so steps stay readable)
  • measures width the way a terminal does (wide and combining characters)
  • tables and matrices are never re-flowed; if they don't fit, the box becomes an open
    "rule" layout instead of a frame that wraps and breaks
  • falls back to + - | when the console can't show box-drawing characters

The width follows the window (resize it any time). Set LMATH_WIDTH to force a width,
LMATH_ASCII=1 for plain frames.
"""
import os
import re
import shutil
import sys
import unicodedata

DEFAULT_WIDTH = 100          # when output isn't going to a window (pipes, the API, tests)
_override = None

_HANG = re.compile(r"^(\s*(?:Step \d+:\s*|↳\s*|✓\s*|■\s*|\d+\.\s+|[-•]\s+))")


def set_width(n):
    """Force a width (the API and the website pass the caller's window width). None/0 = automatic."""
    global _override
    _override = int(n) if n else None


def terminal_width() -> int:
    if _override:
        return _override
    env = os.environ.get("LMATH_WIDTH", "")
    if env.isdigit():
        return int(env)
    try:
        if sys.stdout.isatty():                 # one column short: some Windows consoles wrap at the last one
            return max(30, shutil.get_terminal_size((DEFAULT_WIDTH, 24)).columns - 1)
    except (OSError, ValueError, AttributeError):
        pass
    return DEFAULT_WIDTH


def dwidth(s: str) -> int:
    """Columns a string occupies on a terminal."""
    n = 0
    for ch in s:
        if unicodedata.combining(ch):
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def _split_at(s: str, room: int):
    w = 0
    for i, ch in enumerate(s):
        cw = 0 if unicodedata.combining(ch) else (2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1)
        if w + cw > room:
            return s[:i], s[i:]
        w += cw
    return s, ""


def _frame():
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        "┌─┐│├┤└┘".encode(enc)
        fancy = True
    except (UnicodeEncodeError, LookupError):
        fancy = False
    if os.environ.get("LMATH_ASCII") or not fancy:
        return ("+", "-", "+", "|", "+", "+", "+", "+")
    return ("┌", "─", "┐", "│", "├", "┤", "└", "┘")


def _wrap(line: str, width: int) -> list:
    """Word-wrap one line; continuation rows are indented to sit under the text."""
    if dwidth(line) <= width:
        return [line]
    lead = len(line) - len(line.lstrip(" "))
    m = _HANG.match(line)
    hang = min(dwidth(m.group(1)) if m else lead + 2, max(2, width // 3))
    rows, cur, curw, space = [], " " * lead, lead, ""
    for tok in re.findall(r"\S+|\s+", line.strip(" ")):
        if tok.isspace():
            space = tok
            continue
        add = space if cur.strip() else ""
        space = ""
        if curw + dwidth(add) + dwidth(tok) > width and cur.strip():
            rows.append(cur.rstrip())
            cur, curw, add = " " * hang, hang, ""
        while curw + dwidth(add) + dwidth(tok) > width:           # a single word wider than a row
            piece, tok = _split_at(tok, max(1, width - curw - dwidth(add)))
            rows.append((cur + add + piece).rstrip())
            cur, curw, add = " " * hang, hang, ""
            if not tok:
                break
        cur, curw = cur + add + tok, curw + dwidth(add) + dwidth(tok)
    rows.append(cur.rstrip())
    return rows


def _is_pre(text: str) -> bool:
    t = text.lstrip()
    return t.startswith("[") and "  " in t


def render(title: str, lines, width: int = None, pre: bool = False) -> str:
    """The finished box as one string ending in a newline."""
    width = width or terminal_width()
    inner_max = width - 4
    flat = [part for l in lines for part in str(l).split("\n")]
    rows, overflow = [], False
    for t in flat:
        if dwidth(t) <= inner_max:
            rows.append(t)
        elif pre or _is_pre(t):
            rows.append(t)
            overflow = True
        else:
            rows.extend(_wrap(t, inner_max))
    if dwidth(title) > inner_max:
        title = _split_at(title, max(1, inner_max - 1))[0] + "…"
    tl, h, tr, v, ml, mr, bl, br = _frame()
    if overflow or width < 36:                                    # open layout: nothing to break
        bar = h * max(8, min(width, max([dwidth(title) + 6] + [dwidth(r) for r in rows if dwidth(r) <= width])))
        head = f"{h}{h} {title} "
        return "\n".join([head + h * max(2, len(bar) - dwidth(head))] + rows + [bar]) + "\n"
    inner = max([dwidth(title)] + [dwidth(r) for r in rows])
    out = [tl + h * (inner + 2) + tr, f"{v} {title}{' ' * (inner - dwidth(title))} {v}", ml + h * (inner + 2) + mr]
    out += [f"{v} {r}{' ' * (inner - dwidth(r))} {v}" for r in rows]
    out.append(bl + h * (inner + 2) + br)
    return "\n".join(out) + "\n"


def say(text: str, width: int = None) -> None:
    """Print a one-line message, wrapped to the window (used for errors, hints and suggestions)."""
    width = width or terminal_width()
    for row in _wrap(text, max(20, width)):
        print(row)
