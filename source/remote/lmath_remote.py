#!/usr/bin/env python3
"""
lmath_remote.py — use lmath from any computer through your lmath API server.

Needs only Python 3 (nothing to install). First run asks for the API address and key, then remembers them.

    python lmath_remote.py                  start the prompt
    python lmath_remote.py -c "solve x^2=4" "factor x^2-9"      run commands and exit
    python lmath_remote.py -c "calc 1/3" --result               print only the short answer (for scripts)
    python lmath_remote.py --setup          change the address or key
"""
import argparse
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser

VERSION = "1.0"


class RemoteError(Exception):
    """A problem a person can act on (bad key, server unreachable, ...)."""


def config_path():
    if os.environ.get("LMATH_REMOTE_CONFIG"):
        return os.environ["LMATH_REMOTE_CONFIG"]
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "lmath-remote", "config.json")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    try:
        os.chmod(path, 0o600)                         # the key is a password: keep the file private
    except OSError:
        pass


class Remote:
    def __init__(self, url, key, session=None, timeout=90):
        self.url, self.key, self.session, self.timeout = url.rstrip("/"), key, session, timeout

    def _call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                              "User-Agent": f"lmath-remote/{VERSION}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                err = json.load(e).get("error", {})
            except ValueError:
                err = {}
            if e.code == 401:
                raise RemoteError("The server rejected your key. Run with --setup to enter it again.") from None
            raise RemoteError(err.get("message") or f"The server returned an error ({e.code}).") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise RemoteError(f"Couldn't reach {self.url} — check your internet connection and the address.") from None
        except ValueError:
            raise RemoteError("The server's answer wasn't what I expected — is the address the API address?") from None

    def health(self):
        return self._call("GET", "/health")

    def send(self, commands, graph=False, output="text", width=None):
        """Run commands in order. → list of result dicts (each has text, result, ok, maybe graph_html)."""
        body = {"commands": list(commands), "output": output, "session": self.session or "new"}
        width = width if width is not None else terminal_width()
        if width:
            body["width"] = width
        if graph:
            body["graph"] = "html"
        try:
            resp = self._call("POST", "/run", body)
        except RemoteError as e:
            if self.session and "session" in str(e).lower():          # expired: quietly start a new one
                self.session = None
                return self.send(commands, graph, output, width)
            raise
        self.session = resp.get("session") or self.session
        return resp.get("results") or [resp]


def terminal_width():
    """Columns of the window, so the server draws boxes that fit (None when output goes to a file or pipe)."""
    try:
        if sys.stdout.isatty():
            import shutil
            return max(30, min(300, shutil.get_terminal_size().columns - 1))
    except (OSError, ValueError, AttributeError):
        pass
    return None


def open_graph(html):
    path = os.path.join(tempfile.gettempdir(), "lmath-remote-graph.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    if webbrowser.open("file://" + path.replace("\\", "/") if os.name == "nt" else "file://" + path):
        print("  Graph opened in your browser.")
    else:
        print(f"  Graph saved to {path} — open it in a browser.")


def show(results, mode="text"):
    for r in results:
        if mode == "result":
            print(r.get("result") if r.get("result") is not None else (r.get("error") or {}).get("message", ""))
        else:
            print(r.get("text", "").rstrip("\n") or ((r.get("error") or {}).get("message", "")))
        if r.get("graph_html") and mode != "result":
            open_graph(r["graph_html"])


def setup(cfg, ask=input):
    print("\n  lmath remote — one-time setup\n  Ask whoever runs your lmath server for the API address and a key.\n")
    url = ask("  API address (like https://you.pythonanywhere.com/cas/api): ").strip().rstrip("/")
    key = ask("  API key (starts with lm_): ").strip()
    if not url.startswith(("http://", "https://")):
        raise RemoteError("The address should start with https://")
    remote = Remote(url, key)
    remote.health()
    remote.send(["1+1"])                                              # proves the key works
    cfg.update(url=url, key=key, session=remote.session)
    save_config(cfg)
    print("  Connected and saved.\n")
    return cfg


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="lmath_remote", description="Use lmath through your lmath API server.")
    p.add_argument("-c", nargs="+", metavar="COMMAND", help="run these commands and exit")
    p.add_argument("--result", action="store_true", help="print only the short answer")
    p.add_argument("--setup", action="store_true", help="enter the API address and key again")
    p.add_argument("--url"), p.add_argument("--key")
    p.add_argument("--version", action="store_true")
    args = p.parse_args(argv)
    if args.version:
        print(f"lmath-remote {VERSION}")
        return 0
    cfg = load_config()
    try:
        if args.setup or not (args.url or os.environ.get("LMATH_URL") or cfg.get("url")):
            if not sys.stdin.isatty() and not args.setup:
                raise RemoteError("Not set up yet. Run once from a terminal, or set LMATH_URL and LMATH_KEY.")
            cfg = setup(cfg)
        url = args.url or os.environ.get("LMATH_URL") or cfg.get("url")
        key = args.key or os.environ.get("LMATH_KEY") or cfg.get("key")
        if not key:
            raise RemoteError("No API key. Run with --setup.")
        remote = Remote(url, key, cfg.get("session"))
        mode = "result" if args.result else "text"
        if args.c:
            for i in range(0, len(args.c), 20):
                show(remote.send(args.c[i:i + 20], graph=not args.result), mode)
        elif not sys.stdin.isatty():
            lines = [l.strip() for l in sys.stdin if l.strip()]
            for i in range(0, len(lines), 20):
                show(remote.send(lines[i:i + 20], graph=not args.result), mode)
        else:
            print(f"\n  lmath remote {VERSION} — connected to {remote.url}\n  Type math or a command (help lists them), exit to quit.\n")
            while True:
                try:
                    line = input("lmath> ")
                except EOFError:
                    print()
                    break
                except KeyboardInterrupt:
                    print("   (Ctrl-C — type exit to leave)")
                    continue
                word = line.strip().lower()
                if word in ("exit", "quit", "q", "bye"):
                    break
                if not word:
                    continue
                try:
                    show(remote.send([line], graph=True), mode)
                except RemoteError as e:
                    print("  " + str(e))
                print()
        if remote.session != cfg.get("session"):
            cfg["session"] = remote.session
            save_config(cfg)
        return 0
    except RemoteError as e:
        print("  " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
