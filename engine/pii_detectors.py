# -*- coding: utf-8 -*-
"""
Rete REGEX + CHECKSUM di Rizzo PII integrata in PDF Suite Desktop.

Copre EMAIL, TELEFONO, IBAN (compatto e a gruppi ISO 13616), CF (anche omocodico),
PIVA, carta di credito (Luhn + scadenza), importo, targa, URL, IP, DOCID, DATE,
oltre a fallback leggeri per CATASTO e ID_DOC quando il modello neurale non è installato.
"""
from __future__ import annotations

import bisect
import re


def iban_ok(s: str) -> bool:
    s = re.sub(r"[\s.\-]", "", s).upper()
    if not (15 <= len(s) <= 34):
        return False
    r = s[4:] + s[:4]
    try:
        n = int("".join(str(ord(c) - 55) if c.isalpha() else c for c in r))
    except ValueError:
        return False
    return n % 97 == 1


def piva_ok(p: str) -> bool:
    p = re.sub(r"\D", "", p)
    if len(p) != 11:
        return False
    t = 0
    for i, c in enumerate(map(int, p[:10])):
        if i % 2 == 0:
            t += c
        else:
            x = c * 2
            t += x - 9 if x > 9 else x
    return (10 - t % 10) % 10 == int(p[10])


_CF_ODD = {
    "0": 1, "1": 0, "2": 5, "3": 7, "4": 9, "5": 13, "6": 15, "7": 17, "8": 19,
    "9": 21, "A": 1, "B": 0, "C": 5, "D": 7, "E": 9, "F": 13, "G": 15, "H": 17,
    "I": 19, "J": 21, "K": 2, "L": 4, "M": 18, "N": 20, "O": 11, "P": 3, "Q": 6,
    "R": 8, "S": 12, "T": 14, "U": 16, "V": 10, "W": 22, "X": 25, "Y": 24, "Z": 23,
}


def cf_ok(c: str) -> bool:
    c = c.strip().upper()
    if len(c) != 16 or not c.isalnum():
        return False
    b = c[:15]
    try:
        t = sum(
            (
                _CF_ODD[ch]
                if i % 2 == 0
                else (int(ch) if ch.isdigit() else ord(ch) - 65)
            )
            for i, ch in enumerate(b)
        )
    except KeyError:
        return False
    return chr(65 + t % 26) == c[15]


def luhn_ok(s: str) -> bool:
    d = re.sub(r"\D", "", s)
    if not (13 <= len(d) <= 19):
        return False
    tot, alt = 0, False
    for ch in reversed(d):
        n = int(ch)
        if alt:
            n *= 2
            if n > 9:
                n -= 9
        tot += n
        alt = not alt
    return tot % 10 == 0


DETECTORS = [
    (
        "EMAIL",
        re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
        None,
        True,
    ),
    (
        "CF",
        re.compile(r"\b[A-Za-z]{6}\d{2}[A-Za-z]\d{2}[A-Za-z]\d{3}[A-Za-z]\b"),
        cf_ok,
        False,
    ),
    (
        "CF",
        re.compile(
            r"\b[A-Za-z]{6}[\dLMNPQRSTUVlmnpqrstuv]{2}[A-Za-z]"
            r"[\dLMNPQRSTUVlmnpqrstuv]{2}[A-Za-z]"
            r"[\dLMNPQRSTUVlmnpqrstuv]{3}[A-Za-z]\b"
        ),
        cf_ok,
        True,
    ),
    (
        "IBAN",
        re.compile(r"\b[A-Za-z]{2}\d{2}[A-Za-z0-9]{11,30}\b"),
        iban_ok,
        True,
    ),
    (
        "CREDITCARDNUMBER",
        re.compile(r"(?<!\d)\d(?:[ .\-]?\d){12,18}(?!\d)"),
        luhn_ok,
        True,
    ),
    (
        "PIVA",
        re.compile(r"(?<!\d)\d{11}(?!\d)"),
        piva_ok,
        True,
    ),
    (
        "TELEPHONENUM",
        re.compile(
            r"(?<![\w.])(?:\+39[\s.\-]?)?(?:3\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3,4}"
            r"|0\d{1,3}[\s.\-]?\d{5,8})(?![\w])"
        ),
        None,
        True,
    ),
    (
        "AMOUNT",
        re.compile(
            r"(?:€|EUR|euro)\s?\d{1,3}(?:[.\s]\d{3})*(?:,\d{2})?"
            r"|\d{1,3}(?:\.\d{3})*,\d{2}\s?(?:€|EUR|euro)",
            re.IGNORECASE,
        ),
        None,
        True,
    ),
    (
        "TARGA",
        re.compile(r"\b[A-Za-z]{2}[\s-]?\d{3}[\s-]?[A-Za-z]{2}\b"),
        None,
        True,
    ),
    (
        "URL",
        re.compile(
            r"(?:https?|ftp)://[^\s<>\"']+"
            r"|www\.[A-Za-z0-9\-._~%]+\.[A-Za-z]{2,}(?:/[^\s<>\"']*)?"
            r"|\b(?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+"
            r"(?:it|com|net|org|eu|info|io|dev|app|gov|edu|cloud|online|site|blog)"
            r"\b(?:/[^\s<>\"']*)?",
            re.IGNORECASE,
        ),
        None,
        True,
    ),
    (
        "IPADDR",
        re.compile(
            r"\b(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
            r"(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}"
            r"(?:/(?:3[0-2]|[12]?\d))?"
            r"(?:\s*-\s*(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
            r"(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3})?"
            r"\b"
        ),
        None,
        True,
    ),
    (
        "DOCID",
        re.compile(
            r"\b(?:R\.?G\.?\s*N\.?R\.?|R\.?G\.?|RG|Prot\.?|protocollo"
            r"|Rep\.?|repertorio)"
            r"(?:\s*(?:n\.?|num\.?|nro\.?))?"
            r"\s*\d{1,8}(?:[/\-]\d{2,4})?\b",
            re.IGNORECASE,
        ),
        None,
        True,
    ),
    (
        "CATASTO",
        re.compile(
            r"\b(?:foglio|fg\.?)\s*\d{1,4}\s*[,;\s]+(?:particella|part\.?|mappale|mapp\.?)\s*\d{1,5}"
            r"(?:\s*[,;\s]+(?:subalterno|sub\.?)\s*\d{1,4})?\b",
            re.IGNORECASE,
        ),
        None,
        True,
    ),
    (
        "ID_DOC",
        re.compile(
            r"\b(?:C\.?I\.?E\.?|carta\s+d['’]identit[àa]|passaporto|patente)"
            r"(?:\s*(?:n\.?|num\.?|nr\.?))?\s*[A-Z]{2}\d{5}[A-Z]{2}\b",
            re.IGNORECASE,
        ),
        None,
        True,
    ),
    (
        "DATE",
        re.compile(
            r"(?<!\d)(?:0?[1-9]|[12]\d|3[01])[/.\-]"
            r"(?:0?[1-9]|1[0-2])[/.\-](?:19|20)\d{2}"
            r"(?:\s+\d{1,2}[:.]\d{2})?(?!\d)"
        ),
        None,
        True,
    ),
]

SOFT_REGEX_LABELS = {"DATE"}
_URL_TRAIL = ".,;:!?)]}»\"'"

IBAN_LEN = {
    c[:2]: int(c[2:])
    for c in (
        "AD24 AE23 AL28 AT20 AZ28 BA20 BE16 BG22 BH22 BI27 BR29 BY28 CH21 CR22 CY28 CZ24 "
        "DE22 DJ27 DK18 DO28 EE20 EG29 ES24 FI18 FK18 FO18 FR27 GB22 GE22 GI23 GL18 GR27 "
        "GT28 HN28 HR21 HU28 IE22 IL23 IQ23 IS26 IT27 JO30 KW30 KZ20 LB28 LC32 LI21 LT20 "
        "LU20 LV21 LY25 MC27 MD24 ME22 MK19 MN20 MR27 MT31 MU30 NI28 NL18 NO15 OM23 PK24 "
        "PL28 PS29 PT25 QA29 RO24 RS22 RU33 SA24 SC31 SD18 SE24 SI19 SK24 SM27 SO23 ST25 "
        "SV28 TL23 TN24 TR26 UA29 VA22 VG24 XK20 YE30"
    ).split()
}

_IBAN_HEAD = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2}\d{2}")
_IBAN_MAX_SEP = 3
_IBAN_RUN = 5


def _iban_char(c: str) -> bool:
    return c.isascii() and c.isalnum()


def detect_iban(text: str) -> list[dict]:
    ents = []
    for m in _IBAN_HEAD.finditer(text):
        n, i = IBAN_LEN.get(m.group()[:2].upper()), m.start()
        if not n or (i and text[i - 1].isalnum()):
            continue
        chars, sep, run, nl, grp, start = [], 0, 0, 0, False, i
        while i < len(text) and len(chars) < n:
            c = text[i]
            if _iban_char(c):
                chars.append(c)
                run += 1
                sep = 0
            elif sep < _IBAN_MAX_SEP and run <= _IBAN_RUN and (c in ".-" or c.isspace()):
                sep, run, grp = sep + 1, 0, True
                nl += c.isspace() and c not in " \t\u00a0"
                if nl > 1:
                    break
            else:
                break
            i += 1
        if len(chars) < n or (i < len(text) and _iban_char(text[i])):
            continue
        if grp:
            g = [x for x in re.split(r"[\s.\-]+", text[start:i]) if x]
            if len(set(map(len, g[:-1]))) > 1 or len(g[-1]) > len(g[0]):
                continue
        if iban_ok(text[start:i]):
            ents.append({
                "label": "IBAN",
                "start": start,
                "end": i,
                "score": 1.0,
                "validated": True,
                "source": "regex",
            })
    ents.sort(key=lambda e: e["start"])
    for a, b in zip(ents, ents[1:]):
        if b["start"] < a["end"]:
            b["start"], b["end"] = a["start"], max(a["end"], b["end"])
            a["end"] = a["start"]
    return [e for e in ents if e["end"] > e["start"]]


_CARD_LEN = (19, 18, 17, 16, 15, 14, 13)
_CARD_CODA = 4


def _card_scadenza(coda: str) -> bool:
    return 2 <= len(coda) <= 4 and 1 <= int(coda[:2]) <= 12


def _card_senza_scadenza(text: str, start: int, end: int) -> tuple[int, bool]:
    s = text[start:end]
    d = [i for i, c in enumerate(s) if c.isdigit()]
    for n in _CARD_LEN:
        if not 0 < len(d) - n <= _CARD_CODA:
            continue
        taglio = d[n - 1] + 1
        if (
            s[taglio] in " .-"
            and _card_scadenza(re.sub(r"\D", "", s[taglio:]))
            and luhn_ok(s[:taglio])
        ):
            return start + taglio, True
    return end, False


def detect_regex(text: str) -> list[dict]:
    ents = detect_iban(text)
    for label, rx, validator, strict in DETECTORS:
        for m in rx.finditer(text):
            start, end = m.start(), m.end()
            if label == "URL":
                while end > start and text[end - 1] in _URL_TRAIL:
                    end -= 1
                if end <= start:
                    continue
            ok = validator(m.group(0)) if validator else False
            if not ok and label == "CREDITCARDNUMBER":
                end, ok = _card_senza_scadenza(text, start, end)
            if validator and strict and not ok:
                continue
            ents.append({
                "label": label,
                "start": start,
                "end": end,
                "score": 1.0 if ok else 0.9,
                "validated": ok,
                "source": "regex",
            })
    return ents


_TIME_RX = re.compile(
    r"(?<!\d)(?<!\d[.:])(?:[01]?\d|2[0-3])[:.][0-5]\d(?:[:.][0-5]\d)?"
    r"(?!\d)(?![.:]\d)"
)


def complete_time(ents: list[dict], text: str) -> list[dict]:
    anchors = [e for e in ents if e["label"] == "TIME"]
    if not anchors:
        return ents
    spans = [(m.start(), m.end()) for m in _TIME_RX.finditer(text)]
    starts = [s for s, _ in spans]
    for e in anchors:
        j = bisect.bisect_left(starts, e["end"]) - 1
        while j >= 0 and spans[j][1] > e["start"]:
            e["start"] = min(e["start"], spans[j][0])
            e["end"] = max(e["end"], spans[j][1])
            j -= 1
    return ents
