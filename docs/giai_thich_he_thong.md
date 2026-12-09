# Hiểu dự án Knowledge Graph Xã hội & Sự kiện từ đầu đến cuối

Tài liệu này kể lại toàn bộ dự án theo đúng thứ tự dữ liệu đi qua: từ một dòng JSON thô cho đến một câu hỏi chạy trên Neo4j. Ở mỗi bước đều có ví dụ lấy thẳng từ dữ liệu thật, để đọc xong bạn có thể tự giải thích cho người khác mà không cần nhìn code.

---

## 1. Bài toán: mình có gì trong tay và muốn có gì

### Dữ liệu đầu vào

File `branch_G.jsonl` có 98.096 dòng, mỗi dòng là một "entity" (một thứ có tên: một tổ chức, một sự kiện, một giải thưởng...). Một dòng trông như thế này (đã rút gọn):

```json
{
  "id": "000099a3-...",
  "canonical_name": "Mẹ Việt Nam Anh hùng Cao Thị Chời (Bến Tre)",
  "attrs": {
    "path": "G › Giải thưởng & danh hiệu tập thể › Danh hiệu vinh dự Nhà nước phong cá nhân › Bà mẹ Việt Nam Anh hùng (cá nhân được phong/truy tặng)",
    "tier": "T1",
    "where": "Bến Tre, Việt Nam",
    "category": "Mẹ Việt Nam Anh hùng"
  },
  "aliases": []
}
```

Điểm quan trọng nhất cần nhớ: **mỗi entity gần như chỉ có tên và đường phân loại (`path`)**. Không có mô tả, không có ngày tháng, và không có sẵn quan hệ nào với entity khác. Toàn bộ quan hệ trong graph đều phải tự suy ra. Đây là lý do của hầu hết các quyết định thiết kế bên dưới.

### Thứ mình muốn có

Một knowledge graph, tức là một mạng lưới gồm:

- **Node**: mỗi node là một thứ, ví dụ "Bão Yagi 2024", "Tỉnh Thái Nguyên".
- **Cạnh (quan hệ)**: một mũi tên có tên nối hai node, ví dụ `Bão Yagi 2024 —AFFECTED→ Thành phố Thái Nguyên` nghĩa là bão Yagi đã ảnh hưởng tới thành phố Thái Nguyên.

Khi đã có mạng lưới này, mình hỏi được những câu mà tìm kiếm theo tên không trả lời nổi, ví dụ: "Bộ Công an có những đơn vị trực thuộc nào ở tỉnh Quảng Trị, kể cả đơn vị cấp dưới của đơn vị cấp dưới?" Câu này phải đi qua nhiều cạnh nối tiếp nhau, gọi là truy vấn nhiều bước.

Hình dung một góc graph thật quanh Bão Yagi:

```
Chiến dịch cứu hộ Làng Nủ ──RESPONDS_TO──▶ Bão Yagi 2024 ──AFFECTED──▶ Thành phố Thái Nguyên ──LOCATED_IN──▶ Tỉnh Thái Nguyên
                                                ▲
Vụ chìm tàu cá Bình Định bão Yagi 2024 ──SUB_EVENT_OF──┘
```

Không cạnh nào trong hình này có sẵn trong dữ liệu. Tất cả đều được suy ra từ tên của các entity.

### Phạm vi của nhóm

Dữ liệu chung có 3 domain. Nhóm mình chỉ phụ trách **Society & Events** (Xã hội & Sự kiện). Hai domain còn lại là People (con người) và Economy (doanh nghiệp, sản xuất) do nhóm khác làm.

---

## 2. Bức tranh tổng thể: dữ liệu chảy qua 12 bước

Toàn bộ hệ thống là một pipeline, tức là một dây chuyền 12 bước (gọi là stage). Mỗi stage đọc kết quả của stage trước, làm một việc, rồi ghi kết quả ra thư mục riêng trong `data/`. Chạy cả dây chuyền chỉ bằng một lệnh:

```bash
python run_pipeline.py
```

| # | Stage | Việc nó làm | Ghi ra |
|---|---|---|---|
| 1 | `split_domain` | Chia 98.096 entity vào 3 domain, giữ lại phần Xã hội & Sự kiện | `data/01_split` |
| 2 | `clean` | Dọn rác, gộp bản trùng tên y hệt | `data/02_clean` |
| 3 | `map_nodes` | Quyết định mỗi entity là loại node gì | `data/03_nodes` |
| 4 | `resolve` | Gộp những entity thực chất là một (viết khác nhau) | `data/04_resolved` |
| 5 | `extract_relations` | Suy ra quan hệ giữa các node | `data/05_graph` |
| 6 | `validate` | Kiểm tra mọi node, mọi cạnh có hợp lệ theo ontology không | `data/06_validated` |
| 7 | `stats` | Thống kê, so với lần chạy trước | `runs/` |
| 8 | `ontology_doc` | Sinh tài liệu ontology từ file cấu hình | `docs/ontology.md` |
| 9 | `query_scope` | Sinh tài liệu danh sách câu hỏi | `docs/query_scope.md` |
| 10 | `ingest` | Nạp graph vào Neo4j | Neo4j |
| 11 | `export` | Đọc lại graph từ Neo4j, ghi ra file JSON | `data/07_export/graph.json` |
| 12 | `evaluate` | Chạy câu hỏi, đo chất lượng, viết báo cáo | `docs/evaluation_report.md` |

Có ba nguyên tắc xuyên suốt:

1. **Quy tắc nằm trong file cấu hình, không nằm cứng trong code.** Muốn đổi cách chia domain thì sửa `config/domain_rules.yaml`, muốn thêm luật trích quan hệ thì sửa `config/relation_rules.yaml`. Thư mục `config/` là nơi điều khiển mọi thứ.
2. **Chạy lại bao nhiêu lần cũng ra cùng kết quả.** Không có bước nào phụ thuộc may rủi hay vào một dịch vụ bên ngoài. Thêm dữ liệu thì chạy lại, mọi tài liệu và số liệu tự cập nhật.
3. **Không dùng LLM.** Mọi quan hệ đều đến từ luật, bảng tra, dữ liệu tham chiếu và suy luận. Vì sao lại chọn như vậy, xem mục 7.

Mỗi lần chạy ghi một file `runs/<thời điểm>/summary.json` chứa số liệu của từng stage (vào bao nhiêu, ra bao nhiêu, mất bao nhiêu giây), nhờ đó so sánh được giữa các lần chạy.

---

## 3. Đi qua từng bước, có ví dụ

### Bước 1. Chia domain (`split_domain`)

Mỗi entity phải thuộc đúng một domain. Luật nằm trong `config/domain_rules.yaml` và được xét từ trên xuống, gặp luật đầu tiên khớp thì dừng. Không khớp luật nào thì mặc định vào Xã hội & Sự kiện.

Ví dụ một luật:

```yaml
- name: person_tier_T1
  when: { tier: T1 }
  unless: { l2: "Danh hiệu Anh hùng tập thể" }
  domain: PEOPLE
```

Đọc là: entity có `tier` là T1 (cá nhân) thì vào domain People, trừ khi nó nằm trong nhóm "Danh hiệu Anh hùng tập thể". Lý do có chữ "trừ khi" là vì ở nhóm đó T1 lại dùng cho tập thể hoặc địa phương, không phải người.

Nhờ vậy "Mẹ Việt Nam Anh hùng Cao Thị Chời" ở ví dụ đầu bài đi sang People, còn "Trung đoàn 1 được phong Anh hùng LLVTND" thì ở lại domain của mình.

Kết quả: People 6.305, Economy 6.952, **Xã hội & Sự kiện 84.839**.

### Bước 2. Làm sạch (`clean`)

Bước này làm ba việc:

- **Đánh dấu nhóm phân loại "giữ chỗ"**, ví dụ những nhóm có tên kiểu "L2 Giáo dục". Đó là tên tạm của người làm taxonomy, không phải tên thật. Có 2.992 entity như vậy, được đánh dấu để rà soát.
- **Lọc bản ghi rác.** Chỉ có 1 bản ghi bị đánh dấu.
- **Gộp các bản trùng tên y hệt** (sau khi chuẩn hóa khoảng trắng, hoa thường). Có 571 nhóm trùng, 593 bản ghi bị gộp vào bản chính. Bản được giữ lại là bản có nhiều thông tin nhất.

Kết quả: 84.839 → **84.245 entity**.

### Bước 3. Quyết định loại node (`map_nodes`)

Ontology (giải thích kỹ ở mục 4) định nghĩa các loại node như Organization, Event, Facility... Bước này nhìn vào đường phân loại `path` của từng entity để gán loại. Ví dụ:

| Entity | Loại node | Loại con |
|---|---|---|
| Viện kiểm sát nhân dân huyện Diễn Châu (Nghệ An) | Organization | GovernmentAgency |
| Lễ hội Đền thờ Mạc Cửu (Hà Tiên) | Event | Festival |
| Nhà Thiếu nhi TP HCM | Facility | CulturalCenter |
| Ai Là Triệu Phú | Event | TVProgram |

Có hai trường hợp đặc biệt:

**Entity thực chất là một quan hệ.** Ví dụ "Tập thể được phong Anh hùng Lực lượng vũ trang nhân dân: Trung đoàn 1". Đây không phải là một "thứ", mà là một sự kiện trao danh hiệu cho Trung đoàn 1. Nếu để nguyên làm node thì graph bị méo. Pipeline biến nó thành một cạnh:

```
Trung đoàn 1 —RECEIVED_AWARD→ Danh hiệu Anh hùng Lực lượng vũ trang nhân dân
```

Kỹ thuật này gọi là reification. Có 2.914 entity được xử lý theo cách này.

**Entity không phải thực thể** (3.256 cái), ví dụ những mục chỉ là tên nhóm. Chúng bị loại.

Kết quả: **78.075 node**.

### Bước 4. Gộp thực thể (`resolve`) - phần khó nhất

Trong dữ liệu, cùng một thứ có thể xuất hiện nhiều lần với tên viết hơi khác nhau:

```
Lễ hội Đền thờ Mạc Cửu (Hà Tiên)
Lễ hội Đền thờ Mạc Cửu (Hà Tiên, Kiên Giang)
```

Hai dòng này là một lễ hội, cần gộp thành một node. Cách làm: tạo cho mỗi tên một **khóa chuẩn hóa** rồi gộp các entity có cùng khóa. Khóa được tạo bằng cách:

1. Bỏ phần trong ngoặc, vì đó thường là địa danh hoặc ghi chú. Chỉ giữ lại những ngoặc có chữ như "cũ", "mới", "cơ sở".
2. Viết thường, chuẩn hóa một số cách viết (danh sách thay thế nằm trong file cấu hình).
3. Với sự kiện, bỏ năm và ngày tháng, để "Lễ hội X 2023" và "Lễ hội X 2024" cùng thuộc chuỗi "Lễ hội X".

Dấu tiếng Việt được giữ nguyên. Cả hai tên trên đều cho khóa `lễ hội đền thờ mạc cửu`, nên được gộp.

Cùng khóa vẫn chưa chắc đã gộp. Các entity cùng khóa còn được tách tiếp theo địa bàn (xem bẫy 2), và theo phần ngoặc chỉ cơ quan chủ quản. Ví dụ "Phòng Tổ chức (Bộ Y tế)" và "Phòng Tổ chức (Sở Y tế Hà Nội)" có cùng khóa "phòng tổ chức" nhưng không bị gộp.

Cái khó là **gộp đủ nhưng không gộp nhầm**. Đây là ba cái bẫy đã gặp và cách xử lý:

**Bẫy 1: số hiệu không phải là năm.**
"Chiến dịch Đường số 4" và "Chiến dịch Đường số 18" là hai chiến dịch khác nhau. Phiên bản đầu bỏ mọi con số trong tên, nên hai cái này bị gộp sai. Bản sửa chỉ bỏ năm (4 chữ số) và ngày tháng, còn số hiệu thì giữ lại.

**Bẫy 2: cùng tên, khác tỉnh.**
Việt Nam có nhiều xã trùng tên. "Công an xã An Ninh (Cần Thơ)" và "Công an xã An Ninh (Tây Ninh)" là hai đơn vị khác nhau. Vì vậy khóa gộp kèm thêm địa bàn. Địa bàn được tra từ một **danh mục hành chính** (gazetteer) có cả danh sách đơn vị trước và sau đợt sáp nhập tỉnh năm 2025.

Chính cái bẫy này từng làm gộp sai: tên "xã An Ninh (Tây Ninh)" bị đọc vắt qua dấu ngoặc thành "xã An Ninh Tây". Lỗi đã được sửa bằng cách không cho tên địa danh vắt qua ranh giới ngoặc, dấu phẩy, dấu chấm phẩy.

**Bẫy 3: tiền tố chọn nhầm tỉnh.**
"Huyện Tân Uyên" có ở cả Lai Châu và Bình Dương. Nếu tên đã nêu tỉnh thì phải chọn đơn vị thuộc đúng tỉnh đó.

Để biết gộp có đúng không, pipeline lấy ngẫu nhiên 60 cặp đã gộp ra file `docs/review/er_sample.csv` để chấm tay. Lần chấm đầu đúng 58/60. Hai cặp sai đều thuộc bẫy 2 và 3. Sửa xong thì mẫu hiện tại đúng 60/60.

Kết quả: 3.432 cặp được gộp, 78.075 → **74.643 node**. Có 51.672 entity (69%) gắn được địa bàn.

### Bước 5. Trích quan hệ (`extract_relations`)

Quan hệ được trích theo **5 lớp**, từ chắc chắn nhất đến cần suy luận nhất. Mỗi cạnh ghi lại nó đến từ lớp nào (`method`) và luật nào (`rule`), nên lúc nào cũng truy ngược được lý do một cạnh tồn tại.

**L0: phân loại có sẵn.** Đường `path` cho biết entity thuộc nhóm nào. Đây là thông tin chắc chắn có:

```
Viện kiểm sát nhân dân huyện Diễn Châu —INSTANCE_OF→ (nhóm) Viện kiểm sát nhân dân & viện kiểm sát quân sự
```

76.740 cạnh. Loại cạnh này giúp phân nhóm, nhưng không nói gì về mối liên hệ giữa các thực thể với nhau.

**L1: luật trên tên.** Đọc tên rồi suy quan hệ. Đây là lớp quan trọng nhất. Một số ví dụ thật:

| Tên entity | Luật | Cạnh sinh ra |
|---|---|---|
| Viện kiểm sát nhân dân huyện Diễn Châu (Nghệ An) | tên chứa địa danh | `LOCATED_IN` Huyện Diễn Châu |
| Sàn Giao dịch Việc làm Đắk Nông | sự kiện chứa địa danh | `HELD_IN` Tỉnh Đắk Nông |
| Viện Quân y 354 (Tổng cục Hậu cần) | đơn vị cha trong ngoặc | `PART_OF` Tổng cục Hậu cần |
| Lễ hội Đền thờ Ông Hoàng Bảy (Bảo Hà, Lào Cai) | tên công trình trong tên lễ hội | `HELD_IN` Đền thờ Ông Hoàng Bảy |
| Lễ thông xe cao tốc Hạ Long – Vân Đồn | lễ khánh thành / thông xe | `INAUGURATES` Cao tốc Hạ Long – Vân Đồn |
| Tuần lễ Khoa học Công nghệ VinFuture 2025 | có năm, thuộc một chuỗi | `EDITION_OF` Tuần lễ Khoa học công nghệ VinFuture |
| Hội nghị Khoa học Bệnh viện Trung ương Thái Nguyên | tên tổ chức trong tên sự kiện | `ORGANIZED_BY` Bệnh viện Trung ương Thái Nguyên |

56.050 cạnh. Luật trên tên cũng có lúc sai, và lớp này có precision thấp nhất (93%). Hai ví dụ cạnh sai từng có trong graph:

```
Lễ phát động Phong trào Thanh niên tình nguyện —HELD_IN→ Động Phong
Viện Hải dương học                            —LOCATED_IN→ Tỉnh Hải Dương
```

Ở ví dụ đầu, luật "tên có địa danh tự nhiên" thấy chữ "động Phong" (ghép từ "phát **động** **Phong** trào") rồi khớp nhầm với một hang động tên Động Phong. Ở ví dụ sau, "Hải dương học" (ngành khoa học về biển) bị đọc thành tỉnh Hải Dương. Cả hai đã được sửa bằng một quy tắc viết hoa:

- Địa danh tự nhiên bắt đầu bằng "Động", "Biển" chỉ được nhận khi chữ đó viết hoa ("Động Phong Nha" thì nhận, "phát động Phong trào" thì không).
- Địa danh hành chính không có tiền tố ("Hải Dương", không có chữ "tỉnh" đứng trước) phải có chữ cuối viết hoa. "Hải dương học" bị loại, còn "Bệnh viện Mắt Hải Dương" vẫn nhận. Nếu cả câu đều là chữ thường (chẳng hạn văn bản đã chuẩn hóa) thì quy tắc này được bỏ qua.

Sau khi sửa, 338 cạnh bị bỏ, hầu hết là cạnh sai (192 cạnh "Động ...", ngoài ra còn các trường hợp như "Đại học Bách khoa" bị gán vào Phường Bách Khoa, "Trung tâm Văn hóa" bị gán vào Xã Văn Hóa), và 119 cạnh đúng được thêm vào. Ví dụ "Viện Hải dương học Nha Trang" giờ nối đúng với Thành phố Nha Trang. Các lỗi kiểu này được tìm ra nhờ chấm mẫu (bước 6). Những dạng đã sửa trước đó: "Đình", "Tháp" nằm trong tên người ("Vũ Đình Tuấn") hoặc tên tỉnh ("Đồng Tháp") từng sinh ra node đình, tháp giả.

**L2: bảng tra.** Những kiến thức nhỏ, cố định, viết thành bảng. Hiện chỉ có bảng "kênh truyền hình thuộc đài nào":

```
Giải Bóng chuyền Sinh viên Toàn quốc VTV Cup SV —BROADCAST_BY→ Đài Truyền hình Việt Nam
```

113 cạnh.

**L3: dữ liệu tham chiếu.** Lấy từ nguồn chính thức bên ngoài, chủ yếu là danh mục hành chính và nghị quyết sáp nhập:

```
Quận Ba Đình —LOCATED_IN→ Thành phố Hà Nội      (nguồn: provinces.open-api.vn; NQ 202/2025/QH15)
```

Nhiều quan hệ hành chính có **thời hạn hiệu lực**. Ví dụ `Thị xã Sông Cầu —LOCATED_IN→ Tỉnh Phú Yên` mang `valid_to: 2025-07-01`, vì từ ngày đó Phú Yên đã sáp nhập vào tỉnh khác. Nhờ vậy graph biết cả quan hệ hiện tại lẫn quan hệ trước sáp nhập. 7.338 cạnh.

**L4: suy luận và lan truyền.** Từ các cạnh đã có, suy ra cạnh mới:

| Ví dụ | Suy luận |
|---|---|
| Viện kiểm sát nhân dân huyện Diễn Châu (Nghệ An) `PART_OF` Viện kiểm sát nhân dân tỉnh Nghệ An | Cơ quan cấp huyện thuộc cơ quan cùng ngành cấp tỉnh |
| Trường PTDTNT tỉnh Quảng Trị `PART_OF` Sở Giáo dục và Đào tạo tỉnh Quảng Trị | Trường THPT cấp tỉnh thuộc Sở GD&ĐT |
| Kỳ thi tuyển sinh lớp 10 THPT Bắc Ninh năm 2023 `ORGANIZED_BY` Sở GD&ĐT tỉnh Bắc Ninh | Kỳ thi lớp 10 của tỉnh do Sở GD&ĐT tổ chức |
| Trận đánh cầu Rạch Chiếc 1975 `SUB_EVENT_OF` Kháng chiến chống Mỹ (1954-1975) | Trận đánh nằm trong khoảng năm của cuộc chiến |
| Hội nghị lần thứ tư BCH Trung ương khóa XII `EDITION_OF` Hội nghị lần thứ tư BCH Trung ương | Tạo node "chuỗi" để nối các kỳ |

15.541 cạnh. Lớp này cũng **lan truyền** thông tin giữa các node liên quan. Ví dụ: kỳ "Show Ai Là Triệu Phú phát VTV3 19h" có cạnh `BROADCAST_BY` Đài Truyền hình Việt Nam nhờ bảng tra L2 (tên có "VTV3"). L4 lan cạnh đó lên chuỗi "Ai Là Triệu Phú", dù tên chuỗi không nhắc gì tới VTV.

Tổng cộng: **155.782 cạnh**, gồm 20 loại quan hệ.

Sau bước này còn 26.832 entity thiếu những quan hệ mà các câu hỏi quan trọng cần. Danh sách được ghi ra `data/05_graph/residual_l5.jsonl`. Nếu sau này muốn thử LLM (lớp L5), đây chính là phạm vi tối đa cần xử lý.

### Bước 6. Kiểm tra hợp lệ (`validate`)

Trước khi được đưa vào database, mọi node và mọi cạnh đều phải qua một loạt kiểm tra. Danh sách kiểm tra nằm trong `config/validation.yaml`. Mỗi loại lỗi có một hành động: `drop` (loại bỏ), `warn` (giữ nhưng báo cáo), hoặc `fail` (dừng cả pipeline vì đây là lỗi không được phép xảy ra).

Vài ví dụ:

| Kiểm tra | Hành động | Ví dụ lỗi |
|---|---|---|
| `rel_pair_not_allowed` | drop | Cạnh `HELD_IN` nối từ một Award, trong khi ontology chỉ cho phép nguồn là Event |
| `rel_admin_level` | drop | `Tỉnh X —LOCATED_IN→ Xã Y`, tức là cấp cao lại nằm trong cấp thấp |
| `rel_cycle` | drop | A thuộc B, B lại thuộc A |
| `rel_duplicate` | drop | Hai cạnh giống hệt nhau, giữ cạnh có độ tin cậy cao hơn |
| `node_unknown_type` | fail | Node có loại không có trong ontology |

Lần chạy cuối có **0 vi phạm**, không cạnh nào bị loại. Điều này không có nghĩa là validate thừa: nó đóng vai trò lưới an toàn, mỗi khi sửa luật mà lỡ sinh cạnh sai loại thì bước này sẽ chặn lại.

Bước này còn làm một việc quan trọng: **lấy mẫu ngẫu nhiên 100 cạnh mỗi lớp** ra các file `docs/review/relation_sample_L0.csv` ... `L4.csv`. Mỗi dòng có cột `correct` để điền 1 (đúng) hoặc 0 (sai). Nhãn được giữ theo id cạnh, nên lần chạy sau chỉ cần chấm những dòng mới.

### Bước 7, 8, 9. Thống kê và sinh tài liệu

- `stats`: thống kê số node, số cạnh, độ phủ, rồi so với lần chạy trước.
- `ontology_doc`: đọc `config/ontology.yaml` rồi viết ra `docs/ontology.md`. **Không sửa tay file md này**, sửa YAML rồi chạy lại.
- `query_scope`: viết `docs/query_scope.md` từ `config/queries.yaml`.

### Bước 10. Nạp vào Neo4j (`ingest`)

Neo4j là một graph database: thay vì bảng và dòng như SQL, nó lưu thẳng node và cạnh, và truy vấn bằng ngôn ngữ Cypher. Lý do chọn Neo4j thay vì các lựa chọn khác được viết ở `docs/ontology.md`, mục 7.

Mỗi node mang 3 nhãn (label). Ví dụ một lễ hội:

```
(:Entity:Event:Festival {id: "...", name: "Lễ hội Đền thờ Mạc Cửu (Hà Tiên)", aliases: [...], run_id: "20261209_103942"})
```

- `Entity` là nhãn chung cho mọi node, dùng để đặt ràng buộc "id không được trùng".
- `Event` là loại node, `Festival` là loại con. Nhờ vậy truy vấn được ở cả hai mức: `MATCH (e:Event)` lấy mọi sự kiện, `MATCH (e:Festival)` chỉ lấy lễ hội.

Cách nạp đảm bảo **chạy lại bao nhiêu lần cũng không sinh bản sao**:

- Dùng `MERGE` theo id thay vì `CREATE`. `MERGE` nghĩa là "có rồi thì cập nhật, chưa có thì tạo mới". Nạp lần thứ hai thì node cũ được ghi đè, không có thêm node mới.
- Mỗi node, mỗi cạnh được đóng dấu `run_id` của lần chạy hiện tại. Nạp xong, cái gì vẫn mang `run_id` cũ thì có nghĩa là không còn trong dữ liệu mới, và sẽ bị xóa.

Ví dụ: hôm nay có entity "Lễ hội X". Ngày mai dữ liệu mới không còn nó (bị xóa, hoặc bị gộp vào entity khác). Chạy lại pipeline thì node "Lễ hội X" vẫn mang `run_id` của hôm qua, nên bị xóa. DB luôn khớp đúng với dữ liệu mới nhất.

Sau khi nạp, pipeline kiểm tra trên DB: id node trùng = 0, id cạnh trùng = 0, và số node, số cạnh trong DB bằng đúng số đã validate. Trong 12 lần nạp gần nhất, lần nào cũng khớp.

### Bước 11. Xuất file (`export`)

Đọc lại **toàn bộ graph từ Neo4j** (không đọc từ file trung gian), ghi ra `data/07_export/graph.json` (89 MB) và bản nén `graph.json.gz` (13,4 MB). Đọc từ DB chứ không phải từ file là có chủ đích: nếu số lượng trong file JSON khớp số đã validate thì chứng tỏ quá trình nạp không làm mất gì. Bản nén đã được đính kèm vào một bản nháp Release trên GitHub.

### Bước 12. Đánh giá (`evaluate`)

Chạy toàn bộ câu hỏi trên Neo4j, đo chất lượng, rồi viết `docs/evaluation_report.md`. Các con số và cách hiểu chúng nằm ở mục 6.

---

## 4. Ontology: bản thiết kế của graph

Ontology là bản quy định graph được phép chứa những gì. Nó trả lời ba câu hỏi:

**Có những loại node nào?** Có 8 loại chính: Organization (tổ chức), Event (sự kiện), Facility (cơ sở, công trình), Location (địa danh), Award (giải thưởng, danh hiệu), Project (dự án), Category (nhóm phân loại), Person (một ít cá nhân). Các loại này chia tiếp thành 57 loại con. Riêng Event có 21 loại con như Festival, Conference, SportsEvent, Disaster...

**Có những loại quan hệ nào, nối từ đâu đến đâu?** Có 25 loại. Mỗi loại quy định rõ được nối từ loại node nào tới loại node nào, ví dụ:

| Quan hệ | Từ | Đến | Ví dụ |
|---|---|---|---|
| `held_in` | Event | Location, Facility | Lễ hội Chùa Pháp Vân Dâu → Tỉnh Bắc Ninh |
| `part_of` | Organization | Organization | Viện Quân y 354 → Tổng cục Hậu cần |
| `received_award` | Organization, Location | Award | Trung đoàn 1 → Danh hiệu Anh hùng LLVTND |
| `affected` | Event (Disaster, War...) | Location | Bão Yagi 2024 → Tỉnh Bình Định |
| `responds_to` | Event | Event | Chiến dịch cứu hộ Làng Nủ → Bão Yagi 2024 |

**Cạnh mang thông tin gì?** Mỗi cạnh có: lớp trích xuất (`method`), luật (`rule`), độ tin cậy (`confidence`), nguồn (`provenance`), chuỗi bằng chứng (`evidence`, thường là chính cái tên đã sinh ra cạnh), và thời hạn hiệu lực nếu có.

Toàn bộ nằm trong `config/ontology.yaml`. Bước validate dùng chính file này để chặn cạnh sai loại.

---

## 5. Đọc một câu truy vấn thật

Query Scope là danh sách 31 câu hỏi được đặt ra từ đầu dự án để định hướng graph cần có những gì. Lấy câu Q06 làm ví dụ:

> Cơ quan X có những đơn vị trực thuộc (trực tiếp và gián tiếp) nào ở tỉnh Y?

Cypher:

```cypher
MATCH (sub:Organization)-[:PART_OF*1..4]->(top:Organization {name: $org})
MATCH (sub)-[:LOCATED_IN*1..3]->(prov:Location:Province {name: $province})
RETURN DISTINCT sub.name AS don_vi
```

Đọc từng dòng:

- Dòng 1: tìm mọi tổ chức `sub` đi theo cạnh `PART_OF` từ 1 đến 4 bước thì tới cơ quan `top` có tên là `$org`. Phần `*1..4` là "đường đi biến độ dài". Nó bắt được cả đơn vị trực thuộc trực tiếp lẫn đơn vị cấp dưới của đơn vị cấp dưới.
- Dòng 2: trong số đó, chỉ giữ những `sub` đi theo `LOCATED_IN` từ 1 đến 3 bước thì tới tỉnh `$province`. Ba bước là vì có thể phải đi xã → huyện → tỉnh.
- Dòng 3: trả về tên, bỏ trùng.

Với `$org = "Bộ Công an"` và `$province = "Tỉnh Quảng Trị"`, kết quả có "Công an tỉnh Quảng Trị", "Trại tạm giam Công an tỉnh Quảng Trị", "Phòng Cảnh sát PCCC và CNCH Công an tỉnh Quảng Trị"...

Hãy nhìn đường đi để thấy các lớp phối hợp với nhau thế nào:

```
Phòng Cảnh sát PCCC ... Công an tỉnh Quảng Trị
   —PART_OF (L1, đơn vị cha trong tên)→ Công an tỉnh Quảng Trị
   —PART_OF (L4, phân cấp ngành)→ Bộ Công an
Phòng Cảnh sát PCCC ... —LOCATED_IN (L1, địa danh trong tên)→ Tỉnh Quảng Trị
```

Không có lớp nào một mình trả lời được câu hỏi. Phải ghép cạnh của nhiều lớp lại.

Mỗi câu hỏi trong `config/queries.yaml` có thể kèm `expect`, tức là đáp án mà kết quả bắt buộc phải chứa. Nhờ đó máy tự chấm được đúng hay sai.

### Gõ tham số không cần đúng từng chữ

Người dùng thường gõ "hai duong" hoặc "Tỉnh hai duong" thay vì "Tỉnh Hải Dương". Trước khi chạy câu Cypher, mỗi tham số được đổi về đúng tên node trong graph (`kg/querying.py`, hàm `canonical`), lần lượt theo ba cách:

1. Tìm node có `name` hoặc tên gọi khác trùng khớp hoàn toàn.
2. Nếu không thấy, so theo **khóa không dấu**: mỗi node khi ghi vào Neo4j có thêm thuộc tính `name_key` (tên đã bỏ dấu, viết thường, bỏ ký tự đặc biệt) và `alias_keys`. "Tỉnh hai duong", "TỈNH HẢI DƯƠNG" và "tinh hai duong" đều ra khóa `tinh hai duong`, nên đều khớp với Tỉnh Hải Dương.
3. Nếu vẫn không thấy, tìm gần đúng bằng full-text index (chỉ trong đúng loại node mà tham số yêu cầu). Kết quả đứng đầu chỉ được nhận khi nó là kết quả duy nhất, hoặc điểm của nó cao hơn hẳn kết quả thứ hai (ít nhất 1,3 lần). Nhờ vậy "hai duong" ra Tỉnh Hải Dương, "bao yagi" ra Bão Yagi 2024. Nếu hai ứng viên điểm sát nhau thì không đoán, giữ nguyên tham số.

Full-text index `entity_names` dùng bộ phân tích `standard-folding`, tức là không phân biệt dấu và hoa thường. Vì vậy ô tìm kiếm trên web gõ "hai duong" cũng ra các node có chữ "Hải Dương".

---

## 6. Kết quả, và hiểu chúng cho đúng

### Các con số chính (lần chạy 09/12/2026)

| Chỉ số | Giá trị |
|---|---|
| Node / cạnh trong Neo4j | 84.998 / 155.782 |
| Câu hỏi có kết quả | 24/31 |
| Câu hỏi đúng `expect` (chỉ tính 21 câu có `expect`) | 20/21 |
| Entity có ít nhất 1 quan hệ (không tính phân loại) | 67,6% |
| Precision cạnh ước lượng cho cả graph | 96,9% |
| Precision gộp thực thể (mẫu 60 cặp) | 60/60 |
| Recall so với gold / holdout | 59,0% / 59,8% |
| Vi phạm ontology | 0 |
| Cạnh do LLM sinh ra | 0 |
| Thời gian chạy toàn bộ | ~4 phút |

### Hai con số về câu hỏi rất dễ đọc nhầm

"20/21 đúng" nghe như gần hoàn hảo, nhưng nó chỉ tính 21 câu có đáp án kỳ vọng. Nếu tính cả 31 câu, như khi thử trên web, thì có **7 câu không ra kết quả đúng**:

| Câu | Kết quả | Vì sao |
|---|---|---|
| Q08, Q13, Q29 | rỗng | Câu truy vấn đúng, chạy với entity khác thì có kết quả. Riêng entity được chọn làm ví dụ không có quan hệ cần hỏi |
| Q09, Q14, Q31 | rỗng | Graph chưa có đường đi này, cần nguồn ngoài |
| Q23 | sai | Thiếu nguyên nhân của sự cố Formosa |

Lấy Q13 làm ví dụ: "Sự kiện E do đơn vị nào tổ chức, đơn vị đó trực thuộc cơ quan nào?", với E là "Đại hội Thể thao Công an Nhân dân lần thứ VIII". Graph có 153 sự kiện đi được đường `ORGANIZED_BY → PART_OF`, nên câu truy vấn hoạt động. Nhưng sự kiện ví dụ này chỉ có đúng một cạnh `EDITION_OF`, vì tên của nó không nêu đơn vị tổ chức. Người thì biết đại hội này do Bộ Công an tổ chức, còn luật đọc tên thì không biết. Tham số ví dụ được cố ý giữ nguyên từ lúc thiết kế câu hỏi để không làm đẹp số liệu, nên trên web câu này luôn rỗng.

### Precision và recall là gì

Dùng ví dụ cho dễ hình dung. Giả sử với 10 entity, người gán nhãn liệt kê ra 20 quan hệ đúng (đây là "gold"). Pipeline sinh ra 15 cạnh cho 10 entity đó, trong đó 12 cạnh nằm trong gold.

- **Precision** = 12/15 = 80%. Trong những gì máy nói, bao nhiêu phần là đúng.
- **Recall** = 12/20 = 60%. Trong những gì đáng lẽ phải có, máy tìm ra được bao nhiêu.

Graph này có **precision cao (~97%) nhưng recall trung bình (~59%)**. Nói cách khác: cái gì đã có thì gần như đúng, nhưng còn thiếu nhiều.

### Vì sao có hai bộ gold

- **Gold** (295 nhãn): dùng trong quá trình phát triển. Luật được chỉnh dần để khớp bộ này, nên có nguy cơ "học thuộc bài".
- **Holdout** (97 nhãn): gán nhãn mù và **không bao giờ dùng để chỉnh luật**. Nó giống đề thi chưa từng thấy.

Recall trên hai bộ gần bằng nhau (59,0% và 59,8%). Điều đó cho thấy luật không bị khớp quá mức vào bộ gold.

### [N] và [K]

Mỗi nhãn gold được đánh dấu:

- **[N]**: suy được từ tên. Ví dụ "Sàn Giao dịch Việc làm Đắk Nông" thì `HELD_IN` Đắk Nông.
- **[K]**: cần kiến thức ngoài. Ví dụ "Đại hội Thể thao CAND" do Bộ Công an tổ chức.

Nếu chỉ tính nhãn [N] thì recall lên 72-75%. Phần còn thiếu chủ yếu là [K]. Đây là giới hạn của cách làm "chỉ đọc tên", không phải luật viết kém.

### Vì sao precision cả graph là 96,9% mà không phải trung bình các lớp

Các lớp có số cạnh rất khác nhau: L0 có 76 nghìn cạnh, L2 chỉ có 113. Nếu lấy trung bình cộng precision của 5 lớp thì L2 sẽ nặng ngang L0, không hợp lý. Vì vậy precision từng lớp được nhân với số cạnh của lớp đó (trung bình có trọng số).

Mỗi lớp chỉ chấm 100 cạnh, nên con số có sai số. Báo cáo kèm "khoảng tin cậy Wilson 95%". Ví dụ L1 đạt 93/100 thì precision thật có 95% khả năng nằm trong khoảng 86-97%. Mẫu càng nhỏ thì khoảng càng rộng.

### Độ phủ

67,6% entity có ít nhất một quan hệ. Mức này khác nhau rất nhiều theo loại:

| Loại | Có quan hệ |
|---|---|
| Facility | 84% |
| Organization | 82% |
| Event | 50% |
| Award | 15% |

Award thấp vì tên giải thưởng thường không nêu ai trao, trao cho ai, ở đâu. Event chỉ đạt một nửa vì nhiều tên sự kiện không chứa địa danh hay đơn vị tổ chức.

---

## 7. Những gì đã thử, đã cân nhắc, và còn thiếu

### Vì sao không dùng LLM

Đây là quyết định có cân nhắc:

- Dữ liệu chỉ có tên. LLM có thể "biết" Đại hội Thể thao CAND do Bộ Công an tổ chức, nhưng cũng có thể bịa ra những điều nghe rất hợp lý. Kiểm tra lại từng cạnh do LLM sinh ra tốn công không kém việc viết luật.
- Luật đã đạt precision 93-100%, chạy lại luôn ra cùng một kết quả, và không tốn tiền API.
- Phần LLM có thể giúp đã được khoanh vùng sẵn (26.832 entity trong `residual_l5.jsonl`). Nếu sau này bật thì cạnh của LLM vẫn phải qua validate và chấm mẫu như mọi lớp khác.

### Thử Wikidata

Wikidata là kho tri thức mở, có sẵn những quan hệ như "nằm ở đâu", "thuộc cơ quan nào". Ontology đã ghi sẵn mã thuộc tính Wikidata tương ứng cho từng quan hệ (P131, P361...). Mình đã chạy một thử nghiệm nhỏ (`tools/wikidata_pilot.py`):

- Lấy mẫu 320 entity, chỉ tìm được 62 entity trên Wikidata (19%). 58 trong số đó khớp đúng.
- Từ 62 entity này chỉ thêm được 21 cạnh mới (cả 21 đều đúng).
- Chạy chậm vì phải gọi API từng entity, có giới hạn tốc độ.

Kết luận: Wikidata cho kết quả chính xác nhưng phủ rất ít các entity Việt Nam, nhất là cơ quan cấp tỉnh, huyện. Vì vậy chưa tích hợp vào pipeline. Kết quả thử nghiệm ghi ở `docs/wikidata_pilot.md`.

### Những hạn chế còn biết

- **Quan hệ cần kiến thức ngoài** (nguyên nhân sự cố, đơn vị tổ chức không nêu trong tên) gần như không có. Ví dụ rõ nhất là Q23: graph tìm đúng 4 cuộc biểu tình phản đối sự cố Formosa, nhưng không biết doanh nghiệp nào gây ra sự cố.
- **Gộp thực thể còn sót.** Cùng sự cố Formosa có 4 node với tên mô tả rất khác nhau ("Sự cố môi trường biển Formosa Hà Tĩnh...", "Vụ Formosa xả thải biển Hà Tĩnh 2016"...). Khóa chuẩn hóa không nhận ra chúng là một. Một lỗi khác vừa phát hiện: "Bộ Công an" và "Bộ Công an Việt Nam" đang là hai node, vì hậu tố "Việt Nam" chưa được bỏ khi tạo khóa.
- **Luật trên tên vẫn có cạnh sai.** "Động Phong" và "Hải dương học" (mục 3) đã sửa, nhưng vẫn còn những trường hợp tên người trùng tên địa danh. Ví dụ "Học bổng ... (Trần Đại Nghĩa)" bị nối với Thị trấn Đại Nghĩa.
- **Số đo dựa trên mẫu nhỏ** (100 cạnh mỗi lớp, 60 cặp gộp, 295 + 97 nhãn gold), nên luôn đọc kèm khoảng tin cậy.
- **Chưa nối với domain khác.** Node địa danh và tổ chức đã dùng id ổn định, có thể làm điểm nối, nhưng việc nối giữa các nhóm chưa làm.

---

## 8. Muốn làm gì thì sửa ở đâu

| Muốn | Làm |
|---|---|
| Chạy lại toàn bộ | `docker compose up -d neo4j` rồi `python run_pipeline.py` |
| Thêm file dữ liệu mới | `python run_pipeline.py --input file_moi.jsonl` |
| Chỉ chạy vài bước | `python run_pipeline.py --stages extract_relations,validate` |
| Xem graph bằng mắt | Mở http://localhost:7474, đăng nhập `neo4j` / `testpassword` |
| Thêm luật trích quan hệ | Sửa `config/relation_rules.yaml` |
| Thêm loại node, loại quan hệ | Sửa `config/ontology.yaml`, rồi chạy lại để `docs/ontology.md` tự cập nhật |
| Thêm câu hỏi | Sửa `config/queries.yaml` (có thể kèm `expect` để máy tự chấm) |
| Chấm thêm mẫu | Điền cột `correct` trong `docs/review/*.csv`, rồi chạy `--stages evaluate` |
| Xem một lần chạy đã làm gì | Mở `runs/<thời điểm>/summary.json` |
| Chạy test | `python -m pytest tests` |

Ví dụ thử ngay trong Neo4j Browser:

```cypher
// tìm node theo tên gần đúng
CALL db.index.fulltext.queryNodes('entity_names', 'Quan họ') YIELD node, score
RETURN node.name, labels(node), score LIMIT 5;

// mọi thứ nối với Bão Yagi
MATCH (e:Event {name: 'Bão Yagi 2024'})-[r]-(x)
RETURN e, r, x;

// các sự kiện diễn ra ở Bắc Ninh, kể cả ở xã, huyện thuộc tỉnh
MATCH (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->(p:Location {name: 'Tỉnh Bắc Ninh'})
RETURN e.name LIMIT 10;
```

---

## 9. Bảng thuật ngữ

| Thuật ngữ | Nghĩa |
|---|---|
| Entity | Một bản ghi trong dữ liệu gốc, tức một thứ có tên |
| Node | Một điểm trong graph. Sau khi gộp, nhiều entity có thể thành một node |
| Cạnh / quan hệ / relationship | Mũi tên có tên nối hai node, ví dụ `HELD_IN` |
| Ontology | Bản quy định các loại node, loại quan hệ và luật nối |
| Taxonomy / path | Cây phân loại có sẵn trong dữ liệu, ví dụ "G › Giải thưởng › ..." |
| Pipeline / stage | Dây chuyền xử lý / một bước trong dây chuyền |
| Gộp thực thể (entity resolution, ER) | Nhận ra hai entity viết khác nhau nhưng là một thứ |
| Gazetteer | Danh mục địa danh hành chính dùng để tra cứu |
| Reification | Biến một entity mô tả quan hệ thành một cạnh |
| L0-L4 | Năm lớp trích quan hệ: phân loại, luật trên tên, bảng tra, dữ liệu tham chiếu, suy luận |
| L5 | Lớp dành cho LLM, hiện chưa dùng |
| Validate | Kiểm tra mọi node và cạnh theo ontology |
| MERGE | Lệnh Neo4j: có rồi thì cập nhật, chưa có thì tạo |
| Cypher | Ngôn ngữ truy vấn của Neo4j |
| Query Scope | Danh sách câu hỏi graph phải trả lời được |
| `expect` | Đáp án kỳ vọng của một câu hỏi, dùng để máy tự chấm |
| Gold / holdout | Bộ nhãn đúng gán tay; holdout là bộ "đề thi" không dùng để chỉnh luật |
| Precision / recall | Tỷ lệ đúng trong số máy đưa ra / tỷ lệ tìm được trong số đáng lẽ phải có |
| [N] / [K] | Nhãn suy được từ tên / nhãn cần kiến thức ngoài |
| Khoảng tin cậy Wilson | Khoảng mà giá trị thật có khả năng cao nằm trong, tính từ mẫu nhỏ |
| `run_id` | Dấu thời gian của một lần chạy, dùng để dọn bản cũ trong DB |
