"""Stage ingest (Bước 6): ghi graph đã validate vào Neo4j — idempotent, hỗ trợ tạo mới, cập nhật và xóa bản cũ.

Input : {work}/06_validated/{nodes,relationships}.jsonl; config/neo4j.yaml; config/ontology.yaml
Output: Neo4j (label = :Entity + node_type + subtype; quan hệ = tên ontology viết HOA)

- Ràng buộc unique trên (:Entity {id}); MERGE theo id -> chạy lại nhiều lần không sinh bản sao.
- SET n = {...}: thuộc tính luôn khớp đúng lần chạy mới (thuộc tính bị bỏ cũng mất); label subtype đổi thì cập nhật.
- prune_stale: node/cạnh không còn trong output lần này bị xóa (entity bị xóa/gộp khi dữ liệu thay đổi).
- Chỉ ghi khi dữ liệu đã qua stage validate (đọc từ 06_validated). Label / kiểu quan hệ được đối chiếu với ontology
  trước khi ghép vào câu Cypher (không nhận chuỗi tùy ý).
"""
import os
import re
from collections import defaultdict

from kg.common import iter_records, load_yaml
from kg.ontology import Ontology
from kg.text import fold

IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def connect(cfg):
    from neo4j import GraphDatabase
    uri = os.environ.get("NEO4J_URI", cfg.get("uri"))
    auth = (os.environ.get("NEO4J_USER", cfg.get("user")), os.environ.get("NEO4J_PASSWORD", cfg.get("password")))
    drv = GraphDatabase.driver(uri, auth=auth)
    try:
        drv.verify_connectivity()
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"✘ không kết nối được Neo4j tại {uri} ({type(e).__name__}: {e}). "
                         "Chạy Neo4j: docker compose up -d neo4j   (hoặc bỏ stage: --stages ... không gồm ingest,export)")
    return drv, os.environ.get("NEO4J_DATABASE", cfg.get("database", "neo4j"))


def _clean(v):
    """Neo4j không nhận null / map / list lẫn kiểu: bỏ null, list -> list chuỗi/số đồng nhất."""
    if isinstance(v, (list, tuple)):
        items = [x for x in v if x is not None and not isinstance(x, (dict, list))]
        if items and len({type(x) for x in items}) > 1:
            items = [str(x) for x in items]
        return items
    if isinstance(v, dict):
        return None
    return v


def node_props(n, run_id):
    p = {"id": n["id"], "name": n["name"], "node_type": n["node_type"], "subtype": n.get("subtype"),
         "aliases": n.get("aliases") or [], "origin": n["origin"], "run_id": run_id}
    for k in ("method", "needs_review"):
        if n.get(k) is not None:
            p[k] = n[k]
    for k, v in (n.get("props") or {}).items():
        if k not in p:
            p[k] = v
    if n.get("source_ids"):
        p["source_ids"] = n["source_ids"]
    p["name_key"] = fold(n["name"])
    p["alias_keys"] = sorted({fold(a) for a in n.get("aliases") or [] if fold(a)})
    return {k: c for k, c in ((k, _clean(v)) for k, v in p.items()) if c is not None}


def rel_props(r, run_id):
    p = {"id": r["id"], "method": r["method"], "rule": r.get("rule"), "confidence": r["confidence"],
         "provenance": r.get("provenance"), "run_id": run_id, "evidence": r.get("evidence"),
         "source_entity_id": r.get("source_entity_id"), "valid_from": r.get("valid_from"), "valid_to": r.get("valid_to"),
         "created_run": r.get("run_id")}
    for k, v in (r.get("props") or {}).items():
        p.setdefault(k, v)
    return {k: c for k, c in ((k, _clean(v)) for k, v in p.items()) if c not in (None, "")}


def batches(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def run(ctx):
    cfg = load_yaml(ctx.config_path("neo4j"))
    onto = Ontology(ctx.config_path("ontology"))
    base = cfg.get("base_label", "Entity")
    bs = cfg.get("batch_size", 2000)
    run_id = ctx.run_id or "manual"
    src = ctx.work / "06_validated"
    nodes = list(iter_records(src / "nodes.jsonl"))
    rels = list(iter_records(src / "relationships.jsonl"))

    allowed_labels = set(onto.node_types) | {s for t in onto.node_types.values() for s in (t.get("subtypes") or {})}
    allowed_rels = set(onto.rels)

    def labels_of(n):
        ls = [n["node_type"]] + ([n["subtype"]] if n.get("subtype") else [])
        for x in ls + [base]:
            if x not in allowed_labels | {base} or not IDENT.match(x):
                raise SystemExit(f"✘ ingest: label không hợp lệ {x!r} (node {n['id']})")
        return ls

    drv, db = connect(cfg)
    stats = defaultdict(int)
    with drv.session(database=db) as s:
        # ------------------------------------------------ schema
        s.run(f"CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:{base}) REQUIRE n.id IS UNIQUE").consume()
        for lb in cfg.get("name_index_labels", []):
            if IDENT.match(lb):
                s.run(f"CREATE INDEX {lb.lower()}_name IF NOT EXISTS FOR (n:{lb}) ON (n.name)").consume()
        # khóa không dấu (name_key / alias_keys) để tra tham số người dùng gõ không dấu, sai hoa thường
        s.run(f"CREATE INDEX entity_name_key IF NOT EXISTS FOR (n:{base}) ON (n.name_key)").consume()
        ft = cfg.get("fulltext_index")
        if ft and IDENT.match(ft["name"]):
            props = ", ".join(f"n.{p}" for p in ft["properties"] if IDENT.match(p))
            analyzer = ft.get("analyzer", "standard-no-stop-words")
            cur = s.run("SHOW INDEXES YIELD name, options WHERE name = $n RETURN options", n=ft["name"]).single()
            if cur and cur["options"]["indexConfig"].get("fulltext.analyzer") != analyzer:
                s.run(f"DROP INDEX {ft['name']}").consume()        # đổi analyzer -> dựng lại index
            s.run(f"CREATE FULLTEXT INDEX {ft['name']} IF NOT EXISTS FOR (n:{base}) ON EACH [{props}] "
                  "OPTIONS {indexConfig: {`fulltext.analyzer`: $a}}", a=analyzer).consume()
        s.run("CALL db.awaitIndexes(300)").consume()

        # ------------------------------------------------ node: gom theo bộ label (label không tham số hóa được)
        by_labels = defaultdict(list)
        for n in nodes:
            by_labels[tuple(labels_of(n))].append({"id": n["id"], "props": node_props(n, run_id)})
        all_subtypes = sorted(allowed_labels)          # mọi label do pipeline quản lý: node type + subtype
        for ls, rows in sorted(by_labels.items()):
            lab = ":".join([base] + list(ls))
            stale_sub = [x for x in all_subtypes if x not in ls and IDENT.match(x)]
            remove = (" REMOVE " + ", ".join(f"n:{x}" for x in stale_sub)) if stale_sub else ""
            q = (f"UNWIND $rows AS row MERGE (n:{base} {{id: row.id}}) "
                 f"SET n = row.props, n:{lab}{remove}")
            for b in batches(rows, bs):
                s.run(q, rows=b).consume()
            stats["nodes_written"] += len(rows)

        # ------------------------------------------------ relationship: gom theo kiểu
        by_type = defaultdict(list)
        for r in rels:
            if r["type"] not in allowed_rels or not IDENT.match(r["type"]):
                raise SystemExit(f"✘ ingest: kiểu quan hệ không hợp lệ {r['type']!r}")
            by_type[r["type"].upper()].append({"id": r["id"], "s": r["source"], "t": r["target"],
                                                "props": rel_props(r, run_id)})
        for t, rows in sorted(by_type.items()):
            q = (f"UNWIND $rows AS row MATCH (a:{base} {{id: row.s}}) MATCH (b:{base} {{id: row.t}}) "
                 f"MERGE (a)-[r:{t} {{id: row.id}}]->(b) SET r = row.props RETURN count(r) AS c")
            for b in batches(rows, bs):
                c = s.run(q, rows=b).single()["c"]
                stats["relationships_written"] += c
                if c != len(b):
                    stats["relationships_missing_endpoint"] += len(b) - c

        # ------------------------------------------------ xóa bản cũ (không có trong lần chạy này)
        if cfg.get("prune_stale", True):
            stats["stale_relationships_deleted"] = _prune_rels(s, base, run_id)
            stats["stale_nodes_deleted"] = _prune_nodes(s, base, run_id)

        # ------------------------------------------------ đối chiếu
        db_nodes = s.run(f"MATCH (n:{base}) RETURN count(n) AS c").single()["c"]
        db_rels = s.run(f"MATCH (:{base})-[r]->(:{base}) RETURN count(r) AS c").single()["c"]
    drv.close()
    if db_nodes != len(nodes) or db_rels != len(rels):
        raise SystemExit(f"✘ ingest: DB có {db_nodes} node / {db_rels} cạnh, output có {len(nodes)} / {len(rels)}")
    return {"nodes": len(nodes), "relationships": len(rels), "db_nodes": db_nodes, "db_relationships": db_rels,
            "node_label_sets": len(by_labels), "relationship_types": len(by_type), **stats, "run_id": run_id}


def _prune_rels(s, base, run_id):
    total = 0
    while True:
        c = s.run(f"MATCH (:{base})-[r]->(:{base}) WHERE r.run_id <> $run WITH r LIMIT 10000 DELETE r "
                  "RETURN count(*) AS c", run=run_id).single()["c"]
        total += c
        if c == 0:
            return total


def _prune_nodes(s, base, run_id):
    total = 0
    while True:
        c = s.run(f"MATCH (n:{base}) WHERE n.run_id <> $run WITH n LIMIT 10000 DETACH DELETE n "
                  "RETURN count(*) AS c", run=run_id).single()["c"]
        total += c
        if c == 0:
            return total
