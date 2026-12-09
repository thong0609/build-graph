"""Đánh giá relationship tự động (data/05_graph) so với nhãn gold (docs/gold/gold_sample.csv).

  python tools/eval_relations.py                    # -> docs/gold/relation_eval.md
  python tools/eval_relations.py --gold <csv> --out <md>

Cách chấm:
  - Recall: mỗi nhãn "rel -> Đích [N|K]" của entity gold được coi là tìm thấy nếu graph có cạnh cùng loại, cùng chiều
    từ node tương ứng (theo id gốc / id đã gộp / entity đã tách) tới node có tên khớp (khóa chuẩn hóa trùng hoặc chứa nhau).
  - Với Location: đích cụ thể hơn hoặc tổng quát hơn trên cùng nhánh hành chính vẫn tính là khớp
    (truy vấn dùng LOCATED_IN* nên "Huyện A" thay cho "Tỉnh B chứa A" vẫn trả lời đúng).
  - Precision (ước lượng): cạnh tự động của các entity gold (trừ instance_of/subcategory_of) khớp một nhãn gold.
    Nhãn gold có thể chưa liệt kê đủ -> precision là CẬN DƯỚI.
"""
import argparse
import re
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from kg.common import load_yaml  # noqa: E402
from kg.gold import load_rows, parse_relations  # noqa: E402
from kg.stages.resolve import KeyMaker  # noqa: E402
from kg.gazetteer import core_name  # noqa: E402

SKIP = {"instance_of", "subcategory_of"}
ADMIN_WORDS = re.compile(r"\b(tỉnh|thành phố)\s+")


def loose(k):
    """Bỏ "tỉnh"/"thành phố" đứng trước tên tỉnh: "sở y tế tỉnh đồng tháp" ~ "sở y tế đồng tháp"."""
    return ADMIN_WORDS.sub("", k).strip()


def _rel(p):
    """Đường dẫn tương đối so với thư mục dự án (không ghi đường dẫn máy vào báo cáo)."""
    p = Path(p).resolve()
    try:
        return p.relative_to(BASE).as_posix()
    except ValueError:
        return p.name


def evaluate(gold, graph, out, rules_path=None, cleaning_path=None):
    """Chấm graph (thư mục chứa nodes/relationships.jsonl) so với file gold, ghi báo cáo `out`, trả về số liệu tóm tắt."""
    args = argparse.Namespace(gold=gold, graph=graph, out=out)
    rules = load_yaml(rules_path or BASE / "config/relation_rules.yaml")
    km = KeyMaker(rules.get("resolve", {}), load_yaml(cleaning_path or BASE / "config/cleaning.yaml"))

    nodes = {}
    owner = {}
    for line in open(Path(args.graph) / "nodes.jsonl", encoding="utf-8"):
        n = json.loads(line)
        nodes[n["id"]] = n
        for sid in n.get("source_ids") or []:
            owner.setdefault(sid, n["id"])
    out_e, in_e = defaultdict(list), defaultdict(list)
    loc_parent = defaultdict(set)
    ev_parent = defaultdict(set)          # sub_event_of / part_of: cấp cha (để chấm "đúng nhưng tổng quát hơn")
    for line in open(Path(args.graph) / "relationships.jsonl", encoding="utf-8"):
        r = json.loads(line)
        out_e[r["source"]].append(r)
        in_e[r["target"]].append(r)
        if r["type"] == "located_in" and nodes[r["source"]]["node_type"] == "Location":
            loc_parent[r["source"]].add(r["target"])
        if r["type"] in ("sub_event_of", "part_of"):
            ev_parent[(r["type"], r["source"])].add(r["target"])

    def anc(u):
        seen, st = set(), list(loc_parent.get(u, ()))
        while st:
            p = st.pop()
            if p not in seen:
                seen.add(p)
                st.extend(loc_parent.get(p, ()))
        return seen

    def keys(n):
        ks = set()
        for nm in [n["name"]] + list(n.get("aliases") or []):
            ks.add(km.key(nm))
            if n["node_type"] == "Location":
                ks.add(km.key(core_name(nm)))
        return {k for k in ks if k} | {loose(k) for k in ks if k and len(loose(k).split()) >= 2}

    def name_match(gold_name, n):
        g = {km.key(gold_name), km.key(core_name(gold_name))}
        g |= {loose(k) for k in g if k and len(loose(k).split()) >= 2}
        for k in keys(n):
            for gk in g:
                if not gk:
                    continue
                if gk == k or (len(gk.split()) >= 2 and len(k.split()) >= 2 and (f" {gk} " in f" {k} " or f" {k} " in f" {gk} ")):
                    return True
        return False

    def match(gold_name, n):
        if name_match(gold_name, n):
            return True
        if n["node_type"] == "Location":       # cùng nhánh hành chính
            for a in anc(n["id"]):
                if name_match(gold_name, nodes[a]):
                    return True
        return False

    loc_by_key = defaultdict(set)
    for n in nodes.values():
        if n["node_type"] == "Location":
            loc_by_key[km.key(core_name(n["name"]))].add(n["id"])

    by_name = defaultdict(set)
    for n in nodes.values():
        if n["node_type"] != "Location":
            by_name[km.key(n["name"])].add(n["id"])

    def h_anc(rtype, u):
        seen, st = set(), list(ev_parent.get((rtype, u), ()))
        while st:
            p = st.pop()
            if p not in seen:
                seen.add(p)
                st.extend(ev_parent.get((rtype, p), ()))
        return seen

    def coarser(gold_name, t, rtype):
        """Đích tự động là cấp trên của đích gold (kém cụ thể hơn nhưng vẫn đúng): theo cây hành chính,
        hoặc theo chuỗi sub_event_of / part_of trong graph (vd Trận X -> Kháng chiến Y thay cho Chiến dịch Z ⊂ Y)."""
        if t["node_type"] == "Location":
            return any(t["id"] in anc(g) for g in loc_by_key.get(km.key(core_name(gold_name)), ()))
        if rtype in ("sub_event_of", "part_of"):
            return any(t["id"] in h_anc(rtype, g) for g in by_name.get(km.key(gold_name), ()))
        return False

    rows = load_rows(args.gold)
    gold_n = Counter()
    found = Counter()
    found_basis = Counter()
    basis_n = Counter()
    ext_n, ext_ok = Counter(), Counter()
    misses, fps = defaultdict(list), defaultdict(list)
    for r in rows:
        nid = owner.get(r["id"])
        rels, _ = parse_relations(r)
        if nid is None:
            for rel, _, tgt, b in rels:
                gold_n[rel] += 1
                basis_n[(rel, b)] += 1
                misses[rel].append(f"{r['name']} → {tgt} (entity không có trong graph)")
            continue
        labels = []
        for rel, d, tgt, b in rels:
            gold_n[rel] += 1
            basis_n[(rel, b)] += 1
            edges = out_e[nid] if d == "->" else in_e[nid]
            other = "target" if d == "->" else "source"
            hit = any(e["type"] == rel and match(tgt, nodes[e[other]]) for e in edges)
            labels.append((rel, d, tgt))
            if hit:
                found[rel] += 1
                found_basis[(rel, b)] += 1
            else:
                misses[rel].append(f"{r['name']} → {tgt} [{b}]")
        for e in out_e[nid]:
            if e["type"] in SKIP:
                continue
            ext_n[e["type"]] += 1
            t = nodes[e["target"]]
            ok = any(rel == e["type"] and d == "->" and (match(tgt, t) or coarser(tgt, t, e["type"])) for rel, d, tgt in labels)
            if ok:
                ext_ok[e["type"]] += 1
            else:
                fps[e["type"]].append(f"{r['name']} → {t['name']} ({e['method']}/{e['rule']})")

    rels_all = sorted(set(gold_n) | set(ext_n), key=lambda x: (-(gold_n[x] + ext_n[x]), x))
    L = ["# Đánh giá relationship tự động so với gold set\n",
         f"> Sinh bằng `python tools/eval_relations.py` (hoặc stage `evaluate`) từ `{Path(args.gold).name}` và `{_rel(args.graph)}`. "
         "Precision là cận dưới vì nhãn gold có thể chưa đủ.\n",
         "## Tổng hợp\n"]
    tg, tf = sum(gold_n.values()), sum(found.values())
    tn = sum(v for (k, b), v in basis_n.items() if b == "N")
    tfn = sum(v for (k, b), v in found_basis.items() if b == "N")
    te, to = sum(ext_n.values()), sum(ext_ok.values())
    L += [f"- **Recall toàn bộ: {tf}/{tg} ({100 * tf / max(1, tg):.1f}%)**",
          f"- **Recall nhãn [N] (suy được từ tên): {tfn}/{tn} ({100 * tfn / max(1, tn):.1f}%)**",
          f"- **Precision (cận dưới): {to}/{te} ({100 * to / max(1, te):.1f}%)**\n",
          "| Relationship | Gold | Tìm thấy | Recall | Recall [N] | Cạnh tự động | Khớp gold | Precision |",
          "|---|---|---|---|---|---|---|---|"]
    for rel in rels_all:
        nN = basis_n[(rel, "N")]
        L.append(f"| `{rel}` | {gold_n[rel]} | {found[rel]} | {100 * found[rel] / max(1, gold_n[rel]):.0f}% | "
                 f"{(f'{100 * found_basis[(rel, chr(78))] / nN:.0f}%' if nN else '—')} | {ext_n[rel]} | {ext_ok[rel]} | "
                 f"{(f'{100 * ext_ok[rel] / ext_n[rel]:.0f}%' if ext_n[rel] else '—')} |")
    L += ["", "## Nhãn gold chưa tìm thấy\n"]
    for rel in rels_all:
        if misses[rel]:
            L.append(f"**{rel}** ({len(misses[rel])})\n")
            L += [f"- {m}" for m in misses[rel]]
            L.append("")
    L += ["## Cạnh tự động không khớp nhãn gold (sai, hoặc gold thiếu)\n"]
    for rel in rels_all:
        if fps[rel]:
            L.append(f"**{rel}** ({len(fps[rel])})\n")
            L += [f"- {m}" for m in fps[rel]]
            L.append("")
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"gold_file": Path(gold).name, "report": str(out), "gold": tg, "found": tf, "gold_N": tn, "found_N": tfn,
            "auto_edges": te, "auto_ok": to, "recall": tf / max(1, tg), "recall_N": tfn / max(1, tn),
            "precision_lb": to / max(1, te),
            "by_type": {rel: {"gold": gold_n[rel], "found": found[rel], "auto": ext_n[rel], "ok": ext_ok[rel]}
                        for rel in rels_all}}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=BASE / "docs/gold/gold_sample.csv")
    ap.add_argument("--graph", default=BASE / "data/05_graph")
    ap.add_argument("--out", default=BASE / "docs/gold/relation_eval.md")
    a = ap.parse_args()
    r = evaluate(a.gold, a.graph, a.out)
    print(f"Đã ghi {a.out}: recall {100 * r['recall']:.1f}% (nhãn [N] {100 * r['recall_N']:.1f}%), "
          f"precision ≥ {100 * r['precision_lb']:.1f}%")


if __name__ == "__main__":
    main()
