"""
keys.py — manage API keys from the PythonAnywhere Bash console (keys are never created over HTTP).

    python -m lmath_api.keys add "Jarvis"       make a key (shown once — copy it now)
    python -m lmath_api.keys list               show keys (names and ids, never the secrets)
    python -m lmath_api.keys revoke 1a2b3c4d    stop a key working
    python -m lmath_api.keys cleanup            delete expired sessions now
"""
import sys
import time

from . import store


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "add" and len(argv) >= 2:
        key = store.create_key(" ".join(argv[1:]))
        print("Your new API key (it will NOT be shown again):\n")
        print("  " + key + "\n")
        print("Send it as   Authorization: Bearer " + key.split("_")[0] + "_…")
        return 0
    if cmd == "list":
        keys = store.list_keys()
        if not keys:
            print("No keys yet. Make one with:  python -m lmath_api.keys add \"name\"")
        for kid, rec in keys.items():
            made = time.strftime("%Y-%m-%d", time.localtime(rec["created"]))
            print(f"  {kid}  {rec['name']:<24} created {made}  {'REVOKED' if rec.get('disabled') else 'active'}")
        return 0
    if cmd == "revoke" and len(argv) == 2:
        print("Revoked." if store.revoke_key(argv[1]) else "No key with that id.")
        return 0
    if cmd == "cleanup":
        print(f"Removed {store.cleanup(force=True)} expired session(s).")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
