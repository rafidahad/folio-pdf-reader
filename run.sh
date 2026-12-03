#!/usr/bin/env bash
set -eu
root="$(cd -- "$(dirname -- "$0")" && pwd)"
args=("$@")
if [[ $# -gt 0 && "$1" != /* ]]; then
    args[0]="$PWD/$1"
fi
cd -- "$root"
if [[ ! -x .venv/bin/python ]]; then
    echo 'Run ./install.sh from the Folio folder first.' >&2
    exit 1
fi
exec .venv/bin/python -m folio "${args[@]}"
