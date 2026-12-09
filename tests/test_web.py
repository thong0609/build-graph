"""Test web demo không cần Neo4j: phân quyền, parse log pipeline, kiểm tra file tải lên, tham số câu hỏi, tìm kiếm."""
import json

import pytest
from fastapi.testclient import TestClient

from web import graphdb
from web.app import app
from web.runner import PipelineRunner, inspect_upload
from web.settings import APP_DIR, get_settings


@pytest.fixture()
def client():
    return TestClient(app)


def login(c, who):
    pw = get_settings().users()[who]["password"]
    r = c.post("/api/login", json={"username": who, "password": pw})
    assert r.status_code == 200
    return r.json()


def test_login_required_and_wrong_password(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/queries").status_code == 401
    assert client.post("/api/login", json={"username": "admin", "password": "sai"}).status_code == 401


@pytest.mark.parametrize("path,method", [("/api/runs", "get"), ("/api/ingest/status", "get"), ("/api/ingest/config", "get"),
                                         ("/api/trace?id=x", "get"), ("/api/ingest/stop", "post")])
def test_user_role_cannot_use_admin_endpoints(client, path, method):
    login(client, "user")
    assert getattr(client, method)(path).status_code == 403


def test_user_role_can_read_catalog(client):
    assert login(client, "user")["role"] == "user"
    qs = client.get("/api/queries").json()["queries"]
    assert qs and all("cypher" in q for q in qs)


def test_admin_cypher_requires_admin(client):
    login(client, "user")
    assert client.post("/api/cypher", json={"query": "RETURN 1"}).status_code == 403


def test_ingest_rejects_unknown_stage_and_upload_outside_dir(client):
    login(client, "admin")
    assert client.post("/api/ingest/run", json={"stages": [], "inputs": ["../config/web.yaml"]}).status_code == 404
    assert client.get("/api/ingest/inspect", params={"path": "config/pipeline.yaml"}).status_code == 404
    assert client.get("/api/runs/..%2Fconfig").status_code in (404, 405)


def test_runner_parses_stage_log():
    r = PipelineRunner(get_settings(), APP_DIR)
    r._reset(stages=["clean", "ingest"])
    for line in ["$ cmd", "▶ clean ...", "{", '  "input": 10,', '  "output": 9,', '  "seconds": 1.5', "}",
                 "▶ ingest ...", "✘ ingest: không kết nối được Neo4j"]:
        r.feed(line)
    st = {s["name"]: s for s in r.status()["stages"]}
    assert st["clean"]["status"] == "done" and st["clean"]["result"]["output"] == 9 and st["clean"]["seconds"] == 1.5
    assert st["ingest"]["status"] == "running"
    r.finish(1)
    s = r.status()
    assert s["state"] == "failed" and {x["name"]: x["status"] for x in s["stages"]}["ingest"] == "failed"


def test_runner_done_line_sets_run_id():
    r = PipelineRunner(get_settings(), APP_DIR)
    r._reset(stages=["stats"])
    for line in ["▶ stats ...", '{"entities": 3, "seconds": 0.1}', "✔ xong. Thống kê lần chạy: runs/20261209_101010/summary.json"]:
        r.feed(line)
    r.finish(0)
    s = r.status(since=1)
    assert s["state"] == "done" and s["run_id"] == "20261209_101010" and s["stages"][0]["result"]["entities"] == 3
    assert len(s["lines"]) == 2


def test_runner_command_passes_inputs():
    r = PipelineRunner(get_settings(), APP_DIR)
    cmd = r.command(["split_domain", "clean"], ["data/uploads/a.jsonl"])
    assert cmd[cmd.index("--stages") + 1] == "split_domain,clean"
    assert cmd[cmd.index("--input") + 1] == "data/uploads/a.jsonl"


def test_inspect_upload(tmp_path):
    f = tmp_path / "x.jsonl"
    rows = [{"id": "a", "canonical_name": "A", "attrs": {"path": "G › X"}},
            {"id": "b", "canonical_name": "B", "attrs": {"path": "G › X"}},
            {"id": "b", "canonical_name": "", "attrs": {}}]
    f.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    info = inspect_upload(f, known_ids={"b"})
    assert info["records"] == 3 and info["new"] == 1 and info["update"] == 1
    assert info["n_errors"] == 2          # thiếu trường + id trùng trong file


def test_sample_demo_file_is_valid():
    info = inspect_upload(APP_DIR / "demo" / "sample_new_entities.jsonl")
    assert info["records"] == 5 and info["n_errors"] == 0


def test_lucene_query_escapes_special_chars():
    assert graphdb.lucene_query("") is None
    q = graphdb.lucene_query("Lễ hội (Hà Tiên)")
    assert q == '"lễ hội \\(hà tiên\\)"^4 OR (lễ AND hội AND \\(hà AND tiên\\)*)'


def test_coerce_params():
    spec = {"province": {"value": "Tỉnh A"}, "year": {"value": 2025}}
    assert graphdb.coerce_params(spec, {"province": " Tỉnh B ", "year": "2024"}) == {"province": "Tỉnh B", "year": 2024}
    assert graphdb.coerce_params(spec, {"year": ""}) == {"province": "Tỉnh A", "year": None}
    with pytest.raises(ValueError):
        graphdb.coerce_params(spec, {"year": "abc"})


def test_collect_graph_drops_dangling_edges():
    n1 = {"_kind": "node", "id": "1"}
    n2 = {"_kind": "node", "id": "2"}
    e_ok = {"_kind": "rel", "id": "r1", "source": "1", "target": "2"}
    e_bad = {"_kind": "rel", "id": "r2", "source": "1", "target": "3"}
    nodes, edges = graphdb.collect_graph([{"a": n1, "b": [n2, e_ok, e_bad]}])
    assert {n["id"] for n in nodes} == {"1", "2"} and [e["id"] for e in edges] == ["r1"]


def test_edges_use_node_id_not_element_id():
    # driver trả đầu mút cạnh bằng element_id; phải đổi về thuộc tính id của node thì web mới vẽ được
    n1 = {"_kind": "node", "id": "a", "eid": "4:x:1"}
    n2 = {"_kind": "node", "id": "loc:P1", "eid": "4:x:2"}
    e = {"_kind": "rel", "id": "r1", "source": "4:x:1", "target": "4:x:2"}
    nodes, edges = graphdb.collect_graph([n1, n2, e])
    assert (edges[0]["source"], edges[0]["target"]) == ("a", "loc:P1")
