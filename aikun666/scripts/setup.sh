#!/bin/sh
set -eu
base=$(CDPATH='' cd -P "$(dirname "$0")" && pwd)
command -v python3 >/dev/null 2>&1 || { echo 'Python 3.9+ required. QQ 1056378062' >&2; exit 1; }
exec python3 -B "$base/setup.py" "$@"
