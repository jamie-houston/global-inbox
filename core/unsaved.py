"""Words that are never saved: full card, account, loan, routing and tax numbers, passwords, PINs and keys.
Amounts, dates, phone numbers and the last four digits are ordinary. What a person or a session types is refused (`told`); where that would lose
work the value is cut out (`cut`), which the record does with every line of its own as well. A net, not a promise: it misses a password of letters
only, one without the word right before it, and a number whose label is far away."""
import json
import os
import re
import time

SAID = {"card": "a card number", "account": "an account number", "tax": "a tax number", "password": "a password", "key": "a key"}
LAST_FOUR = ("card", "account", "tax")  # of these the last four digits may be written

# 13 to 19 digits as cards have them: in one piece, in fours, or as Amex writes them
CARD = re.compile(r"(?<![\w.$€/-])(?<!\d )(?:\d{13,19}|\d{4}([ -])\d{4}\1\d{4}\1\d{4}|\d{4}([ -])\d{6}\2\d{5})(?!\w|[.,/-]\d)")
ISSUER = re.compile(r"4|5[1-5]|222[1-9]|22[3-9]|2[3-6]|27[01]|2720|3[47]|30[0-5]|3[689]|35(?:2[89]|[3-8])|6011|64[4-9]|65|62")
TEST_CARDS = {"4242424242424242", "4000000000000002", "4000000000009995", "4000000000003220", "4000002500003155", "4111111111111111", "4012888888881881", "5555555555554444", "5105105105105100",
              "2223003122003222", "378282246310005", "371449635398431", "6011111111111117", "6011000990139424", "3056930009020004", "30569309025904", "38520000023237", "3530111333300000"}
# such a word, what stands between it and its number (a table's or bold's marks too), and the number
GAP = r"[\s_*`|\"':#=().–—-]"
DATE = r"(?:19|20)\d\d-?(?:0[1-9]|1[0-2])-?(?:0[1-9]|[12]\d|3[01])(?!\d)"
PART = rf"(?!{DATE})\d+"
LABEL = re.compile(rf"(?i)(?<![a-z0-9])(?:(?P<tax>ssn|social security|ein|itin|tax(?:payer)?(?=[ _-]?(?:id|no|num)))|accounts?|acct|a/c|routing|loan|mortgage)(?![a-z])"
                   rf"{GAP}{{0,8}}(?:(?:number|no|num|nr|id|is)(?![a-z0-9]){GAP}{{0,8}}){{0,3}}(?P<number>(?<!\d){PART}(?:[ -]{PART})*)(?!\w|[.,/:]\d)")
SSN = re.compile(r"(?<![\w-])(?!000|666|9)\d{3}-(?!00)\d\d-(?!0000)\d{4}(?![\w-])")
IBAN = re.compile(r"\b[A-Z]{2}\d\d(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
PHONE = re.compile(r"(?:1[ -])?\d{3}[ -]\d{3}[ -]\d{4}")
MONEY = re.compile(r"(?i)[ ]?(?:usd|eur|dollars?|euros?|bucks|[€$%])")
SECRET = re.compile(r"(?i)(?<![a-z0-9])(?:(?P<pin>password|passcode|passwd|pwd|pin)|(?:api|access|secret)[ _-]?key|secret|token)[\"'`*_]{0,4}\s{0,3}(?:[:=]|is(?![a-z0-9]))[\"'`*_]{0,4}\s{0,3}[\"'`]?(?P<value>[^\s\"'`,;|]{4,})")
NO_SECRET = re.compile(r"""(?ix) .*[<>${}()\[\]…].* | \*+ | .*://.* | [a-z_]\w*(?:\.[a-z_]\w*)+     # a place to fill in, a name in code, a link
    | (?:sha|md|hmac|base|utf|aes|rsa|hs|rs|es|ed|x|argon|bcrypt|pbkdf|oauth|uuid|v)-?\d[\w-]*  # how it is made
    | 1password | \d+-?(?:digits?|char\w*|words?|letters?|bytes?|bits?|hours?|days?|min\w*|months?|years?|steps?|factors?)
    | \d+[a-z]?(?:-[a-z]+)+                                                                     # a note's name
    | \d{4}-\d\d(?:-\d\d.*)? """)
KEY = re.compile(r"\b(?:sk-(?:ant|proj)-[\w-]{20,}|sk_live_\w{16,}|gh[pousr]_\w{30,}|github_pat_\w{30,}|glpat-[\w-]{20,}|npm_\w{30,}|A(?:KIA|SIA)[0-9A-Z]{16}\b|AIza[\w-]{30,}|xox[abeprs]-[\w-]{20,})"
                 r"|-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----(?:(?:\s*[A-Za-z0-9+/=]{16,})*\s*[A-Za-z0-9+/=]*\s*-----END [A-Z ]{0,30}PRIVATE KEY-----|(?:\s*[A-Za-z0-9+/=]{40,})*)")


def checks(digits):
    """Is its last digit the check digit of the others, as on a card?"""
    double = [int(c) * (1 + i % 2) for i, c in enumerate(reversed(digits))]
    return sum(d - 9 if d > 9 else d for d in double) % 10 == 0


def is_card(m):
    digits = re.sub(r"\D", "", m[0])
    return bool(ISSUER.match(digits)) and checks(digits) and digits not in TEST_CARDS


def is_account(m, text):
    number = m["number"]
    digits = re.sub(r"\D", "", number)
    return (6 <= len(digits) <= 19 and not PHONE.fullmatch(number) and not MONEY.match(text, m.end())
            and not (len(digits) <= 7 and digits.endswith("000")) and digits not in TEST_CARDS)  # a round one is an amount


def is_iban(m):
    code = m[0].replace(" ", "")
    return int("".join(str(int(c, 36)) for c in code[4:] + code[:4])) % 97 == 1


def is_secret(m):
    value = m["value"].rstrip(".:!?)*_")
    if NO_SECRET.fullmatch(value) or not re.search(r"\d", value):
        return False
    if m["pin"]:
        return len(value) >= 4 and (bool(re.search(r"[^\W\d]", value)) or bool(re.fullmatch(r"\d{4,12}", value)))
    # "token" and "secret" are everyday words here: it must look made by a machine, not like a name with a 2 in it
    return len(value) >= 10 and bool(re.search(r"[^\W\d]", value)) and (len(re.findall(r"\d", value)) >= 3 or bool(re.search("[a-z]", value) and re.search("[A-Z]", value)))


def find(text):
    """[(its kind, where it begins, where it ends)] of every such value, in order, none inside another."""
    found = [("key", *m.span()) for m in KEY.finditer(text)]
    found += [("card", *m.span()) for m in CARD.finditer(text) if is_card(m)]
    found += [("tax", *m.span()) for m in SSN.finditer(text)]
    found += [("account", *m.span()) for m in IBAN.finditer(text) if is_iban(m)]
    found += [("tax" if m["tax"] else "account", *m.span("number")) for m in LABEL.finditer(text) if is_account(m, text)]
    found += [("password", m.start("value"), m.start("value") + len(m["value"].rstrip(".:!?)*_"))) for m in SECRET.finditer(text) if is_secret(m)]
    out = []
    for f in sorted(found, key=lambda f: (f[1], -f[2])):
        if not out or f[1] >= out[-1][2]:
            out.append(f)
    return out


def told(text, of=""):
    """What to say when these words aren't saved, never with the value; None if they may be. `of`: what the line is in, " of the note …"."""
    found = find(text)
    if not found:
        return None
    kind, at, _ = found[0]
    return (f"line {text.count(chr(10), 0, at) + 1}{of} looks like {SAID[kind]}. " +
            ("Write the last four digits, or say where it is kept." if kind in LAST_FOUR else "Say where it is kept instead."))


def told_of(argv):
    """`told` for what was typed after a command: the first thing in it that may not be saved."""
    for i, word in enumerate(argv):
        option = re.match(r"--[a-z]+(?==)", word) or i and re.fullmatch(r"--[a-z]+", argv[i - 1])
        why = told(word, f" of {option[0]}" if option else "")
        if why:
            return why
    return None


def cut(value):
    """The same words, or a list or dict of them, with every such value taken out."""
    if isinstance(value, str):
        for kind, start, end in reversed(find(value)):
            value = f"{value[:start]}(looked like {SAID[kind]}, left out){value[end:]}"
        return value
    if isinstance(value, dict):
        return {k: cut(v) for k, v in value.items()}
    return type(value)(map(cut, value)) if isinstance(value, (list, tuple)) else value


def note(folder, tool, command, text):
    """Count a refusal in `refused.jsonl` beside the record: when, by which command and what kind, no word of it."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    line = json.dumps({"at": time.time(), "tool": tool, "do": command, "kinds": sorted({kind for kind, _, _ in find(text)})}) + "\n"
    with open(f"{folder}/refused.jsonl", "ab", buffering=0, opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(line.encode())
