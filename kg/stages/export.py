"""Stage export (Bước 6): đọc lại TOÀN BỘ graph từ Neo4j và ghi ra JSON (node, relationship, thuộc tính).

Input : Neo4j (sau stage ingest); config/neo4j.yaml
Output: data/07_export/graph.json
        {"meta": {...}, "nodes": [{id, labels, properties}], "relationships": [{id, type, source, target, properties}]}

Xuất từ DB (không chép file 06_validated) để chứng minh dữ liệu đã nằm trong graph DB. Đối chiếu số lượng node/cạnh
với data/06_validated; lệch thì dừng (fail_on_count_mismatch).
"""
import json
from collections import Counter
from datetime import datetime, timezone

from kg.common import load_yaml
from kg.stages.ingest import connect


def _count_lines(path):
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def run(ctx):
    cfg = load_yaml(ctx.config_path("neo4j"))
    ex = cfg.get("export", {})
    base = cfg.get("base_label", "Entity")
    out = ctx.base_dir / ex.get("file", "data/07_export/graph.json")
    out.parent.mkdir(parents=True, exist_ok=True)

    drv, db = connect(cfg)
    nodes, rels = [], []
    with drv.session(database=db) as s:
        for rec in s.run(f"MATCH (n:{base}) RETURN n.id AS id, labels(n) AS labels, properties(n) AS p ORDER BY n.id"):
            nodes.append({"id": rec["id"], "labels": sorted(x for x in rec["labels"] if x != base),
                          "properties": rec["p"]})
        q = (f"MATCH (a:{base})-[r]->(b:{base}) RETURN r.id AS id, type(r) AS type, a.id AS s, b.id AS t, "
             "properties(r) AS p ORDER BY type, s, t, id")
        for rec in s.run(q):
            rels.append({"id": rec["id"], "type": rec["type"], "source": rec["s"], "target": rec["t"],
                         "properties": rec["p"]})
        version = s.run("CALL dbms.components() YIELD name, versions RETURN name + ' ' + versions[0] AS v").single()["v"]
    drv.close()

    src = ctx.work / "06_validated"
    exp_n, exp_r = _count_lines(src / "nodes.jsonl"), _count_lines(src / "relationships.jsonl")
    ok = len(nodes) == exp_n and len(rels) == exp_r
    if not ok and ex.get("fail_on_count_mismatch", True):
        raise SystemExit(f"✘ export: Neo4j có {len(nodes)} node / {len(rels)} cạnh, 06_validated có {exp_n} / {exp_r}")

    meta = {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_id": ctx.run_id, "source": f"Neo4j ({version})", "domain": ctx.target_domain,
        "node_count": len(nodes), "relationship_count": len(rels),
        "nodes_by_label": dict(Counter(":".join(n["labels"]) for n in nodes).most_common()),
        "relationships_by_type": dict(Counter(r["type"] for r in rels).most_common()),
        "conventions": "labels = [node_type, subtype]; relationship type = ontology name in UPPERCASE; "
                       "only canonical direction stored (inverse names: docs/ontology.md)",
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "nodes": nodes, "relationships": rels}, f, ensure_ascii=False)
    res = {"file": str(out), "nodes": len(nodes), "relationships": len(rels), "matches_validated": ok,
           "size_mb": round(out.stat().st_size / 1e6, 1)}
    if ex.get("gzip"):   # bản nén để đính kèm (GitHub Release giới hạn 2 GB/file, repo không chứa data/)
        import gzip
        import shutil
        gz = out.with_name(out.name + ".gz")
        with open(out, "rb") as fi, gzip.open(gz, "wb", compresslevel=9) as fo:
            shutil.copyfileobj(fi, fo)
        res |= {"gzip_file": str(gz), "gzip_mb": round(gz.stat().st_size / 1e6, 1)}
    return res
