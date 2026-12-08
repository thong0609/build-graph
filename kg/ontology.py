"""Đọc & kiểm tra tính nhất quán của ontology (config/ontology.yaml) và node_type_mapping.

  python -m kg.ontology                       # kiểm tra với config mặc định
  python -m kg.ontology --ontology X --mapping Y
"""
import argparse
import sys
from pathlib import Path

from kg.common import load_yaml


class Ontology:
    def __init__(self, path):
        self.path = Path(path)
        self.raw = load_yaml(path)
        self.node_types = self.raw.get("node_types", {})
        self.excluded = self.raw.get("excluded", {})
        self.rels = self.raw.get("relationship_types", {})
        self.reification = self.raw.get("reification", {})
        # Nếu relationship khai báo `pairs`, suy ra source/target là hợp của các cặp (để tài liệu & tra cứu)
        for r in self.rels.values():
            if r.get("pairs"):
                r.setdefault("source", list(dict.fromkeys(p[0] for p in r["pairs"])))
                r.setdefault("target", list(dict.fromkeys(p[1] for p in r["pairs"])))

    def pairs(self, name):
        """Các cặp (source_spec, target_spec) hợp lệ của relationship."""
        r = self.rels[name]
        if r.get("pairs"):
            return [tuple(p) for p in r["pairs"]]
        return [(s, t) for s in r["source"] for t in r["target"]]

    def _spec_ok(self, spec, node_type, subtype):
        t, s = self.parse_type(spec)
        return t == node_type and (s is None or s == subtype)

    def allows(self, name, s_type, s_sub, t_type, t_sub, target_props=None):
        """Relationship `name` có cho phép (source -> target) này không (gồm cả target_where)."""
        r = self.rels.get(name)
        if r is None:
            return False
        for ps, pt in self.pairs(name):
            if self._spec_ok(ps, s_type, s_sub) and self._spec_ok(pt, t_type, t_sub):
                where = r.get("target_where") or {}
                return all((target_props or {}).get(k) == v for k, v in where.items())
        return False

    # "Event:Battle" -> ("Event", "Battle"); "Event" -> ("Event", None)
    @staticmethod
    def parse_type(spec):
        t, _, s = spec.partition(":")
        return t, (s or None)

    def has_type(self, node_type, subtype=None):
        if node_type in self.excluded:
            return subtype is None
        nt = self.node_types.get(node_type)
        if nt is None:
            return False
        return subtype is None or subtype in (nt.get("subtypes") or {})

    def type_allowed(self, specs, node_type, subtype):
        """Kiểm tra (node_type, subtype) có thỏa danh sách source/target của một relationship."""
        for spec in specs:
            t, s = self.parse_type(spec)
            if t == node_type and (s is None or s == subtype):
                return True
        return False

    def inverse_of(self, name):
        return self.rels.get(name, {}).get("inverse")

    # ------------------------------------------------------------------ lint
    def lint(self, mapping=None):
        errors = []
        rel_names = set(self.rels)
        inverses = {}
        common = set(self.raw.get("common_relationship_properties", {}))
        props_of = {t: set(v.get("properties") or []) for t, v in self.node_types.items()}
        for name, r in self.rels.items():
            for side in ("source", "target"):
                specs = r.get(side) or []
                if not specs:
                    errors.append(f"relationship {name}: thiếu {side}")
                for spec in specs:
                    t, s = self.parse_type(spec)
                    if not self.has_type(t, s):
                        errors.append(f"relationship {name}.{side}: type không tồn tại '{spec}'")
            for p in r.get("pairs") or []:
                if len(p) != 2:
                    errors.append(f"relationship {name}: pair phải có 2 phần tử {p}")
            for k in (r.get("target_where") or {}):
                for spec in r.get("target", []):
                    t = self.parse_type(spec)[0]
                    if t in props_of and k not in props_of[t]:
                        errors.append(f"relationship {name}.target_where: '{k}' không phải thuộc tính của {t}")
            inv = r.get("inverse")
            if inv:
                if inv in rel_names:
                    errors.append(f"relationship {name}: inverse '{inv}' trùng tên một relationship khác")
                if inv in inverses:
                    errors.append(f"inverse '{inv}' dùng cho cả {inverses[inv]} và {name}")
                inverses[inv] = name
            if not r.get("group"):
                errors.append(f"relationship {name}: thiếu group")
            for p in r.get("properties") or []:
                if p in common:
                    errors.append(f"relationship {name}: property '{p}' đã có trong common_relationship_properties")
            u = r.get("unique_property_per_target")
            if u and u not in (r.get("properties") or []):
                errors.append(f"relationship {name}: unique_property_per_target '{u}' không nằm trong properties")

        for name, rf in self.reification.items():
            rel = rf.get("relationship")
            if rel not in self.rels:
                errors.append(f"reification {name}: relationship '{rel}' không tồn tại")
            for t in rf.get("subject_types") or []:
                if not self.has_type(t):
                    errors.append(f"reification {name}: subject_type '{t}' không tồn tại")
                elif rel in self.rels and not any(self.parse_type(s)[0] == t for s in self.rels[rel]["source"]):
                    errors.append(f"reification {name}: '{t}' không được phép làm source của {rel}")

        if mapping is not None:
            for i, rf in enumerate(mapping.get("refinements", [])):
                label = rf.get("name", f"refinement#{i}")
                nt = rf.get("node_type") or (rf.get("when") or {}).get("node_type")
                nts = nt if isinstance(nt, list) else [nt]
                if rf.get("node_type") and not self.has_type(rf["node_type"], rf.get("subtype")):
                    errors.append(f"mapping {label}: type không tồn tại '{rf['node_type']}:{rf.get('subtype')}'")
                for t in nts:
                    missing = set(rf.get("set") or {}) - props_of.get(t, set())
                    if missing:
                        errors.append(f"mapping {label}: set thuộc tính không có trong {t}: {missing}")
                subs = (rf.get("when") or {}).get("subtype")
                for s in (subs if isinstance(subs, list) else [subs] if subs else []):
                    if not any(self.has_type(t, s) for t in nts if t):
                        errors.append(f"mapping {label}: subtype '{s}' không thuộc {nts}")
            for i, rule in enumerate(mapping.get("rules", [])):
                label = rule.get("name", f"#{i}")
                if rule.get("reify"):
                    if rule["reify"] not in self.reification:
                        errors.append(f"mapping {label}: reify '{rule['reify']}' không có trong ontology.reification")
                    continue
                nt, st = rule.get("node_type"), rule.get("subtype")
                if not nt:
                    errors.append(f"mapping {label}: thiếu node_type")
                elif rule.get("exclude") and nt not in self.excluded:
                    errors.append(f"mapping {label}: exclude nhưng '{nt}' không nằm trong ontology.excluded")
                elif not self.has_type(nt, st):
                    errors.append(f"mapping {label}: type không tồn tại '{nt}:{st}'")
                elif rule.get("set") and set(rule["set"]) - props_of.get(nt, set()):
                    errors.append(f"mapping {label}: set thuộc tính không có trong {nt}: {set(rule['set']) - props_of.get(nt, set())}")
                elif self.node_types.get(nt, {}).get("origin") in ("derived", "stub"):
                    errors.append(f"mapping {label}: '{nt}' là node {self.node_types[nt]['origin']}, không gán từ dữ liệu")
        return errors


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    base = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--ontology", default=base / "config/ontology.yaml")
    ap.add_argument("--mapping", default=base / "config/node_type_mapping.yaml")
    args = ap.parse_args()
    onto = Ontology(args.ontology)
    errors = onto.lint(load_yaml(args.mapping))
    n_sub = sum(len(v.get("subtypes") or {}) for v in onto.node_types.values())
    print(f"ontology v{onto.raw.get('version')}: {len(onto.node_types)} node types ({n_sub} subtypes), "
          f"{len(onto.rels)} relationship types, {len(onto.reification)} reification rules")
    if errors:
        print(f"✘ {len(errors)} lỗi:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    print("✔ ontology & mapping nhất quán")


if __name__ == "__main__":
    main()
