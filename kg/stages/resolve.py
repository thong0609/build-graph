"""Stage resolve: gộp thực thể mức 2 (biến thể tên của cùng một thực thể) + nhận diện địa danh trong tên.

Input : {work}/03_nodes/nodes.jsonl, reify_pending.jsonl; config/relation_rules.yaml (admin, resolve); config/cleaning.yaml
Output: {work}/04_resolved/entities.jsonl  (node đã gộp + entity chờ tách, mỗi record có _kg.loc)
        {work}/04_resolved/er_merge_log.csv

Khóa so khớp = tên bỏ phần chú thích trong ngoặc (giữ năm và các ngoặc như "(cũ)"), chuẩn hóa, mở rộng viết tắt,
bỏ từ viết tắt IN HOA ở cuối. Hai entity cùng node_type + cùng khóa được gộp, TRỪ KHI:
  - khác is_series (chuỗi ≠ một kỳ)
  - cùng có địa danh cấp tỉnh nhưng khác tỉnh
Thêm: sự kiện không ghi năm gộp vào biến thể có năm nếu biến thể đó là DUY NHẤT (vd "Lễ khánh thành X" + "... (2003)").
Tất định: chọn bản chính theo (không có ngoặc, tên ngắn, id nhỏ).
"""
import csv
import re
from collections import Counter, defaultdict

from kg.common import iter_records, load_yaml, write_jsonl
from kg.gazetteer import Gazetteer
from kg.text import YEAR, apply_replacements, hist_years, is_acronym, norm, parentheticals, strip_paren


class KeyMaker:
    def __init__(self, rcfg, cleaning, gaz=None):
        self.keep_paren = re.compile(rcfg.get("keep_paren_regex", "$^"), re.I)
        self.dist_paren = re.compile(rcfg.get("distinguishing_paren_regex", "$^"), re.I)
        self.repl = [tuple(x) for x in (cleaning.get("normalize", {}).get("replacements") or [])] + \
                    [tuple(x) for x in rcfg.get("replacements") or []]
        self.strip_year = set(rcfg.get("strip_year_subtypes") or [])
        self.strip_acr = rcfg.get("strip_trailing_acronym", True)
        self.gaz = gaz

    def _ends_with_place(self, text):
        if norm(text).endswith("việt nam"):
            return True
        if self.gaz is None:
            return False
        ms = self.gaz.mentions(text)
        n = len(re.findall(r"\w+", norm(text)))
        return bool(ms) and ms[-1][1] == n and any(self.gaz.level(u) == "Province" for u in ms[-1][2])

    def distinguishing(self, name):
        """Nội dung ngoặc nêu cơ quan chủ quản (để chặn gộp nhầm)."""
        return frozenset(norm(p) for p in parentheticals(name) if self.dist_paren.search(norm(p)))

    def split(self, name):
        """-> (phần tên dùng làm khóa, các viết tắt bị bỏ)."""
        kept, ys = [], []
        for p in parentheticals(name):
            if self.keep_paren.search(norm(p)):
                kept.append(p)
            else:
                ys += YEAR.findall(p)
        base = strip_paren(name)
        acr = []
        if self.strip_acr:
            toks = base.split()
            while len(toks) > 3 and is_acronym(toks[-1]) and toks[-2] not in ("-", "–", "—") \
                    and self._ends_with_place(" ".join(toks[:-1])):
                acr.append(toks.pop())
            base = " ".join(toks)
        return " ".join([base] + kept + ys), acr

    def key(self, name, subtype=None):
        text, _ = self.split(name)
        k = apply_replacements(norm(text), self.repl)
        if subtype in self.strip_year:
            # bỏ ngày tháng ("13/3 - 7/5/1954", "tháng 4/1975", "ngày 30/4") nhưng GIỮ số hiệu ("Đường số 4", "Sư đoàn 308")
            k = re.sub(r"\b(ngày|tháng)\s+\d{1,2}(/\d{1,2})?(/\d{4})?\b|\b\d{1,2}/\d{1,2}(/\d{4})?\b", " ", k)
        toks = re.findall(r"\w+", k)
        if subtype in self.strip_year:
            toks = [t for t in toks if not YEAR.fullmatch(t) and t not in ("năm", "tháng")] or toks
        return " ".join(toks)


def province_set(gaz, conf):
    out = set()
    for u in conf:
        for a in gaz.ancestors(u) | {u}:
            if gaz.level(a) == "Province":
                out.add(a)
    return frozenset(out)


def _rank(r):
    n = r["_kg"]["name"]
    return ("(" in n, len(n), r["id"])


def run(ctx):
    rules = load_yaml(ctx.config_path("relation_rules"))
    cleaning = load_yaml(ctx.config_path("cleaning"))
    gaz = Gazetteer(rules["admin"], ctx.base_dir)
    km = KeyMaker(rules.get("resolve", {}), cleaning, gaz)
    min_tok = rules.get("resolve", {}).get("min_key_tokens", 2)

    src = ctx.work / "03_nodes"
    nodes = list(iter_records(src / "nodes.jsonl"))
    reify = list(iter_records(src / "reify_pending.jsonl"))

    for r in nodes + reify:
        conf, deep = gaz.resolve(r["_kg"]["name"])
        r["_kg"]["loc"] = {"confirmed": conf, "deepest": deep}

    # ---------------------------------------------------- nhóm theo khóa
    groups = defaultdict(list)
    no_year_types = set(rules.get("resolve", {}).get("group_without_years") or [])

    def drop_years(k):
        """Bỏ năm (và chữ "năm" đứng ngay trước) khỏi khóa nhóm; việc gộp/tách theo năm do by_years quyết định."""
        toks, out = k.split(), []
        for i, t in enumerate(toks):
            if YEAR.fullmatch(t):
                if out and out[-1] == "năm":
                    out.pop()
                continue
            out.append(t)
        return " ".join(out) or k

    for r in nodes:
        kg = r["_kg"]
        k = km.key(kg["name"], kg.get("subtype"))
        if kg["node_type"] in no_year_types:
            k = drop_years(k)
        kg["er_key"] = k
        if len(k.split()) < min_tok:
            k = f"__single__{r['id']}"
        groups[(kg["node_type"], k)].append(r)

    def split_group(members):
        """Tách nhóm cùng khóa thành các cụm tương thích (xem docstring đầu file)."""
        parts = [members]
        for splitter in (by_series, by_location, by_years, by_paren):
            parts = [q for p in parts for q in (splitter(p) if len(p) > 1 else [p])]
        return parts

    def by_series(ms):
        d = defaultdict(list)
        for r in ms:
            d[bool((r["_kg"].get("props") or {}).get("is_series"))].append(r)
        return list(d.values())

    def coarse_join(groups, finer):
        """groups: sig -> members. Nhóm thô (ít thông tin) nhập vào nhóm mịn DUY NHẤT tương thích."""
        for s in sorted(groups, key=len):
            if s not in groups:
                continue
            cands = [t for t in groups if t != s and finer(s, t)]
            if len(cands) == 1:
                groups[cands[0]] += groups.pop(s)
        return list(groups.values())

    def by_location(ms):
        d = defaultdict(list)
        for r in ms:
            d[frozenset(r["_kg"]["loc"]["deepest"])].append(r)

        def finer(s, t):     # mọi đơn vị trong s là cấp trên (hoặc chính nó) của một đơn vị trong t
            return all(any(u == v or u in gaz.ancestors(v) for v in t) for u in s) and len(t) >= 1
        return coarse_join(d, finer)

    def by_years(ms):
        d = defaultdict(list)
        for r in ms:
            d[frozenset(hist_years(r["_kg"]["name"]))].append(r)
        # các tập năm giao nhau coi như cùng một sự kiện (vd 1975-1978 / 1978-1979)
        keys = [k for k in d if k]
        merged = True
        while merged:
            merged = False
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    if keys[i] & keys[j]:
                        u = keys[i] | keys[j]
                        d[u] = d.pop(keys[i]) + d.pop(keys[j]) + (d.pop(u) if u in d and u not in (keys[i], keys[j]) else [])
                        keys = [k for k in d if k]
                        merged = True
                        break
                if merged:
                    break
        return coarse_join(d, lambda s, t: not s and bool(t))

    def by_paren(ms):
        d = defaultdict(list)
        for r in ms:
            d[km.distinguishing(r["_kg"]["name"])].append(r)
        return coarse_join(d, lambda s, t: not s and bool(t))

    clusters = []
    for (nt, k), members in groups.items():
        for part in split_group(members):
            clusters.append({"node_type": nt, "key": k, "members": part, "rule": "same_key"})

    # ---------------------------------------------------- sự kiện không năm -> biến thể có năm duy nhất
    by_key = defaultdict(list)
    for c in clusters:
        by_key[(c["node_type"], c["key"])].append(c)
    year_variants = defaultdict(set)
    for (nt, k), cs in by_key.items():
        toks = k.split()
        if nt == "Event" and len(toks) > min_tok and YEAR.fullmatch(toks[-1]):
            year_variants[(nt, " ".join(toks[:-1]))].add(k)
    absorbed = 0
    for (nt, base), ks in year_variants.items():
        if len(ks) != 1 or (nt, base) not in by_key:
            continue
        target = by_key[(nt, next(iter(ks)))]
        sources = by_key[(nt, base)]
        if len(target) != 1 or len(sources) != 1:
            continue
        t, s = target[0], sources[0]
        if any((r["_kg"].get("props") or {}).get("is_series") for r in t["members"] + s["members"]):
            continue
        pt = {province_set(gaz, r["_kg"]["loc"]["confirmed"]) for r in t["members"]} - {frozenset()}
        ps = {province_set(gaz, r["_kg"]["loc"]["confirmed"]) for r in s["members"]} - {frozenset()}
        if pt and ps and pt != ps:
            continue
        t["members"] += s["members"]
        t["rule"] = "same_key+unique_year_variant"
        s["members"] = []
        absorbed += 1

    # ---------------------------------------------------- gộp
    out, log = [], []
    merged_n = 0
    for c in clusters:
        ms = sorted(c["members"], key=_rank)
        if not ms:
            continue
        main = ms[0]
        kg = main["_kg"]
        if len(ms) > 1:
            merged_n += len(ms) - 1
            aliases = list(main.get("aliases") or [])
            paths = list(kg.get("paths") or [kg["levels"]])
            merged_ids = list(kg.get("merged_ids") or [])
            conf = dict(kg["loc"]["confirmed"])
            for o in ms[1:]:
                ok = o["_kg"]
                aliases += [ok["name"]] + list(o.get("aliases") or [])
                for p in ok.get("paths") or [ok["levels"]]:
                    if p not in paths:
                        paths.append(p)
                merged_ids += [o["id"]] + list(ok.get("merged_ids") or [])
                for u, p in ok["loc"]["confirmed"].items():
                    conf.setdefault(u, p)
                log.append([main["id"], kg["name"], o["id"], ok["name"], c["key"], c["rule"]])
            subs = Counter(m["_kg"].get("subtype") for m in ms)
            top = max(subs.values())
            if subs[kg.get("subtype")] < top:
                kg["subtype"] = sorted(s for s, v in subs.items() if v == top)[0]
            main["aliases"] = sorted(set(a for a in aliases if a and a != kg["name"]))
            kg["paths"], kg["merged_ids"] = paths, merged_ids
            if not kg["loc"]["deepest"]:
                admin = [u for u in conf if gaz.level(u) != "Region"]
                anc = set().union(*[gaz.ancestors(u) for u in admin]) if admin else set()
                kg["loc"] = {"confirmed": conf, "deepest": [u for u in admin if u not in anc]}
            kg["er_rule"] = c["rule"]
        _, acr = km.split(kg["name"])
        if acr:
            main["aliases"] = sorted(set((main.get("aliases") or []) + acr))
        out.append(main)

    dst = ctx.work / "04_resolved"
    n = write_jsonl(dst / "entities.jsonl", out + reify)
    with open(dst / "er_merge_log.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["canonical_id", "canonical_name", "merged_id", "merged_name", "key", "rule"])
        w.writerows(log)
    with_loc = sum(1 for r in out if r["_kg"]["loc"]["deepest"])
    return {
        "input_nodes": len(nodes),
        "output_nodes": len(out),
        "merged": merged_n,
        "absorbed_year_variants": absorbed,
        "reify_pending": len(reify),
        "nodes_with_location": with_loc,
        "nodes_with_location_pct": round(100 * with_loc / max(1, len(out)), 1),
        "output": n,
    }
