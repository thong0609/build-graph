"""Chạy câu hỏi của Query Scope (config/queries.yaml) trên Neo4j — dùng chung cho tools/check_queries.py và stage evaluate.

Tham số và đáp án kỳ vọng được quy về TÊN CHÍNH của node (tra theo name hoặc aliases), vì bước gộp thực thể có thể
chọn tên khác làm tên chính (tên cũ thành alias) — giống ứng dụng thật tra ô tìm kiếm ra node.
"""
import re

# label / quan hệ / thuộc tính chưa tồn tại (graph trống) — bỏ qua
IGNORE = {"01N50", "01N51", "01N52"}


def canonical(s, value, type_spec=None):
    """Tên chính của node có name hoặc alias = value (duy nhất), None nếu không có / không duy nhất."""
    if not isinstance(value, str):
        return None
    label = (type_spec or "").split(":")[0]
    lab = f":{label}" if label.isidentifier() else ""
    names = [r["n"] for r in s.run(f"MATCH (x{lab}) WHERE x.name = $v OR $v IN coalesce(x.aliases, []) "
                                   "RETURN DISTINCT x.name AS n LIMIT 3", v=value)]
    if value in names:
        return value
    return names[0] if len(names) == 1 else None


def hops(q):
    """Số bước của câu hỏi theo `path` ('3+' nếu có bước độ dài biến thiên như located_in*)."""
    path = q.get("path") or []
    var = any(re.search(r"\w\*", p) for p in path)
    n = len(path)
    return f"{n}+" if var else str(n)


def explain(s, q):
    """EXPLAIN (không đọc dữ liệu). Trả về (lỗi hoặc None, [cảnh báo])."""
    params = {k: v.get("value") for k, v in (q.get("params") or {}).items()}
    try:
        summ = s.run("EXPLAIN " + q["cypher"], params).consume()
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {str(e).splitlines()[0]}", []
    notes = [f"{g.gql_status} {g.status_description}" for g in summ.gql_status_objects
             if g.is_notification and g.gql_status.startswith("01") and g.gql_status not in IGNORE]
    return None, notes


def run_query(s, q):
    """Chạy thật 1 câu hỏi. status: pass | fail | rows (không có expect, có kết quả) | empty (không expect, 0 dòng)."""
    params = {k: v.get("value") for k, v in (q.get("params") or {}).items()}
    renamed = []
    for k, spec in (q.get("params") or {}).items():
        c = canonical(s, spec.get("value"), spec.get("type"))
        if c and c != params[k]:
            renamed.append((params[k], c))
            params[k] = c
    rows = s.run(q["cypher"], params).data()
    found = {str(v) for r in rows for v in r.values()} | \
            {str(x) for r in rows for v in r.values() if isinstance(v, list) for x in v}
    exp = (q.get("expect") or []) + (q.get("expect_derived") or [])
    miss = [e for e in exp if e not in found and canonical(s, e) not in found]
    if exp:
        status = "fail" if miss else "pass"
    else:
        status = "rows" if rows else "empty"
    return {"id": q["id"], "status": status, "rows": rows, "n_rows": len(rows), "missing": miss,
            "renamed": renamed, "params": params, "hops": hops(q)}
