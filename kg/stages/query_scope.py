"""Stage query_scope: kiểm tra & sinh Graph Query Scope Document từ config/queries.yaml.

Input : config/queries.yaml, config/ontology.yaml, {work_dir}/03_nodes/nodes.jsonl (+ reify_pending),
        docs/gold/gold_sample.csv (nếu có — ước lượng quan hệ nào suy được từ tên)
Output: {docs_dir}/query_scope.md

Lint (dừng pipeline nếu lỗi):
  - path: relationship có trong ontology, Source/Target là node type/subtype hợp lệ và được relationship cho phép
  - cypher: label và kiểu quan hệ có trong ontology, tập quan hệ khớp path, tham số khớp params
  - params/expect: ví dụ phải có thật trong dữ liệu (trừ node type do pipeline sinh: Location...; Category khớp tên taxonomy)
  - mọi quan hệ được dùng phải có trong relationship_plan
KHÔNG sửa tay docs/query_scope.md — sửa queries.yaml rồi chạy  python run_pipeline.py --stages query_scope
"""
import re
from collections import Counter, defaultdict
from datetime import date

from kg.common import iter_records, load_yaml
from kg.gold import load_rows, relation_basis
from kg.ontology import Ontology

STEP = re.compile(r"^\s*([\w:]+)\s+-(\w+)(\*?)->\s+([\w:]+)\s*$")
CY_REL = re.compile(r"\[\s*\w*\s*:\s*([A-Z_]+(?:\s*\|\s*:?[A-Z_]+)*)")
CY_PARAM = re.compile(r"\$(\w+)")
CY_LABEL = re.compile(r"[\w(]:([A-Za-z]\w*)")
PRIO = ["must", "should", "could"]


def _compatible(onto, rel, a, b):
    """Có cặp (source, target) nào của rel tương thích với (a, b) không. Subtype None = bất kỳ."""
    at, asub = onto.parse_type(a)
    bt, bsub = onto.parse_type(b)
    for ps, pt in onto.pairs(rel):
        pst, pss = onto.parse_type(ps)
        ptt, pts = onto.parse_type(pt)
        if pst == at and ptt == bt and (pss is None or asub is None or pss == asub) \
                and (pts is None or bsub is None or pts == bsub):
            return True
    return False


def _load_index(ctx):
    d = ctx.work / "03_nodes"
    by_name, categories = defaultdict(set), set()
    type_count = Counter()
    for fn in ("nodes.jsonl", "reify_pending.jsonl"):
        p = d / fn
        if not p.exists():
            continue
        for r in iter_records(p):
            kg = r["_kg"]
            categories.update(kg.get("levels") or [])
            if kg.get("node_type"):
                by_name[kg["name"]].add((kg["node_type"], kg.get("subtype")))
                type_count[kg["node_type"]] += 1
                type_count[f"{kg['node_type']}:{kg.get('subtype')}"] += 1
    return by_name, categories, type_count


def lint(qs, onto, by_name, categories):
    errors, notes = [], []
    groups, prios = qs.get("groups", {}), qs.get("priorities", {})
    plan = qs.get("relationship_plan", {})
    node_labels = set(onto.node_types)
    for nt in onto.node_types.values():
        node_labels |= set((nt.get("subtypes") or {}))
    seen = set()
    for q in qs.get("queries", []):
        qid = q.get("id", "?")
        err = lambda m: errors.append(f"{qid}: {m}")  # noqa: E731
        if qid in seen:
            err("id trùng")
        seen.add(qid)
        if q.get("group") not in groups:
            err(f"group '{q.get('group')}' không có trong groups")
        if q.get("priority") not in prios:
            err(f"priority '{q.get('priority')}' không hợp lệ")
        path_rels = set()
        for step in q.get("path", []):
            m = STEP.match(step)
            if not m:
                err(f"path sai định dạng: '{step}'")
                continue
            a, rel, _, b = m.groups()
            path_rels.add(rel)
            if rel not in onto.rels:
                err(f"relationship '{rel}' không có trong ontology")
                continue
            for spec in (a, b):
                if not onto.has_type(*onto.parse_type(spec)):
                    err(f"node type '{spec}' không có trong ontology")
            if not _compatible(onto, rel, a, b):
                err(f"ontology không cho phép {a} -{rel}-> {b}")
            if rel not in plan:
                err(f"'{rel}' chưa có trong relationship_plan")
        cy = q.get("cypher", "")
        cy_rels = set()
        for grp in CY_REL.findall(cy):
            cy_rels |= {x.strip(" :").lower() for x in grp.split("|")}
        for r in cy_rels - set(onto.rels):
            err(f"cypher dùng quan hệ '{r.upper()}' không có trong ontology")
        if cy_rels != path_rels:
            err(f"quan hệ trong cypher {sorted(cy_rels)} khác path {sorted(path_rels)}")
        stripped = re.sub(r"\{[^}]*\}", "", re.sub(r"\[[^\]]*\]", "", cy))
        for lab in set(CY_LABEL.findall(stripped)) - node_labels:
            err(f"cypher dùng label '{lab}' không có trong ontology")
        params = q.get("params") or {}
        used = set(CY_PARAM.findall(cy))
        if used != set(params):
            err(f"tham số cypher {sorted(used)} khác params {sorted(params)}")
        for pname, p in params.items():
            if not p.get("type"):
                continue
            t, sub = onto.parse_type(p["type"])
            origin = onto.node_types.get(t, {}).get("origin", "")
            val = p.get("value")
            if t == "Category":
                if val not in categories:
                    err(f"param {pname}: '{val}' không phải tên nhóm taxonomy")
            elif origin == "derived":
                notes.append(f"{qid}: param {pname} = '{val}' ({p['type']}) sẽ có sau bước 4")
            else:
                found = by_name.get(val, set())
                if not any(ft == t and (sub is None or fs == sub) for ft, fs in found):
                    err(f"param {pname}: không có entity '{val}' kiểu {p['type']} trong dữ liệu"
                        + (f" (có kiểu {sorted(found)})" if found else ""))
        for name in q.get("expect") or []:
            if name not in by_name:
                err(f"expect: không có entity '{name}' trong dữ liệu")
    for rel in plan:
        if rel not in onto.rels:
            errors.append(f"relationship_plan: '{rel}' không có trong ontology")
    return errors, notes


def _hops(q):
    """Số bước trên đường đi = số dòng path; '+' nếu có bước lặp (-rel*->)."""
    steps = [STEP.match(s) for s in q.get("path", [])]
    var = any(m.group(3) for m in steps if m)
    return f"{len(steps)}+" if var else str(len(steps))


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def run(ctx):
    qs = load_yaml(ctx.config_path("queries"))
    onto = Ontology(ctx.config_path("ontology"))
    by_name, categories, type_count = _load_index(ctx)
    errors, notes = lint(qs, onto, by_name, categories)
    if errors:
        raise SystemExit("queries.yaml lỗi:\n  - " + "\n  - ".join(errors))

    gold_path = ctx.base_dir / qs.get("gold_set", "docs/gold/gold_sample.csv")
    basis = relation_basis(load_rows(gold_path))
    queries = qs["queries"]
    plan = qs.get("relationship_plan", {})

    def q_rels(q):
        return list(dict.fromkeys(STEP.match(s).group(2) for s in q["path"]))

    def n_share(rel):
        n, k = basis[(rel, "N")], basis[(rel, "K")]
        return (n / (n + k), n + k) if n + k else (None, 0)

    def signal(q):
        """Mức khả thi không cần tri thức ngoài: tỷ lệ [N] thấp nhất trong các quan hệ (gold set)."""
        shares = [n_share(r)[0] for r in q_rels(q) if r not in ("instance_of", "subcategory_of")]
        shares = [s for s in shares if s is not None]
        if not shares:
            return "—", None
        s = min(shares)
        return ("cao" if s >= 0.7 else "trung bình" if s >= 0.4 else "thấp"), s

    rel_use = defaultdict(Counter)
    for q in queries:
        for r in q_rels(q):
            rel_use[r][q["priority"]] += 1

    by_prio = Counter(q["priority"] for q in queries)
    by_hops = Counter(_hops(q).rstrip("+") for q in queries)
    multi = sum(1 for q in queries if _hops(q) not in ("1",))

    L = []
    w = L.append
    w(f"# Graph Query Scope Document — {onto.raw.get('domain')}\n")
    w(f"> Sinh tự động từ `config/queries.yaml` (v{qs.get('version')}) ngày {date.today().isoformat()}, đối chiếu "
      f"ontology v{onto.raw.get('version')} và dữ liệu sau `map_nodes`. **Không sửa tay** — sửa YAML rồi chạy "
      f"`python run_pipeline.py --stages query_scope`.\n")
    w("## 1. Tổng quan\n")
    w(f"- **{len(queries)} câu hỏi**: " + ", ".join(f"{by_prio[p]} {p}" for p in PRIO) + ".")
    w(f"- **{multi}/{len(queries)} câu nhiều bước** (multi-hop). Theo số bước: "
      + ", ".join(f"{k} bước: {v}" for k, v in sorted(by_hops.items())) + " (dấu + = có bước lặp 1..n, vd leo cây hành chính hoặc cây tổ chức).")
    used = set(rel_use)
    w(f"- Dùng **{len(used)}/{len(onto.rels)} relationship** của ontology. "
      f"Quan hệ không có câu hỏi nào cần thì để sau ở bước 4.")
    w(f"- {len(qs.get('out_of_scope', []))} nhóm câu hỏi nằm ngoài phạm vi (mục 5).")
    w("- Mọi câu đã qua lint: quan hệ và label có trong ontology, cặp Source→Target hợp lệ, ví dụ tham số và "
      "đáp án kỳ vọng có thật trong dữ liệu.\n")
    w("**Mức tín hiệu trong tên**: tỷ lệ quan hệ thấp nhất (trong các quan hệ của câu hỏi) mà gold set đánh dấu "
      "[N] (suy được từ tên/taxonomy). Cao ≥ 70%, trung bình 40–70%, thấp < 40% (cần nguồn ngoài hoặc LLM). "
      "Không tính instance_of/subcategory_of (luôn có từ taxonomy).\n")

    w("## 2. Quy ước Cypher\n")
    for c in qs.get("cypher_conventions", []):
        w(f"- {c}")
    w("")

    w("## 3. Danh sách câu hỏi\n")
    w("| ID | Nhóm | Ưu tiên | Câu hỏi | Chuỗi quan hệ | Số bước | Tín hiệu trong tên |")
    w("|---|---|---|---|---|---|---|")
    for q in queries:
        sig, s = signal(q)
        w(f"| {q['id']} | {qs['groups'][q['group']]} | {q['priority']} | {_cell(q['question'])} | "
          f"{'<br>'.join('`' + _cell(p) + '`' for p in q['path'])} | {_hops(q)} | "
          f"{sig}{f' ({100 * s:.0f}%)' if s is not None else ''} |")
    w("")

    w("## 4. Chi tiết từng câu hỏi\n")
    for gk, gname in qs["groups"].items():
        gq = [q for q in queries if q["group"] == gk]
        if not gq:
            continue
        w(f"### {gname}\n")
        for q in gq:
            w(f"#### {q['id']} — {q['question']}\n")
            w(f"- Ưu tiên: **{q['priority']}** · Số bước: {_hops(q)}")
            first = STEP.match(q["path"][0]).group(1)
            if onto.node_types.get(onto.parse_type(first)[0], {}).get("origin", "") != "derived":
                w(f"- Điểm xuất phát `{first}`: {type_count.get(first, type_count.get(first.split(':')[0], 0)):,} node trong dữ liệu")
            if q.get("params"):
                w("- Ví dụ tham số: " + ", ".join(f"`${k}` = \"{v.get('value')}\"" for k, v in q["params"].items()))
            for r in q_rels(q):
                sh, n = n_share(r)
                gold = f"gold {n} nhãn, {100 * sh:.0f}% [N]" if n else "chưa có nhãn gold"
                w(f"- `{r}`: {', '.join(plan[r]['layers'])} — {plan[r].get('note', '')} ({gold})")
            if q.get("expect"):
                w("- Kết quả phải có (đánh giá ở bước 7): " + "; ".join(q["expect"]))
            if q.get("expect_derived"):
                w("- Kết quả phải có, node sinh ở bước 4: " + "; ".join(q["expect_derived"]))
            if q.get("depends_on"):
                w("- Phụ thuộc: " + "; ".join(q["depends_on"]))
            w("\n```cypher\n" + q["cypher"].rstrip() + "\n```\n")

    w("## 5. Ngoài phạm vi\n")
    w("| Câu hỏi | Lý do | Cần gì để trả lời |")
    w("|---|---|---|")
    for o in qs.get("out_of_scope", []):
        w(f"| {_cell(o['question'])} | {_cell(o['reason'])} | {_cell(o.get('would_need', ''))} |")
    w("")

    w("## 6. Ưu tiên quan hệ cho bước 4\n")
    w("Quan hệ được câu hỏi `must` cần đến bóc trước. Cột gold: số nhãn trong gold set và tỷ lệ [N].\n")
    w("| Relationship | must | should | could | Lớp dự kiến | Gold (tỷ lệ [N]) | Ghi chú |")
    w("|---|---|---|---|---|---|---|")
    order = sorted(used, key=lambda r: (-rel_use[r]["must"], -rel_use[r]["should"], -rel_use[r]["could"], r))
    for r in order:
        sh, n = n_share(r)
        w(f"| `{r}` | {rel_use[r]['must']} | {rel_use[r]['should']} | {rel_use[r]['could']} | "
          f"{', '.join(plan[r]['layers'])} | {f'{n} ({100 * sh:.0f}%)' if n else '—'} | {_cell(plan[r].get('note', ''))} |")
    unused = sorted(set(onto.rels) - used)
    w(f"\nKhông có câu hỏi nào cần (để sau): {', '.join(f'`{r}`' for r in unused) or 'không có'}.\n")

    er = [q["id"] for q in queries if any("Entity resolution" in d for d in q.get("depends_on") or [])]
    w("## 7. Điều kiện tiên quyết\n")
    w(f"- **Danh mục đơn vị hành chính** (cũ và mới, kèm sáp nhập 2025): cần cho mọi câu lọc theo tỉnh "
      f"({sum(1 for q in queries if 'Location:Province' in ' '.join(q['path']))} câu).")
    w(f"- **Entity resolution mức 2** (gộp biến thể tên cùng một thực thể, vd nhiều node 'Bão Yagi ...'): "
      f"các câu {', '.join(er)} chỉ đúng khi tham số khớp đúng một node chuẩn.")
    w("- **Bóc năm** từ tên vào `Event.year` (câu lọc theo năm).")
    if notes:
        w(f"\n<details><summary>{len(notes)} tham số là node sinh ở bước 4 (chưa kiểm tra được)</summary>\n")
        for n in notes:
            w(f"- {n}")
        w("\n</details>")

    out = ctx.base_dir / ctx.cfg.get("docs_dir", "docs") / "query_scope.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {
        "queries": len(queries),
        "by_priority": dict(by_prio),
        "multi_hop": multi,
        "relationships_used": len(used),
        "relationships_unused": unused,
        "derived_params": len(notes),
        "output": str(out),
    }
