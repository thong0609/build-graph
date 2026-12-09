# Báo cáo validate graph

> Sinh tự động bởi stage `validate` (`python run_pipeline.py --stages validate`). Không sửa tay. Lần chạy: `20261209_120358`. Cấu hình: `config/validation.yaml`.

## 1. Tổng hợp

| | Vào | Ra | Loại bỏ |
|---|---|---|---|
| Node | 84,998 | 84,998 | 0 |
| Relationship | 155,782 | 155,782 | 0 (0.00%) |

## 2. Vi phạm theo loại kiểm tra

| Kiểm tra | Hành động | Số lượng | Ví dụ |
|---|---|---|---|
| `node_duplicate_id` | fail | 0 | — |
| `node_missing_field` | fail | 0 | — |
| `node_origin_not_allowed` | warn | 0 | — |
| `node_orphan_derived` | drop | 0 | — |
| `node_unknown_property` | warn | 0 | — |
| `node_unknown_type` | fail | 0 | — |
| `rel_admin_level` | drop | 0 | — |
| `rel_bad_confidence` | fail | 0 | — |
| `rel_bad_interval` | drop | 0 | — |
| `rel_cycle` | drop | 0 | — |
| `rel_duplicate` | drop | 0 | — |
| `rel_endpoint_missing` | drop | 0 | — |
| `rel_max_per_source` | drop | 0 | — |
| `rel_method_not_allowed` | warn | 0 | — |
| `rel_missing_property` | fail | 0 | — |
| `rel_missing_source_entity` | warn | 0 | — |
| `rel_pair_not_allowed` | drop | 0 | — |
| `rel_self_loop` | drop | 0 | — |
| `rel_temporal_not_allowed` | drop | 0 | — |
| `rel_unknown_property` | warn | 0 | — |
| `rel_unknown_type` | fail | 0 | — |

Chi tiết từng vi phạm: `data/06_validated/violations.jsonl`.

## 3. Số cạnh theo relationship

| Relationship | Vào | Ra |
|---|---|---|
| `instance_of` | 76,102 | 76,102 |
| `located_in` | 44,695 | 44,695 |
| `part_of` | 14,508 | 14,508 |
| `held_in` | 8,459 | 8,459 |
| `edition_of` | 2,666 | 2,666 |
| `received_award` | 2,510 | 2,510 |
| `affected` | 2,281 | 2,281 |
| `sub_event_of` | 1,181 | 1,181 |
| `organized_by` | 967 | 967 |
| `subcategory_of` | 638 | 638 |
| `inaugurates` | 541 | 541 |
| `applies_to` | 477 | 477 |
| `based_at` | 232 | 232 |
| `broadcast_by` | 122 | 122 |
| `responds_to` | 102 | 102 |
| `presents_award` | 86 | 86 |
| `operated_by` | 69 | 69 |
| `member_of` | 63 | 63 |
| `commemorates` | 54 | 54 |
| `merged_into` | 29 | 29 |

## 4. Quan hệ nghịch đảo

Theo quy ước ontology, graph chỉ lưu chiều chuẩn (con → cha); chiều nghịch đảo là tên dùng khi truy vấn ngược (Cypher đi được cả hai chiều: `(a)<-[:PART_OF]-(b)` = `a has_part b`), không lưu thành cạnh riêng. Nhờ vậy không thể có cặp cạnh xuôi/ngược mâu thuẫn.

| Relationship | Nghịch đảo |
|---|---|
| `part_of` | `has_part` |
| `member_of` | `has_member` |
| `succeeded_by` | `preceded_by` |
| `founded_by` | `founded` |
| `based_at` | `houses` |
| `operated_by` | `operates` |
| `located_in` | `contains` |
| `held_in` | `hosts` |
| `affected` | `affected_by` |
| `applies_to` | `scope_of` |
| `merged_into` | `formed_from` |
| `edition_of` | `has_edition` |
| `sub_event_of` | `has_sub_event` |
| `organized_by` | `organizes` |
| `broadcast_by` | `broadcasts` |
| `inaugurates` | `inaugurated_by` |
| `commemorates` | `commemorated_by` |
| `responds_to` | `responded_by` |
| `caused_by` | `caused` |
| `presents_award` | `presented_at` |
| `received_award` | `awarded_to` |
| `conferred_by` | `confers` |
| `instance_of` | `has_instance` |
| `subcategory_of` | `has_subcategory` |
| `participates_in` | `has_participant` |
| `sponsors` | `sponsored_by` |
| `works_for` | `employs` |

Không có vấn đề về tên nghịch đảo.

## 5. Precision theo lớp (kiểm tra tay)

Mẫu: `docs/review/relation_sample_<lớp>.csv`, 100 cạnh mỗi lớp, chia đều theo relationship type, seed cố định. Điền cột `correct` (1 = đúng, 0 = sai) rồi chạy lại stage; nhãn được giữ qua các lần chạy.

| Lớp | Mẫu | Đã gán nhãn | Đúng | Precision | Khoảng tin cậy 95% (Wilson) |
|---|---|---|---|---|---|
| L0 | 100 | 100 | 99 | 99.0% | 94.6–99.8% |
| L1 | 100 | 100 | 93 | 93.0% | 86.3–96.6% |
| L2 | 100 | 100 | 97 | 97.0% | 91.5–99.0% |
| L3 | 100 | 100 | 100 | 100.0% | 96.3–100.0% |
| L4 | 100 | 100 | 99 | 99.0% | 94.6–99.8% |

**L0** theo relationship: `instance_of` 99/100

**L1** theo relationship: `affected` 10/10, `applies_to` 9/9, `based_at` 8/9, `commemorates` 5/6, `edition_of` 8/8, `held_in` 7/8, `inaugurates` 8/8, `located_in` 7/7, `operated_by` 2/3, `organized_by` 6/7, `part_of` 4/6, `presents_award` 6/6, `received_award` 6/6, `responds_to` 5/5, `sub_event_of` 2/2

**L2** theo relationship: `broadcast_by` 97/100

**L3** theo relationship: `located_in` 71/71, `merged_into` 29/29

**L4** theo relationship: `affected` 1/1, `broadcast_by` 1/1, `edition_of` 19/19, `located_in` 18/18, `member_of` 18/18, `organized_by` 17/18, `part_of` 11/11, `sub_event_of` 14/14
