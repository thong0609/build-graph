"""Bộ so khớp quy tắc dùng chung cho các file config dạng `rules: [{when, unless, ...}]`.

Điều kiện hỗ trợ (các điều kiện trong cùng một khối là AND, giá trị dạng list = một trong các giá trị):
  tier         attrs.tier
  l1 / l2 / l3 tên nhóm taxonomy cấp 1/2/3 (đã chuẩn hóa)
  path_regex      regex trên attrs.path
  name_regex      regex trên canonical_name (phải khớp)
  name_not_regex  regex trên canonical_name (phải KHÔNG khớp)
  node_type / subtype  giá trị đã gán ở _kg (dùng cho refinements sau khi ánh xạ)
"""
import re

SUPPORTED = {"tier", "l1", "l2", "l3", "path_regex", "name_regex", "name_not_regex", "node_type", "subtype"}


def _as_list(v):
    return v if isinstance(v, list) else [v]


def match(cond, rec, levels):
    a = rec.get("attrs") or {}
    for key, val in (cond or {}).items():
        if key == "tier":
            ok = a.get("tier") in _as_list(val)
        elif key in ("l1", "l2", "l3"):
            i = int(key[1]) - 1
            ok = len(levels) > i and levels[i] in _as_list(val)
        elif key == "path_regex":
            ok = re.search(val, a.get("path") or "") is not None
        elif key == "name_regex":
            ok = re.search(val, rec.get("canonical_name") or "") is not None
        elif key == "name_not_regex":
            ok = re.search(val, rec.get("canonical_name") or "") is None
        elif key in ("node_type", "subtype"):
            ok = (rec.get("_kg") or {}).get(key) in _as_list(val)
        else:
            raise ValueError(f"Điều kiện không hỗ trợ: {key} (hỗ trợ: {sorted(SUPPORTED)})")
        if not ok:
            return False
    return True


def first_match(rules, rec, levels):
    """Trả về rule đầu tiên khớp (when đúng và unless sai), hoặc None."""
    for rule in rules:
        if match(rule.get("when"), rec, levels) and not (rule.get("unless") and match(rule["unless"], rec, levels)):
            return rule
    return None
