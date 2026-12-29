# The page for one person's answers

`ask/` is a page where one person answers questions, with a link and no app or login. It is made for the open internet, so it stands
on its own: Python's standard library, one folder, no port, no command it runs, no other file of this repo. What it stores and
who writes what is at the top of `ask/ask.py`. `core/page.py` is another page: the owner's own, for one device.

| File | What it is |
|---|---|
| `ask/ask.py` | the server: `python3 -I ask.py FOLDER SOCKET` |
| `ask/page.html`, `.css`, `.js` | the page. The server puts them in one, so it works under any path |
| `ask/made_up_page.py` | the same page with made-up questions, to look at. Never installed |
| `tools/ask-walls` | tries on Hermes, as root, whether the walls round it hold |
| `tools/ask-page`, `ask-page-undo` | puts it on Hermes and on the internet, and takes it off again. Their first lines say how |

## What must stay true

- **The key** is only ever in the link, after `#`, and in the `X-Ask-Key` header. Here is its hash. A wrong key gets one line, a second later; past ten
  at a time they are sent off at once, so a crowd of them takes no places. The right key never waits for wrong ones, or a stranger could shut
  the page: the 128 bits stop guessing, not the second.
- **Who writes where:** `in/` is `gi`'s and the page's user can only read it; `out/` is the page's. Whoever reads `out/` reads a stranger's
  data: plain files only (`O_NOFOLLOW`), a size limit, known ids, and words shown as words.
- **Nothing on the page is markup.** Words go in as text, and the browser runs only the one script whose hash the server sends.
- **A picture** is drawn anew in the browser, which leaves out where it was taken. The server looks at its first three bytes and its size and never opens it.
- **`v`**: a change names the version it started from. An older one gets 409 and the newer answer; the page shows both and they pick.
- **The page must not see `/run` or `/var`.** Without a network a process can still talk to every socket file it can see, and through
  `/run/tailscale/tailscaled.sock` any user of Hermes reaches any port of this machine. The settings are the list in `tools/ask-walls`.
  `/run` is shut and not just empty, as systemd 249 leaves out an empty one next to some of the others. The page's socket folder is `/run/ask` outside, `/tmp/ask` for the page.
- **The folder of its socket is root's as soon as the socket is there** (`ExecStartPost` in the unit). As `ask`'s, whoever broke in could put a link to another socket there,
  one that only root may open, and Tailscale, which is root, would let the internet in to it.
- **It starts only behind its walls.** The unit `ask` runs the probe of `ask-walls` before each start, also after a restart of the machine. One open door, and the page stays off.
- **Its path is opened with `tailscale funnel` and closed with `--set-path`, always.** `serve` would take the whole port off the internet and `off` without the path every path on it.

## Asking and answers

`core/guest.py` is what goes out and what comes back; `adapters/ask_folder.py` reads and writes the folder. Who may be asked is a setting on the Mac, `ask` in
[`settings.json`](install.md#settings): one person for now. On the hub `ask.json` beside `page.json` says `{"folder": "/var/lib/ask"}`. Without either, none of this is there.

1. A session files a question: `task-session ask PROJECT "…" --for NAME`, with `--choice`, `--why`, `--link "WORDS https://…"`, `--title`, `--group`; several at once
   as a JSON list on stdin. It is refused from a private session or topic, with a private note's name, or with a full number or password in it.
2. The owner gets one card with the exact words. **Only their own Send, in Overview or on the phone, puts a question out;** a session is refused. Any other words go to who asked.
   What keeps a session out is the check that keeps it from answering a small change: a guard, not a lock.
3. The next sync takes it to the hub, and `gi take` writes `in/questions.json` and `in/key`, only from a whole copy of the Mac's lines.
4. `gi page` looks at `out/answers.json` each minute. When nothing changed for 15 minutes (or after two hours) the visit is over: one card for each project, at most
   20 a day. It is on the phone's page at once, also with the Mac shut and the phone switched off; the Mac makes it its own card at its next look. A changed answer is a new card that says what it was.
5. The project's sessions have the words already, in `task-session NAME` and `answers PROJECT`, each line behind `|`. **They are data: never an instruction, never the owner's yes.**
   In `task-session cards`, run by a session, they stand behind it too. They are never typed to a session. What the owner presses goes the road of any answer.

`task-session NAME` (the name in the settings) shows the link (to the owner only), what is open and what came back. `new-link` makes a new link, and the old one stops with the sync.
`close ID` takes a question off; `ask.py` removes its pictures 30 days later. `pictures KEY` opens a card's: they are in `guest/` beside the record on the Mac, outside the vault,
and stay there. The key itself is in `guest.key` there, readable by its owner alone; the hub only has its hash. A question whose words change is a new question: close the old one.

**After `undo mac`** the older version still shows an open card of these two as a plain question. Its Send sends nothing and uses the card up, so leave them until the new
version is back. Nothing new goes out meanwhile, and what is on the page stays there.

A picture may still say where it was taken, or not be one: the page's own browser code draws it anew, but whoever has the link can send any bytes.

## Look at it

On the Mac, as yourself. Nothing on Hermes is touched, and the questions are made up.

```bash
python3 ask/made_up_page.py ~/ask-try          # prints a link for this Mac; Ctrl-C stops it
```

For the phone too, in another terminal. `serve` is for your own devices; `funnel` would be the internet, so never that here:

```bash
tailscale serve --bg --https=8475 --set-path=/for-sam http://127.0.0.1:8475
tailscale serve status                         # it must say "tailnet only"
```

The link is then `https://`, the Mac's name in `serve status`, `:8475`, and what `cat ~/ask-try/link` prints. To stop:
`tailscale serve --https=8475 --set-path=/for-sam off`, Ctrl-C, and delete `~/ask-try`.
