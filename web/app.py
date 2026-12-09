"""Web demo Knowledge Graph — Society & Events.

  python -m uvicorn web.app:app --port 8000          # http://localhost:8000
  docker compose up -d web                            # chạy cùng Neo4j

API (JSON):
  POST /api/login · POST /api/logout · GET /api/me
  user : GET /api/overview · GET /api/search · GET /api/node/{id} · GET /api/queries · POST /api/queries/{id}/run
  admin: GET /api/runs[/{id}] · POST /api/ingest/upload · POST /api/ingest/run · GET /api/ingest/status
         POST /api/ingest/stop · GET /api/trace · POST /api/cypher
"""
import json
import re
import time
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from web import graphdb
from web.auth import check_login, current_user, require_admin, require_user
from web.runner import PipelineRunner, inspect_upload
from web.settings import APP_DIR, get_settings
from web.trace import trace as trace_entity

settings = get_settings()
runner = PipelineRunner(settings, APP_DIR)
STATIC = Path(__file__).resolve().parent / "static"
RUN_ID = re.compile(r"^[0-9]{8}_[0-9]{6}$")
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")

app = FastAPI(title="KG Society & Events — demo", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(SessionMiddleware, secret_key=settings.secret, same_site="lax", max_age=8 * 3600)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(graphdb.GraphUnavailable)
def _neo4j_down(request, exc):
    graphdb.reset()
    return JSONResponse({"detail": f"Không kết nối được Neo4j. {exc}"}, status_code=503)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


# ------------------------------------------------------------------ đăng nhập
class Login(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: Login, request: Request):
    u = check_login(settings.users(), body.username, body.password)
    if not u:
        raise HTTPException(401, "Sai tài khoản hoặc mật khẩu")
    request.session["user"] = u
    return u


@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


# ------------------------------------------------------------------ thống kê pipeline (từ runs/*/summary.json)
def _summaries():
    out = []
    if settings.runs.exists():
        for d in sorted(settings.runs.iterdir()):
            f = d / "summary.json"
            if RUN_ID.match(d.name) and f.exists():
                try:
                    out.append((d.name, json.load(open(f, encoding="utf-8"))))
                except ValueError:
                    continue
    return out


def latest_stages():
    """Kết quả mới nhất của từng stage (mỗi stage lấy từ lần chạy gần nhất có stage đó)."""
    latest = {}
    for run_id, s in _summaries():
        for name, res in (s.get("stages") or {}).items():
            latest[name] = {"run_id": run_id, **res}
    return latest


@app.get("/api/overview")
def overview(user=Depends(require_user)):
    stages = latest_stages()
    pick = {
        "split_domain": ["input_entities", "by_domain", "seconds"],
        "clean": ["input", "merged_away", "junk", "output", "seconds"],
        "map_nodes": ["counts", "by_node_type", "seconds"],
        "resolve": ["input_nodes", "output_nodes", "merged", "nodes_with_location_pct", "seconds"],
        "extract_relations": ["nodes", "nodes_by_origin", "relationships", "by_type", "by_method",
                              "data_nodes_with_relation_pct", "residual_l5", "seconds"],
        "validate": ["relationships_in", "relationships_out", "violations", "seconds"],
        "stats": ["entities", "completeness", "extractable_from_name", "diff_vs_previous_run"],
        "ingest": ["db_nodes", "db_relationships", "stale_nodes_deleted", "stale_relationships_deleted", "seconds"],
        "export": ["nodes", "relationships", "size_mb", "matches_validated"],
        "evaluate": ["queries_pass", "queries_empty", "queries_fail", "review_precision", "components",
                     "largest_component_pct", "gold"],
    }
    pipeline = {k: {f: v.get(f) for f in fields + ["run_id"] if f in v} for k, fields in pick.items()
                if (v := stages.get(k))}
    try:
        live = graphdb.overview(settings)
        live_err = None
    except graphdb.GraphUnavailable as e:
        graphdb.reset()
        live, live_err = None, str(e)
    return {"pipeline": pipeline, "target_domain": settings.pipeline.get("target_domain"),
            "stage_order": settings.pipeline.get("stages", []), "neo4j": live, "neo4j_error": live_err,
            "pipeline_state": runner.state}


# ------------------------------------------------------------------ khám phá graph
@app.get("/api/search")
def search(q: str, type: str = None, limit: int = 20, user=Depends(require_user)):
    return graphdb.search(settings, q, min(max(limit, 1), 100), type)


@app.get("/api/node/{node_id:path}")
def node(node_id: str, limit: int = None, user=Depends(require_user)):
    lim = min(limit or settings.web.get("neighbor_limit", 80), 300)
    res = graphdb.neighbors(settings, node_id, lim)
    if res is None:
        raise HTTPException(404, "Không có node này trong Neo4j")
    return res


# ------------------------------------------------------------------ câu hỏi mẫu (Query Scope)
@app.get("/api/queries")
def queries(user=Depends(require_user)):
    qs, oos = graphdb.catalog(settings)
    return {"queries": qs, "out_of_scope": oos}


class RunQuery(BaseModel):
    params: dict = {}


@app.post("/api/queries/{qid}/run")
def run_query(qid: str, body: RunQuery, user=Depends(require_user)):
    t = time.time()
    try:
        res = graphdb.run_catalog_query(settings, qid, body.params)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if res is None:
        raise HTTPException(404, "Không có câu hỏi này")
    res["ms"] = round((time.time() - t) * 1000)
    return res


# ------------------------------------------------------------------ admin: Cypher console (chỉ đọc)
class Cypher(BaseModel):
    query: str
    params: dict = {}


@app.post("/api/cypher")
def cypher(body: Cypher, user=Depends(require_admin)):
    if not body.query.strip():
        raise HTTPException(400, "Câu truy vấn trống")
    try:
        return graphdb.run_cypher(settings, body.query, body.params)
    except graphdb.GraphUnavailable:
        raise
    except Exception as e:  # noqa: BLE001  — lỗi cú pháp / ghi trong transaction đọc...
        msg = getattr(e, "message", None) or str(e)
        raise HTTPException(400, f"{type(e).__name__}: {msg}")


# ------------------------------------------------------------------ admin: lịch sử chạy
@app.get("/api/runs")
def runs(user=Depends(require_admin)):
    out = []
    for run_id, s in reversed(_summaries()):
        st = s.get("stages") or {}
        out.append({"run_id": run_id, "inputs": s.get("inputs"), "stages": list(st),
                    "seconds": round(sum((v.get("seconds") or 0) for v in st.values()), 1),
                    "diff": (st.get("stats") or {}).get("diff_vs_previous_run"),
                    "nodes": (st.get("ingest") or {}).get("db_nodes"),
                    "relationships": (st.get("ingest") or {}).get("db_relationships")})
    return out


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str, user=Depends(require_admin)):
    f = settings.runs / run_id / "summary.json"
    if not RUN_ID.match(run_id) or not f.exists():
        raise HTTPException(404, "Không có lần chạy này")
    return json.load(open(f, encoding="utf-8"))


# ------------------------------------------------------------------ admin: ingest
def _known_ids():
    snap = settings.work / "state" / "snapshot.json"
    try:
        return set(json.load(open(snap, encoding="utf-8"))) if snap.exists() else set()
    except ValueError:
        return set()


def _uploads():
    if not settings.uploads.exists():
        return []
    return [{"name": p.name, "path": p.relative_to(settings.base).as_posix(), "size": p.stat().st_size,
             "modified": p.stat().st_mtime}
            for p in sorted(settings.uploads.iterdir(), key=lambda p: -p.stat().st_mtime)
            if p.suffix in (".json", ".jsonl")]


@app.get("/api/ingest/config")
def ingest_config(user=Depends(require_admin)):
    all_stages = settings.pipeline.get("stages", [])
    presets = {k: {"label": v["label"], "stages": all_stages if v["stages"] == "all" else v["stages"]}
               for k, v in (settings.web.get("stage_presets") or {}).items()}
    return {"stages": all_stages, "presets": presets, "inputs": settings.pipeline.get("inputs", []),
            "uploads": _uploads(), "target_domain": settings.pipeline.get("target_domain")}


@app.post("/api/ingest/upload")
async def upload(file: UploadFile = File(...), user=Depends(require_admin)):
    name = SAFE_NAME.sub("_", Path(file.filename or "upload.jsonl").name)
    if Path(name).suffix not in (".json", ".jsonl"):
        raise HTTPException(400, "Chỉ nhận file .json hoặc .jsonl (cùng định dạng branch_G)")
    limit = settings.web.get("upload_max_mb", 50) * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File lớn hơn {settings.web.get('upload_max_mb', 50)} MB")
    settings.uploads.mkdir(parents=True, exist_ok=True)
    dest = settings.uploads / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}"
    dest.write_bytes(data)
    info = inspect_upload(dest, _known_ids())
    if info["n_errors"] and not info["records"]:
        dest.unlink()
        raise HTTPException(400, "File không hợp lệ: " + "; ".join(info["errors"][:3]))
    return {"name": dest.name, "path": dest.relative_to(settings.base).as_posix(), **info}


@app.get("/api/ingest/inspect")
def inspect(path: str, user=Depends(require_admin)):
    p = _upload_path(path)
    return {"name": p.name, "path": path, **inspect_upload(p, _known_ids())}


@app.delete("/api/ingest/upload")
def delete_upload(path: str, user=Depends(require_admin)):
    _upload_path(path).unlink()
    return {"ok": True}


def _upload_path(path):
    p = (settings.base / path).resolve()
    if p.parent != settings.uploads.resolve() or not p.exists():
        raise HTTPException(404, "Không có file tải lên này")
    return p


class RunIngest(BaseModel):
    stages: list[str]
    inputs: list[str] = []


@app.post("/api/ingest/run")
def ingest_run(body: RunIngest, user=Depends(require_admin)):
    inputs = [_upload_path(p).relative_to(settings.base).as_posix() for p in body.inputs]
    if inputs and "split_domain" not in body.stages:
        raise HTTPException(400, "Có file dữ liệu mới thì phải chạy từ stage split_domain (chọn 'Toàn bộ pipeline')")
    order = settings.pipeline.get("stages", [])
    stages = sorted(set(body.stages), key=lambda s: order.index(s) if s in order else 99)
    try:
        runner.start(stages, inputs, user=user["username"])
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    graphdb.reset()
    return runner.status()


@app.get("/api/ingest/status")
def ingest_status(since: int = 0, user=Depends(require_admin)):
    return runner.status(since)


@app.post("/api/ingest/stop")
def ingest_stop(user=Depends(require_admin)):
    runner.stop()
    return runner.status()


# ------------------------------------------------------------------ admin: truy vết entity
@app.get("/api/trace")
def trace(id: str = None, name: str = None, user=Depends(require_admin)):
    if not id and name:
        hits = graphdb.search(settings, name, 1)
        if not hits:
            raise HTTPException(404, "Không tìm thấy entity theo tên")
        id = hits[0]["id"]
    if not id:
        raise HTTPException(400, "Cần id hoặc tên entity")
    t = time.time()
    steps = trace_entity(settings, id.strip())
    last = steps[-1] if steps else None
    if last and last["stage"] == "ingest":
        nid, rel_ids = last["detail"].get("node_id"), last["detail"].get("rel_ids") or []
        try:
            if nid:
                nb = graphdb.neighbors(settings, nid, 1)
                last["status"] = "ok" if nb else "missing"
                last["title"] = (f"Có trong Neo4j — {nb['degree_total']} cạnh" if nb else "Không có trong Neo4j")
                last["detail"] = {"node_id": nid, "labels": nb["center"]["labels"] if nb else None,
                                  "run_id": nb["center"]["props"].get("run_id") if nb else None}
            else:      # entity đã reify thành cạnh (danh hiệu tập thể)
                n = graphdb.count_rels(settings, rel_ids)
                last["status"] = "ok" if n and n == len(rel_ids) else "missing"
                last["title"] = f"Có trong Neo4j dưới dạng {n}/{len(rel_ids)} cạnh"
                last["detail"] = {"rel_ids": rel_ids}
        except graphdb.GraphUnavailable:
            graphdb.reset()
            last["status"], last["title"] = "missing", "Neo4j chưa chạy"
    return {"id": id, "steps": steps, "ms": round((time.time() - t) * 1000)}
