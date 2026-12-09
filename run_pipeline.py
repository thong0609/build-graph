"""Chạy pipeline Knowledge Graph.

  python run_pipeline.py                               # chạy tất cả stage trong config/pipeline.yaml
  python run_pipeline.py --stages clean,stats          # chỉ chạy một số stage
  python run_pipeline.py --input new_data.jsonl        # thêm file input cho lần chạy này

Mỗi lần chạy ghi thống kê vào runs/<timestamp>/summary.json để so sánh giữa các lần.
"""
import argparse
import importlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kg.common import load_yaml, write_json  # noqa: E402


class Context:
    def __init__(self, cfg, base_dir):
        self.cfg = cfg
        self.base_dir = Path(base_dir)
        self.work = self.base_dir / cfg.get("work_dir", "data")
        self.target_domain = cfg["target_domain"]
        self.run_id = None
        self.summary = {"stages": {}}

    def config_path(self, name):
        return self.base_dir / self.cfg["configs"][name]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="KG pipeline")
    ap.add_argument("--config", default="config/pipeline.yaml")
    ap.add_argument("--stages", help="danh sách stage, cách nhau bởi dấu phẩy")
    ap.add_argument("--input", action="append", default=[], help="thêm file input (có thể lặp lại)")
    args = ap.parse_args()

    base = Path(args.config).resolve().parent.parent
    cfg = load_yaml(args.config)
    cfg["inputs"] = list(cfg.get("inputs", [])) + args.input
    ctx = Context(cfg, base)
    stages = args.stages.split(",") if args.stages else cfg["stages"]

    ctx.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = base / cfg.get("runs_dir", "runs") / ctx.run_id
    summary = {"config": args.config, "inputs": cfg["inputs"], "target_domain": ctx.target_domain, "stages": {}}
    ctx.summary = summary   # stage sau (evaluate) đọc được kết quả các stage trước trong cùng lần chạy

    for name in stages:
        mod = importlib.import_module(f"kg.stages.{name}")
        print(f"▶ {name} ...", flush=True)
        t = time.time()
        result = mod.run(ctx)
        result["seconds"] = round(time.time() - t, 1)
        summary["stages"][name] = result
        print(json.dumps(result, ensure_ascii=False, indent=2))

    write_json(run_dir / "summary.json", summary)
    print(f"✔ xong. Thống kê lần chạy: {run_dir / 'summary.json'}")


if __name__ == "__main__":
    main()
