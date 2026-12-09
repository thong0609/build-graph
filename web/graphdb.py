"""Truy cập Neo4j cho web: tìm kiếm, lân cận của node, câu hỏi mẫu (config/queries.yaml), Cypher console chỉ đọc.

Mọi truy vấn từ web chạy trong transaction READ -> Neo4j từ chối mọi lệnh ghi (CREATE/MERGE/DELETE/SET...).
Chỉ stage ingest của pipeline được ghi vào DB.
"""
import re
import threading

from neo4j import READ_ACCESS, unit_of_work
from neo4j.graph import Node, Path, Relationship

from kg.common import load_yaml
from kg.querying import run_query

_LOCK = threading.Lock()
_DRV = None
_DB = None

LUCENE_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')
SCHEMA_EDGES = ("INSTANCE_OF", "SUBCATEGORY_OF")   # cạnh phân loại: rất nhiều, xếp sau khi lấy lân cận


class GraphUnavailable(RuntimeError):
    pass


def driver(settings):
    """Driver dùng chung (tạo lần đầu, kiểm tra kết nối). Lỗi kết nối -> GraphUnavailable."""
    global _DRV, _DB
    with _LOCK:
        if _DRV is None:
            from kg.stages.ingest import connect
            try:
                _DRV, _DB = connect(load_yaml(settings.config_path("neo4j")))
            except SystemExit as e:          # connect() báo lỗi bằng SystemExit (dùng cho CLI)
                raise GraphUnavailable(str(e)) from None
        return _DRV, _DB


def reset():
    global _DRV
    with _LOCK:
        if _DRV is not None:
            _DRV.close()
        _DRV = None


def session(settings):
    drv, db = driver(settings)
    return drv.session(database=db, default_access_mode=READ_ACCESS)


# ------------------------------------------------------------------ serialize
def ser_node(n):
    p = dict(n)
    return {"_kind": "node", "id": p.get("id") or n.element_id, "eid": n.element_id, "name": p.get("name"),
            "labels": sorted(n.labels), "node_type": p.get("node_type"), "subtype": p.get("subtype"), "props": _plain(p)}


def ser_rel(r):
    """Đầu mút cạnh trong kết quả của driver thường chỉ có element_id (không kèm thuộc tính) -> ghi element_id,
    đổi sang thuộc tính `id` của node bằng remap_edges() khi đã có danh sách node."""
    return {"_kind": "rel", "id": dict(r).get("id") or r.element_id, "type": r.type,
            "source": r.start_node.element_id, "target": r.end_node.element_id, "props": _plain(dict(r))}


def remap_edges(nodes, edges):
    """source/target của cạnh: element_id -> id của node (nodes: iterable các node đã serialize)."""
    eid = {n["eid"]: n["id"] for n in nodes if n.get("eid")}
    for e in edges:
        e["source"] = eid.get(e["source"], e["source"])
        e["target"] = eid.get(e["target"], e["target"])
    return edges


def _plain(v):
    if isinstance(v, Node):
        return ser_node(v)
    if isinstance(v, Relationship):
        return ser_rel(v)
    if isinstance(v, Path):
        return {"_kind": "path", "nodes": [ser_node(n) for n in v.nodes], "rels": [ser_rel(r) for r in v.relationships]}
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)        # ngày giờ, điểm không gian...


def collect_graph(values, nodes=None, edges=None):
    """Gom node / cạnh xuất hiện trong kết quả (để vẽ). values đã qua _plain."""
    nodes = {} if nodes is None else nodes
    edges = {} if edges is None else edges

    def walk(v):
        if isinstance(v, dict):
            k = v.get("_kind")
            if k == "node":
                nodes[v["id"]] = v
                return
            if k == "rel":
                edges[v["id"]] = v
                return
            if k == "path":
                for n in v["nodes"]:
                    nodes[n["id"]] = n
                for r in v["rels"]:
                    edges[r["id"]] = r
                return
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(values)
    # cạnh có đầu mút không nằm trong kết quả thì không vẽ được
    remap_edges(nodes.values(), edges.values())
    edges = {i: e for i, e in edges.items() if e["source"] in nodes and e["target"] in nodes}
    return list(nodes.values()), list(edges.values())


# ------------------------------------------------------------------ tổng quan
def overview(settings):
    with session(settings) as s:
        by_type = s.run("MATCH (n:Entity) RETURN n.node_type AS t, n.origin AS origin, count(*) AS c").data()
        by_rel = s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c ORDER BY c DESC").data()
        by_method = s.run("MATCH ()-[r]->() RETURN r.method AS m, count(*) AS c ORDER BY m").data()
        run_ids = s.run("MATCH (n:Entity) RETURN n.run_id AS r, count(*) AS c ORDER BY c DESC LIMIT 3").data()
    types = {}
    for r in by_type:
        t = types.setdefault(r["t"] or "?", {"type": r["t"] or "?", "total": 0, "by_origin": {}})
        t["total"] += r["c"]
        t["by_origin"][r["origin"] or "?"] = r["c"]
    return {"nodes": sum(t["total"] for t in types.values()), "relationships": sum(r["c"] for r in by_rel),
            "node_types": sorted(types.values(), key=lambda t: -t["total"]), "relationship_types": by_rel,
            "methods": by_method, "run_ids": run_ids}


# ------------------------------------------------------------------ tìm kiếm & lân cận
def lucene_query(text):
    """'Lễ hội Quan' -> '"lễ hội quan"^4 OR (lễ AND hội AND quan*)' (full-text index entity_names)."""
    toks = [LUCENE_SPECIAL.sub(r"\\\1", t) for t in (text or "").lower().split()]
    toks = [t for t in toks if t]
    if not toks:
        return None
    terms = " AND ".join(toks[:-1] + [toks[-1] + "*"])
    phrase = LUCENE_SPECIAL.sub(r"\\\1", " ".join((text or "").lower().split()))
    return f'"{phrase}"^4 OR ({terms})'


def search(settings, text, limit=20, node_type=None):
    q = lucene_query(text)
    if not q:
        return []
    cy = ("CALL db.index.fulltext.queryNodes('entity_names', $q) YIELD node, score "
          "WHERE $t IS NULL OR node.node_type = $t "
          "RETURN node.id AS id, node.name AS name, node.node_type AS node_type, node.subtype AS subtype, "
          "node.aliases AS aliases, node.origin AS origin, score, COUNT { (node)--() } AS degree "
          "ORDER BY (toLower(node.name) = toLower($text) OR toLower($text) IN [a IN coalesce(node.aliases, []) | toLower(a)]) DESC, "
          "score DESC LIMIT $limit")
    with session(settings) as s:
        try:
            return s.run(cy, q=q, t=node_type or None, limit=limit, text=text.strip()).data()
        except Exception:  # noqa: BLE001  — index chưa có (DB trống) -> tìm theo chuỗi con
            return s.run("MATCH (node:Entity) WHERE toLower(node.name) CONTAINS toLower($text) "
                         "AND ($t IS NULL OR node.node_type = $t) "
                         "RETURN node.id AS id, node.name AS name, node.node_type AS node_type, "
                         "node.subtype AS subtype, node.aliases AS aliases, node.origin AS origin, 1.0 AS score, "
                         "COUNT { (node)--() } AS degree LIMIT $limit", text=text, t=node_type or None,
                         limit=limit).data()


def neighbors(settings, node_id, limit=80):
    """Node + tối đa `limit` cạnh kề (ưu tiên cạnh ngữ nghĩa trước cạnh phân loại) + thống kê bậc theo kiểu."""
    with session(settings) as s:
        rec = s.run("MATCH (n:Entity {id: $id}) RETURN n", id=node_id).single()
        if rec is None:
            return None
        center = ser_node(rec["n"])
        rows = s.run("MATCH (n:Entity {id: $id})-[r]-(m) "
                     "RETURN r, m ORDER BY CASE WHEN type(r) IN $schema THEN 1 ELSE 0 END, type(r), m.name "
                     "LIMIT $limit", id=node_id, schema=list(SCHEMA_EDGES), limit=limit)
        nodes, edges = {center["id"]: center}, {}
        for r in rows:
            m = ser_node(r["m"])
            nodes[m["id"]] = m
            e = ser_rel(r["r"])
            edges[e["id"]] = e
        deg = s.run("MATCH (n:Entity {id: $id})-[r]-(m) "
                    "RETURN type(r) AS type, startNode(r) = n AS outgoing, count(*) AS c ORDER BY c DESC",
                    id=node_id).data()
    remap_edges(nodes.values(), edges.values())
    return {"center": center, "nodes": list(nodes.values()), "edges": list(edges.values()),
            "degree": deg, "degree_total": sum(d["c"] for d in deg), "shown": len(edges)}


def count_rels(settings, rel_ids):
    if not rel_ids:
        return 0
    with session(settings) as s:
        return s.run("MATCH ()-[r]->() WHERE r.id IN $ids RETURN count(r) AS c", ids=list(rel_ids)).single()["c"]


# ------------------------------------------------------------------ câu hỏi mẫu
def catalog(settings):
    raw = load_yaml(settings.config_path("queries"))
    groups = raw.get("groups", {})
    out = []
    for q in raw.get("queries", []):
        out.append({"id": q["id"], "group": q.get("group"), "group_label": groups.get(q.get("group"), q.get("group")),
                    "priority": q.get("priority"), "question": q.get("question"), "path": q.get("path") or [],
                    "params": {k: {"value": v.get("value"), "type": v.get("type")}
                               for k, v in (q.get("params") or {}).items()},
                    "cypher": q.get("cypher", "").strip(), "expect": (q.get("expect") or []) + (q.get("expect_derived") or []),
                    "depends_on": q.get("depends_on") or []})
    return out, raw.get("out_of_scope") or []


def coerce_params(spec, given):
    """Giá trị người dùng nhập (chuỗi) -> đúng kiểu của ví dụ trong queries.yaml; ô trống = null."""
    out = {}
    for k, v in spec.items():
        x = (given or {}).get(k, v.get("value"))
        if isinstance(x, str):
            x = x.strip()
            if x == "":
                x = None
            elif isinstance(v.get("value"), int):
                try:
                    x = int(x)
                except ValueError:
                    raise ValueError(f"Tham số {k} phải là số nguyên") from None
        out[k] = x
    return out


def run_catalog_query(settings, qid, given):
    raw = load_yaml(settings.config_path("queries"))
    q = next((x for x in raw.get("queries", []) if x["id"] == qid), None)
    if q is None:
        return None
    examples = q.get("params") or {}
    vals = coerce_params(examples, given)
    user_changed = any(vals[k] != v.get("value") for k, v in examples.items())
    q = dict(q, params={k: dict(v, value=vals[k]) for k, v in examples.items()})
    if user_changed:          # đáp án kỳ vọng chỉ đúng với tham số ví dụ
        q["expect"], q["expect_derived"] = [], []
    with session(settings) as s:
        res = run_query(s, q)
    res["rows"] = _plain(res["rows"])[: settings.web.get("max_rows", 500)]
    res["renamed"] = [list(x) for x in res["renamed"]]
    res["custom_params"] = user_changed
    return res


# ------------------------------------------------------------------ Cypher console (admin, chỉ đọc)
def run_cypher(settings, text, params=None):
    timeout = settings.web.get("query_timeout_s", 30)
    max_rows = settings.web.get("max_rows", 500)

    @unit_of_work(timeout=timeout)
    def work(tx):
        res = tx.run(text, params or {})
        keys = list(res.keys())
        rows, truncated = [], False
        for i, rec in enumerate(res):
            if i >= max_rows:
                truncated = True
                break
            rows.append({k: _plain(rec[k]) for k in keys})
        summ = res.consume()
        return keys, rows, truncated, summ

    with session(settings) as s:
        keys, rows, truncated, summ = s.execute_read(work)
    nodes, edges = collect_graph(rows)
    return {"keys": keys, "rows": rows, "truncated": truncated, "nodes": nodes, "edges": edges,
            "ms": (summ.result_available_after or 0) + (summ.result_consumed_after or 0)}
