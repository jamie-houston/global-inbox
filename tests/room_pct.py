#!/usr/bin/python3 -I
"""A stand-in for Proxmox's `pct`, for tests/room_linux.sh: the few commands tools/room uses, on real LXC. The settings file is where Proxmox has it and
looks as it does there, the lxc.* lines in it are handed to LXC, and the network card has the same name, so the walls and the hook are tried for real."""
import os
import re
import shutil
import subprocess
import sys

CONF, WORK, KEYS = "/etc/pve/lxc", "/var/lib/lxc", ("hostname", "unprivileged", "features", "cores", "memory", "swap", "rootfs", "net0", "nameserver", "searchdomain", "onboot")


def sh(*argv, **k):
    return subprocess.run(argv, check=k.pop("check", True), **k)


def read(n):
    try:
        with open(f"{CONF}/{n}.conf") as f:
            return f.read()
    except OSError:
        sys.exit(f"Configuration file 'nodes/vmx/lxc/{n}.conf' does not exist")


def value(conf, key):
    return next((l.split(": ", 1)[1] for l in conf.splitlines() if l.startswith(f"{key}: ")), "")


def running(n):
    return "RUNNING" in subprocess.run(["lxc-info", "-n", n, "-s"], capture_output=True, text=True).stdout


def options(args):
    return {args[i][2:]: args[i + 1] for i in range(0, len(args), 2)}


def write(n, conf):
    with open(f"{CONF}/{n}.conf", "w") as f:
        f.write(conf)


def make_rootfs(n):
    root = f"{WORK}/{n}/rootfs"
    os.makedirs(root)
    sh("tar", "-C", root, "--numeric-owner", "-xpf", "/template.tar")
    for top, folders, files in os.walk(root):  # unprivileged: its root is nobody here
        for name in ["."] + folders + files:
            path = os.path.join(top, name)
            s = os.lstat(path)
            if s.st_uid < 100000:
                os.lchown(path, s.st_uid + 100000, s.st_gid + 100000)
                if not os.path.islink(path):
                    os.chmod(path, s.st_mode & 0o7777)


def start(n):
    conf = read(n)
    net = dict(p.split("=", 1) for p in value(conf, "net0").split(","))
    lines = [f"lxc.uts.name = {value(conf, 'hostname')}", f"lxc.rootfs.path = dir:{WORK}/{n}/rootfs", "lxc.include = /usr/share/lxc/config/common.conf",
             "lxc.include = /usr/share/lxc/config/userns.conf", "lxc.idmap = u 0 100000 65536", "lxc.idmap = g 0 100000 65536", "lxc.apparmor.profile = unconfined",
             "lxc.mount.auto = proc:mixed sys:mixed cgroup:rw:force", "lxc.net.0.type = veth", f"lxc.net.0.link = {net['bridge']}", f"lxc.net.0.veth.pair = veth{n}i0", "lxc.net.0.name = eth0",
             f"lxc.net.0.hwaddr = {net['hwaddr']}", f"lxc.net.0.ipv4.address = {net['ip']}", f"lxc.net.0.ipv4.gateway = {net['gw']}", "lxc.net.0.flags = up", "lxc.init.cmd = /sbin/init"]
    lines += [re.sub(r"^(lxc\.[a-z0-9_.-]+): ", r"\1 = ", l) for l in conf.splitlines() if l.startswith("lxc.")]
    with open(f"{WORK}/{n}/config", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(f"{WORK}/{n}/rootfs/etc/resolv.conf", "w") as f:
        f.write(f"nameserver {value(conf, 'nameserver')}\n")
    if subprocess.run(["lxc-start", "-n", n, "-d", "-o", "/tmp/lxc.log", "-l", "INFO"]).returncode:
        sys.exit(f"startup for container '{n}' failed")


what, *args = sys.argv[1:]
if what == "list":
    print("VMID       Status     Lock         Name")
    for f in sorted(os.listdir(CONF)):
        n = f.split(".")[0]
        print(f"{n:10} {'running' if running(n) or value(read(n), 'made-up') else 'stopped':10} {'':12} {value(read(n), 'hostname')}")
elif what == "create":
    n, o = args[0], options(args[2:])
    if os.path.exists(f"{CONF}/{n}.conf"):
        sys.exit(f"CT {n} already exists on node 'vmx'")
    write(n, f"#{o['description']}\narch: amd64\n" + "".join(f"{k}: {o[k]}\n" for k in KEYS if k in o))
    make_rootfs(n)
elif what == "config":
    conf = read(args[0])
    print("".join(l + "\n" for l in conf.splitlines() if not l.startswith("#")) + "description: " + "%0A".join(l[1:] for l in conf.splitlines() if l.startswith("#")) + "%0A")
elif what == "set":
    conf = read(args[0])
    for k, v in options(args[1:]).items():
        conf = re.sub(rf"(?m)^{k}: .*\n", "", conf).replace("arch: ", f"{k}: {v}\narch: ", 1)
    write(args[0], conf)
elif what == "status":
    read(args[0])
    print("status:", "running" if running(args[0]) else "stopped")
elif what == "start":
    start(args[0])
elif what == "stop":
    read(args[0])
    sh("lxc-stop", "-k", "-n", args[0])
elif what == "destroy":
    read(args[0])
    if running(args[0]):
        sys.exit("container is running")
    shutil.rmtree(f"{WORK}/{args[0]}")
    os.unlink(f"{CONF}/{args[0]}.conf")
elif what == "exec":
    os.execvp("lxc-attach", ["lxc-attach", "-n", args[0], "--clear-env", "--set-var", "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "--set-var", "HOME=/root", "--", *args[2:]])
else:
    sys.exit(f"pct: no {what} here")
