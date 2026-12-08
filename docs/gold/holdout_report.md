# Báo cáo gold set

> Sinh tự động từ `docs/gold/holdout_sample.csv` bằng `python tools/gold_report.py`. Người gán nhãn: gán tay (holdout; node type + is_series; relationship gán mù, không xem output hệ thống) (80)

## Tổng quan

- 80 entity, 68 entity có ít nhất 1 quan hệ (85%)
- 97 quan hệ: **[N] từ tên/taxonomy 72 (74%)**, **[K] cần tri thức ngoài 25 (25%)**
- Quan hệ không có trong ontology: 0; sai định dạng: 0

## Quan hệ theo loại

| Relationship | [N] | [K] | Tổng |
|---|---|---|---|
| `located_in` | 36 | 2 | 38 |
| `held_in` | 15 | 4 | 19 |
| `part_of` | 7 | 10 | 17 |
| `affected` | 4 | 3 | 7 |
| `organized_by` | 3 | 1 | 4 |
| `sub_event_of` | 0 | 3 | 3 |
| `received_award` | 3 | 0 | 3 |
| `edition_of` | 1 | 0 | 1 |
| `commemorates` | 1 | 0 | 1 |
| `presents_award` | 1 | 0 | 1 |
| `conferred_by` | 0 | 1 | 1 |
| `broadcast_by` | 0 | 1 | 1 |
| `inaugurates` | 1 | 0 | 1 |

## Theo node type

| Node type | [N] | [K] |
|---|---|---|
| Award | 1 | 1 |
| Event | 25 | 12 |
| Facility | 8 | 2 |
| Organization | 31 | 10 |
| reify | 7 | 0 |

## Ontology còn thiếu (ontology_gap) (0 lượt, 0 loại)

| Nội dung | Số entity | Ví dụ |
|---|---|---|

## So với kết quả pipeline (data/03_nodes)

- **Node type đúng: 79/80 (98.8%)**
- **is_series đúng: 33/33 (100.0%)** (trên các entity Event)

### Node type sai

| Entity | Kỳ vọng | Pipeline |
|---|---|---|
| Lễ cúng đầy tháng người Thái | NonEntity | Event:Ceremony |
