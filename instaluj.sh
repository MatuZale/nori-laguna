#!/usr/bin/env bash
set -eu
katalog="$(cd -- "$(dirname -- "$0")" && pwd)"
exec /usr/bin/python3 "$katalog/instaluj.py" "$@"
