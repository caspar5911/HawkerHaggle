"""🔤 Text as a word filter should read it: lookalike letters from other alphabets (Cyrillic "с", Greek "ο", maths
"𝐟"), full-width letters and accents all become plain English letters, in lower case. Each folded character
remembers which original character it came from, so a filter can star the original text exactly."""
from __future__ import annotations

import unicodedata

from .confusables_table import CONFUSABLES


def fold(text: str) -> tuple[str, list[int]]:
    """(folded text, for each folded character the index of the original one)."""
    out: list[str] = []
    back: list[int] = []
    for i, ch in enumerate(text):
        for piece in unicodedata.normalize("NFKD", ch):
            if unicodedata.category(piece) == "Mn":   # (an accent: é -> e)
                continue
            for c in unicodedata.normalize("NFKC", piece):
                c = CONFUSABLES.get(ord(c), c).lower()
                for x in c:
                    out.append(x)
                    back.append(i)
    return "".join(out), back


def folded(text: str) -> str:
    return fold(text)[0]
