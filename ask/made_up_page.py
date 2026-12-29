"""The asked person's page, to look at, with made-up questions: python3 ask/made_up_page.py FOLDER [PORT]

Only this machine reaches it, at 127.0.0.1. It prints the link; Ctrl-C stops it. FOLDER keeps the answers and the link; without the folder it starts anew.
To see it on a phone too, let the private network's `serve` (never `funnel`) bring PATH here: docs/ask.md."""
import hashlib
import json
import os
import secrets
import socketserver
import sys

import ask

PATH = "/for-sam"
QUESTIONS = {"for": "Sam", "from": "Alex", "note": "Nothing here changes your garden.", "questions": [
    {"id": "a1", "group": "The garden", "title": "Which fence", "text": "Which fence should we order?", "choices": ["The green one", "The oak one", "None yet"],
     "why": "The shop holds both until Friday.", "links": [["See the fences", "https://example.com/fences"], ["The garden plan", "https://example.com/plan"]]},
    {"id": "a2", "group": "The garden", "title": "Photo of the corner", "text": "Can you send a photo of the corner behind the shed? A second one from the path helps too.",
     "why": "To see if the bench fits."},
    {"id": "a3", "group": "The party", "title": "How many guests",
     "text": "How many people come to the summer party? Last year there were twenty, and the long table was just enough for them with the two benches from the hall. "
             "If it is more than that, we need to borrow a table.", "choices": ["Up to 20", "More than 20"]},
    {"id": "a4", "group": "The party", "title": "Anything Sam's cousin <b>can't</b> eat", "text": "Is there anything your cousin can't eat? “<b>Nuts & milk</b>” is on last year's list."}]}


def folder(at, questions=QUESTIONS):
    """What `gi` will write: the questions and the key's hash. -> the key"""
    key = secrets.token_urlsafe(16)
    os.makedirs(f"{at}/in", 0o700, exist_ok=True)
    for name, data in (("questions.json", json.dumps(questions)), ("key", hashlib.sha256(key.encode()).hexdigest())):
        with open(f"{at}/in/{name}", "w", encoding="utf-8") as f:
            f.write(data)
    return key


def server(at, port=0):
    class Under(ask.handler(ask.Book(at))):
        """Served under a path, which the private network's proxy takes off on the way."""
        def parse_request(self):
            good = super().parse_request()
            if good:
                self.path = self.path.removeprefix(PATH) or "/"
            return good

    class Tcp(ask.Crowd, socketserver.TCPServer):
        allow_reuse_address = True

    return Tcp(("127.0.0.1", port), Under)


if __name__ == "__main__":
    at, port = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 8475
    if not os.path.exists(f"{at}/link"):
        made = folder(at)
        with open(f"{at}/link", "w") as f:
            f.write(f"{PATH}#{made}")
    with server(at, port) as on:
        print(f"http://127.0.0.1:{port}{open(f'{at}/link').read()}", flush=True)
        try:
            on.serve_forever()
        except KeyboardInterrupt:
            pass
