"""UI strings for en / ar / tr, shared by Python exports and the study reader."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "i18n"


@lru_cache(maxsize=None)
def strings(lang: str) -> dict:
    base = json.loads((DIR / "en.json").read_text(encoding="utf-8"))
    if lang != "en" and (DIR / f"{lang}.json").exists():
        base.update(json.loads((DIR / f"{lang}.json").read_text(encoding="utf-8")))
    return base


def t(lang: str, key: str, **kw) -> str:
    s = strings(lang).get(key, key)
    try:
        return s.format(**kw) if kw else s
    except (KeyError, IndexError):
        return s
