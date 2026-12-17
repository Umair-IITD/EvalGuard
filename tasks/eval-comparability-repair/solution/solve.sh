#!/bin/sh
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
workspace=${1:-/workspace}
# The optional first argument supports an explicit plain-Docker workspace.
[ -d "$workspace" ] || { echo "workspace directory does not exist" >&2; exit 1; }
[ -d "$script_dir/reference/evalguard" ] || { echo "reference payload is missing" >&2; exit 1; }
rm -rf -- "$workspace/evalguard"
cp -R -- "$script_dir/reference/evalguard" "$workspace/evalguard"
