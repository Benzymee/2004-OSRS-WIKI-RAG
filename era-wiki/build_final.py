"""Assemble the final 2004 Era Edition: era-cleaned pages with LLM-rewritten quest guides."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ERA_DB = HERE / "osrs_wiki_2004_era.db"
REWRITES = HERE / "quest_rewrites.jsonl"
FINAL_DB = HERE / "osrs_wiki_2004_final.db"

HEADER = (
    "# {title} — 2004-era guide\n\n"
    "Rewritten from era-filtered wiki content for the game as it was on 6 December 2004 "
    "(Monkey Madness era). Later content excluded.\n\n"
)


def main():
    if not REWRITES.exists():
        raise SystemExit("No quest_rewrites.jsonl found; run rewrite_quests.py first.")
    rewritten = {}
    for line in REWRITES.open(encoding="utf-8"):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        rewritten[record["title"]] = record["guide"]

    if FINAL_DB.exists():
        FINAL_DB.unlink()

    source = sqlite3.connect(ERA_DB)
    target = sqlite3.connect(FINAL_DB)
    target.execute("CREATE VIRTUAL TABLE pages USING fts5(title, text, tokenize='porter unicode61')")
    target.execute("CREATE TABLE page_info(title TEXT PRIMARY KEY, release_date TEXT, source TEXT)")

    used = 0
    for title, text, release in source.execute(
        "SELECT p.title, p.text, i.release_date FROM pages p JOIN page_info i ON p.title=i.title"
    ):
        if title in rewritten:
            text = HEADER.format(title=title) + rewritten[title]
            source_name = "era_rewrite"
            used += 1
        else:
            source_name = "era_cleaned"
        target.execute("INSERT INTO pages(title,text) VALUES(?,?)", (title, text))
        target.execute("INSERT INTO page_info VALUES(?,?,?)", (title, release, source_name))

    target.commit()
    stats = {
        "total_pages": source.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
        "rewritten_quest_guides": used,
        "rewrite_records_available": len(rewritten),
    }
    (HERE / "final_build_report.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    source.close()
    target.close()
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
