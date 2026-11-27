"""Multilingual text analysis: script detection, entity extraction, keyword flags.

* Always available: regex entities (phone, e-mail, URL, UPI id, IP, crypto address) and
  Unicode-script detection.
* Optional: cross-lingual NER with Hugging Face Transformers (default model is an
  XLM-RoBERTa NER checkpoint). Loaded lazily the first time it is used.
"""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache

NER_MODEL = os.environ.get("NER_MODEL", "Davlan/xlm-roberta-base-ner-hrl")

PATTERNS = {
    "phone": re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?\d{10}(?!\d)"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "url": re.compile(r"https?://[^\s]+"),
    "upi": re.compile(r"\b[\w.-]{2,}@(?:ok\w+|ybl|paytm|upi|ibl|axl|sbi|hdfc\w*|icici)\b", re.I),
    "ip": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "crypto": re.compile(r"\b(?:bc1[a-z0-9]{25,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}|0x[a-fA-F0-9]{40})\b"),
}

# Editable watch-list. Extend per case / per language.
KEYWORDS = {
    "en": ["otp", "password", "pin", "transfer", "upi", "bitcoin", "wallet", "cash", "bank", "account number",
           "kyc", "loan", "refund", "gift card", "crypto", "send money", "urgent"],
    "hi": ["पैसे", "खाता", "पासवर्ड", "ओटीपी", "बैंक", "उधार", "तुरंत"],
    "hi-latn": ["paisa", "paise", "khata", "jaldi", "bhej do", "otp bhejo"],
    "ar": ["كلمة المرور", "تحويل", "حساب", "بنك"],
    "ru": ["пароль", "перевод", "счёт", "банк"],
}
ALL_KEYWORDS = [k.lower() for v in KEYWORDS.values() for k in v]

_SCRIPTS = [("devanagari", "DEVANAGARI"), ("arabic", "ARABIC"), ("cyrillic", "CYRILLIC"), ("cjk", "CJK"),
            ("tamil", "TAMIL"), ("bengali", "BENGALI"), ("telugu", "TELUGU"), ("latin", "LATIN")]


def detect_script(text: str) -> str:
    counts: dict[str, int] = {}
    for ch in text:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        for label, key in _SCRIPTS:
            if key in name:
                counts[label] = counts.get(label, 0) + 1
                break
    return max(counts, key=counts.get) if counts else "unknown"


def keyword_hits(text: str) -> list[str]:
    low = text.lower()
    return [k for k in ALL_KEYWORDS if k in low]


def regex_entities(text: str) -> dict[str, list[str]]:
    out = {}
    for name, pat in PATTERNS.items():
        found = sorted({m.group(0) for m in pat.finditer(text)})
        if found:
            out[name] = found
    return out


@lru_cache(maxsize=1)
def _ner_pipeline():
    from transformers import pipeline  # type: ignore
    return pipeline("ner", model=NER_MODEL, aggregation_strategy="simple")


def ner_entities(text: str) -> list[dict]:
    """Cross-lingual NER (PER / ORG / LOC) via XLM-RoBERTa. Returns [] if transformers is missing."""
    try:
        res = _ner_pipeline()(text[:1000])
    except Exception:
        return []
    return [{"text": r["word"], "label": r["entity_group"], "score": float(r["score"])} for r in res]


def analyse_text(text: str, use_transformers: bool = False) -> dict:
    return {
        "script": detect_script(text),
        "keywords": keyword_hits(text),
        "entities": regex_entities(text),
        "ner": ner_entities(text) if use_transformers else [],
    }
