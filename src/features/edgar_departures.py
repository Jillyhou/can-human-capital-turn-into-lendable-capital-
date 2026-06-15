"""SEC EDGAR 8-K Item 5.03 and 5.02 executive departure parser."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

_ITEM530_RE = re.compile(r"Item\s+5\.03(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)
_ITEM502_RE = re.compile(r"Item\s+5\.02(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)

_TITLE_EXEC_RE = re.compile(
    r"(chief\s+executive\s+officer|ceo|chief\s+financial\s+officer|cfo|"
    r"chief\s+operating\s+officer|coo|president|executive\s+chair|vice\s+chair|"
    r"senior\s+vice\s+president|vice\s+president)\b",
    re.I,
)


def _parse_block(text: str, pattern: re.Pattern) -> list[dict]:
    out: list[dict] = []
    m = pattern.search(text)
    if not m:
        return out
    chunk = m.group(1)
    for line in chunk.splitlines():
        clean = line.strip()
        if not clean or len(clean) > 500:
            continue
        if _TITLE_EXEC_RE.search(clean) or re.search(r"depart|resign|retire|step\s+down|transition", clean, re.I):
            out.append({"raw": clean})
    return out


def parse_8k_text(text: str) -> list[dict]:
    """Parse 8-K for executive departure signals from Item 5.02 and 5.03."""
    hits = _parse_block(text, _ITEM502_RE)
    if not hits:
        hits = _parse_block(text, _ITEM530_RE)
    return hits
