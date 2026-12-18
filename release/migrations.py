"""Expand/contract checker. Destructive changes must ship in a later release than the code change."""
from __future__ import annotations

import re

RULES = [
    (re.compile(r"\bDROP\s+(TABLE|COLUMN)\b", re.I), "DROP removes data old tasks may still read; do it in the contract release"),
    (re.compile(r"\bRENAME\s+(COLUMN|TO)\b", re.I), "RENAME breaks old code; add the new column, dual-write, then drop the old one later"),
    (re.compile(r"\bALTER\s+COLUMN\s+\w+\s+SET\s+NOT\s+NULL\b", re.I), "SET NOT NULL fails for old code that omits the column"),
    (re.compile(r"\bADD\s+COLUMN\s+\w+\s+\w+(?:\([^)]*\))?\s+NOT\s+NULL(?!\s+DEFAULT)", re.I), "NOT NULL column needs a DEFAULT for old writers"),
]


def check(sql: str, contract_release: bool = False) -> list[str]:
    if contract_release:
        return []
    return [msg for rx, msg in RULES if rx.search(sql)]
