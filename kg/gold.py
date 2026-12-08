"""Đọc gold set (docs/gold/*.csv) — dùng chung cho tools/gold_report.py và stage query_scope."""
import csv
import re
from collections import Counter
from pathlib import Path

# "relationship -> tên đích [N|K]"  hoặc  "relationship <- tên nguồn [N|K]"
REL = re.compile(r"^\s*(\w+)\s*(->|<-)\s*(.+?)\s*\[(N|K)\]\s*$")


def load_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def parse_relations(row):
    """-> (danh sách (rel, chiều, đích, căn cứ), danh sách mục sai định dạng)."""
    ok, bad = [], []
    for it in (row.get("expected_relations") or "").split("|"):
        if not it.strip():
            continue
        m = REL.match(it)
        if m:
            ok.append(m.groups())
        else:
            bad.append(it)
    return ok, bad


def relation_basis(rows):
    """Counter[(rel, 'N'|'K')] trên toàn bộ gold set."""
    c = Counter()
    for r in rows:
        for rel, _, _, basis in parse_relations(r)[0]:
            c[(rel, basis)] += 1
    return c
