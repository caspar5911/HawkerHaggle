"""💬 Cleaning a chat message between Hawker Rush friends (players may be kids).

Rude words (English and Singlish, also spelt with symbols or spaced out) are starred, and links, emails and phone
numbers are blanked: the usual way strangers try to take a chat somewhere nobody's looking. Only the server cleans;
phones show what it returns.
"""
from __future__ import annotations

import re
import unicodedata

from .textfold import fold

MAX_CHARS = 200

# (in any word that contains them)
_STEMS = ("fuck", "fuk", "shit", "cunt", "bitch", "nigg", "whore", "slut", "faggot", "asshole", "bastard", "motherf",
          "kanina", "kannina", "cibai", "chibai", "jibai", "pukimak", "lanjiao", "lanjiu", "nabei", "kanninabu",
          "dickhead", "blowjob", "handjob", "pussy", "penis", "vagina", "porn", "rapist", "retard", "wanker", "bollock", "twat")
# (only as a whole word: they're inside innocent ones, e.g. "Dickson", "cocktail", "Essex", "class")
_WORDS = {"dick", "cock", "fag", "fags", "ass", "arse", "sex", "sexy", "rape", "raped", "tits", "boobs", "nazi", "cum",
          "fk", "fck", "fcuk", "wtf", "stfu", "cb", "ccb", "knn", "kns", "lj", "nb", "puki", "pundek", "bodoh", "babi",
          "lancau", "jibye", "cheebye", "nude", "nudes", "horny", "kill yourself", "kys", "chee bye", "chee bai"}
# ("chee" alone is a name, "sial" everyday slang, "ky" initials: left alone)
# (innocent words a stem is inside: a mushroom at the claypot stall, a city, a job)
_OK = {"shiitake", "shitake", "fukuoka", "therapist", "therapists", "scunthorpe", "cockles", "cockle", "matsushita",
       "kushiro", "mishit"}
_LEET = str.maketrans({"0": "o", "1": "i", "!": "i", "3": "e", "4": "a", "@": "a", "5": "s", "$": "s", "7": "t", "8": "b",
                       "|": "l", "+": "t"})

_URL = re.compile(r"(?i)\b(?:https?://|www\.)\S+|\b[\w-]+(?:\s*\.\s*|\s+dot\s+)(?:com|net|org|sg|io|gg|me|ly|co|xyz|app|link"
                  r"|tv|info|biz|to|cc|ru|cn|tk|ml|site|online|live|chat|fun|club|top|vip|asia|my)\b(?:/\S*)?")
_EMAIL = re.compile(r"(?i)[\w.+-]+\s*(?:@|\(at\)|\[at\])\s*[\w-]+(?:\s*\.\s*[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\d(?:[\s().-]*\d){6,}(?!\w)")
_HANDLE = re.compile(r"(?i)(?:@[\w.]{3,}|\b(?:telegram|tele|whatsapp|wa\.me|insta|instagram|ig|snap|snapchat|discord|tiktok"
                     r"|line|wechat|kik|fb|facebook)\s*[:=@]\s*\S+)")
_INVISIBLE = re.compile(r"[​-‏‪-‮⁠-⁤﻿­]")
BLANK = "•••"


class ChatError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _rude(word: str) -> bool:
    w = re.sub(r"[^a-z]", "", word.lower().translate(_LEET))
    w = re.sub(r"(.)\1{2,}", r"\1\1", w)  # ("fuuuuck" -> "fuuck")
    squeezed = re.sub(r"(.)\1+", r"\1", w)  # ("fuuck" -> "fuck", "shiiit" -> "shit")
    if w in _OK or squeezed in _OK or word.lower() in _OK:
        return False
    return bool(w) and (w in _WORDS or squeezed in _WORDS or any(s in w or s in squeezed for s in _STEMS))


_MASKS = "*#%^&~._-"   # (letters hidden behind these: "sh*t", "f#ck")


def _masked_stems(chunk: str) -> list[tuple[int, int]]:
    """Rude stems with some letters swapped for symbols ("f*ck", "sh#t"), in one folded chunk."""
    if not any(c in _MASKS for c in chunk):
        return []
    spans = []
    for stem in _STEMS:
        pattern = stem[0] + "".join(f"[{re.escape(c)}{re.escape(_MASKS)}]" for c in stem[1:])
        for m in re.finditer(pattern, chunk):
            if sum(c.isalpha() for c in m.group(0)) >= 2 and any(c in _MASKS for c in m.group(0)):
                spans.append(m.span())
    return spans


def clean_chat(raw) -> str:
    """The message as friends will see it, or a ChatError if there's nothing to send (or too much)."""
    if not isinstance(raw, str):
        raise ChatError("Type a message first.")
    text = _INVISIBLE.sub("", raw)   # (shown as typed: Chinese punctuation and all; only the checking folds it)
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text)
    text = " ".join(text.split())
    if not text:
        raise ChatError("Type a message first.")
    if len(text) > MAX_CHARS:
        raise ChatError(f"Keep it under {MAX_CHARS} letters.")
    # everything is found in the folded text (lookalike letters and accents made plain), then hidden in the original
    plain, back = fold(text)
    to_orig = lambda a, b: (back[a], back[b - 1] + 1)
    blanks: list[tuple[int, int]] = []
    for pattern in (_EMAIL, _URL, _HANDLE, _PHONE):
        for m in pattern.finditer(plain):
            a, b = to_orig(*m.span())
            if not any(a < y and x < b for x, y in blanks):
                blanks.append((a, b))
    rude: list[tuple[int, int]] = []
    # whole words, each checked alone, then runs of single letters ("f u c k", "f.u.c.k") together
    tokens = list(re.finditer(r"[\w@$!|+]+", plain))
    rude += [t.span() for t in tokens if _rude(t.group(0))]
    run: list[re.Match] = []
    for t in tokens + [None]:
        if t is not None and len(t.group(0)) == 1 and (not run or t.start() - run[-1].end() <= 2):
            run.append(t)
            continue
        if len(run) >= 2 and _rude("".join(x.group(0) for x in run)):
            rude.extend(x.span() for x in run)
        run = [t] if t is not None and len(t.group(0)) == 1 else []
    for chunk in re.finditer(r"\S+", plain):   # ("sh*t")
        rude += [(chunk.start() + a, chunk.start() + b) for a, b in _masked_stems(chunk.group(0).translate(_LEET))]
    for phrase in (w for w in _WORDS if " " in w):   # (two-word phrases)
        rude += [m.span() for m in re.finditer(r"\b" + re.escape(phrase) + r"\b", plain)]
    starred = set()
    for a, b in rude:
        x, y = to_orig(a, b)
        starred.update(range(x, y))
    out, i = [], 0
    blanks.sort()
    while i < len(text):
        span = next((s for s in blanks if s[0] == i), None)
        if span:
            out.append(BLANK)
            i = span[1]
            continue
        out.append("*" if i in starred and not text[i].isspace() else text[i])
        i += 1
    return "".join(out)


# (a username is seen by strangers too: in a friend request. Nothing rude, and no way to be reached elsewhere)
_CONTACT_PARTS = {"tele", "tg", "ig", "wa", "snap", "insta", "dm", "dmme", "addme", "pm", "call", "text"}
_CONTACT_IN = ("telegram", "whatsapp", "instagram", "snapchat", "discord", "tiktok", "wechat", "onlyfans", "kik")


def unfit_username(name: str) -> bool:
    """True for a username nobody should be shown: rude (as in chat), contact details, or a link."""
    parts = [p for p in re.split(r"[._-]+", name) if p]
    squashed = re.sub(r"[^a-z]", "", fold(name)[0].translate(_LEET))
    try:
        if clean_chat(name) != name or any(clean_chat(p) != p for p in parts) or clean_chat(" ".join(parts)) != " ".join(parts):
            return True
    except ChatError:
        return True
    return (any(p.lower() in _CONTACT_PARTS for p in parts) or any(c in squashed for c in _CONTACT_IN)
            or any(s in squashed for s in _STEMS) or bool(re.search(r"\d{7,}", name)))
