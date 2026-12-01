#!/usr/bin/env python3
"""Resolve an archive entity to its page in the 2004-era wiki edition.

The archive holds server facts; the era wiki holds prose. This module bridges the
two so one lookup can return both. It reads the era databases read-only and
degrades quietly when they are absent.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ERA = HERE.parent / "era-wiki"
PAGES_DB = ERA / "osrs_wiki_2004_final.db"

_titles: list[str] | None = None
_index: dict[str, str] | None = None
_sorted: list[tuple[str, str]] | None = None


def available() -> bool:
    return PAGES_DB.is_file()


def _norm(text: str) -> str:
    text = text.lower().replace("_", " ")
    text = re.sub(r"\[\[|\]\]|'''|''", "", text)
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def titles() -> list[str]:
    global _titles
    if _titles is None:
        if not available():
            _titles = []
        else:
            con = sqlite3.connect(f"file:{PAGES_DB}?mode=ro", uri=True)
            _titles = [row[0] for row in con.execute("SELECT title FROM pages")]
            con.close()
    return _titles


def _build() -> None:
    """Normalise every title once, so lookups do not re-scan the edition."""
    global _index, _sorted
    if _index is not None:
        return
    _index, pairs = {}, []
    for title in titles():
        norm = _norm(title)
        if not norm:
            continue
        _index.setdefault(norm, title)
        pairs.append((norm, title))
    pairs.sort()
    _sorted = pairs


def resolve(name: str) -> str | None:
    """Best page title for an entity name, or None when nothing fits."""
    if not available() or not name:
        return None
    target = _norm(name)
    if not target:
        return None
    _build()
    if target in _index:
        return _index[target]

    import bisect
    start = bisect.bisect_left(_sorted, (target, ""))
    candidates = []
    for norm, title in _sorted[start:start + 200]:
        if not norm.startswith(target + " ") and norm != target:
            break
        candidates.append(title)
    if not candidates:
        candidates = [title for norm, title in _sorted
                      if target.startswith(norm + " ")][:40]
    if candidates:
        plain = [t for t in candidates if "(" not in t] or candidates
        return sorted(plain, key=lambda t: (len(t), t))[0]
    return None


def excerpt(title: str, limit: int = 700) -> str:
    """First readable stretch of a page, with wiki markup flattened."""
    con = sqlite3.connect(f"file:{PAGES_DB}?mode=ro", uri=True)
    row = con.execute("SELECT text FROM pages WHERE title = ? COLLATE NOCASE", (title,)).fetchone()
    con.close()
    if not row or not row[0]:
        return ""
    text = row[0]
    text = re.sub(r"\{\|[^{}]*\|\}", " ", text)          # tables
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)  # links
    text = re.sub(r"\{\{[^{}]*\}\}", " ", text)          # templates
    text = re.sub(r"'''|''", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"^\s*This page describes the game as it was up to.*?removed\.\s*", "", text)
    text = re.split(r"\s*={2,}", text)[0]            # stop at the first section heading
    text = re.sub(r"\}\}|\{\{", " ", text)
    text = re.sub(r"\s*\|\s*[a-z0-9_]+ ?= ?", "; ", text)  # leftover template params
    text = re.sub(r"\s*\| ?", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        cut = text.rfind(". ", 0, limit)
        text = text[: cut + 1] if cut > limit // 2 else text[:limit].rstrip() + " ..."
    return text


def page(name: str) -> dict | None:
    title = resolve(name)
    if not title:
        return None
    return {"title": title, "excerpt": excerpt(title)}
