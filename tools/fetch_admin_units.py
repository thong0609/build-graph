"""Tải danh mục đơn vị hành chính Việt Nam (lớp L3) -> config/admin_units/*.csv

  python tools/fetch_admin_units.py

Nguồn: https://provinces.open-api.vn (dữ liệu Tổng cục Thống kê)
  - v1 (?depth=3): địa giới TRƯỚC 1/7/2025 — 63 tỉnh, huyện, xã
  - v2 (?depth=2): địa giới TỪ 1/7/2025 — 34 tỉnh, xã (bỏ cấp huyện)
Bảng sáp nhập tỉnh (Nghị quyết 202/2025/QH15) để tay trong config/admin_units/province_merger_2025.yaml.
Chạy lại khi cần cập nhật; file CSV được commit để pipeline chạy offline và tất định.
"""
import csv
import json
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "config/admin_units"
API = "https://provinces.open-api.vn/api"
LEVEL = {"tỉnh": "Province", "thành phố trung ương": "Province",
         "huyện": "District", "quận": "District", "thị xã": "District", "thành phố": "District",
         "xã": "Commune", "phường": "Commune", "thị trấn": "Commune", "đặc khu": "Commune"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kg-pipeline/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ["code", "name", "division_type", "level", "parent_code"]
    rows = []
    for p in get(f"{API}/v1/?depth=3"):
        rows.append([f"P{p['code']}", p["name"], p["division_type"], "Province", ""])
        for d in p["districts"]:
            lv = LEVEL[d["division_type"]] if d["division_type"] != "thành phố" else "District"
            rows.append([f"D{d['code']}", d["name"], d["division_type"], lv, f"P{p['code']}"])
            for w in d["wards"]:
                rows.append([f"W{w['code']}", w["name"], w["division_type"], "Commune", f"D{d['code']}"])
    with open(OUT / "units_pre2025.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([cols] + rows)
    print(f"units_pre2025.csv: {len(rows)} đơn vị")

    rows = []
    for p in get(f"{API}/v2/?depth=2"):
        rows.append([f"P{p['code']}", p["name"], p["division_type"], "Province", ""])
        for w in p["wards"]:
            rows.append([f"W{w['code']}", w["name"], w["division_type"], "Commune", f"P{p['code']}"])
    with open(OUT / "units_2025.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([cols] + rows)
    print(f"units_2025.csv: {len(rows)} đơn vị")


if __name__ == "__main__":
    main()
