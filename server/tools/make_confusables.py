"""Makes hh/confusables_table.py from Unicode's confusables.txt (UTS #39): every character that looks like an English
letter or digit, from the scripts people use to dodge a word filter (Cyrillic, Greek, maths letters...), mapped to it.

    curl -sSfLO https://www.unicode.org/Public/security/latest/confusables.txt
    python tools/make_confusables.py confusables.txt > hh/confusables_table.py

Chinese, Japanese, Korean, Tamil, Arabic and other writing is left alone (their characters are words, not disguises).
"""
import re
import sys
import unicodedata

KEEP = re.compile(r"LATIN|CYRILLIC|GREEK|ARMENIAN|CHEROKEE|COPTIC|MATHEMATICAL|FULLWIDTH|SCRIPT|DOUBLE-STRUCK|"
                  r"BLACK-LETTER|MODIFIER LETTER|SUBSCRIPT|SUPERSCRIPT|SMALL CAPITAL|CIRCLED|PARENTHESIZED|LISU|"
                  r"OLD ITALIC|GOTHIC|DESERET|ROMAN NUMERAL|TURNED|DIGIT|LETTERLIKE|SQUARED|NEGATIVE")
SKIP = re.compile(r"CJK|HANGUL|HIRAGANA|KATAKANA|BOPOMOFO|YI |TAMIL|DEVANAGARI|BENGALI|ARABIC|HEBREW|THAI|IDEOGRAPH")

text = open(sys.argv[1], encoding="utf-8").read()
version = re.search(r"# Version: ([\d.]+)", text).group(1)
table = {}
for line in text.splitlines():
    line = line.split("#", 1)[0].strip()
    if not line:
        continue
    src, dst = (f.strip() for f in line.split(";")[:2])
    if " " in src:
        continue
    s = chr(int(src, 16))
    t = "".join(chr(int(c, 16)) for c in dst.split()).lower()
    # (one step further for a small capital: Cyrillic "т" looks like "ᴛ", which is a T)
    if len(t) == 1 and not t.isascii():
        small = re.search(r"SMALL CAPITAL ([A-Z])$", unicodedata.name(t, ""))
        if small:
            t = small.group(1).lower()
    name = unicodedata.name(s, "")
    if s.isascii() or len(t) != 1 or not (t.isascii() and t.isalnum()) or not KEEP.search(name) or SKIP.search(name):
        continue
    table[ord(s)] = t
# (not in Unicode's list, but they read as these letters in most phone fonts, and are what people swap in)
EXTRA = {"к": "k", "К": "k", "м": "m", "н": "h", "п": "n", "в": "b", "г": "r", "ш": "w", "щ": "w", "ь": "b", "ъ": "b",
         "κ": "k", "ν": "v", "τ": "t", "ρ": "p", "χ": "x", "ι": "i", "υ": "u", "ω": "w", "η": "n", "β": "b"}
for ch, letter in EXTRA.items():
    table.setdefault(ord(ch), letter)
print(f'"""Lookalikes of English letters and digits (Unicode {version} confusables.txt, by tools/make_confusables.py)."""')
print("CONFUSABLES = {")
for k in sorted(table):
    print(f"    0x{k:04X}: {table[k]!r},  # {unicodedata.name(chr(k), '')}")
print("}")
