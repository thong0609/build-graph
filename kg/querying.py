"""Chạy câu hỏi của Query Scope (config/queries.yaml) trên Neo4j — dùng chung cho tools/check_queries.py và stage evaluate.

Tham số và đáp án kỳ vọng được quy về TÊN CHÍNH của node (tra theo name hoặc aliases), vì bước gộp thực thể có thể
chọn tên khác làm tên chính (tên cũ thành alias) — giống ứng dụng thật tra ô tìm kiếm ra node.
"""
import re

from kg.text import fold

# label / quan hệ / thuộc tính chưa tồn tại (graph trống) — bỏ qua
IGNORE = {"01N50", "01N51", "01N52"}


FULLTEXT_INDEX = "entity_names"


def _labels(type_spec):
    """'Location:Province' -> ':Location:Province' (chỉ nhận định danh hợp lệ)."""
    parts = [p for p in (type_spec or "").split(":") if p.isidentifier()]
    return "".join(f":{p}" for p in parts)


def _unique(names):
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else None


def canonical(s, value, type_spec=None, fuzzy=True):
    """Tên chính của node ứng với chuỗi người dùng nhập, None nếu không tìm thấy / không xác định được duy nhất.

    Thử lần lượt (dừng ở bước đầu tiên ra đúng 1 node):
      1. name hoặc alias khớp chính xác;
      2. khớp khóa không dấu name_key / alias_keys ("Tỉnh hai duong" -> "Tỉnh Hải Dương");
      3. full-text (analyzer bỏ dấu) trong đúng loại node, nhận kết quả đầu nếu điểm vượt rõ kết quả thứ hai
         ("hai duong" -> "Tỉnh Hải Dương").
    fuzzy=False: chỉ bước 1 (dùng khi so đáp án kỳ vọng, để không chấm "đúng" nhờ khớp gần đúng).
    """
    if not isinstance(value, str) or not value.strip():
        return None
    lab = _labels(type_spec)
    names = [r["n"] for r in s.run(f"MATCH (x{lab}) WHERE x.name = $v OR $v IN coalesce(x.aliases, []) "
                                   "RETURN DISTINCT x.name AS n LIMIT 3", v=value)]
    if value in names:
        return value
    if names or not fuzzy:
        return _unique(names)

    key = fold(value)
    names = [r["n"] for r in s.run(f"MATCH (x{lab}) WHERE x.name_key = $k OR $k IN coalesce(x.alias_keys, []) "
                                   "RETURN DISTINCT x.name AS n LIMIT 3", k=key)]
    if names:
        return _unique(names)

    terms = " ".join(re.findall(r"\w+", key))
    if not terms:
        return None
    label_pred = " AND ".join(f"node:{p}" for p in lab.split(":") if p) or "true"
    try:
        hits = [(r["n"], r["score"]) for r in s.run(
            f"CALL db.index.fulltext.queryNodes('{FULLTEXT_INDEX}', $q) YIELD node, score "
            f"WHERE {label_pred} RETURN node.name AS n, score LIMIT 2",
            q=" AND ".join(terms.split()))]
    except Exception:  # noqa: BLE001  (chưa có index full-text)
        return None
    if len(hits) == 1 or (len(hits) == 2 and hits[0][1] >= 1.3 * hits[1][1]):
        return hits[0][0]
    return None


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
    miss = [e for e in exp if e not in found and canonical(s, e, fuzzy=False) not in found]
    if exp:
        status = "fail" if miss else "pass"
    else:
        status = "rows" if rows else "empty"
    return {"id": q["id"], "status": status, "rows": rows, "n_rows": len(rows), "missing": miss,
            "renamed": renamed, "params": params, "hops": hops(q)}
