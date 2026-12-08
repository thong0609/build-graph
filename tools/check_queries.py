"""Kiểm tra cú pháp & ngữ nghĩa Cypher của config/queries.yaml trên Neo4j thật (EXPLAIN, không đọc/ghi dữ liệu).

  docker run -d --name kg-neo4j -p 7687:7687 -e NEO4J_AUTH=neo4j/testpassword neo4j:5-community
  python tools/check_queries.py                       # mặc định bolt://localhost:7687, neo4j/testpassword
  python tools/check_queries.py --uri bolt://host:7687 --user neo4j --password ...   (hoặc biến môi trường NEO4J_*)
  python tools/check_queries.py --run                 # chạy thật (khi graph đã ingest) và so với expect
  python tools/check_queries.py --fixture tests/fixtures/query_fixture.cypher --run   # test logic trên graph mẫu

Khi --run: tham số và đáp án kỳ vọng được quy về TÊN CHÍNH của node (tra theo name hoặc aliases), vì bước gộp
thực thể có thể chọn tên khác làm tên chính (tên cũ thành alias) — giống ứng dụng thật tra ô tìm kiếm ra node.

Lỗi cú pháp -> exit 1. Cảnh báo hiệu năng (vd tích Đề-các) được in ra. Cảnh báo "label/quan hệ chưa tồn tại"
bị bỏ qua khi graph còn trống.
"""
import argparse
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from kg.common import load_yaml  # noqa: E402
from kg.querying import explain, run_query  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default=BASE / "config/queries.yaml")
    ap.add_argument("--uri", default=os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    ap.add_argument("--user", default=os.environ.get("NEO4J_USER", "neo4j"))
    ap.add_argument("--password", default=os.environ.get("NEO4J_PASSWORD", "testpassword"))
    ap.add_argument("--run", action="store_true", help="chạy thật và kiểm tra expect")
    ap.add_argument("--fixture", help="file .cypher nạp trước khi chạy (XÓA toàn bộ graph hiện có!) — test logic câu hỏi")
    ap.add_argument("--only", help="chỉ kiểm tra các id, vd Q01,Q05")
    args = ap.parse_args()

    import logging
    from neo4j import GraphDatabase
    logging.getLogger("neo4j").setLevel(logging.ERROR)   # tự xử lý cảnh báo bên dưới
    qs = load_yaml(args.queries)["queries"]
    if args.only:
        keep = set(args.only.split(","))
        qs = [q for q in qs if q["id"] in keep]
    bad, warn, passed, failed, empty = 0, 0, 0, 0, 0
    with GraphDatabase.driver(args.uri, auth=(args.user, args.password)) as drv:
        drv.verify_connectivity()
        with drv.session() as s:
            if args.fixture:
                text = "\n".join(l for l in Path(args.fixture).read_text(encoding="utf-8").splitlines()
                                 if not l.strip().startswith("//"))
                for stmt in (x.strip() for x in text.split(";")):
                    if stmt:
                        s.run(stmt).consume()
                print(f"Đã nạp fixture {args.fixture}")
            for q in qs:
                err, notes = explain(s, q)
                if err:
                    bad += 1
                    print(f"✘ {q['id']}: {err}")
                    continue
                for g in notes:
                    warn += 1
                    print(f"⚠ {q['id']}: {g}")
                if not args.run:
                    continue
                r = run_query(s, q)
                if r["renamed"]:
                    print(f"  {q['id']} tham số theo tên chính: {'; '.join(f'{a!r} → {b!r}' for a, b in r['renamed'])}")
                if r["status"] in ("rows", "empty"):
                    empty += r["status"] == "empty"
                    print(f"{'·' if r['status'] == 'empty' else '○'} {q['id']}: {r['n_rows']} dòng (không có expect)")
                elif r["status"] == "fail":
                    failed += 1
                    print(f"✘ {q['id']}: {r['n_rows']} dòng, thiếu {r['missing']}")
                else:
                    passed += 1
                    print(f"✔ {q['id']}: {r['n_rows']} dòng")
    print(f"\n{len(qs)} câu: {bad} lỗi cú pháp, {warn} cảnh báo"
          + (f"; đúng expect {passed}/{passed + failed}; {empty} câu không có expect trả về 0 dòng" if args.run else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
