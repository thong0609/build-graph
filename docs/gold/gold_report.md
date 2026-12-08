# Báo cáo gold set

> Sinh tự động từ `docs/gold/gold_sample.csv` bằng `python tools/gold_report.py`. Người gán nhãn: gán tay (200)

## Tổng quan

- 200 entity, 168 entity có ít nhất 1 quan hệ (84%)
- 295 quan hệ: **[N] từ tên/taxonomy 211 (71%)**, **[K] cần tri thức ngoài 84 (28%)**
- Quan hệ không có trong ontology: 0; sai định dạng: 0

## Quan hệ theo loại

| Relationship | [N] | [K] | Tổng |
|---|---|---|---|
| `located_in` | 87 | 11 | 98 |
| `held_in` | 36 | 10 | 46 |
| `part_of` | 26 | 20 | 46 |
| `organized_by` | 8 | 10 | 18 |
| `affected` | 8 | 10 | 18 |
| `sub_event_of` | 1 | 14 | 15 |
| `edition_of` | 10 | 0 | 10 |
| `conferred_by` | 1 | 5 | 6 |
| `commemorates` | 6 | 0 | 6 |
| `presents_award` | 6 | 0 | 6 |
| `inaugurates` | 5 | 0 | 5 |
| `received_award` | 5 | 0 | 5 |
| `based_at` | 3 | 0 | 3 |
| `founded_by` | 3 | 0 | 3 |
| `broadcast_by` | 0 | 2 | 2 |
| `operated_by` | 1 | 1 | 2 |
| `responds_to` | 1 | 1 | 2 |
| `participates_in` | 1 | 0 | 1 |
| `succeeded_by` | 1 | 0 | 1 |
| `applies_to` | 1 | 0 | 1 |
| `caused_by` | 1 | 0 | 1 |

## Theo node type

| Node type | [N] | [K] |
|---|---|---|
| Award | 3 | 5 |
| Event | 82 | 47 |
| Facility | 33 | 9 |
| Organization | 81 | 23 |
| reify | 12 | 0 |

## Ontology còn thiếu (ontology_gap) (0 lượt, 0 loại)

| Nội dung | Số entity | Ví dụ |
|---|---|---|

## So với kết quả pipeline (data/03_nodes)

- **Node type đúng: 195/200 (97.5%)**
- **is_series đúng: 89/93 (95.7%)** (trên các entity Event)

### Node type sai

| Entity | Kỳ vọng | Pipeline |
|---|---|---|
| Lễ trao khăn quàng (kết nạp Đội) | NonEntity | Event:Ceremony |
| Văn nghệ Chủ Nhật | Event:TVProgram | Event:CulturalEvent |
| Toàn quốc kháng chiến đêm 19/12/1946 | Event:MilitaryConflict | Event:War |
| Vườn thú Hà Nội (khu nuôi culi) | NonEntity | Facility:Zoo |
| Vườn thú Hà Nội / Thảo Cầm Viên - cá thể voọc, vượn, culi nuôi nhốt | NonEntity | Facility:Zoo |

### is_series sai

| Entity | Kỳ vọng | Pipeline |
|---|---|---|
| Chương trình Trái tim tình nguyện | yes | no |
| Hội thảo Quản lý vận hành nhà chung cư Việt Nam | no | yes |
| Văn nghệ Chủ Nhật | yes | no |
| Đen Vâu (Show Của Đen) | no | yes |
