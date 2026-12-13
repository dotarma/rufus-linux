"""Rufus .loc file parser and live localization manager (en-US / vi-VN)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict

I18N_DIR = Path(__file__).resolve().parent.parent / "i18n"

LANGUAGES = [
    ("en-US", "English (English)", "en_us.loc"),
    ("vi-VN", "Tiếng Việt (Vietnamese)", "vi_vn.loc"),
]


def _unescape_loc(text: str) -> str:
    return (
        text.replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace('\\"', '"')
        .replace("\\\\", "\\")
    )


def parse_loc_file(path: Path) -> Dict[str, str]:
    """Parse a Rufus .loc translation file (handles multi-line quoted strings)."""
    table: Dict[str, str] = {}
    if not path.exists():
        return table

    current_key: str | None = None
    chunks: list[str] = []

    key_re = re.compile(r'^t\s+(\S+)\s+"(.*)"\s*$')
    cont_re = re.compile(r'^\s+"(.*)"\s*$')

    with path.open("r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = raw_line.rstrip("\r\n")
            if not line or line.lstrip().startswith("#"):
                continue
            m = key_re.match(line)
            if m:
                if current_key is not None:
                    table[current_key] = _unescape_loc("".join(chunks))
                current_key = m.group(1)
                chunks = [m.group(2)]
                continue
            mc = cont_re.match(line)
            if mc and current_key is not None:
                chunks.append(mc.group(1))
                continue
            # Any other directive (g, l, v, etc.) closes current key
            if current_key is not None:
                table[current_key] = _unescape_loc("".join(chunks))
                current_key = None
                chunks = []

    if current_key is not None:
        table[current_key] = _unescape_loc("".join(chunks))
    return table


class Localizer:
    """Provides Rufus localization lookups with en-US fallback."""

    def __init__(self, lang: str = "en-US") -> None:
        self._tables: Dict[str, Dict[str, str]] = {}
        for code, _name, fname in LANGUAGES:
            self._tables[code] = parse_loc_file(I18N_DIR / fname)
        self.lang = lang if lang in self._tables else "en-US"

    def set_language(self, lang: str) -> None:
        if lang in self._tables:
            self.lang = lang

    def get(self, key: str, default: str | None = None) -> str:
        val = self._tables.get(self.lang, {}).get(key)
        if val is not None:
            return val
        val = self._tables.get("en-US", {}).get(key)
        if val is not None:
            return val
        return default if default is not None else key

    def fmt(self, key: str, *args: object, default: str | None = None) -> str:
        tmpl = self.get(key, default)
        if not args:
            return tmpl
        try:
            return tmpl % args
        except Exception:
            return tmpl
