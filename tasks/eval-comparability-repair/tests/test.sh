#!/bin/sh
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
RUNNER=${EVALGUARD_TRUSTED_RUNNER:-"$HERE/../../../scripts/trusted_grade.py"}
exec python "$RUNNER" "$@"
