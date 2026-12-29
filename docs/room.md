# The room on the NUC

A container of its own on the Proxmox host, in which Claude can answer a question while the Mac is shut. So far it is only
the room: nothing asks it anything yet. The real addresses are the owner's own and aren't in this repo.

| Piece | What it is |
|---|---|
| `tools/room` | makes container 201 as root on Proxmox. Run again, it brings Ubuntu and Claude Code up to date and tries everything anew |
| `tools/room-undo` | takes the container and its walls away |
| `room/wall` | the walls, `/usr/local/sbin/room-wall` on Proxmox: one nft table, `bridge room` |
| `room/inside` | what `tools/room` runs in the container |
| `room/notes_in.py` | the only thing Hermes's key can start there: it takes the notes in |
| `room/sign-in` | saves what `claude setup-token` printed |
| `room/check.py` | the tries from the inside: `walls`, `search`, `try` |
| `hermes/room-notes.py` | sends the notes, a Hermes job every five minutes. Quiet and idle until `on` |
| `hermes/alerts/modules/room-sign-in.py` | says it 14 days before the sign-in's year is over |

## What holds

- **The walls are outside the room**, on Proxmox's bridge, so nothing in the room can change them. They look only at packets of the room's own card. Proxmox's
  own firewall stays off: switching that on would have changed the rules for every machine.
- **Out:** a name from `1.1.1.1`, and port 443 of Anthropic's [published addresses](https://platform.claude.com/docs/en/api/ip-addresses). Not only the home network is
  shut but every other site too: a router can also answer on its outside address, which no rule for home addresses catches. This keeps home safe from the room; it is no wall against
  somebody who runs programs in there. Against a note that talks Claude into
  something holds that its Claude has no tool that sends or runs anything. If Anthropic changes those addresses, Claude there stops; then change the set `claude` in `room/wall`.
- **In:** ssh from Hermes. The router may ping it, so that it sees the address is taken.
- **The container can't start without its walls:** its settings run `room-wall` first (`lxc.hook.pre-start`). If a try from the inside finds a hole, `tools/room` switches the room off,
  and it doesn't start with the machine.
- **Nothing in there updates by itself;** running `tools/room` again does.
- **Two users, neither with root or a password.** `notes` takes the notes in and can't read the sign-in; `asker` runs Claude and can't change the notes.
- **The run** is `claude -p --restricted` with Read, Glob and Grep, in the notes' folder. It can't read outside it, so not its own sign-in.

## The notes

`room-notes.py` sends the projects folder (`projects_folder` in Hermes's settings) when something changed, whole, as one tar with the same bytes for the same notes. It opens every folder without following a
link. It leaves out: what is hidden, anything called `private`, every link (also a second name for the same file), what isn't text (so pictures), and a file with something in it
that looks like a key. `room-notes.py list` says what stays and why. The room's end trusts none of that and refuses the whole tar if one name or link in it is wrong. New notes
take the old ones' place in one step.

It judges names and places, not words: a note in that folder that tells something private in its text goes along, and so does a password that doesn't look like a key.

What the room answers is looked at too: only a digest and a day get through, and at most 64 KB is read. Of an error only a known phrase is passed on, never the room's words, because a
job's error ends in a log that an agent with keys may read.

## Trying it

`tests/room_linux.sh`, by hand, with Docker: about two minutes. `test_nuc_room.py` and `hermes/test_room_notes.py` run with the rest.
