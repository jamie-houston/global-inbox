#!/bin/sh
# ./install.sh            put Overview on this Mac, or bring it up to date after this folder changed or moved
# ./install.sh --remove   take it off again. Your settings, notes and record stay
#
# It never overwrites or removes a file it didn't make: if something else is in the way it says what, and changes nothing.
# What it made is written down in ~/.local/share/overview/made.json.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)

case "${1:-}" in
  "" | --remove) ;;
  *) sed -n '2,3p' "$0" | sed 's/^# //'; exit 2 ;;
esac

if ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
  echo "Stopped, nothing changed: Apple's command line tools are missing. Type: xcode-select --install"
  exit 1
fi

if [ -z "${1:-}" ]; then
  missing=""
  [ "$(uname -s)" = Darwin ] || missing="$missing
  - a Mac: this works on nothing else"
  export OVERVIEW_PATH="$PATH"
  PATH="$HOME/.local/bin:$PATH"
  command -v claude >/dev/null 2>&1 || missing="$missing
  - Claude Code (step 2 of README.md)"
  for name in herdr-app hc; do # Overview looks for both there
    [ -x "$HOME/.local/bin/$name" ] || missing="$missing
  - Herdr's command $name in ~/.local/bin (step 3 of README.md)"
  done
  if [ -n "$missing" ]; then
    echo "Stopped, nothing changed. Missing:$missing"
    exit 1
  fi
  # a folder that came by AirDrop or a browser is marked as downloaded, and macOS then won't run what is in it
  /usr/bin/xattr -dr com.apple.quarantine "$here" 2>/dev/null || true
fi

exec /usr/bin/python3 -B "$here/share/install.py" "$here" "${1:-}"
