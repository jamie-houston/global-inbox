#!/usr/bin/env python3
"""Read-only Home Assistant entity audit. Prints a markdown report to stdout.

Runs on Hermes (needs HA_TOKEN from ~/.hermes/.env in the environment).
Changes nothing in HA. Usage:
  set -a; . ~/.hermes/.env; set +a
  ~/.hermes/hermes-agent/venv/bin/python ha-entity-audit.py > REPORT.md   (a note in the vault)
"""
import asyncio, collections, datetime, os, sys
import aiohttp

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402

HA = private_settings.need("home_assistant_url").replace("http", "ws", 1) + "/api/websocket"
CAP = 40  # max rows listed per section


async def fetch():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect(HA, max_msg_size=0) as ws:
            await ws.receive_json()
            await ws.send_json({"type": "auth", "access_token": os.environ["HA_TOKEN"]})
            assert (await ws.receive_json())["type"] == "auth_ok"
            n = 0

            async def call(msg):
                nonlocal n
                n += 1
                await ws.send_json({"id": n, **msg})
                while True:
                    r = await ws.receive_json()
                    if r.get("id") == n and r.get("type") == "result":
                        return r["result"]

            return {
                "ents": await call({"type": "config/entity_registry/list"}),
                "devs": await call({"type": "config/device_registry/list"}),
                "areas": await call({"type": "config/area_registry/list"}),
                "entries": await call({"type": "config_entries/get"}),
                "states": await call({"type": "get_states"}),
                "issues": (await call({"type": "repairs/list_issues"}))["issues"],
                "config": await call({"type": "get_config"}),
            }


def table(rows, head):
    if not rows:
        return "_none_\n"
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows[:CAP]:
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in r) + " |")
    if len(rows) > CAP:
        out.append(f"\n_…and {len(rows) - CAP} more_")
    return "\n".join(out) + "\n"


def main():
    d = asyncio.run(fetch())
    st = {s["entity_id"]: s for s in d["states"]}
    devs = {x["id"]: x for x in d["devs"]}
    entries = {e["entry_id"]: e for e in d["entries"]}
    areas = {a["area_id"]: a["name"] for a in d["areas"]}
    reg = {e["entity_id"]: e for e in d["ents"]}

    def dev_name(did):
        x = devs.get(did) or {}
        return x.get("name_by_user") or x.get("name") or "(no device)"

    def ent_entry(e):
        return entries.get(e.get("config_entry_id")) or {}

    out = []
    p = out.append
    p("---\ntype: resource\narea: home\n---\n")
    p("# Home Assistant entity audit\n")
    p(f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M} by `ha-entity-audit.py` (read-only). "
      f"HA {d['config'].get('version')}. Note: `last_changed` resets on every HA restart, so "
      "'unavailable since' only means since the last restart.\n")

    unavail = [s for s in d["states"] if s["state"] == "unavailable"]
    p(f"**{len(d['states'])} states · {len(d['ents'])} registry entries · "
      f"{len(unavail)} unavailable · {len(d['issues'])} repair issues**\n")

    # A. Broken integrations
    p("## A. Integrations that are not loaded\n")
    p("Fix by re-auth / reconfigure, or remove the integration if it's dead. Entity counts show the blast radius.\n")
    rows = []
    for e in d["entries"]:
        if e["state"] != "loaded" and e.get("source") != "ignore" and not e.get("disabled_by"):
            ents = [r for r in d["ents"] if r.get("config_entry_id") == e["entry_id"]]
            rows.append((e["domain"], e["title"], e["state"], (e.get("reason") or "")[:80], len(ents)))
    rows.sort(key=lambda r: -r[4])
    p(table(rows, ["Integration", "Title", "State", "Reason", "Entities"]))
    broken_ids = {e["entry_id"] for e in d["entries"] if e["state"] != "loaded"}

    # B. Unavailable devices on loaded integrations
    p("## B. Unavailable entities on loaded integrations, by device\n")
    p("Likely dead, offline, powered-off or unpaired devices. Decide: fix hardware, or remove the device.\n")
    byd = collections.defaultdict(lambda: [0, 0, ""])
    for s in unavail:
        e = reg.get(s["entity_id"])
        if not e or e.get("config_entry_id") in broken_ids or e.get("disabled_by"):
            continue
        k = (e.get("platform"), dev_name(e.get("device_id")), areas.get(e.get("area_id") or (devs.get(e.get("device_id")) or {}).get("area_id"), "—"))
        byd[k][0] += 1
    for (plat, dn, area), v in byd.items():
        total = sum(1 for e in d["ents"] if dev_name(e.get("device_id")) == dn and e.get("platform") == plat)
        v[1] = total
    rows = sorted(((k[0], k[1], k[2], v[0], v[1]) for k, v in byd.items()), key=lambda r: (-r[3], r[0]))
    p(table(rows, ["Integration", "Device", "Area", "Unavailable", "Of total"]))

    # C. Orphans: states restored / registry entries with no state
    p("## C. Registry entries with no live state (orphans)\n")
    p("Entity exists in the registry but its integration no longer provides it. Usually safe to remove.\n")
    orphans = [e for e in d["ents"] if e["entity_id"] not in st and not e.get("disabled_by")]
    c = collections.Counter(e.get("platform") for e in orphans)
    p(table(sorted(((k, v) for k, v in c.items()), key=lambda r: -r[1]), ["Integration", "Orphaned entities"]))
    restored = [s for s in d["states"] if s["attributes"].get("restored")]
    p(f"\n_Plus {len(restored)} entities in 'restored' state (registry knows them, integration hasn't provided them)._\n")

    # D. Disabled
    p("## D. Disabled entities\n")
    dis = [e for e in d["ents"] if e.get("disabled_by")]
    c = collections.Counter((e.get("platform"), e.get("disabled_by")) for e in dis)
    p(table(sorted(((k[0], k[1], v) for k, v in c.items()), key=lambda r: -r[2]), ["Integration", "Disabled by", "Count"]))

    # E. No area
    p("## E. Entities with no area (device or entity)\n")
    p("Excludes disabled/hidden, config/diagnostic entities, and `mobile_app`. Assign an area or ignore.\n")
    noarea = []
    for e in d["ents"]:
        if e.get("disabled_by") or e.get("hidden_by") or e.get("entity_category") or e.get("platform") == "mobile_app":
            continue
        dev = devs.get(e.get("device_id")) or {}
        if not (e.get("area_id") or dev.get("area_id")):
            noarea.append(e)
    c = collections.Counter(e.get("platform") for e in noarea)
    p(table(sorted(((k, v) for k, v in c.items()), key=lambda r: -r[1]), ["Integration", "Entities without area"]))

    # F. Duplicate-suffix entity ids
    p("## F. Entity IDs ending in `_2`, `_3`… (usually duplicates from re-adding a device)\n")
    import re
    dup = [e for e in d["ents"] if re.search(r"_\d+$", e["entity_id"]) and not e.get("disabled_by")]
    rows = [(e["entity_id"], e.get("platform"), st.get(e["entity_id"], {}).get("state", "(no state)")) for e in dup]
    rows.sort(key=lambda r: (r[2] != "unavailable" and r[2] != "(no state)", r[0]))
    p(table(rows, ["Entity", "Integration", "State"]))

    # G. States with no registry entry
    p("## G. States with no registry entry (YAML/template entities, can't be managed in the UI)\n")
    noreg = [s["entity_id"] for s in d["states"] if s["entity_id"] not in reg]
    c = collections.Counter(x.split(".")[0] for x in noreg)
    p(table(sorted(c.items(), key=lambda r: -r[1]), ["Domain", "Count"]))

    # H. Repairs
    p("## H. Repair issues\n")
    rows = [(i["domain"], i["issue_id"][:70], i.get("severity")) for i in d["issues"]]
    p(table(sorted(rows), ["Domain", "Issue", "Severity"]))

    print("\n".join(out))


if __name__ == "__main__":
    main()
