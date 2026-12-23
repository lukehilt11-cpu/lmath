"""system.py — help, steps, history, export, and other housekeeping commands."""
import csv
import os

from .. import __version__
from ..errors import MathError, UsageError
from ..fmt import box
from ..registry import (COMMANDS, LIBRARIES, catalog, command, grouped, is_off, library_commands, library_of, off_message,
                        suggest)


@command("help", "Basics", "help [command]", "Show all commands, or details on one.",
         aliases=("menu", "?"), examples=("help", "help solve"))
def help_(ctx, a):
    if a:
        name = a.words[0].lower()
        c = COMMANDS.get(name)
        if c and is_off(ctx, c):
            raise MathError(off_message(c))
        if not c:
            close = suggest(name, ctx)
            raise MathError(f"No command called '{name}'." + (f" Did you mean: {', '.join(close)}?" if close else ""))
        lines = [c.usage, "", c.summary]
        if c.aliases:
            lines += ["", "Also works as: " + ", ".join(c.aliases)]
        if c.examples:
            lines += ["", "Examples:"] + [f"  {ex}" for ex in c.examples]
        box(c.name, lines)
        return
    lines = []
    for group, cmds in grouped(ctx):
        lines.append(group.upper() if False else f"■ {group}")
        names = [c.name for c in cmds]
        row = "  "
        for n in names:
            if len(row) + len(n) + 2 > 66:
                lines.append(row.rstrip())
                row = "  "
            row += n + "  "
        lines.append(row.rstrip())
    lines += ["", "Just type math to calculate:  3/4 + 5/6     or an equation:  2x+3=11",
              "Save things:  r = 5     f(x) = 3x+1        More:  help <command>",
              "Reuse answers:  ans, ans1, ans2      Chain:  factor x^2-9 && solve ans=0"]
    off = [k for k in LIBRARIES if k in ctx.settings.get("off", [])]
    if off:
        lines.append("Hidden (turned off): " + ", ".join(off) + "      Change with:  settings")
    else:
        lines.append("Hide the libraries you don't need:  settings")
    box(f"lmath {__version__} — commands", lines)


_LIB_ALIASES = {"graph": "graphs", "plot": "graphs", "functions": "graphs", "trigonometry": "trig", "statistics": "stats",
                "probability": "stats", "number": "numtheory", "primes": "numtheory", "physics": "science", "chemistry": "science",
                "quiz": "practice", "quizzes": "practice", "geo": "geometry", "conic": "conics", "matrix": "linalg",
                "matrices": "linalg", "linear": "linalg", "money": "finance", "algebra1": "algebra2", "precalc": "algebra2"}


@command("settings", "Settings", "settings [library …] [on|off]",
         "Show or change which command libraries are on. `settings calculus` turns the calculus commands off (or back on) "
         "and hides them from help; your choices are saved.", aliases=("libs", "libraries"),
         examples=("settings", "settings calculus", "settings linalg stats off", "settings all on"))
def settings(ctx, a):
    words = [w.lower() for w in a.words]
    state = None
    if words and words[-1] in ("on", "off"):
        state = words.pop() == "on"
    if words == ["reset"] or (words == ["all"] and state is None):
        words, state = ["all"], True
    if not words:
        rows = []
        off = ctx.settings.get("off", [])
        for key, group in LIBRARIES.items():
            n = len(library_commands(key))
            rows.append(f"{'OFF' if key in off else 'ON '}  {key:<10} {group}  ({n} commands)")
        rows += ["", "Always on: Basics (calc, help, …) and Settings",
                 f"Step-by-step explanations: {'ON' if ctx.settings.get('steps', True) else 'OFF'}   (settings steps on|off)", "",
                 "settings calculus            turn a library off, or back on",
                 "settings linalg stats off    several at once", "settings all on             turn everything back on"]
        box("Libraries", rows)
        return
    keys = []
    for w in words:
        if w == "all":
            keys += list(LIBRARIES)
        elif w == "steps":
            ctx.settings["steps"] = (not ctx.settings.get("steps", True)) if state is None else state
            ctx.save()
            print("  Step-by-step explanations are " + ("ON" if ctx.settings["steps"] else "OFF (answers only)"))
        else:
            k = w if w in LIBRARIES else _LIB_ALIASES.get(w)
            if k is None:
                raise MathError(f"There's no library called '{w}'. Libraries: {', '.join(LIBRARIES)}  (or: all)")
            keys.append(k)
    off = list(ctx.settings.get("off", []))
    for k in dict.fromkeys(keys):
        turn_on = (k in off) if state is None else state
        if turn_on and k in off:
            off.remove(k)
        elif not turn_on and k not in off:
            off.append(k)
        n = len(library_commands(k))
        print(f"  {LIBRARIES[k]}: {'ON' if turn_on else 'OFF'}   ({n} commands {'available again' if turn_on else 'hidden'})")
    ctx.settings["off"] = [k for k in LIBRARIES if k in off]
    ctx.save()
    if ctx.settings["off"]:
        print("  Turn one back on with:  settings <library>      See them all:  settings")


@command("steps", "Settings", "steps on|off", "Turn step-by-step explanations on or off.",
         examples=("steps off", "steps on"))
def steps(ctx, a):
    w = a.words[0].lower() if a else ""
    if w in ("on", "1", "true", "yes"):
        ctx.settings["steps"] = True
    elif w in ("off", "0", "false", "no"):
        ctx.settings["steps"] = False
    elif w:
        raise UsageError("Use:  steps on   or   steps off")
    else:
        ctx.settings["steps"] = not ctx.settings.get("steps", True)
    ctx.save()
    print("  Step-by-step explanations are " + ("ON" if ctx.settings["steps"] else "OFF (answers only)"))


@command("reset", "Settings", "reset", "Forget all saved variables and functions.")
def reset(ctx, a):
    ctx.reset()
    print("  Cleared your variables and functions.")


@command("version", "Settings", "version", "Show the lmath version.", aliases=("about",))
def version(ctx, a):
    print(f"  lmath {__version__}")


@command("history", "Settings", "history", "Show the last lines you typed this session.", web=False)
def history(ctx, a):
    path = os.path.join(ctx.data_dir or "", "history.txt")
    if not ctx.data_dir or not os.path.exists(path):
        print("  No history yet.")
        return
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    print("".join(lines[-30:]), end="")


@command("export", "Settings", "export <file.csv>", "Save the last table or data set to a CSV file.",
         web=False, examples=("export mytable.csv",))
def export(ctx, a):
    if not ctx.last_data:
        raise MathError("Nothing to export yet — make a table or describe some data first.")
    name = a.need("file name", "lmath.csv")
    if not name.lower().endswith(".csv"):
        name += ".csv"
    path = os.path.join(ctx.data_dir or ".", name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(ctx.last_data)
    print(f"  Saved {path}")


@command("clear", "Settings", "clear", "Clear the screen.", aliases=("cls",), web=False)
def clear(ctx, a):
    os.system("cls" if os.name == "nt" else "clear")
