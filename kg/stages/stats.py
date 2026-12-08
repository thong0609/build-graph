"""Stage stats: thống kê entity sạch và so sánh với lần chạy trước.

Input : {work_dir}/02_clean/entities.jsonl
Output: thống kê trả về run_pipeline (ghi vào runs/<timestamp>/summary.json)
        {work_dir}/state/snapshot.json  (id -> source_hash, để lần sau biết entity mới/đổi/bị xóa)
"""
import json
import re
from collections import Counter

from kg.common import iter_records, write_json

YEAR = re.compile(r"\b(1[89]\d\d|20[0-3]\d)\b")
EDITION = re.compile(r"(lần thứ\s*\w+|\bkỳ\s*\d+|\bmùa\s*\d+|\bseason\s*\d+|\bkhóa\s*[IVXLC\d]+)", re.I)
ADMIN = re.compile(r"(tỉnh|thành phố|tp\.|quận|huyện|thị xã|\bxã\b|phường|hà nội|hcm|đà nẵng|hải phòng|cần thơ)", re.I)


def run(ctx):
    recs = list(iter_records(ctx.work / "02_clean" / "entities.jsonl"))
    n = len(recs) or 1
    share = lambda k: {"count": k, "pct": round(100 * k / n, 1)}

    a_has = lambda r, *keys: any((r.get("attrs") or {}).get(k) not in (None, "", [], {}) for k in keys)
    completeness = {
        "description": share(sum(1 for r in recs if r.get("description") or a_has(r, "description", "describe"))),
        "aliases": share(sum(1 for r in recs if r.get("aliases") or a_has(r, "aka"))),
        "where": share(sum(1 for r in recs if a_has(r, "where"))),
        "sources": share(sum(1 for r in recs if a_has(r, "sources", "source_url", "entity_source_url"))),
    }
    l1 = Counter((r["_kg"]["levels"] or ["?"])[0] for r in recs)
    tier = Counter((r.get("attrs") or {}).get("tier") for r in recs)
    flags = Counter(f for r in recs for f in r["_kg"]["flags"])
    names = [r["_kg"]["name"] for r in recs]
    from_name = {
        "year": share(sum(1 for x in names if YEAR.search(x))),
        "edition": share(sum(1 for x in names if EDITION.search(x))),
        "admin_location": share(sum(1 for x in names if ADMIN.search(x))),
    }

    # So sánh với lần chạy trước
    snap_path = ctx.work / "state" / "snapshot.json"
    prev = json.load(open(snap_path, encoding="utf-8")) if snap_path.exists() else None
    cur = {r["id"]: r["_kg"]["source_hash"] for r in recs}
    if prev is None:
        diff = {"first_run": True}
    else:
        diff = {
            "new": sum(1 for i in cur if i not in prev),
            "changed": sum(1 for i, h in cur.items() if i in prev and prev[i] != h),
            "removed": sum(1 for i in prev if i not in cur),
            "unchanged": sum(1 for i, h in cur.items() if prev.get(i) == h),
        }
    write_json(snap_path, cur)

    return {
        "entities": len(recs),
        "completeness": completeness,
        "tier": dict(tier.most_common()),
        "l1": dict(l1.most_common()),
        "flags": dict(flags),
        "extractable_from_name": from_name,
        "diff_vs_previous_run": diff,
    }
