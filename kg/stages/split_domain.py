"""Stage split_domain: gán mỗi entity vào đúng 1 domain theo config/domain_rules.yaml.

Input : các file trong `inputs` (pipeline.yaml)
Output: {work_dir}/01_split/<DOMAIN>.jsonl  (mỗi domain một file, đã thêm _kg.domain)
        {work_dir}/01_split/domain_mapping_report.csv
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

from kg.common import expand_inputs, iter_records, load_yaml, path_levels, record_hash, write_jsonl
from kg.rules import first_match


def assign_domain(rec, rules, default):
    levels = path_levels((rec.get("attrs") or {}).get("path"))
    rule = first_match(rules, rec, levels)
    if rule:
        return rule["domain"], rule.get("name", "?"), levels
    return default, "default", levels


def run(ctx):
    cfg = load_yaml(ctx.config_path("domain_rules"))
    rules, default = cfg.get("rules", []), cfg["default"]
    domains = list(cfg["domains"])

    # Đọc input; id trùng giữa các file -> bản sau ghi đè
    records, overridden = {}, 0
    files = expand_inputs(ctx.cfg["inputs"], ctx.base_dir)
    for f in files:
        for r in iter_records(f):
            if r["id"] in records:
                overridden += 1
            records[r["id"]] = r

    by_domain = defaultdict(list)
    by_rule = Counter()
    groups = defaultdict(Counter)
    for r in records.values():
        dom, rule, levels = assign_domain(r, rules, default)
        r["_kg"] = {"domain": dom, "domain_rule": rule, "source_hash": record_hash(r)}
        by_domain[dom].append(r)
        by_rule[(dom, rule)] += 1
        groups[tuple((levels + ["", ""])[:2])][dom] += 1

    out_dir = ctx.work / "01_split"
    for dom in domains:
        write_jsonl(out_dir / f"{dom}.jsonl", sorted(by_domain[dom], key=lambda r: r["id"]))

    with open(out_dir / "domain_mapping_report.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["L1", "L2", *domains, "total"])
        for (l1, l2), c in sorted(groups.items()):
            w.writerow([l1, l2, *[c[d] for d in domains], sum(c.values())])

    return {
        "input_files": [str(Path(f).name) for f in files],
        "input_entities": len(records),
        "ids_overridden_by_later_file": overridden,
        "by_domain": {d: len(by_domain[d]) for d in domains},
        "by_rule": {f"{d}:{r}": n for (d, r), n in sorted(by_rule.items())},
    }
