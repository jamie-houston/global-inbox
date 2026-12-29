"""The cost part of the Sunday check-in's facts (global-inbox). Reads what `cost-facts` wrote on the Mac
(`_hermes/logs/cost/trend.jsonl`, carried here by Syncthing) and says what the week was, in a few lines. No model, no network.

Two rules the check-in obeys (decisions 5 and 6): at most one cost proposal a week, and never a plan or model change on a
unusual week's numbers. A proposal is a card with its evidence (tokens x calls, expected saving), not an edit."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402

# the cost review's baseline: first-call tokens of a Mac lane and of Hermes's orchestrator
BASELINE = {"lane": (42_000, 44_000), "orchestrator": (66_000, 68_000)}
LANES = ("plan", "impl", "review", "deploy", "docs", "publish", "task", "unattended")


def rows(path):
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def growers(now, before, limit=3):
    """The start-up parts that grew most, in tokens, between two weeks: [(kind, part, was, is)]."""
    out = []
    for kind, k in (now.get("by_kind") or {}).items():
        if kind not in (before.get("by_kind") or {}):
            continue  # a kind with no week before it has nothing to grow from
        was = ((before.get("by_kind") or {}).get(kind) or {}).get("parts") or {}
        for part, size in (k.get("parts") or {}).items():
            if size - was.get(part, 0) >= 200:
                out.append((size - was.get(part, 0), kind, part, was.get(part), size))
    return [(kind, part, was, size) for _, kind, part, was, size in sorted(out, reverse=True)[:limit]]


def lane_first(row):
    """Median first-call tokens over the week's lane sessions (the middle of the kinds' medians, weighted by sessions)."""
    pairs = [(k["first_median"], k["sessions"]) for kind, k in (row.get("by_kind") or {}).items() if kind in LANES and k.get("first_median")]
    if not pairs:
        return None
    expanded = sorted(m for m, n in pairs for _ in range(n))
    return expanded[len(expanded) // 2]


# The comparison starts with the week of `cost_compare_from` (earlier weeks can't be compared). Without the setting there is no cost part.
FROM = private_settings.get("cost_compare_from")
BASELINE_WEEK_END = FROM and (date.fromisoformat(FROM) + timedelta(days=6)).isoformat()
# What a token left in context costs per call: the cache-read price of an Opus-class model, $0.50 per million. An estimate, said so in the output.
READ_PER_TOKEN = 0.50 / 1_000_000
WRITE_PER_TOKEN = 6.25 / 1_000_000  # a 5-minute cache write on an Opus-class model: 1.25 x $5 per million
OPUS_TO_SONNET = 0.40  # Sonnet's list price is 40% under Opus's
TRIMMABLE = ("CLAUDE.md", "skill list", "MCP instructions", "agent list", "memory", "tools:")
BLOAT_TOKENS = 2_000  # a start-up part this big is real context bloat, however few cents it saves; smaller ones need $0.50 a day


def setup_trims(now, limit=3):
    """Level 1, how a session is set up: start-up parts big enough to trim. [(saving a day, kind, part, tokens, per session, sessions a day)]"""
    out = []
    for kind, k in (now.get("by_kind") or {}).items():
        if not k.get("sessions") or not k.get("calls"):
            continue
        per_day = k["sessions"] / 7
        calls = k["calls"] / k["sessions"]
        for part, tokens in (k.get("parts") or {}).items():
            if not part.startswith(TRIMMABLE):
                continue
            per_session = tokens * calls * READ_PER_TOKEN
            if tokens >= BLOAT_TOKENS or per_session * per_day >= 0.50:
                out.append((per_session * per_day, kind, part, tokens, per_session, per_day))
    return sorted(out, reverse=True)[:limit]


def habits(now):
    """Level 2, how sessions are run: model choice, sessions left running past 200k, cache re-written after idle. Lines of text."""
    out = []
    n = now.get("sessions") or 0
    opus = sum(v for m, v in (now.get("by_model") or {}).items() if m.startswith("claude-opus"))
    if n and opus:
        per_session = opus * OPUS_TO_SONNET / n
        out.append(f"- model choice: Opus took ${opus:,.2f} of the week. If routine work (edits, lookups, a filed lane) ran on Sonnet instead, the ceiling is "
                   f"${per_session:.2f} per session x {n / 7:.1f} sessions a day = ${per_session * n / 7:.2f} a day")
    over = len(now.get("over_200k") or [])
    if over and n:
        out.append(f"- {over} of {n} sessions grew past 200k of context: a fresh session or an earlier /compact keeps each call's re-read small")
    if now.get("rewrites"):
        per_session = now["rewrite_tokens"] * WRITE_PER_TOKEN / n if n else 0
        out.append(f"- idle gaps: the cache was re-written {now['rewrites']} times ({now['rewrite_tokens']:,} tokens): about ${per_session:.2f} per session x {n / 7:.1f} sessions a day "
                   f"= ${per_session * n / 7:.2f} a day. Finish or close a session before a long break")
    return out


def section(trend, week_end):
    """Lines for the facts file, or [] when there is no baseline week yet. `week_end` is the Sunday this check-in is for (YYYY-MM-DD)."""
    done = [r for r in trend if FROM and BASELINE_WEEK_END <= r["week_end"] <= week_end]
    if not done:
        return []
    now = done[-1]
    before = done[-2] if len(done) > 1 else {}
    out = [f"## Claude cost (cost-facts, week ending {now['week_end']}; compared from the week of {FROM} only)",
           f"- list price ${now['total']:,.2f} over {now['sessions']} sessions, {now['calls']:,} calls. How much was used does not matter here: "
           "the recommendations below are about how sessions are set up and run"
           + (" (an unusual week: no plan or limit change from it)" if now.get("sprint") else ""),
           f"- Pro, estimated: busiest five hours ${now['busiest_5h']:,.2f} against a ~${now['pro_week']:.0f} Pro week. An estimate, not Pro's own numbers"]
    first = lane_first(now)
    if first:
        low, high = BASELINE["lane"]
        out.append(f"- Mac lane first call: median {first:,} tokens (review baseline {low:,}–{high:,} on {BASELINE_WEEK_END})"
                   + (f"; last week {lane_first(before):,}" if lane_first(before) else ""))
        if lane_first(before) and first > lane_first(before) * 1.10:
            out.append("  - it rose more than 10% since last week: if a trim was approved, it did not hold; propose undoing it or finding what grew")
    out.append("### Level 1: setup (CLAUDE.md size, skill list, MCP servers, memory)")
    trims = setup_trims(now)
    out += [f"- {kind}: {part}, {tokens:,} tokens at every start. Saving ${per_session:.2f} per session x {per_day:.1f} sessions a day = ${day:.2f} a day"
            for day, kind, part, tokens, per_session, per_day in trims] or ["- nothing big enough to trim"]
    grown = growers(now, before)
    if grown:
        out.append("- grew since last week: " + "; ".join(f"{k}: {p} {w or 0:,} -> {s:,} tok" for k, p, w, s in grown))
    out.append("### Level 2: session habits")
    out += habits(now) or ["- nothing to say"]
    out.append("- (every saving is an estimate: tokens left in context x calls per session x $0.50 per million re-read)")
    out.append("- RULES: at most ONE proposal in this check-in, as a card, the one with the largest saving a day. State its saving as money per session x sessions a day. "
               "Skip a saving of pennies unless it cuts real context bloat. Never propose a plan, model-plan or limit change from an unusual week. "
               "Jobs' OpenRouter spend is in the alerts, not here.")
    return out
