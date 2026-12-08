# Thử nghiệm Wikidata (lớp L3) — kết quả

> Sinh bởi `python tools/wikidata_pilot.py` (cache `data/wikidata/cache.json`, chạy lại không gọi mạng với `--offline`). Chưa đưa vào pipeline chính.

## Tổng quan

- Mẫu: **320 entity** (phân tầng theo nhóm, seed 7); lệnh gọi Wikidata lần này: 0.
- Khớp được QID: **62/320 (19%)**; độ chính xác khớp (chấm tay): 58/62 (94%).
  - Khớp chặt (nhãn/alias trùng tên): 59, chấm tay 56/59 (95%); khớp gần đúng (nhãn có thêm 'Việt Nam' hoặc phần định danh sau dấu phẩy, ứng viên phải gắn với Việt Nam): 3, chấm tay 2/3 (67%).
- Quan hệ đọc được từ các QID đã khớp: 63; trong đó **mới (chưa có trong graph): 21**, đã có: 3, đích không có trong graph: 29, đích không duy nhất: 8, sai cặp ontology: 0.
- Độ chính xác quan hệ mới (chấm tay): 21/21 (100%).

## Theo nhóm

| Nhóm | Mẫu | Khớp QID | Tỷ lệ | Quan hệ mới |
|---|---|---|---|---|
| Chiến tranh | 42 | 9 | 21% | 5 |
| Xung đột quân sự | 3 | 1 | 33% | 1 |
| Khởi nghĩa | 30 | 11 | 37% | 1 |
| Chiến dịch quân sự | 40 | 9 | 22% | 1 |
| Trận đánh | 40 | 7 | 18% | 1 |
| Thảm họa / sự cố | 30 | 0 | 0% | 0 |
| Dịch bệnh | 15 | 0 | 0% | 0 |
| Biểu tình | 15 | 0 | 0% | 0 |
| Sự kiện thể thao lớn | 20 | 1 | 5% | 0 |
| Cơ quan trung ương | 40 | 19 | 48% | 11 |
| Báo / đài | 15 | 2 | 13% | 0 |
| Ngẫu nhiên (đối chứng) | 30 | 3 | 10% | 1 |

## Lý do không khớp

| Trạng thái | Số entity |
|---|---|
| không có kết quả tìm kiếm | 235 |
| khớp (chặt) | 59 |
| không có ứng viên trùng tên | 16 |
| năm lệch (bỏ) | 5 |
| khớp (gần đúng) | 3 |
| nhiều ứng viên trùng tên (bỏ) | 2 |

## Quan hệ mới theo loại

| Quan hệ | Thuộc tính Wikidata | Số cạnh |
|---|---|---|
| `located_in` | P159 | 8 |
| `sub_event_of` | P361 | 6 |
| `held_in` | P276 | 3 |
| `part_of` | P749 | 2 |
| `succeeded_by` | P1366 | 1 |
| `located_in` | P131 | 1 |

## Ví dụ quan hệ mới

- Chiến tranh Đông Dương lần thứ ba (chống Khmer Đỏ và Trung Quốc 1979) —sub_event_of→ Chiến tranh Đông Dương (P361, Q796498) ✔
- Chiến tranh biên giới phía Bắc 1979 —sub_event_of→ Chiến tranh Đông Dương lần thứ ba (chống Khmer Đỏ và Trung Quốc 1979) (P361, Q623171) ✔
- Chiến tranh Đông Dương lần thứ nhất —sub_event_of→ Chiến tranh Đông Dương (P361, Q748780) ✔
- Kháng chiến chống Pháp (1945-1954) —sub_event_of→ Chiến tranh Đông Dương (P361, Q748780) ✔
- Chiến tranh biên giới Tây Nam 1978-1979 —sub_event_of→ Chiến tranh Đông Dương lần thứ ba (chống Khmer Đỏ và Trung Quốc 1979) (P361, Q635533) ✔
- Chiến tranh biên giới Việt - Trung (1979-1989) —sub_event_of→ Chiến tranh Đông Dương lần thứ ba (chống Khmer Đỏ và Trung Quốc 1979) (P361, Q623171) ✔
- Khởi nghĩa Lê Văn Khôi (1833-1835) —held_in→ Nam Bộ (P276, Q6507837) ✔
- Chiến dịch Hòa Bình 1951-1952 —held_in→ Tỉnh Hoà Bình (P276, Q4871237) ✔
- Trận Đắk Tô (Đồi 875) 1967 —held_in→ Tỉnh Kon Tum (P276, Q901263) ✔
- Cục Phòng vệ Thương mại (Bộ Công Thương) —located_in→ Quận Hoàn Kiếm (P159, Q115483388) ✔
- Bộ Tài nguyên và Môi trường —located_in→ Thành phố Hà Nội (P159, Q10743678) ✔
- Bộ Tài nguyên và Môi trường —succeeded_by→ Bộ Nông nghiệp và Môi trường (P1366, Q10743678) ✔
- Cục Tài chính Doanh nghiệp (Bộ Tài chính) —located_in→ Quận Hoàn Kiếm (P159, Q124331722) ✔
- Bộ Ngoại giao —located_in→ Thành phố Hà Nội (P159, Q6867039) ✔
- Tổng cục Thể dục Thể thao —part_of→ Bộ Văn hóa, Thể thao và Du lịch (P749, Q16480159) ✔
- Bộ Thông tin và Truyền thông —located_in→ Thành phố Hà Nội (P159, Q6867211) ✔
- Tổng cục Du lịch —part_of→ Bộ Văn hóa, Thể thao và Du lịch (P749, Q16919087) ✔
- Bộ Dân tộc và Tôn giáo —located_in→ Thành phố Hà Nội (P159, Q10843005) ✔
- Bộ Y tế —located_in→ Thành phố Hà Nội (P131, Q6867111) ✔
- Bộ Khoa học và Công nghệ —located_in→ Thành phố Hà Nội (P159, Q10743658) ✔
- Thanh tra Chính phủ —located_in→ Thành phố Hà Nội (P159, Q10824992) ✔
