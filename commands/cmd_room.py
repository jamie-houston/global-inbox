"""The room: how full the five hours and a topic's room are, looking around before an answer, and the changes Claude makes in a room of its
own. Moved out of bin/task-session as it was: what stays there is reached through `ts.`, looked up at each use."""
import contextlib
import fcntl
import itertools
import json
import os
import re
import shlex
import time
import uuid

from adapters import awake_mac, fence_mac
from core import cards as record_cards, room as record_room, settings, topics as record_topics, unsaved
from core.topics import one_line

ts = None  # set by task-session as it starts

ROOM_OFF = "room.off"  # while this file is in the state folder, no look starts


LIMITS = os.path.expanduser("~/.claude/herdr-usagebar/claude-limits-latest.json")  # what the last status line said of the plan's limits, kept by Herdr's usage plugin


ROOM_ENDS = re.compile(r"(?m)^[ \t]*\**(RESULT|LEFT|PROPOSE|CHANGE):\**[ \t]*(\S.*?)[ \t]*$\n?")


def five_hours_used():
    """Per cent of the plan's five-hour limit that is used, or None if it can't be told. Claude Code says it to the status line of a session in a
    terminal only, so the number is as old as the last of those: with one at work since, it is no good. A window that is over is a new one, unused."""
    try:
        got = json.loads(ts.read(LIMITS))
        used, ends, at = float(got["fiveHour"]["usedPercentage"]), float(got["fiveHour"]["resetsAt"]), float(got["fetchedAtMs"]) / 1000
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if max((ts.moment(f.get("last")) for f in ts.session_facts().values() if not f.get("printed")), default=0) > at + record_room.QUIET:
        return None
    return used if time.time() < ends else 0.0


def has_folder(t):
    """Is the topic on a project with a note? Else a look would have a whole folder of projects to read in."""
    return bool(t["project"]) and any(p["label"] == t["project"] for p in ts.project_notes())


def topic_room(words, project=None, off=False, now=False):
    """Hand a topic over for when there is room, take that back (`off`), or start its look at once (`now`). With `project`, the box on that
    project's page, a name that isn't there yet makes the topic."""
    if ts.ALONE:  # up to $5 a look, by itself: not before its limits are a setting
        raise ts.Stop("looking into topics when there is room isn't there on this Mac")
    if ts.any_session():
        raise ts.Stop(f"only {ts.OWNER} hands a topic over: on a project's page or the topic's own, or from their own terminal")
    name = ts.topic_name(words.partition(":")[0]) if project else ts.known_topic(words)
    if project and name not in ts.topics_kept()[0]:
        name = ts.topic_new(words, project).partition("\n")[0]
    t = ts.topics_work()[name]
    r = t["room"]
    if project and t["project"] != project:
        raise ts.Stop(f"there is a topic {name!r} already, on another project")
    if r and r["is"] == "runs" and record_room.going(time.time(), r, lambda pid: not ts.app.alive(pid)):
        raise ts.Stop(f"it is being looked at now, and that ends by itself: at ${ts.ROOM_BUDGET} at the latest")
    if off:
        if not r:
            raise ts.Stop("it isn't handed over")
        ts.topic_log("room", name, **{"is": "off"})
        return f"not any more: {name}"
    if now:
        if not r or r["is"] != "waits" or t["begun"] > r["at"] or t["finished"]:
            raise ts.Stop("it isn't handed over, or no longer: first `When there is room`")
        why = "looks are switched off" if os.path.exists(f"{ts.STATE}/{ROOM_OFF}") else record_room.full(
            time.time(), ts.topic_lines(), lambda pid: not ts.app.alive(pid), five_hours_used(), record_room.piled(ts.topics_work().values(), ts.all_cards().values()))
        if why:
            raise ts.Stop(f"not started: {why}")
        return ts.begin_look(name)
    if t["private"]:
        raise ts.Stop("this topic is private, so no run gets it")
    if not has_folder(t):
        raise ts.Stop("this topic is on no project, so there is no folder to look in")
    if t["finished"]:
        raise ts.Stop("this topic is done: put it back on the list first")
    if any(e["state"] in record_topics.ALIVE and not e["settled"] for e in t["sessions"]):
        raise ts.Stop("a session is open on this topic already")
    if r and r["is"] == "waits" and t["begun"] <= r["at"]:
        return "it waits already"
    ts.topic_log("room", name, change=True, **{"is": "waits"})
    return f"handed over: {name} is looked at by itself when there is room"


def room():
    """Start the next look if there is room for one. Quick while nothing is handed over: then nothing is even looked at."""
    if not ts.any_session():
        drop_refused()
    if not any((t["room"] or {}).get("is") == "waits" for t in ts.topics_kept()[0].values()):
        return "nothing waits"
    if os.path.exists(f"{ts.STATE}/{ROOM_OFF}"):
        return "looks are switched off"
    ts.look()
    facts, agents, used, up = ts.session_facts(), bool(ts.gi_has()), five_hours_used(), awake_mac.fully()
    last_work = max((ts.moment(f.get("last")) for f in facts.values()), default=0)
    with ts.locked("topics.lock"):
        now, kept, lines = time.time(), ts.topics_work(), ts.topic_lines()
        seen = record_topics.looked(lines)[0]
        read_ = {t["id"]: max([seen.get(t["id"], 0), *(m["at"] for m in ts.book().log() if m["kind"] == "answer" and m.get("topic") == name)]) for name, t in kept.items()}
        waiting = [kept[t["name"]] for p in ts.glance(lambda e, text: text, paged=True)["projects"] for t in p["topics"]
                   if t.get("room") == "waits" and t["state"] == "planned" and not t["private"] and has_folder(kept[t["name"]])
                   and (not kept[t["name"]]["room"].get("again") or may_change(kept[t["name"]]["project"]))]
        t, why = record_room.pick(now, waiting, kept.values(), lines, read_, lambda pid: not ts.app.alive(pid), last_work, agents, used, up,
                                   record_room.piled(kept.values(), ts.all_cards().values()))
        if not t:
            return f"nothing starts: {why}"
        return f"{t['name']} would be looked at" if ts.any_session() else ts.begin_look(t["name"])


def room_run(name, *held):
    """The look itself, in a process of its own. `held`: the number of the open file that is its lock, for its claude to hold too. However it ends, one line says so, and it isn't started again by itself."""
    with ts.locked("topics.lock"):
        t = ts.topics_kept()[0].get(name)
    if ts.any_session() or not t or not t["room"] or (t["room"]["is"], t["room"].get("pid")) != ("runs", os.getpid()):
        return
    with awake_mac.awake():
        try:
            room_look(name, t, held)
        except (Exception, SystemExit) as e:  # whatever it was, the topic says that nothing came of it. SystemExit: a setting that isn't there
            ts.topic_log("room", name, how="failed", why=str(e) if isinstance(e, (ts.Stop, SystemExit, ts.CopyError)) else f"The look failed ({type(e).__name__})", **{"is": "over"})


def room_look(name, t, held=()):
    if t["room"].get("again"):  # the user's words on a change: no look, that change once more
        card = ts.all_cards()[t["room"]["again"]]
        said_ = next(m for m in ts.book().log() if m["id"] == card["said"])
        return room_change_run(name, t, unsaved.cut(said_["text"]), card.get("by"), held, last=card["change"])
    folder, repo = ts.topic_folders(t["project"])
    code = may_change(t["project"]) if t["room"].get("change") else None  # only what was handed over since there are changes, so an install turns no old look into one
    notes, facts = ts.topic_facts(t, ts.glance(lambda e, text: ts.HIDDEN if ts.unreadable(e) else text, paged=True), repo)
    how, why = "done", None
    try:
        got = ts.answer_claude(f"{facts}\n\n" f"{ts.Owner} handed this over, to be looked at when there is room. Look into it, then report.", folder, repo, None, notes, "room", held,
                               ts.CHANGE_RULE.format(path=code["path"], files=ts.room_change.FILES, lines=ts.room_change.LINES, guards=", ".join(ts.room_change.GUARDS)) if code else "")
    except ts.Stop as e:
        got, how = e.run, "limit" if isinstance(e, (ts.Spent, ts.TookTooLong)) else "failed"
        why = f"Stopped at ${ts.ROOM_BUDGET}, not finished" if isinstance(e, ts.Spent) else f"Stopped after {ts.ROOM_MOST // 60} minutes, not finished" if how == "limit" else str(e)
    text, ends = ROOM_ENDS.sub("", got["text"]).strip(), dict(ROOM_ENDS.findall(got["text"]))
    text, ends = unsaved.cut(text)[:12000] or why or ends.get("RESULT", ""), {k: unsaved.cut(v)[:2000 if k == "CHANGE" else 600] for k, v in ends.items()}
    result = why or ends.get("RESULT") or one_line(text.split("\n")[0])
    propose, left = ends.get("PROPOSE") or ends.get("CHANGE") if how == "done" else None, "it isn't started again by itself" if why else ends.get("LEFT") or "it didn't say"
    private = bool(ts.why_private(got["sid"], time.time()) or ts.private_rules.names_private([text, *ends.values()]))
    if code and propose and ends.get("CHANGE") and got["usd"] and not private:  # one that doesn't say what it cost leaves nothing to count from
        ts.book().add(room_report(name, t, got["sid"], f"{text}\n\nA small change is tried in a copy next.", result, "nothing"))  # what is left, the change's own report says
        return room_change_run(name, t, ends["CHANGE"], got["sid"], held, got["usd"], got["secs"])
    if propose:
        try:
            q = {**ts.shape(f"**{t['title']}: make a plan for this?** {propose}", "choose", ts.ROOM_CHOICES), "topic": name}
            path = ts.inbox_of(ts.topic_folders(t["project"])[0])
            ts.new_question(q, ts.inbox_name(path) if path else t["project"], None, (f"room-{uuid.uuid4().hex[:6]}" for _ in itertools.count()), by=got["sid"])
        except Exception:  # whatever it was, the report is still saved, with this in it
            text += f"\n\nIt proposes: {propose}"
    room_ends(name, t, got["sid"], "" if how == "failed" and not got["text"] else text, result, left, how, why, got["usd"], got["secs"], private)


def room_report(name, t, by, text, result, left, unfinished=False, private=False):
    return ts.said_line("report", text, by=by, project=t["project"], topic=name, result=result, left=left, unfinished=unfinished, room=True, private=private)


def room_ends(name, t, by, text, result, left, how, why, usd, secs, private=False):
    """The report, and the line that says it is over. With no `text` there is nothing to report, and the topic says why."""
    over = ts.topic_line_of(t["id"], "room", how=how, why=why, usd=usd, secs=secs, **{"is": "over"})
    ts.book().add(*([room_report(name, t, by, text, result, left, how != "done", private)] if text else []), over)


CHANGE_OFF = "room-change.off"  # while this file is in the state folder a look only reports
CHANGE_MOST = 20 * 60  # seconds for one run that changes
CHANGE_SPARE = 0.1  # of the $5 is kept back, as a run can go over by the step it is in; with less than as much left none begins
CHANGE_KEPT = 7 * 86400  # after a no the branch stays this long
CHANGE_COPY = "room-copy"  # in the state folder: the one copy there is while a run works
CHANGE_ENDS = re.compile(r"(?m)^[ \t]*\**(CHANGED|WHY):\**[ \t]*(\S.*?)[ \t]*$\n?")


def change_repo(project):
    """The project's code as `gi`'s settings have it: {"path", "test", "reads"}. None if a change can't be tried there: it isn't in them, has no tests or no
    `main`, or lies in the vault."""
    try:
        repo = json.loads(ts.read(settings.file()))["repos"][project]
        path, test = os.path.realpath(os.path.expanduser(repo["path"])), repo["test"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(test, str) or not test.strip() or not os.path.isdir(path) or f"{path}/".startswith(f"{os.path.realpath(ts.VAULT)}/"):
        return None
    return {"path": path, "test": test, "reads": repo.get("reads") or ()} if ts.room_change.tip(path, ts.room_change.MAIN) else None


def may_change(project):
    return None if os.path.exists(f"{ts.STATE}/{CHANGE_OFF}") else change_repo(project)


def run_change(folder, budget, held):
    """One run in the copy: `gi`'s way to start claude, so restricted to the copy and its job, with no shell, web, connectors or user settings."""
    from adapters import agent_claude  # asks `launch` for its model as it is read, which every other command would wait for
    argv, env, words = agent_claude.start({"folder": folder, "budget": f"{budget:.2f}"})
    return ts.watched(argv, f"{folder}/work", env, ts.room_change.TOOLS, f"{budget:.2f}", CHANGE_MOST, True, held, words)


def room_change_run(name, t, words, by, held, spent=0.0, secs=0.0, last=None):
    """Make the change, test it, and ask the user or report why not. `by`: the session of the look, which is guarded: the change's run saw nothing private.
    `last`: the card whose answer asks for one more try, on the same branch. `spent`, `secs`: what the look took of this piece."""
    repo, how, why, text, unfit, failure, commit = may_change(t["project"]), "done", None, "", None, None, None
    if not repo:
        raise ts.Stop("small changes are switched off, or the project's code isn't in the settings with its tests")
    path = repo["path"]
    try:
        fence_mac.check()  # before a run that costs: its tests couldn't be fenced
    except fence_mac.Blind as e:
        raise ts.Stop(str(e)) from None
    if last:
        branch, base, more = last["branch"], last["base"], f"It was made already, and it is in this copy. What {ts.OWNER} says about it now, which goes before the rest:\n{words}"
        words = last["words"]
        if ts.room_change.tip(path, branch) != last["commit"]:
            raise ts.Stop(f"{branch} isn't where it was when you were asked, so nothing was changed on it")
    else:
        branch, base, more = ts.room_change.free_branch(path, name), ts.room_change.tip(path, ts.room_change.MAIN), ""
    found = copy = None
    try:
        copy = ts.room_change.Copy(path, f"{ts.STATE}/{CHANGE_COPY}", branch, base)
        for n in range(ts.room_change.FIXES + 1):
            budget = float(ts.ROOM_BUDGET) * (1 - CHANGE_SPARE) - spent
            if budget < float(ts.ROOM_BUDGET) * CHANGE_SPARE:
                raise ts.Spent(f"It reached its limit of ${ts.ROOM_BUDGET}.")
            ts.write(f"{copy.folder}/job/task.md", ts.room_change.brief(words, more, failure))
            try:
                got = run_change(copy.folder, budget, held)
            except ts.Stop as e:
                text, spent, secs = e.run["text"] or text, spent + (e.run["usd"] or 0), secs + e.run["secs"]
                commit = copy.commit(f"{branch} (unfinished)\n\nMade by a run while there was room; nobody read it.")
                raise
            text, spent, secs = got["text"], spent + (got["usd"] or budget), secs + got["secs"]  # one that doesn't say what it cost may have used it all
            commit = copy.commit(f"{branch}: {one_line(unsaved.cut(dict(CHANGE_ENDS.findall(text)).get('CHANGED') or words), 70)}\n\nMade by a run while there was room; nobody read it.")
            found = ts.room_change.measure(path, base, commit)
            unfit, failure = ts.room_change.too_much(found), None
            if unfit:
                break
            failure = ts.room_change.test(path, commit, repo["test"], fence_mac, repo["reads"])
            if not failure or isinstance(failure, ts.room_change.Over):  # none failed, so there is nothing to repair
                break
    except (ts.Spent, ts.TookTooLong) as e:
        how, why = "limit", f"Stopped at ${ts.ROOM_BUDGET}, not finished" if isinstance(e, ts.Spent) else f"Stopped after {CHANGE_MOST // 60} minutes, not finished"
    except (ts.Stop, ts.CopyError) as e:
        how, why = "failed", str(e)
    except Exception as e:  # whatever it was, what the look and it cost is still written down
        how, why = "failed", f"The change failed ({type(e).__name__})"
    finally:
        if copy:
            with contextlib.suppress(ts.CopyError):
                copy.close()
    if how == "done":
        unfit = unfit or failure and ("its tests didn't finish in time" if isinstance(failure, ts.room_change.Over) else f"its tests still fail after {ts.room_change.FIXES} tries at repairing them")
        try:
            ask_change(name, t, by, {"repo": path, "branch": branch, "base": base, "commit": commit, "words": words}, text, found, unfit)
        except Exception as e:  # whatever it was, the report is still saved, and it says that nobody was asked
            how, why = "failed", f"The change is on {branch}, but the question about it couldn't be filed ({type(e).__name__})"
    ends = dict(CHANGE_ENDS.findall(text))
    result = why or (f"The small change it made can't be approved: {unfit}" if unfit else f"A small change is ready: {ts.room_change.counted(found)}, and the tests passed")
    kept = ts.room_change.tip(path, branch)
    report = "\n\n".join(filter(None, [unsaved.cut(CHANGE_ENDS.sub("", text)).strip()[:12000], unsaved.cut(ends.get("CHANGED", "")),  # not what the tests printed: a report goes to the phone, and lines of code don't
                                       f"What there is of it: branch {branch} at {kept[:10]}." if kept else "There is no branch: nothing was changed."]))
    left = "it isn't started again by itself" if why else "a plan, if you want it" if unfit else "nothing"
    room_ends(name, t, by, report, result, left, how, why, round(spent, 4), round(secs, 1))


def ask_change(name, t, by, change, text, found, unfit):
    """The question about a change: approve that commit, or, if it can't be approved, make a plan."""
    q = change_card(t["title"], change, text, found, unfit)
    path = ts.inbox_of(ts.topic_folders(t["project"])[0])
    ts.new_question({**q, "topic": name}, ts.inbox_name(path) if path else t["project"], None, (f"room-{uuid.uuid4().hex[:6]}" for _ in itertools.count()), by=by)


def change_card(title, change, text, found, unfit):
    """What the card says: what the run says of its change, and under it what code counted."""
    ends = {k: one_line(unsaved.cut(v), 400) for k, v in CHANGE_ENDS.findall(text)}
    says, why = ends.get("CHANGED") or one_line(change["words"], 400), ends.get("WHY")
    head = f"**{title}: {'make a plan for this?' if unfit else 'may this small change go in?'}** {says}"
    if unfit:
        body = [f"It was tried in a copy, but can't be approved: {unfit}."]
    else:
        tests = found["tests"]
        body = [f"{ts.room_change.counted(found)}. The tests passed." + (f" A test was changed too: {ts.room_change.named(tests)}." if tests else ""),
                f"Your yes is for {change['branch']} at {change['commit'][:10]} only, and another session reviews it before it goes in."]
    return {**ts.shape("\n".join([head, *([f"Why: {why}"] if why else []), *body]), "choose", ts.ROOM_CHOICES if unfit else record_room.APPROVE), "change": {**change, "text": f"CHANGED: {says}" + (f"\nWHY: {why}" if why else "")}}


def is_no(text):
    return bool(re.match(r"(?i)\s*(no|nope|nah)\b", text or ""))


def change_answered(card, text, private):
    """(the lines that go in with this answer, has nobody anything to do with it). A yes gives the topic Review and Release; the front desk hears of it when
    its turn ends, as of a plan's. Other words than yes or no are for one more try on the same branch, when there is room."""
    t = ts.topics_kept()[0].get(card.get("topic"))
    if record_topics.is_yes(text):
        change = card["change"]
        steps = [{"id": uuid.uuid4().hex[:12], "words": k.capitalize(), k: True} for k in ("review", "release")]
        return [ts.topic_line_of(t["id"], "steps", private=t["private"], note=change["branch"], commit=change["commit"], steps=steps)] if t else [], False
    if is_no(text):
        return [], bool(re.fullmatch(r"(?i)\s*(no|nope|nah)\W*", text))
    if not t or private or t["private"]:
        return [], False
    return [ts.topic_line_of(t["id"], "room", change=True, again=card["id"], **{"is": "waits"})], True


def room_again(card_id):
    """The branch moved since the user was asked: measure and test what is there now, and ask again about that commit. The old question stays until the new one is there."""
    if ts.any_session():
        return
    with ts.lock_file(ts.ROOM_LOCK) as held:  # after a piece that works now
        fcntl.flock(held, fcntl.LOCK_EX)
        card = ts.all_cards().get(card_id)
        if not card or card["end"]:
            return
        was, t = card["change"], ts.topics_kept()[0].get(card.get("topic"))
        repo, commit = change_repo(t["project"]) if t else None, ts.room_change.tip(was["repo"], was["branch"])
        if not repo or repo["path"] != was["repo"] or commit in (None, was["commit"]):
            return
        try:
            base = ts.room_change.copies.git(repo["path"], "merge-base", ts.room_change.MAIN, commit)
            found = ts.room_change.measure(repo["path"], base, commit)
            unfit = ts.room_change.too_much(found) or ts.room_change.test(repo["path"], commit, repo["test"], fence_mac, repo["reads"]) and "its tests fail"
        except ts.CopyError as e:
            found, base, unfit = {"files": [], "lines": 0, "tests": [], "odd": [], "new": []}, was["base"], str(e)
        q = change_card(t["title"], {**was, "base": base, "commit": commit}, was["text"], found, unfit)
        new = {k: v for k, v in card.items() if k in ("ev", "project", "title", "topic", "by", "private", "mac")}
        # a key of its own: a screen that still shows the old question answers by its key, and that yes would count for a commit it never showed
        new["key"] = f"{re.sub(r'-at-[0-9a-f]{10}$', '', card['key'])}-at-{commit[:10]}"
        new.update(id=ts.made_up("change", card["id"], commit), at=time.time(), ask=q["kind"], **{k: q[k] for k in ("text", "choices", "change")})
        with ts.book().record.alone(), contextlib.suppress(record_cards.Closed):
            ts.book().put(new, record_cards.ending(record_cards.open_one(ts.book(), card["id"]), "replaced"), known=True)


def room_see(key):
    """The lines of a small change, in a tab of their own on the Mac. They don't go to the phone."""
    change = ts.find_card(key).get("change")
    if not change:
        raise ts.Stop("no small change is asked about on that card")
    argv = ["git", "-C", change["repo"], "-c", "core.pager=less -R", "diff", "--no-ext-diff", "--no-textconv", change["base"], change["commit"]]
    if ts.any_session():
        return shlex.join(argv)
    ts.app.new_tab(f"Change: {change['branch'].removeprefix('room/')}", change["repo"], argv)
    return "opened in a tab"


def drop_refused():
    """Take away the branch of a change that the user said no to a week ago, if nobody put anything on it since or works on it in a copy."""
    log = None
    for card in ts.all_cards().values():
        if not card.get("change") or not card["end"] or card["end"]["how"] != "answered" or not card["end"]["at"] < time.time() - CHANGE_KEPT:
            continue
        log = log or {m["id"]: m["text"] for m in ts.book().log()}
        text, change = log.get(card["said"], ""), card["change"]
        if ((is_no(text) if record_room.asks(card) else text == ts.ROOM_CHOICES[1]) and ts.room_change.tip(change["repo"], change["branch"]) == change["commit"]
                and not ts.room_change.copies.git(change["repo"], "for-each-ref", "--format=%(worktreepath)", f"refs/heads/{change['branch']}")):
            ts.room_change.copies.git(change["repo"], "update-ref", "-d", f"refs/heads/{change['branch']}", change["commit"], ok=True)  # git checks the commit once more
