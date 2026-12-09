"""Đọc cấu hình web + pipeline. Thư mục dự án = KG_BASE_DIR (Docker: /app/workspace) hoặc thư mục cha của web/."""
import os
import secrets
from functools import lru_cache
from pathlib import Path

from kg.common import load_yaml

APP_DIR = Path(__file__).resolve().parent.parent          # nơi có run_pipeline.py, kg/
BASE_DIR = Path(os.environ.get("KG_BASE_DIR", APP_DIR)).resolve()   # nơi có config/, data/, runs/


class Settings:
    def __init__(self, base_dir=BASE_DIR, web_config=None):
        self.base = Path(base_dir)
        self.web = load_yaml(web_config or self.base / "config" / "web.yaml")
        self.pipeline_config_path = self.base / self.web.get("pipeline_config", "config/pipeline.yaml")
        self.pipeline = load_yaml(self.pipeline_config_path)
        self.work = self.base / self.pipeline.get("work_dir", "data")
        self.runs = self.base / self.pipeline.get("runs_dir", "runs")
        self.uploads = self.base / self.web.get("upload_dir", "data/uploads")
        self.secret = os.environ.get("WEB_SECRET") or self.web.get("secret_key") or secrets.token_hex(32)

    def config_path(self, name):
        return self.base / self.pipeline["configs"][name]

    def users(self):
        out = {}
        for name, u in (self.web.get("users") or {}).items():
            pw = os.environ.get(f"WEB_PASSWORD_{name.upper()}", str(u.get("password", "")))
            out[name] = {"password": pw, "role": u.get("role", "user"), "display": u.get("display", name)}
        return out


@lru_cache(maxsize=1)
def get_settings():
    return Settings()
