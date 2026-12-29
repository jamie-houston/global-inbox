#!/bin/sh
# `gi` on Hermes: always with the folders of the home it is in. The code is the Mac's (repo root), sent by the rows `gi…` in `targets`.
home=$(cd "$(dirname "$0")/../.." && pwd) || exit 1
GI_STATE=$home/.local/state/gi GI_CONFIG=$home/.config/gi exec python3 "$home/.local/share/gi/gi" "$@"
