"""Truy vết 1 entity qua từng stage của pipeline (đọc file trung gian trong data/), để demo quá trình ingest.

Tìm theo id: quét nhị phân (mmap) từng file tìm chuỗi id rồi chỉ parse các dòng chứa nó -> nhanh dù file ~90MB.
"""
import csv
import json
import mmap
from pathlib import Path

from kg.common import expand_inputs


def find_lines(path, needle):
    """Các bản ghi JSON (mỗi dòng 1 bản ghi) có chứa chuỗi `needle`."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return []
    nb = needle.encode("utf-8")
    out = []
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        pos = mm.find(nb)
        while pos != -1:
            start = mm.rfind(b"\n", 0, pos) + 1
            end = mm.find(b"\n", pos)
            end = len(mm) if end == -1 else end
            try:
                out.append(json.loads(mm[start:end].decode("utf-8")))
            except ValueError:
                pass
            pos = mm.find(nb, end)
    return out


def _csv_rows(path, col, value):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get(col) == value]


def _kg(rec, *keys):
    k = rec.get("_kg") or {}
    return {x: k.get(x) for x in keys if k.get(x) not in (None, [], {}, "")}


def trace(settings, entity_id):
    """Danh sách bước: {stage, status: ok|merged|excluded|stop|missing, title, detail, record?}."""
    work, cfg = settings.work, settings.pipeline
    steps = []

    def add(stage, status, title, detail=None, record=None):
        steps.append({"stage": stage, "status": status, "title": title, "detail": detail or {}, "record": record})

    # 0. input
    raw, src_file = None, None
    try:
        files = expand_inputs(cfg.get("inputs", []), settings.base)
    except FileNotFoundError:
        files = []
    for fp in files:
        for r in find_lines(fp, f'"{entity_id}"'):
            if r.get("id") == entity_id:
                raw, src_file = r, fp
    if raw is None:
        add("input", "missing", "Không thấy id trong các file đầu vào", {"files": [Path(f).name for f in files]})
    else:
        add("input", "ok", "Bản ghi gốc", {"file": Path(src_file).name, "canonical_name": raw.get("canonical_name"),
                                          "path": (raw.get("attrs") or {}).get("path")}, raw)

    # 1. split_domain
    split = None
    for f in sorted((work / "01_split").glob("*.jsonl")):
        for r in find_lines(f, f'"{entity_id}"'):
            if r.get("id") == entity_id:
                split = r
    if split is None:
        add("split_domain", "missing", "Chưa qua bước chia domain (chạy lại pipeline)")
        return steps
    dom = split["_kg"]["domain"]
    if dom != settings.pipeline["target_domain"]:
        add("split_domain", "stop", f"Thuộc domain {dom} — nhóm khác phụ trách, dừng tại đây",
            _kg(split, "domain", "domain_rule"))
        return steps
    add("split_domain", "ok", f"Domain {dom}", _kg(split, "domain", "domain_rule", "source_hash"))

    # 2. clean
    clean = [r for r in find_lines(work / "02_clean" / "entities.jsonl", f'"{entity_id}"')]
    own = next((r for r in clean if r.get("id") == entity_id), None)
    if own is None:
        junk = [r for r in find_lines(work / "02_clean" / "junk.jsonl", f'"{entity_id}"') if r.get("id") == entity_id]
        merged = _csv_rows(work / "02_clean" / "merge_log.csv", "merged_id", entity_id)
        if junk:
            add("clean", "excluded", "Bị loại là bản ghi rác (junk)", _kg(junk[0], "flags"))
        elif merged:
            m = merged[0]
            add("clean", "merged", f"Trùng lặp — gộp vào “{m['into_name']}”", m)
            return steps + trace(settings, m["into_id"])[2:] if m["into_id"] != entity_id else steps
        else:
            add("clean", "missing", "Không thấy sau bước clean")
        return steps
    add("clean", "ok", "Chuẩn hóa tên & taxonomy",
        _kg(own, "name", "name_norm", "levels", "flags", "merged_ids"))

    # 3. map_nodes
    mapped, where = None, None
    for fname, label in (("nodes.jsonl", "node"), ("excluded.jsonl", "excluded"),
                         ("reify_pending.jsonl", "reify"), ("unmapped.jsonl", "unmapped")):
        for r in find_lines(work / "03_nodes" / fname, f'"{entity_id}"'):
            if r.get("id") == entity_id:
                mapped, where = r, label
    if mapped is None:
        add("map_nodes", "missing", "Không thấy sau bước gán node type")
        return steps
    det = _kg(mapped, "node_type", "subtype", "mapping_rule", "props", "refinements", "reify")
    if where == "excluded":
        add("map_nodes", "excluded", "Không phải thực thể (NonEntity) — không đưa vào graph", det)
        return steps
    if where == "unmapped":
        add("map_nodes", "stop", "Chưa có quy tắc gán node type", det)
        return steps
    if where == "reify":
        add("map_nodes", "ok", "Danh hiệu tập thể → chuyển thành cạnh received_award (reification)", det)
    else:
        add("map_nodes", "ok", f"{mapped['_kg']['node_type']}:{mapped['_kg'].get('subtype')}", det)

    # 4. resolve
    node_id = entity_id
    if where != "reify":
        res = [r for r in find_lines(work / "04_resolved" / "entities.jsonl", f'"{entity_id}"') if r.get("id") == entity_id]
        er = _csv_rows(work / "04_resolved" / "er_merge_log.csv", "merged_id", entity_id)
        if er:
            m = er[0]
            node_id = m["canonical_id"]
            add("resolve", "merged", f"Entity resolution — gộp vào “{m['canonical_name']}”",
                {"rule": m["rule"], "key": m["key"], "canonical_id": node_id})
        elif res:
            loc = ((res[0].get("_kg") or {}).get("loc") or {}).get("deepest")
            add("resolve", "ok", "Không trùng entity khác" + ("; gắn vị trí từ tên" if loc else ""),
                _kg(res[0], "loc", "er_key", "aliases"))
        else:
            add("resolve", "missing", "Không thấy sau bước entity resolution")
            return steps

    # 5. extract_relations + 6. validate
    gnode = next((r for r in find_lines(work / "06_validated" / "nodes.jsonl", f'"{node_id}"')
                  if r.get("id") == node_id), None)
    rels = [r for r in find_lines(work / "06_validated" / "relationships.jsonl", f'"{node_id}"')
            if node_id in (r.get("source"), r.get("target")) or r.get("source_entity_id") == entity_id]
    if where == "reify":
        rels += [r for r in find_lines(work / "06_validated" / "relationships.jsonl", f'"{entity_id}"')
                 if r not in rels]
    residual = [r for r in find_lines(work / "05_graph" / "residual_l5.jsonl", f'"{node_id}"') if r.get("id") == node_id]
    names = _names(work, {x for r in rels for x in (r["source"], r["target"])})
    edges = [{"type": r["type"], "dir": "out" if r["source"] == node_id else "in",
              "other": names.get(r["target"] if r["source"] == node_id else r["source"]),
              "other_id": r["target"] if r["source"] == node_id else r["source"],
              "method": r.get("method"), "rule": r.get("rule"), "confidence": r.get("confidence"),
              "evidence": r.get("evidence"), "valid_to": r.get("valid_to")} for r in rels]
    add("extract_relations", "ok" if edges else "stop",
        f"{len(edges)} quan hệ được bóc",
        {"edges": edges, "missing_relations": residual[0].get("missing") if residual else []})
    viol = [r for r in find_lines(work / "06_validated" / "violations.jsonl", f'"{node_id}"')]
    add("validate", "ok" if gnode or where == "reify" else "missing",
        "Qua kiểm tra ràng buộc ontology" if not viol else f"{len(viol)} vi phạm ràng buộc",
        {"violations": viol[:10]}, gnode)

    # 7. Neo4j
    add("ingest", "pending", "Kiểm tra trong Neo4j",
        {"node_id": node_id if where != "reify" else None, "rel_ids": [r["id"] for r in rels]})
    return steps


def _names(work, ids):
    """id -> tên cho đầu mút cạnh (đọc 06_validated/nodes.jsonl, chỉ parse dòng chứa id cần tìm)."""
    out = {}
    for i in ids:
        for r in find_lines(work / "06_validated" / "nodes.jsonl", f'"id": "{i}"'):
            if r.get("id") == i:
                out[i] = r.get("name")
    return out
