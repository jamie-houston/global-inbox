#!/usr/bin/env bash
# Weekly encrypted backup. What it takes, and the folder it goes to: ~/.hermes/backup.list.
set -uo pipefail
export PATH="$HOME/.hermes/node/bin:$HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"

PASS_FILE="$HOME/.hermes/.backup_pass"
GW_DIR="$HOME/.hermes/skills/productivity/google-workspace/scripts"
GW_PY="$HOME/.hermes/hermes-agent/venv/bin/python3"
TMP="$(mktemp -d)"
trap "rm -rf \"$TMP\"" EXIT

fail() {
  printf "Hermes backup FAILED: %s\n\nNo backup this run. Check ~/.local/bin/hermes-backup.sh" "$1" \
    | hermes send --to "discord:#alerts" -s "Hermes Backup Failed" 2>/dev/null
  exit 1
}
gapi() { ( cd "$GW_DIR" && "$GW_PY" google_api.py "$@" ); }

OUT="$TMP/hermes-config.tar.gz"
cd "$HOME" || fail "cannot cd to HOME"

# The list is read whole before anything is made. A list that is missing or cut short makes no backup, never a smaller one.
LIST="$HOME/.hermes/backup.list"
[ -f "$LIST" ] || fail "the list $LIST is missing"
WANTED=() FOLDER="" count="" after=""
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in
    ""|"#"*) continue ;;
  esac
  [ -z "$count" ] || after=1
  case "$line" in
    "folder "*) FOLDER=${line#folder } ;;
    "end "*) count=${line#end } ;;
    *) WANTED+=("$line") ;;
  esac
done < "$LIST"
[ -n "$FOLDER" ] || fail "no 'folder NAME' line in $LIST"
[ ${#WANTED[@]} -gt 0 ] && [ -z "$after" ] && [ "$count" = "${#WANTED[@]}" ] || fail "$LIST is cut short: its last line 'end N' has to count its paths"
present=() missing=()
for p in "${WANTED[@]}"; do
  if [ -e "$p" ]; then present+=("$p"); else missing+=("$p"); fi
done
# Inside a folder above, so tar wouldn't notice it gone; the scripts can't run without it.
[ -e .hermes/state/private.json ] || missing+=(.hermes/state/private.json)

tar czf "$OUT" \
  --exclude="*/__pycache__" --exclude="marvin-cards/venv" --exclude="marvin-cards/.venv" --exclude="*.pyc" \
  "${present[@]}" \
  2>/dev/null || fail "tar failed"
[ -s "$OUT" ] || fail "archive empty/missing"

STAMP="$(date +%Y%m%d-%H%M%S)"

# --- Encrypted -> Google Drive ---
[ -f "$PASS_FILE" ] || fail "passphrase file $PASS_FILE missing"
ENC="$TMP/hermes-config-$STAMP.tar.gz.enc"
openssl enc -aes-256-cbc -pbkdf2 -salt -in "$OUT" -out "$ENC" -pass "file:$PASS_FILE" || fail "openssl encrypt failed"

# More than one folder can have the name: the one with the newest copy is the one. With no copy in any, the first Drive gives.
FOLDERS=$(gapi drive search "name=\"$FOLDER\" and mimeType=\"application/vnd.google-apps.folder\" and trashed=false" --raw-query --max 20 2>/dev/null \
  | "$GW_PY" -c "import sys,json; print(*[f[\"id\"] for f in json.load(sys.stdin)])" 2>/dev/null) \
  || fail "could not search Drive (Google auth broken?)"  # none found is an empty list: only then a new one is made
FOLDER_ID="" newest=""
for id in $FOLDERS; do
  at=$(gapi drive search "\"$id\" in parents and trashed=false" --raw-query --max 100 2>/dev/null \
    | "$GW_PY" -c "import sys,json; print(max((f[\"modifiedTime\"] for f in json.load(sys.stdin) if f[\"name\"].startswith(\"hermes-config-\")), default=\"\"))" 2>/dev/null) \
    || fail "could not look into a Drive folder"  # guessing could put the copy in the old one
  if [ -z "$FOLDER_ID" ] || [[ "$at" > "$newest" ]]; then FOLDER_ID=$id newest=$at; fi
done
if [ -z "$FOLDER_ID" ]; then
  FOLDER_ID=$(gapi drive create-folder "$FOLDER" 2>/dev/null | "$GW_PY" -c "import sys,json; print(json.load(sys.stdin).get(\"id\",\"\"))" 2>/dev/null)
fi
[ -n "$FOLDER_ID" ] || fail "could not resolve/create Drive folder (Google auth broken?)"

gapi drive upload "$ENC" --name "hermes-config-$STAMP.tar.gz.enc" --parent "$FOLDER_ID" 2>/dev/null \
  | grep -q "\"status\": \"uploaded\"" || fail "Drive upload failed (Google auth broken?)"

# Something was missing: the rest is uploaded, but no old copy is removed (one may be the last to hold it).
# Exit 3 tells the backup-age alert, which pushes to the phone.
if [ ${#missing[@]} -gt 0 ]; then
  list="$(printf '  %s\n' "${missing[@]}")"
  printf 'Backed up, but not found:\n%s\n' "$list" >&2
  printf '%s\n' "${missing[@]}" > .hermes/.backup_missing  # the alert names them
  printf 'The backup was made, but these were not found:\n%s\nNo old backup was removed. Put them back, or take them off ~/.hermes/backup.list (and count its "end N" line again).' "$list" \
    | hermes send --to "discord:#alerts" -s "Hermes Backup Incomplete" 2>/dev/null
  exit 3
fi

# Rotate Drive: keep newest 8 of our backups in the folder
gapi drive search "\"$FOLDER_ID\" in parents and trashed=false" --raw-query --max 100 2>/dev/null \
  | "$GW_PY" -c "
import sys,json
a=json.load(sys.stdin)
b=sorted([f for f in a if f[\"name\"].startswith(\"hermes-config-\")], key=lambda f: f[\"modifiedTime\"], reverse=True)
print(\"\n\".join(f[\"id\"] for f in b[8:]))
" 2>/dev/null | while read -r fid; do
    [ -n "$fid" ] && gapi drive delete "$fid" >/dev/null 2>&1
  done

exit 0
