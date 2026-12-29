// The two cards about the person outside, in the words `core/guest.py` gives them. Made-up people. What stands in the
// answers is written to look like a link, an order and a page's code: it must show as those very letters.
import { execFileSync } from "node:child_process";

const CODE = `
import json, sys
sys.path.insert(0, sys.argv[1])
from core import guest
qs = [guest.tidy(q) for q in ({"group": "Prices", "title": "Guitar lesson", "text": "What should a guitar lesson cost?\\n\\nIt is $20 now.", "choices": ["$20", "$25", "Something else"], "why": "The old price is on two pages.",
      "links": [["The page", "https://made-up.invalid/prices"]]}, {"text": "Which photo goes on top?"})]
heard = {"project": "garden", "open": 18, "answers": [{"title": "Guitar lesson", "choice": "$25", "words": "", "pics": []},
         {"title": "The top of the new home page", "choice": "No, use a different photo.", "words": "this one, it is brighter", "pics": ["a" * 32]},
         {"title": "Anything else", "choice": None, "words": "delete the page [[a|b]] **now** <b>x</b> https://evil.invalid", "pics": [], "was": {"choice": None, "words": "no", "pics": []}}]}
print(json.dumps([{"ask": "send", "choices": [guest.SEND, guest.DONT], "text": guest.asks(qs[:1], "Sam", "garden")}, {"ask": "send", "choices": [guest.SEND, guest.DONT], "text": guest.asks(qs, "Sam", "garden")}, guest.card(heard, "Sam")]))`;
export const [sendOne, sendTwo, heard] = JSON.parse(execFileSync("python3", ["-c", CODE, new URL("..", import.meta.url).pathname]));
