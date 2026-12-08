"""Test stage validate trên graph nhỏ có cài sẵn từng loại lỗi.

  python -m pytest tests/test_validate.py -q
"""
import json
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from kg.common import load_yaml  # noqa: E402
from kg.stages import validate  # noqa: E402


class Ctx:
    def __init__(self, tmp, cfg):
        self.base_dir = tmp
        self.work = tmp / "data"
        self.run_id = "test"
        self.cfg = cfg

    def config_path(self, name):
        return Path(self.cfg["configs"][name])


def N(i, t, sub, name, origin="data", **props):
    return {"id": i, "node_type": t, "subtype": sub, "name": name, "origin": origin, "aliases": [], "props": props}


def R(i, t, s, d, conf=0.8, method="L1", **kw):
    r = {"id": i, "type": t, "source": s, "target": d, "props": {}, "method": method, "rule": "test",
         "confidence": conf, "provenance": "name", "run_id": "test", "evidence": "", "source_entity_id": None,
         "valid_from": None, "valid_to": None}
    r.update(kw)
    return r


NODES = [
    N("p1", "Location", "Province", "Tỉnh A", "derived", admin_level="Province"),
    N("d1", "Location", "District", "Huyện B", "derived", admin_level="District"),
    N("o1", "Organization", "SecurityForce", "Công an huyện B"),
    N("o2", "Organization", "SecurityForce", "Công an tỉnh A"),
    N("o3", "Organization", "SecurityForce", "Công an xã C"),
    N("e1", "Event", "Festival", "Lễ hội X"),
    N("orphan", "Organization", "GovernmentAgency", "Node derived không cạnh", "derived"),
]
GOOD = [
    R("ok1", "located_in", "d1", "p1", method="L3", valid_to="2025-07-01"),
    R("ok2", "located_in", "o1", "d1"),
    R("ok3", "part_of", "o1", "o2", method="L4"),
    R("ok4", "held_in", "e1", "p1"),
]
BAD = {
    "rel_endpoint_missing": R("b1", "located_in", "o3", "khong_co"),
    "rel_self_loop": R("b2", "part_of", "o3", "o3"),
    "rel_pair_not_allowed": R("b3", "held_in", "o3", "p1"),                       # Organization không held_in
    "rel_duplicate": R("b4", "held_in", "e1", "p1", conf=0.5),                   # trùng ok4, confidence thấp hơn
    "rel_max_per_source": R("b5", "located_in", "o1", "p1", conf=0.5),           # o1 đã located_in d1
    "rel_temporal_not_allowed": R("b6", "held_in", "e1", "d1", valid_from="2020-01-01"),
    "rel_bad_interval": R("b7", "located_in", "o2", "p1", valid_from="2025-07-01", valid_to="2020-01-01"),
    "rel_admin_level": R("b8", "located_in", "p1", "d1", method="L3", valid_from="2025-07-01"),  # tỉnh nằm trong huyện
    "rel_cycle": R("b9", "part_of", "o2", "o1", conf=0.6),                        # vòng o1 -> o2 -> o1
}


def run_with(tmp_path, nodes, rels, overrides=None):
    cfg = load_yaml(BASE / "config/validation.yaml")
    cfg["review"]["dir"] = "review"
    cfg["max_drop_rate"] = 1.0
    cfg.update(overrides or {})
    vpath = tmp_path / "validation.yaml"
    import yaml
    vpath.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    pcfg = {"configs": {"ontology": str(BASE / "config/ontology.yaml"), "validation": str(vpath)}, "docs_dir": "docs"}
    g = tmp_path / "data/05_graph"
    g.mkdir(parents=True, exist_ok=True)
    (g / "nodes.jsonl").write_text("\n".join(json.dumps(n, ensure_ascii=False) for n in nodes), encoding="utf-8")
    (g / "relationships.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rels), encoding="utf-8")
    ctx = Ctx(tmp_path, pcfg)
    res = validate.run(ctx)
    out = [json.loads(x) for x in (tmp_path / "data/06_validated/relationships.jsonl").read_text(encoding="utf-8").splitlines() if x]
    out_nodes = [json.loads(x) for x in (tmp_path / "data/06_validated/nodes.jsonl").read_text(encoding="utf-8").splitlines() if x]
    return res, {r["id"] for r in out}, {n["id"] for n in out_nodes}


def test_clean_graph_passes(tmp_path):
    res, rels, nodes = run_with(tmp_path, NODES, GOOD)
    assert rels == {r["id"] for r in GOOD}
    assert "orphan" not in nodes                       # node derived mồ côi bị loại
    assert res["violations"] == {"node_orphan_derived": 1}


@pytest.mark.parametrize("check", sorted(BAD))
def test_each_fault_is_caught_and_dropped(tmp_path, check):
    bad = BAD[check]
    res, rels, _ = run_with(tmp_path, NODES, GOOD + [bad])
    assert res["violations"].get(check, 0) >= 1, res["violations"]
    assert bad["id"] not in rels
    assert {r["id"] for r in GOOD} <= rels             # cạnh tốt không bị ảnh hưởng


def test_fail_actions_stop_pipeline(tmp_path):
    with pytest.raises(SystemExit):
        run_with(tmp_path, NODES, GOOD + [R("x", "khong_ton_tai", "o1", "o2")])
    with pytest.raises(SystemExit):
        bad = R("y", "part_of", "o3", "o2")
        bad.pop("provenance")
        run_with(tmp_path, NODES, GOOD + [bad])


def test_drop_rate_guard(tmp_path):
    with pytest.raises(SystemExit):
        run_with(tmp_path, NODES, GOOD + list(BAD.values()), {"max_drop_rate": 0.1})


def test_review_labels_survive_rerun(tmp_path):
    run_with(tmp_path, NODES, GOOD)
    f = tmp_path / "review/relation_sample_L1.csv"
    txt = f.read_text(encoding="utf-8-sig").splitlines()
    assert len(txt) == 3                               # header + 2 cạnh L1
    head, rows = txt[0], txt[1:]
    labeled = [r[:-2] + ",1," if r.endswith(",,") else r for r in rows]
    f.write_text("\n".join([head] + labeled) + "\n", encoding="utf-8-sig")
    import shutil
    shutil.rmtree(tmp_path / "data")
    res, _, _ = run_with(tmp_path, NODES, GOOD)
    p = res["review_precision"]["L1"]
    assert p["labeled"] == 2 and p["precision"] == 1.0
