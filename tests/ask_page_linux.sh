#!/bin/bash
# tools/ask-walls, ask-page and ask-page-undo on a real Linux: Ubuntu 22.04 with its systemd 249, as on Hermes, thrown away afterwards. By hand; needs Docker:
#   tests/ask_page_linux.sh
# Only Tailscale is a stand-in (this has no network but Docker's), and all in it is made up. It shows that systemd builds the walls, that a missing one
# keeps the page off (each tried in a machine of its own, side by side), and that an answer gets from the page to `gi`. Not shown: that Hermes's own container allows the same; ask-walls says that there.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd) BOX=ask-page-try-$$ TMP=$(mktemp -d)
docker build -q -t ask-page-try - >/dev/null <<'END'
FROM ubuntu:22.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends systemd systemd-sysv dbus python3 curl >/dev/null
CMD ["/sbin/init"]
END
# Docker's kernel gives each new network a set of tunnels, which Hermes's doesn't. This holds until Docker stops.
docker run --rm --privileged --net=host ask-page-try sysctl -qw net.core.fb_tunnels_only_for_init_net=2
box() { docker exec -i "$BOX" "$@"; }
fine() { echo "ok    $1"; }
bad() { echo "WRONG $1"; exit 1; }
has() { [[ $2 == *"$1"* ]] || { echo "$2"; bad "$3"; }; fine "$3"; }
"$ROOT/tools/ask-page" /for-sam >"$TMP/sent"

machine() {  # a new one, NAME its name
  BOX=$BOX-$1
  trap 'docker rm -f $BOX >/dev/null 2>&1' EXIT
  docker run -d --name "$BOX" --privileged --cgroupns=private ask-page-try >/dev/null
  for _ in $(seq 50); do box systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break; sleep 0.2; done
  box bash -s <"$TMP/made-up"
}

# Tailscale: keeps its addresses in a file, as test_ask_page_root.py's does. The socket file of the real one is there too, for the walls to hide.
cat >"$TMP/made-up" <<'END'
cat >/usr/bin/tailscale <<'IN'
#!/usr/bin/python3
import json, sys
args, at = sys.argv[1:], "server.example:443"
d = json.load(open("/etc/serve.json"))
if args == ["serve", "status", "--json"]: sys.exit(print(json.dumps(d)))
mount = next(a.split("=")[1] for a in args if a.startswith("--set-path="))
if args[-1] == "off": del d["Web"][at]["Handlers"][mount]
else: d["Web"][at]["Handlers"][mount] = {"Proxy": args[-1]}
json.dump(d, open("/etc/serve.json", "w"))
IN
chmod 755 /usr/bin/tailscale
echo '{"TCP": {"443": {"HTTPS": true}}, "Web": {"server.example:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:1"}}}}, "AllowFunnel": {"server.example:443": true}}' >/etc/serve.json
cp /etc/serve.json /etc/serve.was
useradd -m -s /bin/bash hermes; useradd -m -s /bin/bash gi; chmod 700 /home/gi
runuser -u gi -- sh -c 'mkdir -p ~/.config/gi ~/.local/share/gi/adapters && touch ~/.local/share/gi/adapters/ask_folder.py' HOME=/home/gi
mkdir -p /run/tailscale
systemd-run -q --unit=other python3 -c 'import os, socket; s = socket.socket(socket.AF_UNIX); s.bind("/run/tailscale/tailscaled.sock"); os.chmod("/run/tailscale/tailscaled.sock", 0o666); s.listen(); [s.accept() for _ in iter(int, 1)]'
END

without() {  # a wall, as ask-walls writes it
  machine "$1"
  sed "s|$2||" "$TMP/sent" >"$TMP/$1"
  ! cmp -s "$TMP/sent" "$TMP/$1" || bad "$2 isn't in it"
  has "The page is off and has no address" "$(box bash -s <"$TMP/$1" 2>&1 || true)" "without $2 the page stays off"
  box python3 -c 'import json; assert json.load(open("/etc/serve.json")) == json.load(open("/etc/serve.was"))' || bad "its path is open"
}

whole() {
machine whole
has "ALL SHUT" "$(box bash -s <"$ROOT/tools/ask-walls" 2>&1 || true)" "ask-walls: every wall is shut"
has "DONE" "$(box bash -s <"$TMP/sent" 2>&1 || true)" "ask-page"
has "NRestarts=0" "$(box systemctl show -p NRestarts ask)" "it started at the first try"
has "DONE" "$(box bash -s <"$TMP/sent" 2>&1 || true)" "ask-page again"
box runuser -u gi -- sh -c 'cd /var/lib/ask/in && umask 022 && printf made-up | sha256sum | cut -c1-64 >key && echo "{\"questions\": [{\"id\": \"q1\", \"title\": \"Tea?\", \"choices\": [\"Yes\"]}]}" >questions.json'
page() { box curl -s --unix-socket /run/ask/ask.sock -H "X-Ask-Key: $1" "${@:3}" "http://localhost$2"; }
has "Tea?" "$(page made-up /mine)" "with the key it shows the questions"
has "doesn't work" "$(page wrong /mine)" "without it nothing"
has '"v": 1' "$(page made-up /keep -d '{"id": "q1", "v": 0, "choice": "Yes", "words": "please", "drop": [], "send": true}')" "it keeps an answer"
has "please" "$(box runuser -u gi -- cat /var/lib/ask/out/answers.json)" "gi reads it"
name=$(printf 'a%.0s' $(seq 32))
printf '\xff\xd8\xffmade up' | box curl -s --unix-socket /run/ask/ask.sock -H "X-Ask-Key: made-up" --data-binary @- "http://localhost/picture/q1/$name/1" >/dev/null
has "made up" "$(box runuser -u gi -- cat "/var/lib/ask/out/pictures/$name.jpg" | LC_ALL=C tr -d '\377\330')" "and a picture"
# Whoever broke in puts a link to a socket that only root may open in the place of the page's own. Tailscale would follow it.
box nsenter -t "$(box systemctl show -p MainPID --value ask)" -m -n setpriv --reuid=ask --regid=ask --clear-groups --no-new-privs --bounding-set=-all \
  sh -c 'mv /tmp/ask/ask.sock /tmp/ask/old; ln -s /run/systemd/private /tmp/ask/ask.sock' 2>/dev/null || true
box sh -c '[ -S /run/ask/ask.sock ] && [ ! -L /run/ask/ask.sock ] && [ "$(stat -c "%U %a" /run/ask)" = "root 700" ]' || bad "the page can put another socket in the place of its own"
fine "the page can't put another socket in the place of its own"
! box runuser -u hermes -- cat /var/lib/ask/out/answers.json 2>/dev/null || bad "hermes reads it"
fine "hermes can't"
box systemctl kill -s KILL ask
for _ in $(seq 40); do page made-up /mine 2>/dev/null | grep -q please && break; sleep 0.5; done
has "please" "$(page made-up /mine)" "it comes back by itself after a crash, with the answer"
has "DONE" "$(box bash -s <"$ROOT/tools/ask-page-undo" 2>&1 || true)" "ask-page-undo"
has "please" "$(box cat /var/lib/ask/out/answers.json)" "the answer is still there"
has "inactive" "$(box systemctl is-active ask || true)" "the page is off"
has "DONE" "$(box bash -s <"$ROOT/tools/ask-page-undo" 2>&1 || true)" "the undo again"
has "DONE" "$(box bash -s <"$TMP/sent" 2>&1 || true)" "and on again"
box sh -c 'mv /etc/systemd/system/ask.service /root/ && systemctl daemon-reload'
has "DONE" "$(box bash -s <"$ROOT/tools/ask-page-undo" 2>&1 || true)" "the undo when the unit is gone and still runs"
has "inactive" "$(box systemctl is-active ask || true)" "it runs no more"
has "DONE" "$(box bash -s <"$TMP/sent" 2>&1 || true)" "and on again after that"
{ echo 'bash -s <<"SENT" 2>/dev/null | head -n 3 >/dev/null'; cat "$TMP/sent"; echo SENT; } | box bash -s
box python3 -c 'import json; assert json.load(open("/etc/serve.json")) == json.load(open("/etc/serve.was"))' || bad "with the connection cut its path stayed open"
has "inactive" "$(box systemctl is-active ask || true)" "with the connection cut before the last lines it is off again"
}

(whole) & tries=($!)
n=0
for wall in PrivateNetwork=yes InaccessiblePaths=/run ProtectProc=invisible MemoryMax=300M SystemCallFilter=@system-service MemoryDenyWriteExecute=yes; do
  n=$((n + 1))
  (without "$n" "$wall") & tries+=($!)
done
wrong=""
for t in "${tries[@]}"; do wait "$t" || wrong=yes; done
rm -r "$TMP"
[ -z "$wrong" ] || bad "something above"
echo "ALL AS IT SHOULD BE"
