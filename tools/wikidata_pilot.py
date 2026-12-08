"""Thử nghiệm nhỏ: lấy quan hệ từ Wikidata (lớp L3) cho một mẫu entity, đo tỷ lệ khớp và độ chính xác.

  python tools/wikidata_pilot.py              # chạy (gọi Wikidata lần đầu, sau đó dùng cache)
  python tools/wikidata_pilot.py --offline    # chỉ dùng cache, không gọi mạng

Input : data/06_validated (graph), config/ontology.yaml, config/relation_rules.yaml
Output: data/wikidata/cache.json                    phản hồi Wikidata (chạy lại không gọi mạng)
        docs/review/wikidata_pilot_matches.csv      entity ↔ QID đã khớp (cột correct để chấm tay)
        docs/review/wikidata_pilot_edges.csv        quan hệ đề xuất từ Wikidata (cột correct để chấm tay)
        docs/wikidata_pilot.md                      báo cáo

Khớp chặt (ưu tiên chính xác hơn độ phủ):
  - tìm theo tên (bỏ phần trong ngoặc) bằng wbsearchentities tiếng Việt;
  - nhận khi nhãn hoặc alias tiếng Việt của ứng viên TRÙNG tên sau chuẩn hóa, và chỉ MỘT ứng viên trùng;
  - loại ứng viên là người, trang định hướng, danh sách, thể loại; loại khi năm trong tên lệch năm trên Wikidata.
Quan hệ chỉ nhận khi đích ánh xạ được về đúng MỘT node trong graph và cặp Source→Target hợp lệ theo ontology.
Không gửi dữ liệu nào ngoài tên entity (dữ liệu công khai) tới Wikidata.
"""
import argparse
import csv
import json
import random
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from kg.common import load_yaml  # noqa: E402
from kg.gazetteer import Gazetteer  # noqa: E402
from kg.ontology import Ontology  # noqa: E402
from kg.text import hist_years, norm, strip_paren  # noqa: E402

API = "https://www.wikidata.org/w/api.php"
UA = "kg-pilot/0.1 (knowledge-graph research prototype)"
SEED = 7

# nhóm mẫu: (tên nhóm, node_type, subtype hoặc None, regex tên hoặc None, số lượng)
STRATA = [
    ("Chiến tranh", "Event", "War", None, 42),
    ("Xung đột quân sự", "Event", "MilitaryConflict", None, 3),
    ("Khởi nghĩa", "Event", "Uprising", None, 30),
    ("Chiến dịch quân sự", "Event", "MilitaryCampaign", None, 40),
    ("Trận đánh", "Event", "Battle", None, 40),
    ("Thảm họa / sự cố", "Event", "Disaster", None, 30),
    ("Dịch bệnh", "Event", "Epidemic", None, 15),
    ("Biểu tình", "Event", "Protest", None, 15),
    ("Sự kiện thể thao lớn", "Event", "SportsEvent", r"(SEA Games|ASIAD|Asian|Olympic|World Cup|AFF|Cúp|Giải vô địch)", 20),
    ("Cơ quan trung ương", "Organization", "GovernmentAgency",
     r"^(Bộ |Tổng cục |Cục |Ủy ban [^ ]+ (Quốc gia|Trung ương)|Ban [^ ]+ Trung ương|Văn phòng (Chính phủ|Quốc hội|Chủ tịch nước)|Tòa án nhân dân tối cao|Viện kiểm sát nhân dân tối cao|Kiểm toán Nhà nước|Ngân hàng Nhà nước)", 40),
    ("Báo / đài", "Organization", "MediaOrganization", None, 15),
    ("Ngẫu nhiên (đối chứng)", None, None, None, 30),
]

# P31 của ứng viên cần loại
BAD_P31 = {"Q5", "Q4167410", "Q4167836", "Q13406463", "Q11266439", "Q15184295", "Q17633526"}

# thuộc tính Wikidata -> (quan hệ ontology, chiều) ; chiều "out": entity -rel-> đích, "in": đích -rel-> entity
PROPS = {
    "Event": {"P361": ("sub_event_of", "out"), "P664": ("organized_by", "out"), "P276": ("held_in", "out"),
              "P131": ("held_in", "out"), "P828": ("caused_by", "out"), "P1542": ("caused_by", "in")},
    "Organization": {"P749": ("part_of", "out"), "P361": ("part_of", "out"), "P159": ("located_in", "out"),
                     "P131": ("located_in", "out"), "P1366": ("succeeded_by", "out"), "P1365": ("succeeded_by", "in")},
}
VN_QID = "Q881"   # Việt Nam
DATE_PROPS = ("P580", "P582", "P585", "P571", "P576")


class WD:
    def __init__(self, cache_path, offline):
        self.path = cache_path
        self.offline = offline
        self.c = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {"search": {}, "entity": {}}
        self.calls = 0

    def _get(self, params):
        if self.offline:
            raise SystemExit("--offline nhưng cache thiếu dữ liệu; chạy lại không có --offline")
        url = API + "?" + urllib.parse.urlencode({**params, "format": "json"})
        last = None
        for attempt in range(7):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=30) as r:
                    self.calls += 1
                    time.sleep(0.3)
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:   # 429 = bị giới hạn tốc độ: chờ theo Retry-After
                last = f"HTTP {e.code}"
                wait = int(e.headers.get("Retry-After") or 0) or 5 * (attempt + 1)
                time.sleep(min(wait, 90))
            except Exception as e:  # noqa: BLE001
                last = f"{type(e).__name__}: {e}"
                time.sleep(5 * (attempt + 1))
        self.save()                               # giữ phần đã tải, chạy lại sẽ tiếp tục
        raise SystemExit(f"Không gọi được Wikidata ({last}): {url[:120]}")

    def search(self, text):
        if text not in self.c["search"]:
            d = self._get({"action": "wbsearchentities", "search": text, "language": "vi", "uselang": "vi",
                           "type": "item", "limit": 7})
            self.c["search"][text] = [x["id"] for x in d.get("search", [])]
        return self.c["search"][text]

    def entities(self, qids):
        need = [q for q in dict.fromkeys(qids) if q not in self.c["entity"]]
        for i in range(0, len(need), 50):
            d = self._get({"action": "wbgetentities", "ids": "|".join(need[i:i + 50]),
                           "props": "labels|aliases|descriptions|claims", "languages": "vi|en"})
            for q, e in d.get("entities", {}).items():
                claims = {}
                for p, cl in (e.get("claims") or {}).items():
                    vals = []
                    for c in cl:
                        dv = (c.get("mainsnak") or {}).get("datavalue") or {}
                        v = dv.get("value")
                        if isinstance(v, dict) and "id" in v:
                            vals.append(v["id"])
                        elif isinstance(v, dict) and "time" in v:
                            vals.append(v["time"])
                    if vals:
                        claims[p] = vals
                self.c["entity"][q] = {
                    "label_vi": (e.get("labels") or {}).get("vi", {}).get("value"),
                    "label_en": (e.get("labels") or {}).get("en", {}).get("value"),
                    "aliases_vi": [a["value"] for a in (e.get("aliases") or {}).get("vi", [])],
                    "desc_vi": (e.get("descriptions") or {}).get("vi", {}).get("value"),
                    "claims": claims}
        return {q: self.c["entity"].get(q) for q in qids}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.c, ensure_ascii=False), encoding="utf-8")


def years_of(ent):
    ys = set()
    for p in DATE_PROPS:
        for t in ent["claims"].get(p, []):
            m = re.match(r"[+-](\d{4})", t)
            if m:
                ys.add(int(m.group(1)))
    return ys


def key(s):
    return " ".join(re.findall(r"\w+", norm(strip_paren(s or ""))))


def sample(nodes, gaz):
    rnd = random.Random(SEED)
    used, out = set(), []
    data = [n for n in nodes.values() if n["origin"] == "data"]
    for name, nt, sub, rx, k in STRATA:
        pool = [n for n in data if n["id"] not in used and (nt is None or n["node_type"] == nt)
                and (sub is None or n["subtype"] == sub) and (rx is None or re.search(rx, n["name"]))]
        if name == "Cơ quan trung ương":      # loại cơ quan cấp tỉnh/khu vực ("Cục Thuế tỉnh X")
            pool = [n for n in pool if not gaz.resolve(n["name"])[1]
                    and not re.search(r"\b(tỉnh|thành phố|khu vực|quận|huyện|miền)\b", n["name"], re.I)]
        pool.sort(key=lambda n: n["id"])
        pick = rnd.sample(pool, min(k, len(pool)))
        for n in pick:
            used.add(n["id"])
            out.append((name, n))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    gdir = BASE / "data/06_validated"
    nodes = {}
    for line in open(gdir / "nodes.jsonl", encoding="utf-8"):
        n = json.loads(line)
        nodes[n["id"]] = n
    existing = set()
    for line in open(gdir / "relationships.jsonl", encoding="utf-8"):
        r = json.loads(line)
        existing.add((r["source"], r["type"], r["target"]))
    onto = Ontology(BASE / "config/ontology.yaml")
    gaz = Gazetteer(load_yaml(BASE / "config/relation_rules.yaml")["admin"], BASE)
    by_key = defaultdict(set)
    for n in nodes.values():
        if n["node_type"] in ("Location", "Category"):
            continue
        for nm in [n["name"]] + list(n.get("aliases") or []):
            by_key[key(nm)].add(n["id"])

    wd = WD(BASE / "data/wikidata/cache.json", args.offline)
    picks = sample(nodes, gaz)
    print(f"Mẫu: {len(picks)} entity")

    # 1) tìm + lấy ứng viên
    cand_of = {}
    def variants(n):
        """Chuỗi truy vấn: tên, tên bỏ năm/khoảng năm, alias của node (tìm kiếm Wikidata khớp theo đầu nhãn)."""
        out = []
        for nm in [n["name"]] + list(n.get("aliases") or [])[:3]:
            b = strip_paren(nm).strip()
            out.append(b)
            nb = re.sub(r"\s*(năm\s+)?\d{4}(\s*[-–]\s*\d{4})?\b", "", b).strip(" -–,")
            if nb and nb != b and len(nb.split()) >= 2:
                out.append(nb)
        return list(dict.fromkeys(out))

    var_of = {}
    for i, (_, n) in enumerate(picks):
        var_of[n["id"]] = variants(n)
        cand_of[n["id"]] = list(dict.fromkeys(q for v in var_of[n["id"]] for q in wd.search(v)))
        if i % 25 == 24:
            wd.save()
    wd.entities([q for qs in cand_of.values() for q in qs])
    wd.save()

    # 2) khớp chặt
    def vn_related(e):
        txt = norm(" ".join(x for x in [e.get("label_vi"), e.get("desc_vi")] + e.get("aliases_vi", []) if x))
        return "việt nam" in txt or VN_QID in e["claims"].get("P17", [])

    def loose_key(x):
        """Nhãn bỏ phần định danh: sau dấu phẩy ("Tổng cục Hậu cần, Bộ Quốc phòng") và đuôi "Việt Nam"."""
        k = key(x.split(",")[0])
        return re.sub(r"\s+việt nam$", "", k)

    matches, status, mtype = {}, {}, {}
    for _, n in picks:
        ks = {key(v) for v in var_of[n["id"]]}
        lks = {re.sub(r"\s+việt nam$", "", k) for k in ks}
        ny = {int(y) for y in hist_years(n["name"]) if str(y).isdigit()}
        exact, loose = [], []
        for q in cand_of[n["id"]]:
            e = wd.c["entity"].get(q)
            if not e or set(e["claims"].get("P31", [])) & BAD_P31:
                continue
            names = [x for x in [e["label_vi"]] + e["aliases_vi"] if x]
            if any(key(x) in ks for x in names):
                exact.append(q)
            elif any(loose_key(x) in lks for x in names) and vn_related(e):
                loose.append(q)     # gần đúng: chỉ nhận khi ứng viên gắn với Việt Nam
        kind, cands = ("chặt", exact) if exact else ("gần đúng", loose)
        if len(cands) > 1:          # nhiều ứng viên: ưu tiên duy nhất một ứng viên gắn với Việt Nam
            vn = [q for q in cands if vn_related(wd.c["entity"][q])]
            cands = vn if len(vn) == 1 else cands
        if not cand_of[n["id"]]:
            status[n["id"]] = "không có kết quả tìm kiếm"
        elif not cands:
            status[n["id"]] = "không có ứng viên trùng tên"
        elif len(cands) > 1:
            status[n["id"]] = "nhiều ứng viên trùng tên (bỏ)"
        else:
            e = wd.c["entity"][cands[0]]
            wy = years_of(e)
            if ny and wy and not any(abs(a - b) <= 1 for a in ny for b in wy):
                status[n["id"]] = "năm lệch (bỏ)"
            else:
                status[n["id"]] = f"khớp ({kind})"
                matches[n["id"]] = cands[0]
                mtype[n["id"]] = kind

    # 3) quan hệ đề xuất
    tq = set()
    for nid, q in matches.items():
        for p in PROPS.get(nodes[nid]["node_type"], {}):
            tq.update(wd.c["entity"][q]["claims"].get(p, []))
    wd.entities(sorted(tq))
    wd.save()
    p31_labels_needed = {p for q in matches.values() for p in wd.c["entity"][q]["claims"].get("P31", [])[:2]}
    wd.entities(sorted(p31_labels_needed))
    wd.save()

    def target_nodes(q, allowed_types):
        e = wd.c["entity"].get(q) or {}
        names = [x for x in [e.get("label_vi")] + (e.get("aliases_vi") or []) if x]
        found = set()
        if "Location" in allowed_types:
            for nm in names[:1]:
                _, deep = gaz.resolve(nm)
                if len(deep) == 1 and gaz.units.get(deep[0]) and key(gaz.units[deep[0]]["name"]).endswith(key(nm)):
                    found.add(deep[0])
        for nm in names:
            found |= {i for i in by_key.get(key(nm), ()) if nodes[i]["node_type"] in allowed_types}
        return found, (names[0] if names else (e.get("label_en") or q))

    edges = []
    for nid, q in matches.items():
        n = nodes[nid]
        for p, (rel, d) in PROPS.get(n["node_type"], {}).items():
            allowed = {"Event", "Organization", "Company", "Facility", "Location", "Project"}
            for tqid in wd.c["entity"][q]["claims"].get(p, []):
                tn, tlabel = target_nodes(tqid, allowed)
                row = {"source_id": nid, "source_name": n["name"], "qid": q, "wd_prop": p, "rel": rel,
                       "direction": d, "target_qid": tqid, "target_wd_label": tlabel, "target_id": "",
                       "target_name": "", "status": "", "correct": "", "reviewer_note": ""}
                ok = []
                for t in tn:
                    s, o = (nid, t) if d == "out" else (t, nid)
                    S, T = nodes.get(s) or {"node_type": "Location", "subtype": gaz.units.get(s, {}).get("level")}, \
                        nodes.get(o) or {"node_type": "Location", "subtype": gaz.units.get(o, {}).get("level")}
                    if onto.allows(rel, S["node_type"], S.get("subtype"), T["node_type"], T.get("subtype")):
                        ok.append(t)
                if tn == {"loc:VN"}:
                    row["status"] = "đích là quốc gia (quy ước: dùng scope=national, không tạo cạnh)"
                elif not tn:
                    row["status"] = "đích không có trong graph"
                elif not ok:
                    row["status"] = "cặp không hợp lệ theo ontology"
                elif len(ok) > 1:
                    row["status"] = "đích không duy nhất"
                else:
                    t = ok[0]
                    row["target_id"] = t
                    row["target_name"] = (nodes.get(t) or gaz.units.get(t, {})).get("name", t)
                    s, o = (nid, t) if d == "out" else (t, nid)
                    have = (s, rel, o) in existing or (rel == "held_in" and (s, "affected", o) in existing)
                    row["status"] = "đã có trong graph" if have else "MỚI"
                edges.append(row)

    # 4) ghi file review (giữ nhãn cũ)
    rv = BASE / "docs/review"
    rv.mkdir(parents=True, exist_ok=True)

    def keep_labels(path, rows, kf):
        if path.exists():
            old = {kf(r): r for r in csv.DictReader(open(path, encoding="utf-8-sig"))}
            for r in rows:
                o = old.get(kf(r))
                if o:
                    r["correct"], r["reviewer_note"] = o.get("correct", ""), o.get("reviewer_note", "")
        if rows:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

    mrows = []
    for grp, n in picks:
        if n["id"] in matches:
            e = wd.c["entity"][matches[n["id"]]]
            p31 = [wd.c["entity"].get(p, {}).get("label_vi") or wd.c["entity"].get(p, {}).get("label_en") or p
                   for p in e["claims"].get("P31", [])[:2]]
            mrows.append({"group": grp, "id": n["id"], "name": n["name"], "subtype": n["subtype"], "qid": matches[n["id"]],
                          "wd_label": e["label_vi"], "wd_description": e["desc_vi"] or "", "wd_instance_of": "; ".join(p31), "match_type": mtype[n["id"]],
                          "correct": "", "reviewer_note": ""})
    keep_labels(rv / "wikidata_pilot_matches.csv", mrows, lambda r: (r["id"], r["qid"]))
    erows = [r for r in edges if r["status"] == "MỚI"]
    keep_labels(rv / "wikidata_pilot_edges.csv", erows, lambda r: (r["source_id"], r["rel"], r["target_id"]))

    # 5) báo cáo
    mlab = list(csv.DictReader(open(rv / "wikidata_pilot_matches.csv", encoding="utf-8-sig"))) if mrows else []
    elab = list(csv.DictReader(open(rv / "wikidata_pilot_edges.csv", encoding="utf-8-sig"))) if erows else []
    grp_n, grp_m, grp_e = Counter(), Counter(), Counter()
    for g, n in picks:
        grp_n[g] += 1
        grp_m[g] += n["id"] in matches
    gid = {n["id"]: g for g, n in picks}
    for r in erows:
        grp_e[gid[r["source_id"]]] += 1
    st = Counter(status.values())
    es = Counter(r["status"] for r in edges)

    def prec(rows):
        lab = [r for r in rows if r.get("correct", "").strip() in ("0", "1")]
        k = sum(r["correct"].strip() == "1" for r in lab)
        return (f"{k}/{len(lab)} ({100 * k / len(lab):.0f}%)" if lab else "chưa chấm"), len(lab), k

    L = ["# Thử nghiệm Wikidata (lớp L3) — kết quả\n",
         "> Sinh bởi `python tools/wikidata_pilot.py` (cache `data/wikidata/cache.json`, chạy lại không gọi mạng với `--offline`). "
         "Chưa đưa vào pipeline chính.\n",
         "## Tổng quan\n",
         f"- Mẫu: **{len(picks)} entity** (phân tầng theo nhóm, seed {SEED}); lệnh gọi Wikidata lần này: {wd.calls}.",
         f"- Khớp được QID: **{len(matches)}/{len(picks)} ({100 * len(matches) / len(picks):.0f}%)**; "
         f"độ chính xác khớp (chấm tay): {prec(mlab)[0]}.",
         f"  - Khớp chặt (nhãn/alias trùng tên): {sum(v == 'chặt' for v in mtype.values())}, chấm tay "
         f"{prec([r for r in mlab if r.get('match_type') == 'chặt'])[0]}; khớp gần đúng (nhãn có thêm 'Việt Nam' "
         f"hoặc phần định danh sau dấu phẩy, ứng viên phải gắn với Việt Nam): {sum(v == 'gần đúng' for v in mtype.values())}, "
         f"chấm tay {prec([r for r in mlab if r.get('match_type') == 'gần đúng'])[0]}.",
         f"- Quan hệ đọc được từ các QID đã khớp: {len(edges)}; trong đó **mới (chưa có trong graph): {es['MỚI']}**, "
         f"đã có: {es['đã có trong graph']}, đích không có trong graph: {es['đích không có trong graph']}, "
         f"đích không duy nhất: {es['đích không duy nhất']}, sai cặp ontology: {es['cặp không hợp lệ theo ontology']}.",
         f"- Độ chính xác quan hệ mới (chấm tay): {prec(elab)[0]}.\n",
         "## Theo nhóm\n", "| Nhóm | Mẫu | Khớp QID | Tỷ lệ | Quan hệ mới |", "|---|---|---|---|---|"]
    for name, *_ in STRATA:
        if grp_n[name]:
            L.append(f"| {name} | {grp_n[name]} | {grp_m[name]} | {100 * grp_m[name] / grp_n[name]:.0f}% | {grp_e[name]} |")
    L += ["", "## Lý do không khớp\n", "| Trạng thái | Số entity |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in st.most_common()]
    L += ["", "## Quan hệ mới theo loại\n", "| Quan hệ | Thuộc tính Wikidata | Số cạnh |", "|---|---|---|"]
    for (rel, p), v in Counter((r["rel"], r["wd_prop"]) for r in erows).most_common():
        L.append(f"| `{rel}` | {p} | {v} |")
    L += ["", "## Ví dụ quan hệ mới\n"]
    for r in erows[:25]:
        arrow = f"{r['source_name']} —{r['rel']}→ {r['target_name']}" if r["direction"] == "out" else \
            f"{r['target_name']} —{r['rel']}→ {r['source_name']}"
        mark = {"1": " ✔", "0": " ✘"}.get(r.get("correct", ""), "")
        L.append(f"- {arrow} ({r['wd_prop']}, {r['qid']}){mark}")
    (BASE / "docs/wikidata_pilot.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"Khớp {len(matches)}/{len(picks)}; quan hệ mới {es['MỚI']}; báo cáo docs/wikidata_pilot.md")


if __name__ == "__main__":
    main()
