"""Danh mục đơn vị hành chính (cũ + mới) và nhận diện địa danh trong tên entity.

Node Location:
  - Tỉnh: một node cho mỗi tên (tỉnh mới mang tên tỉnh cũ = cùng node). Tỉnh bị sáp nhập có valid_to.
  - Huyện: chỉ có trong địa giới cũ (valid_to = ngày hiệu lực sáp nhập).
  - Xã: node theo từng thời kỳ; xã mới trùng tên với đúng một xã cũ cùng tỉnh (sau sáp nhập) = cùng node.
Cạnh L3: District/Commune cũ -located_in-> cấp trên {valid_to}; Commune mới -located_in-> Province {valid_from};
         Province cũ -merged_into-> Province mới {valid_from}; Province -located_in-> Country.
"""
import csv
import hashlib
import unicodedata
from collections import defaultdict

from kg.common import load_yaml
from kg.text import norm

PREFIXES = ["thành phố", "tỉnh", "huyện", "quận", "thị xã", "xã", "phường", "thị trấn", "đặc khu"]
# tiền tố trong văn bản -> cấp đơn vị được phép
TEXT_PREFIX = [
    (("thành", "phố"), {"Province", "District"}), (("tp",), {"Province", "District"}),
    (("tỉnh",), {"Province"}), (("huyện",), {"District"}), (("quận",), {"District"}),
    (("thị", "xã"), {"District"}), (("tx",), {"District"}), (("thị", "trấn"), {"Commune"}),
    (("xã",), {"Commune"}), (("phường",), {"Commune"}), (("đặc", "khu"), {"Commune"}),
]
TEXT_PREFIX.sort(key=lambda x: -len(x[0]))
DEPTH = {"Country": 0, "Region": 0, "Province": 1, "District": 2, "Commune": 3}


def core_name(name):
    n = norm(name)
    for p in PREFIXES:
        if n.startswith(p + " "):
            return n[len(p) + 1:]
    return n


def _tok(s):
    import re
    return tuple(re.findall(r"\w+", norm(s)))


def _scan(text):
    """Token + cờ nằm trong ngoặc."""
    import re
    out, depth = [], 0
    for m in re.finditer(r"[()\[\]]|\w+", norm(text)):
        t = m.group(0)
        if t in "([":
            depth += 1
        elif t in ")]":
            depth = max(0, depth - 1)
        else:
            out.append((t, depth > 0))
    return out


def _caps_checker(text, n_words):
    """Hàm (a, b) -> True nếu chữ CUỐI của cụm token [a, b) viết hoa (hoặc là số).

    Địa danh không có tiền tố phải qua kiểm tra này: "Viện Hải dương học" không nhắc tới tỉnh Hải Dương, còn
    "lũ lụt miền Trung", "đồng bằng sông Hồng" vẫn nhận. Phần sau dấu nháy thuộc chữ trước ("Cư M'gar", "Ea H'leo").
    Chuỗi không còn chữ hoa (đã chuẩn hóa chữ thường trước khi gọi) thì không kiểm tra."""
    import re
    t = unicodedata.normalize("NFC", text or "")
    ms = list(re.finditer(r"\w+", t))
    if len(ms) != n_words or t == t.lower():
        return lambda a, b: True
    ok = []
    for i, m in enumerate(ms):
        w = m.group(0)
        if i and m.start() > 0 and t[m.start() - 1] in "'’" and ms[i - 1].end() == m.start() - 1:
            ok.append(ok[-1])
        else:
            ok.append(w[:1].isupper() or w[:1].isdigit())
    return lambda a, b: ok[b - 1]


def _segments(text):
    """Số đoạn của từng token (cùng thứ tự với _scan): đổi đoạn ở ngoặc, dấu phẩy, chấm phẩy, gạch chéo.
    Tên địa danh không được vắt qua 2 đoạn ("xã An Ninh (Tây Ninh)" không phải "xã An Ninh Tây").
    Gạch ngang KHÔNG tách đoạn vì có trong tên ("Bà Rịa - Vũng Tàu")."""
    import re
    out, seg = [], 0
    for m in re.finditer(r"[()\[\],;/]|\w+", norm(text)):
        if m.group(0) in "()[],;/":
            seg += 1
        else:
            out.append(seg)
    return out


class Gazetteer:
    def __init__(self, cfg, base_dir):
        self.cfg = cfg
        self.cut = None
        self.units = {}          # id -> dict(id, name, level, parents, valid_from, valid_to)
        self.edges = []          # (type, src, tgt, props)
        self.index = defaultdict(set)        # core token tuple -> unit ids
        self.alias_single = set()            # token tuple 1 từ vẫn được khớp không tiền tố
        # biến thể chính tả theo token (vd "đăk" -> "đắk"), áp dụng cho cả chỉ mục và văn bản
        self.variants = {norm(a): norm(b) for a, b in cfg.get("spelling_variants") or []}
        self._anc_cache = {}
        self._merge = {}
        self.aliases = defaultdict(list)
        self._load(base_dir)
        self.ambiguous = {_tok(x) for x in cfg.get("ambiguous_bare", [])}
        self.prefix_only = {_tok(x) for x in cfg.get("prefix_only", [])}

    # ------------------------------------------------------------ build
    def _add(self, uid, name, level, **kw):
        u = self.units.setdefault(uid, {"id": uid, "name": name, "level": level, "parents": [],
                                        "valid_from": None, "valid_to": None, "codes": []})
        for k, v in kw.items():
            if k == "parent" and v:
                if v not in u["parents"]:
                    u["parents"].append(v)
            elif k == "code":
                u["codes"].append(v)
            elif v is not None:
                u[k] = v
        return u

    def _v(self, key):
        return tuple(self.variants.get(w, w) for w in key)

    def _load(self, base):
        cfg = self.cfg
        merger = load_yaml(base / cfg["merger"])
        self.cut = merger["effective_date"]
        mergers = {norm(k): v for k, v in merger.get("mergers", {}).items()}
        pre = list(csv.DictReader(open(base / cfg["units_pre2025"], encoding="utf-8")))
        new = list(csv.DictReader(open(base / cfg["units_2025"], encoding="utf-8")))
        country = "loc:VN"
        self._add(country, cfg.get("country", "Việt Nam"), "Country")

        prov_id, code2id = {}, {}
        for r in pre:
            if r["level"] == "Province":
                uid = f"loc:P{r['code'][1:]}"
                prov_id[norm(r["name"])] = uid
                code2id[("pre", r["code"])] = uid
                self._add(uid, r["name"], "Province", code=f"pre:{r['code']}")
        for r in new:
            if r["level"] == "Province":
                uid = prov_id.get(norm(r["name"]))
                if uid is None:
                    uid = f"loc:NP{r['code'][1:]}"
                    prov_id[norm(r["name"])] = uid
                    self._add(uid, r["name"], "Province", valid_from=self.cut)
                self._add(uid, r["name"], "Province", code=f"2025:{r['code']}")
                code2id[("2025", r["code"])] = uid
        for old, newname in mergers.items():
            o, n = prov_id[old], prov_id[norm(newname)]
            self._add(o, self.units[o]["name"], "Province", valid_to=self.cut)
            self.edges.append(("merged_into", o, n, {"valid_from": self.cut}))
            self._merge[o] = n
        for old, spec in (merger.get("renames") or {}).items():
            if norm(old) in prov_id and norm(spec["new"]) in prov_id:
                o, n = prov_id[norm(old)], prov_id[norm(spec["new"])]
                if o != n:
                    self._add(o, self.units[o]["name"], "Province", valid_to=spec["date"])
                    self.edges.append(("merged_into", o, n, {"valid_from": spec["date"]}))
                    self._merge.setdefault(o, n)
            elif norm(spec["new"]) in prov_id:            # tên cũ chỉ còn là tên gọi khác
                self.cfg.setdefault("province_aliases", {}).setdefault(spec["new"], []).append(old)
        for uid in set(prov_id.values()):
            self.edges.append(("located_in", uid, country, {}))
            u = self.units[uid]
            u["parents"].append(country)

        # huyện + xã cũ
        for r in pre:
            if r["level"] == "District":
                uid = f"loc:D{r['code'][1:]}"
                code2id[("pre", r["code"])] = uid
                p = code2id[("pre", r["parent_code"])]
                self._add(uid, r["name"], "District", parent=p, valid_to=self.cut, code=f"pre:{r['code']}")
                self.edges.append(("located_in", uid, p, {"valid_to": self.cut}))
        pre_comm_by_newprov = defaultdict(list)       # (tỉnh mới, tên) -> xã cũ
        for r in pre:
            if r["level"] == "Commune":
                uid = f"loc:W{r['code'][1:]}"
                d = code2id[("pre", r["parent_code"])]
                self._add(uid, r["name"], "Commune", parent=d, code=f"pre:{r['code']}")
                self.edges.append(("located_in", uid, d, {"valid_to": self.cut}))
                p_old = self.units[d]["parents"][0]
                p_new = self._merge_target(p_old)
                pre_comm_by_newprov[(p_new, norm(r["name"]))].append(uid)
        cont = set()
        for r in new:
            if r["level"] == "Commune":
                p = code2id[("2025", r["parent_code"])]
                same = pre_comm_by_newprov.get((p, norm(r["name"])), [])
                old = f"loc:W{r['code'][1:]}"          # cùng mã + cùng tên lõi (vd Thị trấn X -> Xã X)
                if len(same) != 1 and old in self.units and old not in cont                         and core_name(self.units[old]["name"]) == core_name(r["name"])                         and self._merge_target(self.units[self.units[old]["parents"][0]]["parents"][0]) == p:
                    same = [old]
                if len(same) == 1:
                    uid = same[0]
                    cont.add(uid)
                    if norm(self.units[uid]["name"]) != norm(r["name"]):
                        self.aliases[uid].append(r["name"])
                else:
                    uid = f"loc:N{r['code'][1:]}"
                    self._add(uid, r["name"], "Commune", valid_from=self.cut)
                self._add(uid, r["name"], "Commune", parent=p, code=f"2025:{r['code']}")
                self.edges.append(("located_in", uid, p, {"valid_from": self.cut}))
        for uid, u in self.units.items():
            if u["level"] == "Commune" and uid.startswith("loc:W") and uid not in cont:
                u["valid_to"] = self.cut

        for i, reg in enumerate(self.cfg.get("regions", [])):
            uid = "loc:R" + hashlib.sha1(norm(reg).encode()).hexdigest()[:8]
            self._add(uid, reg, "Region")

        # chỉ mục tên lõi
        for uid, u in self.units.items():
            if u["level"] == "Country":
                continue
            key = self._v(_tok(core_name(u["name"])) if u["level"] != "Region" else _tok(u["name"]))
            if key:
                self.index[key].add(uid)
        self.index[("việt", "nam")].add(country)
        for pname, aliases in (self.cfg.get("province_aliases") or {}).items():
            uid = prov_id.get(norm(pname))
            if uid is None:
                continue
            self.aliases[uid] += list(aliases)
            for a in aliases:
                k = self._v(_tok(a))
                self.index[k].add(uid)
                if len(k) == 1:
                    self.alias_single.add(k)
        self.prov_id = prov_id

    def _merge_target(self, prov):
        return self._merge.get(prov, prov)

    # ------------------------------------------------------------ query
    def ancestors(self, uid):
        c = self._anc_cache.get(uid)
        if c is not None:
            return c
        seen, stack = set(), list(self.units[uid]["parents"])
        while stack:
            p = stack.pop()
            if p not in seen:
                seen.add(p)
                stack.extend(self.units[p]["parents"])
        self._anc_cache[uid] = frozenset(seen)
        return self._anc_cache[uid]

    def level(self, uid):
        return self.units[uid]["level"]

    def mentions(self, text):
        """-> list of (start, end, cands:set, prefixed:bool, in_paren:bool)."""
        toks = [(self.variants.get(t, t), p) for t, p in _scan(text)]
        words = [t for t, _ in toks]
        segs = _segments(text)
        one_seg = (lambda a, b: segs[a] == segs[b - 1]) if len(segs) == len(words) else (lambda a, b: True)
        capitalized = _caps_checker(text, len(words))
        n, i, out = len(words), 0, []
        while i < n:
            hit = False
            for pref, levels in TEXT_PREFIX:
                L = len(pref)
                if tuple(words[i:i + L]) == pref:
                    j = i + L
                    for k in range(min(6, n - j), 0, -1):
                        if not one_seg(i, j + k):
                            continue
                        key = tuple(words[j:j + k])
                        cands = wide = {u for u in self.index.get(key, ()) if self.units[u]["level"] in levels}
                        # tiền tố khớp đúng loại đơn vị ("thị xã Sơn Tây" ≠ "huyện Sơn Tây") -> ưu tiên
                        same_kind = {u for u in cands if norm(self.units[u]["name"]).startswith(" ".join(pref) + " ")
                                     or any(norm(a).startswith(" ".join(pref) + " ") for a in self.aliases.get(u, ()))}
                        if same_kind:
                            cands = same_kind
                        if cands:
                            out.append((i, j + k, cands, True, toks[j][1], wide))
                            i = j + k
                            hit = True
                            break
                    break
            if hit:
                continue
            for k in range(min(6, n - i), 0, -1):
                if not one_seg(i, i + k):
                    continue
                key = tuple(words[i:i + k])
                cands = {u for u in self.index.get(key, ())
                         if self.units[u]["level"] in ("Province", "District", "Region", "Country")}
                if not cands:
                    continue
                if k == 1 and key not in self.alias_single and not all(
                        self.units[u]["level"] == "Province" for u in cands):
                    continue
                if any(w.isdigit() for w in key):
                    continue
                if not capitalized(i, i + k):
                    continue
                if (key in self.prefix_only and not toks[i][1]) or                         (key in self.ambiguous and not (toks[i][1] or i + k == n)):
                    # bỏ qua cả cụm, không thử cụm ngắn hơn bên trong ("Điện Biên" trong "Điện Biên Phủ")
                    out.append((i, i + k, set(), False, toks[i][1]))
                    i += k
                    hit = True
                    break
                out.append((i, i + k, cands, False, toks[i][1]))
                i += k
                hit = True
                break
            if not hit:
                i += 1
        return out

    def context_ancestors(self, uid):
        """Cấp trên + tỉnh mới mà tỉnh cũ đã sáp nhập vào (tên tỉnh trong ngoặc có thể là tên sau sáp nhập)."""
        a = self.ancestors(uid)
        return a | {self._merge_target(p) for p in a if self.units[p]["level"] == "Province"}

    def resolve(self, text):
        """-> (confirmed: dict uid -> prefixed, deepest: list uid). Chỉ giữ đơn vị xác định được duy nhất."""
        all_ms = self.mentions(text)
        ms = [m for m in all_ms if m[2]]
        conf = {}
        pending = []
        # tỉnh nêu đích danh trong tên: đơn vị có tiền tố mà khác tỉnh này thì thử lại với mọi loại đơn vị cùng tên
        # ("huyện Tân Uyên (Bình Dương)": Tân Uyên của Bình Dương là thị xã, huyện Tân Uyên là của Lai Châu)
        named_prov = {next(iter(m[2])) for m in ms if len(m[2]) == 1 and self.level(next(iter(m[2]))) == "Province"}
        for m in ms:
            cands = m[2]
            if len(cands) == 1 and m[3] and len(m) > 5 and named_prov:
                u = next(iter(cands))
                if self.level(u) != "Province" and not (self.context_ancestors(u) & named_prov):
                    alt = [c for c in m[5] if self.context_ancestors(c) & named_prov]
                    if len(alt) == 1:
                        conf[alt[0]] = True
                        continue
            if len(cands) == 1:
                u = next(iter(cands))
                if self.level(u) in ("Province", "Region", "Country") or m[3]:
                    conf[u] = m[3]
                    continue
            provs = [c for c in cands if self.level(c) == "Province"]
            if not m[3] and len(provs) == 1:       # tên không tiền tố trùng tỉnh + huyện/TP -> ưu tiên tỉnh
                conf[provs[0]] = False
                continue
            pending.append(m)
        for _ in range(3):
            rest = []
            for m in pending:
                ctx = set(conf)
                sup = [c for c in m[2] if self.ancestors(c) & ctx]
                if not sup:
                    sup = [c for c in m[2] if self.context_ancestors(c) & ctx]
                if len(sup) == 1:
                    conf[sup[0]] = m[3]
                elif not sup:
                    rest.append(m)
            if len(rest) == len(pending):
                pending = rest
                break
            pending = rest
        bare_unique = []
        for m in pending:                    # không có ngữ cảnh tỉnh
            cands = m[2]
            provs = [c for c in cands if self.level(c) == "Province"]
            if len(provs) == 1:
                conf[provs[0]] = m[3]
            elif len(cands) == 1:
                u = next(iter(cands))
                if m[3]:
                    conf[u] = True
                else:
                    bare_unique.append(u)
        # huyện không tiền tố, không ngữ cảnh: chỉ nhận khi chúng cùng một tỉnh
        provs_of = {frozenset(a for a in self.ancestors(u) if self.level(a) == "Province") for u in bare_unique}
        if len(provs_of) == 1:
            for u in bare_unique:
                conf[u] = False
        # tên xã / huyện không tiền tố nằm trong tỉnh / huyện đã xác định (vd "Trường THCS Huy Giáp (Cao Bằng)")
        admin_ctx = {u for u in conf if self.level(u) in ("Province", "District")}
        if admin_ctx and not any(self.level(u) == "Commune" for u in conf):
            words = [self.variants.get(t, t) for t, _ in _scan(text)]
            segs = _segments(text)
            capitalized = _caps_checker(text, len(words))
            used = set()
            for m in all_ms:
                used.update(range(m[0], m[1]))
            found = set()
            for i in range(len(words)):
                for k in range(min(4, len(words) - i), 0, -1):
                    if any(j in used for j in range(i, i + k)) or (len(segs) == len(words) and segs[i] != segs[i + k - 1]):
                        continue
                    key = tuple(words[i:i + k])
                    if any(w.isdigit() for w in key) or not capitalized(i, i + k):
                        continue
                    lv_ok = ("District",) if k == 1 else ("District", "Commune")
                    cands = [u for u in self.index.get(key, ()) if self.level(u) in lv_ok
                             and u not in conf and self.context_ancestors(u) & admin_ctx]
                    if len(cands) == 1:
                        found.add(cands[0])
                        break
            if len(found) == 1:
                conf[next(iter(found))] = False
        admin = [u for u in conf if self.level(u) not in ("Region",)]
        anc = set()
        for u in admin:
            anc |= self.context_ancestors(u)
        deepest = [u for u in admin if u not in anc]
        if not deepest or deepest == ["loc:VN"]:
            regions = [u for u in conf if self.level(u) == "Region"]
            deepest = regions or deepest
        return conf, sorted(deepest, key=lambda u: (-DEPTH[self.level(u)], u))

    def lca(self, uids):
        """Đơn vị thấp nhất chứa tất cả (dùng khi located_in chỉ được 1 đích)."""
        if not uids:
            return None
        common = None
        for u in uids:
            s = self.ancestors(u) | {u}
            common = s if common is None else common & s
        common = [c for c in common or () if self.level(c) not in ("Country",)]
        if not common:
            return None
        return max(common, key=lambda c: DEPTH[self.level(c)])
