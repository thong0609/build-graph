# Graph Query Scope Document — SOCIETY

> Sinh tự động từ `config/queries.yaml` (v0.1) ngày 2026-12-08, đối chiếu ontology v0.3 và dữ liệu sau `map_nodes`. **Không sửa tay** — sửa YAML rồi chạy `python run_pipeline.py --stages query_scope`.

## 1. Tổng quan

- **31 câu hỏi**: 13 must, 12 should, 6 could.
- **25/31 câu nhiều bước** (multi-hop). Theo số bước: 1 bước: 8, 2 bước: 20, 3 bước: 3 (dấu + = có bước lặp 1..n, vd leo cây hành chính hoặc cây tổ chức).
- Dùng **23/27 relationship** của ontology. Quan hệ không có câu hỏi nào cần thì để sau ở bước 4.
- 8 nhóm câu hỏi nằm ngoài phạm vi (mục 5).
- Mọi câu đã qua lint: quan hệ và label có trong ontology, cặp Source→Target hợp lệ, ví dụ tham số và đáp án kỳ vọng có thật trong dữ liệu.

**Mức tín hiệu trong tên**: tỷ lệ quan hệ thấp nhất (trong các quan hệ của câu hỏi) mà gold set đánh dấu [N] (suy được từ tên/taxonomy). Cao ≥ 70%, trung bình 40–70%, thấp < 40% (cần nguồn ngoài hoặc LLM). Không tính instance_of/subcategory_of (luôn có từ taxonomy).

## 2. Quy ước Cypher

- Label chính = node_type, label phụ = subtype: (e:Event:Festival), (o:Organization:SecurityForce).
- Kiểu quan hệ = tên trong ontology viết HOA: located_in -> LOCATED_IN. Chỉ lưu chiều chuẩn; duyệt ngược bằng mũi tên <-.
- Thuộc tính node: id, name, aliases, subtype, is_series, year... Tham số tên khớp theo name. Trước khi chạy, ứng dụng quy giá trị người dùng nhập về tên chính (tra name hoặc aliases, có full-text index entity_names) vì gộp thực thể có thể đổi tên chính.
- Cây hành chính: Commune -LOCATED_IN-> District -LOCATED_IN-> Province (địa giới cũ, valid_to = '2025-07-01'); Commune -LOCATED_IN-> Province (địa giới mới, valid_to IS NULL).
- Địa giới hiện hành: lọc all(r IN relationships(p) WHERE r.valid_to IS NULL). Bỏ lọc để lấy cả địa giới cũ.

## 3. Danh sách câu hỏi

| ID | Nhóm | Ưu tiên | Câu hỏi | Chuỗi quan hệ | Số bước | Tín hiệu trong tên |
|---|---|---|---|---|---|---|
| Q01 | Không gian – hành chính | must | Tỉnh X có những cơ quan, tổ chức nào (kể cả cấp huyện, xã)? | `Organization -located_in-> Location`<br>`Location -located_in*-> Location:Province` | 2+ | cao (89%) |
| Q02 | Không gian – hành chính | must | Tỉnh X (trước 7/2025) nay đã sáp nhập vào tỉnh nào, và những cơ quan nào của tỉnh cũ nay thuộc tỉnh mới? | `Location:Province -merged_into-> Location:Province`<br>`Organization -located_in-> Location:Province` | 2 | cao (89%) |
| Q03 | Không gian – hành chính | must | Những sự kiện nào đã diễn ra ở tỉnh X (lọc theo năm Y)? | `Event -held_in-> Location`<br>`Location -located_in*-> Location:Province` | 2+ | cao (78%) |
| Q04 | Không gian – hành chính | must | Tỉnh X có những thiết chế văn hóa – thể thao nào (thư viện, sân vận động, công viên, bảo tàng...)? | `Facility -located_in-> Location`<br>`Location -located_in*-> Location:Province` | 2+ | cao (89%) |
| Q05 | Tổ chức | must | Đơn vị A trực thuộc những cấp nào (lên đến cấp cao nhất), mỗi cấp đặt ở đâu? | `Organization -part_of*-> Organization`<br>`Organization -located_in-> Location` | 2+ | trung bình (57%) |
| Q06 | Tổ chức | should | Cơ quan X có những đơn vị trực thuộc (trực tiếp và gián tiếp) nào ở tỉnh Y? | `Organization -part_of*-> Organization`<br>`Organization -located_in-> Location`<br>`Location -located_in*-> Location:Province` | 3+ | trung bình (57%) |
| Q07 | Tổ chức | should | Cơ sở F do tổ chức nào quản lý, tổ chức đó trực thuộc cơ quan nào? | `Facility -operated_by-> Organization`<br>`Organization -part_of-> Organization` | 2 | trung bình (50%) |
| Q08 | Tổ chức | could | Những tổ chức nào đặt trụ sở / hoạt động tại cơ sở F? | `Organization -based_at-> Facility` | 1 | cao (100%) |
| Q09 | Tổ chức | could | Tổ chức X đã được tổ chức lại / đổi tên thành những tổ chức nào (chuỗi kế thừa)? | `Organization -succeeded_by*-> Organization` | 1+ | cao (100%) |
| Q10 | Tổ chức | should | Liên hiệp/Mặt trận X có những tổ chức thành viên nào? | `Organization -member_of-> Organization` | 1 | — |
| Q11 | Sự kiện | must | Chuỗi sự kiện S đã tổ chức những kỳ nào, vào năm nào? | `Event -edition_of-> Event` | 1 | cao (100%) |
| Q12 | Sự kiện | must | Các kỳ của chuỗi sự kiện S được tổ chức ở những địa phương nào? | `Event -edition_of-> Event`<br>`Event -held_in-> Location` | 2 | cao (78%) |
| Q13 | Sự kiện | should | Sự kiện E do đơn vị nào tổ chức, đơn vị đó trực thuộc cơ quan nào? | `Event -organized_by-> Organization`<br>`Organization -part_of-> Organization` | 2 | trung bình (44%) |
| Q14 | Sự kiện | must | Những sự kiện thể thao nào được tổ chức tại các cơ sở thể thao của tỉnh X? | `Event:SportsEvent -held_in-> Facility:SportsFacility`<br>`Facility:SportsFacility -located_in*-> Location:Province` | 2+ | cao (78%) |
| Q15 | Sự kiện | should | Sự kiện lớn E gồm những sự kiện / nội dung con nào? | `Event -sub_event_of-> Event` | 1 | thấp (7%) |
| Q16 | Sự kiện | should | Chương trình truyền hình T phát trên đài nào, đài đó trực thuộc cơ quan nào? | `Event:TVProgram -broadcast_by-> Organization:MediaOrganization`<br>`Organization:MediaOrganization -part_of-> Organization` | 2 | thấp (0%) |
| Q17 | Sự kiện | should | Ở tỉnh X đã có những lễ khánh thành / khởi công công trình nào? | `Event:Ceremony -inaugurates-> Facility`<br>`Facility -located_in*-> Location:Province` | 2+ | cao (89%) |
| Q18 | Sự kiện | could | Những sự kiện nào kỷ niệm / tưởng niệm sự kiện lịch sử P? | `Event -commemorates-> Event` | 1 | cao (100%) |
| Q19 | Lịch sử – quân sự | must | Chiến dịch C gồm những trận đánh nào, diễn ra ở đâu? | `Event:Battle -sub_event_of-> Event:MilitaryCampaign`<br>`Event:Battle -held_in-> Location` | 2 | thấp (7%) |
| Q20 | Lịch sử – quân sự | should | Chiến dịch / trận đánh C thuộc cuộc chiến tranh nào? | `Event -sub_event_of*-> Event:War` | 1+ | thấp (7%) |
| Q21 | Thiên tai – sự cố – ứng phó | must | Những thiên tai / sự cố nào đã ảnh hưởng tới tỉnh X? | `Event:Disaster -affected-> Location`<br>`Location -located_in*-> Location:Province` | 2+ | trung bình (44%) |
| Q22 | Thiên tai – sự cố – ứng phó | must | Những chiến dịch cứu trợ nào ứng phó thảm họa D, và thảm họa đó ảnh hưởng những địa phương nào? | `Event:Campaign -responds_to-> Event:Disaster`<br>`Event:Disaster -affected-> Location` | 2 | trung bình (44%) |
| Q23 | Thiên tai – sự cố – ứng phó | could | Sự cố D do tổ chức / doanh nghiệp nào gây ra, và đã có những cuộc biểu tình nào phản đối? | `Event:Disaster -caused_by-> Company`<br>`Event:Protest -responds_to-> Event:Disaster` | 2 | trung bình (50%) |
| Q24 | Giải thưởng – danh hiệu | must | Những địa phương / đơn vị nào ở tỉnh X được phong danh hiệu Anh hùng LLVTND? | `Location -received_award-> Award:StateHonor`<br>`Location -located_in*-> Location:Province` | 2+ | cao (89%) |
| Q25 | Giải thưởng – danh hiệu | should | Giải thưởng G được trao tại sự kiện nào, do cơ quan nào trao tặng? | `Event -presents_award-> Award`<br>`Award -conferred_by-> Organization` | 2 | thấp (17%) |
| Q26 | Giải thưởng – danh hiệu | could | Giải thưởng / cuộc thi G dành cho phạm vi địa phương nào? | `Award -applies_to-> Location` | 1 | cao (100%) |
| Q27 | Phân loại | must | Nhóm phân loại C (kể cả các nhóm con) gồm những entity nào? | `Event -instance_of-> Category`<br>`Category -subcategory_of*-> Category` | 2+ | — |
| Q28 | Phân loại | should | Thống kê số sự kiện theo loại ở từng tỉnh. | `Event -held_in-> Location`<br>`Location -located_in*-> Location:Province` | 2+ | cao (78%) |
| Q29 | Phức hợp (3+ bước, nhiều nhóm quan hệ) | should | Những sự kiện nào do cơ quan X hoặc các đơn vị trực thuộc X tổ chức? | `Event -organized_by-> Organization`<br>`Organization -part_of*-> Organization` | 2+ | trung bình (44%) |
| Q30 | Phức hợp (3+ bước, nhiều nhóm quan hệ) | should | Các tổ chức của tỉnh cũ X đã tổ chức những sự kiện nào, và tỉnh cũ nay thuộc tỉnh mới nào? | `Event -organized_by-> Organization`<br>`Organization -located_in-> Location:Province`<br>`Location:Province -merged_into-> Location:Province` | 3 | trung bình (44%) |
| Q31 | Phức hợp (3+ bước, nhiều nhóm quan hệ) | could | Những sự kiện nào diễn ra tại các cơ sở do đơn vị thuộc cơ quan X quản lý? | `Event -held_in-> Facility`<br>`Facility -operated_by-> Organization`<br>`Organization -part_of*-> Organization` | 3+ | trung bình (50%) |

## 4. Chi tiết từng câu hỏi

### Không gian – hành chính

#### Q01 — Tỉnh X có những cơ quan, tổ chức nào (kể cả cấp huyện, xã)?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$province` = "Tỉnh Quảng Trị"
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Công an tỉnh Quảng Trị; Bảo hiểm xã hội tỉnh Quảng Trị; Nhà tạm giữ Công an huyện Cam Lộ
- Phụ thuộc: Danh mục đơn vị hành chính (L3) để dựng cây Xã–Huyện–Tỉnh

```cypher
MATCH p = (o:Organization)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN o.subtype AS loai, o.name AS to_chuc ORDER BY loai, to_chuc
```

#### Q02 — Tỉnh X (trước 7/2025) nay đã sáp nhập vào tỉnh nào, và những cơ quan nào của tỉnh cũ nay thuộc tỉnh mới?

- Ưu tiên: **must** · Số bước: 2
- Ví dụ tham số: `$old_province` = "Tỉnh Quảng Bình"
- `merged_into`: L3 — Danh mục sáp nhập tỉnh/xã 2025 (chưa có nhãn gold)
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Công an tỉnh Quảng Bình; Cục Hải quan tỉnh Quảng Bình
- Kết quả phải có, node sinh ở bước 4: Tỉnh Quảng Trị
- Phụ thuộc: Danh mục sáp nhập tỉnh 2025 (L3); located_in có valid_from/valid_to

```cypher
MATCH (old:Location:Province {name: $old_province})-[m:MERGED_INTO]->(new:Location:Province)
OPTIONAL MATCH (o:Organization)-[:LOCATED_IN]->(old)
RETURN new.name AS tinh_moi, m.valid_from AS tu_ngay, collect(o.name) AS co_quan_tinh_cu
```

#### Q03 — Những sự kiện nào đã diễn ra ở tỉnh X (lọc theo năm Y)?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$province` = "Tỉnh Quảng Trị", `$year` = "2025"
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Kỳ thi tuyển sinh lớp 10 THPT Quảng Trị năm 2025
- Phụ thuộc: Bóc năm từ tên (L1) vào Event.year

```cypher
MATCH (e:Event)-[:HELD_IN]->(l:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province {name: $province})
WHERE $year IS NULL OR e.year = $year
RETURN e.subtype AS loai, e.name AS su_kien, e.year AS nam ORDER BY nam DESC
```

#### Q04 — Tỉnh X có những thiết chế văn hóa – thể thao nào (thư viện, sân vận động, công viên, bảo tàng...)?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Facility`: 3,173 node trong dữ liệu
- Ví dụ tham số: `$province` = "Tỉnh Hà Tĩnh"
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Thư viện tỉnh Hà Tĩnh

```cypher
MATCH (f:Facility)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN f.subtype AS loai, f.name AS co_so ORDER BY loai, co_so
```

### Tổ chức

#### Q05 — Đơn vị A trực thuộc những cấp nào (lên đến cấp cao nhất), mỗi cấp đặt ở đâu?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$org` = "Nhà tạm giữ Công an huyện Cam Lộ"
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Công an tỉnh Quảng Trị
- Phụ thuộc: Suy luận cấp trên–cấp dưới theo mẫu tên (L4), vd 'X huyện A' -> 'X tỉnh B'

```cypher
MATCH (a:Organization {name: $org})-[:PART_OF*1..4]->(up:Organization)
OPTIONAL MATCH (up)-[:LOCATED_IN]->(l:Location)
RETURN up.name AS cap_tren, l.name AS dia_ban
```

#### Q06 — Cơ quan X có những đơn vị trực thuộc (trực tiếp và gián tiếp) nào ở tỉnh Y?

- Ưu tiên: **should** · Số bước: 3+
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$org` = "Bộ Công an", `$province` = "Tỉnh Quảng Trị"
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Công an tỉnh Quảng Trị
- Phụ thuộc: Entity resolution: 'Bộ Công an' / 'Bộ Công an Việt Nam' là một node

```cypher
MATCH (sub:Organization)-[:PART_OF*1..4]->(top:Organization {name: $org})
MATCH (sub)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN DISTINCT sub.name AS don_vi
```

#### Q07 — Cơ sở F do tổ chức nào quản lý, tổ chức đó trực thuộc cơ quan nào?

- Ưu tiên: **should** · Số bước: 2
- Điểm xuất phát `Facility`: 3,173 node trong dữ liệu
- Ví dụ tham số: `$facility` = "Thư viện tỉnh Hà Tĩnh"
- `operated_by`: L1, L5 — Ít tín hiệu trong tên (gold 2 nhãn, 50% [N])
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])

```cypher
MATCH (f:Facility {name: $facility})-[:OPERATED_BY]->(o:Organization)
OPTIONAL MATCH (o)-[:PART_OF]->(up:Organization)
RETURN o.name AS don_vi_quan_ly, up.name AS truc_thuoc
```

#### Q08 — Những tổ chức nào đặt trụ sở / hoạt động tại cơ sở F?

- Ưu tiên: **could** · Số bước: 1
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$facility` = "Sân vận động Mỹ Đình (Khu liên hợp thể thao quốc gia)"
- `based_at`: L1 — Tổ chức có tên cơ sở trong ngoặc (gold 3 nhãn, 100% [N])
- Phụ thuộc: Graph có 232 cạnh based_at (vd 8 tổ chức đặt tại Chùa Diệu Pháp) nhưng cơ sở ví dụ không có tổ chức nào nêu trong tên — tham số ví dụ chọn ở Bước 3, giữ nguyên để không thổi phồng kết quả

```cypher
MATCH (o:Organization)-[:BASED_AT]->(f:Facility {name: $facility})
RETURN o.name AS to_chuc
```

#### Q09 — Tổ chức X đã được tổ chức lại / đổi tên thành những tổ chức nào (chuỗi kế thừa)?

- Ưu tiên: **could** · Số bước: 1+
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$org` = "Bảo tàng Quân đoàn 3 (cũ)"
- `succeeded_by`: L1, L3 — Dấu '(cũ)', 'nay là' trong tên/mô tả (gold 1 nhãn, 100% [N])
- Phụ thuộc: succeeded_by: dữ liệu chỉ có tên, không có thông tin tổ chức lại / đổi tên -> cần nguồn ngoài (Wikidata P1366, văn bản sáp nhập)

```cypher
MATCH p = (a:Organization {name: $org})-[:SUCCEEDED_BY*1..5]->(b)
RETURN [n IN nodes(p) | n.name] AS chuoi_ke_thua
```

#### Q10 — Liên hiệp/Mặt trận X có những tổ chức thành viên nào?

- Ưu tiên: **should** · Số bước: 1
- Điểm xuất phát `Organization`: 43,878 node trong dữ liệu
- Ví dụ tham số: `$org` = "Liên hiệp các Hội KH&KT Việt Nam VUSTA"
- `member_of`: L4 — Liên hiệp hội tỉnh -> Liên hiệp hội TW theo mẫu tên (chưa có nhãn gold)
- Kết quả phải có (đánh giá ở bước 7): Liên hiệp các Hội Khoa học và Kỹ thuật tỉnh Bắc Ninh
- Phụ thuộc: Entity resolution tên viết tắt (KH&KT, VUSTA)

```cypher
MATCH (m:Organization)-[:MEMBER_OF]->(u:Organization {name: $org})
RETURN m.name AS thanh_vien ORDER BY thanh_vien
```

### Sự kiện

#### Q11 — Chuỗi sự kiện S đã tổ chức những kỳ nào, vào năm nào?

- Ưu tiên: **must** · Số bước: 1
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$series` = "Hoa hậu Việt Nam"
- `edition_of`: L1 — Tên kỳ = tên chuỗi + năm/lần thứ/mùa -> khớp node is_series (gold 10 nhãn, 100% [N])
- Kết quả phải có (đánh giá ở bước 7): Hoa hậu Việt Nam 2002; Hoa hậu Việt Nam 2022; Hoa hậu Việt Nam 2024

```cypher
MATCH (e:Event)-[r:EDITION_OF]->(s:Event {name: $series, is_series: true})
RETURN e.name AS ky, coalesce(r.year, e.year) AS nam, r.edition_number AS so_ky ORDER BY nam
```

#### Q12 — Các kỳ của chuỗi sự kiện S được tổ chức ở những địa phương nào?

- Ưu tiên: **must** · Số bước: 2
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$series` = "Liên hoan Phim Việt Nam LHPVN"
- `edition_of`: L1 — Tên kỳ = tên chuỗi + năm/lần thứ/mùa -> khớp node is_series (gold 10 nhãn, 100% [N])
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- Kết quả phải có (đánh giá ở bước 7): Liên hoan phim Việt Nam lần thứ XIV (Buôn Ma Thuột 2004); Liên hoan phim Việt Nam lần thứ XVIII (Quảng Ninh 2013)
- Phụ thuộc: Entity resolution: chọn/tạo node chuỗi chuẩn 'Liên hoan phim Việt Nam'

```cypher
MATCH (e:Event)-[:EDITION_OF]->(s:Event {name: $series})
OPTIONAL MATCH (e)-[:HELD_IN]->(l:Location)
RETURN e.name AS ky, e.year AS nam, l.name AS dia_diem ORDER BY nam
```

#### Q13 — Sự kiện E do đơn vị nào tổ chức, đơn vị đó trực thuộc cơ quan nào?

- Ưu tiên: **should** · Số bước: 2
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$event` = "Đại hội Thể thao Công an Nhân dân lần thứ VIII"
- `organized_by`: L1, L3, L5 — Tên đơn vị trong tên sự kiện; sự kiện lớn: Wikidata P664; còn lại L5 (gold 18 nhãn, 44% [N])
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- Phụ thuộc: organized_by phần lớn cần tri thức ngoài (L3 Wikidata / L5)

```cypher
MATCH (e:Event {name: $event})-[:ORGANIZED_BY]->(o:Organization)
OPTIONAL MATCH (o)-[:PART_OF]->(up:Organization)
RETURN o.name AS don_vi_to_chuc, up.name AS truc_thuoc
```

#### Q14 — Những sự kiện thể thao nào được tổ chức tại các cơ sở thể thao của tỉnh X?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Event:SportsEvent`: 3,511 node trong dữ liệu
- Ví dụ tham số: `$province` = "Thành phố Hà Nội"
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Phụ thuộc: Chỉ 2/26k sự kiện thể thao nêu tên sân trong tên -> cần nguồn ngoài (lịch thi đấu, mô tả sự kiện)

```cypher
MATCH (e:Event:SportsEvent)-[:HELD_IN]->(f:Facility:SportsFacility)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN f.name AS co_so, collect(e.name) AS su_kien
```

#### Q15 — Sự kiện lớn E gồm những sự kiện / nội dung con nào?

- Ưu tiên: **should** · Số bước: 1
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$event` = "SEA Games 31 (Việt Nam đăng cai 2021/2022)"
- `sub_event_of`: L1, L3, L4 — Tên sự kiện con chứa tên sự kiện lớn (vd 'Trận Him Lam (mở màn Điện Biên Phủ)'); Wikidata P361 cho trận đánh/chiến dịch; gắn chiến dịch vào chiến tranh theo khoảng năm (L4) (gold 15 nhãn, 7% [N])
- Kết quả phải có (đánh giá ở bước 7): Esports SEA Games 31 (Việt Nam đăng cai); Môn Bóng đá nữ SEA Games 31 (Việt Nam 2021)

```cypher
MATCH (sub:Event)-[:SUB_EVENT_OF*1..2]->(e:Event {name: $event})
RETURN sub.subtype AS loai, sub.name AS su_kien_con
```

#### Q16 — Chương trình truyền hình T phát trên đài nào, đài đó trực thuộc cơ quan nào?

- Ưu tiên: **should** · Số bước: 2
- Điểm xuất phát `Event:TVProgram`: 859 node trong dữ liệu
- Ví dụ tham số: `$program` = "Ai Là Triệu Phú"
- `broadcast_by`: L1, L2 — Tên kênh trong tên chương trình + bảng kênh -> đài (gold 2 nhãn, 0% [N])
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- Kết quả phải có (đánh giá ở bước 7): Đài Truyền hình Việt Nam (VTV)
- Phụ thuộc: Bóc tên kênh trong tên chương trình (VTV3...) + bảng kênh -> đài (L2/L3)

```cypher
MATCH (t:Event:TVProgram {name: $program})-[:BROADCAST_BY]->(m:Organization:MediaOrganization)
OPTIONAL MATCH (m)-[:PART_OF]->(up:Organization)
RETURN m.name AS dai, up.name AS truc_thuoc
```

#### Q17 — Ở tỉnh X đã có những lễ khánh thành / khởi công công trình nào?

- Ưu tiên: **should** · Số bước: 2+
- Điểm xuất phát `Event:Ceremony`: 1,024 node trong dữ liệu
- Ví dụ tham số: `$province` = "Thành phố Hà Nội"
- `inaugurates`: L1 — 'Lễ khánh thành/khởi công/thông xe X' -> X (gold 5 nhãn, 100% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Lễ khánh thành Bảo tàng Hà Nội

```cypher
MATCH (c:Event:Ceremony)-[i:INAUGURATES]->(w)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
WHERE w:Facility OR w:Project
RETURN c.name AS le, i.stage AS giai_doan, w.name AS cong_trinh, c.year AS nam
```

#### Q18 — Những sự kiện nào kỷ niệm / tưởng niệm sự kiện lịch sử P?

- Ưu tiên: **could** · Số bước: 1
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$target` = "Chiến dịch Điện Biên Phủ"
- `commemorates`: L1 — 'Lễ kỷ niệm/giỗ/tưởng niệm X' -> X (gold 6 nhãn, 100% [N])
- Kết quả phải có (đánh giá ở bước 7): Lễ kỷ niệm Ngày Chiến thắng Điện Biên Phủ (7/5)

```cypher
MATCH (e:Event)-[:COMMEMORATES]->(p:Event {name: $target})
RETURN e.name AS su_kien, e.year AS nam ORDER BY nam
```

### Lịch sử – quân sự

#### Q19 — Chiến dịch C gồm những trận đánh nào, diễn ra ở đâu?

- Ưu tiên: **must** · Số bước: 2
- Điểm xuất phát `Event:Battle`: 291 node trong dữ liệu
- Ví dụ tham số: `$campaign` = "Chiến dịch Điện Biên Phủ"
- `sub_event_of`: L1, L3, L4 — Tên sự kiện con chứa tên sự kiện lớn (vd 'Trận Him Lam (mở màn Điện Biên Phủ)'); Wikidata P361 cho trận đánh/chiến dịch; gắn chiến dịch vào chiến tranh theo khoảng năm (L4) (gold 15 nhãn, 7% [N])
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- Kết quả phải có (đánh giá ở bước 7): Trận Him Lam (mở màn Điện Biên Phủ); Trận đồi A1 (Điện Biên Phủ)
- Phụ thuộc: Entity resolution: 'Chiến dịch Điện Biên Phủ' / '... 1954' là một node; Gold set: sub_event_of chỉ 7% suy được từ tên -> cần L3 (Wikidata) hoặc L4

```cypher
MATCH (b:Event:Battle)-[:SUB_EVENT_OF]->(c:Event:MilitaryCampaign {name: $campaign})
OPTIONAL MATCH (b)-[:HELD_IN]->(l:Location)
RETURN b.name AS tran_danh, l.name AS dia_diem
```

#### Q20 — Chiến dịch / trận đánh C thuộc cuộc chiến tranh nào?

- Ưu tiên: **should** · Số bước: 1+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$event` = "Chiến dịch Hồ Chí Minh"
- `sub_event_of`: L1, L3, L4 — Tên sự kiện con chứa tên sự kiện lớn (vd 'Trận Him Lam (mở màn Điện Biên Phủ)'); Wikidata P361 cho trận đánh/chiến dịch; gắn chiến dịch vào chiến tranh theo khoảng năm (L4) (gold 15 nhãn, 7% [N])
- Kết quả phải có (đánh giá ở bước 7): Kháng chiến chống Mỹ cứu nước (1954-1975)
- Phụ thuộc: Gắn chiến dịch vào chiến tranh theo khoảng năm (L4) hoặc Wikidata P361 (L3)

```cypher
MATCH (c:Event {name: $event})-[:SUB_EVENT_OF*1..3]->(w:Event:War)
RETURN w.name AS chien_tranh
```

### Thiên tai – sự cố – ứng phó

#### Q21 — Những thiên tai / sự cố nào đã ảnh hưởng tới tỉnh X?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Event:Disaster`: 1,993 node trong dữ liệu
- Ví dụ tham số: `$province` = "Tỉnh Quảng Trị"
- `affected`: L1 — Địa danh trong tên thiên tai, sự cố, trận đánh (gold 18 nhãn, 44% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Trận lũ lụt Quảng Trị năm 2023

```cypher
MATCH (d:Event:Disaster)-[:AFFECTED]->(l:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province {name: $province})
RETURN DISTINCT d.name AS su_kien, d.year AS nam ORDER BY nam DESC
```

#### Q22 — Những chiến dịch cứu trợ nào ứng phó thảm họa D, và thảm họa đó ảnh hưởng những địa phương nào?

- Ưu tiên: **must** · Số bước: 2
- Điểm xuất phát `Event:Campaign`: 1,289 node trong dữ liệu
- Ví dụ tham số: `$disaster` = "Bão Yagi 2024"
- `responds_to`: L1 — 'Chiến dịch cứu trợ ... bão X' -> X (gold 2 nhãn, 50% [N])
- `affected`: L1 — Địa danh trong tên thiên tai, sự cố, trận đánh (gold 18 nhãn, 44% [N])
- Kết quả phải có (đánh giá ở bước 7): Chiến dịch cứu hộ Làng Nủ (Lào Cai, bão Yagi 2024)
- Phụ thuộc: Entity resolution: 7 node 'Bão Yagi ...' phải gộp thành một

```cypher
MATCH (d:Event:Disaster {name: $disaster})
OPTIONAL MATCH (c:Event:Campaign)-[:RESPONDS_TO]->(d)
OPTIONAL MATCH (d)-[:AFFECTED]->(l:Location)
RETURN collect(DISTINCT c.name) AS chien_dich, collect(DISTINCT l.name) AS dia_phuong
```

#### Q23 — Sự cố D do tổ chức / doanh nghiệp nào gây ra, và đã có những cuộc biểu tình nào phản đối?

- Ưu tiên: **could** · Số bước: 2
- Điểm xuất phát `Event:Disaster`: 1,993 node trong dữ liệu
- Ví dụ tham số: `$disaster` = "Sự cố môi trường biển Formosa Hà Tĩnh (cá chết miền Trung, 2016)"
- `caused_by`: L1, L3 — Ít; tên doanh nghiệp trong tên sự cố (gold 1 nhãn, 100% [N])
- `responds_to`: L1 — 'Chiến dịch cứu trợ ... bão X' -> X (gold 2 nhãn, 50% [N])
- Kết quả phải có (đánh giá ở bước 7): Biểu tình phản đối Formosa 2016
- Kết quả phải có, node sinh ở bước 4: Formosa Hà Tĩnh

```cypher
MATCH (d:Event:Disaster {name: $disaster})
OPTIONAL MATCH (d)-[:CAUSED_BY]->(x)
OPTIONAL MATCH (p:Event:Protest)-[:RESPONDS_TO]->(d)
RETURN collect(DISTINCT x.name) AS nguyen_nhan, collect(DISTINCT p.name) AS bieu_tinh
```

### Giải thưởng – danh hiệu

#### Q24 — Những địa phương / đơn vị nào ở tỉnh X được phong danh hiệu Anh hùng LLVTND?

- Ưu tiên: **must** · Số bước: 2+
- Ví dụ tham số: `$province` = "Tỉnh Quảng Trị", `$award` = "Danh hiệu Anh hùng Lực lượng vũ trang nhân dân"
- `received_award`: L1 — Reification các entity 'X Anh hùng ...' (gold 5 nhãn, 100% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- Kết quả phải có (đánh giá ở bước 7): Công an tỉnh Quảng Trị
- Kết quả phải có, node sinh ở bước 4: Huyện Vĩnh Linh; Xã Vĩnh Ô
- Phụ thuộc: Tách entity 'X Anh hùng LLVTND' (reification, bước 4)

```cypher
MATCH (x)-[:RECEIVED_AWARD]->(a:Award {name: $award})
WHERE (x:Location OR x:Organization)
  AND EXISTS { (x)-[:LOCATED_IN*0..3]->(:Location:Province {name: $province}) }
RETURN labels(x) AS loai, x.name AS don_vi ORDER BY don_vi
```

#### Q25 — Giải thưởng G được trao tại sự kiện nào, do cơ quan nào trao tặng?

- Ưu tiên: **should** · Số bước: 2
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$award` = "Giải Báo chí Quốc gia"
- `presents_award`: L1 — 'Lễ trao giải X' -> Award X (gold 6 nhãn, 100% [N])
- `conferred_by`: L3, L5 — Tri thức ngoài (văn bản quy định giải) (gold 6 nhãn, 17% [N])

```cypher
MATCH (a:Award {name: $award})
OPTIONAL MATCH (e:Event)-[:PRESENTS_AWARD]->(a)
OPTIONAL MATCH (a)-[:CONFERRED_BY]->(o)
RETURN collect(DISTINCT e.name) AS le_trao, collect(DISTINCT o.name) AS co_quan_trao
```

#### Q26 — Giải thưởng / cuộc thi G dành cho phạm vi địa phương nào?

- Ưu tiên: **could** · Số bước: 1
- Điểm xuất phát `Award`: 3,766 node trong dữ liệu
- Ví dụ tham số: `$award` = "Giải Báo chí tỉnh An Giang (Nguyễn Quang Diêu)"
- `applies_to`: L1 — Địa danh trong tên giải/cuộc thi cấp tỉnh (gold 1 nhãn, 100% [N])
- Kết quả phải có, node sinh ở bước 4: Tỉnh An Giang

```cypher
MATCH (a:Award {name: $award})-[:APPLIES_TO]->(l:Location)
RETURN l.name AS pham_vi
```

### Phân loại

#### Q27 — Nhóm phân loại C (kể cả các nhóm con) gồm những entity nào?

- Ưu tiên: **must** · Số bước: 2+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$category` = "Lễ hội & nghi lễ"
- `instance_of`: L0 — Mọi node -> Category lá của path taxonomy (chưa có nhãn gold)
- `subcategory_of`: L0 — Cây Category từ path (chưa có nhãn gold)
- Kết quả phải có (đánh giá ở bước 7): Lễ hội Lim (Hội Lim)

```cypher
MATCH (e)-[:INSTANCE_OF]->(:Category)-[:SUBCATEGORY_OF*0..4]->(c:Category {name: $category})
RETURN DISTINCT e.name AS entity
```

#### Q28 — Thống kê số sự kiện theo loại ở từng tỉnh.

- Ưu tiên: **should** · Số bước: 2+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])

```cypher
MATCH (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->(prov:Location:Province)
RETURN prov.name AS tinh, e.subtype AS loai, count(DISTINCT e) AS so_su_kien
ORDER BY tinh, so_su_kien DESC
```

### Phức hợp (3+ bước, nhiều nhóm quan hệ)

#### Q29 — Những sự kiện nào do cơ quan X hoặc các đơn vị trực thuộc X tổ chức?

- Ưu tiên: **should** · Số bước: 2+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$org` = "Bộ Văn hóa, Thể thao và Du lịch"
- `organized_by`: L1, L3, L5 — Tên đơn vị trong tên sự kiện; sự kiện lớn: Wikidata P664; còn lại L5 (gold 18 nhãn, 44% [N])
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- Phụ thuộc: Mẫu truy vấn có kết quả trên graph (vd Chính phủ: 134 sự kiện, Quốc hội: 101) nhưng Bộ VHTTDL không có sự kiện organized_by nào suy được từ tên — tham số ví dụ giữ nguyên

```cypher
MATCH (e:Event)-[:ORGANIZED_BY]->(o:Organization)-[:PART_OF*0..3]->(top:Organization {name: $org})
RETURN o.name AS don_vi, collect(e.name) AS su_kien
```

#### Q30 — Các tổ chức của tỉnh cũ X đã tổ chức những sự kiện nào, và tỉnh cũ nay thuộc tỉnh mới nào?

- Ưu tiên: **should** · Số bước: 3
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$old_province` = "Tỉnh Quảng Bình"
- `organized_by`: L1, L3, L5 — Tên đơn vị trong tên sự kiện; sự kiện lớn: Wikidata P664; còn lại L5 (gold 18 nhãn, 44% [N])
- `located_in`: L1, L3, L4 — Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) (gold 98 nhãn, 89% [N])
- `merged_into`: L3 — Danh mục sáp nhập tỉnh/xã 2025 (chưa có nhãn gold)

```cypher
MATCH (e:Event)-[:ORGANIZED_BY]->(o:Organization)-[:LOCATED_IN]->(old:Location:Province {name: $old_province})
OPTIONAL MATCH (old)-[:MERGED_INTO]->(new:Location:Province)
RETURN new.name AS tinh_moi, o.name AS to_chuc, collect(e.name) AS su_kien
```

#### Q31 — Những sự kiện nào diễn ra tại các cơ sở do đơn vị thuộc cơ quan X quản lý?

- Ưu tiên: **could** · Số bước: 3+
- Điểm xuất phát `Event`: 27,258 node trong dữ liệu
- Ví dụ tham số: `$org` = "Bộ Văn hóa, Thể thao và Du lịch"
- `held_in`: L1, L5 — Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 (gold 46 nhãn, 78% [N])
- `operated_by`: L1, L5 — Ít tín hiệu trong tên (gold 2 nhãn, 50% [N])
- `part_of`: L1, L4 — Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) (gold 46 nhãn, 57% [N])
- Phụ thuộc: Graph chưa có đường đi Event -held_in-> Facility -operated_by-> Organization (operated_by mới có 69 cạnh, chủ yếu thư viện/bảo tàng tỉnh) -> cần nguồn ngoài

```cypher
MATCH (e:Event)-[:HELD_IN]->(f:Facility)-[:OPERATED_BY]->(o:Organization)-[:PART_OF*0..3]->(top:Organization {name: $org})
RETURN f.name AS co_so, o.name AS don_vi_quan_ly, collect(e.name) AS su_kien
```

## 5. Ngoài phạm vi

| Câu hỏi | Lý do | Cần gì để trả lời |
|---|---|---|
| Ai tham dự / ai đoạt giải / ai là người tổ chức (cá nhân) của sự kiện E? | Dữ liệu cá nhân thuộc domain People & Lifestyle; trong domain này Person chỉ là node tham chiếu. | Ghép graph liên domain (participates_in, works_for đã khai báo trong ontology). |
| Doanh nghiệp nào tài trợ / vận hành sự kiện, doanh thu bao nhiêu? | Doanh nghiệp thuộc domain Economy & Production; Company chỉ là node tham chiếu. | Ghép graph liên domain (sponsors, operated_by -> Company). |
| Sự kiện E có bao nhiêu người tham dự, kinh phí bao nhiêu? | Không có trường số liệu định lượng trong dữ liệu gốc. | Nguồn ngoài (báo chí, thống kê). |
| Nội dung, diễn biến chi tiết của sự kiện E là gì? | description trống hoặc rất ngắn với đa số entity; KG lưu quan hệ, không lưu văn bản. | Kết hợp truy hồi văn bản (GraphRAG). |
| Sự kiện E diễn ra chính xác ngày nào? | Phần lớn entity chỉ có năm (bóc từ tên), không có ngày. | Nguồn ngoài (Wikidata P585/P580) cho sự kiện lớn. |
| Sự kiện nào sắp diễn ra / đang diễn ra? | Dữ liệu là ảnh chụp tĩnh, không có lịch. | Nguồn lịch sự kiện cập nhật định kỳ. |
| Vì sao sự kiện A dẫn tới sự kiện B (quan hệ nhân quả ngầm)? | Chỉ có caused_by / responds_to cho cặp nêu rõ trong tên hoặc nguồn; không suy luận nhân quả tự do. | Trích xuất từ văn bản (LLM) — ngoài phạm vi hạn chế LLM. |
| Đánh giá, xếp hạng: lễ hội nào lớn nhất / nổi tiếng nhất? | Không có thuộc tính quy mô, lượt quan tâm. | Chỉ số ngoài (lượt khách, số bài báo...). |

## 6. Ưu tiên quan hệ cho bước 4

Quan hệ được câu hỏi `must` cần đến bóc trước. Cột gold: số nhãn trong gold set và tỷ lệ [N].

| Relationship | must | should | could | Lớp dự kiến | Gold (tỷ lệ [N]) | Ghi chú |
|---|---|---|---|---|---|---|
| `located_in` | 8 | 4 | 0 | L1, L3, L4 | 98 (89%) | Bóc tên địa danh trong tên/ngoặc (L1), khớp danh mục ĐVHC cũ+mới (L3), cây Xã–Huyện–Tỉnh (L3) |
| `held_in` | 4 | 1 | 1 | L1, L5 | 46 (78%) | Địa danh / tên cơ sở trong tên sự kiện; còn thiếu -> L5 |
| `affected` | 2 | 0 | 0 | L1 | 18 (44%) | Địa danh trong tên thiên tai, sự cố, trận đánh |
| `edition_of` | 2 | 0 | 0 | L1 | 10 (100%) | Tên kỳ = tên chuỗi + năm/lần thứ/mùa -> khớp node is_series |
| `part_of` | 1 | 5 | 1 | L1, L4 | 46 (57%) | Mẫu tên đơn vị con ('Khoa X - Bệnh viện Y', 'Nhà tạm giữ Công an huyện A'), suy cấp trên theo địa bàn (L4) |
| `sub_event_of` | 1 | 2 | 0 | L1, L3, L4 | 15 (7%) | Tên sự kiện con chứa tên sự kiện lớn (vd 'Trận Him Lam (mở màn Điện Biên Phủ)'); Wikidata P361 cho trận đánh/chiến dịch; gắn chiến dịch vào chiến tranh theo khoảng năm (L4) |
| `merged_into` | 1 | 1 | 0 | L3 | — | Danh mục sáp nhập tỉnh/xã 2025 |
| `responds_to` | 1 | 0 | 1 | L1 | 2 (50%) | 'Chiến dịch cứu trợ ... bão X' -> X |
| `instance_of` | 1 | 0 | 0 | L0 | — | Mọi node -> Category lá của path taxonomy |
| `received_award` | 1 | 0 | 0 | L1 | 5 (100%) | Reification các entity 'X Anh hùng ...' |
| `subcategory_of` | 1 | 0 | 0 | L0 | — | Cây Category từ path |
| `organized_by` | 0 | 3 | 0 | L1, L3, L5 | 18 (44%) | Tên đơn vị trong tên sự kiện; sự kiện lớn: Wikidata P664; còn lại L5 |
| `operated_by` | 0 | 1 | 1 | L1, L5 | 2 (50%) | Ít tín hiệu trong tên |
| `broadcast_by` | 0 | 1 | 0 | L1, L2 | 2 (0%) | Tên kênh trong tên chương trình + bảng kênh -> đài |
| `conferred_by` | 0 | 1 | 0 | L3, L5 | 6 (17%) | Tri thức ngoài (văn bản quy định giải) |
| `inaugurates` | 0 | 1 | 0 | L1 | 5 (100%) | 'Lễ khánh thành/khởi công/thông xe X' -> X |
| `member_of` | 0 | 1 | 0 | L4 | — | Liên hiệp hội tỉnh -> Liên hiệp hội TW theo mẫu tên |
| `presents_award` | 0 | 1 | 0 | L1 | 6 (100%) | 'Lễ trao giải X' -> Award X |
| `applies_to` | 0 | 0 | 1 | L1 | 1 (100%) | Địa danh trong tên giải/cuộc thi cấp tỉnh |
| `based_at` | 0 | 0 | 1 | L1 | 3 (100%) | Tổ chức có tên cơ sở trong ngoặc |
| `caused_by` | 0 | 0 | 1 | L1, L3 | 1 (100%) | Ít; tên doanh nghiệp trong tên sự cố |
| `commemorates` | 0 | 0 | 1 | L1 | 6 (100%) | 'Lễ kỷ niệm/giỗ/tưởng niệm X' -> X |
| `succeeded_by` | 0 | 0 | 1 | L1, L3 | 1 (100%) | Dấu '(cũ)', 'nay là' trong tên/mô tả |

Không có câu hỏi nào cần (để sau): `founded_by`, `participates_in`, `sponsors`, `works_for`.

## 7. Điều kiện tiên quyết

- **Danh mục đơn vị hành chính** (cũ và mới, kèm sáp nhập 2025): cần cho mọi câu lọc theo tỉnh (11 câu).
- **Entity resolution mức 2** (gộp biến thể tên cùng một thực thể, vd nhiều node 'Bão Yagi ...'): các câu Q06, Q10, Q12, Q19, Q22 chỉ đúng khi tham số khớp đúng một node chuẩn.
- **Bóc năm** từ tên vào `Event.year` (câu lọc theo năm).

<details><summary>10 tham số là node sinh ở bước 4 (chưa kiểm tra được)</summary>

- Q01: param province = 'Tỉnh Quảng Trị' (Location:Province) sẽ có sau bước 4
- Q02: param old_province = 'Tỉnh Quảng Bình' (Location:Province) sẽ có sau bước 4
- Q03: param province = 'Tỉnh Quảng Trị' (Location:Province) sẽ có sau bước 4
- Q04: param province = 'Tỉnh Hà Tĩnh' (Location:Province) sẽ có sau bước 4
- Q06: param province = 'Tỉnh Quảng Trị' (Location:Province) sẽ có sau bước 4
- Q14: param province = 'Thành phố Hà Nội' (Location:Province) sẽ có sau bước 4
- Q17: param province = 'Thành phố Hà Nội' (Location:Province) sẽ có sau bước 4
- Q21: param province = 'Tỉnh Quảng Trị' (Location:Province) sẽ có sau bước 4
- Q24: param province = 'Tỉnh Quảng Trị' (Location:Province) sẽ có sau bước 4
- Q30: param old_province = 'Tỉnh Quảng Bình' (Location:Province) sẽ có sau bước 4

</details>
