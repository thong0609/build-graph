"""Kiểm thử các hàm thuần của stage evaluate (không cần Neo4j)."""
import csv

from kg.querying import hops
from kg.stages.evaluate import er_review, graph_metrics


def _n(i, t="Organization", origin="data", **props):
    return {"id": i, "node_type": t, "subtype": None, "name": i.upper(), "origin": origin, "props": props}


def test_graph_metrics_coverage_and_components():
    nodes = {i: _n(i) for i in "abcde"}
    nodes["cat"] = _n("cat", "Category", "derived")
    nodes["e"]["props"] = {"scope": "national"}
    rels = [{"type": "part_of", "source": "a", "target": "b", "method": "L1"},
            {"type": "located_in", "source": "c", "target": "b", "method": "L3"},
            {"type": "instance_of", "source": "d", "target": "cat", "method": "L0"}]   # phân loại: không tính
    g = graph_metrics(nodes, rels, {"instance_of", "subcategory_of"})
    assert g["data_nodes"] == 5 and g["data_with_relation"] == 3
    assert g["data_scope_only"] == 1 and g["data_with_relation_or_scope_pct"] == 80.0
    assert g["components"] == 1 and g["largest_component"] == 3
    assert g["isolated_nodes"] == 3          # d, e, cat
    assert g["rels_by_method"] == {"L0": 1, "L1": 1, "L3": 1}


def test_er_review_keeps_labels_and_tops_up(tmp_path):
    log = tmp_path / "er_merge_log.csv"
    with open(log, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["canonical_id", "canonical_name", "merged_id", "merged_name", "key", "rule"])
        for i in range(10):
            w.writerow([f"c{i}", f"C{i}", f"m{i}", f"M{i}", "k", "same_key"])
    sample = tmp_path / "er.csv"
    st, new = er_review(sample, log, {}, size=4, seed=1)
    assert st["sample"] == 4 and new == 4 and st["labeled"] == 0
    rows = list(csv.DictReader(open(sample, encoding="utf-8-sig")))
    rows[0]["correct"], rows[1]["correct"] = "1", "0"
    with open(sample, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    st, new = er_review(sample, log, {}, size=6, seed=1)
    assert new == 2 and st["sample"] == 6 and st["labeled"] == 2 and st["correct"] == 1
    kept = list(csv.DictReader(open(sample, encoding="utf-8-sig")))
    assert [r["correct"] for r in kept[:2]] == ["1", "0"]


def test_hops():
    assert hops({"path": ["A -x-> B"]}) == "1"
    assert hops({"path": ["A -x-> B", "B -y-> C"]}) == "2"
    assert hops({"path": ["A -x-> B", "B -located_in*-> C"]}) == "2+"
