"""`task-session unattended`: run a task in its own session without waiting for the user. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import time
import uuid

ts = None  # set by task-session as it starts

MAX_UNATTENDED = 2
# what an unattended run may never do, on top of being told: send mail, close or delete a task, or
# click, type, upload or run script in Chrome (it may open and read pages)
NEVER = ("mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply", "mcp__claude_ai_Gmail__forward",
         "mcp__claude_ai_Todoist__complete-tasks", "mcp__claude_ai_Todoist__delete-object",
         "Bash(task-session done:*)", "Bash(task-session set:*)",
         *(f"mcp__claude-in-chrome__{n}" for n in
           ("computer", "browser_batch", "form_input", "file_upload", "upload_image", "javascript_tool")))


def unattended_running():
    """Live unattended terminals still at work; a finished, stopped or crashed one frees its place."""
    return [t for t in ts.app.terminals() if t.get("labels", {}).get("unattended")
            and (ts.app.state_of(t) in ("working", "blocked") or time.time() * 1000 - t["created_ms"] < 60000)]


def unattended(tid):
    t = ts.task(tid)
    if "needs-triage" in t.get("topics", []):
        raise ts.Stop("that task hasn't been looked at yet; press one of its buttons or refile it first")
    session = ts.mac_session(t)
    if session and ts.app.running(session[0])[0]:
        raise ts.Stop("that task's session is already open; close it first, or tell it what to do")
    if len(unattended_running()) >= MAX_UNATTENDED:
        raise ts.Stop(f"{MAX_UNATTENDED} unattended tasks are already running; this one was not started")
    ts.not_gis(tid)
    sid, folder = session or (str(uuid.uuid4()), ts.folder_for(t))
    resume = bool(session) and ts.app.transcript(sid)
    brief = (f"Run task {tid} unattended: {ts.OWNER} is not watching, so do not wait for them. {ts.ask_line(tid)} "
             f"After asking, stop. Never send, buy, cancel, call or pay anything without {ts.OWNER}'s OK: ask. "
             f"Use web pages only to read and review; change nothing on any site. "
             f"Never mark the task done or close it; only {ts.OWNER} does. When you stop, run "
             f'`task-session leftoff {tid} "finished: …"` or `task-session leftoff {tid} "stuck: …"`. {ts.REPORT_LINE}')
    words, done = ts.taking(tid, sid)
    message, before = "\n\n".join(filter(None, [brief, words(), None if resume else ts.task_text(t)])), ts.app.spot(sid)
    argv = [ts.launch(), "unattended", *ts.claude_only(), *ts.project_arg(t), "--resume" if resume else "--session-id", sid, "--permission-mode", "auto",
            "--disallowedTools", ",".join(NEVER), "--", message]
    if not session:
        ts.hermes("todoist-ops.py", "edit", tid, "--append", f"Continue: mac {sid} {folder}", "--via", "claude")
    ts.out_of_backlog(t)
    ts.claim(t, sid, "unattended")
    term = ts.app.new_tab(t["title"], folder, argv, focus=False)
    ts.app.label(term, f"todoist={tid}", "unattended=1")
    done(sid, before)
    s = ts.state()
    s["in_main"] = [i for i in s["in_main"] if i != tid]
    ts.save(s)
    return f"running {tid} unattended in {folder} ({term})"
