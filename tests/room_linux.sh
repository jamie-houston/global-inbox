#!/bin/bash
# tools/room and room-undo on a made-up Proxmox, thrown away afterwards: Debian 11 with its nft, as on the NUC, a real container in it, and round that a
# made-up Hermes, router, Home Assistant and Mac on one bridge. By hand; needs Docker and the internet, three of them side by side:
#   tests/room_linux.sh          `tests/room_linux.sh whole` for one part (stops, whole, restart); KEEP=yes leaves it there to look at (docker rm -fv room-try-…)
# `pct` is a stand-in (room_pct.py) on real LXC. Not shown: Proxmox's own pct, a restart of the NUC, an Intel chip (this Mac's is another), and a real
# sign-in: the one here is made up, so Claude gets as far as Anthropic's "no". Run it after a change to anything in room/, tools/room*, or room-notes.py.
set -euo pipefail
tries=()
ROOT=$(cd "$(dirname "$0")/.." && pwd) PARTS=(${1:-stops whole restart})
fine() { echo "ok    $1"; }
bad() { echo "WRONG $1"; exit 1; }
has() { [[ $2 == *"$1"* ]] || { echo "$2"; bad "$3"; }; fine "$3"; }
box() { docker exec -i "$BOX" "$@"; }

# As Proxmox's own template: with a mail server and Ubuntu's own test key in it.
docker build -q -t room-try-template - >/dev/null <<'END'
FROM ubuntu:22.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends systemd systemd-sysv dbus iproute2 iputils-ping openssh-server postfix ssl-cert >/dev/null && rm -f /etc/ssh/ssh_host_*
RUN printf '[Unit]\nBefore=ssh.service\n[Service]\nType=oneshot\nExecStart=/usr/bin/ssh-keygen -A\n[Install]\nWantedBy=multi-user.target\n' >/etc/systemd/system/keys.service && systemctl enable keys
END
docker build -q -t room-try-host - >/dev/null <<'END'
FROM debian:11
# Its security archive is half gone; for this the main one will do.
RUN sed -i "/security/d" /etc/apt/sources.list && apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends --allow-downgrades libsystemd0/bullseye libudev1/bullseye lxc nftables iptables iproute2 iputils-ping python3 openssh-client procps uidmap systemd systemd-sysv >/dev/null
END

machine() {  # a made-up Proxmox of its own, for the part $1
BOX=room-try-$$-$1 TMP=$(mktemp -d)
trap '[ -n "${KEEP:-}" ] || docker rm -fv "$BOX" >/dev/null 2>&1; rm -rf "$TMP"' EXIT
docker run -d --name "$BOX" --privileged --cgroupns=private -v /var/lib/lxc room-try-host /sbin/init >/dev/null
for _ in $(seq 50); do box systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break; sleep 0.2; done
C=$(docker create room-try-template); docker export "$C" | box sh -c 'cat >/template.tar'; docker rm "$C" >/dev/null
box sh -c 'cat >/usr/sbin/pct && chmod 755 /usr/sbin/pct' <"$ROOT/tests/room_pct.py"

box bash -s <<'END'
set -e
mkdir -p /etc/pve/nodes/vmx/lxc /etc/pve/nodes/vmx/qemu-server; ln -s nodes/vmx/lxc /etc/pve/lxc
printf 'arch: amd64\nhostname: hermes\nmade-up: 1\n' >/etc/pve/lxc/200.conf
echo 'root:100000:65536' >/etc/subuid; cp /etc/subuid /etc/subgid
printf '#!/bin/sh\necho "local:vztmpl/ubuntu-22.04-standard_22.04-1_amd64.tar.zst 123MB"\n' >/usr/sbin/pveam
printf '#!/bin/sh\necho "Name Type Status Total Used Available"; echo "local-lvm lvmthin active 40000000 10000000 30000000 25.00"\n' >/usr/sbin/pvesm
printf '#!/bin/sh\n' >/usr/sbin/qm; chmod 755 /usr/sbin/pveam /usr/sbin/pvesm /usr/sbin/qm
# The home network
out=$(ip route show default | awk '{print $3}')
ip link add vmbr0 type bridge; ip addr add 192.0.2.21/24 dev vmbr0; ip link set vmbr0 up
at() { ip netns add $1; ip link add v$1 type veth peer name eth0 netns $1; ip link set v$1 master vmbr0 up; ip -n $1 addr add $2/24 dev eth0; ip -n $1 link set eth0 up; ip -n $1 link set lo up; }
at router 192.0.2.254; at hermes 192.0.2.22; at ha 192.0.2.23; at mac 192.0.2.24
ip link add link0 type veth peer name out netns router; ip addr add 172.31.0.1/30 dev link0; ip link set link0 up
ip -n router addr add 172.31.0.2/30 dev out; ip -n router link set out up; ip -n router route add default via 172.31.0.1
ip netns exec router sysctl -qw net.ipv4.ip_forward=1; ip netns exec router iptables -t nat -A POSTROUTING -o out -j MASQUERADE
sysctl -qw net.ipv4.ip_forward=1; iptables -t nat -A POSTROUTING -s 172.31.0.0/30 -o eth0 -j MASQUERADE
ip route add default via $out dev eth0 table 100; ip rule add iif link0 table 100
ip route replace default via 192.0.2.254 dev vmbr0
cat >/listen.py <<'IN'
import socket, sys, threading
def one(p):
    s = socket.socket(); s.setsockopt(1, 2, 1); s.bind(("", p)); s.listen()
    while True: s.accept()[0].close()
for p in sys.argv[1:]: threading.Thread(target=one, args=(int(p),)).start()
IN
ip netns exec router python3 /listen.py 22 53 443 & ip netns exec hermes python3 /listen.py 22 8443 & ip netns exec ha python3 /listen.py 8123 &
ip netns exec mac python3 /listen.py 5000 & python3 /listen.py 22 8006 &
# Hermes: a user with a vault, in which there are things that mustn't go
useradd -m -s /bin/bash hermes
P=/home/hermes/vault/areas/work/making/side-efforts
mkdir -p $P/tea/private $P/tea/.obsidian $P/shed /home/hermes/vault/private /home/hermes/.hermes
echo "Tea: which kettle?" >$P/tea/tea.md; echo "Shed: paint it green" >$P/shed/shed.md
echo secret >/home/hermes/vault/private/diary.md; echo secret >$P/tea/private/x.md; echo secret >$P/tea/Private.md; echo secret >$P/tea/.obsidian/y
ln -s /home/hermes/vault/private $P/tea/out; ln -s ../../../../../../private/diary.md $P/tea/out.md; ln /home/hermes/vault/private/diary.md $P/shed/hard.md
echo "key sk-ant-oat01-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" >$P/shed/key.md
chown -R hermes: /home/hermes
END
docker cp -q "$ROOT/hermes/room-notes.py" "$BOX:/room-notes.py"
KEY=$(notes key)
# What `tools/room` prints on the Mac, also before it is saved in git
sent 192.0.2.25 | sed '1s/MAC_LAN=.*/MAC_LAN=192.0.2.24/' >"$TMP/sent"
before=$(state)
}
hermes() { box ip netns exec hermes setpriv --reuid=hermes --regid=hermes --clear-groups env HOME=/home/hermes PATH=/usr/bin:/bin "$@"; }
notes() { hermes python3 /room-notes.py "$@"; }
proxmox() { box bash -s "$@" 2>&1 || true; }
sent() { ( cd "$TMP" && rm -rf copy && mkdir copy && cp -R "$ROOT/room" "$ROOT/tools" copy/ && cd copy && git init -q && git add room tools && git -c user.name=t -c user.email=t@t commit -qm t && tools/room "$1" 192.0.2.22 192.0.2.23 "$KEY" ); }
state() { box sh -c 'ls /etc/pve/lxc /usr/local/sbin; nft list tables; sha256sum /etc/pve/lxc/200.conf'; }
in_room() { box pct exec 201 -- "$@"; }
builds() { out=$(proxmox <"$TMP/sent"); echo "$out" | sed 's/^/      | /'; has "Still missing: the notes and the sign-in" "$out" "tools/room"; }

stops() {
machine stops
! "$ROOT/tools/room" >/dev/null 2>&1 || bad "it sent something without being told the addresses"
[ "$KEY" = "$(notes key)" ] || bad "the key changes when asked for again"
sent 192.0.2.24 >"$TMP/taken"
has "in use by another device" "$(proxmox <"$TMP/taken")" "an address that is taken: it stops"
box sh -c 'printf "#my own\narch: amd64\nhostname: room\n" >/etc/pve/lxc/201.conf; mkdir /var/lib/lxc/201; cp /etc/pve/lxc/201.conf /mine'
has "didn't make. Nothing was changed" "$(proxmox <"$TMP/sent")" "a container 201 of somebody else's: it stops"
has "isn't one that tools/room made. Nothing" "$(proxmox <"$ROOT/tools/room-undo")" "and so does the undo"
box sh -c 'cmp /mine /etc/pve/lxc/201.conf && rm /etc/pve/lxc/201.conf && mv /var/lib/lxc/201 /gone' || bad "the other's container was touched"
head -c 9000 "$TMP/sent" >"$TMP/cut"
proxmox <"$TMP/cut" >/dev/null
[ "$(state)" = "$before" ] || bad "after those stops something is different"
fine "after those, and one that arrived cut off, nothing is different"

box sh -c 'mv /usr/sbin/nft /usr/sbin/nft.real; printf "#!/bin/sh\nexit 1\n" >/usr/sbin/nft; chmod 755 /usr/sbin/nft'
has "It didn't get to the end" "$(proxmox <"$TMP/sent")" "without walls it makes no container"
box test ! -e /etc/pve/lxc/201.conf || bad "there is a container without walls"
box mv /usr/sbin/nft.real /usr/sbin/nft
has "DONE" "$(proxmox <"$ROOT/tools/room-undo")" "the undo after a stop halfway"
[ "$(state)" = "$before" ] || bad "it left something behind"
}

whole() {
machine whole
builds
has "of 14 doors" "$out" "its walls were tried on every door that answers"
box grep -q "onboot: 1" /etc/pve/lxc/201.conf || bad "it doesn't start by itself"

# Notes
has "2 notes are in the room" "$(box pct exec 201 -- cat /etc/ssh/ssh_host_ed25519_key.pub | notes on 192.0.2.25 2>&1 || true)" "Hermes sends the notes"
has "Tea" "$(in_room cat /srv/notes/now/side-efforts/tea/tea.md)" "they are there"
! in_room grep -rl secret /srv/notes || bad "something private went along"
fine "nothing private went along, by name, by link or by a second name"
hermes sh -c 'echo "Tea: the blue one" >~/vault/areas/work/making/side-efforts/tea/tea.md; rm ~/vault/areas/work/making/side-efforts/shed/shed.md'
notes; in_room test ! -e /srv/notes/now/side-efforts/shed || bad "a note that went is still there"
has "blue" "$(in_room cat /srv/notes/now/side-efforts/tea/tea.md)" "a change goes along, and so does a note that went"
SSH=(ssh -F none -i /home/hermes/.ssh/room_notes -o UserKnownHostsFile=/home/hermes/.ssh/room_known_hosts -o HostKeyAlias=room -o BatchMode=yes)
has "only hands in notes" "$(hermes "${SSH[@]}" notes@192.0.2.25 id 2>&1 || true)" "with that key nothing else runs"
has "denied" "$(hermes "${SSH[@]}" root@192.0.2.25 have 2>&1 || true)" "nor as root"
! box timeout 4 bash -c ': </dev/tcp/192.0.2.25/22' 2>/dev/null || bad "Proxmox gets in by ssh"
! box ip netns exec mac timeout 4 bash -c ': </dev/tcp/192.0.2.25/22' 2>/dev/null || bad "the Mac gets in by ssh"
fine "nobody else gets to its ssh"

# The sign-in, made up
token=sk-ant-oat01-$(printf 'a%.0s' $(seq 95))
signs() { box python3 -c '
import os, pty, sys, time
pid, fd = pty.fork()
if not pid: os.execvp("pct", ["pct", "exec", "201", "--", "/usr/local/sbin/room-sign-in"])
time.sleep(2); os.write(fd, sys.argv[1].encode() + b"\r"); got = b""
try:
    while c := os.read(fd, 999): got += c
except OSError: pass
print(got.decode())' "$1"; }
has "isn't a whole sign-in" "$(signs sk-ant-oat01-short)" "half a sign-in is refused"
out=$(signs "${token:0:60}"$'\r'"${token:60}")
has "Saved." "$out" "one in two lines is taken"
[[ $out != *aaaa* ]] || bad "it shows the sign-in"
[ "$(in_room cat /etc/room/sign-in)" = "$token" ] || bad "it isn't saved whole"
notes; has "$(date +%Y)" "$(hermes sh -c 'cat ~/.hermes/state/room.json')" "Hermes knows the day of the sign-in"
! hermes grep -q sk-ant /home/hermes/.hermes/state/room.json || bad "and more than the day"

out=$(proxmox <"$TMP/sent"); echo "$out" | sed 's/^/      | /'
has "there already" "$out" "tools/room again"
has "ok    no key but the sign-in" "$out" "it finds no other key"
has "ok    nothing is called private" "$out" "and nothing private"
has "ok    its tools are only Glob, Grep, Read" "$out" "Claude starts with reading only"
has "authenticat" "$(tr A-Z a-z <<<"$out")" "and gets as far as Anthropic, which refuses the made-up sign-in"
has "didn't go as it should" "$out" "and it says so"

in_room mv /usr/bin/claude /usr/bin/claude.real
in_room sh -c 'cat >/usr/bin/claude && chmod 755 /usr/bin/claude' <<'IN'
#!/bin/sh
echo '{"type":"system","subtype":"init","tools":["Glob","Grep","Read"],"mcp_servers":[],"apiKeySource":"none"}'
echo "{\"type\":\"result\",\"result\":\"4. $(cat /etc/room/try)\"}"
IN
out=$(in_room /usr/local/sbin/room-check try 2>&1 || true)
has "WRONG it can't read outside its notes" "$out" "a Claude that can read outside its notes is found"
[ "$(grep -c WRONG <<<"$out")" = 1 ] || bad "and something else with it: $out"
in_room test ! -e /etc/room/try || bad "the file it was tried with is still there"
in_room mv /usr/bin/claude.real /usr/bin/claude

in_room sh -c 'echo "x ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" >/srv/stray'
has "/srv/stray" "$(proxmox <"$TMP/sent")" "a stray key in the room is found"
in_room rm /srv/stray
has "DONE" "$(notes off)" "Hermes stops sending"
notes || bad "the job says something without a room"
box sh -c '! ls /home/hermes/.ssh | grep room' || bad "a key is left on Hermes"
}

restart() {
machine restart
builds
# A restart: the hook puts the walls up, and without it there is no room
box pct stop 201; box nft delete table bridge room; box pct start 201
has "bridge room" "$(box nft list tables)" "after a restart the walls are there before the room is"
box pct stop 201; box sh -c 'cp -p /usr/local/sbin/room-wall /kept; printf "#!/bin/sh\n# Made by tools/room (global-inbox story 73)\nexit 1\n" >/usr/local/sbin/room-wall'
! box pct start 201 >/dev/null 2>&1 || bad "it starts without its walls"
fine "if the walls can't be put up, it doesn't start"
box cp -p /kept /usr/local/sbin/room-wall

# Holes for one device: the walls are tried, not believed (its ARP question is a wall of its own)
python3 - "$TMP/sent" "$TMP/hole" <<'IN'
import base64, re, sys
s = open(sys.argv[1]).read()
old = re.search(r"^F_WALL=(\S+)$", s, re.M).group(1)
wall = base64.b64decode(old).decode().replace(" arp daddr ip { $HERMES, $ROUTER }", "").replace("    ip daddr 1.1.1.1 udp dport 53 accept\n", "    ip daddr 192.0.2.23 accept\n    ip daddr 1.1.1.1 udp dport 53 accept\n", 1).replace("    ip saddr 1.1.1.1 udp", "    ip saddr 192.0.2.23 accept\n    ip saddr 1.1.1.1 udp", 1)
open(sys.argv[2], "w").write(s.replace(old, base64.b64encode(wall.encode()).decode()))
IN
out=$(proxmox <"$TMP/hole")
has "192.0.2.23:8123" "$out" "a hole in the walls is found"
has "status: stopped" "$(box pct status 201)" "and the room is off"
box grep -q "onboot: 0" /etc/pve/lxc/201.conf || bad "but would start with the machine"

has "DONE" "$(proxmox <"$ROOT/tools/room-undo")" "room-undo"
[ "$(state)" = "$before" ] || { state; bad "it left something behind"; }
fine "everything is as it was before"
has "There is no room" "$(proxmox <"$ROOT/tools/room-undo")" "the undo again"
}

for part in "${PARTS[@]}"; do ($part) > >(sed "s/^/$part: /") 2>&1 & tries+=($!); done
wrong=""
for t in "${tries[@]}"; do wait "$t" || wrong=yes; done
[ -z "$wrong" ] || bad "something above"
echo "ALL AS IT SHOULD BE"
