# Đánh giá relationship tự động so với gold set

> Sinh bằng `python tools/eval_relations.py` (hoặc stage `evaluate`) từ `holdout_sample.csv` và `data/06_validated`. Precision là cận dưới vì nhãn gold có thể chưa đủ.

## Tổng hợp

- **Recall toàn bộ: 58/97 (59.8%)**
- **Recall nhãn [N] (suy được từ tên): 54/72 (75.0%)**
- **Precision (cận dưới): 57/66 (86.4%)**

| Relationship | Gold | Tìm thấy | Recall | Recall [N] | Cạnh tự động | Khớp gold | Precision |
|---|---|---|---|---|---|---|---|
| `located_in` | 38 | 29 | 76% | 81% | 32 | 28 | 88% |
| `held_in` | 19 | 15 | 79% | 93% | 18 | 16 | 89% |
| `part_of` | 17 | 5 | 29% | 43% | 6 | 5 | 83% |
| `affected` | 7 | 4 | 57% | 100% | 3 | 3 | 100% |
| `received_award` | 3 | 3 | 100% | 100% | 3 | 3 | 100% |
| `sub_event_of` | 3 | 1 | 33% | — | 3 | 1 | 33% |
| `organized_by` | 4 | 0 | 0% | 0% | 0 | 0 | — |
| `inaugurates` | 1 | 1 | 100% | 100% | 1 | 1 | 100% |
| `broadcast_by` | 1 | 0 | 0% | — | 0 | 0 | — |
| `commemorates` | 1 | 0 | 0% | 0% | 0 | 0 | — |
| `conferred_by` | 1 | 0 | 0% | — | 0 | 0 | — |
| `edition_of` | 1 | 0 | 0% | 0% | 0 | 0 | — |
| `presents_award` | 1 | 0 | 0% | 0% | 0 | 0 | — |

## Nhãn gold chưa tìm thấy

**located_in** (9)

- Công viên Phú Mỹ Hưng (Hồ Bán Nguyệt) → Thành phố Hồ Chí Minh [K]
- Trạm Y tế xã Xuân Thọ → Xã Xuân Thọ [N]
- Trạm Y tế phường Hà Huy Tập → Phường Hà Huy Tập [N]
- Viện Chiến lược, Chính sách Tài nguyên và Môi trường (ISPONRE) → Thành phố Hà Nội [K]
- Công an xã Tam Sơn → Xã Tam Sơn [N]
- Đồn Biên phòng Vĩnh Gia (Kiên Giang) → Xã Vĩnh Gia [N]
- Hội đồng hương Lâm Đồng tại Hà Nội → Thành phố Hà Nội [N]
- Xã Hồng Phong (Chương Mỹ, Hà Nội) Anh hùng LLVTND → Huyện Chương Mỹ [N]
- Xã Hồng Phong (Chương Mỹ, Hà Nội) Anh hùng LLVTND → Thành phố Hà Nội [N]

**held_in** (4)

- Trận Bồ Đề - Đông Quan 1426-1427 → Thành phố Hà Nội [K]
- Hội nghị Trung ương 10 khóa XIII → Thành phố Hà Nội [K]
- Hội chợ Quốc tế Trang trí Nội thất & Quà tặng (Lifestyle Vietnam) → Thành phố Hồ Chí Minh [K]
- Lễ hội Hát Dậm Quyển Sơn diễn xướng (Hà Nam) → Xã Quyển Sơn [N]

**part_of** (12)

- Nhà Thiếu nhi tỉnh Đắk Nông → Tỉnh Đoàn Đắk Nông [K]
- Kho bạc Nhà nước Kiên Giang → Kho bạc Nhà nước [N]
- Bảo hiểm xã hội cơ sở Hồ Tràm → Bảo hiểm xã hội tỉnh Bà Rịa - Vũng Tàu [K]
- Trung tâm Phát triển quỹ đất thành phố Long Khánh → Ủy ban nhân dân thành phố Long Khánh [K]
- Trung tâm Công nghệ thông tin Tài nguyên và Môi trường tỉnh Nam Định → Sở Tài nguyên và Môi trường Nam Định [K]
- Trung tâm Công nghệ thông tin Tài nguyên và Môi trường tỉnh Kiên Giang → Sở Tài nguyên và Môi trường Kiên Giang [K]
- Viện Chiến lược, Chính sách Tài nguyên và Môi trường (ISPONRE) → Bộ Tài nguyên và Môi trường [K]
- Viện Hóa học - Vật liệu (Viện KHCN Quân sự) → Viện Khoa học và Công nghệ Quân sự [N]
- Đồn Biên phòng Vĩnh Gia (Kiên Giang) → Bộ đội Biên phòng tỉnh Kiên Giang [N]
- Đồn Biên phòng Sín Thầu (Điện Biên) → Bộ đội Biên phòng tỉnh Điện Biên [N]
- Thành Đoàn Thành phố Hồ Chí Minh → Đoàn Thanh niên Cộng sản Hồ Chí Minh [K]
- Hội Nạn nhân chất độc da cam/dioxin tỉnh An Giang → Hội Nạn nhân chất độc da cam/dioxin Việt Nam [K]

**affected** (3)

- Chiến dịch Bồng Sơn - Tam Quan → Tỉnh Bình Định [K]
- Chiến dịch Thượng Đức 1974 → Tỉnh Quảng Nam [K]
- Khởi nghĩa Mai Thúc Loan (Mai Hắc Đế) → Tỉnh Nghệ An [K]

**sub_event_of** (2)

- Trận Bồ Đề - Đông Quan 1426-1427 → Khởi nghĩa Lam Sơn [K]
- Chiến dịch Bồng Sơn - Tam Quan → Kháng chiến chống Mỹ [K]

**organized_by** (4)

- Hội nghị Trung ương 10 khóa XIII → Ban Chấp hành Trung ương Đảng Cộng sản Việt Nam [K]
- Suất diễn rối nước phường rối Yên (Bắc Giang) → Phường rối Yên [N]
- Kỳ thi đánh giá năng lực Đại học Quốc gia TP.HCM (APT) → Đại học Quốc gia Thành phố Hồ Chí Minh [N]
- Đại hội Thi đua yêu nước trong phụ nữ (Hội LHPN Việt Nam) → Hội Liên hiệp Phụ nữ Việt Nam [N]

**broadcast_by** (1)

- Đuổi Hình Bắt Chữ → Đài Truyền hình Thành phố Hồ Chí Minh [K]

**commemorates** (1)

- Lễ hội Đền thờ Đào Duy Từ → Đào Duy Từ [N]

**conferred_by** (1)

- Danh hiệu Anh hùng Lực lượng vũ trang nhân dân → Chủ tịch nước [K]

**edition_of** (1)

- Triển lãm Quốc tế Vietbuild Hải Phòng → Triển lãm Quốc tế Vietbuild [N]

**presents_award** (1)

- Giải thưởng Triển lãm Mỹ thuật Toàn quốc → Triển lãm Mỹ thuật Toàn quốc [N]

## Cạnh tự động không khớp nhãn gold (sai, hoặc gold thiếu)

**located_in** (4)

- Công viên Phú Mỹ Hưng (Hồ Bán Nguyệt) → Thị xã Phú Mỹ (L1/location_in_name)
- Đồn Biên phòng Vĩnh Gia (Kiên Giang) → Tỉnh Kiên Giang (L1/location_in_name)
- Đội du kích Đồng Tháp Mười → Tỉnh Đồng Tháp (L1/location_in_name)
- Xã Hồng Phong (Chương Mỹ, Hà Nội) Anh hùng LLVTND → Huyện Ninh Giang (L1/location_in_name)

**held_in** (2)

- Vụ cháy rừng Vườn quốc gia Tràm Chim năm 2024 (Đồng Tháp) → Vườn quốc gia Tràm Chim (L1/facility_in_event_name)
- Kỳ thi đánh giá năng lực Đại học Quốc gia TP.HCM (APT) → Thành phố Hồ Chí Minh (L1/location_in_name)

**part_of** (1)

- Viện Hóa học - Vật liệu (Viện KHCN Quân sự) → Viện Hóa học (VAST) (L1/unit_of_parent)

**sub_event_of** (2)

- Trận Bồ Đề - Đông Quan 1426-1427 → Chiến dịch Bồ Đề (Liên khu 3) (L1/battle_in_campaign)
- Chiến tranh biên giới Tây Nam 1978-1979 → Biên giới Tây Nam 1978 (L1/parent_event_in_name)

