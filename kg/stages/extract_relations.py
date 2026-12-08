"""Stage extract_relations: tạo node dẫn xuất + relationship theo lớp (L0–L4), KHÔNG dùng LLM.

Input : {work}/04_resolved/entities.jsonl, config/relation_rules.yaml, config/ontology.yaml, danh mục ĐVHC
Output: {work}/05_graph/nodes.jsonl          mọi node: dữ liệu (origin=data) + dẫn xuất (derived) + tham chiếu (stub)
        {work}/05_graph/relationships.jsonl  {id, type, source, target, props, method, rule, confidence, provenance, run_id, evidence,
                                              source_entity_id, valid_from, valid_to}
        {work}/05_graph/residual_l5.jsonl    entity còn thiếu quan hệ mà câu hỏi `must` cần (ứng viên cho L5)

Các lớp:
  L0  taxonomy  -> Category, instance_of, subcategory_of
  L1  luật trên tên -> located_in / held_in / affected / applies_to, edition_of, sub_event_of, inaugurates,
      commemorates, responds_to, presents_award, organized_by, based_at, part_of (đơn vị con), received_award (tách entity)
  L2  bảng tra trong config -> broadcast_by (kênh -> đài)
  L3  danh mục đơn vị hành chính -> cây Location, merged_into (sáp nhập 2025)
  L4  suy luận luật -> cấp trên–cấp dưới theo địa bàn, node chuỗi, chiến dịch -> chiến tranh theo năm
Mọi cạnh được kiểm tra Source/Target theo ontology trước khi ghi (bị loại -> đếm vào rejected_by_ontology).
"""
import hashlib
import re
from collections import Counter, defaultdict

from kg.common import iter_records, load_yaml, write_jsonl
from kg.gazetteer import Gazetteer, core_name
from kg.ontology import Ontology
from kg.stages.resolve import KeyMaker
from kg.text import YEAR, apply_replacements, hist_years, norm, parentheticals, single_year, strip_paren, to_int

WORD_NUM = {"nhất": 1, "hai": 2, "ba": 3}
# từ chung của tên sự kiện: phần chênh lệch chỉ gồm các từ này -> hai tên là biến thể của nhau
GENERIC_EVENT_WORDS = {"trận", "chiến", "dịch", "lễ", "hội", "cuộc", "sự", "kiện", "tại", "ở", "năm", "lần", "thứ", "kỳ",
                       "của", "và", "các", "tháng", "đợt", "chương", "trình", "the", "vn"}
# số đứng sau các từ này không phải số kỳ ("Quận 1", "lớp 10", "bão số 3")
NUM_BLOCK = {"quận", "phường", "lớp", "số", "khu", "tổ", "đội", "đoàn", "bão", "cơn", "khối", "ngõ", "đường", "cầu", "u"}


def _h(*parts):
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


class Graph:
    def __init__(self, onto, km):
        self.onto, self.km = onto, km
        self.nodes, self.rels = {}, {}
        self.idx = defaultdict(lambda: defaultdict(set))      # node_type -> key -> ids
        self.idx2 = defaultdict(lambda: defaultdict(set))     # khóa bỏ "tỉnh/thành phố" (tra cứu dự phòng)
        self.stats = Counter()

    @staticmethod
    def loose(k):
        return re.sub(r"\b(tỉnh|thành phố)\s+", "", k)

    # -------------------------------------------------------------- nodes
    def add_node(self, nid, node_type, subtype, name, origin, aliases=(), props=None, **extra):
        if nid in self.nodes:
            return nid
        n = {"id": nid, "node_type": node_type, "subtype": subtype, "name": name,
             "aliases": sorted(set(a for a in aliases if a and a != name)), "props": dict(props or {}),
             "origin": origin}
        n.update(extra)
        self.nodes[nid] = n
        if node_type not in ("Location", "Category"):
            for nm in [name] + n["aliases"]:
                k = self.km.key(nm, subtype)
                if k:
                    self.idx[node_type][k].add(nid)
                    self.idx2[node_type][self.loose(k)].add(nid)
        self.stats[f"nodes_{origin}"] += 1
        return nid

    def find(self, node_type, name, subtype=None, prefer_subtype=None, loose=True):
        k = self.km.key(name, subtype)
        ids = self.idx[node_type].get(k, set())
        if not ids and loose:
            ids = self.idx2[node_type].get(self.loose(k), set())
            if len(ids) > 1:
                return None
        if prefer_subtype and len(ids) > 1:
            sub = [i for i in ids if self.nodes[i]["subtype"] == prefer_subtype]
            ids = set(sub) or ids
        return sorted(ids)[0] if len(ids) == 1 else (sorted(ids)[0] if ids and prefer_subtype else None)

    def get_or_create(self, node_type, subtype, name, origin="derived", method="L4", loose=True, **kw):
        found = self.find(node_type, name, subtype, prefer_subtype=subtype, loose=loose)
        if found:
            return found, False
        pref = {"Organization": "org", "Facility": "fac", "Project": "prj", "Event": "evt", "Award": "awd",
                "Person": "per", "Company": "com"}[node_type]
        nid = f"{pref}:{_h(node_type, self.km.key(name, subtype))}"
        self.add_node(nid, node_type, subtype, name, origin, method=method, **kw)
        return nid, True

    # -------------------------------------------------------------- rels
    def add_rel(self, rtype, s, t, method, rule, conf, evidence="", source_entity_id=None, props=None,
                valid_from=None, valid_to=None):
        if s == t or s not in self.nodes or t not in self.nodes:
            self.stats["rejected_invalid_endpoint"] += 1
            return None
        sn, tn = self.nodes[s], self.nodes[t]
        if not self.onto.allows(rtype, sn["node_type"], sn["subtype"], tn["node_type"], tn["subtype"], tn["props"]):
            self.stats["rejected_by_ontology"] += 1
            self.stats[f"rejected_by_ontology:{rtype}:{sn['node_type']}->{tn['node_type']}"] += 1
            return None
        rid = _h(rtype, s, t, str(valid_from), str(valid_to))
        old = self.rels.get(rid)
        if old and old["confidence"] >= conf:
            return rid
        self.rels[rid] = {"id": rid, "type": rtype, "source": s, "target": t, "props": dict(props or {}),
                          "method": method, "rule": rule, "confidence": round(conf, 3), "evidence": evidence,
                          "source_entity_id": source_entity_id, "valid_from": valid_from, "valid_to": valid_to}
        return rid

    def has_out(self, s, rtype):
        return any(r["source"] == s and r["type"] == rtype for r in self._out.get(s, ()))

    def reindex_out(self):
        self._out = defaultdict(list)
        for r in self.rels.values():
            self._out[r["source"]].append(r)


def ngram_lookup(tokens, idx, min_n, exclude_full=True, max_n=12):
    """Cụm từ dài nhất trong `tokens` có trong chỉ mục -> (ids, start, n)."""
    L = len(tokens)
    for n in range(min(max_n, L - (1 if exclude_full else 0)), min_n - 1, -1):
        for i in range(0, L - n + 1):
            ids = idx.get(" ".join(tokens[i:i + n]))
            if ids:
                return ids, i, n
    return None, None, None


def run(ctx):
    rules = load_yaml(ctx.config_path("relation_rules"))
    R = rules["relations"]
    C = R["confidence"]
    onto = Ontology(ctx.config_path("ontology"))
    gaz = Gazetteer(rules["admin"], ctx.base_dir)
    km = KeyMaker(rules.get("resolve", {}), load_yaml(ctx.config_path("cleaning")), gaz)
    G = Graph(onto, km)

    ents = list(iter_records(ctx.work / "04_resolved" / "entities.jsonl"))
    data = [e for e in ents if not e["_kg"].get("reify")]
    reify = [e for e in ents if e["_kg"].get("reify")]
    loc_of = {}

    # ============================================================ data nodes
    for e in data:
        kg = e["_kg"]
        props = dict(kg.get("props") or {})
        if kg["node_type"] == "Event":
            y = single_year(kg["name"])
            if y:
                props["year"] = y
        G.add_node(e["id"], kg["node_type"], kg.get("subtype"), kg["name"], "data",
                   aliases=e.get("aliases") or [], props=props,
                   source_ids=[e["id"]] + list(kg.get("merged_ids") or []), paths=kg.get("paths") or [kg["levels"]])
        loc_of[e["id"]] = kg["loc"]

    # ============================================================ L3: Location
    used_units = set()

    def unit_node(uid):
        if uid in G.nodes:
            return uid
        u = gaz.units[uid]
        props = {"admin_level": u["level"], "admin_code": u["codes"], "valid_from": u["valid_from"],
                 "valid_to": u["valid_to"]}
        G.add_node(uid, "Location", u["level"], u["name"], "derived", props=props, method="L3",
                   aliases=gaz.aliases.get(uid, []))
        return uid

    inc = rules["admin"].get("include", {})
    for uid, u in gaz.units.items():
        if u["level"] == "Country" or inc.get(u["level"]) == "all":
            unit_node(uid)

    def use_unit(uid):
        used_units.add(uid)
        unit_node(uid)
        for a in gaz.ancestors(uid):
            unit_node(a)
        return uid

    def loc_conf(conf_map, uid):
        return C["L1_prefixed"] if conf_map.get(uid) else C["L1_bare"]

    # ============================================================ L0: taxonomy
    for e in data:
        for path in G.nodes[e["id"]]["paths"]:
            parent = None
            for i, name in enumerate(path):
                cid = "cat:" + _h(*path[:i + 1])
                if cid not in G.nodes:
                    G.add_node(cid, "Category", None, name, "derived", props={"level": i + 1, "path": " › ".join(path[:i + 1])},
                               method="L0")
                    if parent:
                        G.add_rel("subcategory_of", cid, parent, "L0", "taxonomy_path", C["L0"])
                parent = cid
            if parent:
                G.add_rel("instance_of", e["id"], parent, "L0", "taxonomy_leaf", C["L0"])

    # ============================================================ L1: địa danh trong tên
    loc_rel = R["location_relation"]
    COUNTRY = "loc:VN"
    country_as_scope = R.get("country_mention", "scope") == "scope"
    for e in data:
        n = G.nodes[e["id"]]
        rtype = loc_rel.get(f"{n['node_type']}:{n['subtype']}") or loc_rel.get(n["node_type"])
        lo = loc_of[e["id"]]
        deep = lo["deepest"]
        if not rtype or not deep:
            continue
        conf_map = lo["confirmed"]
        if deep == [COUNTRY] and country_as_scope:
            n.setdefault("props", {})["scope"] = "national"
            G.stats["country_mention_as_scope"] += 1
            continue
        if onto.rels[rtype].get("max_per_source") == 1:
            if len(deep) == 1:
                tgt, c = deep[0], loc_conf(conf_map, deep[0])
            else:
                tgt, c = gaz.lca(deep), C["L1_bare"] - 0.1
                if not tgt:
                    G.stats["location_ambiguous"] += 1
                    continue
            G.add_rel(rtype, e["id"], use_unit(tgt), "L1", "location_in_name", c, evidence=n["name"])
        else:
            for u in deep[:5]:
                G.add_rel(rtype, e["id"], use_unit(u), "L1", "location_in_name", loc_conf(conf_map, u),
                          evidence=n["name"])

    def locate_derived(nid, text, rule):
        conf_map, deep = gaz.resolve(text)
        if deep == [COUNTRY] and country_as_scope:
            G.nodes[nid].setdefault("props", {})["scope"] = "national"
            return
        if len(deep) == 1:
            G.add_rel("located_in", nid, use_unit(deep[0]), "L1", rule, loc_conf(conf_map, deep[0]), evidence=text)

    # ============================================================ L1: tách entity "X Anh hùng ..."
    reif = onto.reification.get("award_conferral", {})
    award_by_leaf = reif.get("award_by_leaf", {})
    admin_prefix = re.compile(r"^(xã|phường|thị trấn|huyện|quận|thị xã|thành phố|tỉnh)\s", re.I)
    prefix_level = {"xã": "Commune", "phường": "Commune", "thị trấn": "Commune", "huyện": "District", "quận": "District",
                    "thị xã": "District", "thành phố": None, "tỉnh": "Province"}
    for e in reify:
        kg = e["_kg"]
        name = kg["name"]
        award_name = award_by_leaf.get(kg["levels"][-1])
        if re.search(r"lao động", name, re.I):
            award_name = "Danh hiệu Anh hùng Lao động"
        award = G.find("Award", award_name) if award_name else None
        if not award:
            G.stats["reify_award_missing"] += 1
            continue
        subj = re.sub(r"\([^()]*anh hùng[^()]*\)", " ", name, flags=re.I)
        subj = re.sub(r"\s+(anh hùng|AHLLVTND).*$", "", subj, flags=re.I)
        subj = re.sub(r"\s+[-–]\s+[^()]*$", "", subj).strip()
        core = strip_paren(subj)
        sid = None
        m = admin_prefix.match(core)
        if m:
            want = prefix_level[m.group(1).lower()]
            conf_map, deep = gaz.resolve(subj)
            for u in list(conf_map):
                if (want is None or gaz.level(u) == want) and norm(core_name(gaz.units[u]["name"])) == norm(core_name(core)):
                    sid = use_unit(u)
                    break
            if sid is None and deep and (want is None or gaz.level(deep[0]) == want):
                sid = use_unit(deep[0])
        if sid is None:
            sid, created = G.get_or_create("Organization", "Collective", core, method="L1",
                                           aliases=[name], needs_review=True)
            if created:
                locate_derived(sid, subj, "location_in_name")
        G.nodes[sid].setdefault("source_ids", []).append(e["id"])
        G.add_rel("received_award", sid, award, "L1", "reify_award_conferral", C["L1_prefixed"], evidence=name,
                  source_entity_id=e["id"])
        G.stats["reified"] += 1

    # ============================================================ L4: cấp trên – cấp dưới theo địa bàn
    hier = R.get("hierarchy", [])

    def natural(uid):
        u = gaz.units[uid]
        nm = u["name"]
        for p in ("Thành phố", "Tỉnh", "Huyện", "Quận", "Thị xã", "Xã", "Phường", "Thị trấn", "Đặc khu"):
            if nm.startswith(p + " "):
                return p.lower() + nm[len(p):]
        return nm

    def parse_agency(name):
        """'Công an huyện Cam Lộ' -> (rule, level, unit_id) nếu phần sau tiền tố là đúng một đơn vị hành chính."""
        full = apply_replacements(norm(name), km.repl)
        for rule in hier:
            for lv, stem in rule["stems"].items():
                st = apply_replacements(norm(stem), km.repl)
                if not full.startswith(st + " "):
                    continue
                rest = full[len(st):].strip()
                ms = gaz.mentions(rest)
                ntok = len(re.findall(r"\w+", strip_paren(rest)))
                if not ms or ms[0][0] != 0 or not ms[0][3] or ms[0][1] != ntok:
                    continue
                conf_map, deep = gaz.resolve(rest)
                cands = [u for u in conf_map if u in ms[0][2]]
                if len(cands) != 1:
                    continue
                u = cands[0]
                L = gaz.level(u)
                if lv != "all" and lv != L:
                    continue
                if rule.get("levels") and L not in rule["levels"]:
                    continue
                return rule, L, u
        return None

    def stem_for(rule, level):
        return rule["stems"].get(level) or rule["stems"].get("all")

    def province_of(uid):
        if gaz.level(uid) == "Province":
            return uid
        ps = [a for a in gaz.ancestors(uid) if gaz.level(a) == "Province"]
        return sorted(ps)[0] if ps else None

    done_hier = set()
    unit_loc = defaultdict(set)          # node derived -> đơn vị hành chính đã gán (để kiểm tra trùng tên khác nơi)
    core_count = Counter(core_name(u["name"]) for u in gaz.units.values() if u["level"] in ("District", "Commune"))

    def short(uid):
        return strip_paren(gaz.units[uid]["name"]).split(" ", 1)[-1] if gaz.level(uid) != "Country" else gaz.units[uid]["name"]

    def compatible(nid, u):
        units = set(unit_loc.get(nid, ())) | set((loc_of.get(nid) or {}).get("deepest") or [])
        if not units:
            return core_count[core_name(gaz.units[u]["name"])] <= 1
        return any(v == u or v in gaz.context_ancestors(u) for v in units)

    def get_or_create_at(node_type, subtype, name, u, method="L4"):
        """get_or_create nhưng chỉ dùng lại node cùng tên khi địa bàn tương thích với đơn vị u;
        tên trùng ở nơi khác (vd "huyện Châu Thành" có ở nhiều tỉnh) -> tạo node "<tên> <tỉnh>"."""
        k = km.key(name, subtype)
        exact = G.idx[node_type].get(k, set())
        ok = sorted(i for i in exact | G.idx2[node_type].get(G.loose(k), set()) if compatible(i, u))
        if ok:
            return ok[0], False
        prov = province_of(u)
        if exact and prov and norm(natural(prov)) not in norm(name):
            name = f"{name} {natural(prov)}"      # không dùng ngoặc: khóa so khớp bỏ phần trong ngoặc
        pid, created = G.get_or_create(node_type, subtype, name, method=method, loose=False)
        if created:
            unit_loc[pid].add(u)
        return pid, created

    def hierarchy(nid):
        if nid in done_hier:
            return
        done_hier.add(nid)
        p = parse_agency(G.nodes[nid]["name"])
        if not p:
            return
        rule, L, u = p
        rel = rule.get("relation", "part_of")
        if L == "Province":
            pid, created = G.get_or_create("Organization", rule.get("subtype"), rule["national"], method="L4")
        else:
            parents = [x for x in gaz.units[u]["parents"] if gaz.level(x) in ("District", "Province")]
            if not parents:
                return
            pu = sorted(parents, key=lambda x: gaz.level(x) != "District")[0]
            stem = stem_for(rule, gaz.level(pu))
            if not stem:
                return
            sub = rule.get("subtype") if gaz.level(pu) == "Province" else rule.get("child_subtype", rule.get("subtype"))
            pid, created = get_or_create_at("Organization", sub, f"{stem} {natural(pu)}", pu)
            if created:
                G.add_rel("located_in", pid, use_unit(pu), "L4", "agency_hierarchy", C["L4"])
        G.add_rel(rel, nid, pid, "L4", "agency_hierarchy", C["L4"], evidence=G.nodes[nid]["name"])
        hierarchy(pid)

    for nid in [n for n, v in list(G.nodes.items()) if v["node_type"] == "Organization"]:
        hierarchy(nid)

    # ============================================================ L1: đơn vị con "<từ đơn vị> ... <tổ chức cha>"
    unit_words = sorted({norm(w) for w in R.get("unit_words", [])}, key=len, reverse=True)
    min_parent = R.get("min_parent_tokens", 3)
    G.reindex_out()
    org_idx = G.idx["Organization"]
    fac_heads = sorted(((norm(h).split(), sub) for h, sub in (R.get("parent_facility_heads") or {}).items()),
                       key=lambda x: -len(x[0]))

    def pure_place(text):
        ntok = len(re.findall(r"\w+", norm(text)))
        covered = sum(m[1] - m[0] for m in gaz.mentions(text) if m[2])
        return ntok > 0 and covered >= ntok

    def site_parent(text, origin_name):
        """Phần cha dạng "<đầu từ công trình> <Tên Riêng>" chưa có node -> tạo Facility derived."""
        words = text.split()
        lw = [norm(w) for w in words]
        for hw, sub in fac_heads:
            if lw[:len(hw)] != hw:
                continue
            rest = words[len(hw):]
            if not rest or not all(w[:1].isupper() or w[:1].isdigit() for w in rest) or len(words) < 3:
                return None
            pname = text[0].upper() + text[1:]
            pid = find_any(pname, ("Facility",))
            if not pid:
                pid, created = G.get_or_create("Facility", sub, pname, method="L1")
                if created:
                    locate_derived(pid, origin_name, "location_in_name")
            return pid
        return None

    def find_any(text, types=("Organization", "Facility", "Project")):
        for nt in types:
            pid = G.find(nt, text)
            if pid:
                return pid
        return None

    def rel_for(child, parent):
        c, p = G.nodes[child], G.nodes[parent]
        for rel in ("part_of", "operated_by", "based_at"):
            if onto.allows(rel, c["node_type"], c["subtype"], p["node_type"], p["subtype"]):
                return rel
        return None

    def link_parent(nid, pid, method, rule, conf):
        if not pid or pid == nid:
            return False
        rel = rel_for(nid, pid)
        if not rel:
            return False
        return bool(G.add_rel(rel, nid, pid, method, rule, conf, evidence=G.nodes[nid]["name"]))

    templates = [(re.compile(t["match"]), t) for t in R.get("parent_templates", [])]
    branch_rx = re.compile(r"^(?P<parent>.+?)\s+(?:cơ sở|chi nhánh|CS)\s*\d+\b", re.I)
    ingo_rx = re.compile(r"^(?:Tổ chức\s+)?(?P<parent>.+?)\s+(?:tại\s+)?Việt Nam$")
    for nid in [n for n, v in list(G.nodes.items()) if v["node_type"] in ("Organization", "Facility") and v["origin"] == "data"]:
        node = G.nodes[nid]
        if G.has_out(nid, "part_of") or G.has_out(nid, "operated_by") or G.has_out(nid, "member_of"):
            continue
        name = node["name"]
        nn = norm(name)
        base = strip_paren(name)
        done = False
        # (a) "<từ đơn vị> ... <tổ chức cha>"
        if any(nn.startswith(w + " ") for w in unit_words):
            words = re.findall(r"\w+|&", base)
            for k in range(2, len(words) - min_parent + 1):       # >= 2 từ riêng của đơn vị con
                suffix = " ".join(words[k:])
                if pure_place(suffix):
                    break
                pid = find_any(suffix)
                if not pid and parse_agency(suffix):
                    rule = parse_agency(suffix)[0]
                    pid, created = G.get_or_create("Organization", rule.get("child_subtype", rule.get("subtype")),
                                                   suffix, method="L4")
                    if created:
                        locate_derived(pid, suffix, "location_in_name")
                        hierarchy(pid)
                if not pid:
                    pid = site_parent(suffix, name)
                if pid and pid != nid:
                    done = link_parent(nid, pid, "L1", "unit_of_parent", C["L1"])
                    break
        # (b) "X cơ sở 2" / "X chi nhánh 1"
        if not done:
            m = branch_rx.match(name)
            if m and len(m.group("parent").split()) >= 2:
                pid = find_any(m.group("parent"))
                if not pid:                                    # "X cơ sở 4 (Hà Nội)" -> "X Hà Nội"
                    for u in loc_of.get(nid, {}).get("deepest") or []:
                        for uu in {u, province_of(u)} - {None}:
                            nm_u = gaz.units[uu]["name"]
                            for variant in (natural(uu), core_name(nm_u).title(), nm_u):
                                pid = pid or find_any(f"{m.group('parent')} {variant}")
                done = link_parent(nid, pid, "L1", "branch_of", C["L1"])
        # (c) "X - Y", "X — Y", "X (Y)": một vế là tổ chức/cơ sở cha
        if not done:
            parts = re.split(r"\s[-–—]\s", base)
            cands = re.findall(r"\(([^()]+)\)", name) + parts[1:] + (parts[:1] if len(parts) > 1 else [])
            for ptxt in cands:
                if pure_place(ptxt):
                    continue
                if len(ptxt.split()) >= min_parent or (ptxt in parts and len(ptxt.split()) >= 2):
                    pid = find_any(ptxt) or site_parent(ptxt.strip(), name)
                    if pid and pid != nid:
                        done = link_parent(nid, pid, "L1", "unit_of_parent", C["L1"])
                        if done:
                            break
        # (d) văn phòng INGO tại Việt Nam -> tổ chức mẹ
        if not done and node["subtype"] == "InternationalOrganization":
            m = ingo_rx.match(base)
            if m and len(m.group("parent").split()) >= 1 and norm(m.group("parent")) not in ("", "việt"):
                pid, _ = G.get_or_create("Organization", "InternationalOrganization", m.group("parent"), method="L1")
                done = link_parent(nid, pid, "L1", "ingo_country_office", C["L1"])
        # (e) mẫu theo địa bàn: Sở -> UBND tỉnh; THPT -> Sở GD&ĐT; đơn vị cấp huyện -> UBND huyện
        if not done:
            deep = loc_of.get(nid, {}).get("deepest") or []
            for rx, t in templates:
                if not rx.search(name) or len(deep) != 1 or not deep[0].startswith("loc:"):
                    continue
                u = deep[0]
                if t["scope"] == "Province" and gaz.level(u) != "Province":
                    continue
                if t["scope"] == "District":
                    if gaz.level(u) == "Commune":
                        ds = [p for p in gaz.units[u]["parents"] if gaz.level(p) == "District"]
                        u = ds[0] if ds else None
                    if not u or gaz.level(u) != "District":
                        continue
                prov = province_of(u)
                if not prov:
                    continue
                pname = t["parent"].format(unit=natural(u), province=natural(prov))
                pid, created = get_or_create_at("Organization", t.get("subtype", "GovernmentAgency"), pname,
                                                u if t["scope"] != "ProvinceOf" else prov)
                if created:
                    G.add_rel("located_in", pid, use_unit(u if t["scope"] != "ProvinceOf" else prov), "L4",
                              "parent_template", C["L4"])
                    hierarchy(pid)
                done = link_parent(nid, pid, "L4", f"template:{t['name']}", C["L4"])
                break

    # ============================================================ Event: edition_of (+ node chuỗi L4)
    markers = [re.compile(m) for m in R.get("edition_markers", [])]
    events = [n for n in G.nodes.values() if n["node_type"] == "Event" and n["origin"] == "data"]
    series_idx = defaultdict(list)
    for n in events:
        if n["props"].get("is_series"):
            series_idx[km.key(strip_paren(n["name"]))].append(n["id"])

    def edition_parts(name):
        base = strip_paren(name)
        num, hit = None, False
        for rx in markers:
            for m in rx.finditer(base):
                hit = True
                g = m.groupdict().get("num")
                if g and num is None:
                    num = WORD_NUM.get(g.lower()) or to_int(g)
            base = rx.sub(" ", base)
        base = re.sub(r"\s+", " ", base).strip(" -–—,:")
        base = re.sub(r"(\s+(năm|tháng|đợt|lần|kỳ|khóa|mùa|số|thứ|phần))+$", "", base, flags=re.I)
        if not hit:
            m = re.match(r"^(.*\S)\s+(\d{1,3})$", base)
            if m and len(m.group(1).split()) >= 2 and norm(m.group(1).split()[-1]) not in NUM_BLOCK:
                base, num, hit = m.group(1), int(m.group(2)), True
        return (base, num) if hit else (None, None)

    pending = defaultdict(list)
    for n in events:
        if n["props"].get("is_series"):
            continue
        base, num = edition_parts(n["name"])
        if not base:
            continue
        k = km.key(base)
        if len(k.split()) < 2:
            continue
        if num:
            n["props"]["edition_number"] = num
        sids = series_idx.get(k)
        if sids:
            same = [s for s in sids if G.nodes[s]["subtype"] == n["subtype"]]
            sid = sorted(same or sids)[0]
            G.add_rel("edition_of", n["id"], sid, "L1", "edition_marker", C["L1"], evidence=n["name"],
                      props={k2: v for k2, v in (("year", n["props"].get("year")), ("edition_number", num)) if v})
        else:
            pending[k].append((n, base))
    min_ed = R.get("derive_series_min_editions", 2)
    for k, items in pending.items():
        if len(items) < min_ed:
            continue
        sub = Counter(n["subtype"] for n, _ in items).most_common(1)[0][0]
        name = Counter(b for _, b in items).most_common(1)[0][0]
        if not any(w[:1].isupper() or w[:1].isdigit() for w in name.split()[1:]):
            G.stats["derived_series_skipped_generic"] += 1      # vd "Lễ phong tặng": tên chung, không phải một chuỗi
            continue
        sid, _ = G.get_or_create("Event", sub, name, method="L4", props={"is_series": True})
        G.nodes[sid]["props"]["is_series"] = True
        series_idx[k].append(sid)
        for n, _ in items:
            G.add_rel("edition_of", n["id"], sid, "L4", "derived_series", C["L4"], evidence=n["name"],
                      props={k2: v for k2, v in (("year", n["props"].get("year")),
                                                 ("edition_number", n["props"].get("edition_number"))) if v})

    # ============================================================ Event: sub_event_of
    G.reindex_out()
    se = R.get("sub_event", {})
    seps = se.get("separators", [])
    is_series = lambda i: bool((G.nodes[i].get("props") or {}).get("is_series"))
    # 2 chỉ mục: sự kiện thường (cha của sub_event_of) và chuỗi (cha của chuỗi lồng nhau -> edition_of).
    # Tách riêng để tên chuỗi dài hơn ("Môn Bóng đá nữ SEA Games") không che mất sự kiện cha thật ("SEA Games 31").
    parent_idx, series_idx = defaultdict(set), defaultdict(set)
    for n in G.nodes.values():
        if n["node_type"] != "Event":
            continue
        base = strip_paren(n["name"])
        ws = base.split()
        proper = any(w[:1].isupper() or any(c.isdigit() for c in w) for w in ws[1:])
        k = km.key(base)
        if len(k.split()) >= se.get("parent_min_tokens", 2) and proper:
            (series_idx if is_series(n["id"]) else parent_idx)[k].add(n["id"])
    edition_target = {r["source"]: r["target"] for r in G.rels.values() if r["type"] == "edition_of"}

    nested_prefix = set(se.get("nested_series_prefix_words", []))

    def parent_in_name(n, idx, nested=False):
        base = strip_paren(n["name"])
        toks = km.key(base).split()
        ids, i, ln = ngram_lookup(toks, idx, se.get("parent_min_tokens", 2))
        if not ids or len(ids) != 1:
            return None
        pid = next(iter(ids))
        if pid == n["id"] or edition_target.get(n["id"]) == pid:
            return None
        if nested and (G.nodes[pid]["subtype"] != n["subtype"] or any(t not in nested_prefix for t in toks[:i])):
            return None
        # phần còn lại sau khi bỏ tên sự kiện cha: nếu chỉ là từ chung / địa danh / năm -> là biến thể tên, không phải sự kiện con
        rest = " ".join(toks[:i] + toks[i + ln:])
        rest_words = [w for w in rest.split() if w not in GENERIC_EVENT_WORDS and not w.isdigit()]
        if not rest_words or not [w for w in rest_words if w not in set(re.findall(r"\w+", " ".join(
                norm(gaz.units[u]["name"]) for u in gaz.resolve(rest)[0])))]:
            return None
        if i > 0 and ln < 3:
            return None       # tên cha ngắn nằm giữa tên (vd tên người "Đông Nhi" trong "Tiệc cưới Đông Nhi ...")
        if i == 0:
            # tên con bắt đầu bằng tên cha: phải có dấu phân cách ngay sau, và phần sau không chỉ là địa danh
            pname = norm(strip_paren(G.nodes[pid]["name"]))
            after = next((norm(base)[len(pname) + len(s):] for s in seps if norm(base).startswith(pname + s)), None)
            if after is None:
                return None
            after_orig = base[len(base) - len(after):].strip()
            if not after_orig[:1].isupper() and not after_orig[:1].isdigit():
                return None   # phần sau là mô tả ("- lần đầu góp mặt") -> cùng sự kiện, không phải sự kiện con
            if pname.endswith("việt nam") and len(after.split()) <= 4:
                return None   # tên song phương "Diễn đàn Doanh nghiệp Việt Nam - Indonesia"
            ac, _ = gaz.resolve(after)
            if ac and len(re.findall(r"\w+", after)) <= sum(len(re.findall(r"\w+", gaz.units[u]["name"])) for u in ac):
                return None
        return pid

    for n in events:
        if not G.has_out(n["id"], "sub_event_of"):
            pid = parent_in_name(n, parent_idx)
            if pid:
                G.add_rel("sub_event_of", n["id"], pid, "L1", "parent_event_in_name", C["L1"] - 0.05, evidence=n["name"])
        # sự kiện đơn lẻ thuộc chuỗi là việc của bước edition_of; ở đây chỉ nối chuỗi con -> chuỗi cha
        if is_series(n["id"]) and not G.has_out(n["id"], "edition_of"):
            pid = parent_in_name(n, series_idx, nested=True)
            if pid:
                G.add_rel("edition_of", n["id"], pid, "L1", "nested_series_in_name", C["L1"] - 0.05, evidence=n["name"])

    # trận đánh -> chiến dịch (Trận ... X -> Chiến dịch X)
    G.reindex_out()
    cp = norm(se.get("battle_campaign_prefix", "Chiến dịch"))
    camp = {}
    for n in G.nodes.values():
        if n["node_type"] == "Event" and n["subtype"] == "MilitaryCampaign":
            k = km.key(strip_paren(n["name"]), "MilitaryCampaign")
            if k.startswith(cp + " "):
                x = k[len(cp) + 1:]
                if len(x.split()) >= 2:
                    camp.setdefault(x, n["id"])
    for n in events:
        if n["subtype"] != "Battle" or G.has_out(n["id"], "sub_event_of"):
            continue
        toks = re.findall(r"\w+", norm(n["name"]))
        ids, _, _ = ngram_lookup(toks, {k: {v} for k, v in camp.items()}, 2, exclude_full=False)
        if not ids:
            continue
        pid = next(iter(ids))
        yb, yc = hist_years(n["name"]), hist_years(G.nodes[pid]["name"] + " " + " ".join(G.nodes[pid]["aliases"]))
        if yb and yc and min(abs(int(a) - int(b)) for a in yb for b in yc) > 2:
            continue
        G.add_rel("sub_event_of", n["id"], pid, "L1", "battle_in_campaign", C["L1"], evidence=n["name"])

    # chiến dịch / trận / khởi nghĩa -> chiến tranh theo khoảng năm (L4)
    G.reindex_out()
    wars = []
    war_name = re.compile(se.get("war_name_regex", ".*"), re.I)    # node War thật sự (loại phong trào bị xếp nhầm loại War)
    for n in G.nodes.values():
        if n["node_type"] == "Event" and n["subtype"] in se.get("war_subtypes", ["War"]):
            ys = sorted(int(y) for y in hist_years(n["name"]))
            if len(ys) >= 2 and war_name.search(norm(n["name"])):
                wars.append((ys[0], ys[-1], n["id"]))
    for n in events:
        if n["subtype"] not in se.get("war_children", []) or G.has_out(n["id"], "sub_event_of"):
            continue
        ys = sorted(int(y) for y in hist_years(n["name"] + " " + " ".join(n["aliases"])))
        if not ys:
            continue
        y = ys[0]
        cands = [(b - a, w) for a, b, w in wars if a <= y <= b]
        if not cands:
            continue
        cands.sort()
        if len(cands) > 1 and cands[0][0] == cands[1][0]:
            continue
        G.add_rel("sub_event_of", n["id"], cands[0][1], "L4", "within_war_years", C["L4"], evidence=f"{n['name']} ({y})")

    # ============================================================ Event: inaugurates
    ig = R.get("inaugurate", {})
    ig_rx = re.compile(ig["pattern"])
    fwords = sorted(ig.get("facility_words", {}).items(), key=lambda x: -len(x[0]))
    iwords = sorted(ig.get("infrastructure_words", []), key=len, reverse=True)
    for n in events:
        if n["subtype"] != "Ceremony":
            continue
        m = ig_rx.match(strip_paren(n["name"]))
        if not m:
            continue
        verb = m.group("verb").lower()
        target = re.sub(r"\b(1\d{3}|20\d{2})\b", " ", m.group("target"))
        target = re.sub(r"\s+", " ", target).strip(" -–,")
        if len(target.split()) < 2:
            continue
        target = target[0].upper() + target[1:]
        tid = G.find("Facility", target) or G.find("Project", target)
        if not tid:
            ft = next((sub for w, sub in fwords if norm(target).startswith(norm(w) + " ")), None)
            if ft:
                tid, created = G.get_or_create("Facility", ft, target, method="L1")
            else:
                sub = "Infrastructure" if any(norm(target).startswith(norm(w) + " ") for w in iwords) else "Building"
                tid, created = G.get_or_create("Project", sub, target, method="L1")
            if created:
                locate_derived(tid, n["name"], "location_in_name")
        stage = ig.get("stage", {}).get(verb, "completion")
        G.add_rel("inaugurates", n["id"], tid, "L1", "inauguration_name", C["L1"], evidence=n["name"],
                  props={"stage": stage})

    # ============================================================ Event: commemorates
    cm = R.get("commemorate", {})
    cm_rx = re.compile(cm["pattern"])
    strip_w = sorted(cm.get("strip_words", []), key=len, reverse=True)
    for n in events:
        m = cm_rx.match(strip_paren(n["name"]))
        if not m:
            continue
        tgt = m.group("target")
        tgt = re.sub(r"\b(1\d{3}|20\d{2})\b|\(\s*\d{1,2}/\d{1,2}\s*\)|\b\d{1,2}/\d{1,2}\b", " ", tgt)
        for w in strip_w:
            tgt = re.sub(rf"(^|\s){re.escape(w)}(\s|$)", " ", tgt)
        tgt = re.sub(r"\s+", " ", tgt).strip(" -–,")
        if len(tgt.split()) < 1:
            continue
        tid = None
        for pre in cm.get("event_prefixes", [""]):
            for st in ("MilitaryCampaign", "Battle", "War", "Uprising", None):
                tid = G.find("Event", pre + tgt, st)
                if tid and tid != n["id"]:
                    break
                tid = None
            if tid:
                break
        if tid:
            G.add_rel("commemorates", n["id"], tid, "L1", "commemoration_name", C["L1"], evidence=n["name"])
            continue
        ws = tgt.split()
        if re.search(r"giỗ", n["name"], re.I) and 2 <= len(ws) <= cm.get("person_max_tokens", 4) \
                and all(w[:1].isupper() for w in ws) and not any(b in ws for b in cm.get("person_block", [])):
            pid, _ = G.get_or_create("Person", None, tgt, origin="stub", method="L1")
            G.add_rel("commemorates", n["id"], pid, "L1", "commemoration_person", C["L1"] - 0.1, evidence=n["name"])

    # ============================================================ Event: responds_to
    rs = R.get("responds_to", {})
    tgt_nodes = [n for n in G.nodes.values() if n["node_type"] == "Event" and n["subtype"] in rs.get("targets", [])]
    gram = defaultdict(set)
    for t in tgt_nodes:
        tk = re.findall(r"\w+", norm(t["name"]))
        for a in range(len(tk)):
            for b in range(a + 1, min(len(tk), a + 4) + 1):
                gram[" ".join(tk[a:b])].add(t["id"])
    cues = sorted((norm(c) for c in rs.get("cues", [])), key=len, reverse=True)
    max_t = rs.get("max_targets", 3)

    def core_tokens(name):        # tên đích bỏ ngoặc và năm, để chọn đích trùng khớp nhất
        return [w for w in re.findall(r"\w+", norm(strip_paren(name))) if not YEAR.fullmatch(w)]

    def respond_target(text, ys):
        """Tìm cue (bão, lũ, phản đối...) + tên riêng phía sau, tra node thảm họa/dịch bệnh có cụm đó."""
        tk = re.findall(r"\w+", norm(text))
        otk = re.findall(r"\w+", text)                 # chữ gốc (giữ hoa/thường), cùng cách tách
        for ci in range(len(tk)):
            for cue in cues:
                cw = cue.split()
                if tk[ci:ci + len(cw)] != cw:
                    continue
                rest = tk[ci + len(cw):]
                orest = otk[ci + len(cw):] if len(otk) == len(tk) else rest
                keep_cue = cue not in ("phản đối", "chống")
                for ln in range(min(3, len(rest)), 0, -1):
                    phrase = " ".join((cw if keep_cue else []) + rest[:ln])
                    if len(phrase.split()) < 2 and len(phrase) < 5:
                        continue
                    if not any(w[:1].isupper() for w in orest[:ln]):     # cần tên riêng (Yagi, Formosa, COVID...)
                        continue
                    ids = gram.get(phrase, set())
                    if ys:
                        dated = {i for i in ids if hist_years(G.nodes[i]["name"]) & ys}
                        ids = dated or {i for i in ids if not hist_years(G.nodes[i]["name"])}
                    exact = {i for i in ids if core_tokens(G.nodes[i]["name"]) == phrase.split()}
                    if exact and len(exact) <= max_t:
                        return exact
                    if 1 <= len(ids) <= max_t:
                        return ids
        return None

    for n in events:
        if n["subtype"] not in rs.get("sources", []):
            continue
        ys = hist_years(n["name"])
        best = None
        for text in [strip_paren(n["name"])] + parentheticals(n["name"]):
            best = respond_target(text, ys)
            if best:
                break
        for tid in sorted(best or ()):
            G.add_rel("responds_to", n["id"], tid, "L1", "response_cue", C["L1"] - 0.05, evidence=n["name"])

    # ============================================================ Event: presents_award
    pa_rx = re.compile(R.get("presents_award", {}).get("pattern", "$^"))
    for n in events:
        m = pa_rx.match(strip_paren(n["name"]))
        if not m:
            continue
        base, _ = edition_parts(m.group("target"))
        tgt = base or m.group("target")
        tid = None
        for cand in (tgt, f"Giải thưởng {tgt}", f"Giải {tgt}", f"Danh hiệu {tgt}"):
            tid = G.find("Award", cand)
            if tid:
                break
        if tid:
            G.add_rel("presents_award", n["id"], tid, "L1", "award_ceremony_name", C["L1"], evidence=n["name"])

    # ============================================================ L2: broadcast_by (kênh -> đài)
    chans = [(re.compile(rx), st) for rx, st in (R.get("channels") or {}).items()]
    for n in events:
        for rx, station in chans:
            if rx.search(n["name"]):
                sid, created = G.get_or_create("Organization", "MediaOrganization", station, method="L2")
                G.add_rel("broadcast_by", n["id"], sid, "L2", "channel_table", 0.85, evidence=n["name"])
                break

    # ============================================================ L1: organized_by / held_in Facility / based_at
    ob = R.get("organized_by", {})
    fac_idx = {k: v for k, v in G.idx["Facility"].items() if len(k.split()) >= 3}
    heads = tuple(sorted({norm(h) for h in ob.get("org_heads", [])}, key=len, reverse=True))

    def is_place(text):
        conf_map, _ = gaz.resolve(text)
        n_loc = sum(len(re.findall(r"\w+", core_name(gaz.units[u]["name"]))) for u in conf_map)
        return conf_map and n_loc + 2 >= len(text.split())

    org3 = {k: v for k, v in org_idx.items()
            if len(k.split()) >= ob.get("min_org_tokens", 3) and k.startswith(heads) and not is_place(k)}
    org_tpl = [(re.compile(t["match"]), t) for t in ob.get("templates", [])]
    for n in events:
        toks = km.key(strip_paren(n["name"])).split()
        done = False
        for rx, t in org_tpl:                                    # mẫu: kỳ thi lớp 10 -> Sở GD&ĐT tỉnh ...
            if not rx.search(n["name"]):
                continue
            deep = loc_of.get(n["id"], {}).get("deepest") or []
            u = deep[0] if len(deep) == 1 and deep[0] in gaz.units else None
            if "{" in t["organizer"] and (not u or gaz.level(u) not in ("Province", "District", "Commune")):
                continue
            prov = province_of(u) if u else None
            oname = t["organizer"].format(unit=natural(u) if u else "", province=natural(prov) if prov else "")
            oid, created = G.get_or_create("Organization", t.get("subtype", "GovernmentAgency"), oname, method="L4")
            if created and u:
                G.add_rel("located_in", oid, use_unit(prov if "{province}" in t["organizer"] else u), "L4",
                          "organizer_template", C["L4"])
                hierarchy(oid)
            done = bool(G.add_rel("organized_by", n["id"], oid, "L4", f"template:{t['name']}", C["L4"],
                                  evidence=n["name"]))
            break
        if not done and n["subtype"] in ob.get("event_subtypes", []):
            ids, _, _ = ngram_lookup(toks, org3, ob.get("min_org_tokens", 3))
            if ids and len(ids) == 1:
                G.add_rel("organized_by", n["id"], next(iter(ids)), "L1", "org_in_event_name",
                          ob.get("confidence", 0.7), evidence=n["name"])
        ids, _, _ = ngram_lookup(toks, fac_idx, 3)
        if ids and len(ids) == 1:
            G.add_rel("held_in", n["id"], next(iter(ids)), "L1", "facility_in_event_name", C["L1"], evidence=n["name"])

    # đền/chùa/đình... và sông/hồ/núi... nhắc trong tên sự kiện -> held_in / affected
    st = R.get("named_places", {})
    site_heads = sorted(((norm(h), sub) for h, sub in (st.get("sites") or {}).items()), key=lambda x: -len(x[0].split()))
    nat_heads = sorted((norm(h) for h in st.get("natural_features") or []), key=lambda x: -len(x.split()))
    block = {norm(b) for b in st.get("block", [])}
    cap_only = {norm(h) for h in st.get("natural_features_capital_only", [])}
    amb_heads = {norm(h) for h in st.get("ambiguous_site_heads", [])}
    amb_after = {norm(h) for h in st.get("ambiguous_single_cap_after", [])}
    for n in events:
        words = strip_paren(n["name"]).split()
        lw = [norm(w) for w in words]
        rtype = "affected" if (loc_rel.get(f"Event:{n['subtype']}") == "affected") else "held_in"
        found = []
        skip_to = 0
        for j in range(len(words)):
            if j < skip_to:
                continue
            for kind, hl in [("site", h) for h in site_heads] + [("nat", (h, None)) for h in nat_heads]:
                h, sub = hl
                hw = h.split()
                if lw[j:j + len(hw)] != hw:
                    continue
                caps = []
                for w in words[j + len(hw):j + len(hw) + 5]:
                    if w[:1].isupper() and w[:1].isalpha():
                        caps.append(w.strip(",;:/"))
                    else:
                        break
                if not caps:
                    continue
                if kind == "nat" and h in cap_only and not words[j][:1].isupper():
                    continue
                if kind == "site" and h in amb_heads:
                    prev = words[j - 1] if j > 0 else ""
                    if prev[:1].isupper():
                        continue      # nằm trong tên riêng / từ ghép: "Gia Đình", "Trần Đình Thọ", "Đồng Tháp"
                    if len(caps) < 2 and lw[j - 1:j] and lw[j - 1] not in amb_after or (len(caps) < 2 and j == 0):
                        continue      # "thành phố Phủ Lý", "Lăng Chủ (tịch)", "cầu Đình Vũ"
                pname = " ".join(words[j:j + len(hw)] + caps)
                pname = pname[0].upper() + pname[1:]
                if norm(pname) in block or norm(" ".join(caps)) in block:
                    continue
                found.append((kind, sub, pname))
                skip_to = j + len(hw) + len(caps)
                break
        for kind, sub, pname in found[:2]:
            if kind == "site":
                pid = find_any(pname, ("Facility",))
                if not pid:
                    pid, created = G.get_or_create("Facility", sub, pname, method="L1")
                    if created:
                        locate_derived(pid, n["name"], "location_in_name")
                G.add_rel("held_in", n["id"], pid, "L1", "site_in_event_name", C["L1"], evidence=n["name"])
            else:
                pid = "loc:F" + _h(norm(pname))
                if pid not in G.nodes:
                    G.add_node(pid, "Location", "NaturalFeature", pname, "derived", method="L1")
                G.add_rel(rtype, n["id"], pid, "L1", "natural_feature_in_name", C["L1"], evidence=n["name"])
    for n in [v for v in G.nodes.values() if v["node_type"] == "Organization" and v["origin"] == "data"]:
        toks = km.key(n["name"]).split()
        ids, _, _ = ngram_lookup(toks, fac_idx, 3)
        if ids and len(ids) == 1:
            G.add_rel("based_at", n["id"], next(iter(ids)), "L1", "facility_in_org_name", C["L1"] - 0.05, evidence=n["name"])

    # ============================================================ L4: lan truyền từ sự kiện con lên sự kiện cha
    # - broadcast_by: chương trình chưa có kênh, mọi bản con (sub_event_of) có kênh chỉ ra MỘT đài -> đài đó
    # - affected: thảm họa chưa có địa bàn -> hợp địa bàn (Location hành chính) của các thảm họa con
    G.reindex_out()
    pg = R.get("propagate", {})
    children, editions = defaultdict(list), defaultdict(list)
    for r in G.rels.values():
        if r["type"] == "sub_event_of":
            children[r["target"]].append(r["source"])
        elif r["type"] == "edition_of":
            editions[r["target"]].append(r["source"])
    for pid in set(children) | set(editions):
        p, kids = G.nodes[pid], children.get(pid, [])
        bkids = kids + editions.get(pid, [])          # kênh: lan từ cả sự kiện con lẫn các kỳ của chuỗi
        if p["subtype"] in pg.get("broadcast_parent_subtypes", ["TVProgram"]) and not G.has_out(pid, "broadcast_by"):
            chans = {r["target"] for k in bkids for r in G._out.get(k, ()) if r["type"] == "broadcast_by"}
            if len(chans) == 1:
                G.add_rel("broadcast_by", pid, next(iter(chans)), "L4", "broadcast_from_sub_events", C["L4"],
                          evidence="; ".join(G.nodes[k]["name"] for k in bkids[:3]))
        if kids and p["subtype"] in pg.get("affected_parent_subtypes", ["Disaster", "Epidemic"]) and not G.has_out(pid, "affected"):
            locs = sorted({r["target"] for k in kids for r in G._out.get(k, ())
                           if r["type"] == "affected" and r["target"].startswith("loc:")
                           and gaz.units.get(r["target"], {}).get("level") in ("Province", "District", "Commune")})
            for lid in locs[:pg.get("affected_max", 10)]:
                G.add_rel("affected", pid, lid, "L4", "affected_from_sub_events", C["L4"],
                          evidence=f"{len(kids)} sự kiện con")

    # ============================================================ L3: cây hành chính (chỉ đơn vị có trong graph)
    for t, s, d, props in gaz.edges:
        if s in G.nodes and d in G.nodes:
            G.add_rel(t, s, d, "L3", "admin_units", C["L3"], evidence="provinces.open-api.vn; NQ 202/2025/QH15",
                      valid_from=props.get("valid_from"), valid_to=props.get("valid_to"))

    # ============================================================ max_per_source (chỉ cạnh hiện hành)
    by_src = defaultdict(list)
    for r in G.rels.values():
        if onto.rels[r["type"]].get("max_per_source") == 1 and not r["valid_to"]:
            by_src[(r["type"], r["source"])].append(r)
    order = {"L3": 0, "L4": 2, "L1": 1, "L2": 1, "L0": 0}
    for (t, s), rs_ in by_src.items():
        if len(rs_) <= 1:
            continue
        rs_.sort(key=lambda r: (-r["confidence"], order.get(r["method"], 9), r["id"]))
        for r in rs_[1:]:
            del G.rels[r["id"]]
            G.stats[f"dropped_max_per_source:{t}"] += 1

    # ============================================================ residual cho L5 + thống kê
    G.reindex_out()
    deg = Counter()
    for r in G.rels.values():
        if r["type"] in ("instance_of", "subcategory_of"):
            continue
        deg[r["source"]] += 1
        deg[r["target"]] += 1
    need = {"Event": ["held_in"], "Organization": ["located_in"], "Facility": ["located_in"]}
    residual = []
    for nid, nd in G.nodes.items():
        if nd["origin"] != "data":
            continue
        miss = [t for t in need.get(nd["node_type"], []) if not G.has_out(nid, t)
                and not (t == "held_in" and G.has_out(nid, "affected"))]
        if miss:
            residual.append({"id": nid, "name": nd["name"], "node_type": nd["node_type"], "subtype": nd["subtype"],
                             "missing": miss})

    dst = ctx.work / "05_graph"
    for nd in G.nodes.values():
        nd.pop("paths", None) if nd["origin"] != "data" else None
    prov = R.get("provenance", {})
    for r in G.rels.values():
        p_ = prov.get(r["method"], r["method"])
        r["provenance"] = f"{p_}:{r['rule']}" if p_ == "inference" else p_
        r["run_id"] = ctx.run_id
    write_jsonl(dst / "nodes.jsonl", sorted(G.nodes.values(), key=lambda n: n["id"]))
    write_jsonl(dst / "relationships.jsonl", sorted(G.rels.values(), key=lambda r: (r["type"], r["source"], r["target"])))
    write_jsonl(dst / "residual_l5.jsonl", residual)

    data_ids = [n for n, v in G.nodes.items() if v["origin"] == "data"]
    connected = sum(1 for n in data_ids if deg[n])
    by_type = Counter(r["type"] for r in G.rels.values())
    by_method = Counter(r["method"] for r in G.rels.values())
    by_type_cov = {}
    for nt in ("Organization", "Facility", "Event", "Award"):
        ids = [n for n in data_ids if G.nodes[n]["node_type"] == nt]
        by_type_cov[nt] = round(100 * sum(1 for n in ids if deg[n]) / max(1, len(ids)), 1)
    return {
        "nodes": len(G.nodes),
        "nodes_by_origin": {k: v for k, v in sorted(Counter(n["origin"] for n in G.nodes.values()).items())},
        "derived_by_type": dict(Counter(n["node_type"] for n in G.nodes.values() if n["origin"] != "data")),
        "relationships": len(G.rels),
        "by_type": dict(by_type.most_common()),
        "by_method": dict(sorted(by_method.items())),
        "data_nodes_with_relation_pct": round(100 * connected / max(1, len(data_ids)), 1),
        "data_nodes_with_relation_pct_by_type": by_type_cov,
        # có cạnh HOẶC có thuộc tính scope (= "Việt Nam" trong tên, xem relations.country_mention)
        "data_nodes_with_relation_or_scope_pct": round(100 * sum(
            1 for n in data_ids if deg[n] or G.nodes[n]["props"].get("scope")) / max(1, len(data_ids)), 1),
        "residual_l5": len(residual),
        "stats": {k: v for k, v in sorted(G.stats.items()) if not k.startswith("nodes_")},
    }
