"""Stage ontology_doc: sinh Graph Ontology Document (markdown) từ config/ontology.yaml.

Input : config/ontology.yaml, config/node_type_mapping.yaml, {work_dir}/03_nodes/*.jsonl (số lượng & ví dụ thật)
Output: {docs_dir}/ontology.md

KHÔNG sửa tay docs/ontology.md — sửa ontology.yaml rồi chạy lại để tài liệu luôn khớp config.
"""
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from kg.common import iter_records
from kg.ontology import Ontology

EXAMPLES_PER_SUBTYPE = 3


def _load_nodes(ctx):
    d = ctx.work / "03_nodes"
    nodes = list(iter_records(d / "nodes.jsonl")) if (d / "nodes.jsonl").exists() else []
    reify = list(iter_records(d / "reify_pending.jsonl")) if (d / "reify_pending.jsonl").exists() else []
    excluded = list(iter_records(d / "excluded.jsonl")) if (d / "excluded.jsonl").exists() else []
    return nodes, reify, excluded


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


DB_CHOICE = [  # (tiêu chí, Neo4j, lựa chọn khác)
    ("Mô hình dữ liệu", "Property graph: thuộc tính đặt thẳng trên cạnh (`valid_from`, `confidence`, `method`, `provenance`) "
     "— khớp ontology này", "RDF store (GraphDB, Fuseki): cạnh có thuộc tính phải reify / RDF-star, nặng hơn cho POC"),
    ("Truy vấn đa bước", "Cypher, đường đi biến độ dài (`-[:LOCATED_IN*1..3]->`) ngắn gọn, dễ đọc",
     "SPARQL property path tương đương nhưng dài hơn; ArangoDB AQL / Gremlin ít người dùng hơn"),
    ("Vận hành", "Image Docker chính thức, giao diện web (Browser), driver Python, APOC; một container là đủ",
     "NebulaGraph / JanusGraph: nhiều dịch vụ (storage, meta, index), quá nặng cho ~85k node"),
    ("Tìm theo tên", "Index thuộc tính + full-text (Lucene) có sẵn trên name/aliases",
     "Nhiều hệ cần gắn thêm Elasticsearch / Solr"),
    ("Mở rộng", "Community: một máy, đủ cho hàng triệu node; cần cụm thì chuyển Enterprise/Aura, giữ nguyên Cypher",
     "Hệ phân tán (Nebula, JanusGraph) mạnh khi hàng tỷ cạnh — chưa cần ở quy mô này"),
]


def _storage_section(w, ctx, onto):
    """Mục 7: lý do chọn Graph DB + cách ontology được lưu trong Neo4j (đọc config/neo4j.yaml)."""
    from kg.common import load_yaml
    try:
        neo = load_yaml(ctx.config_path("neo4j"))
    except (KeyError, OSError):
        return
    base = neo.get("base_label", "Entity")
    w("## 7. Lưu trữ trên Graph Database\n")
    w("### 7.1 Lựa chọn Graph DB: Neo4j 5 Community\n")
    w("| Tiêu chí | Neo4j | Lựa chọn khác |")
    w("|---|---|---|")
    for a, b, c in DB_CHOICE:
        w(f"| {a} | {b} | {c} |")
    w("")
    w("### 7.2 Ánh xạ ontology → Neo4j\n")
    t0 = next(iter(onto.node_types))
    st0 = next(iter(onto.node_types[t0].get("subtypes") or {}), None)
    r0 = next(iter(onto.rels))
    lab = ":".join([base, t0] + ([st0] if st0 else []))
    w(f"- **Node**: mỗi node mang 3 label `:{base}:<NodeType>:<Subtype>` (ví dụ `:{lab}`). `{base}` là label chung "
      "để đặt ràng buộc unique và full-text; NodeType/Subtype lấy đúng tên trong ontology và được kiểm tra trước khi ghi.")
    w("- **Thuộc tính node**: `id` (khóa, ổn định giữa các lần chạy), `name`, `aliases`, `node_type`, `subtype`, "
      "`origin` (`data` | `derived`), `source_ids` (id entity gốc đã gộp), `name_key` / `alias_keys` (tên không dấu, "
      "chữ thường để tra khi người dùng gõ không dấu), `run_id`, cùng thuộc tính riêng theo loại "
      "(ví dụ `year`, `is_series`, `scope`, mã đơn vị hành chính).")
    w(f"- **Quan hệ**: tên trong ontology viết HOA (ví dụ `{r0}` → `:{r0.upper()}`), luôn có hướng Source → Target như mục 3. "
      "Thuộc tính cạnh: `id`, `method` (L0–L5), `rule`, `confidence`, `provenance`, `evidence`, `source_entity_id`, "
      "`valid_from` / `valid_to` (nếu có), `run_id`.")
    w(f"- **Ràng buộc / index**: unique `(:{base} {{id}})`; index `name` trên "
      + ", ".join(f"`:{x}`" for x in neo.get("name_index_labels", []))
      + "; index `name_key`"
      + (f"; full-text `{neo['fulltext_index']['name']}` trên " + ", ".join(f"`{p}`" for p in neo['fulltext_index']['properties'])
         + f" (analyzer `{neo['fulltext_index'].get('analyzer', 'standard-no-stop-words')}`, tìm được cả khi gõ không dấu)"
         if neo.get("fulltext_index") else "") + ".")
    w(f"- **Ghi dữ liệu**: `MERGE` theo `id` theo lô {neo.get('batch_size', 2000):,} bản ghi, "
      f"{'dọn node/cạnh không còn trong lần chạy mới (`prune_stale`)' if neo.get('prune_stale') else 'không dọn bản cũ'}; "
      "chi tiết và kết quả kiểm tra ở `docs/evaluation_report.md` mục 3.")
    w("")
    w("Ví dụ truy vấn:\n")
    w("```cypher")
    w(f"// tìm theo tên hoặc tên gọi khác\nCALL db.index.fulltext.queryNodes('{(neo.get('fulltext_index') or {}).get('name', 'entity_names')}', "
      "'Quan họ') YIELD node, score RETURN node.name, labels(node), score LIMIT 5;")
    w("// sự kiện diễn ra ở một tỉnh (đi qua cấp xã/huyện)\nMATCH (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->"
      "(p:Location {name: 'Tỉnh Bắc Ninh'}) RETURN e.name LIMIT 10;")
    w("```")
    w("")


def run(ctx):
    onto = Ontology(ctx.config_path("ontology"))
    nodes, reify, excluded = _load_nodes(ctx)

    count = Counter((r["_kg"]["node_type"], r["_kg"]["subtype"]) for r in nodes)
    series = Counter(r["_kg"]["subtype"] for r in nodes if (r["_kg"].get("props") or {}).get("is_series"))
    count_type = Counter(r["_kg"]["node_type"] for r in nodes)
    examples = defaultdict(list)
    for r in sorted(nodes, key=lambda r: r["id"]):
        k = (r["_kg"]["node_type"], r["_kg"]["subtype"])
        if len(examples[k]) < EXAMPLES_PER_SUBTYPE:
            examples[k].append(r["_kg"]["name"])

    L = []
    w = L.append
    w(f"# Graph Ontology Document — {onto.raw.get('domain')}\n")
    w(f"> Sinh tự động từ `config/ontology.yaml` (v{onto.raw.get('version')}) ngày {date.today().isoformat()}. "
      f"**Không sửa tay** — sửa file YAML rồi chạy `python run_pipeline.py --stages ontology_doc`.\n")
    w(f"Số liệu & ví dụ lấy từ dữ liệu sau stage `map_nodes`: {len(nodes)} node, "
      f"{len(reify)} entity chờ tách, {len(excluded)} entity bị loại.\n")

    w("## 1. Quy ước\n")
    for c in onto.raw.get("conventions", []):
        w(f"- {c}")
    w("")
    if onto.raw.get("changelog"):
        w("### Lịch sử thay đổi\n")
        for ver, items in onto.raw["changelog"].items():
            w(f"**v{ver}**")
            for it in items:
                w(f"- {it}")
            w("")

    # ---------------------------------------------------------- Node types
    w("## 2. Node types\n")
    w("| Node type | Nguồn gốc | Mô tả | Wikidata | Số node |")
    w("|---|---|---|---|---|")
    origin_vi = {"data": "dữ liệu", "derived": "pipeline sinh", "data+derived": "dữ liệu + pipeline sinh",
                 "stub": "tham chiếu liên domain"}
    for name, nt in onto.node_types.items():
        w(f"| **{name}** | {origin_vi.get(nt.get('origin'), nt.get('origin'))} | {_cell(nt.get('description', ''))} "
          f"| {nt.get('wikidata', '')} | {count_type.get(name, '—')} |")
    w("")
    for name, nt in onto.node_types.items():
        subs = nt.get("subtypes") or {}
        if not subs:
            continue
        w(f"### {name}\n")
        w(f"Thuộc tính: `{', '.join(nt.get('properties', []))}`\n")
        has_series = name == "Event"
        w("| Subtype | Mô tả | Số node |" + (" trong đó chuỗi (is_series) |" if has_series else "") + " Ví dụ |")
        w("|---|---|---|" + ("---|" if has_series else "") + "---|")
        for s, desc in subs.items():
            ex = "; ".join(examples.get((name, s), [])) or "—"
            extra = f" {series.get(s, 0)} |" if has_series else ""
            w(f"| {s} | {_cell(desc)} | {count.get((name, s), 0)} |{extra} {_cell(ex)} |")
        w("")
    if onto.excluded:
        w("### Bị loại khỏi graph\n")
        for k, v in onto.excluded.items():
            w(f"- **{k}** ({len(excluded)} entity): {v}")
        w("")

    # ---------------------------------------------------------- Relationships
    w("## 3. Relationship types\n")
    w("| Nhóm | Relationship | Source → Target | Nghịch đảo | Ràng buộc | Tạo bởi | Wikidata |")
    w("|---|---|---|---|---|---|---|")
    for name, r in onto.rels.items():
        cons = []
        if r.get("max_per_source"):
            cons.append(f"tối đa {r['max_per_source']}/source")
        if r.get("acyclic"):
            cons.append("không chu trình")
        if r.get("temporal"):
            cons.append("có thời gian hiệu lực")
        if r.get("unique_property_per_target"):
            cons.append(f"`{r['unique_property_per_target']}` duy nhất / target")
        if r.get("status") == "cross_domain":
            cons.append("*liên domain*")
        if r.get("target_where"):
            cons.append("đích: " + ", ".join(f"{k}={v}" for k, v in r["target_where"].items()))
        st = "; ".join(f"{a} → {b}" for a, b in r["pairs"]) if r.get("pairs") \
            else f"{', '.join(r['source'])} → {', '.join(r['target'])}"
        w(f"| {r.get('group')} | `{name}` | {st} "
          f"| `{r.get('inverse') or '—'}` | {'; '.join(cons) or '—'} | {', '.join(r.get('methods', [])) or '—'} "
          f"| {r.get('wikidata', '')} |")
    w("")
    w("### Chi tiết\n")
    for name, r in onto.rels.items():
        w(f"**`{name}`** — {r.get('description', '')}")
        if r.get("properties"):
            w(f"- Thuộc tính riêng: `{', '.join(r['properties'])}`")
        if r.get("note"):
            w(f"- Ghi chú: {r['note']}")
        if r.get("example"):
            w(f"- Ví dụ: {r['example']}")
        w("")

    w("### Thuộc tính chung của mọi relationship\n")
    w("| Thuộc tính | Bắt buộc | Mô tả |")
    w("|---|---|---|")
    for k, v in onto.raw.get("common_relationship_properties", {}).items():
        w(f"| `{k}` | {'✔' if v.get('required') else ''} | {_cell(v.get('description', ''))} |")
    w("")

    # ---------------------------------------------------------- Matrix
    w("## 4. Ma trận kết nối Source × Target\n")
    types = list(onto.node_types)
    cell = defaultdict(list)
    for name, r in onto.rels.items():
        mark = "*" if r.get("status") == "cross_domain" else ""
        for s, t in onto.pairs(name):
            st, tt = onto.parse_type(s)[0], onto.parse_type(t)[0]
            if f"{name}{mark}" not in cell[(st, tt)]:
                cell[(st, tt)].append(f"{name}{mark}")
    used = [t for t in types if any(cell[(t, x)] or cell[(x, t)] for x in types)]
    w("| Source \\ Target | " + " | ".join(used) + " |")
    w("|---|" + "---|" * len(used))
    for s in used:
        w(f"| **{s}** | " + " | ".join(", ".join(cell[(s, t)]) for t in used) + " |")
    w("\n`*` = quan hệ liên domain (domain khác tạo dữ liệu).\n")

    # ---------------------------------------------------------- Reification
    w("## 5. Tách entity mô tả quan hệ (reification)\n")
    reify_count = Counter(r["_kg"].get("reify") for r in reify)
    for name, rf in onto.reification.items():
        w(f"### `{name}` ({reify_count.get(name, 0)} entity)\n")
        w(f"{rf.get('description', '')}\n")
        w(f"- Relationship tạo ra: `{rf.get('relationship')}`; chủ thể: {', '.join(rf.get('subject_types', []))}")
        w(f"- Không tách chắc chắn: `{rf.get('on_failure')}`")
        if rf.get("award_by_leaf"):
            w("\n| Taxonomy lá | Award đích |")
            w("|---|---|")
            for leaf, award in rf["award_by_leaf"].items():
                w(f"| {_cell(leaf)} | {_cell(award)} |")
        ex = [r["_kg"]["name"] for r in sorted(reify, key=lambda r: r["id"]) if r["_kg"].get("reify") == name][:5]
        if ex:
            w("\nVí dụ entity sẽ được tách: " + "; ".join(ex))
        w("")

    w("## 6. Ánh xạ taxonomy → node type\n")
    w("Quy tắc: `config/node_type_mapping.yaml`. Bảng chi tiết theo nhóm L1: `data/03_nodes/node_type_report.csv`.\n")

    _storage_section(w, ctx, onto)

    out = Path(ctx.base_dir) / ctx.cfg.get("docs_dir", "docs") / "ontology.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"output": str(out.relative_to(ctx.base_dir)), "node_types": len(onto.node_types),
            "relationship_types": len(onto.rels)}
