"""Tạo mẫu entity để gán nhãn tay quan hệ (gold set) — dùng để
  (1) kiểm tra ontology có diễn đạt đủ quan hệ thực tế không (bước 2),
  (2) làm chuẩn đánh giá precision/recall của relationship tự động (bước 5, 7).

  python tools/sample_gold.py                        # 200 entity, chia đều theo node_type:subtype
  python tools/sample_gold.py --n 300 --seed 1

Lấy mẫu tất định (cùng seed + cùng dữ liệu -> cùng mẫu). Không ghi đè file đã có (tránh mất nhãn đã gán).
Cột `expected_relations`: ghi mỗi quan hệ dạng  relationship -> tên đích ; ngăn cách bằng " | "
  vd: located_in -> Huyện Trạm Tấu | part_of -> Viện kiểm sát nhân dân tỉnh Yên Bái
"""
import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", default=BASE / "data/03_nodes/nodes.jsonl")
    ap.add_argument("--reify", default=BASE / "data/03_nodes/reify_pending.jsonl")
    ap.add_argument("--out", default=BASE / "docs/gold/gold_sample.csv")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--exclude", action="append", default=[],
                    help="file gold đã có; loại các id trong đó (để tạo bộ holdout độc lập)")
    args = ap.parse_args()
    excluded_ids = set()
    for p in args.exclude:
        excluded_ids |= {r["id"] for r in csv.DictReader(open(p, encoding="utf-8-sig"))}

    out = Path(args.out)
    if out.exists():
        sys.exit(f"{out} đã tồn tại — đổi --out hoặc xóa file cũ nếu chắc chắn (tránh mất nhãn đã gán).")

    strata = defaultdict(list)
    for path in (args.nodes, args.reify):
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r["id"] in excluded_ids:
                    continue
                kg = r["_kg"]
                key = f"reify:{kg['reify']}" if kg.get("reify") else f"{kg['node_type']}:{kg['subtype']}"
                strata[key].append(r)

    rng = random.Random(args.seed)
    keys = sorted(strata)
    per = max(1, args.n // len(keys))
    sample = []
    for k in keys:
        pool = sorted(strata[k], key=lambda r: r["id"])
        sample += [(k, r) for r in rng.sample(pool, min(per, len(pool)))]
    # bù cho đủ n từ các nhóm lớn
    rest = sorted(((k, r) for k in keys for r in strata[k]), key=lambda x: x[1]["id"])
    chosen = {r["id"] for _, r in sample}
    rng.shuffle(rest)
    for k, r in rest:
        if len(sample) >= args.n:
            break
        if r["id"] not in chosen:
            sample.append((k, r))
            chosen.add(r["id"])

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "stratum", "taxonomy", "expected_node_type", "expected_is_series",
                    "expected_relations", "expected_attributes", "ontology_gap", "notes", "labeled_by"])
        for k, r in sorted(sample, key=lambda x: (x[0], x[1]["id"])):
            w.writerow([r["id"], r["_kg"]["name"], k, " › ".join(r["_kg"]["levels"]), "", "", "", "", "", "", ""])
    print(f"Đã tạo {out} với {len(sample)} entity từ {len(keys)} nhóm.")
    print("Gán nhãn: điền expected_relations; nếu quan hệ cần có mà ontology chưa có -> ghi vào ontology_gap.")


if __name__ == "__main__":
    main()
