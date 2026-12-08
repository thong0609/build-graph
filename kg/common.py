"""Tiện ích dùng chung: đọc/ghi file, taxonomy, chuẩn hóa tên, hash."""
import glob
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import yaml


# ---------------------------------------------------------------- IO
def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def iter_records(path):
    """Đọc .json (list) hoặc .jsonl."""
    path = Path(path)
    if path.suffix == ".jsonl":
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    else:
        with open(path, encoding="utf-8") as f:
            yield from json.load(f)


def expand_inputs(patterns, base="."):
    files = []
    for p in patterns:
        matched = sorted(glob.glob(str(Path(base) / p)))
        if not matched:
            raise FileNotFoundError(f"Không tìm thấy file đầu vào: {p}")
        files.extend(matched)
    return files


def write_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- taxonomy
def path_levels(path, strip_prefix="—"):
    """'G › A › B › C' -> ['A', 'B', 'C'] (bỏ branch ở đầu, bỏ tiền tố '—')."""
    parts = [p.strip() for p in (path or "").split("›")]
    return [p.lstrip(strip_prefix).strip() for p in parts[1:] if p.strip()]


# ---------------------------------------------------------------- tên
_WS = re.compile(r"\s+")


def nfc(s):
    return _WS.sub(" ", unicodedata.normalize("NFC", s or "")).strip()


def name_key(name, replacements=()):
    """Khóa so khớp: NFC, chữ thường, gộp khoảng trắng, áp dụng thay thế trong config."""
    k = nfc(name).lower()
    for pat, rep in replacements:
        k = re.sub(pat, rep, k)
    return _WS.sub(" ", k).strip()


# ---------------------------------------------------------------- hash
def record_hash(rec):
    """Hash nội dung gốc của bản ghi (bỏ phần _kg do pipeline sinh ra)."""
    raw = {k: v for k, v in rec.items() if k != "_kg"}
    return hashlib.sha1(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
