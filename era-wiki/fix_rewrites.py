"""Remove residual post-2004 terms from the LLM-generated quest guides."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATH = HERE / "quest_rewrites.jsonl"

DROP = (
    "osrs", "old school", "league", "demonic pacts", "grand exchange",
    "dragon scimitar", "monkey madness ii", "stamina potion",
    "experience points (construction)", "experience points (farming)",
    "experience (construction)", "experience (farming)",
    "(construction)", "(farming)", "(slayer)", "(hunter)",
)


def main():
    backup = HERE / "quest_rewrites.raw.jsonl"
    if not backup.exists():
        shutil.copy2(PATH, backup)

    kept_lines = 0
    dropped_lines = 0
    records = []
    for line in PATH.open(encoding="utf-8"):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        output = []
        for text_line in record["guide"].split("\n"):
            low = text_line.lower()
            if any(term in low for term in DROP):
                dropped_lines += 1
                continue
            if "slayer" in low and "dragon slayer" not in low:
                dropped_lines += 1
                continue
            output.append(text_line)
        record["guide"] = "\n".join(output).strip()
        records.append(record)
        kept_lines += len(output)

    with PATH.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"guides={len(records)} kept_lines={kept_lines} dropped_lines={dropped_lines}")


if __name__ == "__main__":
    main()
