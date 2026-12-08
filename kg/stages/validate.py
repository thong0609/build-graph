"""Stage validate (Bước 5): kiểm tra graph theo ontology, loại cạnh lỗi, phá chu trình, lấy mẫu kiểm tra tay.

Input : {work}/05_graph/{nodes,relationships}.jsonl; config/ontology.yaml; config/validation.yaml
Output: {work}/06_validated/nodes.jsonl, relationships.jsonl  (graph sạch, dùng cho ingest)
        {work}/06_validated/violations.jsonl                  (mọi vi phạm + hành động đã áp dụng)
        docs/validation_report.md                             (sinh tự động, không sửa tay)
        docs/review/relation_sample_<lớp>.csv                 (mẫu kiểm tra tay; nhãn đã gán được giữ khi chạy lại)

Tất định: cùng input + config -> cùng output. Hành động cho từng loại vi phạm cấu hình trong validation.yaml.
Quan hệ nghịch đảo KHÔNG lưu thành cạnh (quy ước ontology); stage kiểm tra tên nghịch đảo nhất quán và đưa vào báo cáo.
"""
import csv
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from kg.common import iter_records, load_yaml, write_jsonl
from kg.ontology import Ontology

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQ_NODE = ("id", "node_type", "name", "origin")
LABEL_YES = {"1", "y", "yes", "đúng", "dung", "true", "x", "ok"}
LABEL_NO = {"0", "n", "no", "sai", "false"}
SAMPLE_COLS = ["rel_id", "method", "rule", "type", "source_name", "source_type", "target_name", "target_type",
               "confidence", "valid_from", "valid_to", "evidence", "correct", "reviewer_note"]


class Validator:
    def __init__(self, onto, cfg):
        self.onto, self.cfg = onto, cfg
        self.actions = cfg.get("actions", {})
        self.violations = []
        self.counts = Counter()
        self.examples = defaultdict(list)

    def flag(self, check, kind, oid, detail):
        action = self.actions.get(check, "warn")
        self.counts[check] += 1
        self.violations.append({"check": check, "action": action, "kind": kind, "id": oid, "detail": detail})
        if len(self.examples[check]) < 8:
            self.examples[check].append(detail)
        return action


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def interval(r):
    return (r.get("valid_from") or "0000-00-00", r.get("valid_to") or "9999-99-99")


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def sccs(adj):
    """Tarjan (lặp, không đệ quy) -> các thành phần liên thông mạnh có > 1 node."""
    index, low, on, stack, out = {}, {}, set(), [], []
    counter = [0]
    for root in list(adj):
        if root in index:
            continue
        work = [(root, iter(adj.get(root, ())))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(adj.get(nxt, ()))))
                elif nxt in on:
                    low[v] = min(low[v], index[nxt])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    out.append(set(comp))
    return out


def run(ctx):
    onto = Ontology(ctx.config_path("ontology"))
    cfg = load_yaml(ctx.config_path("validation"))
    V = Validator(onto, cfg)
    src = ctx.work / "05_graph"
    nodes_in = list(iter_records(src / "nodes.jsonl"))
    rels_in = list(iter_records(src / "relationships.jsonl"))
    m_order = {m: i for i, m in enumerate(cfg.get("method_order", ["L3", "L0", "L1", "L2", "L4", "L5"]))}

    def better(r):        # khóa sắp xếp: cạnh "tốt" đứng trước
        return (-r["confidence"], m_order.get(r["method"], 99), r["id"])

    def fatal(msgs):
        raise SystemExit("✘ validate: " + "; ".join(msgs[:5]))

    fails = []

    # ================================================================ node
    nodes = {}
    for n in nodes_in:
        miss = [f for f in REQ_NODE if not n.get(f)]
        if miss:
            if V.flag("node_missing_field", "node", n.get("id"), f"{n.get('id')}: thiếu {miss}") == "fail":
                fails.append(f"node thiếu trường {miss}")
            continue
        if n["id"] in nodes:
            if V.flag("node_duplicate_id", "node", n["id"], n["id"]) == "fail":
                fails.append(f"trùng id {n['id']}")
            continue
        nt = onto.node_types.get(n["node_type"])
        if nt is None or (n.get("subtype") and n["subtype"] not in (nt.get("subtypes") or {})):
            if V.flag("node_unknown_type", "node", n["id"], f"{n['name']}: {n['node_type']}:{n.get('subtype')}") == "fail":
                fails.append(f"node type lạ {n['node_type']}:{n.get('subtype')}")
            continue
        allowed_origin = set(str(nt.get("origin", "")).split("+"))
        if n["origin"] not in allowed_origin:
            V.flag("node_origin_not_allowed", "node", n["id"],
                   f"{n['name']}: origin={n['origin']} (ontology: {nt.get('origin')})")
        props_ok = set(nt.get("properties") or []) | {"name", "aliases"}
        extra = sorted(set(n.get("props") or {}) - props_ok)
        if extra:
            V.flag("node_unknown_property", "node", n["id"], f"{n['node_type']}: {extra}")
        nodes[n["id"]] = n
    if fails:
        fatal(fails)

    # ================================================================ relationship: từng cạnh
    common = onto.raw.get("common_relationship_properties", {})
    required = [k for k, v in common.items() if v.get("required")]
    reif_rules = set(cfg.get("reification_rules") or [])
    rank = cfg.get("admin_rank", {})
    kept = []
    for r in rels_in:
        rd = onto.rels.get(r["type"])
        tag = f"{r['type']}: {nodes.get(r['source'], {}).get('name', r['source'])} → " \
              f"{nodes.get(r['target'], {}).get('name', r['target'])}"
        if rd is None:
            if V.flag("rel_unknown_type", "rel", r["id"], tag) == "fail":
                fails.append(f"relationship lạ {r['type']}")
            continue
        miss = [k for k in required if r.get(k) in (None, "")]
        if miss:
            if V.flag("rel_missing_property", "rel", r["id"], f"{tag} thiếu {miss}") == "fail":
                fails.append(f"cạnh thiếu {miss}")
                continue
        c = r.get("confidence")
        if not isinstance(c, (int, float)) or not 0 <= c <= 1:
            if V.flag("rel_bad_confidence", "rel", r["id"], f"{tag} confidence={c}") == "fail":
                fails.append(f"confidence sai {c}")
                continue
        if r["source"] not in nodes or r["target"] not in nodes:
            if V.flag("rel_endpoint_missing", "rel", r["id"], tag) == "drop":
                continue
        if r["source"] == r["target"]:
            if V.flag("rel_self_loop", "rel", r["id"], tag) == "drop":
                continue
        s, t = nodes.get(r["source"]), nodes.get(r["target"])
        if s and t and not onto.allows(r["type"], s["node_type"], s.get("subtype"), t["node_type"], t.get("subtype"),
                                       t.get("props")):
            if V.flag("rel_pair_not_allowed", "rel", r["id"],
                      f"{tag} ({s['node_type']}:{s.get('subtype')} → {t['node_type']}:{t.get('subtype')})") == "drop":
                continue
        if rd.get("methods") and r["method"] not in rd["methods"]:
            V.flag("rel_method_not_allowed", "rel", r["id"], f"{r['type']} method {r['method']} (ontology: {rd['methods']})")
        extra = sorted(set(r.get("props") or {}) - set(rd.get("properties") or []))
        if extra:
            V.flag("rel_unknown_property", "rel", r["id"], f"{r['type']}: {extra}")
        vf, vt = r.get("valid_from"), r.get("valid_to")
        if (vf or vt) and not rd.get("temporal"):
            if V.flag("rel_temporal_not_allowed", "rel", r["id"], tag) == "drop":
                continue
        if (vf and not ISO.match(str(vf))) or (vt and not ISO.match(str(vt))) or (vf and vt and vf >= vt):
            if V.flag("rel_bad_interval", "rel", r["id"], f"{tag} [{vf}, {vt})") == "drop":
                continue
        if r.get("rule") in reif_rules and not r.get("source_entity_id"):
            V.flag("rel_missing_source_entity", "rel", r["id"], tag)
        if r["type"] == "located_in" and s and t and s["node_type"] == t["node_type"] == "Location":
            ls = rank.get((s.get("props") or {}).get("admin_level") or s.get("subtype"), 9)
            lt = rank.get((t.get("props") or {}).get("admin_level") or t.get("subtype"), 9)
            if ls != 9 and ls <= lt:
                if V.flag("rel_admin_level", "rel", r["id"], f"{tag} (cấp {ls} → cấp {lt})") == "drop":
                    continue
        kept.append(r)
    if fails:
        fatal(fails)

    # ================================================================ trùng lặp
    best = {}
    for r in sorted(kept, key=better):
        k = (r["type"], r["source"], r["target"], r.get("valid_from"), r.get("valid_to"))
        if k in best:
            if V.flag("rel_duplicate", "rel", r["id"], f"{r['type']} {r['source']} → {r['target']}") == "drop":
                continue
        best.setdefault(k, r)
    kept = list(best.values()) if V.actions.get("rel_duplicate", "drop") == "drop" else kept

    # ================================================================ max_per_source (theo khoảng hiệu lực)
    by_src = defaultdict(list)
    for r in kept:
        mx = onto.rels[r["type"]].get("max_per_source")
        if mx:
            by_src[(r["type"], r["source"], mx)].append(r)
    drop_ids = set()
    for (rtype, sid, mx), rs in by_src.items():
        if len(rs) <= mx:
            continue
        chosen = []
        for r in sorted(rs, key=better):
            if sum(1 for c in chosen if overlap(interval(c), interval(r))) >= mx:
                if V.flag("rel_max_per_source", "rel", r["id"],
                          f"{rtype}: {nodes[sid]['name']} → {nodes[r['target']]['name']} "
                          f"(giữ: {', '.join(nodes[c['target']]['name'] for c in chosen)})") == "drop":
                    drop_ids.add(r["id"])
                    continue
            chosen.append(r)
    kept = [r for r in kept if r["id"] not in drop_ids]

    # ================================================================ chu trình
    for rtype, rd in onto.rels.items():
        if not rd.get("acyclic"):
            continue
        while True:
            es = [r for r in kept if r["type"] == rtype]
            adj = defaultdict(list)
            for r in es:
                adj[r["source"]].append(r["target"])
            comps = sccs(adj)
            if not comps:
                break
            drop_ids = set()
            for comp in comps:
                inside = [r for r in es if r["source"] in comp and r["target"] in comp]
                weakest = sorted(inside, key=better)[-1]
                names = " → ".join(sorted(nodes[x]["name"] for x in comp))
                if V.flag("rel_cycle", "rel", weakest["id"], f"{rtype}: vòng [{names}], bỏ "
                          f"{nodes[weakest['source']]['name']} → {nodes[weakest['target']]['name']}") != "drop":
                    continue
                drop_ids.add(weakest["id"])
            if not drop_ids:
                break
            kept = [r for r in kept if r["id"] not in drop_ids]

    # ================================================================ node derived mồ côi
    deg = Counter()
    for r in kept:
        deg[r["source"]] += 1
        deg[r["target"]] += 1
    out_nodes = []
    for n in nodes.values():
        if n["origin"] != "data" and not deg[n["id"]]:
            if V.flag("node_orphan_derived", "node", n["id"], f"{n['node_type']}:{n.get('subtype')} {n['name']}") == "drop":
                continue
        out_nodes.append(n)

    # ================================================================ ngưỡng an toàn
    dropped = len(rels_in) - len(kept)
    rate = dropped / max(1, len(rels_in))
    if rate > cfg.get("max_drop_rate", 1.0):
        fatal([f"loại {dropped}/{len(rels_in)} cạnh ({100 * rate:.2f}%) > max_drop_rate {cfg['max_drop_rate']}"])

    # ================================================================ nghịch đảo
    inv_rows, inv_issues = [], []
    names = set(onto.rels)
    seen_inv = Counter(rd.get("inverse") for rd in onto.rels.values() if rd.get("inverse"))
    for rtype, rd in onto.rels.items():
        inv = rd.get("inverse")
        if not inv:
            inv_issues.append(f"`{rtype}` chưa có tên nghịch đảo")
        elif inv in names:
            inv_issues.append(f"`{rtype}`: tên nghịch đảo `{inv}` trùng một relationship khác")
        elif seen_inv[inv] > 1:
            inv_issues.append(f"`{rtype}`: tên nghịch đảo `{inv}` dùng cho nhiều relationship")
        inv_rows.append((rtype, inv or "—"))

    # ================================================================ ghi output
    dst = ctx.work / "06_validated"
    write_jsonl(dst / "nodes.jsonl", sorted(out_nodes, key=lambda n: n["id"]))
    kept.sort(key=lambda r: (r["type"], r["source"], r["target"], str(r.get("valid_from"))))
    write_jsonl(dst / "relationships.jsonl", kept)
    write_jsonl(dst / "violations.jsonl", V.violations)

    # ================================================================ mẫu kiểm tra tay + precision
    rv = cfg.get("review", {})
    review_dir = ctx.base_dir / rv.get("dir", "docs/review")
    precision = sample_for_review(kept, nodes, rv, review_dir)

    docs = ctx.base_dir / ctx.cfg.get("docs_dir", "docs")
    write_report(docs / "validation_report.md", V, nodes_in, rels_in, out_nodes, kept, inv_rows, inv_issues,
                 precision, rv, review_dir, ctx)

    by_action = Counter(v["action"] for v in V.violations)
    return {
        "nodes_in": len(nodes_in), "nodes_out": len(out_nodes),
        "relationships_in": len(rels_in), "relationships_out": len(kept),
        "dropped_rate_pct": round(100 * rate, 3),
        "violations": dict(V.counts.most_common()),
        "violations_by_action": dict(by_action),
        "inverse_issues": len(inv_issues),
        "review_precision": {k: v for k, v in precision.items() if v["labeled"]},
    }


# -------------------------------------------------------------------- review samples
def sample_for_review(rels, nodes, rv, review_dir):
    """Mẫu cố định theo seed, chia đều theo relationship type trong mỗi lớp. Chạy lại: giữ dòng (và nhãn) cũ còn tồn
    tại trong graph, bổ sung dòng mới cho đủ số lượng. Trả về precision theo lớp từ các dòng đã gán nhãn."""
    per = rv.get("per_layer", 100)
    skip = set(rv.get("skip_types") or [])
    by_layer = defaultdict(lambda: defaultdict(list))
    rel_by_id = {}
    for r in rels:
        if r["type"] in skip:
            continue
        by_layer[r["method"]][r["type"]].append(r)
        rel_by_id[r["id"]] = r
    review_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    for layer in sorted(by_layer):
        path = review_dir / f"relation_sample_{layer}.csv"
        old = []
        if path.exists():
            with open(path, encoding="utf-8-sig") as f:
                old = [row for row in csv.DictReader(f)]
        rows = [row for row in old if row["rel_id"] in rel_by_id]
        gone = len(old) - len(rows)
        have = {row["rel_id"] for row in rows}
        rng = random.Random(f"{rv.get('seed', 7)}:{layer}")
        pools = {}
        for t in sorted(by_layer[layer]):
            pool = sorted(by_layer[layer][t], key=lambda r: r["id"])
            rng.shuffle(pool)
            pools[t] = [r for r in pool if r["id"] not in have]
        while len(rows) < per and any(pools.values()):        # round-robin giữa các type
            for t in sorted(pools):
                if pools[t] and len(rows) < per:
                    r = pools[t].pop()
                    rows.append({"rel_id": r["id"], "method": r["method"], "rule": r["rule"], "type": r["type"],
                                 "source_name": nodes[r["source"]]["name"],
                                 "source_type": f"{nodes[r['source']]['node_type']}:{nodes[r['source']].get('subtype') or ''}",
                                 "target_name": nodes[r["target"]]["name"],
                                 "target_type": f"{nodes[r['target']]['node_type']}:{nodes[r['target']].get('subtype') or ''}",
                                 "confidence": r["confidence"], "valid_from": r.get("valid_from") or "",
                                 "valid_to": r.get("valid_to") or "", "evidence": (r.get("evidence") or "")[:200],
                                 "correct": "", "reviewer_note": ""})
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SAMPLE_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        lab = [(row, row["correct"].strip().lower()) for row in rows]
        yes = [row for row, c in lab if c in LABEL_YES]
        no = [row for row, c in lab if c in LABEL_NO]
        by_type = defaultdict(lambda: [0, 0])
        for row in yes:
            by_type[row["type"]][0] += 1
            by_type[row["type"]][1] += 1
        for row in no:
            by_type[row["type"]][1] += 1
        n = len(yes) + len(no)
        result[layer] = {"sample": len(rows), "labeled": n, "correct": len(yes),
                         "precision": round(len(yes) / n, 3) if n else None,
                         "ci95": [round(x, 3) for x in wilson(len(yes), n)] if n else None,
                         "by_type": {t: v for t, v in sorted(by_type.items())},
                         "dropped_rows_no_longer_in_graph": gone, "file": str(path)}
    return result


# -------------------------------------------------------------------- report
def write_report(path, V, nodes_in, rels_in, nodes_out, rels_out, inv_rows, inv_issues, precision, rv, review_dir, ctx):
    t_in = Counter(r["type"] for r in rels_in)
    t_out = Counter(r["type"] for r in rels_out)
    L = ["# Báo cáo validate graph\n",
         "> Sinh tự động bởi stage `validate` (`python run_pipeline.py --stages validate`). Không sửa tay. "
         f"Lần chạy: `{ctx.run_id}`. Cấu hình: `config/validation.yaml`.\n",
         "## 1. Tổng hợp\n",
         "| | Vào | Ra | Loại bỏ |", "|---|---|---|---|",
         f"| Node | {len(nodes_in):,} | {len(nodes_out):,} | {len(nodes_in) - len(nodes_out):,} |",
         f"| Relationship | {len(rels_in):,} | {len(rels_out):,} | {len(rels_in) - len(rels_out):,} "
         f"({100 * (len(rels_in) - len(rels_out)) / max(1, len(rels_in)):.2f}%) |", "",
         "## 2. Vi phạm theo loại kiểm tra\n",
         "| Kiểm tra | Hành động | Số lượng | Ví dụ |", "|---|---|---|---|"]
    for check in sorted(V.actions):
        n = V.counts.get(check, 0)
        ex = "; ".join(V.examples.get(check, [])[:2]).replace("|", "/")
        L.append(f"| `{check}` | {V.actions[check]} | {n:,} | {ex if n else '—'} |")
    L += ["", "Chi tiết từng vi phạm: `data/06_validated/violations.jsonl`.", ""]
    for check in sorted(V.examples):
        if V.counts[check] and V.actions.get(check) != "fail":
            L.append(f"**{check}** ({V.counts[check]:,}, {V.actions.get(check, 'warn')})\n")
            L += [f"- {e}" for e in V.examples[check]]
            L.append("")
    L += ["## 3. Số cạnh theo relationship\n", "| Relationship | Vào | Ra |", "|---|---|---|"]
    for t, n in t_in.most_common():
        L.append(f"| `{t}` | {n:,} | {t_out.get(t, 0):,} |")
    L += ["", "## 4. Quan hệ nghịch đảo\n",
          "Theo quy ước ontology, graph chỉ lưu chiều chuẩn (con → cha); chiều nghịch đảo là tên dùng khi truy vấn ngược "
          "(Cypher đi được cả hai chiều: `(a)<-[:PART_OF]-(b)` = `a has_part b`), không lưu thành cạnh riêng. "
          "Nhờ vậy không thể có cặp cạnh xuôi/ngược mâu thuẫn.\n",
          "| Relationship | Nghịch đảo |", "|---|---|"]
    L += [f"| `{a}` | `{b}` |" for a, b in inv_rows]
    L += ["", ("Vấn đề: " + "; ".join(inv_issues)) if inv_issues else "Không có vấn đề về tên nghịch đảo.", ""]
    L += ["## 5. Precision theo lớp (kiểm tra tay)\n",
          f"Mẫu: `{review_dir.relative_to(ctx.base_dir).as_posix()}/relation_sample_<lớp>.csv`, "
          f"{rv.get('per_layer', 100)} cạnh mỗi lớp, chia đều theo relationship type, seed cố định. "
          "Điền cột `correct` (1 = đúng, 0 = sai) rồi chạy lại stage; nhãn được giữ qua các lần chạy.\n",
          "| Lớp | Mẫu | Đã gán nhãn | Đúng | Precision | Khoảng tin cậy 95% (Wilson) |", "|---|---|---|---|---|---|"]
    for layer, p in sorted(precision.items()):
        if p["labeled"]:
            L.append(f"| {layer} | {p['sample']} | {p['labeled']} | {p['correct']} | {100 * p['precision']:.1f}% | "
                     f"{100 * p['ci95'][0]:.1f}–{100 * p['ci95'][1]:.1f}% |")
        else:
            L.append(f"| {layer} | {p['sample']} | 0 | — | chưa gán nhãn | — |")
    for layer, p in sorted(precision.items()):
        if p["labeled"]:
            L.append(f"\n**{layer}** theo relationship: " + ", ".join(
                f"`{t}` {k}/{n}" for t, (k, n) in p["by_type"].items()))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
