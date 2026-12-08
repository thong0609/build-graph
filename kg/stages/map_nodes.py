"""Stage map_nodes: gán node_type/subtype cho entity theo config/node_type_mapping.yaml.

Input : {work_dir}/02_clean/entities.jsonl
Output: {work_dir}/03_nodes/nodes.jsonl          entity thành node (_kg.node_type, _kg.subtype, _kg.mapping_rule)
        {work_dir}/03_nodes/reify_pending.jsonl  entity mô tả quan hệ, chờ tách ở bước 4 (_kg.reify)
        {work_dir}/03_nodes/excluded.jsonl       entity bị loại (NonEntity...)
        {work_dir}/03_nodes/unmapped.jsonl       entity chưa có rule -> cần bổ sung mapping
        {work_dir}/03_nodes/node_type_report.csv số lượng theo node_type/subtype & L1

Dừng ngay nếu ontology/mapping không nhất quán (lint lỗi).
"""
import csv
from collections import Counter

from kg.common import iter_records, load_yaml, write_jsonl
from kg.ontology import Ontology
from kg.rules import first_match, match


def run(ctx):
    onto = Ontology(ctx.config_path("ontology"))
    mapping = load_yaml(ctx.config_path("node_type_mapping"))
    errors = onto.lint(mapping)
    if errors:
        raise SystemExit("Ontology/mapping lỗi:\n  - " + "\n  - ".join(errors))
    rules = mapping.get("rules", [])
    refinements = mapping.get("refinements", [])

    buckets = {"nodes": [], "reify_pending": [], "excluded": [], "unmapped": []}
    by_type, by_rule, report, by_refine, series = Counter(), Counter(), Counter(), Counter(), Counter()
    for r in iter_records(ctx.work / "02_clean" / "entities.jsonl"):
        kg = r["_kg"]
        for k in ("node_type", "subtype", "mapping_rule", "reify", "refinements", "props"):
            kg.pop(k, None)
        rule = first_match(rules, r, kg["levels"])
        l1 = (kg["levels"] or ["?"])[0]
        if rule is None:
            kg.update(node_type=None, subtype=None, mapping_rule=None)
            buckets["unmapped"].append(r)
            key = ("UNMAPPED", "")
        elif rule.get("reify"):
            kg.update(node_type=None, subtype=None, mapping_rule=rule["name"], reify=rule["reify"])
            buckets["reify_pending"].append(r)
            key = (f"reify:{rule['reify']}", "")
        else:
            kg.update(node_type=rule["node_type"], subtype=rule.get("subtype"), mapping_rule=rule["name"],
                      props=dict(rule.get("set") or {}), refinements=[])
            if not rule.get("exclude"):
                for rf in refinements:  # mọi refinement khớp đều áp dụng
                    if match(rf.get("when"), r, kg["levels"]) and not (rf.get("unless") and match(rf["unless"], r, kg["levels"])):
                        if rf.get("node_type"):
                            kg["node_type"], kg["subtype"] = rf["node_type"], rf.get("subtype")
                        kg["props"].update(rf.get("set") or {})
                        kg["refinements"].append(rf["name"])
                        by_refine[rf["name"]] += 1
                if kg["props"].get("is_series"):
                    series[kg["subtype"]] += 1
            buckets["excluded" if rule.get("exclude") else "nodes"].append(r)
            key = (kg["node_type"], kg["subtype"] or "")
        by_type[key] += 1
        by_rule[kg["mapping_rule"] or "UNMAPPED"] += 1
        report[(key, l1)] += 1

    out = ctx.work / "03_nodes"
    for name, recs in buckets.items():
        write_jsonl(out / f"{name}.jsonl", recs)
    with open(out / "node_type_report.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["node_type", "subtype", "L1", "count"])
        for ((t, s), l1), n in sorted(report.items()):
            w.writerow([t, s, l1, n])

    # Kiểm tra node Award đích của reification có tồn tại trong dữ liệu
    award_names = {r["_kg"]["name"] for r in buckets["nodes"] if r["_kg"]["node_type"] == "Award"}
    missing_awards = sorted({a for rf in onto.reification.values()
                             for a in (rf.get("award_by_leaf") or {}).values() if a not in award_names})

    return {
        "counts": {k: len(v) for k, v in buckets.items()},
        "by_node_type": {f"{t}:{s}" if s else t: n for (t, s), n in sorted(by_type.items(), key=lambda x: -x[1])},
        "rules_never_matched": [r["name"] for r in rules if by_rule[r["name"]] == 0],
        "refinements_applied": dict(by_refine),
        "refinements_never_matched": [r["name"] for r in refinements if by_refine[r["name"]] == 0],
        "is_series_by_subtype": dict(series.most_common()),
        "reification_awards_missing_in_data": missing_awards,
    }
