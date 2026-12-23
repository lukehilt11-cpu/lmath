#!/usr/bin/env bash
# lmath remote: runs lmath_remote.py with Python 3.
exec python3 "$(dirname "$0")/lmath_remote.py" "$@"
