# lmath API

Lets other programs run lmath commands over HTTP. It is a Flask Blueprint (`source/lmath_api/`) that you add to an existing site — for example under `/cas/api` next to your `/cas` page on PythonAnywhere.

**Structured results by default; the normal printed output is one option away** (`"output": "text"` or `"both"`).

## Set it up on PythonAnywhere

1. Upload the repository (or just `source/lmath/` and `source/lmath_api/`) and, in your site's virtualenv:
   `pip install sympy flask`
2. In your Flask app (`study_app.py`):

   ```python
   import sys
   sys.path.append("/home/YOURNAME/lmath/source")      # append, so nothing already on your site is shadowed
   from lmath_api import api_bp
   app.register_blueprint(api_bp, url_prefix="/cas/api")
   ```
3. In the **WSGI file** (Web tab → "WSGI configuration file"), add this at the very top, with your username and virtualenv name:

   ```python
   import os
   os.environ["LMATH_PYTHON"] = "/home/YOURNAME/.virtualenvs/YOURENV/bin/python"   # runs the calculations (needs sympy)
   ```
   Keys and sessions go in `~/lmath_api_data` by default. Only if you set `LMATH_API_DATA` to another folder, set the same value in the Bash console before step 4, or the keys you make won't be the ones the site reads.
4. **Reload** the web app, then in a Bash console make a key:

   ```bash
   cd ~/lmath/source
   python -m lmath_api.keys add "Jarvis"       # prints the key ONCE — copy it
   python -m lmath_api.keys list
   python -m lmath_api.keys revoke 1a2b3c4d
   ```
   Keys are created only from the console, never over HTTP, and only a hash is stored.
5. Check: `curl https://YOURNAME.pythonanywhere.com/cas/api/health` → `{"ok": true, ...}`

## Use it

Send the key as `Authorization: Bearer lm_…` (or `X-API-Key`).

```bash
curl -s https://YOURNAME.pythonanywhere.com/cas/api/run \
  -H "Authorization: Bearer $LMATH_KEY" -H "Content-Type: application/json" \
  -d '{"command": "solve x^2-5x+6=0"}'
```

```python
import requests
API, KEY = "https://YOURNAME.pythonanywhere.com/cas/api", "lm_..."
h = {"Authorization": f"Bearer {KEY}"}

r = requests.post(f"{API}/run", headers=h, json={"command": "solve x^2-5x+6=0"}).json()
print(r["result"])                                         # x = 2 or x = 3
print([s["exact"] for s in r["data"]["solutions"]])        # ['2', '3']   (the detailed form)

sid = r["session"]                                         # reuse it to keep variables and functions
requests.post(f"{API}/run", headers=h, json={"commands": ["f(x) = 3x+1", "r = 5"], "session": sid})
print(requests.post(f"{API}/run", headers=h, json={"command": "f(2)+r", "session": sid}).json()["data"]["value"]["exact"])  # 12
```

## Endpoints

| | |
|---|---|
| `POST /run` | run one `"command"` or a list `"commands"` (max 20, in order, one session) |
| `POST /session` | make a session explicitly (`/run` also makes one when you leave `"session"` out) |
| `GET /session/<id>` | the session's variables and functions |
| `DELETE /session/<id>` | end a session |
| `GET /commands` | every command with usage and examples (needs a key) |
| `GET /health` | no key needed |

`/run` body fields (`graph`: `true` returns the plot data in `graph`; `"html"` returns a ready-to-open page in `graph_html`): `command` or `commands` · `session` (an id; omit or `"new"` to start one) · `stateless: true` (don't keep anything) · `output`: `"structured"` (default) / `"text"` / `"both"` (also accepted as `?output=`) · `graph: true` (include the graph data for `plot`) · `width` (integer, 30–300: wraps the printed boxes to the caller's window when you ask for `text` or `both`; other values are ignored). Graph data for `plot` may carry `params` (sliders), overlays (`area`, `riemann`, dashed tangent lines) and a `table`; for the `figure` command the `graph` payload has `"kind": "figure"` plus the figure, the angles found and the proof rows (open it with `LmathFigure`, `assets/figure.js`). For `find` / `prove`, the structured result also says which engine answered (`engine`: `figure` or `prover`) and carries the helper lines it drew (`construction`). `&&` chains work in `command`; `command`/`result` in the response are those of the last step.

## Responses

Single command (batches return the same objects in `results`, plus a top-level `ok`):

```json
{
  "ok": true, "session": "…", "command": "solve", "input": "x^2-5x+6=0",
  "result": "x = 2 or x = 3",
  "data": {
    "variable": "x", "kind": "some",
    "solutions": [{"exact": "2", "sympy": "2", "latex": "2", "decimal": 2.0},
                  {"exact": "3", "sympy": "3", "latex": "3", "decimal": 3.0}],
    "rejected": []
  },
  "blocks": [{"title": "Solve: x² - 5x + 6 = 0", "kind": "steps",
              "steps": [{"kind": "step", "n": 1, "text": "Write in standard form…", "expr": "x² - 5x + 6 = 0"}, …],
              "results": ["x = 2  or  x = 3"], "lines": ["…"]}],
  "messages": [],
  "graph": null
}
```

- **`result`** — **the simple answer, as one string, for every command** (`"x = 2 or x = 3"`, `"19/12"`, `"(3x - 2)(2x + 5)"`, `"-2 < x ≤ 3"`, `"slope = -1; y = -x + 3"`). It is exact (decimals stay in `data`, except when no exact form exists), and it is present in every `output` mode. If the command failed, `"ok"` is `false` and `result` is `null`; the plain-English reason is in `error.message`. Commands with several answers join them with `; ` (for example `circle 5` → `"Radius: 5; Diameter: 10; Circumference: 2πr = 10π; Area: πr² = 25π"`).
- **`data`** — the machine-readable answer. Every number comes as `exact` (readable), `sympy` (parseable by SymPy/lmath), `latex`, and `decimal` (`null` if not a real number).
- **`blocks`** — the boxes lmath would print, with steps broken out. `steps` are always included, whatever `steps on/off` says.
- **`messages`** — one-line notes (hints, number lines).
- `"output": "text"` returns `{"ok", "command", "input", "result", "text"}` where `text` is exactly what the desktop app prints.
- A math mistake (bad input, no solution) is **HTTP 200 with `"ok": false`** and `"error": {"message": …}` in plain English. HTTP errors are only for the request itself.

`data` fields by command (other commands return `blocks` only, so you can still show their results):

| command | `data` |
|---|---|
| `calc`, `expand`, `simplify`, `deriv`, `integ` | `value` (`simplify` also `restrictions`; `deriv` `order`, `variable`; `integ` `definite`) |
| `solve` | `variable`, `kind` (`some` / `none` / `all`), `solutions`, `rejected` (extraneous roots), `note` |
| `system` | `variables`, `kind` (`unique` / `none` / `infinite` / `multiple`), `solutions` (a list of `{var: value}`) |
| `factor` | `factored`, `sympy`, `irreducible` |
| `inequality` | `solution_set` (interval notation), `inequality`, `empty`, `all_reals` |
| `limit` | `left`, `right`, `exists`, `value` |
| `slope` | `slope`, `intercept`, `vertical`, `equation`, `distance`, `midpoint` |
| `trig` | `angle_degrees`, `angle_radians`, `quadrant`, `values` (`sin` … `cot`) |
| `describe` | `n`, `mean`, `median`, `mode`, `min`, `max`, `range`, `q1`, `q3`, `iqr`, `outliers`, variances and standard deviations |
| `linreg` | `slope`, `intercept`, `r`, `r_squared` |

Adding `data` to another command is one line in its code: `ctx.emit(name=value_json(x))`.

## Remote client (the whole prompt, through the API)

`lmath-remote-<version>.zip` is attached to every release. It holds `lmath_remote.py` (standard library only, no SymPy) plus `lmath-remote.bat` (Windows) and `lmath-remote.sh` (Mac/Linux). Run `lmath-remote.bat`; the first time it asks for the API address (`https://YOURNAME.pythonanywhere.com/cas/api`) and a key, tests them, and remembers both (in `%APPDATA%\lmath-remote` or `~/.config/lmath-remote`, readable only by you). After that it behaves like the desktop prompt, with the same boxes and steps; `plot` opens the graph in your browser. Your session persists, so `f(x) = 3x+1` is still there tomorrow (sessions expire after a day idle).

```bat
lmath-remote.bat                                  the prompt
lmath-remote.bat -c "solve x^2=4" "factor x^2-9"  run commands and exit
lmath-remote.bat -c "calc 1/3" --result           print only the short answer, for scripts
lmath-remote.bat --setup                          change the address or key
```

Instead of the setup questions you can set `LMATH_URL` and `LMATH_KEY`. Desktop-only commands (`quiz`, `ask`, `export`, …) aren't available through it.

## Errors and limits

| HTTP | `error.code` | meaning |
|---|---|---|
| 400 | `bad_request`, `too_many_commands`, `too_long` | fix the request (20 commands, 2000 characters each) |
| 401 | `unauthorized` | missing, wrong, or revoked key |
| 404 | `no_such_session` | unknown, expired, or another key's session |
| 429 | `rate_limited`, `too_many_sessions` | slow down (`Retry-After` header) / delete old sessions |
| 503 | `busy` | all calculation slots in use — retry shortly |
| 504 | `timeout` | the calculation ran past the time limit and was stopped |

Settings (environment variables, all optional): `LMATH_API_DATA`, `LMATH_PYTHON`, `LMATH_TIMEOUT` (12 s), `LMATH_MEMORY_MB` (1024), `LMATH_RATE_PER_MIN` (60 per key), `LMATH_MAX_CONCURRENCY` (3), `LMATH_SESSION_TTL_HOURS` (24 idle), `LMATH_MAX_SESSIONS_PER_KEY` (50), `LMATH_API_CORS` (an origin list or `*`, only if a browser page on another site will call it).

## How it stays safe

lmath reads input with SymPy's parser, which evaluates what it's given, and some inputs take minutes. So every request runs in a **separate process** with a time limit, a memory limit and a CPU limit, and a few calculations may run at once; a runaway input is killed without touching your site. Keys are random, shown once, stored only as hashes, and revocable. Sessions are private to the key that made them and expire after a day idle. Calls to `ask` and anything that touches the file system (`export`, `history`, `quiz`) are not available through the API.

Each call starts a fresh process (SymPy takes a moment to load), so expect a fraction of a second to a couple of seconds; send several commands in one `"commands"` list to share that cost.
