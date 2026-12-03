from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from difflib import SequenceMatcher

_FW = str.maketrans("０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
                    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")

def extract_approach_text(explanation: str | None) -> str | None:
    raw = (explanation or "").replace("\r\n", "\n").strip()
    if not raw:
        return None
    m = re.search(r"【思路】\s*(.*?)(?=\n【|\Z)", raw, flags=re.S)
    if m:
        text = m.group(1).strip()
        return text or None
    first = re.split(r"\n\s*\n", raw, maxsplit=1)[0]
    first = re.split(r"\n【解答】", first, maxsplit=1)[0].strip()
    return first or None

def normalize_stem(stem: str) -> str:
    s = unicodedata.normalize("NFKC", stem or "")
    s = s.translate(_FW)
    s = re.sub(r"\s+", "", s)
    return s

def stem_too_similar(a: str, b: str, *, threshold: float = 0.8) -> bool:
    na, nb = normalize_stem(a), normalize_stem(b)
    if not na or not nb:
        return False
    return SequenceMatcher(None, na, nb).ratio() >= threshold

def content_fingerprint(stem: str, options: list[str] | None = None) -> str:
    norm = f"{(stem or '').strip()}\n{json.dumps(list(options or []), ensure_ascii=True)}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]