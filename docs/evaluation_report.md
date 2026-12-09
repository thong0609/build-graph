# Báo cáo Demo & Đánh giá — Knowledge Graph domain Xã hội & Sự kiện

> Sinh tự động bởi stage `evaluate` (`python run_pipeline.py --stages evaluate`), lần chạy `20261209_104540`, 2026-12-09 10:45. Mọi số liệu tính lại mỗi lần chạy: thêm dữ liệu → chạy lại pipeline là báo cáo cập nhật.

> **Lưu ý:** precision và recall là ước lượng trên các mẫu đã gán nhãn (gold set, mẫu cạnh, mẫu gộp thực thể), cỡ mẫu nhỏ nên đọc kèm khoảng tin cậy. Không dùng LLM để trích xuất quan hệ.

## 1. Tóm tắt

| Chỉ số | Giá trị |
|---|---|
| Node / quan hệ trong Neo4j | 85,056 / 156,001 |
| Entity dữ liệu có ≥ 1 quan hệ (không tính phân loại) | 67.7% (thêm phạm vi toàn quốc: 74.7%) |
| Câu hỏi đúng expect | **20/21** (95.2%) |
| Câu hỏi có kết quả (kể cả không có expect) | 24/31 |
| Precision cạnh ước lượng cho toàn graph (theo lớp, có trọng số số cạnh mỗi lớp) | 96.9% (mẫu 500 cạnh, 488 đúng) |
| Precision gộp thực thể (mẫu) | 100.0% (60/60) |
| Gold `gold`: recall / recall nhãn [N] / precision (cận dưới) | 59.0% / 72.0% / ≥ 82.0% |
| Gold `holdout`: recall / recall nhãn [N] / precision (cận dưới) | 59.8% / 75.0% / ≥ 86.4% |
| Vi phạm ontology sau validate | 0 (loại 0.0% cạnh) |
| Cạnh dùng LLM (L5) | 0 (0.00%) — chi phí LLM: 0 |

## 2. Quy mô graph

**Node theo loại**

| Loại | Số node |
|---|---|
| Organization | 44,283 |
| Event | 26,324 |
| Location | 5,850 |
| Facility | 3,996 |
| Award | 3,537 |
| Category | 664 |
| Project | 387 |
| Person | 15 |

Nguồn node: `data` 74,644, `derived` 10,397, `stub` 15 (`data` = entity gốc; `derived` = node do pipeline dựng: đơn vị hành chính, cơ quan cha, chuỗi sự kiện, danh mục).

**Quan hệ theo loại**

| Quan hệ | Số cạnh |
|---|---|
| `instance_of` | 76,103 |
| `located_in` | 44,707 |
| `part_of` | 14,499 |
| `held_in` | 8,670 |
| `edition_of` | 2,666 |
| `received_award` | 2,510 |
| `affected` | 2,283 |
| `sub_event_of` | 1,181 |
| `organized_by` | 967 |
| `subcategory_of` | 638 |
| `inaugurates` | 541 |
| `applies_to` | 479 |
| `based_at` | 232 |
| `broadcast_by` | 122 |
| `responds_to` | 102 |
| `presents_award` | 86 |
| `operated_by` | 69 |
| `member_of` | 63 |
| `commemorates` | 54 |
| `merged_into` | 29 |

**Quan hệ theo lớp trích xuất**

| Lớp | Cách làm | Số cạnh | Tỷ lệ |
|---|---|---|---|
| L0 | phân loại có sẵn (taxonomy) | 76,741 | 49.2% |
| L1 | luật trên tên | 56,261 | 36.1% |
| L2 | bảng tra (kênh → đài) | 113 | 0.1% |
| L3 | dữ liệu tham chiếu (danh mục hành chính, URL, nghị quyết) | 7,354 | 4.7% |
| L4 | suy luận / lan truyền | 15,532 | 10.0% |
| L5 | LLM | 0 | 0.0% |

## 3. Nạp dữ liệu vào Neo4j (ingest)

Stage `ingest` đọc graph đã qua validate (`data/06_validated`) và ghi vào Neo4j theo lô (2,000 bản ghi/lô):
- Node: `MERGE (n:Entity {id})` rồi `SET n = {...}` và gắn label `:Type:Subtype` → chạy lại nhiều lần không sinh bản sao, thuộc tính luôn đúng theo lần chạy mới.
- Cạnh: `MERGE` theo `id` cạnh (kiểu quan hệ viết HOA lấy từ ontology); thuộc tính gồm lớp trích xuất, luật, độ tin cậy, nguồn.
- Dọn bản cũ (`prune_stale`): node/cạnh có `run_id` khác lần chạy hiện tại (entity bị xóa, bị gộp, cạnh bị luật loại) bị xóa.
- Stage `export` đọc lại toàn bộ graph **từ Neo4j** ra `data/07_export/graph.json` và dừng nếu số lượng lệch với `data/06_validated`.

Lệnh chạy:

```bash
docker compose up -d neo4j                                   # Neo4j 5 tại http://localhost:7474
python run_pipeline.py                                       # toàn bộ pipeline (gồm ingest, export, evaluate)
python run_pipeline.py --stages ingest,export                # chỉ nạp lại graph đã validate
python run_pipeline.py --input new_data.jsonl                # thêm file dữ liệu rồi chạy lại
```

**Kiểm tra trên Neo4j sau lần nạp này**

| Kiểm tra | Kết quả |
|---|---|
| Node / cạnh trong DB | 85,056 / 156,001 |
| id node trùng / id cạnh trùng | 0 / 0 |
| Node thiếu id / cạnh thiếu id | 0 / 0 |
| Node không có label `Entity` | 0 |
| `run_id` còn trong DB | 20261209_103942 |
| Ràng buộc | entity_id |
| Index | award_name (RANGE), category_name (RANGE), entity_id (RANGE), entity_names (FULLTEXT), event_name (RANGE), facility_name (RANGE), location_name (RANGE), organization_name (RANGE), person_name (RANGE), project_name (RANGE) |

Kết luận: ✔ không có bản sao, mọi node/cạnh thuộc lần chạy hiện tại.

**Lịch sử các lần nạp** (từ `runs/*/summary.json`; mỗi dòng là một lần chạy có stage `ingest`)

| Lần chạy | Stage đã chạy trước đó | Node ghi | Cạnh ghi | Node cũ xóa | Cạnh cũ xóa | DB khớp | Giây |
|---|---|---|---|---|---|---|---|
| 20261207_140919 | chỉ ingest | 85,090 | 156,033 | 0 | 0 | ✔ | 60.9 |
| 20261207_141357 | extract_relations, validate, query_scope | 85,110 | 156,283 | 32 | 104 | ✔ | 65.3 |
| 20261207_150113 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 156,263 | 28 | 69 | ✔ | 65.6 |
| 20261207_150909 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 155,875 | 0 | 559 | ✔ | 63.2 |
| 20261207_151801 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 155,876 | 0 | 0 | ✔ | 64.0 |
| 20261207_152518 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 156,097 | 0 | 171 | ✔ | 65.7 |
| 20261207_153211 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 156,271 | 0 | 0 | ✔ | 68.2 |
| 20261207_154021 | extract_relations, validate, stats, ontology_doc, query_scope | 85,090 | 156,043 | 0 | 228 | ✔ | 66.8 |
| 20261207_193038 | resolve, extract_relations, validate, stats, ontology_doc, query_scope | 85,114 | 156,112 | 15 | 142 | ✔ | 69.0 |
| 20261207_194137 | extract_relations, validate, stats, ontology_doc, query_scope | 85,056 | 156,001 | 58 | 112 | ✔ | 56.2 |
| 20261208_070156 | đầy đủ | 85,056 | 156,001 | 0 | 0 | ✔ | 35.6 |
| 20261209_103942 | đầy đủ | 85,056 | 156,001 | 0 | 0 | ✔ | 45.0 |

Các lần chạy lại sau khi đổi luật/dữ liệu cho thấy cập nhật tăng dần: node/cạnh mới được thêm, node/cạnh không còn trong kết quả bị xóa, số trong DB luôn khớp số đã validate; chạy lại không đổi dữ liệu thì xóa 0 và số lượng giữ nguyên (idempotent).

## 4. Độ phủ

- Entity dữ liệu: 74,644; có ≥ 1 quan hệ (ngoài `instance_of`/`subcategory_of`): **50,561 (67.7%)**; thêm 5,212 entity chỉ có thuộc tính `scope: national` (phạm vi toàn quốc, không có cạnh địa bàn).
- Bậc trung bình (mọi node): 1.86; trên node có quan hệ: 2.63 (trung vị 1).
- Thành phần liên thông (không tính quan hệ phân loại): 1,819; thành phần lớn nhất 54,807 node (64.4% graph). Node cô lập: 24,747.

| Loại entity | Số entity dữ liệu | Có quan hệ | Tỷ lệ |
|---|---|---|---|
| Award | 3,537 | 532 | 15.0% |
| Event | 26,015 | 13,045 | 50.1% |
| Facility | 3,087 | 2,601 | 84.3% |
| Organization | 42,005 | 34,383 | 81.9% |

Node có nhiều quan hệ nhất: Thành phố Hồ Chí Minh (Location, 2,365); Thành phố Hà Nội (Location, 2,321); Danh hiệu Anh hùng Lực lượng vũ trang nhân dân (Award, 1,844); Thành phố Đà Nẵng (Location, 797); Danh hiệu Anh hùng Lao động (Award, 666); Thành phố Huế (Location, 532); Thành phố Hải Phòng (Location, 524); Tỉnh Thanh Hóa (Location, 515)

## 5. Chất lượng

### 5.1 Precision theo lớp (mẫu ngẫu nhiên do validate sinh, đã gán nhãn)

| Lớp | Mẫu | Đã gán nhãn | Đúng | Precision | KTC 95% (Wilson) |
|---|---|---|---|---|---|
| L0 | 100 | 100 | 99 | 99.0% | 95–100% |
| L1 | 100 | 100 | 93 | 93.0% | 86–97% |
| L2 | 100 | 100 | 97 | 97.0% | 92–99% |
| L3 | 100 | 100 | 100 | 100.0% | 96–100% |
| L4 | 100 | 100 | 99 | 99.0% | 95–100% |

Ví dụ cạnh bị chấm sai:
- [L0] Chương trình Vượt lên chính mình (hỗ trợ hộ nghèo - HTV) —instance_of→ Nhà tình thương & nhà ở xã hội từ thiện (taxonomy gốc xếp chương trình truyền hình vào nhà tình thương)
- [L1] Công viên Bắc Linh Đàm - Hồ Linh Đàm (Hà Nội) —part_of→ Công viên Bắc Linh Đàm (Hà Nội) (hai vế là cùng một công viên)
- [L1] Trung tâm Bảo tồn Rùa (TCC) - Vườn quốc gia Cúc Phương —based_at→ Trung tâm Bảo tồn Rùa (Vườn QG Cúc Phương) (đích là cùng thực thể (bản Facility))
- [L1] Lễ xuất quân Bệnh viện dã chiến cấp 2 số 6 gìn giữ hòa bình Liên Hợp Quốc (2024) —organized_by→ Bệnh viện dã chiến cấp 2 (Cục Gìn giữ hòa bình Việt Nam) (đơn vị được xuất quân, không phải ban tổ chức; khác số hiệu)
- [L1] Văn phòng Ngân hàng Phát triển châu Á (ADB) tại Việt Nam —part_of→ Ngân hàng Phát triển Châu Á (ADB) tại Việt Nam (đích là chính văn phòng đó)
- [L1] Lễ giỗ Hai Bà Trưng —commemorates→ Khởi nghĩa Hai Bà Trưng (lễ giỗ tưởng niệm nhân vật, không phải cuộc khởi nghĩa)
- [L2] Lễ hội Âm nhạc EDM Ravolution Music Festival (đã có) — Đại nhạc hội Sóng (VTV Tết) —broadcast_by→ Đài Truyền Hình Việt Nam (entity lẫn Ravolution (không phải VTV))
- [L2] Lễ trao tặng Huân chương Hồ Chí Minh cho Đài Truyền hình Việt Nam (VTV) —broadcast_by→ Đài Truyền Hình Việt Nam (VTV là đơn vị được trao, không phải quan hệ phát sóng)
- [L2] Lễ trao tặng Huân chương Hồ Chí Minh cho Đài Tiếng nói Việt Nam (VOV) —broadcast_by→ Đài Tiếng Nói Việt Nam (VOV là đơn vị được trao huân chương, không phải đài phát)
- [L4] Kỳ họp HĐND tỉnh Yên Bái khóa XIX nhiệm kỳ 2021-2026 —organized_by→ HĐND thành phố Yên Bái (nên là HĐND tỉnh Yên Bái (trùng tên thành phố))

### 5.2 Gộp thực thể (entity resolution)

- Số cặp đã gộp: 3,431. Mẫu chấm: `docs/review/er_sample.csv` (60/60 đã gán nhãn).
- Precision: **100.0%** (KTC 95% 94–100%).

### 5.3 So với gold set

Gold set: entity lấy mẫu phân tầng, nhãn quan hệ gán tay. `holdout` được gán nhãn mù, không dùng để chỉnh luật. Recall [N] = chỉ tính nhãn suy được từ tên entity (nhãn [K] cần kiến thức ngoài dữ liệu). Precision là cận dưới vì nhãn gold có thể chưa liệt kê đủ.

| Bộ | Nhãn gold | Recall | Recall [N] | Cạnh tự động trên entity mẫu | Precision (cận dưới) | Chi tiết |
|---|---|---|---|---|---|---|
| gold | 295 | 59.0% | 72.0% | 194 | 82.0% | [relation_eval.md](gold/relation_eval.md) |
| holdout | 97 | 59.8% | 75.0% | 66 | 86.4% | [holdout_relation_eval.md](gold/holdout_relation_eval.md) |

### 5.4 Ràng buộc ontology

- Vi phạm còn lại sau validate: 0 ; cạnh bị loại: 0 (0.0%) — chi tiết `docs/validation_report.md`.

## 6. Truy vấn (Query Scope chạy trên Neo4j)

Chạy 31 câu trong `config/queries.yaml`. Tham số / đáp án được quy về tên chính của node (tra theo tên hoặc alias). ✔ đúng expect, ✘ thiếu đáp án kỳ vọng, ○ có kết quả (câu không có expect), · rỗng.

| Số bước | Đúng expect |
|---|---|
| 1 | 5/5 (100.0%) |
| 2 | 5/6 (83.3%) |
| 3+ | 10/10 (100.0%) |

| Câu | Nhóm | Ưu tiên | Bước | Câu hỏi | Kết quả | Số dòng |
|---|---|---|---|---|---|---|
| Q01 | spatial | must | 2+ | Tỉnh X có những cơ quan, tổ chức nào (kể cả cấp huyện, xã)? | ✔ | 691 |
| Q02 | spatial | must | 2 | Tỉnh X (trước 7/2025) nay đã sáp nhập vào tỉnh nào, và những cơ quan nào của tỉnh cũ nay … | ✔ | 1 |
| Q03 | spatial | must | 2+ | Những sự kiện nào đã diễn ra ở tỉnh X (lọc theo năm Y)? | ✔ | 2 |
| Q04 | spatial | must | 2+ | Tỉnh X có những thiết chế văn hóa – thể thao nào (thư viện, sân vận động, công viên, bảo … | ✔ | 45 |
| Q05 | organization | must | 2+ | Đơn vị A trực thuộc những cấp nào (lên đến cấp cao nhất), mỗi cấp đặt ở đâu? | ✔ | 3 |
| Q06 | organization | should | 3+ | Cơ quan X có những đơn vị trực thuộc (trực tiếp và gián tiếp) nào ở tỉnh Y? | ✔ | 86 |
| Q07 | organization | should | 2 | Cơ sở F do tổ chức nào quản lý, tổ chức đó trực thuộc cơ quan nào? | ○ | 1 |
| Q08 | organization | could | 1 | Những tổ chức nào đặt trụ sở / hoạt động tại cơ sở F? | · | 0 |
| Q09 | organization | could | 1+ | Tổ chức X đã được tổ chức lại / đổi tên thành những tổ chức nào (chuỗi kế thừa)? | · | 0 |
| Q10 | organization | should | 1 | Liên hiệp/Mặt trận X có những tổ chức thành viên nào? | ✔ | 63 |
| Q11 | event | must | 1 | Chuỗi sự kiện S đã tổ chức những kỳ nào, vào năm nào? | ✔ | 20 |
| Q12 | event | must | 2 | Các kỳ của chuỗi sự kiện S được tổ chức ở những địa phương nào? | ✔ | 29 |
| Q13 | event | should | 2 | Sự kiện E do đơn vị nào tổ chức, đơn vị đó trực thuộc cơ quan nào? | · | 0 |
| Q14 | event | must | 2+ | Những sự kiện thể thao nào được tổ chức tại các cơ sở thể thao của tỉnh X? | · | 0 |
| Q15 | event | should | 1 | Sự kiện lớn E gồm những sự kiện / nội dung con nào? | ✔ | 16 |
| Q16 | event | should | 2 | Chương trình truyền hình T phát trên đài nào, đài đó trực thuộc cơ quan nào? | ✔ | 1 |
| Q17 | event | should | 2+ | Ở tỉnh X đã có những lễ khánh thành / khởi công công trình nào? | ✔ | 25 |
| Q18 | event | could | 1 | Những sự kiện nào kỷ niệm / tưởng niệm sự kiện lịch sử P? | ✔ | 10 |
| Q19 | history | must | 2 | Chiến dịch C gồm những trận đánh nào, diễn ra ở đâu? | ✔ | 11 |
| Q20 | history | should | 1+ | Chiến dịch / trận đánh C thuộc cuộc chiến tranh nào? | ✔ | 1 |
| Q21 | disaster | must | 2+ | Những thiên tai / sự cố nào đã ảnh hưởng tới tỉnh X? | ✔ | 35 |
| Q22 | disaster | must | 2 | Những chiến dịch cứu trợ nào ứng phó thảm họa D, và thảm họa đó ảnh hưởng những địa phươn… | ✔ | 1 |
| Q23 | disaster | could | 2 | Sự cố D do tổ chức / doanh nghiệp nào gây ra, và đã có những cuộc biểu tình nào phản đối? | ✘ | 1 |
| Q24 | award | must | 2+ | Những địa phương / đơn vị nào ở tỉnh X được phong danh hiệu Anh hùng LLVTND? | ✔ | 68 |
| Q25 | award | should | 2 | Giải thưởng G được trao tại sự kiện nào, do cơ quan nào trao tặng? | ○ | 1 |
| Q26 | award | could | 1 | Giải thưởng / cuộc thi G dành cho phạm vi địa phương nào? | ✔ | 1 |
| Q27 | classification | must | 2+ | Nhóm phân loại C (kể cả các nhóm con) gồm những entity nào? | ✔ | 2,759 |
| Q28 | classification | should | 2+ | Thống kê số sự kiện theo loại ở từng tỉnh. | ○ | 678 |
| Q29 | complex | should | 2+ | Những sự kiện nào do cơ quan X hoặc các đơn vị trực thuộc X tổ chức? | · | 0 |
| Q30 | complex | should | 3 | Các tổ chức của tỉnh cũ X đã tổ chức những sự kiện nào, và tỉnh cũ nay thuộc tỉnh mới nào? | ○ | 3 |
| Q31 | complex | could | 3+ | Những sự kiện nào diễn ra tại các cơ sở do đơn vị thuộc cơ quan X quản lý? | · | 0 |

**Câu chưa đạt / rỗng và nguyên nhân dự kiến**

- Q08 (·): 0 dòng. Số cạnh trên đường đi: `based_at` 232. Cần: Graph có 232 cạnh based_at (vd 8 tổ chức đặt tại Chùa Diệu Pháp) nhưng cơ sở ví dụ không có tổ chức nào nêu trong tên — tham số ví dụ chọn ở Bước 3, giữ nguyên để không thổi phồng kết quả
- Q09 (·): 0 dòng. Số cạnh trên đường đi: `succeeded_by` 0. Cần: succeeded_by: dữ liệu chỉ có tên, không có thông tin tổ chức lại / đổi tên -> cần nguồn ngoài (Wikidata P1366, văn bản sáp nhập)
- Q13 (·): 0 dòng. Số cạnh trên đường đi: `organized_by` 967, `part_of` 14,499. Cần: organized_by phần lớn cần tri thức ngoài (L3 Wikidata / L5)
- Q14 (·): 0 dòng. Số cạnh trên đường đi: `held_in` 8,670, `located_in` 44,707. Cần: Chỉ 2/26k sự kiện thể thao nêu tên sân trong tên -> cần nguồn ngoài (lịch thi đấu, mô tả sự kiện)
- Q23 (✘): thiếu ['Formosa Hà Tĩnh']. Số cạnh trên đường đi: `caused_by` 0, `responds_to` 102. 
- Q29 (·): 0 dòng. Số cạnh trên đường đi: `organized_by` 967, `part_of` 14,499. Cần: Mẫu truy vấn có kết quả trên graph (vd Chính phủ: 134 sự kiện, Quốc hội: 101) nhưng Bộ VHTTDL không có sự kiện organized_by nào suy được từ tên — tham số ví dụ giữ nguyên
- Q31 (·): 0 dòng. Số cạnh trên đường đi: `held_in` 8,670, `operated_by` 69, `part_of` 14,499. Cần: Graph chưa có đường đi Event -held_in-> Facility -operated_by-> Organization (operated_by mới có 69 cạnh, chủ yếu thư viện/bảo tàng tỉnh) -> cần nguồn ngoài

## 7. Demo truy vấn nhiều bước

Mỗi câu: câu hỏi, đường đi trên ontology, Cypher, và tối đa 6 dòng kết quả thật từ Neo4j.

### Q01. Tỉnh X có những cơ quan, tổ chức nào (kể cả cấp huyện, xã)?

Đường đi: `Organization -located_in-> Location` ; `Location -located_in*-> Location:Province`

Tham số: `province` = 'Tỉnh Quảng Trị'

```cypher
MATCH p = (o:Organization)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN o.subtype AS loai, o.name AS to_chuc ORDER BY loai, to_chuc
```

| loai | to_chuc |
|---|---|
| ArtsOrganization | Đoàn Nghệ thuật tỉnh Quảng Trị |
| Collective | Công an nhân dân vũ trang Vĩnh Linh |
| Collective | Du kích Vĩnh Mốc Quảng Trị địa đạo |
| Collective | Dân quân xã Hải Phú |
| Collective | Huyện Hương Hóa - Khe Sanh |
| Collective | Lực lượng vũ trang Vĩnh Linh Quảng Trị |

_691 dòng._

### Q02. Tỉnh X (trước 7/2025) nay đã sáp nhập vào tỉnh nào, và những cơ quan nào của tỉnh cũ nay thuộc tỉnh mới?

Đường đi: `Location:Province -merged_into-> Location:Province` ; `Organization -located_in-> Location:Province`

Tham số: `old_province` = 'Tỉnh Quảng Bình'

```cypher
MATCH (old:Location:Province {name: $old_province})-[m:MERGED_INTO]->(new:Location:Province)
OPTIONAL MATCH (o:Organization)-[:LOCATED_IN]->(old)
RETURN new.name AS tinh_moi, m.valid_from AS tu_ngay, collect(o.name) AS co_quan_tinh_cu
```

| tinh_moi | tu_ngay | co_quan_tinh_cu |
|---|---|---|
| Tỉnh Quảng Trị | 2025-07-01 | Quỹ Vì người nghèo tỉnh Quảng Bình, Sở Văn hóa, Thể thao và Du lịch tỉnh Quảng … |

_1 dòng._

### Q03. Những sự kiện nào đã diễn ra ở tỉnh X (lọc theo năm Y)?

Đường đi: `Event -held_in-> Location` ; `Location -located_in*-> Location:Province`

Tham số: `province` = 'Tỉnh Quảng Trị', `year` = 2025

```cypher
MATCH (e:Event)-[:HELD_IN]->(l:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province {name: $province})
WHERE $year IS NULL OR e.year = $year
RETURN e.subtype AS loai, e.name AS su_kien, e.year AS nam ORDER BY nam DESC
```

| loai | su_kien | nam |
|---|---|---|
| PoliticalEvent | Đại hội Đảng bộ tỉnh Quảng Trị lần thứ XVIII (2025) | 2025 |
| Exam | Kỳ thi tuyển sinh lớp 10 THPT Quảng Trị năm 2025 | 2025 |

_2 dòng._

### Q04. Tỉnh X có những thiết chế văn hóa – thể thao nào (thư viện, sân vận động, công viên, bảo tàng...)?

Đường đi: `Facility -located_in-> Location` ; `Location -located_in*-> Location:Province`

Tham số: `province` = 'Tỉnh Hà Tĩnh'

```cypher
MATCH (f:Facility)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN f.subtype AS loai, f.name AS co_so ORDER BY loai, co_so
```

| loai | co_so |
|---|---|
| CulturalCenter | Nhà Văn hóa Lao động tỉnh Hà Tĩnh |
| Library | Thư viện Thành phố Hà Tĩnh |
| Library | Thư viện Thị xã Hồng Lĩnh (Hà Tĩnh) |
| Library | Thư viện Thị xã Kỳ Anh (Hà Tĩnh) |
| Library | Thư viện cộng đồng làng Bằng La (Hà Tĩnh) |
| Library | Thư viện huyện Can Lộc (Hà Tĩnh) |

_45 dòng._

### Q05. Đơn vị A trực thuộc những cấp nào (lên đến cấp cao nhất), mỗi cấp đặt ở đâu?

Đường đi: `Organization -part_of*-> Organization` ; `Organization -located_in-> Location`

Tham số: `org` = 'Nhà tạm giữ Công an huyện Cam Lộ'

```cypher
MATCH (a:Organization {name: $org})-[:PART_OF*1..4]->(up:Organization)
OPTIONAL MATCH (up)-[:LOCATED_IN]->(l:Location)
RETURN up.name AS cap_tren, l.name AS dia_ban
```

| cap_tren | dia_ban |
|---|---|
| Công an huyện Cam Lộ | Huyện Cam Lộ |
| Công an tỉnh Quảng Trị | Tỉnh Quảng Trị |
| Bộ Công an |  |

_3 dòng._

### Q06. Cơ quan X có những đơn vị trực thuộc (trực tiếp và gián tiếp) nào ở tỉnh Y?

Đường đi: `Organization -part_of*-> Organization` ; `Organization -located_in-> Location` ; `Location -located_in*-> Location:Province`

Tham số: `org` = 'Bộ Công an', `province` = 'Tỉnh Quảng Trị'

```cypher
MATCH (sub:Organization)-[:PART_OF*1..4]->(top:Organization {name: $org})
MATCH (sub)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN DISTINCT sub.name AS don_vi
```

| don_vi |
|---|
| Công an tỉnh Quảng Trị |
| Trại tạm giam Công an tỉnh Quảng Trị |
| Phòng Cảnh sát PCCC và CNCH Công an tỉnh Quảng Trị |
| Phòng Cảnh sát giao thông Công an tỉnh Quảng Trị |
| Công an xã Hòa Trạch |
| Công an xã Bến Quan |

_86 dòng._

### Q07. Cơ sở F do tổ chức nào quản lý, tổ chức đó trực thuộc cơ quan nào?

Đường đi: `Facility -operated_by-> Organization` ; `Organization -part_of-> Organization`

Tham số: `facility` = 'Thư viện tỉnh Hà Tĩnh'

```cypher
MATCH (f:Facility {name: $facility})-[:OPERATED_BY]->(o:Organization)
OPTIONAL MATCH (o)-[:PART_OF]->(up:Organization)
RETURN o.name AS don_vi_quan_ly, up.name AS truc_thuoc
```

| don_vi_quan_ly | truc_thuoc |
|---|---|
| Sở Văn hóa, Thể thao và Du lịch tỉnh Hà Tĩnh |  |

_1 dòng._

### Q12. Các kỳ của chuỗi sự kiện S được tổ chức ở những địa phương nào?

Đường đi: `Event -edition_of-> Event` ; `Event -held_in-> Location`

Tham số: `series` = 'Liên hoan phim Việt Nam'

```cypher
MATCH (e:Event)-[:EDITION_OF]->(s:Event {name: $series})
OPTIONAL MATCH (e)-[:HELD_IN]->(l:Location)
RETURN e.name AS ky, e.year AS nam, l.name AS dia_diem ORDER BY nam
```

| ky | nam | dia_diem |
|---|---|---|
| Liên hoan phim Việt Nam lần thứ I (1970) | 1970 |  |
| Liên hoan phim Việt Nam lần thứ II (1973) | 1973 |  |
| Liên hoan phim Việt Nam lần thứ III (1975) | 1975 |  |
| Liên hoan phim Việt Nam lần thứ IV (1977) | 1977 |  |
| Liên hoan phim Việt Nam lần thứ V (1980) | 1980 |  |
| Liên hoan phim Việt Nam lần thứ VI (1983) | 1983 |  |

_29 dòng._

### Q16. Chương trình truyền hình T phát trên đài nào, đài đó trực thuộc cơ quan nào?

Đường đi: `Event:TVProgram -broadcast_by-> Organization:MediaOrganization` ; `Organization:MediaOrganization -part_of-> Organization`

Tham số: `program` = 'Ai Là Triệu Phú'

```cypher
MATCH (t:Event:TVProgram {name: $program})-[:BROADCAST_BY]->(m:Organization:MediaOrganization)
OPTIONAL MATCH (m)-[:PART_OF]->(up:Organization)
RETURN m.name AS dai, up.name AS truc_thuoc
```

| dai | truc_thuoc |
|---|---|
| Đài Truyền Hình Việt Nam |  |

_1 dòng._

### Q17. Ở tỉnh X đã có những lễ khánh thành / khởi công công trình nào?

Đường đi: `Event:Ceremony -inaugurates-> Facility` ; `Facility -located_in*-> Location:Province`

Tham số: `province` = 'Thành phố Hà Nội'

```cypher
MATCH (c:Event:Ceremony)-[i:INAUGURATES]->(w)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
WHERE w:Facility OR w:Project
RETURN c.name AS le, i.stage AS giai_doan, w.name AS cong_trinh, c.year AS nam
```

| le | giai_doan | cong_trinh | nam |
|---|---|---|---|
| Lễ khánh thành Sân vận động Mỹ Đình | completion | Sân vận động Mỹ Đình (sự kiện biểu diễn, Hà Nội) |  |
| Lễ khởi công Sân vận động Mỹ Đình | start | Sân vận động Mỹ Đình (sự kiện biểu diễn, Hà Nội) |  |
| Lễ khánh thành Cung thể thao dưới nước Mỹ Đình | completion | Cung Thể thao dưới nước Mỹ Đình |  |
| Lễ khởi công Bảo tàng Hà Nội | start | Bảo tàng Hà Nội |  |
| Lễ khánh thành Bảo tàng Hà Nội | completion | Bảo tàng Hà Nội |  |
| Khai trương Cát Linh Hà Đông hành khách đông 11/2021 | completion | Cát Linh Hà Đông hành khách đông 11/ | 2021 |

_25 dòng._

### Q19. Chiến dịch C gồm những trận đánh nào, diễn ra ở đâu?

Đường đi: `Event:Battle -sub_event_of-> Event:MilitaryCampaign` ; `Event:Battle -held_in-> Location`

Tham số: `campaign` = 'Chiến dịch Điện Biên Phủ'

```cypher
MATCH (b:Event:Battle)-[:SUB_EVENT_OF]->(c:Event:MilitaryCampaign {name: $campaign})
OPTIONAL MATCH (b)-[:HELD_IN]->(l:Location)
RETURN b.name AS tran_danh, l.name AS dia_diem
```

| tran_danh | dia_diem |
|---|---|
| Trận đồi E (Điện Biên Phủ) | Thành phố Điện Biên Phủ |
| Trận sân bay Mường Thanh (Điện Biên Phủ) | Phường Mường Thanh |
| Trận đồi Độc Lập (Điện Biên Phủ) | Thành phố Điện Biên Phủ |
| Trận Mường Thanh (Điện Biên Phủ) | Phường Mường Thanh |
| Trận đồi D1 (Điện Biên Phủ) | Thành phố Điện Biên Phủ |
| Trận đồi C1, đồi D1 (Điện Biên Phủ) | Thành phố Điện Biên Phủ |

_11 dòng._

### Q21. Những thiên tai / sự cố nào đã ảnh hưởng tới tỉnh X?

Đường đi: `Event:Disaster -affected-> Location` ; `Location -located_in*-> Location:Province`

Tham số: `province` = 'Tỉnh Quảng Trị'

```cypher
MATCH (d:Event:Disaster)-[:AFFECTED]->(l:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province {name: $province})
RETURN DISTINCT d.name AS su_kien, d.year AS nam ORDER BY nam DESC
```

| su_kien | nam |
|---|---|
| Trận lũ sông Thạch Hãn (Quảng Trị) |  |
| Trận lũ sông Hiếu (Quảng Trị) |  |
| Trận lũ sông Ô Lâu (Thừa Thiên Huế - Quảng Trị) |  |
| Vụ sạt lở đường Hồ Chí Minh nhánh Tây (Quảng Bình - Quảng Trị) |  |
| Vụ cháy chợ Khe Sanh (Quảng Trị) |  |
| Ngập lụt thành phố Đông Hà (Quảng Trị) |  |

_35 dòng._

### Q22. Những chiến dịch cứu trợ nào ứng phó thảm họa D, và thảm họa đó ảnh hưởng những địa phương nào?

Đường đi: `Event:Campaign -responds_to-> Event:Disaster` ; `Event:Disaster -affected-> Location`

Tham số: `disaster` = 'Bão Yagi 2024'

```cypher
MATCH (d:Event:Disaster {name: $disaster})
OPTIONAL MATCH (c:Event:Campaign)-[:RESPONDS_TO]->(d)
OPTIONAL MATCH (d)-[:AFFECTED]->(l:Location)
RETURN collect(DISTINCT c.name) AS chien_dich, collect(DISTINCT l.name) AS dia_phuong
```

| chien_dich | dia_phuong |
|---|---|
| Chiến dịch cứu hộ Làng Nủ (Lào Cai, bão Yagi 2024), Chiến dịch khắc phục hậu qu… | Thị xã Sông Cầu, Tỉnh Bình Định, Thành phố Thái Nguyên, Thành phố Sông Công |

_1 dòng._

### Q24. Những địa phương / đơn vị nào ở tỉnh X được phong danh hiệu Anh hùng LLVTND?

Đường đi: `Location -received_award-> Award:StateHonor` ; `Location -located_in*-> Location:Province`

Tham số: `province` = 'Tỉnh Quảng Trị', `award` = 'Danh hiệu Anh hùng Lực lượng vũ trang nhân dân'

```cypher
MATCH (x)-[:RECEIVED_AWARD]->(a:Award {name: $award})
WHERE (x:Location OR x:Organization)
  AND EXISTS { (x)-[:LOCATED_IN*0..3]->(:Location:Province {name: $province}) }
RETURN labels(x) AS loai, x.name AS don_vi ORDER BY don_vi
```

| loai | don_vi |
|---|---|
| Entity, Organization, SecurityForce | Bộ Chỉ huy Bộ đội Biên phòng tỉnh Quảng Trị |
| Entity, Organization, Collective | Công an nhân dân vũ trang Vĩnh Linh |
| Entity, Organization, SecurityForce | Công an tỉnh Quảng Trị |
| Entity, Organization, Collective | Du kích Vĩnh Mốc Quảng Trị địa đạo |
| Entity, Organization, Collective | Dân quân xã Hải Phú |
| Entity, Location, District | Huyện Cam Lộ |

_68 dòng._

### Q25. Giải thưởng G được trao tại sự kiện nào, do cơ quan nào trao tặng?

Đường đi: `Event -presents_award-> Award` ; `Award -conferred_by-> Organization`

Tham số: `award` = 'Giải Báo chí Quốc gia'

```cypher
MATCH (a:Award {name: $award})
OPTIONAL MATCH (e:Event)-[:PRESENTS_AWARD]->(a)
OPTIONAL MATCH (a)-[:CONFERRED_BY]->(o)
RETURN collect(DISTINCT e.name) AS le_trao, collect(DISTINCT o.name) AS co_quan_trao
```

| le_trao | co_quan_trao |
|---|---|
|  |  |

_1 dòng._

### Q27. Nhóm phân loại C (kể cả các nhóm con) gồm những entity nào?

Đường đi: `Event -instance_of-> Category` ; `Category -subcategory_of*-> Category`

Tham số: `category` = 'Lễ hội & nghi lễ'

```cypher
MATCH (e)-[:INSTANCE_OF]->(:Category)-[:SUBCATEGORY_OF*0..4]->(c:Category {name: $category})
RETURN DISTINCT e.name AS entity
```

| entity |
|---|
| Lễ hội Vía Bà Linh Sơn Thánh Mẫu |
| Lễ hội Tản Viên Sơn Thánh (Ba Vì) |
| Lễ hội Tây Sơn (Bình Định) |
| Lễ hội Đền Lê Hoàn |
| Lễ hội Đền Quang Trung (Nghệ An) |
| Lễ hội Cổ Loa |

_2,759 dòng._

### Q28. Thống kê số sự kiện theo loại ở từng tỉnh.

Đường đi: `Event -held_in-> Location` ; `Location -located_in*-> Location:Province`

```cypher
MATCH (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province)
RETURN prov.name AS tinh, e.subtype AS loai, count(DISTINCT e) AS so_su_kien
ORDER BY tinh, so_su_kien DESC
```

| tinh | loai | so_su_kien |
|---|---|---|
| Thành phố Cần Thơ | Exhibition | 31 |
| Thành phố Cần Thơ | SportsEvent | 21 |
| Thành phố Cần Thơ | CulturalEvent | 19 |
| Thành phố Cần Thơ | Festival | 19 |
| Thành phố Cần Thơ | Ceremony | 12 |
| Thành phố Cần Thơ | Exam | 11 |

_678 dòng._

### Q30. Các tổ chức của tỉnh cũ X đã tổ chức những sự kiện nào, và tỉnh cũ nay thuộc tỉnh mới nào?

Đường đi: `Event -organized_by-> Organization` ; `Organization -located_in-> Location:Province` ; `Location:Province -merged_into-> Location:Province`

Tham số: `old_province` = 'Tỉnh Quảng Bình'

```cypher
MATCH (e:Event)-[:ORGANIZED_BY]->(o:Organization)-[:LOCATED_IN]->(old:Location:Province {name: $old_province})
OPTIONAL MATCH (old)-[:MERGED_INTO]->(new:Location:Province)
RETURN new.name AS tinh_moi, o.name AS to_chuc, collect(e.name) AS su_kien
```

| tinh_moi | to_chuc | su_kien |
|---|---|---|
| Tỉnh Quảng Trị | Hội đồng nhân dân tỉnh Quảng Bình | Kỳ họp HĐND tỉnh Quảng Bình khóa XVIII nhiệm kỳ 2021-2026 |
| Tỉnh Quảng Trị | Đảng bộ tỉnh Quảng Bình | Đại hội Đảng bộ tỉnh Quảng Bình lần thứ XVIII (2025), Đại hội Đảng bộ tỉnh Quản… |
| Tỉnh Quảng Trị | Sở Giáo dục và Đào tạo tỉnh Quảng Bình | Kỳ thi tuyển sinh lớp 10 THPT Quảng Bình năm 2024, Kỳ thi tuyển sinh lớp 10 THP… |

_3 dòng._

## 8. Hiệu năng và khả năng mở rộng

Thời gian từng stage ở lần chạy đầy đủ gần nhất `20261209_103942` (một máy cá nhân, Neo4j chạy trong Docker cùng máy):

| Stage | Vào | Ra | Giây | Tỷ lệ |
|---|---|---|---|---|
| split_domain | 98,096 |  | 5.7 | 2.3% |
| clean | 84,839 | 84,245 | 12.2 | 5.0% |
| map_nodes |  | 78,075 node | 12.6 | 5.1% |
| resolve | 78,075 | 74,644 | 21.7 | 8.8% |
| extract_relations | 85,056 node | 156,001 cạnh | 79.1 | 32.2% |
| validate | 156,001 cạnh | 156,001 cạnh | 8.6 | 3.5% |
| stats |  |  | 3.2 | 1.3% |
| ontology_doc |  |  | 2.6 | 1.1% |
| query_scope |  |  | 1.5 | 0.6% |
| ingest |  | 85,056 node + 156,001 cạnh | 45.0 | 18.3% |
| export | Neo4j | 85,056 node + 156,001 cạnh (87.5 MB) | 30.1 | 12.3% |
| evaluate |  |  | 23.2 | 9.5% |
| **Tổng** | | | **245.5** (~4.1 phút) | |

- Thông lượng toàn pipeline: ~400 entity đầu vào/giây.
- Ghi Neo4j: ~5,357 node+cạnh/giây (MERGE theo lô 2,000).
- Các stage xử lý trước Neo4j (làm sạch, ánh xạ, gộp, trích quan hệ, validate) đọc/ghi JSONL theo dòng và dùng chỉ mục băm trong bộ nhớ (tra tên, gazetteer hành chính), nên thời gian tăng gần tuyến tính theo số entity; stage chậm nhất là trích quan hệ (nhiều luật trên tên).
- Ghi Neo4j dùng `UNWIND` theo lô + MERGE trên ràng buộc unique `id` (có index), chi phí mỗi bản ghi gần như không đổi khi graph lớn lên; truy vấn tra cứu đi qua index tên và full-text `entity_names`.
- Ước lượng tuyến tính: dữ liệu gấp 10 lần (~1 triệu entity) mất khoảng 41 phút cho một lần chạy đầy đủ trên cùng máy. Giới hạn chính là RAM (các stage giữ toàn bộ node của domain trong bộ nhớ), chưa phải Neo4j.
- Mỗi lần chạy tính lại toàn bộ (full recompute) để kết quả tất định và dọn bản cũ đơn giản. Khi dữ liệu rất lớn có thể chuyển sang chạy tăng dần: chỉ xử lý entity mới/đổi rồi MERGE — cơ chế ingest hiện tại đã hỗ trợ ghi đè theo id.
- Neo4j Community chạy một máy; nếu cần mở rộng ngang (cluster, đọc phân tán) có thể chuyển Neo4j Enterprise/Aura mà không đổi mô hình dữ liệu hay Cypher.

## 9. Mức dùng LLM

- Cạnh tạo bằng LLM (L5): **0**. Toàn bộ quan hệ đến từ L0–L4 (luật, bảng tra, dữ liệu tham chiếu, suy luận) — chạy lại tất định, không tốn chi phí API.
- Entity còn thiếu quan hệ mà câu hỏi `must` cần (ứng viên cho L5): 26,651 (`data/05_graph/residual_l5.jsonl`). Nếu bật L5, đây là phạm vi tối đa phải gọi LLM; kết quả L5 vẫn phải qua stage validate như mọi lớp khác.

## 10. Hạn chế và hướng phát triển

**Hạn chế**

- Dữ liệu đầu vào chỉ có tên + phân loại (không có mô tả, ngày tháng, quan hệ sẵn): phần lớn quan hệ suy từ tên, nên quan hệ cần kiến thức ngoài (nguyên nhân, người tổ chức không nêu trong tên — nhãn [K]) có recall thấp.
- Gộp thực thể dựa trên khóa chuẩn hóa tên + luật tách (năm, địa danh, kỳ): còn sót bản trùng viết khác hẳn nhau và có ca gộp/tách gây tranh cãi (kỳ đơn lẻ so với chuỗi nhiều năm).
- Precision/recall ước lượng trên mẫu nhỏ (100 cạnh/lớp, KTC rộng khoảng ±5–8 điểm); nhãn gold có thể chưa liệt kê đủ quan hệ.
- Thời gian hiệu lực (valid_from/valid_to) chỉ có ở quan hệ hành chính và khi tên chứa năm.

**Hướng phát triển**

- Liên domain: nối với domain khác qua node chung (Location, Organization) — id node hành chính đã chuẩn theo mã đơn vị hành chính.
- Thêm nguồn: Wikidata (thuộc tính P131/P361/P664… đã ánh xạ trong ontology), danh mục cơ quan nhà nước, mô tả bài viết để trích quan hệ [K].
- Bật L5 (LLM) có kiểm soát cho phần residual, với cache theo entity và validate như các lớp khác.
- Cập nhật định kỳ: thêm file vào `inputs` rồi chạy lại; ingest MERGE theo id + dọn node/cạnh cũ theo run_id; nhãn đánh giá được giữ theo id nên chỉ cần gán nhãn phần mẫu mới.
