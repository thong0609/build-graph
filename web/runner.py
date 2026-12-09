"""Chạy pipeline (run_pipeline.py) từ web dưới dạng tiến trình con, theo dõi log và trạng thái từng stage.

Mỗi lúc chỉ chạy 1 pipeline. Web đọc stdout của run_pipeline.py:
  "▶ <stage> ..."   -> stage bắt đầu;   khối JSON ngay sau -> kết quả stage
  "✔ xong. ... runs/<run_id>/summary.json" -> hoàn tất
Mã thoát khác 0 -> stage đang chạy bị đánh dấu lỗi (thông báo lỗi nằm trong log).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from kg.common import iter_records

STAGE_RE = re.compile(r"^▶ (\w+) \.\.\.")
DONE_RE = re.compile(r"^✔ xong\..*?([0-9]{8}_[0-9]{6})")
MAX_LINES = 20000


class PipelineRunner:
    def __init__(self, settings, app_dir):
        self.settings = settings
        self.app_dir = Path(app_dir)
        self.lock = threading.Lock()
        self.proc = None
        self._reset(idle=True)

    def _reset(self, idle=False, stages=(), inputs=(), user=None):
        self.state = "idle" if idle else "running"
        self.stages = [{"name": s, "status": "pending", "seconds": None, "result": None} for s in stages]
        self.inputs = list(inputs)
        self.lines = []
        self.started = None if idle else time.time()
        self.finished = None
        self.returncode = None
        self.run_id = None
        self.user = user
        self._buf = []
        self._cur = None

    # ------------------------------------------------------------ điều khiển
    def command(self, stages, inputs):
        cmd = [sys.executable, "-u", str(self.app_dir / "run_pipeline.py"),
               "--config", str(self.settings.pipeline_config_path), "--stages", ",".join(stages)]
        for p in inputs:
            cmd += ["--input", p]
        return cmd

    def start(self, stages, inputs=(), user=None):
        with self.lock:
            if self.state == "running":
                raise RuntimeError("Pipeline đang chạy, chờ lần chạy hiện tại xong.")
            known = set(self.settings.pipeline["stages"])
            bad = [s for s in stages if s not in known]
            if bad or not stages:
                raise ValueError(f"Stage không hợp lệ: {bad or 'trống'}")
            self._reset(stages=stages, inputs=inputs, user=user)
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            cmd = self.command(stages, inputs)
            self._log(f"$ python run_pipeline.py --stages {','.join(stages)}"
                      + "".join(f" --input {p}" for p in inputs))
            self.proc = subprocess.Popen(cmd, cwd=self.app_dir, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                         bufsize=1)
            threading.Thread(target=self._pump, daemon=True).start()

    def stop(self):
        with self.lock:
            if self.state == "running" and self.proc:
                self.proc.terminate()
                self._log("■ Đã yêu cầu dừng pipeline.")

    # ------------------------------------------------------------ đọc log
    def _log(self, line):
        self.lines.append(line)
        if len(self.lines) > MAX_LINES:
            del self.lines[: len(self.lines) - MAX_LINES]

    def _stage(self, name):
        return next((s for s in self.stages if s["name"] == name), None)

    def _close_current(self):
        st = self._cur and self._stage(self._cur)
        if st and st["status"] == "running":
            try:
                res = json.loads("\n".join(self._buf))
                st["result"], st["seconds"], st["status"] = res, res.get("seconds"), "done"
            except ValueError:
                st["status"] = "done"
                st["seconds"] = round(time.time() - st["_t"], 1)
        self._buf = []

    def feed(self, line):
        """Xử lý 1 dòng stdout (tách riêng để test được)."""
        line = line.rstrip("\n")
        with self.lock:
            self._log(line)
            m = STAGE_RE.match(line)
            if m:
                self._close_current()
                self._cur = m.group(1)
                st = self._stage(self._cur)
                if st:
                    st["status"], st["_t"] = "running", time.time()
                return
            m = DONE_RE.match(line)
            if m:
                self._close_current()
                self._cur = None
                self.run_id = m.group(1)
                return
            if self._cur:
                self._buf.append(line)

    def finish(self, code):
        with self.lock:
            self.returncode = code
            self.finished = time.time()
            if code == 0:
                self._close_current()
                self.state = "done"
            else:
                for st in self.stages:
                    if st["status"] == "running":
                        st["status"] = "failed"
                        st["seconds"] = round(time.time() - st["_t"], 1)
                self.state = "failed"
            for st in self.stages:
                if st["status"] == "pending" and code != 0:
                    st["status"] = "skipped"

    def _pump(self):
        for line in self.proc.stdout:
            self.feed(line)
        self.finish(self.proc.wait())

    # ------------------------------------------------------------ trạng thái cho web
    def status(self, since=0):
        with self.lock:
            now = self.finished or time.time()
            total = len(self.lines)
            since = max(0, min(since, total))
            return {"state": self.state, "inputs": self.inputs, "user": self.user, "run_id": self.run_id,
                    "returncode": self.returncode, "started": self.started, "finished": self.finished,
                    "elapsed": round(now - self.started, 1) if self.started else None,
                    "stages": [{k: v for k, v in s.items() if not k.startswith("_")} for s in self.stages],
                    "lines": self.lines[since:], "next": total}


# ------------------------------------------------------------------ kiểm tra file tải lên
REQUIRED = ("id", "canonical_name")


def inspect_upload(path, known_ids=None, preview=5):
    """Đọc file .json/.jsonl vừa tải lên: số bản ghi, lỗi định dạng, bản ghi mới / cập nhật so với lần chạy trước."""
    errors, recs, ids = [], [], set()
    try:
        for i, r in enumerate(iter_records(path), 1):
            if not isinstance(r, dict):
                errors.append(f"bản ghi {i}: không phải object")
                continue
            miss = [k for k in REQUIRED if not r.get(k)]
            if not (r.get("attrs") or {}).get("path"):
                miss.append("attrs.path")
            if miss:
                errors.append(f"bản ghi {i} ({r.get('id', '?')}): thiếu {', '.join(miss)}")
            if r.get("id") in ids:
                errors.append(f"bản ghi {i}: id trùng trong file ({r['id']})")
            ids.add(r.get("id"))
            recs.append(r)
    except (ValueError, UnicodeDecodeError) as e:
        errors.append(f"không đọc được file: {type(e).__name__}: {e}")
    known_ids = known_ids or set()
    upd = [i for i in ids if i in known_ids]
    return {"records": len(recs), "new": len(ids) - len(upd), "update": len(upd), "errors": errors[:20],
            "n_errors": len(errors),
            "preview": [{"id": r.get("id"), "canonical_name": r.get("canonical_name"),
                         "path": (r.get("attrs") or {}).get("path"), "update": r.get("id") in known_ids}
                        for r in recs[:preview]]}
