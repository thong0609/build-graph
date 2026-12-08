# Đánh giá relationship tự động so với gold set

> Sinh bằng `python tools/eval_relations.py` (hoặc stage `evaluate`) từ `gold_sample.csv` và `data/06_validated`. Precision là cận dưới vì nhãn gold có thể chưa đủ.

## Tổng hợp

- **Recall toàn bộ: 174/295 (59.0%)**
- **Recall nhãn [N] (suy được từ tên): 152/211 (72.0%)**
- **Precision (cận dưới): 159/194 (82.0%)**

| Relationship | Gold | Tìm thấy | Recall | Recall [N] | Cạnh tự động | Khớp gold | Precision |
|---|---|---|---|---|---|---|---|
| `located_in` | 98 | 81 | 83% | 87% | 71 | 68 | 96% |
| `held_in` | 46 | 34 | 74% | 89% | 35 | 32 | 91% |
| `part_of` | 46 | 21 | 46% | 46% | 34 | 21 | 62% |
| `sub_event_of` | 15 | 6 | 40% | 100% | 10 | 6 | 60% |
| `affected` | 18 | 6 | 33% | 62% | 6 | 6 | 100% |
| `organized_by` | 18 | 3 | 17% | 38% | 5 | 3 | 60% |
| `edition_of` | 10 | 8 | 80% | 80% | 10 | 8 | 80% |
| `received_award` | 5 | 5 | 100% | 100% | 7 | 5 | 71% |
| `inaugurates` | 5 | 5 | 100% | 100% | 5 | 5 | 100% |
| `presents_award` | 6 | 2 | 33% | 33% | 2 | 2 | 100% |
| `responds_to` | 2 | 0 | 0% | 0% | 4 | 0 | 0% |
| `commemorates` | 6 | 0 | 0% | 0% | 0 | 0 | — |
| `conferred_by` | 6 | 0 | 0% | 0% | 0 | 0 | — |
| `based_at` | 3 | 2 | 67% | 67% | 2 | 2 | 100% |
| `founded_by` | 3 | 0 | 0% | 0% | 0 | 0 | — |
| `broadcast_by` | 2 | 0 | 0% | — | 1 | 0 | 0% |
| `operated_by` | 2 | 0 | 0% | 0% | 1 | 0 | 0% |
| `applies_to` | 1 | 1 | 100% | 100% | 1 | 1 | 100% |
| `succeeded_by` | 1 | 0 | 0% | 0% | 0 | 0 | — |
| `caused_by` | 1 | 0 | 0% | 0% | 0 | 0 | — |
| `participates_in` | 1 | 0 | 0% | 0% | 0 | 0 | — |

## Nhãn gold chưa tìm thấy

**located_in** (17)

- Thư viện Bảo tàng Dân tộc học Việt Nam → Thành phố Hà Nội [K]
- Khu du lịch Văn hóa Phương Nam (Đồng Tháp) → Tỉnh Đồng Tháp (entity không có trong graph)
- Phòng trà We (TP.HCM) → Thành phố Hồ Chí Minh (entity không có trong graph)
- Trung tâm Cứu hộ Linh trưởng Nguy cấp Cúc Phương (EPRC) → Tỉnh Ninh Bình [K]
- Trường THPT Thái Phúc (Hưng Yên) → Tỉnh Hưng Yên [N]
- Trường PTDTBT-THCS Đăk Ring (Kon Tum) → Xã Đăk Ring [N]
- Đội Thủ tục Hải quan cảng Cái Mép → Tỉnh Bà Rịa - Vũng Tàu [K]
- UBND xã Minh Khai → Xã Minh Khai [N]
- Tổ chức Brot für die Welt / Diakonie tại Việt Nam → Việt Nam [N]
- Tổ chức Adventist Development and Relief Agency (ADRA) tại Việt Nam → Việt Nam [N]
- Tổ chức Marine Stewardship Council (MSC) tại Việt Nam → Việt Nam [N]
- Tổ chức Free the Bears tại Việt Nam → Việt Nam [N]
- Antara → Indonesia [K]
- Viện Y học lao động và Vệ sinh môi trường → Thành phố Hà Nội [K]
- Sư đoàn Phòng không 363 → Thành phố Hải Phòng [K]
- KNCV Tuberculosis Foundation Việt Nam → Việt Nam [N]
- Xã Hải Thanh (Tĩnh Gia, Thanh Hóa) Anh hùng LLVTND → Huyện Tĩnh Gia [N]

**held_in** (12)

- Trận Vũng Rô 1965 → Tỉnh Phú Yên [K]
- Lễ khởi công Trung tâm dữ liệu Viettel Hòa Lạc → Thành phố Hà Nội [K]
- Lễ khánh thành cầu Nhật Tân → Thành phố Hà Nội [K]
- Vietnam Motor Show → Thành phố Hồ Chí Minh [K]
- Sự cố thẩm mỹ viện Cát Tường (2013) → Thành phố Hà Nội [K]
- Hội Sách Đường Sách Nguyễn Văn Bình TP HCM → Đường sách Nguyễn Văn Bình [N]
- Lễ Đền tháp Chăm Pô Inư Nưgar (Phú Yên) → Đền tháp Pô Inư Nưgar [N]
- Trận Ngọc Hồi - Đống Đa 1789 → Thành phố Hà Nội [K]
- Trận thành Gia Định (1859) → Thành phố Hồ Chí Minh [K]
- Trận Hàm Rồng (cầu Hàm Rồng) 1965 → Tỉnh Thanh Hóa [K]
- Vụ Đồng Tâm (Mỹ Đức, Hà Nội) → Xã Đồng Tâm [N]
- Giải Golf Asian Tour - Vietnam (chặng Asian Tour tại VN) → Việt Nam [N]

**part_of** (25)

- Cung Văn hóa Lao động tỉnh Bắc Ninh → Liên đoàn Lao động tỉnh Bắc Ninh [K]
- Nhà tù Côn Đảo - Trại Phú Hải → Nhà tù Côn Đảo [N]
- Thư viện Bảo tàng Dân tộc học Việt Nam → Bảo tàng Dân tộc học Việt Nam [N]
- Công viên nghệ thuật rừng Central Forest — Vinhomes Golden City → Vinhomes Golden City [N]
- Trung tâm Văn hóa - Thể thao huyện An Dương (Hải Phòng) → UBND huyện An Dương [N]
- Trường THPT Thái Phúc (Hưng Yên) → Sở Giáo dục và Đào tạo Hưng Yên [N]
- BV Hùng Vương TP HCM → Sở Y tế TP.HCM [K]
- Tổ chức Brot für die Welt / Diakonie tại Việt Nam → Diakonie Deutschland [N]
- Tổ chức Adventist Development and Relief Agency (ADRA) tại Việt Nam → ADRA International [N]
- Trung tâm Dữ liệu các Tổ chức Phi chính phủ (VUFO-NGO Resource Centre) → Liên hiệp các tổ chức hữu nghị Việt Nam (VUFO) [N]
- Tạp chí Dệt may và Thời trang Việt Nam → Tập đoàn Dệt may Việt Nam [K]
- Tạp chí Tâm lý học → Viện Tâm lý học [K]
- Báo điện tử Đời sống & Pháp luật → Hội Luật gia Việt Nam [K]
- Trung tâm Phát triển quỹ đất tỉnh Sóc Trăng → Sở Tài nguyên và Môi trường Sóc Trăng [K]
- Trung tâm Kỹ thuật Tài nguyên và Môi trường tỉnh Bình Dương → Sở Tài nguyên và Môi trường Bình Dương [N]
- Chi nhánh Văn phòng Đăng ký đất đai huyện Nhơn Trạch → Văn phòng Đăng ký đất đai tỉnh Đồng Nai [K]
- Viện Y học lao động và Vệ sinh môi trường → Bộ Y tế [K]
- Viện Tự động hóa và Điều khiển (ĐH Đà Nẵng) → Đại học Đà Nẵng [N]
- Sư đoàn Phòng không 363 → Quân chủng Phòng không - Không quân [K]
- Công an xã Hưng Mỹ (Vĩnh Long) → Công an tỉnh Vĩnh Long [N]
- Công an xã Yên Cường (Ninh Bình) → Công an tỉnh Ninh Bình [N]
- Quỹ Mái ấm Công đoàn TP. Hà Nội → Liên đoàn Lao động TP. Hà Nội [N]
- Trung tâm Hỗ trợ Xã hội TP.HCM (tiếp nhận người lang thang) → Sở Lao động - Thương binh và Xã hội TP.HCM [K]
- Trung tâm Công tác xã hội tỉnh Lạng Sơn → Sở Lao động - Thương binh và Xã hội Lạng Sơn [K]
- Lữ đoàn Thông tin 132 (Binh chủng Thông tin) → Binh chủng Thông tin liên lạc [N]

**sub_event_of** (9)

- Trận Long Khánh (1975) → Tổng tiến công và nổi dậy mùa Xuân 1975 [K]
- Trận Điện Biên Phủ trên không (Hà Nội 12 ngày đêm, 1972) → Kháng chiến chống Mỹ [K]
- Trận Cầu Công Lý (biệt động Sài Gòn) → Kháng chiến chống Mỹ [K]
- Đại dịch COVID-19 tại Việt Nam → Đại dịch COVID-19 [K]
- Chiến dịch Hồ Chí Minh tháng 4/1975 → Tổng tiến công và nổi dậy mùa Xuân 1975 [K]
- Trận Ngọc Hồi - Đống Đa 1789 → Kháng chiến chống quân Thanh 1789 [K]
- Trận thành Gia Định (1859) → Chiến tranh Pháp - Đại Nam [K]
- Cuộc chiến đấu 60 ngày đêm bảo vệ Hà Nội 1946-1947 → Kháng chiến chống Pháp [K]
- Toàn quốc kháng chiến đêm 19/12/1946 → Kháng chiến chống Pháp [K]

**affected** (12)

- Sự cố ô nhiễm nước biển Vũng Áng (Hà Tĩnh, sau Formosa) → Tỉnh Quảng Bình [K]
- Sự cố ô nhiễm nước biển Vũng Áng (Hà Tĩnh, sau Formosa) → Tỉnh Quảng Trị [K]
- Sự cố ô nhiễm nước biển Vũng Áng (Hà Tĩnh, sau Formosa) → Tỉnh Thừa Thiên Huế [K]
- Dịch cúm gia cầm A/H5N1 (lây sang người) tại Việt Nam → Việt Nam [N]
- Dịch tả 1850 (đại dịch tả) tại Việt Nam → Việt Nam [N]
- Đại dịch COVID-19 tại Việt Nam → Việt Nam [N]
- Chiến dịch Trị Thiên 1972 → Tỉnh Thừa Thiên Huế [K]
- Chiến dịch Delaware (A Sầu, Mỹ 1968) → Tỉnh Thừa Thiên Huế [K]
- Chiến dịch Hồ Chí Minh tháng 4/1975 → Thành phố Hồ Chí Minh [K]
- Chiến dịch Bình Trị Thiên 1972 → Tỉnh Quảng Trị [K]
- Chiến dịch Bình Trị Thiên 1972 → Tỉnh Thừa Thiên Huế [K]
- Toàn quốc kháng chiến đêm 19/12/1946 → Thành phố Hà Nội [K]

**organized_by** (15)

- Chương trình Phòng chống tội phạm mua bán người → Chính phủ [K]
- Lễ trao khăn quàng (kết nạp Đội) → Đội Thiếu niên Tiền phong Hồ Chí Minh [K]
- Lễ khởi công Trung tâm dữ liệu Viettel Hòa Lạc → Viettel [N]
- Vietnam Motor Show → Hiệp hội các nhà sản xuất ô tô Việt Nam (VAMA) [K]
- Hội nghị Điện quang và Y học hạt nhân Việt Nam → Hội Điện quang và Y học hạt nhân Việt Nam [K]
- Hội nghị toàn quốc các cơ quan nội chính 2021 → Ban Nội chính Trung ương [K]
- Liên hoan phim Sinh viên Quốc tế (Trường ĐH SK-ĐA Hà Nội) → Trường Đại học Sân khấu - Điện ảnh Hà Nội [N]
- VTV Awards 2024 (Ấn tượng VTV) → Đài Truyền hình Việt Nam [N]
- Kỳ thi Cambridge English (KET/PET/FCE) → Cambridge Assessment English [K]
- Sàn Giao dịch Việc làm Quảng Ninh → Trung tâm Dịch vụ Việc làm Quảng Ninh [K]
- Đại hội Giới trẻ Giáo tỉnh Hà Nội → Giáo tỉnh Hà Nội [N]
- Bầu cử đại biểu Quốc hội khóa XIV (2016) → Hội đồng Bầu cử Quốc gia [K]
- Hội nghị Cấp cao Pháp ngữ lần thứ 7 tại Hà Nội (1997) → Tổ chức Quốc tế Pháp ngữ [K]
- Lễ xuất quân Bệnh viện dã chiến cấp 2 số 1 gìn giữ hòa bình Liên Hợp Quốc (2018) → Bộ Quốc phòng [K]
- Giải Golf Asian Tour - Vietnam (chặng Asian Tour tại VN) → Asian Tour [N]

**edition_of** (2)

- Hội nghị Cấp cao Pháp ngữ lần thứ 7 tại Hà Nội (1997) → Hội nghị Cấp cao Pháp ngữ [N]
- Kỳ họp thứ nhất Quốc hội khóa II (1960) → Quốc hội khóa II [N]

**presents_award** (4)

- Giải thưởng VĐV vô địch giải Lân Sư Rồng toàn quốc → Giải Vô địch Lân Sư Rồng toàn quốc [N]
- VTV Awards 2024 (Ấn tượng VTV) → Giải thưởng VTV Awards [N]
- Lễ phong tặng danh hiệu Nhà giáo Nhân dân, Nhà giáo Ưu tú lần thứ XV (2021) → Danh hiệu Nhà giáo Nhân dân [N]
- Lễ phong tặng danh hiệu Nhà giáo Nhân dân, Nhà giáo Ưu tú lần thứ XV (2021) → Danh hiệu Nhà giáo Ưu tú [N]

**responds_to** (2)

- Chiến dịch cứu nạn vụ chìm sà lan / tàu trên sông Soài Rạp → Vụ chìm sà lan trên sông Soài Rạp [N]
- Biểu tình phản đối Formosa 2016 → Sự cố ô nhiễm biển Vũng Áng 2016 [K]

**commemorates** (6)

- Lễ giỗ tổ nghề làm nem chua (Thanh Hóa) → Tổ nghề làm nem chua [N]
- Lễ hội Đền thờ Tản Đà / danh nhân văn hóa cận đại → Tản Đà [N]
- Lễ hội Đền thờ Đức Thánh Tam Giang (Trương Hống Trương Hát, Bắc Ninh/Bắc Giang) → Trương Hống [N]
- Lễ hội Đền thờ Đức Thánh Tam Giang (Trương Hống Trương Hát, Bắc Ninh/Bắc Giang) → Trương Hát [N]
- Lễ kỷ niệm 50 năm Ngày ký Hiệp định Genève (2004) → Hiệp định Genève 1954 [N]
- Phong trào để tang Phan Châu Trinh 1926 → Phan Châu Trinh [N]

**conferred_by** (6)

- Giải thưởng Truyền hình ASEAN (ASEAN ITA - Innovation in Telecasting) → ASEAN [K]
- Giải thưởng Doanh nhân trẻ Việt Nam tiêu biểu - Cúp Sao Đỏ → Hội Doanh nhân trẻ Việt Nam [K]
- Huân chương Lao động (hạng Nhất/Nhì/Ba) → Chủ tịch nước [K]
- Bằng khen của Thủ tướng Chính phủ → Thủ tướng Chính phủ [N]
- Danh hiệu Bà mẹ Việt Nam anh hùng → Chủ tịch nước [K]
- Huân chương Chiến công (hạng Nhất/Nhì/Ba) → Chủ tịch nước [K]

**based_at** (1)

- Trung tâm Cứu hộ Linh trưởng Nguy cấp Cúc Phương (EPRC) → Vườn quốc gia Cúc Phương [N]

**founded_by** (3)

- Thư viện tư nhân Phan Đình Kỳ (Quảng Nam) → Phan Đình Kỳ [N]
- ICISE Quy Nhơn — Trần Thanh Vân & Lê Kim Ngọc sáng lập → Trần Thanh Vân [N]
- ICISE Quy Nhơn — Trần Thanh Vân & Lê Kim Ngọc sáng lập → Lê Kim Ngọc [N]

**broadcast_by** (2)

- Văn nghệ Chủ Nhật → Đài Truyền hình Việt Nam [K]
- Vua Tiếng Việt mùa 2 → Đài Truyền hình Việt Nam [K]

**operated_by** (2)

- Công viên nước Vịnh Phú Quốc (Aquatopia) → Sun Group (entity không có trong graph)
- Công viên nghệ thuật rừng Central Forest — Vinhomes Golden City → Vinhomes [N]

**succeeded_by** (1)

- Xí nghiệp Liên hợp Sông Đà (tiền thân Tổng công ty Sông Đà) → Tổng công ty Sông Đà [N]

**caused_by** (1)

- Sự cố ô nhiễm nước biển Vũng Áng (Hà Tĩnh, sau Formosa) → Formosa Hà Tĩnh [N]

**participates_in** (1)

- Lễ xuất quân Bệnh viện dã chiến cấp 2 số 1 gìn giữ hòa bình Liên Hợp Quốc (2018) → Bệnh viện dã chiến cấp 2 số 1 [N]

## Cạnh tự động không khớp nhãn gold (sai, hoặc gold thiếu)

**located_in** (3)

- Vườn thú Hà Nội (khu nuôi culi) → Thành phố Hà Nội (L1/location_in_name)
- Vườn thú Hà Nội / Thảo Cầm Viên - cá thể voọc, vượn, culi nuôi nhốt → Thành phố Hà Nội (L1/location_in_name)
- Trường THPT Thái Phúc (Hưng Yên) → Xã Thái Phúc (L1/location_in_name)

**held_in** (3)

- Lễ Đền tháp Chăm Pô Inư Nưgar (Phú Yên) → Đền tháp Chăm Pô Inư Nưgar (L1/site_in_event_name)
- Lễ hội Đền thờ Đức Thánh Tam Giang (Trương Hống Trương Hát, Bắc Ninh/Bắc Giang) → Đền thờ Đức Thánh Tam Giang (L1/site_in_event_name)
- Đại hội Giới trẻ Giáo tỉnh Hà Nội → Thành phố Hà Nội (L1/location_in_name)

**part_of** (13)

- Trung tâm Văn hóa - Thể thao huyện An Dương (Hải Phòng) → Ủy ban nhân dân quận An Dương (L4/template:district_unit_to_dpc)
- Nhà hát Nghệ thuật tỉnh Quảng Ngãi → Sở Văn hóa, Thể thao và Du lịch tỉnh Quảng Ngãi (L4/template:provincial_culture_to_dcst)
- Nhà hát Nghệ thuật Truyền thống tỉnh Bình Định (Đoàn Tuồng Đào Tấn) → Sở Văn hóa, Thể thao và Du lịch tỉnh Bình Định (L4/template:provincial_culture_to_dcst)
- Trường THPT Thái Phúc (Hưng Yên) → Sở Giáo dục và Đào tạo tỉnh Thái Bình (L4/template:high_school_to_doet)
- UBND phường Vĩnh Mỹ → UBND thành phố Châu Đốc (L4/agency_hierarchy)
- UBND xã Tân Kỳ (Nghệ An) → UBND huyện Tân Kỳ (L4/agency_hierarchy)
- UBND phường Bắc Nha Trang → Ủy ban nhân dân tỉnh Khánh Hòa (L4/agency_hierarchy)
- Trung tâm Y tế huyện Đông Giang → Sở Y tế tỉnh Quảng Nam (L4/agency_hierarchy)
- Tổ chức Brot für die Welt / Diakonie tại Việt Nam → Brot für die Welt / Diakonie (L1/ingo_country_office)
- Tổ chức Adventist Development and Relief Agency (ADRA) tại Việt Nam → Adventist Development and Relief Agency (L1/ingo_country_office)
- Công an xã Hưng Mỹ (Vĩnh Long) → Công an huyện Châu Thành tỉnh Trà Vinh (L4/agency_hierarchy)
- Công an phường Ái Quốc → Công an thành phố Hải Dương (L4/agency_hierarchy)
- Công an xã Yên Cường (Ninh Bình) → Công an huyện Ý Yên (Nam Định) (L4/agency_hierarchy)

**sub_event_of** (4)

- Trận Long Khánh (1975) → Kháng chiến chống Mỹ cứu nước (1954-1975) (L4/within_war_years)
- Trận Điện Biên Phủ trên không (Hà Nội 12 ngày đêm, 1972) → Chiến dịch Điện Biên Phủ trên không 1972 (L1/battle_in_campaign)
- Chiến dịch Hồ Chí Minh tháng 4/1975 → Kháng chiến chống Mỹ cứu nước (1954-1975) (L4/within_war_years)
- Trận thành Gia Định (1859) → Chiến tranh chống Pháp xâm lược (1858-1884) (L4/within_war_years)

**organized_by** (2)

- Liên hoan Câu lạc bộ Đờn ca tài tử Nam Bộ → Câu lạc bộ Đờn ca tài tử Nam Bộ (L1/org_in_event_name)
- Lễ xuất quân Bệnh viện dã chiến cấp 2 số 1 gìn giữ hòa bình Liên Hợp Quốc (2018) → Bệnh viện dã chiến cấp 2 (Cục Gìn giữ hòa bình Việt Nam) (L1/org_in_event_name)

**edition_of** (2)

- Hội nghị toàn quốc các cơ quan nội chính 2021 → Hội nghị Toàn quốc các Cơ quan Nội chính (L1/edition_marker)
- Kỳ họp thứ nhất Quốc hội khóa II (1960) → Kỳ họp thứ nhất Quốc hội (L4/derived_series)

**received_award** (2)

- Sư đoàn Phòng không 363 → Danh hiệu Anh hùng Lực lượng vũ trang nhân dân (L1/reify_award_conferral)
- Công an tỉnh Tây Ninh → Danh hiệu Anh hùng Lực lượng vũ trang nhân dân (L1/reify_award_conferral)

**responds_to** (4)

- Biểu tình phản đối Formosa 2016 → Sự cố môi trường biển Formosa Hà Tĩnh (cá chết miền Trung, 2016) (L1/response_cue)
- Biểu tình phản đối Formosa 2016 → Vụ Formosa xả thải biển Hà Tĩnh 2016 (L1/response_cue)
- Biểu tình phản đối Formosa 2016 → Sự cố môi trường biển Formosa (Hà Tĩnh, 2016) (L1/response_cue)
- Biểu tình phản đối Formosa 2016 → Sự cố Formosa xả thải biển miền Trung 2016 (L1/response_cue)

**broadcast_by** (1)

- VTV Awards 2024 (Ấn tượng VTV) → Đài Truyền Hình Việt Nam (L2/channel_table)

**operated_by** (1)

- Nhà tù Côn Đảo - Trại Phú Hải → Nhà tù Côn Đảo (L1/unit_of_parent)

