"""Tổng hợp gold set (docs/gold/gold_sample.csv) -> docs/gold/gold_report.md

  python tools/gold_report.py

Đọc nhãn, đếm quan hệ theo loại & căn cứ ([N] từ tên/taxonomy, [K] tri thức ngoài), kiểm tra quan hệ
có trong ontology không, gom các ontology_gap. Nếu đã chạy pipeline (data/03_nodes), so sánh
expected_node_type / expected_is_series với kết quả ánh xạ thật -> độ chính xác.
Chạy lại mỗi khi sửa nhãn hoặc sửa config.
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from kg.gold import REL  # noqa: E402
from kg.ontology import Ontology  # noqa: E402


def load_predictions():
    """id -> (nhãn dự đoán 'Type:Subtype' | 'reify:x' | 'NonEntity' | <DOMAIN khác>, is_series)."""
    d = BASE / "data"
    pred = {}
    for name in ("nodes", "reify_pending", "excluded", "unmapped"):
        p = d / "03_nodes" / f"{name}.jsonl"
        if not p.exists():
            return None
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            kg = r["_kg"]
            if kg.get("reify"):
                lab = f"reify:{kg['reify']}"
            elif kg.get("node_type") is None:
                lab = "UNMAPPED"
            else:
                lab = kg["node_type"] + (f":{kg['subtype']}" if kg.get("subtype") else "")
            val = (lab, bool((kg.get("props") or {}).get("is_series")))
            pred[r["id"]] = val
            for mid in kg.get("merged_ids") or []:   # entity bị gộp -> theo bản chính
                pred[mid] = val
    for p in (d / "01_split").glob("*.jsonl"):       # entity bị chia sang domain khác
        dom = p.stem
        for line in open(p, encoding="utf-8"):
            i = json.loads(line)["id"]
            pred.setdefault(i, (dom, False))
    return pred


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=BASE / "docs/gold/gold_sample.csv")
    ap.add_argument("--out", default=BASE / "docs/gold/gold_report.md")
    args = ap.parse_args()
    src, out = Path(args.gold), Path(args.out)
    onto = Ontology(BASE / "config/ontology.yaml")
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))

    rel_basis = Counter()
    by_stratum = defaultdict(lambda: Counter())
    unknown_rel, bad_format = [], []
    gaps, issues = defaultdict(list), defaultdict(list)
    n_with_rel = 0
    for r in rows:
        items = [x for x in (r["expected_relations"] or "").split("|") if x.strip()]
        n_with_rel += bool(items)
        st = r["stratum"].split(":")[0]
        for it in items:
            m = REL.match(it)
            if not m:
                bad_format.append((r["name"], it))
                continue
            rel, _, _, basis = m.groups()
            if rel not in onto.rels:
                unknown_rel.append((r["name"], rel))
            rel_basis[(rel, basis)] += 1
            by_stratum[st][basis] += 1
        for g in [x.strip() for x in re.split(r";", r.get("ontology_gap") or "") if x.strip()]:
            gaps[g].append(r["name"])
        if (r.get("mapping_issue") or "").strip():
            issues[r["mapping_issue"].strip()].append(r["name"])

    total_n = sum(v for (_, b), v in rel_basis.items() if b == "N")
    total_k = sum(v for (_, b), v in rel_basis.items() if b == "K")
    total = total_n + total_k or 1
    labeled_by = Counter(r.get("labeled_by", "") for r in rows)

    L = ["# Báo cáo gold set\n",
         f"> Sinh tự động từ `docs/gold/{src.name}` bằng `python tools/gold_report.py`. Người gán nhãn: "
         + ", ".join(f"{k or '?'} ({v})" for k, v in labeled_by.items()) + "\n",
         "## Tổng quan\n",
         f"- {len(rows)} entity, {n_with_rel} entity có ít nhất 1 quan hệ ({100 * n_with_rel // len(rows)}%)",
         f"- {total_n + total_k} quan hệ: **[N] từ tên/taxonomy {total_n} ({100 * total_n // total}%)**, "
         f"**[K] cần tri thức ngoài {total_k} ({100 * total_k // total}%)**",
         f"- Quan hệ không có trong ontology: {len(unknown_rel)}; sai định dạng: {len(bad_format)}\n",
         "## Quan hệ theo loại\n", "| Relationship | [N] | [K] | Tổng |", "|---|---|---|---|"]
    for rel in sorted({k for k, _ in rel_basis}, key=lambda x: -(rel_basis[(x, 'N')] + rel_basis[(x, 'K')])):
        n, k = rel_basis[(rel, "N")], rel_basis[(rel, "K")]
        L.append(f"| `{rel}` | {n} | {k} | {n + k} |")
    L += ["", "## Theo node type\n", "| Node type | [N] | [K] |", "|---|---|---|"]
    for st, c in sorted(by_stratum.items()):
        L.append(f"| {st} | {c['N']} | {c['K']} |")

    def section(title, d):
        L.extend(["", f"## {title} ({sum(len(v) for v in d.values())} lượt, {len(d)} loại)\n",
                  "| Nội dung | Số entity | Ví dụ |", "|---|---|---|"])
        for k, v in sorted(d.items(), key=lambda x: -len(x[1])):
            L.append(f"| {k} | {len(v)} | {'; '.join(v[:3])} |")

    section("Ontology còn thiếu (ontology_gap)", gaps)
    if issues:
        section("Ánh xạ node type / domain cần sửa (mapping_issue)", issues)

    # ---------------------------------------------------------- so với pipeline
    pred = load_predictions()
    type_acc = series_acc = None
    if pred is not None and rows and "expected_node_type" in rows[0]:
        ok_t, mism_t, ok_s, mism_s, n_s = 0, [], 0, [], 0
        for r in rows:
            exp = r["expected_node_type"].strip()
            got, got_series = pred.get(r["id"], ("MISSING", False))
            if exp == got:
                ok_t += 1
            else:
                mism_t.append((r["name"], exp, got))
            es = (r.get("expected_is_series") or "").strip()
            if es in ("yes", "no") and got.startswith("Event"):
                n_s += 1
                if (es == "yes") == got_series:
                    ok_s += 1
                else:
                    mism_s.append((r["name"], es, "yes" if got_series else "no"))
        type_acc = ok_t / len(rows)
        series_acc = ok_s / n_s if n_s else None
        L += ["", "## So với kết quả pipeline (data/03_nodes)\n",
              f"- **Node type đúng: {ok_t}/{len(rows)} ({100 * type_acc:.1f}%)**",
              f"- **is_series đúng: {ok_s}/{n_s} ({100 * (series_acc or 0):.1f}%)** (trên các entity Event)\n"]
        if mism_t:
            L += ["### Node type sai\n", "| Entity | Kỳ vọng | Pipeline |", "|---|---|---|"]
            L += [f"| {n} | {e} | {g} |" for n, e, g in mism_t]
        if mism_s:
            L += ["", "### is_series sai\n", "| Entity | Kỳ vọng | Pipeline |", "|---|---|---|"]
            L += [f"| {n} | {e} | {g} |" for n, e, g in mism_s]
    if unknown_rel or bad_format:
        L += ["", "## Lỗi nhãn\n"] + [f"- relationship lạ `{rel}`: {n}" for n, rel in unknown_rel] \
             + [f"- sai định dạng: {n}: `{it}`" for n, it in bad_format]
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    msg = (f"Đã ghi {out}: {total_n + total_k} quan hệ ([N] {total_n}, [K] {total_k}), "
           f"{len(gaps)} loại gap, {len(unknown_rel) + len(bad_format)} lỗi nhãn")
    if type_acc is not None:
        msg += f", node type đúng {100 * type_acc:.1f}%"
        if series_acc is not None:
            msg += f", is_series đúng {100 * series_acc:.1f}%"
    print(msg)


if __name__ == "__main__":
    main()
