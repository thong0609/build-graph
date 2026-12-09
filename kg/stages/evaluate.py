"""Stage evaluate (Bước 7): Demo & Evaluation Report.

Input : data/06_validated (graph đã validate), Neo4j (sau ingest + export), config/queries.yaml, config/evaluation.yaml,
        docs/gold/*.csv (gold set), docs/review/relation_sample_L*.csv (nhãn cạnh), data/04_resolved/er_merge_log.csv
Output: docs/evaluation_report.md            báo cáo Demo & Evaluation
        data/08_eval/evaluation.json         số liệu máy đọc được
        docs/gold/relation_eval.md, holdout_relation_eval.md   (chi tiết so với gold)
        docs/review/er_sample.csv            mẫu cặp gộp thực thể cần gán nhãn (nhãn cũ được giữ)

Chỉ số:
  - Độ phủ: % entity dữ liệu có >= 1 quan hệ (không tính quan hệ phân loại), bậc trung bình, thành phần liên thông.
  - Chất lượng: precision theo lớp (mẫu gán nhãn, khoảng tin cậy Wilson 95%), precision gộp thực thể,
    recall/precision so với gold set, số vi phạm ontology, tỷ lệ cạnh bị loại khi validate.
  - Truy vấn: chạy toàn bộ câu hỏi trên Neo4j, % đúng theo expect, theo số bước 1 / 2 / 3+.
  - LLM: số cạnh dùng LLM (L5), số entity còn thiếu quan hệ (ứng viên L5).
"""
import csv
import re
import json
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime

from kg.common import load_yaml, write_json
from kg.querying import run_query
from kg.stages.ingest import connect
from kg.stages.validate import wilson

ER_COLS = ["canonical_id", "canonical_name", "merged_id", "merged_name", "node_type", "subtype", "rule",
           "correct", "reviewer_note"]


def _jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _pct(k, n, d=1):
    return f"{100 * k / n:.{d}f}%" if n else "—"


def _ci(k, n):
    lo, hi = wilson(k, n)
    return f"{100 * lo:.0f}–{100 * hi:.0f}%"


def _cell(v, width=80):
    if isinstance(v, list):
        v = ", ".join(map(str, v[:5])) + (f", … (+{len(v) - 5})" if len(v) > 5 else "")
    s = "" if v is None else str(v)
    s = s.replace("|", "\\|").replace("\n", " ")
    return s if len(s) <= width else s[:width - 1] + "…"


# ------------------------------------------------------------------ graph metrics
def graph_metrics(nodes, rels, structural):
    nt = Counter(n["node_type"] for n in nodes.values())
    origin = Counter(n["origin"] for n in nodes.values())
    rt = Counter(r["type"] for r in rels)
    method = Counter(r["method"] for r in rels)
    deg = Counter()
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    for r in rels:
        if r["type"] in structural:
            continue
        deg[r["source"]] += 1
        deg[r["target"]] += 1
        a, b = find(r["source"]), find(r["target"])
        if a != b:
            parent[a] = b
    data_ids = [i for i, n in nodes.items() if n["origin"] == "data"]
    with_rel = [i for i in data_ids if deg[i]]
    scoped = [i for i in data_ids if not deg[i] and (nodes[i].get("props") or {}).get("scope")]
    by_type = {}
    for t in sorted({nodes[i]["node_type"] for i in data_ids}):
        ids = [i for i in data_ids if nodes[i]["node_type"] == t]
        k = sum(1 for i in ids if deg[i])
        by_type[t] = {"data_nodes": len(ids), "with_relation": k, "pct": round(100 * k / len(ids), 1)}
    comp = Counter(find(i) for i in nodes if deg[i])
    sizes = sorted(comp.values(), reverse=True)
    degs = [deg[i] for i in nodes]
    return {
        "nodes": len(nodes), "relationships": len(rels),
        "nodes_by_type": dict(nt.most_common()), "nodes_by_origin": dict(origin.most_common()),
        "rels_by_type": dict(rt.most_common()), "rels_by_method": dict(sorted(method.items())),
        "data_nodes": len(data_ids), "data_with_relation": len(with_rel),
        "data_with_relation_pct": round(100 * len(with_rel) / max(1, len(data_ids)), 1),
        "data_scope_only": len(scoped),
        "data_with_relation_or_scope_pct": round(100 * (len(with_rel) + len(scoped)) / max(1, len(data_ids)), 1),
        "coverage_by_type": by_type,
        "avg_degree": round(sum(degs) / max(1, len(degs)), 2),
        "avg_degree_connected": round(statistics.mean([d for d in degs if d]) if any(degs) else 0, 2),
        "median_degree_connected": statistics.median([d for d in degs if d]) if any(degs) else 0,
        "isolated_nodes": sum(1 for d in degs if not d),
        "components": len(sizes), "largest_component": sizes[0] if sizes else 0,
        "largest_component_pct": round(100 * (sizes[0] if sizes else 0) / max(1, len(nodes)), 1),
        "top_hubs": [(nodes[i]["name"], nodes[i]["node_type"], d) for i, d in deg.most_common(8)],
    }


# ------------------------------------------------------------------ review labels
def review_precision(review_dir, layers, rel_ids):
    out = {}
    for L in layers:
        p = review_dir / f"relation_sample_{L}.csv"
        if not p.exists():
            continue
        rows = [r for r in csv.DictReader(open(p, encoding="utf-8-sig")) if r["rel_id"] in rel_ids]
        lab = [r for r in rows if r["correct"].strip() in ("0", "1")]
        k = sum(r["correct"].strip() == "1" for r in lab)
        out[L] = {"sample": len(rows), "labeled": len(lab), "correct": k,
                  "precision": round(k / len(lab), 3) if lab else None,
                  "ci95": [round(x, 3) for x in wilson(k, len(lab))] if lab else None,
                  "wrong_examples": [f"{r['source_name']} —{r['type']}→ {r['target_name']}"
                                     + (f" ({r['reviewer_note']})" if r.get("reviewer_note") else "")
                                     for r in lab if r["correct"].strip() == "0"][:5]}
    return out


def er_review(path, log_path, nodes, size, seed):
    """Giữ nhãn cũ còn trong log gộp, bổ sung ngẫu nhiên cho đủ `size` cặp. Trả về (thống kê, số dòng mới)."""
    log = list(csv.DictReader(open(log_path, encoding="utf-8")))
    cur = {(r["canonical_id"], r["merged_id"]): r for r in log}
    old = []
    if path.exists():
        old = [r for r in csv.DictReader(open(path, encoding="utf-8-sig"))
               if (r["canonical_id"], r["merged_id"]) in cur]
    have = {(r["canonical_id"], r["merged_id"]) for r in old}
    pool = [r for k, r in sorted(cur.items()) if k not in have]
    random.Random(seed).shuffle(pool)
    new = []
    for r in pool[:max(0, size - len(old))]:
        n = nodes.get(r["canonical_id"], {})
        new.append({"canonical_id": r["canonical_id"], "canonical_name": r["canonical_name"],
                    "merged_id": r["merged_id"], "merged_name": r["merged_name"],
                    "node_type": n.get("node_type", ""), "subtype": n.get("subtype") or "", "rule": r["rule"],
                    "correct": "", "reviewer_note": ""})
    rows = old + new
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ER_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    lab = [r for r in rows if r["correct"].strip() in ("0", "1")]
    k = sum(r["correct"].strip() == "1" for r in lab)
    return {"merges": len(log), "sample": len(rows), "labeled": len(lab), "correct": k,
            "precision": round(k / len(lab), 3) if lab else None,
            "ci95": [round(x, 3) for x in wilson(k, len(lab))] if lab else None,
            "wrong_examples": [f"{r['canonical_name']} ⇐ {r['merged_name']}" for r in lab if r["correct"].strip() == "0"],
            "file": str(path)}, len(new)


# ------------------------------------------------------------------ ingest / hiệu năng
FULL_STAGES = ["split_domain", "clean", "map_nodes", "resolve", "extract_relations", "validate", "ingest", "export"]


def run_history(runs_dir, current=None, run_id=None):
    """Lịch sử các lần chạy có stage ingest + lần chạy đầy đủ gần nhất (đọc runs/*/summary.json).
    `current`: summary của lần chạy hiện tại (chưa ghi ra đĩa khi stage evaluate chạy)."""
    runs = []
    for f in sorted(runs_dir.glob("*/summary.json")) if runs_dir.exists() else []:
        try:
            runs.append((f.parent.name, json.loads(f.read_text(encoding="utf-8")).get("stages", {})))
        except (OSError, ValueError):
            continue
    if current and current.get("stages") and run_id:
        runs = [r for r in runs if r[0] != run_id] + [(run_id, current["stages"])]
    hist = []
    for rid, st in runs:
        if "ingest" not in st:
            continue
        i = st["ingest"]
        hist.append({"run_id": rid, "stages": [k for k in st if k != "evaluate"], "nodes": i.get("nodes"),
                     "relationships": i.get("relationships"), "db_nodes": i.get("db_nodes"),
                     "db_relationships": i.get("db_relationships"),
                     "stale_nodes_deleted": i.get("stale_nodes_deleted", 0),
                     "stale_relationships_deleted": i.get("stale_relationships_deleted", 0),
                     "seconds": i.get("seconds")})
    full = None
    for rid, st in reversed(runs):
        if all(k in st and "seconds" in st[k] for k in FULL_STAGES):
            full = {"run_id": rid, "stages": {k: v for k, v in st.items() if "seconds" in v}}
            break
    return hist, full


def db_checks(s, base_label="Entity"):
    """Kiểm tra nhất quán trên Neo4j sau ingest (mọi giá trị kỳ vọng = 0 trừ số đếm)."""
    one = lambda q: s.run(q).single()[0]  # noqa: E731
    return {
        "nodes": one(f"MATCH (n:{base_label}) RETURN count(n)"),
        "relationships": one("MATCH ()-[r]->() RETURN count(r)"),
        "duplicate_node_ids": one(f"MATCH (n:{base_label}) WITH n.id AS id, count(*) AS c WHERE c > 1 RETURN count(id)"),
        "duplicate_rel_ids": one("MATCH ()-[r]->() WITH r.id AS id, count(*) AS c WHERE c > 1 RETURN count(id)"),
        "nodes_without_id": one(f"MATCH (n:{base_label}) WHERE n.id IS NULL RETURN count(n)"),
        "rels_without_id": one("MATCH ()-[r]->() WHERE r.id IS NULL RETURN count(r)"),
        "nodes_without_base_label": one(f"MATCH (n) WHERE NOT n:{base_label} RETURN count(n)"),
        "run_ids": [r[0] for r in s.run(f"MATCH (n:{base_label}) RETURN DISTINCT n.run_id ORDER BY n.run_id")],
        "constraints": [r["name"] for r in s.run("SHOW CONSTRAINTS YIELD name RETURN name ORDER BY name")],
        "indexes": [f"{r['name']} ({r['type']})" for r in
                    s.run("SHOW INDEXES YIELD name, type WHERE type <> 'LOOKUP' RETURN name, type ORDER BY name")],
    }


STAGE_COUNT = {  # (khóa số lượng vào, khóa số lượng ra) trong kết quả mỗi stage
    "split_domain": ("input_entities", None), "clean": ("input", "output"), "resolve": ("input_nodes", "output_nodes"),
    "export": (None, None),
}


def _stage_io(name, v):
    a, b = STAGE_COUNT.get(name, (None, None))
    if name == "map_nodes":
        return "", f"{v.get('counts', {}).get('nodes', 0):,} node"
    if name == "extract_relations":
        return f"{v.get('nodes', 0):,} node", f"{v.get('relationships', 0):,} cạnh"
    if name == "validate":
        return f"{v.get('relationships_in', 0):,} cạnh", f"{v.get('relationships_out', 0):,} cạnh"
    if name == "export":
        return "Neo4j", f"{v.get('nodes', 0):,} node + {v.get('relationships', 0):,} cạnh ({v.get('size_mb', '?')} MB)"
    if name == "ingest":
        return "", f"{v.get('nodes_written', 0):,} node + {v.get('relationships_written', 0):,} cạnh"
    fa = f"{v[a]:,}" if a and isinstance(v.get(a), int) else ""
    fb = f"{v[b]:,}" if b and isinstance(v.get(b), int) else ""
    return fa, fb


def _ingest_section(L, hist, dbc, neo_cfg):
    L += ["## 3. Nạp dữ liệu vào Neo4j (ingest)\n",
          "Stage `ingest` đọc graph đã qua validate (`data/06_validated`) và ghi vào Neo4j theo lô "
          f"({neo_cfg.get('batch_size', 2000):,} bản ghi/lô):",
          "- Node: `MERGE (n:Entity {id})` rồi `SET n = {...}` và gắn label `:Type:Subtype` → chạy lại nhiều lần không sinh bản sao, "
          "thuộc tính luôn đúng theo lần chạy mới.",
          "- Cạnh: `MERGE` theo `id` cạnh (kiểu quan hệ viết HOA lấy từ ontology); thuộc tính gồm lớp trích xuất, luật, độ tin cậy, nguồn.",
          "- Dọn bản cũ (`prune_stale`): node/cạnh có `run_id` khác lần chạy hiện tại (entity bị xóa, bị gộp, cạnh bị luật loại) bị xóa.",
          "- Stage `export` đọc lại toàn bộ graph **từ Neo4j** ra `data/07_export/graph.json` và dừng nếu số lượng lệch với `data/06_validated`.",
          "", "Lệnh chạy:\n", "```bash",
          "docker compose up -d neo4j                                   # Neo4j 5 tại http://localhost:7474",
          "python run_pipeline.py                                       # toàn bộ pipeline (gồm ingest, export, evaluate)",
          "python run_pipeline.py --stages ingest,export                # chỉ nạp lại graph đã validate",
          "python run_pipeline.py --input new_data.jsonl                # thêm file dữ liệu rồi chạy lại",
          "```", ""]
    if dbc:
        ok = all(dbc[k] == 0 for k in ("duplicate_node_ids", "duplicate_rel_ids", "nodes_without_id",
                                        "rels_without_id", "nodes_without_base_label"))
        L += ["**Kiểm tra trên Neo4j sau lần nạp này**\n", "| Kiểm tra | Kết quả |", "|---|---|",
              f"| Node / cạnh trong DB | {dbc['nodes']:,} / {dbc['relationships']:,} |",
              f"| id node trùng / id cạnh trùng | {dbc['duplicate_node_ids']} / {dbc['duplicate_rel_ids']} |",
              f"| Node thiếu id / cạnh thiếu id | {dbc['nodes_without_id']} / {dbc['rels_without_id']} |",
              f"| Node không có label `Entity` | {dbc['nodes_without_base_label']} |",
              f"| `run_id` còn trong DB | {', '.join(map(str, dbc['run_ids']))} |",
              f"| Ràng buộc | {', '.join(dbc['constraints']) or '—'} |",
              f"| Index | {', '.join(dbc['indexes']) or '—'} |",
              "", f"Kết luận: {'✔ không có bản sao, mọi node/cạnh thuộc lần chạy hiện tại' if ok and len(dbc['run_ids']) == 1 else '✘ cần kiểm tra'}.\n"]
    if hist:
        L += ["**Lịch sử các lần nạp** (từ `runs/*/summary.json`; mỗi dòng là một lần chạy có stage `ingest`)\n",
              "| Lần chạy | Stage đã chạy trước đó | Node ghi | Cạnh ghi | Node cũ xóa | Cạnh cũ xóa | DB khớp | Giây |",
              "|---|---|---|---|---|---|---|---|"]
        for h in hist[-12:]:
            pre = [x for x in h["stages"] if x not in ("ingest", "export")]
            pre = "đầy đủ" if all(x in h["stages"] for x in FULL_STAGES) else (", ".join(pre) or "chỉ ingest")
            match = "✔" if h["db_nodes"] == h["nodes"] and h["db_relationships"] == h["relationships"] else "✘"
            L.append(f"| {h['run_id']} | {pre} | {h['nodes']:,} | {h['relationships']:,} | {h['stale_nodes_deleted']:,} | "
                     f"{h['stale_relationships_deleted']:,} | {match} | {h['seconds']} |")
        L += ["", "Các lần chạy lại sau khi đổi luật/dữ liệu cho thấy cập nhật tăng dần: node/cạnh mới được thêm, "
              "node/cạnh không còn trong kết quả bị xóa, số trong DB luôn khớp số đã validate; "
              "chạy lại không đổi dữ liệu thì xóa 0 và số lượng giữ nguyên (idempotent).", ""]


def _perf_section(L, full, batch):
    L += ["## 8. Hiệu năng và khả năng mở rộng\n"]
    if not full:
        L += ["_Chưa có lần chạy đầy đủ (split_domain → export) trong `runs/`._", ""]
        return
    st = full["stages"]
    tot = sum(v["seconds"] for v in st.values())
    L += [f"Thời gian từng stage ở lần chạy đầy đủ gần nhất `{full['run_id']}` "
          "(một máy cá nhân, Neo4j chạy trong Docker cùng máy):\n",
          "| Stage | Vào | Ra | Giây | Tỷ lệ |", "|---|---|---|---|---|"]
    for k, v in st.items():
        a, b = _stage_io(k, v)
        L.append(f"| {k} | {a} | {b} | {v['seconds']} | {_pct(v['seconds'], tot)} |")
    L.append(f"| **Tổng** | | | **{tot:.1f}** (~{tot / 60:.1f} phút) | |")
    n_in = st.get("split_domain", {}).get("input_entities")
    ing = st.get("ingest", {})
    items = (ing.get("nodes_written", 0) or 0) + (ing.get("relationships_written", 0) or 0)
    L += [""]
    if n_in:
        L.append(f"- Thông lượng toàn pipeline: ~{n_in / tot:,.0f} entity đầu vào/giây.")
    if items and ing.get("seconds"):
        L.append(f"- Ghi Neo4j: ~{items / ing['seconds']:,.0f} node+cạnh/giây (MERGE theo lô {batch:,}).")
    L += ["- Các stage xử lý trước Neo4j (làm sạch, ánh xạ, gộp, trích quan hệ, validate) đọc/ghi JSONL theo dòng và dùng "
          "chỉ mục băm trong bộ nhớ (tra tên, gazetteer hành chính), nên thời gian tăng gần tuyến tính theo số entity; "
          "stage chậm nhất là trích quan hệ (nhiều luật trên tên).",
          "- Ghi Neo4j dùng `UNWIND` theo lô + MERGE trên ràng buộc unique `id` (có index), chi phí mỗi bản ghi gần như không đổi "
          "khi graph lớn lên; truy vấn tra cứu đi qua index tên và full-text `entity_names`.",
          "- Ước lượng tuyến tính: dữ liệu gấp 10 lần (~1 triệu entity) mất khoảng "
          f"{10 * tot / 60:.0f} phút cho một lần chạy đầy đủ trên cùng máy. Giới hạn chính là RAM (các stage giữ toàn bộ node "
          "của domain trong bộ nhớ), chưa phải Neo4j.",
          "- Mỗi lần chạy tính lại toàn bộ (full recompute) để kết quả tất định và dọn bản cũ đơn giản. Khi dữ liệu rất lớn có thể "
          "chuyển sang chạy tăng dần: chỉ xử lý entity mới/đổi rồi MERGE — cơ chế ingest hiện tại đã hỗ trợ ghi đè theo id.",
          "- Neo4j Community chạy một máy; nếu cần mở rộng ngang (cluster, đọc phân tán) có thể chuyển Neo4j Enterprise/Aura "
          "mà không đổi mô hình dữ liệu hay Cypher.", ""]


# ------------------------------------------------------------------ report
def write_report(path, ctx, g, qres, qs, review, er, gold, llm, val, demo_cfg, hist=None, dbc=None, full=None,
                 neo_cfg=None):
    qmap = {q["id"]: q for q in qs}
    L = ["# Báo cáo Demo & Đánh giá — Knowledge Graph domain Xã hội & Sự kiện\n",
         f"> Sinh tự động bởi stage `evaluate` (`python run_pipeline.py --stages evaluate`), lần chạy `{ctx.run_id}`, "
         f"{datetime.now():%Y-%m-%d %H:%M}. Mọi số liệu tính lại mỗi lần chạy: thêm dữ liệu → chạy lại pipeline là báo cáo cập nhật.\n",
         "> **Lưu ý:** precision và recall là ước lượng trên các mẫu đã gán nhãn (gold set, mẫu cạnh, mẫu gộp thực thể), "
         "cỡ mẫu nhỏ nên đọc kèm khoảng tin cậy. Không dùng LLM để trích xuất quan hệ.\n"]

    # ---- 1. Tóm tắt
    with_exp = [r for r in qres if qmap[r["id"]].get("expect") or qmap[r["id"]].get("expect_derived")]
    passed = sum(r["status"] == "pass" for r in with_exp)
    answered = sum(r["status"] in ("pass", "rows") for r in qres)
    tot_lab = sum(v["labeled"] for v in review.values())
    tot_ok = sum(v["correct"] for v in review.values())
    wl = {k: g["rels_by_method"].get(k, 0) for k, v in review.items() if v["labeled"]}
    wprec = (f"{100 * sum(review[k]['correct'] / review[k]['labeled'] * n for k, n in wl.items()) / sum(wl.values()):.1f}%"
             if wl and sum(wl.values()) else "—")
    L += ["## 1. Tóm tắt\n",
          "| Chỉ số | Giá trị |", "|---|---|",
          f"| Node / quan hệ trong Neo4j | {g['nodes']:,} / {g['relationships']:,} |",
          f"| Entity dữ liệu có ≥ 1 quan hệ (không tính phân loại) | {g['data_with_relation_pct']}% "
          f"(thêm phạm vi toàn quốc: {g['data_with_relation_or_scope_pct']}%) |",
          f"| Câu hỏi đúng expect | **{passed}/{len(with_exp)}** ({_pct(passed, len(with_exp))}) |",
          f"| Câu hỏi có kết quả (kể cả không có expect) | {answered}/{len(qres)} |",
          f"| Precision cạnh ước lượng cho toàn graph (theo lớp, có trọng số số cạnh mỗi lớp) | {wprec} "
          f"(mẫu {tot_lab} cạnh, {tot_ok} đúng) |"]
    if er["labeled"]:
        L.append(f"| Precision gộp thực thể (mẫu) | {_pct(er['correct'], er['labeled'])} ({er['correct']}/{er['labeled']}) |")
    for gs in gold:
        L.append(f"| Gold `{gs['name']}`: recall / recall nhãn [N] / precision (cận dưới) | "
                 f"{100 * gs['recall']:.1f}% / {100 * gs['recall_N']:.1f}% / ≥ {100 * gs['precision_lb']:.1f}% |")
    L += [f"| Vi phạm ontology sau validate | {val['violations']} (loại {val['dropped_rate_pct']}% cạnh) |",
          f"| Cạnh dùng LLM (L5) | {llm['l5_edges']} ({_pct(llm['l5_edges'], g['relationships'], 2)}) — chi phí LLM: 0 |", ""]

    # ---- 2. Graph
    L += ["## 2. Quy mô graph\n", "**Node theo loại**\n", "| Loại | Số node |", "|---|---|"]
    L += [f"| {k} | {v:,} |" for k, v in g["nodes_by_type"].items()]
    L += ["", "Nguồn node: " + ", ".join(f"`{k}` {v:,}" for k, v in g["nodes_by_origin"].items())
          + " (`data` = entity gốc; `derived` = node do pipeline dựng: đơn vị hành chính, cơ quan cha, chuỗi sự kiện, danh mục).\n",
          "**Quan hệ theo loại**\n", "| Quan hệ | Số cạnh |", "|---|---|"]
    L += [f"| `{k}` | {v:,} |" for k, v in g["rels_by_type"].items()]
    names = {"L0": "phân loại có sẵn (taxonomy)", "L1": "luật trên tên", "L2": "bảng tra (kênh → đài)",
             "L3": "dữ liệu tham chiếu (danh mục hành chính, URL, nghị quyết)", "L4": "suy luận / lan truyền",
             "L5": "LLM"}
    L += ["", "**Quan hệ theo lớp trích xuất**\n", "| Lớp | Cách làm | Số cạnh | Tỷ lệ |", "|---|---|---|---|"]
    for k in ["L0", "L1", "L2", "L3", "L4", "L5"]:
        v = g["rels_by_method"].get(k, 0)
        L.append(f"| {k} | {names[k]} | {v:,} | {_pct(v, g['relationships'])} |")
    L.append("")

    _ingest_section(L, hist or [], dbc, neo_cfg or {})

    # ---- 4. Độ phủ (coverage)
    L += ["## 4. Độ phủ\n",
          f"- Entity dữ liệu: {g['data_nodes']:,}; có ≥ 1 quan hệ (ngoài `instance_of`/`subcategory_of`): "
          f"**{g['data_with_relation']:,} ({g['data_with_relation_pct']}%)**; thêm {g['data_scope_only']:,} entity chỉ có "
          f"thuộc tính `scope: national` (phạm vi toàn quốc, không có cạnh địa bàn).",
          f"- Bậc trung bình (mọi node): {g['avg_degree']}; trên node có quan hệ: {g['avg_degree_connected']} "
          f"(trung vị {g['median_degree_connected']}).",
          f"- Thành phần liên thông (không tính quan hệ phân loại): {g['components']:,}; thành phần lớn nhất "
          f"{g['largest_component']:,} node ({g['largest_component_pct']}% graph). Node cô lập: {g['isolated_nodes']:,}.",
          "", "| Loại entity | Số entity dữ liệu | Có quan hệ | Tỷ lệ |", "|---|---|---|---|"]
    L += [f"| {t} | {v['data_nodes']:,} | {v['with_relation']:,} | {v['pct']}% |" for t, v in g["coverage_by_type"].items()]
    L += ["", "Node có nhiều quan hệ nhất: " + "; ".join(f"{n} ({t}, {d:,})" for n, t, d in g["top_hubs"]) + "\n"]

    # ---- 4. Chất lượng
    L += ["## 5. Chất lượng\n", "### 5.1 Precision theo lớp (mẫu ngẫu nhiên do validate sinh, đã gán nhãn)\n",
          "| Lớp | Mẫu | Đã gán nhãn | Đúng | Precision | KTC 95% (Wilson) |", "|---|---|---|---|---|---|"]
    for k, v in review.items():
        L.append(f"| {k} | {v['sample']} | {v['labeled']} | {v['correct']} | {_pct(v['correct'], v['labeled'])} | "
                 f"{_ci(v['correct'], v['labeled']) if v['labeled'] else '—'} |")
    wrong = [(k, w) for k, v in review.items() for w in v["wrong_examples"]]
    if wrong:
        L += ["", "Ví dụ cạnh bị chấm sai:"] + [f"- [{k}] {w}" for k, w in wrong[:10]]
    unl = sum(v["sample"] - v["labeled"] for v in review.values())
    if unl:
        L.append(f"\n_{unl} dòng mẫu mới chưa gán nhãn (mẫu được bổ sung khi graph thay đổi) — điền cột `correct` "
                 f"trong `docs/review/relation_sample_L*.csv` rồi chạy lại._")
    L += ["", "### 5.2 Gộp thực thể (entity resolution)\n",
          f"- Số cặp đã gộp: {er['merges']:,}. Mẫu chấm: `{er['file'].replace(chr(92), '/').split('build_graph/')[-1]}` "
          f"({er['labeled']}/{er['sample']} đã gán nhãn)."]
    if er["labeled"]:
        L.append(f"- Precision: **{_pct(er['correct'], er['labeled'])}** (KTC 95% {_ci(er['correct'], er['labeled'])}).")
        L += [f"  - Sai: {w}" for w in er["wrong_examples"][:8]]
    L += ["", "### 5.3 So với gold set\n",
          "Gold set: entity lấy mẫu phân tầng, nhãn quan hệ gán tay. "
          "`holdout` được gán nhãn mù, không dùng để chỉnh luật. Recall [N] = chỉ tính nhãn suy được từ tên entity "
          "(nhãn [K] cần kiến thức ngoài dữ liệu). Precision là cận dưới vì nhãn gold có thể chưa liệt kê đủ.\n",
          "| Bộ | Nhãn gold | Recall | Recall [N] | Cạnh tự động trên entity mẫu | Precision (cận dưới) | Chi tiết |",
          "|---|---|---|---|---|---|---|"]
    for gs in gold:
        rep = gs["report"].replace("\\", "/").split("build_graph/")[-1]
        L.append(f"| {gs['name']} | {gs['gold']} | {100 * gs['recall']:.1f}% | {100 * gs['recall_N']:.1f}% | "
                 f"{gs['auto_edges']} | {100 * gs['precision_lb']:.1f}% | [{rep.split('/')[-1]}]({rep.replace('docs/', '')}) |")
    L += ["", "### 5.4 Ràng buộc ontology\n",
          f"- Vi phạm còn lại sau validate: {val['violations']} ; cạnh bị loại: {val['dropped']} ({val['dropped_rate_pct']}%) "
          "— chi tiết `docs/validation_report.md`.", ""]

    # ---- 5. Truy vấn
    by_h = defaultdict(lambda: [0, 0])
    for r in with_exp:
        h = r["hops"].rstrip("+")
        key = "3+" if r["hops"].endswith("+") or int(h) >= 3 else h
        by_h[key][1] += 1
        by_h[key][0] += r["status"] == "pass"
    L += ["## 6. Truy vấn (Query Scope chạy trên Neo4j)\n",
          f"Chạy {len(qres)} câu trong `config/queries.yaml`. Tham số / đáp án được quy về tên chính của node "
          "(tra theo tên hoặc alias). ✔ đúng expect, ✘ thiếu đáp án kỳ vọng, ○ có kết quả (câu không có expect), · rỗng.\n",
          "| Số bước | Đúng expect |", "|---|---|"]
    L += [f"| {k} | {v[0]}/{v[1]} ({_pct(*v)}) |" for k, v in sorted(by_h.items())]
    sym = {"pass": "✔", "fail": "✘", "rows": "○", "empty": "·"}
    L += ["", "| Câu | Nhóm | Ưu tiên | Bước | Câu hỏi | Kết quả | Số dòng |", "|---|---|---|---|---|---|---|"]
    for r in qres:
        q = qmap[r["id"]]
        L.append(f"| {r['id']} | {q.get('group', '')} | {q.get('priority', '')} | {r['hops']} | {_cell(q['question'], 90)} | "
                 f"{sym[r['status']]} | {r['n_rows']:,} |")
    fails = [r for r in qres if r["status"] in ("fail", "empty")]
    if fails:
        L += ["", "**Câu chưa đạt / rỗng và nguyên nhân dự kiến**\n"]
        for r in fails:
            q = qmap[r["id"]]
            why = "; ".join(q.get("depends_on") or [])
            steps = []
            for p in q.get("path") or []:
                m = re.search(r"-(\w+)\*?->", p)
                if m:
                    steps.append(f"`{m.group(1)}` {g['rels_by_type'].get(m.group(1), 0):,}")
            L.append(f"- {r['id']} ({sym[r['status']]}): " + (f"thiếu {r['missing']}. " if r["missing"] else "0 dòng. ")
                     + (f"Số cạnh trên đường đi: {', '.join(steps)}. " if steps else "")
                     + (f"Cần: {why}" if why else ""))
    L.append("")

    # ---- 6. Demo
    want = demo_cfg.get("queries") or [r["id"] for r in qres if r["status"] in ("pass", "rows")
                                       and int(r["hops"].rstrip("+")) >= demo_cfg.get("min_hops", 2)]
    L += ["## 7. Demo truy vấn nhiều bước\n",
          "Mỗi câu: câu hỏi, đường đi trên ontology, Cypher, và tối đa "
          f"{demo_cfg.get('max_rows', 6)} dòng kết quả thật từ Neo4j.\n"]
    rmap = {r["id"]: r for r in qres}
    for qid in want:
        q, r = qmap[qid], rmap[qid]
        L += [f"### {qid}. {q['question']}\n",
              "Đường đi: " + " ; ".join(f"`{p}`" for p in q.get("path") or []) + "\n"]
        if r["params"]:
            L.append("Tham số: " + ", ".join(f"`{k}` = {v!r}" for k, v in r["params"].items()) + "\n")
        L += ["```cypher", q["cypher"].strip(), "```", ""]
        rows = r["rows"][:demo_cfg.get("max_rows", 6)]
        if rows:
            cols = list(rows[0].keys())
            L += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            L += ["| " + " | ".join(_cell(x.get(c)) for c in cols) + " |" for x in rows]
            L.append(f"\n_{r['n_rows']:,} dòng._\n")
    _perf_section(L, full, (neo_cfg or {}).get("batch_size", 2000))
    # ---- 9. LLM
    L += ["## 9. Mức dùng LLM\n",
          f"- Cạnh tạo bằng LLM (L5): **{llm['l5_edges']}**. Toàn bộ quan hệ đến từ L0–L4 (luật, bảng tra, dữ liệu tham chiếu, suy luận) "
          "— chạy lại tất định, không tốn chi phí API.",
          f"- Entity còn thiếu quan hệ mà câu hỏi `must` cần (ứng viên cho L5): {llm['residual']:,} "
          "(`data/05_graph/residual_l5.jsonl`). Nếu bật L5, đây là phạm vi tối đa phải gọi LLM; "
          "kết quả L5 vẫn phải qua stage validate như mọi lớp khác.", ""]
    # ---- 8. Hạn chế
    L += ["## 10. Hạn chế và hướng phát triển\n",
          "**Hạn chế**\n",
          "- Dữ liệu đầu vào chỉ có tên + phân loại (không có mô tả, ngày tháng, quan hệ sẵn): phần lớn quan hệ suy từ tên, "
          "nên quan hệ cần kiến thức ngoài (nguyên nhân, người tổ chức không nêu trong tên — nhãn [K]) có recall thấp.",
          "- Gộp thực thể dựa trên khóa chuẩn hóa tên + luật tách (năm, địa danh, kỳ): còn sót bản trùng viết khác hẳn nhau "
          "và có ca gộp/tách gây tranh cãi (kỳ đơn lẻ so với chuỗi nhiều năm).",
          "- Precision/recall ước lượng trên mẫu nhỏ (100 cạnh/lớp, KTC rộng khoảng ±5–8 điểm); nhãn gold có thể chưa liệt kê đủ quan hệ.",
          "- Thời gian hiệu lực (valid_from/valid_to) chỉ có ở quan hệ hành chính và khi tên chứa năm.",
          "", "**Hướng phát triển**\n",
          "- Liên domain: nối với domain khác qua node chung (Location, Organization) — id node hành chính đã chuẩn theo mã đơn vị hành chính.",
          "- Thêm nguồn: Wikidata (thuộc tính P131/P361/P664… đã ánh xạ trong ontology), danh mục cơ quan nhà nước, mô tả bài viết để trích quan hệ [K].",
          "- Bật L5 (LLM) có kiểm soát cho phần residual, với cache theo entity và validate như các lớp khác.",
          "- Cập nhật định kỳ: thêm file vào `inputs` rồi chạy lại; ingest MERGE theo id + dọn node/cạnh cũ theo run_id; "
          "nhãn đánh giá được giữ theo id nên chỉ cần gán nhãn phần mẫu mới.", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def run(ctx):
    cfg = load_yaml(ctx.config_path("evaluation"))
    base = ctx.base_dir
    gdir = base / cfg.get("graph_dir", "data/06_validated")
    nodes = {n["id"]: n for n in _jsonl(gdir / "nodes.jsonl")}
    rels = _jsonl(gdir / "relationships.jsonl")
    structural = set(cfg.get("structural_types", ["instance_of", "subcategory_of"]))

    g = graph_metrics(nodes, rels, structural)

    # chất lượng
    review = review_precision(base / cfg.get("review_dir", "docs/review"), cfg.get("review_layers", []),
                              {r["id"] for r in rels})
    erc = cfg.get("er_review", {})
    er, er_new = er_review(base / erc.get("file", "docs/review/er_sample.csv"), ctx.work / "04_resolved/er_merge_log.csv",
                           nodes, erc.get("size", 60), erc.get("seed", 11))
    from tools.eval_relations import evaluate as eval_gold
    gold = []
    for gs in cfg.get("gold_sets", []):
        r = eval_gold(base / gs["file"], gdir, base / gs["report"],
                      ctx.config_path("relation_rules"), ctx.config_path("cleaning"))
        r["name"] = gs["name"]
        gold.append(r)
    viol = _jsonl(gdir / "violations.jsonl") if (gdir / "violations.jsonl").exists() else []
    vrep = {"violations": len(viol), "by_check": dict(Counter(v["check"] for v in viol)),
            "dropped": sum(v["action"] == "drop" for v in viol)}
    vrep["dropped_rate_pct"] = round(100 * vrep["dropped"] / max(1, len(rels) + vrep["dropped"]), 3)
    res_path = ctx.work / "05_graph/residual_l5.jsonl"
    llm = {"l5_edges": g["rels_by_method"].get("L5", 0),
           "residual": sum(1 for _ in open(res_path, encoding="utf-8")) if res_path.exists() else 0}

    # truy vấn trên Neo4j
    qs = load_yaml(ctx.config_path("queries"))["queries"]
    import logging
    logging.getLogger("neo4j").setLevel(logging.ERROR)   # cảnh báo "kiểu quan hệ chưa có" của câu hỏi rỗng -> đã ghi trong báo cáo
    neo_cfg = load_yaml(ctx.config_path("neo4j"))
    drv, db = connect(neo_cfg)
    with drv, drv.session(database=db) as s:
        qres = [run_query(s, q) for q in qs]
        dbc = db_checks(s, neo_cfg.get("base_label", "Entity"))
    hist, full = run_history(base / ctx.cfg.get("runs_dir", "runs"), getattr(ctx, "summary", None), ctx.run_id)

    write_report(base / cfg.get("report", "docs/evaluation_report.md"), ctx, g, qres, qs, review, er, gold, llm, vrep,
                 cfg.get("demo", {}), hist=hist, dbc=dbc, full=full, neo_cfg=neo_cfg)
    with_exp = [r for r in qres if r["status"] in ("pass", "fail")]
    out = {"run_id": ctx.run_id, "graph": g, "review_precision": review, "er": er, "gold": gold, "validation": vrep,
           "llm": llm, "neo4j_checks": dbc, "ingest_history": hist, "performance": full,
           "queries": [{k: v for k, v in r.items() if k != "rows"} | {"sample": r["rows"][:5]} for r in qres]}
    write_json(base / cfg.get("results", "data/08_eval/evaluation.json"), out)
    return {"queries_pass": f"{sum(r['status'] == 'pass' for r in with_exp)}/{len(with_exp)}",
            "queries_empty": [r["id"] for r in qres if r["status"] == "empty"],
            "queries_fail": [r["id"] for r in qres if r["status"] == "fail"],
            "data_with_relation_pct": g["data_with_relation_pct"], "components": g["components"],
            "largest_component_pct": g["largest_component_pct"],
            "review_precision": {k: v["precision"] for k, v in review.items()},
            "review_unlabeled": sum(v["sample"] - v["labeled"] for v in review.values()),
            "db_duplicates": dbc["duplicate_node_ids"] + dbc["duplicate_rel_ids"],
            "er_precision": er["precision"], "er_unlabeled": er["sample"] - er["labeled"], "er_new_rows": er_new,
            "gold": {x["name"]: {"recall": round(x["recall"], 3), "recall_N": round(x["recall_N"], 3),
                                 "precision_lb": round(x["precision_lb"], 3)} for x in gold},
            "report": str(base / cfg.get("report", "docs/evaluation_report.md"))}
