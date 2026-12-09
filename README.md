# KG Pipeline — Society & Events

Pipeline xây dựng Knowledge Graph từ file entity. Pipeline **chạy lại được**: khi có dữ liệu mới, chỉ cần thêm file vào config rồi chạy lại. Kế hoạch tổng thể xem [PLAN.md](PLAN.md).

## Sản phẩm bàn giao

| Sản phẩm | Vị trí |
|---|---|
| Graph Ontology Document | [docs/ontology.md](docs/ontology.md) (sinh từ [config/ontology.yaml](config/ontology.yaml)); mục 7: lý do chọn Neo4j và cách lưu ontology trong DB |
| Graph Query Scope Document | [docs/query_scope.md](docs/query_scope.md) (sinh từ [config/queries.yaml](config/queries.yaml)) |
| Graph Ingestion Source Code (Docker) | `kg/`, `run_pipeline.py`, `Dockerfile`, `docker-compose.yml` |
| Exported Graph Data (JSON) | `data/07_export/graph.json` + bản nén `graph.json.gz` (≈ 89 MB / 13 MB), sinh bởi stage `export`; không đưa vào git, bản nén đính kèm ở mục Releases của repo |
| Demo & Evaluation Report | [docs/evaluation_report.md](docs/evaluation_report.md); web demo ingest + truy vấn: `web/` (mục Web demo bên dưới) |

## Dữ liệu đầu vào

File entity (`branch_G.jsonl`) và thư mục kết quả `data/`, `runs/` không nằm trong git. Đặt file dữ liệu vào thư mục gốc dự án (hoặc sửa `inputs` trong [config/pipeline.yaml](config/pipeline.yaml)) rồi chạy pipeline để sinh lại toàn bộ kết quả, kể cả `graph.json`.

## Chạy

```bash
pip install -r requirements.txt
python run_pipeline.py                         # chạy mọi stage trong config/pipeline.yaml
python run_pipeline.py --stages clean,stats    # chỉ chạy một số stage
python run_pipeline.py --input bo_sung.jsonl   # thêm file input cho lần chạy này
```

Stage `ingest`, `export` và `evaluate` cần Neo4j. Cách nhanh nhất là dùng docker compose (Neo4j + pipeline):

```bash
docker compose up -d neo4j                     # Neo4j: http://localhost:7474 (neo4j / testpassword), bolt://localhost:7687
docker compose run --rm pipeline               # chạy toàn bộ pipeline trong container, ghi graph vào Neo4j, export JSON
python run_pipeline.py                         # hoặc chạy pipeline trên máy, Neo4j trong container
python run_pipeline.py --stages ingest,export  # chỉ ghi lại graph vào Neo4j và export
python run_pipeline.py --stages evaluate       # chỉ chạy lại báo cáo Demo & Evaluation (cần Neo4j đã ingest)
```

Không có Neo4j thì bỏ ba stage cuối (`ingest`, `export`, `evaluate`): `python run_pipeline.py --stages split_domain,clean,map_nodes,resolve,extract_relations,validate,stats,ontology_doc,query_scope`. Đổi mật khẩu: biến môi trường `NEO4J_PASSWORD` (compose) và `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` (pipeline).

Chỉ pipeline, không Neo4j (thư mục dự án được mount vào `/app/workspace`):

```bash
docker build -t kg-pipeline .
docker run --rm -v "$PWD:/app/workspace" kg-pipeline --config workspace/config/pipeline.yaml --stages split_domain,clean,map_nodes,resolve,extract_relations,validate,stats,ontology_doc,query_scope
```

## Web demo (ingest + truy vấn graph)

```bash
python -m uvicorn web.app:app --port 8000      # http://localhost:8000 (cần Neo4j đang chạy)
docker compose up -d web                       # hoặc chạy trong container cùng Neo4j
```

Tài khoản và quyền ở [config/web.yaml](config/web.yaml). Mật khẩu mặc định chỉ dùng cho POC; đổi bằng `WEB_PASSWORD_ADMIN`, `WEB_PASSWORD_USER`.

| Màn hình | Role | Nội dung |
|---|---|---|
| Tổng quan | user, admin | Số liệu qua từng stage (lấy từ `runs/*/summary.json`), độ chính xác theo tầng bóc, số node / cạnh đang có trong Neo4j |
| Ingest dữ liệu | admin | Tải file mới (kiểm tra định dạng, đếm bản ghi mới / cập nhật), chọn stage, chạy pipeline, theo dõi từng stage và log trực tiếp |
| Truy vết entity | admin | Theo 1 entity từ bản ghi gốc qua split → clean → map → resolve → bóc quan hệ → validate → Neo4j (gộp ở đâu, bị loại vì sao, cạnh nào được bóc) |
| Lịch sử chạy | admin | Các lần chạy, thời gian từng stage, thay đổi so với lần trước |
| Khám phá graph | user, admin | Tìm theo tên / tên gọi khác (full-text index), vẽ lân cận, bấm đúp để mở rộng |
| Câu hỏi mẫu | user, admin | 31 câu hỏi của [config/queries.yaml](config/queries.yaml), sửa tham số rồi chạy, đối chiếu đáp án kỳ vọng |
| Cypher console | admin | Cypher tùy ý, xem dạng graph hoặc bảng; chạy trong transaction chỉ đọc nên Neo4j từ chối mọi lệnh ghi |

Web chỉ đọc Neo4j. Graph chỉ thay đổi qua stage `ingest` của pipeline. Mỗi lúc chỉ chạy được 1 pipeline từ web.

Kịch bản demo gợi ý (role admin):

1. **Tổng quan**: 98k entity đầu vào → 85k node / 156k cạnh trong Neo4j; độ chính xác từng tầng bóc.
2. **Ingest**: tải [demo/sample_new_entities.jsonl](demo/sample_new_entities.jsonl) (4 entity mới + 1 entity cập nhật thêm tên gọi khác; 1 entity mới trùng tên với entity sẵn có để minh họa gộp bản trùng), chọn “Toàn bộ pipeline”, chạy (≈ 5 phút) và xem từng stage. Kết quả hiện số entity mới / đổi và nút mở entity vừa nạp trong graph.
3. **Truy vết**: chọn các ví dụ (đi thẳng vào graph, gộp ở clean, gộp ở resolve, danh hiệu → cạnh, bị loại, thuộc domain khác).
4. **Câu hỏi mẫu**: chạy Q01 (multi-hop qua cây hành chính), Q05 (cây trực thuộc), Q11 (chuỗi sự kiện); bấm tên trong kết quả để mở trong graph.
5. **Cypher console**: chạy các ví dụ có sẵn và thử một lệnh ghi để thấy bị từ chối.

File tải lên chỉ là đầu vào **của lần chạy đó**. Lần chạy sau không chọn lại file thì các entity đó bị gỡ khỏi graph (prune). Muốn giữ lâu dài thì thêm file vào `inputs` trong `config/pipeline.yaml`.

## Thêm / cập nhật dữ liệu

1. Thêm đường dẫn file (hỗ trợ glob, `.json` hoặc `.jsonl`) vào `inputs` trong `config/pipeline.yaml`.
2. Nếu một `id` có ở nhiều file, bản ở file liệt kê **sau** ghi đè bản trước.
3. Chạy lại `python run_pipeline.py`. Mục `diff_vs_previous_run` trong log cho biết số entity mới, đã đổi, bị xóa so với lần trước.

## Đổi quy tắc (không cần sửa code)

| File | Nội dung |
|---|---|
| `config/pipeline.yaml` | input, domain phụ trách, danh sách stage |
| `config/domain_rules.yaml` | quy tắc gán entity vào 1 trong 3 domain (rule trên cùng được ưu tiên) |
| `config/cleaning.yaml` | mẫu tên rác, chuẩn hóa tên, đổi tên taxonomy, phạm vi gộp trùng |
| `config/ontology.yaml` | **Ontology**: node type, relationship (chiều, nghịch đảo, ràng buộc, thuộc tính), quy tắc tách entity |
| `config/node_type_mapping.yaml` | ánh xạ taxonomy → node type/subtype |
| `config/relation_rules.yaml` | **Quy tắc tạo relationship** (bước 4): danh mục hành chính + biến thể chính tả + tên dễ nhầm (`admin`), khóa gộp thực thể mức 2 (`resolve`), quy tắc từng lớp L1–L4 (`relations`: địa danh, cấp trên theo địa bàn, mẫu tên cấp trên, kỳ/chuỗi sự kiện, trận → chiến dịch → chiến tranh, khánh thành, kênh phát sóng, ban tổ chức, đền/chùa/sông/núi trong tên…) |
| `config/admin_units/` | Danh mục đơn vị hành chính trước và sau 01/07/2025 (`units_pre2025.csv`, `units_2025.csv`) + sáp nhập tỉnh theo NQ 202/2025/QH15 (`province_merger_2025.yaml`). Cập nhật: `python tools/fetch_admin_units.py` |
| `config/validation.yaml` | Kiểm tra graph (bước 5): hành động cho từng loại vi phạm (`drop` / `warn` / `fail`), ngưỡng tỉ lệ cạnh bị loại, cỡ mẫu kiểm tra tay mỗi lớp |
| `config/neo4j.yaml` | Kết nối Neo4j, kích thước lô, index, `prune_stale` (xóa node/cạnh không còn trong lần chạy mới), file export |
| `config/evaluation.yaml` | Stage evaluate (bước 7): file báo cáo, bộ gold, lớp cần tính precision, cỡ mẫu gộp thực thể, câu hỏi demo |
| `config/queries.yaml` | danh sách câu hỏi graph phải trả lời (Query Scope): chuỗi quan hệ, Cypher mẫu, ví dụ tham số, đáp án kỳ vọng, kế hoạch nguồn cho từng quan hệ |

Sau khi sửa ontology/mapping, kiểm tra nhất quán: `python -m kg.ontology`

## Các stage

| Stage | Input → Output | Làm gì |
|---|---|---|
| `split_domain` | `inputs` → `data/01_split/<DOMAIN>.jsonl`, `domain_mapping_report.csv` | Gán mỗi entity vào đúng 1 domain |
| `clean` | `01_split/<target>.jsonl` → `data/02_clean/entities.jsonl`, `junk.jsonl`, `merge_log.csv` | Lọc rác, chuẩn hóa taxonomy và tên, gộp trùng (tất định, giữ mọi path của bản bị gộp) |
| `map_nodes` | `02_clean/entities.jsonl` → `data/03_nodes/nodes.jsonl`, `reify_pending.jsonl`, `excluded.jsonl`, `unmapped.jsonl`, `node_type_report.csv` | Gán node type; dừng nếu ontology/mapping lỗi |
| `resolve` | `03_nodes` → `data/04_resolved/entities.jsonl`, `er_merge_log.csv` | Nhận diện địa danh trong tên (gazetteer, có xét sáp nhập 2025); gộp thực thể mức 2 (biến thể tên: viết tắt, ngoặc chú thích, mã viết tắt cuối tên), chặn gộp khi khác chuỗi/kỳ, khác địa bàn, khác năm, khác cơ quan chủ quản |
| `extract_relations` | `04_resolved` + `relation_rules.yaml` → `data/05_graph/nodes.jsonl`, `relationships.jsonl`, `residual_l5.jsonl` | Tạo relationship theo lớp: L0 taxonomy, L1 quy tắc trên tên, L2 bảng tra (kênh truyền hình), L3 danh mục hành chính, L4 suy luận (cấp trên theo địa bàn, chiến tranh theo khoảng năm, node chuỗi sự kiện). Mỗi cạnh có `method`, `rule`, `confidence`, `evidence`. Kiểm tra ontology khi thêm cạnh. **Không dùng LLM**: entity chưa có quan hệ ghi ra `residual_l5.jsonl` |
| `validate` | `05_graph` → `data/06_validated/{nodes,relationships,violations}.jsonl`, `docs/validation_report.md`, `docs/review/relation_sample_<lớp>.csv` | Kiểm tra theo ontology: loại node/relationship, cặp Source→Target, thuộc tính bắt buộc, khoảng hiệu lực, `max_per_source` (theo thời gian), chu trình ở quan hệ `acyclic`, cấp hành chính, node derived mồ côi. Loại cạnh lỗi, dừng nếu lỗi nghiêm trọng hoặc tỉ lệ loại vượt ngưỡng. Sinh mẫu kiểm tra tay mỗi lớp và tính precision từ nhãn đã điền |
| `stats` | `02_clean/entities.jsonl` → `runs/<thời gian>/summary.json`, `data/state/snapshot.json` | Thống kê và so sánh với lần chạy trước |
| `ontology_doc` | `ontology.yaml` + `03_nodes` → `docs/ontology.md` | Sinh Graph Ontology Document (không sửa tay) |
| `query_scope` | `queries.yaml` + `ontology.yaml` + `03_nodes` + gold set → `docs/query_scope.md` | Lint câu hỏi theo ontology và dữ liệu (dừng nếu lỗi), sinh Graph Query Scope Document và bảng ưu tiên quan hệ cho bước 4 |
| `ingest` | `06_validated` → Neo4j | Ghi graph: ràng buộc unique `(:Entity {id})`, index tên, index `name_key` (tên bỏ dấu, viết thường; kèm `alias_keys`) và full-text `entity_names` (name, aliases; analyzer `standard-folding`, không phân biệt dấu/hoa thường). `MERGE` theo id nên chạy lại không sinh bản sao; `SET` ghi đè thuộc tính và label cho khớp lần chạy mới; `prune_stale` xóa node/cạnh không còn trong output (entity bị xóa/gộp). Label = `:Entity` + node_type + subtype, kiểu quan hệ = tên ontology viết HOA. Cuối stage đối chiếu số node/cạnh trong DB với output |
| `export` | Neo4j → `data/07_export/graph.json` | Đọc lại toàn bộ graph **từ Neo4j** (node, label, relationship, thuộc tính) và ghi JSON kèm `meta` (số lượng theo label/kiểu). Dừng nếu số lượng lệch với `06_validated`. `export.gzip: true` ghi thêm `graph.json.gz` |
| `evaluate` | `06_validated` + Neo4j + `queries.yaml` + gold set + nhãn review → `docs/evaluation_report.md`, `data/08_eval/evaluation.json`, `docs/gold/*relation_eval.md`, `docs/review/er_sample.csv` | **Demo & Evaluation Report**: chạy mọi câu hỏi Query Scope trên Neo4j (đúng expect theo số bước 1/2/3+, kết quả mẫu của câu nhiều bước), độ phủ (% entity có quan hệ, bậc, thành phần liên thông), precision từng lớp (KTC Wilson), precision gộp thực thể (mẫu `er_sample.csv`, nhãn giữ qua các lần chạy), recall/precision so với gold và holdout, vi phạm ontology, kiểm tra Neo4j sau ingest (id trùng, lịch sử nạp từ `runs/`), thời gian từng stage và khả năng mở rộng, mức dùng LLM |

## Công cụ

- `python tools/sample_gold.py`: tạo `docs/gold/gold_sample.csv` (200 entity chia đều theo node type) để gán nhãn tay. Lệnh không ghi đè file đã có.
  - Tạo bộ holdout độc lập: `python tools/sample_gold.py --n 80 --seed 7 --exclude docs/gold/gold_sample.csv --out docs/gold/holdout_sample.csv`
- `python tools/gold_report.py [--gold <csv> --out <md>]`: tổng hợp nhãn (quan hệ theo loại, căn cứ [N]/[K], gap). Nó cũng kiểm tra relationship có trong ontology không. Nếu đã chạy pipeline, lệnh so `expected_node_type` / `expected_is_series` với `data/03_nodes` để tính độ chính xác và liệt kê các ca sai. Chạy lại sau mỗi lần sửa config hoặc nhãn:
  - `python tools/gold_report.py`
  - `python tools/gold_report.py --gold docs/gold/holdout_sample.csv --out docs/gold/holdout_report.md`

- `python tools/eval_relations.py [--gold <csv> --out <md>]`: chấm relationship tự động (mặc định `data/05_graph`; stage `evaluate` chấm `data/06_validated`) với nhãn gold: recall (toàn bộ và nhãn [N]), precision cận dưới, danh sách thiếu/thừa. Đích hành chính cụ thể hơn, hoặc cấp cha trong chuỗi sub_event_of/part_of, được tính là đúng.
  - Bộ dùng để chỉnh quy tắc: `python tools/eval_relations.py` → `docs/gold/relation_eval.md`
  - Bộ holdout (không dùng để chỉnh quy tắc): `python tools/eval_relations.py --gold docs/gold/holdout_sample.csv --out docs/gold/holdout_relation_eval.md`
- Kiểm tra tay precision từng lớp: mở `docs/review/relation_sample_<lớp>.csv`, điền cột `correct` (1 = đúng, 0 = sai, ghi chú ở `reviewer_note`), rồi chạy `python run_pipeline.py --stages validate`. Nhãn được giữ theo `rel_id` qua các lần chạy; cạnh không còn trong graph bị bỏ khỏi mẫu và mẫu được bổ sung cạnh mới cho đủ số lượng.
- Kiểm tra tay precision gộp thực thể: điền cột `correct` trong `docs/review/er_sample.csv` (mỗi dòng là một cặp tên đã gộp), rồi chạy `python run_pipeline.py --stages evaluate`.
- `python -m pytest tests -q`: test stage validate (graph mẫu cài sẵn từng loại lỗi) và các hàm tính chỉ số của evaluate.
- `python tools/wikidata_pilot.py [--offline]`: thử nghiệm lấy quan hệ từ Wikidata (L3) cho mẫu 320 entity: khớp tên chặt, ánh xạ thuộc tính (P361, P664, P276, P131, P159, P749, P1366…) về node trong graph, ghi `docs/wikidata_pilot.md` và file chấm tay `docs/review/wikidata_pilot_*.csv`. Phản hồi Wikidata lưu ở `data/wikidata/cache.json` (`--offline` chạy lại không gọi mạng). Chưa đưa vào pipeline chính.
- `python tools/fetch_admin_units.py`: tải lại danh mục đơn vị hành chính (provinces.open-api.vn) vào `config/admin_units/`.
- `python tools/check_queries.py`: kiểm tra cú pháp Cypher của `config/queries.yaml` trên Neo4j thật (`EXPLAIN`, không đụng dữ liệu). Cần một Neo4j đang chạy:
  - `docker run -d --name kg-neo4j -p 7687:7687 -e NEO4J_AUTH=neo4j/testpassword neo4j:5-community`
  - Test logic câu hỏi trên graph mẫu (**xóa graph hiện có**): `python tools/check_queries.py --fixture tests/fixtures/query_fixture.cypher --run`
  - Sau khi ingest (bước 6), chạy trên graph thật và so với `expect`: `python tools/check_queries.py --run`. Tham số và đáp án được quy về tên chính của node (tra theo `name` hoặc `aliases`) trước khi chạy; các tham số bị đổi được in ra.
  - `--fixture` XÓA graph hiện có. Sau khi test fixture, chạy lại `python run_pipeline.py --stages ingest` để nạp lại graph thật.

## Mapping node type (`config/node_type_mapping.yaml`)

- `rules`: xét từ trên xuống, rule đầu tiên khớp quyết định `node_type`/`subtype` (hoặc `exclude`, `reify`). Điều kiện: `tier`, `l1`/`l2`/`l3`, `path_regex`, `name_regex`, `name_not_regex`.
- `refinements`: áp dụng **tất cả** refinement khớp sau khi đã có type. Có thể dùng thêm điều kiện `node_type`/`subtype`. Khối `set` gán thuộc tính, ví dụ `is_series: true` cho chuỗi sự kiện định kỳ (tên không chứa năm/kỳ/khóa).
- Báo cáo `runs/<thời gian>/summary.json` liệt kê `rules_never_matched` / `refinements_never_matched` để phát hiện rule thừa khi dữ liệu thay đổi.

Mỗi entity sau pipeline giữ nguyên các trường gốc và có thêm `_kg`: `domain`, `domain_rule`, `source_hash`, `levels` (taxonomy đã chuẩn hóa), `paths` (mọi path nếu bị gộp), `name`, `name_norm`, `merged_ids`, `flags`.

## Quy ước relationship đáng chú ý

- `located_in` của đơn vị hành chính có thời hạn (`valid_from`/`valid_to` = 2025-07-01); tỉnh cũ có `merged_into` tỉnh mới. Truy vấn theo tỉnh sau sáp nhập đi qua `MERGED_INTO` (xem Q02, Q30 trong `config/queries.yaml`).
- Tên chỉ chứa "Việt Nam" là phạm vi, không phải địa điểm: node có thuộc tính `scope: national`, không có cạnh tới quốc gia (`relations.country_mention`).
- Trận đánh dùng `held_in`; `affected` dành cho thiên tai, dịch bệnh, chiến dịch, chiến tranh, khởi nghĩa.
- Tên cấp trên trùng ở nhiều tỉnh (vd "Công an huyện Châu Thành") được tách node theo tỉnh, không gộp nhầm.
- Node `origin: derived` (cấp trên, chuỗi sự kiện, công trình, địa danh) sinh từ quy tắc; `needs_review: true` với node tập thể tách từ tên danh hiệu.

## Thêm stage mới

Tạo `kg/stages/<tên>.py` có hàm `run(ctx) -> dict` (dict là thống kê để ghi log), rồi thêm `<tên>` vào `stages` trong `config/pipeline.yaml`.
