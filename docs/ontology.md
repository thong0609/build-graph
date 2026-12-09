# Graph Ontology Document — SOCIETY

> Sinh tự động từ `config/ontology.yaml` (v0.3) ngày 2026-12-09. **Không sửa tay** — sửa file YAML rồi chạy `python run_pipeline.py --stages ontology_doc`.

Số liệu & ví dụ lấy từ dữ liệu sau stage `map_nodes`: 78075 node, 2914 entity chờ tách, 3256 entity bị loại.

## 1. Quy ước

- Tên relationship dạng snake_case, chiều đi từ cụ thể -> bao trùm (con -> cha).
- Chỉ lưu chiều chuẩn (canonical) trong Graph DB; quan hệ nghịch đảo (inverse) dùng cho truy vấn & tài liệu, không lưu thành cạnh riêng.
- Source/Target ghi dạng 'Type' hoặc 'Type:Subtype'. Nếu có `pairs`, chỉ các cặp liệt kê là hợp lệ.
- max_per_source: số cạnh tối đa cùng loại xuất phát từ 1 node (trong cùng 1 khoảng hiệu lực nếu temporal).
- target_where: điều kiện thuộc tính node đích (vd. edition_of chỉ trỏ tới Event có is_series=true).

### Lịch sử thay đổi

**v0.3**
- methods khớp với cách pipeline thực sự tạo cạnh (edition_of/located_in/sub_event_of/member_of/organized_by/operated_by có L4; broadcast_by có L2); instance_of, subcategory_of có tên nghịch đảo.
- Thuộc tính chung của quan hệ `source` đổi tên thành `provenance` (tránh trùng với node nguồn trong file JSON).
- Event cho phép node do pipeline sinh (node chuỗi suy từ các kỳ, method L4).
- Location sinh từ danh mục đơn vị hành chính (L3): tỉnh, huyện (địa giới cũ), xã (cũ + mới), vùng; cạnh có valid_from/valid_to.
- Quy ước: 'Việt Nam' trong tên (Hội nghị ... Việt Nam, Tạp chí ... Việt Nam) là phạm vi, không phải địa điểm -> thuộc tính scope = national, không tạo cạnh tới quốc gia.
- Quy ước: trận đánh (Battle) dùng held_in; affected dành cho thiên tai, dịch bệnh, chiến dịch, chiến tranh, khởi nghĩa.

**v0.2**
- Bỏ node type EventSeries -> thuộc tính Event.is_series (giữ được subtype; mọi quan hệ của Event áp dụng cho chuỗi).
- Thêm node type Project (công trình, dự án hạ tầng) + quan hệ inaugurates.
- Location thêm Country, Region, NaturalFeature; Facility thêm ReligiousSite, TransportHub, Museum.
- Organization thêm StateOffice (Chủ tịch nước, Thủ tướng...); Event thêm Competition, Uprising.
- Thêm quan hệ: commemorates, broadcast_by, operated_by, based_at, founded_by, caused_by, succeeded_by, applies_to.
- Thêm `pairs` để giới hạn tổ hợp Source→Target (part_of: Org→Org/Company, Facility→Facility/Project...).
- edition_of cho phép chuỗi lồng nhau (kỳ họp ⊂ khóa Quốc hội ⊂ Quốc hội); responds_to cho phép Protest.

**v0.1**
- Bản đầu.

## 2. Node types

| Node type | Nguồn gốc | Mô tả | Wikidata | Số node |
|---|---|---|---|---|
| **Organization** | dữ liệu + pipeline sinh | Cơ quan, đơn vị, tổ chức có tư cách hoạt động độc lập. | Q43229 | 43878 |
| **Facility** | dữ liệu + pipeline sinh | Công trình, cơ sở vật chất phục vụ công cộng (nơi chốn có thể tổ chức sự kiện). | Q13226383 | 3173 |
| **Project** | pipeline sinh | Công trình, dự án hạ tầng/xây dựng (cầu, cao tốc, khu đô thị, trung tâm dữ liệu). Sinh từ tên sự kiện khánh thành/khởi công; liên kết domain Economy. | Q811979 | — |
| **Event** | dữ liệu + pipeline sinh | Sự việc diễn ra trong một khoảng thời gian: sự kiện, chương trình, thiên tai, chiến tranh... is_series=true nghĩa là chuỗi sự kiện lặp lại (các kỳ cụ thể nối bằng edition_of). | Q1656682 | 27258 |
| **Award** | dữ liệu | Giải thưởng, danh hiệu, huân chương, bảng xếp hạng. | Q618779 | 3766 |
| **Location** | pipeline sinh | Địa danh. Đơn vị hành chính lưu CẢ địa giới trước và sau sắp xếp 7/2025, phân biệt bằng valid_from/valid_to. | Q56061 | — |
| **Category** | pipeline sinh | Nhóm taxonomy (L1/L2/L3) của dữ liệu gốc. |  | — |
| **Person** | tham chiếu liên domain | Cá nhân — thuộc domain People & Lifestyle; ở đây chỉ là node tham chiếu. | Q5 | — |
| **Company** | tham chiếu liên domain | Doanh nghiệp — thuộc domain Economy & Production; ở đây chỉ là node tham chiếu. | Q4830453 | — |

### Organization

Thuộc tính: `name, aliases, legal_form, scope`

| Subtype | Mô tả | Số node | Ví dụ |
|---|---|---|---|
| GovernmentAgency | Cơ quan hành chính, lập pháp, tư pháp, kiểm sát, thanh tra, kho bạc, BHXH, thi hành án | 15500 | Viện kiểm sát nhân dân huyện Diễn Châu (Nghệ An); UBND phường Đông Thành; UBND xã Quý Lộc |
| StateOffice | Chức danh/thiết chế nhà nước đứng tên trao tặng, quyết định (Chủ tịch nước, Thủ tướng Chính phủ) | 0 | — |
| SecurityForce | Công an, quân đội, biên phòng, cảnh sát biển, PCCC | 6343 | Công an phường Hòa Hiệp; Công an xã Thống Nhất (Đồng Nai); Công an xã Liên Hiệp |
| PublicServiceUnit | Đơn vị sự nghiệp công lập (gồm trung tâm văn hóa, trung tâm TDTT cấp tỉnh/huyện) | 1843 | Đài Khí tượng Thủy văn khu vực Nam Trung Bộ; Trung tâm Phát triển quỹ đất thành phố Đà Lạt; Ban Quản lý dự án đầu tư xây dựng khu vực thị xã Cửa Lò |
| HealthcareOrganization | Bệnh viện, trung tâm y tế, trạm y tế, CDC | 5236 | Trung tâm Y tế huyện Bảo Yên; Bệnh viện Mắt Hà Nội 2 (cơ sở 2); Bệnh viện Tâm thần Quảng Ngãi |
| EducationalOrganization | Trường học, học viện, trung tâm GDNN-GDTX, cơ sở giáo dục đại học | 4344 | Trường PTDTNT tỉnh Quảng Trị; Trường PTDTBT THCS Kiên Đài (Huyện Chiêm Hóa, Tuyên Quang); Trường Mầm Non Smile House Kindergarten - Cao Xanh (Hạ Long, Quảng Ninh) |
| ResearchOrganization | Viện, trung tâm nghiên cứu | 564 | Viện Hóa học Môi trường Quân sự; Viện John von Neumann (ĐHQG TP.HCM); Viện Sinh thái và Tài nguyên sinh vật (VAST) |
| SocialOrganization | Đoàn thể, hội, hiệp hội, câu lạc bộ, NGO, tổ chức tôn giáo, công đoàn | 6485 | Công đoàn ngành Công Thương TP.HCM; Hội LHPN tỉnh Long An; CLB Quan họ Viêm Xá (làng Diềm) |
| SocialServiceOrganization | Trung tâm bảo trợ, mái ấm, nhà dưỡng lão, cơ sở cai nghiện | 1796 | Trung tâm Bảo trợ Xã hội tổng hợp tỉnh Hà Giang; Trung tâm Giáo dục đặc biệt Niềm Tin (Q.Tân Bình); Viện Dưỡng lão Ngũ Phúc (TP.HCM) |
| MediaOrganization | Cơ quan báo chí, đài phát thanh-truyền hình, thông tấn, nhà xuất bản | 845 | Website Báo VnExpress; Đài Phát thanh - Truyền hình Quảng Ninh; Báo Khánh Hòa |
| ArtsOrganization | Đoàn nghệ thuật, nhà hát nghệ thuật (đơn vị biểu diễn, không phải công trình) | 93 | Nhà hát Nghệ thuật tỉnh Bắc Giang (Chèo); Đoàn Nghệ thuật tỉnh Gia Lai (Đam San); Đoàn Ca múa nhạc dân tộc tỉnh Gia Lai (Đam San) |
| InternationalOrganization | Tổ chức quốc tế, cơ quan LHQ, INGO, cơ quan đại diện ngoại giao tại VN | 829 | Project RENEW lắp chi giả miễn phí; American Friends Service Committee (AFSC) Việt Nam; Tổ chức Vietnam Friendship Village (Làng Hữu nghị Việt Nam) |
| Collective | Tập thể người không phải tổ chức chính thức (vd. '10 cô gái Ngã Ba Đồng Lộc') | 0 | — |

### Facility

Thuộc tính: `name, aliases, scope`

| Subtype | Mô tả | Số node | Ví dụ |
|---|---|---|---|
| Park | Công viên, vườn hoa, quảng trường | 624 | Công viên 30 Tháng 4 (Biên Hòa, Đồng Nai); Công viên Lê Lai - 23/9 khu B (TP.HCM); Công viên Hòa Bình (Bắc Từ Liêm) |
| Library | Thư viện | 775 | Thư viện Huyện Bình Chánh (TP.HCM); Thư viện huyện Bình Giang (Hải Dương); Thư viện Thành phố Nam Định |
| Museum | Bảo tàng | 1 | Bảo tàng - Triển lãm Giảng Võ (Hà Nội) |
| Theatre | Nhà hát, sân khấu biểu diễn (công trình) | 64 | Sân khấu Ca nhạc Trống Đồng Palace (TP.HCM); Sân vận động Mỹ Đình - Sân khấu concert (Hà Nội); Show Tinh hoa Bắc Bộ (sân khấu thực cảnh, Hà Nội) |
| CulturalCenter | Nhà văn hóa, nhà thiếu nhi (công trình) | 89 | Nhà Thiếu Nhi TP HCM; Nhà Văn Hoá Phụ Nữ TP HCM; Nhà Văn hóa Lao động quận Tân Bình (TP.HCM) |
| Zoo | Vườn thú, thủy cung, vườn bách thảo, vườn quốc gia | 124 | Vườn Bách Thảo Hà Nội; Vườn Bách Thảo Hoàng Liên (Sa Pa); Trung tâm Bảo tồn Rùa Cúc Phương (TCC) |
| SportsFacility | Sân vận động, nhà thi đấu, bể bơi | 1386 | Sân vận động Yên Bái (Yên Bái); Bể bơi Salinda Resort Phú Quốc; Khu Liên hợp Thể thao tỉnh Đắk Lắk |
| ReligiousSite | Đình, đền, chùa, tháp, nhà thờ — nơi tổ chức lễ hội | 0 | — |
| TransportHub | Cảng, sân bay, ga, cửa khẩu | 0 | — |
| HistoricSite | Di tích (vd. nhà tù lịch sử) | 10 | Nhà lao Hội An (Quảng Nam); Nhà tù Côn Đảo - Trại Phú Hải; Nhà tù Pleiku (Gia Lai) |
| OtherFacility | Cơ sở công cộng khác | 100 | Trung tâm Hội nghị White Palace (TP.HCM); Nhà hát Tuổi Trẻ - Sân khấu; CGV Cinemas (chuỗi rạp chiếu phim CGV Việt Nam) |

### Project

Thuộc tính: `name, aliases, start_date, completion_date, scope`

| Subtype | Mô tả | Số node | Ví dụ |
|---|---|---|---|
| Infrastructure | Cầu, đường, cao tốc, đường sắt, cảng | 0 | — |
| Building | Tòa nhà, công trình công cộng, trung tâm dữ liệu | 0 | — |
| UrbanDevelopment | Khu đô thị, khu dân cư | 0 | — |

### Event

Thuộc tính: `name, aliases, is_series, year, start_date, end_date, edition_number, scope`

| Subtype | Mô tả | Số node | trong đó chuỗi (is_series) | Ví dụ |
|---|---|---|---|---|
| Conference | Hội nghị, hội thảo, diễn đàn | 3130 | 2713 | Diễn đàn Xúc tiến Đầu tư & Thương mại Việt Nam - Trung Đông; Hội nghị Khoa học Bệnh viện Trung ương Thái Nguyên; Hội nghị Khoa học Viện Sốt rét - Ký sinh trùng - Côn trùng Trung ương |
| Exhibition | Hội chợ, triển lãm | 3569 | 2513 | Sàn Giao dịch Việc làm Đắk Nông; Hội chợ Hàng Nhật Bản (Japan Vietnam Festival); Hội chợ Triển lãm Tôn Đản (Hà Nội) |
| CulturalEvent | Concert, liên hoan, trình diễn, triển lãm nghệ thuật | 4088 | 1346 | Fashion show Nguyễn Minh Tuấn (Brian Vo); Future Now Festival; Premiere Em Chưa 18 (2017) |
| TVProgram | Gameshow, chương trình truyền hình | 859 | 784 | Theo Dòng Lịch Sử mùa mới; Chắp cánh ước mơ (thiếu nhi); Học Viện Ngôi Sao |
| BeautyContest | Cuộc thi hoa hậu, nhan sắc | 910 | 723 | Hoa hậu Việt Nam 2002; Hoa hậu Nhí Việt Nam Đại Sứ Châu Á 2020; Hoa hậu Hoàn vũ Việt Nam (Miss Cosmo Vietnam - tên mới) |
| Competition | Cuộc thi ý tưởng, sáng tạo, học thuật (không phải thể thao/nhan sắc) | 273 | 261 | Cuộc thi Thiết kế Nhà ga hành khách Cảng hàng không Long Thành; Cuộc thi Em yêu Tổ quốc Việt Nam (thiếu nhi); Cuộc thi Sáng tạo kỹ thuật Đại học Bách khoa TP.HCM |
| SportsEvent | Giải đấu, đại hội thể thao | 3511 | 1920 | Giải Đua xe Mô tô nước Quốc tế Bình Định (UIM-ABP Aquabike); Chạy ngày AIDS Thế giới 1/12; VBA All-Star Game |
| Festival | Lễ hội truyền thống & hiện đại | 2613 | 2532 | Lễ hội Quan Lạn (đua thuyền); Lễ hội Đền thờ Mạc Cửu (Hà Tiên, Kiên Giang); Lễ hội Đền thờ Ông Hoàng Bảy (Bảo Hà, Lào Cai) |
| Ceremony | Nghi lễ vòng đời, lễ khánh thành/khởi công/thông xe | 1024 | 16 | Lễ thông xe cao tốc Hạ Long – Vân Đồn; Lễ an vị mộ; Lễ khánh thành cao tốc Diễn Châu – Bãi Vọt (2024) |
| PoliticalEvent | Đại hội, kỳ họp, bầu cử, lễ kỷ niệm, ký kết, hội đàm | 2156 | 111 | Hội nghị lần thứ tư Ban Chấp hành Trung ương Đảng khóa XII; Lễ phát động Phong trào Thanh niên tình nguyện; Lễ ký kết văn kiện hợp tác Việt Nam - Singapore (Đối tác Kinh tế số - Kinh tế xanh) |
| Campaign | Phong trào, chiến dịch, chương trình xã hội; chiến dịch cứu trợ | 1289 | 27 | Phong trào Thanh niên lập nghiệp; Chương trình 1 triệu sáng kiến; Chiến dịch cứu hộ sạt lở Thủy điện Rào Trăng 4 |
| Exam | Kỳ thi quốc gia & tuyển sinh | 689 | 358 | Kỳ thi TOPIK (Năng lực tiếng Hàn); Kỳ thi tuyển sinh lớp 10 THPT Bắc Ninh năm 2023; Kỳ thi cấp chứng chỉ hành nghề kế toán viên hành nghề (APC) |
| CommercialEvent | Ra mắt, khai trương, kích hoạt thương hiệu | 335 | 145 | Chiến dịch ra mắt ví MoMo "Lì xì online"; Honor Launch Event; Startup Wheel (Cuộc thi khởi nghiệp) |
| Disaster | Thiên tai, sự cố, tai nạn, vụ việc nghiêm trọng | 1993 | 0 | Nước dâng do bão Xangsane 2006; Vụ tai nạn xe điên đâm liên hoàn ở đường Láng (Hà Nội); Trận lũ sông Bưởi (Thạch Thành, Thanh Hóa, 2007) |
| Epidemic | Dịch bệnh, khủng hoảng y tế | 83 | 0 | Dịch SARS 2003 tại Việt Nam; Dịch rubella tại Việt Nam; Làn sóng COVID-19 biến thể Omicron tại Việt Nam (2022) |
| Protest | Biểu tình, đình công, khiếu kiện tập thể | 98 | 0 | Biểu tình phản đối Formosa vụ cá chết biển miền Trung tháng 5/2016; Phản đối ô nhiễm nhà máy thép Dana Ý (Đà Nẵng); Vụ cưỡng chế đất tại Tiên Lãng (Đoàn Văn Vươn, Hải Phòng 2012) |
| War | Chiến tranh, cuộc kháng chiến | 46 | 0 | Loạn kiêu binh (Đàng Ngoài thế kỷ XVIII); Kháng chiến chống thực dân Pháp (1945-1954); Chiến tranh Việt - Xiêm |
| MilitaryCampaign | Chiến dịch quân sự | 227 | 0 | Chiến dịch Hải Âu (Mouette, Pháp) 1953; Chiến dịch Điện Biên Phủ 1954; Chiến dịch Đắk Tô 2 (1972) |
| Battle | Trận đánh, hải chiến | 291 | 0 | Trận đánh cầu Rạch Chiếc 1975; Trận Đông Khê 1950; Trận Nhà Bè |
| Uprising | Khởi nghĩa | 70 | 0 | Khởi nghĩa Phùng Hưng (thế kỷ VIII); Khởi nghĩa Hương Khê (Phan Đình Phùng); Khởi nghĩa Ba Đình (Đinh Công Tráng) |
| MilitaryConflict | Xung đột vũ trang khác | 4 | 0 | Chiến tranh Nam - Bắc triều (1533-1592); Chiến tranh Trịnh - Nguyễn (1627-1672); Chiến tranh biên giới Việt - Trung (1979-1989) |

### Award

Thuộc tính: `name, aliases, scope`

| Subtype | Mô tả | Số node | Ví dụ |
|---|---|---|---|
| StateHonor | Danh hiệu, huân/huy chương, bằng khen do Nhà nước trao | 20 | Danh hiệu Chiến sĩ tiên tiến; Kỷ niệm chương Vì sự nghiệp (các ngành); Danh hiệu Anh hùng Lao động |
| Prize | Giải thưởng của tổ chức, báo chí, hiệp hội, bảng xếp hạng | 3746 | Giải thưởng Vô lăng vàng (lái xe an toàn vì cộng đồng); Học bổng Lawrence S. Ting; Giải thưởng Thành phố Xanh - Sạch - Đẹp |

### Location

Thuộc tính: `name, admin_code, admin_level, valid_from, valid_to`

| Subtype | Mô tả | Số node | Ví dụ |
|---|---|---|---|
| Country | Quốc gia | 0 | — |
| Region | Vùng, miền (Nam Bộ, Đồng bằng sông Hồng, miền Trung...) | 0 | — |
| Province | Tỉnh / thành phố trực thuộc TW | 0 | — |
| District | Quận / huyện / thị xã / TP thuộc tỉnh (chỉ tồn tại trong địa giới trước 7/2025) | 0 | — |
| Commune | Xã / phường / thị trấn / đặc khu | 0 | — |
| NaturalFeature | Sông, hồ, vịnh, núi, đảo | 0 | — |
| Foreign | Địa danh dưới cấp quốc gia ở nước ngoài | 0 | — |

### Bị loại khỏi graph

- **NonEntity** (3256 entity): Cảnh vật, mô tả ảnh, khái niệm chung chung — không phải entity có danh tính (chủ yếu tier Tskip)

## 3. Relationship types

| Nhóm | Relationship | Source → Target | Nghịch đảo | Ràng buộc | Tạo bởi | Wikidata |
|---|---|---|---|---|---|---|
| Organizational | `part_of` | Organization → Organization; Organization → Company; Facility → Facility; Facility → Project; Project → Project | `has_part` | tối đa 1/source; không chu trình; có thời gian hiệu lực | L1, L4, L3 | P361 |
| Organizational | `member_of` | Organization → Organization | `has_member` | — | L1, L3, L4 | P463 |
| Organizational | `succeeded_by` | Organization → Organization; Organization → Company; Company → Company | `preceded_by` | tối đa 1/source; không chu trình | L1, L3 | P1366 |
| Organizational | `founded_by` | Organization, Facility, Event → Person, Organization, Company | `founded` | — | L1, L3 | P112 |
| Spatial | `based_at` | Organization → Facility | `houses` | — | L1, L3 | P159 |
| Business | `operated_by` | Facility, Project → Organization, Company | `operates` | có thời gian hiệu lực | L1, L3, L4 | P137 |
| Spatial | `located_in` | Organization, Facility, Project, Location → Location | `contains` | tối đa 1/source; không chu trình; có thời gian hiệu lực | L1, L3, L4 | P131 |
| Spatial | `held_in` | Event → Location, Facility, Organization | `hosts` | — | L1, L2, L3, L5 | P276 |
| Spatial | `affected` | Event:Disaster, Event:Epidemic, Event:War, Event:MilitaryCampaign, Event:Uprising, Event:MilitaryConflict → Location | `affected_by` | — | L1, L3, L4 |  |
| Spatial | `applies_to` | Award, Event → Location | `scope_of` | — | L1 | P1001 |
| Spatial | `merged_into` | Location → Location | `formed_from` | có thời gian hiệu lực | L3 | P1366 |
| Event | `edition_of` | Event → Event | `has_edition` | tối đa 1/source; không chu trình; `edition_number` duy nhất / target; đích: is_series=True | L1, L4 | P179 |
| Event | `sub_event_of` | Event → Event | `has_sub_event` | tối đa 1/source; không chu trình | L1, L3, L4 | P361 |
| Event | `organized_by` | Event → Organization, Company, Person | `organizes` | — | L1, L3, L4, L5 | P664 |
| Event | `broadcast_by` | Event → Organization:MediaOrganization, Company | `broadcasts` | — | L2, L3, L4 | P449 |
| Event | `inaugurates` | Event:Ceremony → Project, Facility | `inaugurated_by` | — | L1 |  |
| Event | `commemorates` | Event → Event, Person | `commemorated_by` | — | L1, L3 | P547 |
| Event | `responds_to` | Event:Campaign, Event:Protest → Event | `responded_by` | — | L1, L3, L5 |  |
| Event | `caused_by` | Event:Disaster, Event:Epidemic → Organization, Company, Event | `caused` | — | L1, L3 | P828 |
| Event | `presents_award` | Event → Award | `presented_at` | — | L1, L3 |  |
| Award | `received_award` | Organization, Location, Company, Person → Award | `awarded_to` | — | L1, L3 | P166 |
| Award | `conferred_by` | Award → Organization, Company | `confers` | — | L1, L3 | P1027 |
| Classification | `instance_of` | Organization, Facility, Event, Award → Category | `has_instance` | — | L0 | P31 |
| Classification | `subcategory_of` | Category → Category | `has_subcategory` | tối đa 1/source; không chu trình | L0 | P279 |
| Social | `participates_in` | Person, Organization, Company → Event | `has_participant` | *liên domain* | — | P1344 |
| Business | `sponsors` | Company → Event | `sponsored_by` | *liên domain* | — |  |
| Organizational | `works_for` | Person → Organization, Company | `employs` | có thời gian hiệu lực; *liên domain* | — | P108 |

### Chi tiết

**`part_of`** — Là bộ phận / cấp dưới trực tiếp / đơn vị trực thuộc (gồm cơ quan chủ quản); cũng dùng cho công trình là một phần của công trình/dự án lớn hơn.
- Ghi chú: Có thời gian hiệu lực vì cơ cấu thay đổi (vd. sau 7/2025 công an xã trực thuộc công an tỉnh thay vì công an huyện).
- Ví dụ: Công an xã Hưng Mỹ —part_of {valid_from 2025-07-01}→ Công an tỉnh Vĩnh Long

**`member_of`** — Tổ chức là thành viên của một tổ chức/liên đoàn lớn hơn (không phải cấp dưới hành chính).
- Ví dụ: Liên đoàn Yoga Bạc Liêu —member_of→ Liên đoàn Yoga Việt Nam

**`succeeded_by`** — Tổ chức (cũ) được kế tục bởi tổ chức (mới): đổi tên, nâng cấp, tiền thân.
- Ví dụ: Xí nghiệp Liên hợp Sông Đà —succeeded_by→ Tổng công ty Sông Đà

**`founded_by`** — Người/tổ chức sáng lập.
- Ví dụ: ICISE Quy Nhơn —founded_by→ Trần Thanh Vân

**`based_at`** — Tổ chức đặt trụ sở / hoạt động tại một cơ sở cụ thể.
- Ví dụ: Trung tâm Cứu hộ Linh trưởng Cúc Phương —based_at→ Vườn quốc gia Cúc Phương

**`operated_by`** — Cơ sở/công trình được vận hành, quản lý bởi tổ chức/doanh nghiệp.
- Ví dụ: Công viên nước Aquatopia —operated_by→ Sun Group

**`located_in`** — Nằm trong / thuộc địa bàn (đơn vị hành chính, vùng, quốc gia).
- Ghi chú: Địa giới cũ & mới cùng tồn tại: mỗi cạnh có valid_from/valid_to; mỗi thời điểm tối đa 1 cạnh trực tiếp.
- Ví dụ: VKSND huyện Trạm Tấu —located_in {valid_to 2025-06-30}→ Huyện Trạm Tấu

**`held_in`** — Sự kiện diễn ra tại địa phương, cơ sở, hoặc đơn vị (trung tâm văn hóa...).
- Ví dụ: Lễ hội Chùa Bà Thiên Hậu —held_in→ Chùa Bà Thiên Hậu

**`affected`** — Thiên tai, dịch bệnh, chiến sự diện rộng ảnh hưởng trên địa bàn. Trận đánh (Battle) có địa điểm cụ thể -> dùng held_in.
- Ví dụ: Trận lũ lụt sông Bồ năm 2020 —affected→ Sông Bồ; —affected→ Thừa Thiên Huế

**`applies_to`** — Phạm vi địa lý của giải thưởng/chương trình (giải cấp tỉnh, chương trình của TP...).
- Ví dụ: Giải thưởng Doanh nghiệp xanh (TP.HCM) —applies_to→ TP.HCM

**`merged_into`** — Đơn vị hành chính cũ được sáp nhập vào đơn vị mới (sắp xếp 7/2025).
- Ví dụ: Tỉnh A (cũ) —merged_into {valid_from 2025-07-01}→ Tỉnh B (mới)

**`edition_of`** — Sự kiện là một kỳ của chuỗi sự kiện (Event có is_series=true). Cho phép lồng nhau: kỳ họp ⊂ khóa ⊂ Quốc hội.
- Thuộc tính riêng: `edition_number, year`
- Ví dụ: Kỳ họp thứ nhất Quốc hội khóa II —edition_of {edition_number: 1}→ Quốc hội khóa II —edition_of {edition_number: 2}→ Quốc hội

**`sub_event_of`** — Sự kiện là một phần của sự kiện lớn hơn (trận đánh ⊂ chiến dịch ⊂ chiến tranh; đêm diễn ⊂ tour).
- Ví dụ: Trận đồi Độc Lập —sub_event_of→ Chiến dịch Điện Biên Phủ —sub_event_of→ Kháng chiến chống Pháp

**`organized_by`** — Đơn vị tổ chức / chủ trì / phát động sự kiện.
- Thuộc tính riêng: `role`
- Ghi chú: Tên entity hiếm khi chứa thông tin này -> chủ yếu từ nguồn ngoài; một số suy được bằng luật (tuyển sinh lớp 10 <tỉnh> -> Sở GD&ĐT <tỉnh>).
- Ví dụ: Kỳ thi tuyển sinh lớp 10 THPT Hà Nội năm 2025 —organized_by→ Sở Giáo dục và Đào tạo Hà Nội

**`broadcast_by`** — Chương trình/sự kiện được phát sóng bởi đài, kênh.
- Ví dụ: Vua Tiếng Việt —broadcast_by→ Đài Truyền hình Việt Nam

**`inaugurates`** — Lễ khánh thành/khởi công/thông xe gắn với một công trình, cơ sở.
- Thuộc tính riêng: `stage`
- Ví dụ: Lễ khánh thành cầu Nhật Tân —inaugurates {stage: khánh thành}→ Cầu Nhật Tân

**`commemorates`** — Sự kiện tưởng niệm, kỷ niệm, tôn vinh một sự kiện hoặc nhân vật.
- Ví dụ: Lễ kỷ niệm 50 năm Ngày ký Hiệp định Genève —commemorates→ Hiệp định Genève 1954

**`responds_to`** — Chiến dịch/phong trào/cuộc biểu tình nổ ra để ứng phó hoặc phản ứng lại một sự kiện.
- Ví dụ: Biểu tình phản đối Formosa 2016 —responds_to→ Sự cố ô nhiễm biển miền Trung 2016

**`caused_by`** — Sự cố/thảm họa do tổ chức, doanh nghiệp hoặc sự kiện khác gây ra.
- Ví dụ: Sự cố ô nhiễm Vũng Áng —caused_by→ Formosa Hà Tĩnh

**`presents_award`** — Sự kiện (lễ trao giải, lễ phong tặng) trao một giải thưởng/danh hiệu.
- Ví dụ: Lễ phong tặng NGND, NGƯT lần thứ XV —presents_award→ Danh hiệu Nhà giáo Nhân dân

**`received_award`** — Chủ thể được trao/phong giải thưởng, danh hiệu.
- Thuộc tính riêng: `year, award_level`
- Ví dụ: Xã Quỳnh Đôi —received_award→ Danh hiệu Anh hùng Lực lượng vũ trang nhân dân

**`conferred_by`** — Đơn vị/chức danh trao, xét tặng giải thưởng.
- Ví dụ: Bằng khen của Thủ tướng Chính phủ —conferred_by→ Thủ tướng Chính phủ (Organization:StateOffice)

**`instance_of`** — Entity thuộc nhóm taxonomy (lá).
- Ví dụ: Trận Đoan Hùng (1947) —instance_of→ Trận đánh

**`subcategory_of`** — Nhóm taxonomy con thuộc nhóm cha.
- Ví dụ: Trận đánh —subcategory_of→ Chiến tranh & xung đột vũ trang

**`participates_in`** — Cá nhân/tổ chức/doanh nghiệp tham gia sự kiện.
- Thuộc tính riêng: `role`
- Ví dụ: Bệnh viện dã chiến cấp 2 số 1 —participates_in→ Lễ xuất quân ... (2018)

**`sponsors`** — Doanh nghiệp tài trợ sự kiện.
- Ví dụ: Company —sponsors→ Giải bóng đá V.League

**`works_for`** — Cá nhân làm việc / giữ chức vụ tại tổ chức.
- Thuộc tính riêng: `role`
- Ví dụ: Person —works_for {role: Giám đốc}→ Sở Y tế

### Thuộc tính chung của mọi relationship

| Thuộc tính | Bắt buộc | Mô tả |
|---|---|---|
| `method` | ✔ | Lớp tạo quan hệ: L0 taxonomy, L1 luật trên tên, L2 metadata, L3 nguồn ngoài, L4 suy luận, L5 LLM |
| `confidence` | ✔ | Độ tin cậy 0–1 |
| `provenance` | ✔ | Nguồn căn cứ: 'name' \| 'taxonomy' \| 'table:<bảng>' \| URL nguồn ngoài \| 'inference:<rule>' \| 'llm:<model>' (đặt tên provenance để không trùng trường source = node nguồn) |
| `evidence` |  | Đoạn văn bản/giá trị làm căn cứ |
| `source_entity_id` |  | id entity gốc sinh ra quan hệ (bắt buộc với quan hệ từ tách entity) |
| `run_id` | ✔ | Lần chạy pipeline tạo ra quan hệ |
| `valid_from` |  | Ngày bắt đầu hiệu lực (ISO) |
| `valid_to` |  | Ngày hết hiệu lực (ISO); trống = còn hiệu lực |

## 4. Ma trận kết nối Source × Target

| Source \ Target | Organization | Facility | Project | Event | Award | Location | Category | Person | Company |
|---|---|---|---|---|---|---|---|---|---|
| **Organization** | part_of, member_of, succeeded_by, founded_by | based_at |  | participates_in* | received_award | located_in | instance_of | founded_by | part_of, succeeded_by, founded_by |
| **Facility** | founded_by, operated_by | part_of | part_of |  |  | located_in | instance_of | founded_by | founded_by, operated_by |
| **Project** | operated_by |  | part_of |  |  | located_in |  |  | operated_by |
| **Event** | founded_by, held_in, organized_by, broadcast_by, caused_by | held_in, inaugurates | inaugurates | edition_of, sub_event_of, commemorates, responds_to, caused_by | presents_award | held_in, affected, applies_to | instance_of | founded_by, organized_by, commemorates | founded_by, organized_by, broadcast_by, caused_by |
| **Award** | conferred_by |  |  |  |  | applies_to | instance_of |  | conferred_by |
| **Location** |  |  |  |  | received_award | located_in, merged_into |  |  |  |
| **Category** |  |  |  |  |  |  | subcategory_of |  |  |
| **Person** | works_for* |  |  | participates_in* | received_award |  |  |  | works_for* |
| **Company** |  |  |  | participates_in*, sponsors* | received_award |  |  |  | succeeded_by |

`*` = quan hệ liên domain (domain khác tạo dữ liệu).

## 5. Tách entity mô tả quan hệ (reification)

### `award_conferral` (2914 entity)

Tập thể/địa phương được phong danh hiệu -> (chủ thể) —received_award→ (Award)

- Relationship tạo ra: `received_award`; chủ thể: Location, Organization, Company
- Không tách chắc chắn: `keep_as_node`

| Taxonomy lá | Award đích |
|---|---|
| Tập thể được phong Anh hùng Lực lượng vũ trang nhân dân (đơn vị, địa phương) | Danh hiệu Anh hùng Lực lượng vũ trang nhân dân |
| Tập thể được phong Anh hùng Lao động (cơ quan, doanh nghiệp) | Danh hiệu Anh hùng Lao động |
| Tỉnh/Thành phố Anh hùng & đơn vị hành chính được tuyên dương | Danh hiệu Anh hùng Lực lượng vũ trang nhân dân |

Ví dụ entity sẽ được tách: Xã Trừ Văn Thố (Bàu Bàng, Bình Dương) Anh hùng; Đội du kích Đức Hòa (Long An); Xã Bảo Linh (Định Hóa, Thái Nguyên) - ATK; Xã Trường Hà (Hà Quảng, Cao Bằng) - Pác Bó; Huyện Đức Hòa (Long An) Anh hùng LLVTND

## 6. Ánh xạ taxonomy → node type

Quy tắc: `config/node_type_mapping.yaml`. Bảng chi tiết theo nhóm L1: `data/03_nodes/node_type_report.csv`.

## 7. Lưu trữ trên Graph Database

### 7.1 Lựa chọn Graph DB: Neo4j 5 Community

| Tiêu chí | Neo4j | Lựa chọn khác |
|---|---|---|
| Mô hình dữ liệu | Property graph: thuộc tính đặt thẳng trên cạnh (`valid_from`, `confidence`, `method`, `provenance`) — khớp ontology này | RDF store (GraphDB, Fuseki): cạnh có thuộc tính phải reify / RDF-star, nặng hơn cho POC |
| Truy vấn đa bước | Cypher, đường đi biến độ dài (`-[:LOCATED_IN*1..3]->`) ngắn gọn, dễ đọc | SPARQL property path tương đương nhưng dài hơn; ArangoDB AQL / Gremlin ít người dùng hơn |
| Vận hành | Image Docker chính thức, giao diện web (Browser), driver Python, APOC; một container là đủ | NebulaGraph / JanusGraph: nhiều dịch vụ (storage, meta, index), quá nặng cho ~85k node |
| Tìm theo tên | Index thuộc tính + full-text (Lucene) có sẵn trên name/aliases | Nhiều hệ cần gắn thêm Elasticsearch / Solr |
| Mở rộng | Community: một máy, đủ cho hàng triệu node; cần cụm thì chuyển Enterprise/Aura, giữ nguyên Cypher | Hệ phân tán (Nebula, JanusGraph) mạnh khi hàng tỷ cạnh — chưa cần ở quy mô này |

### 7.2 Ánh xạ ontology → Neo4j

- **Node**: mỗi node mang 3 label `:Entity:<NodeType>:<Subtype>` (ví dụ `:Entity:Organization:GovernmentAgency`). `Entity` là label chung để đặt ràng buộc unique và full-text; NodeType/Subtype lấy đúng tên trong ontology và được kiểm tra trước khi ghi.
- **Thuộc tính node**: `id` (khóa, ổn định giữa các lần chạy), `name`, `aliases`, `node_type`, `subtype`, `origin` (`data` | `derived`), `source_ids` (id entity gốc đã gộp), `name_key` / `alias_keys` (tên không dấu, chữ thường để tra khi người dùng gõ không dấu), `run_id`, cùng thuộc tính riêng theo loại (ví dụ `year`, `is_series`, `scope`, mã đơn vị hành chính).
- **Quan hệ**: tên trong ontology viết HOA (ví dụ `part_of` → `:PART_OF`), luôn có hướng Source → Target như mục 3. Thuộc tính cạnh: `id`, `method` (L0–L5), `rule`, `confidence`, `provenance`, `evidence`, `source_entity_id`, `valid_from` / `valid_to` (nếu có), `run_id`.
- **Ràng buộc / index**: unique `(:Entity {id})`; index `name` trên `:Organization`, `:Facility`, `:Project`, `:Event`, `:Award`, `:Location`, `:Category`, `:Person`; index `name_key`; full-text `entity_names` trên `name`, `aliases` (analyzer `standard-folding`, tìm được cả khi gõ không dấu).
- **Ghi dữ liệu**: `MERGE` theo `id` theo lô 2,000 bản ghi, dọn node/cạnh không còn trong lần chạy mới (`prune_stale`); chi tiết và kết quả kiểm tra ở `docs/evaluation_report.md` mục 3.

Ví dụ truy vấn:

```cypher
// tìm theo tên hoặc tên gọi khác
CALL db.index.fulltext.queryNodes('entity_names', 'Quan họ') YIELD node, score RETURN node.name, labels(node), score LIMIT 5;
// sự kiện diễn ra ở một tỉnh (đi qua cấp xã/huyện)
MATCH (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->(p:Location {name: 'Tỉnh Bắc Ninh'}) RETURN e.name LIMIT 10;
```

