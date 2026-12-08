"""Stage clean: lọc rác, chuẩn hóa taxonomy/tên, gộp trùng lặp (theo config/cleaning.yaml).

Input : {work_dir}/01_split/<target_domain>.jsonl
Output: {work_dir}/02_clean/entities.jsonl   entity sạch, có _kg: levels, paths, name_norm, merged_ids, flags
        {work_dir}/02_clean/junk.jsonl       entity bị loại/đánh dấu rác
        {work_dir}/02_clean/merge_log.csv    id bị gộp -> id chính

Gộp trùng là tất định (deterministic): cùng input + config luôn cho cùng kết quả & cùng id chính.
"""
import csv
import re
from collections import Counter, defaultdict

from kg.common import iter_records, load_yaml, name_key, nfc, path_levels, write_jsonl


def _richness(r):
    """Số trường có dữ liệu — để chọn bản ghi chính khi gộp."""
    a = r.get("attrs") or {}
    filled = sum(1 for v in a.values() if v not in (None, "", [], {}))
    return filled + len(r.get("aliases") or []) + (1 if r.get("description") else 0)


def run(ctx):
    cfg = load_yaml(ctx.config_path("cleaning"))
    repl = [tuple(x) for x in cfg.get("normalize", {}).get("replacements", [])]
    junk_cfg = cfg.get("junk", {})
    junk_pats = [re.compile(p) for p in junk_cfg.get("name_patterns", [])]
    tax = cfg.get("taxonomy", {})
    strip_prefix = tax.get("strip_prefix", "—")
    rename = tax.get("rename") or {}
    placeholder = [re.compile(p) for p in tax.get("placeholder_patterns", [])]
    dd = cfg.get("dedup", {})

    src = ctx.work / "01_split" / f"{ctx.target_domain}.jsonl"
    kept, junk = [], []
    stats = Counter()

    for r in iter_records(src):
        stats["input"] += 1
        kg = r.setdefault("_kg", {})
        kg["flags"] = []
        name = nfc(r.get("canonical_name"))

        # 1. rác
        if any(p.search(name) for p in junk_pats):
            kg["flags"].append("junk")
            junk.append(r)
            stats["junk"] += 1
            if junk_cfg.get("action", "flag") == "drop":
                continue

        # 2. taxonomy
        levels = [rename.get(x, x) for x in path_levels((r.get("attrs") or {}).get("path"), strip_prefix)]
        if any(p.search(x) for p in placeholder for x in levels):
            kg["flags"].append("placeholder_category")
            stats["placeholder_category"] += 1
        kg["levels"] = levels
        kg["paths"] = [levels]

        # 3. tên
        kg["name"] = name
        kg["name_norm"] = name_key(name, repl)
        kg["merged_ids"] = []
        kept.append(r)

    # 4. gộp trùng
    merge_rows = []
    if dd.get("enabled", True):
        scope = dd.get("scope", "global")
        key_fn = {
            "global": lambda r: r["_kg"]["name_norm"],
            "same_l1": lambda r: (r["_kg"]["name_norm"], (r["_kg"]["levels"] or [""])[0]),
            "same_path": lambda r: (r["_kg"]["name_norm"], tuple(r["_kg"]["levels"])),
        }[scope]
        groups = defaultdict(list)
        for r in kept:
            groups[key_fn(r)].append(r)

        result = []
        for grp in groups.values():
            if len(grp) == 1:
                result.append(grp[0])
                continue
            grp.sort(key=lambda r: (-_richness(r), r["id"]))
            main, others = grp[0], grp[1:]
            mk = main["_kg"]
            aliases = set(main.get("aliases") or [])
            for o in others:
                mk["merged_ids"].append(o["id"])
                if o["_kg"]["levels"] not in mk["paths"]:
                    mk["paths"].append(o["_kg"]["levels"])
                if o["canonical_name"] != main["canonical_name"]:
                    aliases.add(o["canonical_name"])
                aliases.update(o.get("aliases") or [])
                merge_rows.append([o["id"], main["id"], o["canonical_name"], main["canonical_name"], scope])
            main["aliases"] = sorted(aliases)
            if len(mk["paths"]) > 1:
                mk["flags"].append("multi_category")
            stats["merge_groups"] += 1
            stats["merged_away"] += len(others)
            result.append(main)
        kept = result

    out = ctx.work / "02_clean"
    kept.sort(key=lambda r: r["id"])
    stats["output"] = write_jsonl(out / "entities.jsonl", kept)
    write_jsonl(out / "junk.jsonl", junk)
    with open(out / "merge_log.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["merged_id", "into_id", "merged_name", "into_name", "scope"])
        w.writerows(sorted(merge_rows))

    stats["multi_category"] = sum(1 for r in kept if "multi_category" in r["_kg"]["flags"])
    return dict(stats)
