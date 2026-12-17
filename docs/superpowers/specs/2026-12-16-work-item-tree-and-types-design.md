# Cây công việc và loại công việc dùng chung trong Plane Community

**Bản 1.1 · 16/12/2026 · Đã rà soát trước khi thực hiện**

Phạm vi của tài liệu là trải nghiệm người dùng, thiết kế hệ thống, dữ liệu và xử lý kỹ thuật (TLD). Phạm vi thực hiện gồm lập kế hoạch, phát triển, kiểm thử và phát hành thử nghiệm từ nhánh riêng. Giữ PR mở để duyệt trước khi hợp nhất.

**Đọc nhanh** · [Nghiệp vụ](#nghiep-vu) · [Hệ thống](#he-thong) · [Cơ sở dữ liệu](#du-lieu) · [Thiết kế kỹ thuật](#tld) · [Nghiệm thu](#nghiem-thu)

## 1. Nội dung cần duyệt

Mục tiêu là giúp người quản lý nhìn từ kết quả cần đạt xuống từng việc được giao, đồng thời giúp nhân viên nhận ra loại việc ngay trong bảng quen thuộc. Mỗi phòng ban có thể tổ chức công việc theo cách riêng và dùng chung một danh mục của công ty. Trong tài liệu, một **workspace** là một không gian làm việc của công ty. Một **dự án** có thể đại diện cho một phòng ban.

| Đã chốt trong bản mô phỏng                      | Ý nghĩa khi sử dụng                                                                                                     |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Bảng giữ bố cục A                               | Mũi tên nằm sát biểu tượng màu trước tên. Mã và các cột dữ liệu giữ thẳng hàng.                                         |
| Cây cha–con nhiều cấp                           | Mở từng nhánh, tăng hoặc giảm một cấp trên toàn bảng, mở hoặc thu toàn bộ. Mỗi việc xuất hiện một lần.                  |
| Phân cấp tự do                                  | Một việc có tối đa một cha. Mọi loại đều có thể chứa mọi loại, kể cả chính loại đó.                                     |
| Workspace Settings → Tính năng → Loại công việc | Quản trị viên quản lý một danh mục chung. Người dùng chọn loại khi tạo việc hoặc bấm biểu tượng trên bảng để đổi.       |
| Ba loại ban đầu                                 | Mục tiêu, Kế hoạch, Công việc. Chọn sẵn Công việc khi tạo mới. Có thể sửa tên, mô tả, biểu tượng, màu và loại mặc định. |

**Quyết định thiết kế** — Áp dụng cho Bảng của dự án và chế độ xem đã lưu trong cùng dự án. Giữ bảng phẳng để người dùng chuyển lại. Khi lọc, chỉ hiện việc khớp và được phép xem. Việc cũ chưa phân loại giữ nguyên, có biểu tượng trung tính. Chưa hỗ trợ xóa loại hoặc tự động gán lại hàng loạt.

<a name="nghiep-vu"></a>

## 2. Trải nghiệm và quy tắc nghiệp vụ

### 2.1. Cây trong Bảng

Mở **Dự án → Mục công việc → Bảng → Dạng cây**. Dưới đây là dữ liệu minh họa. Biểu tượng trong sản phẩm dùng nét vẽ như bản mô phỏng. Các mã, cấp và tên trong ví dụ không tạo dữ liệu thật.

```text
Dạng cây   [+] [−]   Cấp 4 / 5   Mở tất cả   Thu tất cả     Đang hiện 8 / 9 công việc

Mã       Tên công việc                                       Trạng thái
HCNS-14  ⌄◎ Trả lương đúng hạn cho toàn bộ nhân viên          Đang thực hiện
HCNS-2   └─⌄▤ Hoàn thành bảng lương tháng 12                  Đang thực hiện
HCNS-3     ├─ ☑ Chốt bảng chấm công                           Hoàn thành
HCNS-4     ├─⌄☑ Đối chiếu phụ cấp và ngày nghỉ                Đang thực hiện
HCNS-11    │ ├─›☑ Kiểm tra phụ cấp theo ca                    Đang thực hiện
HCNS-13    │ └─ ☑ Rà soát ngày nghỉ phép                      Hoàn thành
HCNS-5     └─ ☑ Gửi bảng lương cho kế toán                    Chưa thực hiện
HCNS-1     ☑ Chốt lịch phỏng vấn                              Chưa thực hiện
```

Mở HCNS-11 để thấy việc thứ chín ở cấp 5. Con số 5 là độ sâu của dữ liệu ví dụ. Không đặt trần nghiệp vụ theo số cấp hay theo loại.

| Thao tác               | Kết quả kiểm chứng được                                                                                                                                                             |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bật cây lần đầu        | Mở đến cấp 4 như bản mẫu, hoặc cấp sâu nhất nếu cây ngắn hơn. Lần đầu vào Bảng vẫn giữ cách hiển thị hiện tại cho đến khi người dùng chọn cây.                                      |
| Bấm mũi tên            | Chỉ đóng hoặc mở nhánh đó. Khi mở lại, khôi phục các nhánh con đã mở. Việc không có con ẩn nút mở nhánh. Tên và biểu tượng vẫn thẳng hàng với các việc cùng cấp.                    |
| Bấm + hoặc −           | Lấy cấp sâu nhất đang thấy là D. Đưa **mọi nhánh** về cùng ngưỡng D+1 hoặc D−1, giới hạn từ 1 đến độ sâu tối đa H. Nếu D=H nhưng còn nhánh đóng, + mở nốt các nhánh.                |
| Mở tất cả / Thu tất cả | Hiển thị toàn bộ kết quả / chỉ các gốc. Vô hiệu hóa nút khi thao tác không còn tác dụng.                                                                                            |
| Đọc bộ đếm             | “Cấp D / H” tính từ gốc là 1. “Đang hiện V / N” đếm số việc sau khi đóng nhánh trên tổng số việc thỏa điều kiện. Khi N=0, hiện trạng thái trống, ẩn bộ đếm cấp và khóa các nút cấp. |
| Bấm biểu tượng / tên   | Biểu tượng mở bộ chọn loại với tên và hình. Tên mở chi tiết như cũ. Mũi tên, biểu tượng và tên có vùng bấm riêng.                                                                   |
| Thêm công việc         | Cho phép chọn loại và cha độc lập, hoặc bỏ trống cha. Sau khi lưu, mở đường dẫn đến việc mới nếu nằm trong kết quả. Nếu việc mới không khớp bộ lọc, báo đã tạo và cho mở chi tiết.  |
| Đổi cha hoặc bỏ cha    | Dùng bộ chọn cha hiện có. Cả nhánh di chuyển cùng việc, giữ nguyên loại và dữ liệu. Khi bỏ cha, việc trở thành gốc.                                                                 |
| Chuyển sang bảng phẳng | Khôi phục bộ lọc, sắp xếp, thiết lập hiển thị việc con của bảng phẳng. Thao tác hiển thị không sửa dữ liệu người khác.                                                              |

**Hiển thị.** Chỉ thụt phần tên, khoảng 22 px mỗi cấp, có đường nối. Giữ mũi tên cách biểu tượng khoảng 2–4 px về mặt thị giác, không để hai vùng bấm chồng nhau. Biểu tượng 16 px, cách tên khoảng 7 px. Với nhánh sâu, cho cuộn ngang để xem đủ tên và nút. Giữ mã, trạng thái, ưu tiên, người phụ trách, nhãn, mô-đun, ngày tháng và các cột người dùng đang bật. Chú giải dưới bảng lấy từ danh mục. Có tên loại khi rê chuột hoặc nhận tiêu điểm. Không dựa riêng vào màu.

**Bàn phím.** Tab đến các điều khiển, Enter hoặc Space kích hoạt, Escape đóng bộ chọn và trả tiêu điểm. Mũi tên có tên chứa mã việc và trạng thái mở. Trình đọc màn hình nhận biết cấp của dòng. Sau khi thu nhánh chứa tiêu điểm, chuyển tiêu điểm về việc cha. Giữ thao tác sửa ô, mở chi tiết và chọn nhiều dòng của Plane.

**Lọc, quyền và sắp xếp.** Xét toàn bộ kết quả được phép xem trong một dự án trước khi tính cấp. Thứ tự gốc và các con cùng cha theo cách sắp xếp đã chọn, dùng ID làm khóa phụ ổn định. Duyệt cha trước con. Nếu cha không có trong kết quả, coi con là gốc tạm, không nối qua cấp thiếu và không sửa quan hệ lưu trữ. Ví dụ lọc “Hoàn thành” có thể đưa HCNS-3 lên cấp 1. Bỏ lọc sẽ đưa nó về dưới HCNS-2. Không tiết lộ cha hoặc con bị ẩn qua tên, ID, biểu tượng mở rộng hay số đếm. Chọn tất cả chỉ chọn các dòng đang hiện mà người dùng được phép chọn. Bỏ chọn các dòng vừa ẩn trước khi chạy thao tác hàng loạt.

**Phân biệt bộ lọc và quyền truy cập.** Quy tắc giấu cha ngoài bộ lọc chỉ áp dụng cho sơ đồ, hàng, số đếm và dữ liệu trả về của hai API đọc cây. Khi mở chi tiết, chọn cha hoặc nhận kết quả lưu, người dùng có thể thấy cha nằm ngoài bộ lọc nếu họ có quyền xem. Nếu không có quyền, các đường này cũng phải ẩn thông tin cha. Việc chỉnh sửa trường khác không được vô tình xóa cha vì giao diện nhận giá trị tạm thời trống.

**Trạng thái xem.** Ghi nhớ bật/tắt cây và ngưỡng cấp được chọn bằng nút toàn bảng theo người dùng, workspace, dự án và chế độ xem trên trình duyệt này. Lưu “mở hết” riêng để áp dụng cho dữ liệu mới. Việc mở riêng từng nhánh chỉ giữ trong phiên xem. Khi đổi bộ lọc, dựng lại từ ngưỡng đã lưu. Trong cây, tạm bỏ tùy chọn ẩn việc con và nhóm theo thuộc tính để tránh mất hoặc lặp dòng. Không ghi đè thiết lập của chế độ xem đã lưu.

### 2.2. Danh mục trong Workspace Settings

```text
Workspace Settings › Loại công việc                            [+ Thêm loại]
Tính năng
  Loại công việc     ◎  Mục tiêu                                 [Sửa]
                     ▤  Kế hoạch                                 [Sửa]
                     ☑  Công việc    Mặc định                    [Sửa]

                     Ví dụ trong phòng ban                  [Xem trên bảng →]
```

| Loại ban đầu | Biểu tượng và màu         | Mô tả gợi ý                                            |
| ------------ | ------------------------- | ------------------------------------------------------ |
| Mục tiêu     | Bia mục tiêu, tím         | Kết quả cần đạt, có thể đo lường hoặc kiểm chứng.      |
| Kế hoạch     | Bảng kế hoạch, xanh dương | Nhóm các việc cần thực hiện để đạt một kết quả.        |
| Công việc    | Ô đánh dấu, xanh lá       | Việc cụ thể có thể giao cho một người và đặt thời hạn. |

- Quản trị viên thấy tên, biểu tượng, mô tả, dấu **Mặc định**, nút **Sửa** và **Thêm loại**. Màn hình có ví dụ minh họa bằng dữ liệu mẫu. Liên kết xem bảng dẫn về dự án đang dùng nếu còn quyền, hoặc cho chọn dự án được phép xem. Không gắn cứng phòng HCNS.
- Biểu mẫu có tên bắt buộc (1–40 ký tự sau chuẩn hóa), mô tả tùy chọn (tối đa 100 ký tự), chọn một biểu tượng và một màu, xem trước, ô đặt mặc định, Hủy và Lưu. Không cho bỏ mặc định duy nhất. Đặt loại khác làm mặc định chuyển dấu trong cùng một lần lưu.
- Biểu tượng ban đầu gồm bia mục tiêu, bảng kế hoạch, ô đánh dấu, cờ, bóng đèn, cảnh báo, thẻ, phê duyệt và lịch. Tám màu gồm tím, xanh dương, xanh lá, cam, đỏ, xanh ngọc, xám và hồng. Có thể dùng chung biểu tượng hoặc màu. Tên phân biệt các loại.
- Tên không trùng trong cùng workspace sau khi chuẩn hóa Unicode NFC, bỏ khoảng trắng hai đầu và so sánh không phân biệt hoa thường. Giữ dấu tiếng Việt. Khi trùng hoặc bỏ trống, báo cạnh trường và giữ dữ liệu đang nhập. Hủy không ghi gì.
- Đổi tên, màu hay hình cập nhật mọi chỗ dùng loại đó trên hai màn hình, không đổi ID hoặc cấp của việc. Đổi mặc định chỉ áp dụng khi tạo việc mới. Nếu người dùng đã chủ động chọn loại trên biểu mẫu, giữ lựa chọn đó. Đổi sang dự án thuộc workspace khác thì tải lại danh mục và đặt lại lựa chọn.
- Tên loại là dữ liệu chung do quản trị viên đặt. Ba tên tiếng Việt được khởi tạo một lần, không tự dịch lại hoặc đặt lại sau nâng cấp. Chuỗi giao diện tuân theo ngôn ngữ Plane.

### 2.3. Phân quyền và phạm vi loại trừ

| Hành động                          | Ai được phép                                                                                                                          |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Xem và sửa danh mục trong Settings | Quản trị viên workspace đang hoạt động, gồm chủ sở hữu có quyền quản trị. Quản trị viên chỉ ở cấp dự án không có quyền sửa danh mục.  |
| Xem tên, hình và màu để đọc bảng   | Thành viên workspace đang hoạt động, kể cả khách được đọc việc trong phạm vi dự án. Chỉ trả thông tin cần hiển thị cho người chỉ đọc. |
| Tạo, đổi loại, đổi cha             | Áp dụng đúng quyền tạo hoặc sửa việc hiện có trong dự án. Phải có quyền xem cha đích. Người chỉ đọc vẫn mở và thu nhánh được.         |

**Giới hạn theo màn hình.** Đề xuất chỉ thêm biểu tượng và bộ chọn loại trên dòng ở Dạng cây. Bảng phẳng của dự án và chế độ xem đã lưu giữ giao diện dòng hiện có. Biểu mẫu tạo việc thông thường cho chọn loại dù mở từ cây hay bảng phẳng. Cách áp dụng mặc định ở máy chủ thống nhất cho mọi đường tạo việc thông thường.

Chưa đưa vào bản này các quy tắc ép loại theo cấp, kéo thả đổi cha, xóa hoặc vô hiệu hóa loại, danh mục riêng từng dự án, lọc theo loại mới, trường tùy chỉnh, tự tính tiến độ hoặc tự đổi trạng thái cha. Không đổi bố cục List, Kanban, lịch, Gantt, bảng toàn workspace, bảng theo chu kỳ hay mô-đun. Không tạo cây xuyên dự án hay tự chuyển dữ liệu mẫu vào hệ thống.

<a name="he-thong"></a>

## 3. Phương án và thiết kế hệ thống

### 3.1. Các lựa chọn

| Quyết định               | Phương án đã cân nhắc                                                                           | Lựa chọn và lý do                                                                                                                               |
| ------------------------ | ----------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Quan hệ giữa loại và cấp | Tự do, cố định từng cấp, hoặc cấu hình ma trận cha–con                                          | Đã chọn tự do. Tránh buộc phòng ban tạo thêm tầng trung gian.                                                                                   |
| Phạm vi danh mục         | Chung, riêng từng dự án, hoặc kết hợp                                                           | Đã chọn chung toàn workspace để thống nhất cách gọi và giảm thao tác quản lý.                                                                   |
| Vị trí loại              | Biểu tượng cạnh tên hoặc cột riêng có chữ                                                       | Đã chọn biểu tượng cạnh tên để dành chỗ cho các cột nghiệp vụ. Bù lại, cần chú giải và tên khi nhận tiêu điểm.                                  |
| Dựng cây                 | Tải con từng cha, ghép các trang sẵn có, hoặc lấy sơ đồ quan hệ đầy đủ rồi tải chi tiết theo lô | Đề xuất cách cuối. Hai cách đầu dễ gây nhiều yêu cầu mạng hoặc sai cấp khi cha và con ở hai trang. Đổi lại, sơ đồ tốn bộ nhớ tỷ lệ với số việc. |
| Dữ liệu                  | Tạo bảng mới, dùng nhãn, hoặc dùng quan hệ và loại sẵn có                                       | Đề xuất dùng lại cấu trúc Plane. Nhãn vẫn độc lập, một việc có thể có nhiều nhãn và một loại.                                                   |

### 3.2. Kiến trúc đề xuất

**Mốc mã nguồn đề xuất để phát triển** là nhánh `preview` của bản fork tại `64bcbdf`. Đây là mốc để xác định API, migration và kiểm thử hồi quy. Bản Community `v1.5.2` tại `15b99aa` là mốc xuất phát để kiểm tra tương thích dữ liệu. Hai mốc khác nhau ở lớp xử lý yêu cầu ghi việc. Không đưa các thay đổi khác trên `preview` lên máy đang chạy chỉ vì đã duyệt đặc tả. Trước khi đề nghị phát hành phải so sánh với phiên bản đang chạy và nêu rõ phiên bản đích, các thay đổi kèm theo và phương án quay lui.

```mermaid
flowchart LR
    S["Workspace Settings"] --> C["Kho loại theo workspace"]
    B["Bảng và biểu mẫu"] --> C
    B --> V["Trạng thái cây theo chế độ xem"]
    C --> A["API danh mục"]
    V --> R["API sơ đồ và các dòng"]
    B --> W["API tạo và sửa công việc"]
    A --> P["Django kiểm tra quyền và quy tắc dữ liệu"]
    R --> P
    W --> P
    P --> D[("PostgreSQL")]
```

- **Web.** Tích hợp trong Spreadsheet của dự án và Project View. Dùng kho trạng thái MobX hiện có cho nội dung việc, thêm dữ liệu hiển thị cây tách biệt theo chế độ xem. Kho danh mục theo workspace dùng chung cho Settings, form và bảng. Chỉ dựng các dòng cần nhìn thấy cùng một khoảng đệm. Giữ cột cố định, phím điều hướng, chỉnh ô và chọn hàng loạt.
- **Django REST.** Tách thao tác đọc sơ đồ khỏi nội dung dòng. Hai đường đọc dùng chung cách áp quyền, bộ lọc và sắp xếp của dự án. Một dịch vụ xử lý loại, một dịch vụ kiểm tra đổi cha. Dùng cùng quy tắc cho biểu mẫu, sửa nhanh, gán nhiều việc con và các API tương ứng. Không thêm dịch vụ chạy độc lập.
- **PostgreSQL.** Giữ một nguồn dữ liệu cho quan hệ cha–con và loại. Dùng giao dịch cho đổi mặc định và đổi cha. Không lưu cấp, đường dẫn hay bản sao loại trên từng dự án.
- **Đồng bộ.** Sau khi lưu, cập nhật kho theo ID từ phản hồi máy chủ. Làm mới khi quay lại tab hoặc chuyển workspace. Không yêu cầu đồng bộ tức thời giữa các trình duyệt. Xóa dữ liệu bộ nhớ khi đăng xuất hoặc mất quyền. Không lưu tên hay nội dung việc vào cấu hình hiển thị của trình duyệt.

### 3.3. Điểm tích hợp đã đối chiếu trong mã nguồn

| Vị trí                                                                                                                                                                                                | Ý nghĩa                                                                                                                                                                                                          |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Bảng](../../../apps/web/components/issues/issue-layouts/spreadsheet/spreadsheet-table.tsx), [dòng](../../../apps/web/components/issues/issue-layouts/spreadsheet/issue-row.tsx)                      | Hiện mỗi ID đầu vào bắt đầu ở cấp 0, dòng tự tải con. Đến `nestingLevel >= 3` thao tác mở chuyển sang xem chi tiết. Trong cây mới chỉ dùng một danh sách đã trải phẳng, tắt kết xuất con đệ quy cũ ở chế độ này. |
| [Cấu hình Settings](../../../packages/constants/src/settings/workspace.ts), [biểu mẫu](../../../apps/web/components/issues/issue-modal/form.tsx)                                                      | Nhóm Features đang trống. Biểu mẫu đã có `type_id` và điểm xử lý đổi dự án.                                                                                                                                      |
| [API ứng dụng](../../../apps/api/plane/app/serializers/issue.py), [danh sách](../../../apps/api/plane/app/views/issue/base.py), [gán nhiều con](../../../apps/api/plane/app/views/issue/sub_issue.py) | Bổ sung kiểm tra loại và trả `type_id` nhất quán cho các đường đọc, tạo, sửa, đồng bộ và tải con. Gán nhiều con cần cùng kiểm tra chu trình với đổi cha đơn lẻ.                                                  |
| [API tích hợp](../../../apps/api/plane/api/serializers/issue.py)                                                                                                                                      | Đường tạo đã nhận `type_id` và tra mặc định qua liên kết dự án. Phải thống nhất cách xác định loại theo workspace.                                                                                               |
| [Mô hình loại](../../../apps/api/plane/db/models/issue_type.py), [công việc](../../../apps/api/plane/db/models/issue.py)                                                                              | Có sẵn các bảng và khóa ngoại ở phần 4.                                                                                                                                                                          |

<a name="du-lieu"></a>

## 4. Thiết kế cơ sở dữ liệu

### 4.1. Mô hình quan hệ

```mermaid
erDiagram
    WORKSPACES ||--o{ PROJECTS : contains
    WORKSPACES ||--o{ ISSUE_TYPES : defines
    PROJECTS ||--o{ ISSUES : contains
    ISSUE_TYPES o|--o{ ISSUES : classifies
    ISSUES o|--o{ ISSUES : parent
    PROJECTS ||--o{ PROJECT_ISSUE_TYPES : legacy
    ISSUE_TYPES ||--o{ PROJECT_ISSUE_TYPES : legacy
```

| Bảng và cột hiện có                                            | Kiểu và ràng buộc cần giữ                                   | Cách dùng                                                                                                                                                                      |
| -------------------------------------------------------------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `issue_types.id`, `workspace_id`                               | UUID, khóa chính và khóa ngoại                              | Một loại thuộc một workspace. Không nhận workspace do thân yêu cầu tự chỉ định.                                                                                                |
| `issue_types.name`, `description`                              | varchar(255), text                                          | Giới hạn 40 và 100 ký tự cho giá trị mới hoặc được chỉnh. Không cắt chuỗi cũ dài hơn giới hạn.                                                                                 |
| `issue_types.logo_props`                                       | JSONB                                                       | Với loại mới, lưu khóa `icon` và `color` theo danh sách cho phép. Ví dụ `{"icon":"target","color":"purple"}`. Không nhận SVG, HTML hay URL tùy ý. Giữ khóa cũ không liên quan. |
| `issue_types.is_default`, `is_active`, `is_epic`, `deleted_at` | boolean và thời điểm xóa mềm                                | Danh mục thường gồm loại đang hoạt động, chưa xóa, không phải Epic. Mỗi workspace đã khởi tạo có đúng một loại thường mặc định.                                                |
| `issue_types.level`, `project_issue_types`                     | Trường và bảng hiện có                                      | Giữ nguyên để tương thích. Không dùng để suy ra cấp, giới hạn loại hay chọn mặc định. Không tạo thêm liên kết cho từng dự án.                                                  |
| `issues.parent_id`                                             | UUID, cho phép NULL, khóa ngoại tới chính `issues`          | NULL là gốc thật. Giữ hành vi xóa hiện hành của Plane. Không thay đổi cha khi thu nhánh hay lọc.                                                                               |
| `issues.type_id`                                               | UUID, cho phép NULL, khóa ngoại đến `issue_types`, SET NULL | Việc mới thông thường có loại sau khi lưu. NULL vẫn hợp lệ cho dữ liệu cũ. Không gắn mặc định động cho việc cũ.                                                                |
| `issues.project_id`, `workspace_id`                            | UUID, khóa ngoại                                            | Cha và con cùng dự án và workspace. Loại thường phải cùng workspace với việc.                                                                                                  |

**Thay đổi đề xuất.** Không thêm bảng hoặc cột. Tạo bằng migration Django hai chỉ mục duy nhất có điều kiện trên `issue_types` và một ràng buộc kiểm tra tự làm cha. Đây là mô tả logic, chưa phải lệnh chạy trên máy chủ.

| Tên dự kiến                 | Điều kiện                                                                                                                                                                                               |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `uq_ws_active_type_name`    | Duy nhất theo `(workspace_id, lower(normalize(btrim(name), NFC)))` cho loại thường đang hoạt động, chưa xóa. Chuẩn hóa NFC khi ghi. Dùng cùng phép so sánh của PostgreSQL trong kiểm tra trước khi lưu. |
| `uq_ws_active_default_type` | Duy nhất theo `workspace_id` cho tập trên khi `is_default=true`. Chỉ mục bảo đảm tối đa một. Dịch vụ khởi tạo và giao dịch đổi mặc định bảo đảm ít nhất một.                                            |
| `ck_issue_not_own_parent`   | `parent_id IS NULL OR parent_id <> id`. Chu trình dài hơn và điều kiện cùng workspace, dự án được kiểm tra trong giao dịch ứng dụng.                                                                    |

Tận dụng chỉ mục hiện có của các khóa ngoại. Chỉ đề xuất chỉ mục bổ sung sau khi đo truy vấn bằng dữ liệu thử. Không thay đổi cách lưu nhãn, lịch sử, quyền hoặc xóa liên đới.

### 4.2. Khởi tạo, tương thích và khôi phục

1. **Kiểm tra trước chuyển đổi.** Thống kê theo workspace các tên trùng sau chuẩn hóa, mặc định trùng, tên không hợp lệ, liên kết sai phạm vi, chu trình và các liên kết loại cũ theo dự án. Nếu dữ liệu vi phạm ràng buộc hoặc việc chuyển sang danh mục chung sẽ làm lộ loại đang giới hạn theo dự án, dừng trước khi ghi và báo người quản trị. Không tự gộp, đổi tên, xóa hoặc đưa dữ liệu riêng thành dữ liệu chung.

   **Cách xác định phạm vi cũ.** Tự khởi tạo khi chưa có loại thường hoạt động. Với mỗi loại thường có sẵn trước lần chuyển đổi đầu tiên, chỉ giữ trong danh mục chung sau khi quản trị viên xác nhận rõ ID loại được chia sẻ cho các vai trò được đọc, bao gồm khách được phép xem việc và dự án tạo sau này. Cả trường hợp không có liên kết dự án lẫn đã liên kết mọi dự án hiện tại đều chưa đủ để suy ra sự đồng ý. Đối chiếu danh sách xác nhận với ID, workspace và phiên bản bản ghi trước khi chuyển đổi. Nếu còn loại chưa xác nhận, dừng chuyển đổi trước khi ghi. Dùng biên bản đối chiếu khi chuyển đổi, không thêm màn hình phê duyệt thường trực. Lần chạy lại của migration đã hoàn tất dựa trên lịch sử migration của Django.

2. **Khởi tạo có thể chạy lại.** Workspace mới và workspace chưa có loại thường nhận ba mẫu trong một giao dịch. Nếu đã có danh mục loại thường đang hoạt động, giữ nguyên và giữ mặc định hợp lệ. Nếu thiếu mặc định, chọn loại đang có tên Công việc sau chuẩn hóa, hoặc tạo riêng loại này. Nếu chỉ còn loại đã ngừng dùng hoặc đã xóa, không kích hoạt lại các ID cũ. Không tạo trùng khi chạy lại. Sau khởi tạo, mọi dự án mới tự dùng danh mục của workspace.
3. **Việc cũ.** Giữ nguyên `parent_id`, `type_id` và lịch sử. Với NULL, hiện hình trung tính và “Chưa phân loại” cho đến khi người có quyền chọn loại. Với loại cũ không còn khả dụng, hiện ký hiệu trung tính, không lộ thông tin ngoài quyền. Giữ nguyên liên kết khi sửa trường khác. Epic và luồng riêng của Epic nằm ngoài bộ chọn loại thường.
4. **Đưa vào sử dụng và khôi phục.** Trước phát hành phải thử chuyển đổi và khôi phục trên bản sao tách biệt. Đối chiếu số việc, quan hệ cha–con, loại cũ và quyền trước/sau. Triển khai phần dữ liệu và API tương thích trước khi bật giao diện. Khi cần quay lui, tắt giao diện mới, giữ API tương thích và dữ liệu đã ghi. Chỉ gỡ ràng buộc khi đã kiểm tra phiên bản cũ có thể ghi an toàn. Không xóa loại đã được sử dụng. Không khôi phục đè dữ liệu phát sinh sau bản sao lưu.

<a name="tld"></a>

## 5. Thiết kế kỹ thuật chi tiết (TLD)

### 5.1. Hợp đồng API đề xuất

Đường dẫn dưới đây tính từ `/api/workspaces/{slug}/`. ID thật dùng UUID. Mọi thao tác phải xác thực người dùng, xác minh workspace, dự án và quyền ở máy chủ. Mã lỗi dưới đây áp dụng cho API mới. API hiện có giữ quy ước trả lỗi tương thích.

| Phương thức và đường dẫn                                                         | Yêu cầu và kết quả                                                                                                                                                                                                          |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET `work-item-types/`                                                           | Trả `items[]` của workspace gồm `id, name, logo_props, is_default`. Quản trị viên nhận thêm `description, updated_at`. Thứ tự ổn định theo thời điểm tạo và ID. Khởi tạo ba mẫu theo thứ tự đã chốt.                        |
| POST `work-item-types/`                                                          | Quản trị viên gửi `name, description, logo_props, is_default`. Trả 201 và loại được tạo. Khi đặt mặc định, tải lại cả danh mục sau khi giao dịch thành công.                                                                |
| PATCH `work-item-types/{id}/`                                                    | Chỉ sửa các trường nêu trên. Gửi kèm `updated_at` đã đọc để đối chiếu phiên bản. Trả 200 và bản mới. Xung đột yêu cầu tải lại, không ghi đè âm thầm.                                                                        |
| GET `projects/{project_id}/issues/tree/`                                         | Nhận cùng tham số lọc, tìm kiếm và sắp xếp của bảng trong dự án. Trả `nodes[]` theo thứ tự gốc của truy vấn, mỗi phần tử chỉ có `id, visible_parent_id`. Cha ngoài tập kết quả trả NULL. Không trả chi tiết của việc bị ẩn. |
| POST `projects/{project_id}/issues/tree/rows/`                                   | Yêu cầu chỉ đọc, gồm `ids[]` tối đa 100 và cùng tiêu chí lọc. Trả `items[]` theo cấu trúc dòng bảng, có `type_id`. Kiểm tra lại quyền và bộ lọc, chỉ trả dòng còn hợp lệ, không trả ID cha hoặc số con ngoài tập thấy được. |
| POST `projects/{project_id}/issues/`, PATCH `projects/{project_id}/issues/{id}/` | Mở rộng đường có sẵn với `type_id`, giữ `parent_id`. Trả ID loại sau lưu. Việc đổi loại không gửi lại cha nếu không sửa cha.                                                                                                |
| POST `projects/{project_id}/issues/{id}/sub-issues/`                             | Dùng cơ chế gán nhiều con sẵn có. Xác thực toàn bộ danh sách trong một giao dịch. Nếu một quan hệ sai, không cập nhật một phần.                                                                                             |

Ví dụ dữ liệu rút gọn, dùng mã dễ đọc thay UUID.

```json
{
  "nodes": [
    { "id": "HCNS-3", "visible_parent_id": "HCNS-2" },
    { "id": "HCNS-14", "visible_parent_id": null },
    { "id": "HCNS-2", "visible_parent_id": "HCNS-14" }
  ]
}
```

Kết quả khi mở hết là HCNS-14 → HCNS-2 → HCNS-3, dù con đến trước cha. Khi bộ lọc chỉ giữ HCNS-3, máy chủ trả một nút duy nhất có `visible_parent_id=null`.

**Lỗi.** 400 cho giá trị sai, tự làm cha, vòng lặp hoặc loại không hợp lệ. 403 khi người đã đăng nhập thiếu quyền thao tác. 404 cho đối tượng không tồn tại hoặc không thuộc phạm vi được phép biết. 409 cho tên trùng hoặc phiên bản cũ. Trả mã lỗi ổn định và tên trường để giao diện dịch. Không kèm dữ liệu workspace khác. Nếu lưu lỗi, giữ nội dung đang nhập, trả lại giá trị cũ trên bảng và cho thử lại. Nếu tải danh mục lỗi, giữ khả năng xem cây và hiện nút thử lại, không tự tạo danh mục thứ hai.

### 5.2. Luồng đọc và hiển thị

1. Dựng tập kết quả từ truy vấn dự án đã áp quyền, loại bản nháp, mục lưu trữ và đã xóa theo quy tắc Plane. Giữ bộ lọc của chế độ xem lẫn bộ lọc hiện tại. Loại ID lặp do phép nối. Sơ đồ lấy toàn bộ cặp ID trong một lần đọc nhất quán, độc lập với phân trang bảng phẳng.
2. Lập bảng tra theo ID, danh sách gốc và danh sách con theo thứ tự đã nhận. Tính cấp và độ sâu lớn nhất bằng ngăn xếp, không dùng giới hạn đệ quy của trình duyệt. Dùng tập đã thăm để phát hiện dữ liệu vòng. Nếu gặp vòng cũ, ngắt tạm một cạnh theo ID nhỏ nhất trong vòng để hiển thị mỗi việc đúng một lần, cảnh báo quản trị viên và không tự sửa dữ liệu.
3. Tạo danh sách dòng theo thứ tự duyệt sâu, bỏ qua nhánh đóng. Lưu `visible_parent_id` riêng cho giao diện, không ghi giá trị tạm đó vào `parent_id` thật. Dùng số con trong sơ đồ để quyết định có mũi tên. Truyền danh sách ID đang hiện cho chọn nhiều dòng và điều hướng phím.
4. Lấy chi tiết theo lô cho vùng nhìn thấy và vùng đệm. Mở một nhánh đã có dữ liệu không gọi API riêng cho từng cha. Đóng nhánh không tải lại sơ đồ. Việc dựng cây tốn thời gian và bộ nhớ tuyến tính theo số nút, không tính chi phí sắp xếp của cơ sở dữ liệu.
5. Khi tạo, xóa, chuyển cha, thay đổi trường đang dùng để lọc hoặc sắp xếp, làm mới sơ đồ và giữ các lựa chọn mở nhánh còn hợp lệ. Khi lọc nhanh, hủy hoặc bỏ qua kết quả của truy vấn cũ. Nếu một dòng biến mất giữa hai lần đọc, bỏ dòng và đồng bộ sơ đồ một lần. Nếu vẫn lệch, báo dữ liệu thay đổi và cho tải lại. Khi bị thu hồi quyền, xóa kết quả liên quan ngay khi máy chủ trả lỗi. Không suy ra rằng dữ liệu chưa tải là cây trống.

### 5.3. Luồng ghi và tính nhất quán

**Đổi mặc định.** Mở giao dịch, khóa dòng workspace trước khi đọc lại danh mục và kiểm tra phiên bản loại. Bỏ cờ cũ rồi đặt cờ mới, cập nhật dấu thời gian của cả hai. Kiểm tra đúng một mặc định trước khi hoàn tất. Nếu thao tác lỗi, hoàn tác toàn bộ. Hai yêu cầu đồng thời được xử lý tuần tự. Ràng buộc duy nhất chặn bản ghi trùng ngay cả khi hai yêu cầu cùng tên đến gần nhau.

**Gán loại.** Lúc tạo việc thông thường qua web, tạo nhanh, chuyển bản nháp thành việc thật hoặc API tích hợp, nếu thiếu loại hoặc gửi NULL thì dùng mặc định của workspace tại thời điểm ghi. Khi sửa, bỏ qua trường nghĩa là giữ nguyên. Không dùng NULL để xóa loại đã có. Chấp nhận NULL không thay đổi trên việc cũ chưa phân loại. Chỉ cho gán loại đang hoạt động, không phải Epic, đúng workspace. Chuẩn hóa tên trường tương thích của API cũ và từ chối hai giá trị mâu thuẫn giữa `type` và `type_id`. Không cho thay đổi khóa ngoại thô để vượt kiểm tra. Không tự gán loại cho dữ liệu nhập lịch sử ngoài các luồng nêu trên.

**Đổi cha.** Dùng giao dịch và khóa tư vấn theo dự án làm điểm tuần tự hóa chung cho mọi đường cập nhật quan hệ trong dự án. Đọc lại quan hệ sau khi lấy khóa. Đối chiếu quyền người dùng, dự án, trạng thái hợp lệ và mọi cạnh dự kiến sau khi gán. Duyệt ngược từ cha mới, dừng khi gặp gốc. Từ chối nếu gặp chính việc đang gán hoặc gặp vòng lặp. Bỏ cha bằng NULL được phép. Không kiểm tra loại trong quy tắc cấp. Đổi đồng thời A dưới B và B dưới A chỉ có thể thành công tối đa một yêu cầu. Chỉ ghi hoạt động và phát sự kiện sau khi giao dịch hoàn tất.

### 5.4. Tiêu chí kiểm chứng kỹ thuật đề xuất

- Thử với tập nhỏ như ví dụ và tập 5.000 việc, gồm 100 cấp liên tục, nhiều gốc và các nhánh rộng. Đối chiếu kết quả với danh sách ID được phép xem. Không sót hoặc lặp dòng khi mở hết, kể cả khi cha và con ban đầu nằm khác trang.
- Với dữ liệu thử, mỗi lần mở cây tải một sơ đồ và các lô dòng cần thiết. Không gửi một yêu cầu cho mỗi cha. Theo dõi số truy vấn, thời gian trả sơ đồ, thời gian đến dòng đầu tiên và bộ nhớ. Sau khi nạp bộ nhớ đệm, mục tiêu là ít nhất 95% số lần thử hiển thị dòng đầu tiên trong dưới 2 giây và ít nhất 95% số lần đóng hoặc mở nhánh đã tải trong dưới 200 mili giây. Ghi cấu hình máy, trình duyệt, mạng và ít nhất 30 lần đo. Các con số này chưa phải kết quả đo.
- Khi mạng lỗi, có thể thử lại hoặc chuyển về bảng phẳng, giữ bộ lọc. Kiểm tra bảng ở chiều rộng 1.280 px và màn hình hẹp, chế độ sáng và tối. Tên dài không đè lên cột khác. Kiểm tra tiếng Việt và tiếng Anh, đồng bộ các khóa dịch theo quy định kho mã.

<a name="nghiem-thu"></a>

## 6. Kịch bản nghiệm thu

| Mã  | Thao tác và kết quả mong đợi                                                                                                                                                  |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C01 | Bật cây trong Bảng dự án và chế độ xem đã lưu. HCNS-3, 4, 5 chỉ xuất hiện dưới HCNS-2. Trở lại bảng phẳng vẫn giữ thiết lập trước đó.                                         |
| C02 | Dùng ví dụ 9 việc. Thu tất cả còn 2 gốc. Bấm + lần lượt thấy 3, 6, 8, 9 việc. Bấm − từ cấp 5 trở về 8 việc. Đóng riêng HCNS-4 vẫn thấy HCNS-3 và HCNS-5.                      |
| C03 | Bấm biểu tượng, tên và mũi tên cho ba kết quả riêng biệt. Chọn nhiều dòng, thu nhánh, sửa hàng loạt chỉ ảnh hưởng dòng còn được chọn.                                         |
| C04 | Tạo việc con cùng loại và tạo Mục tiêu dưới Công việc. Cả hai hợp lệ. Đổi loại không thay đổi cha, con, người phụ trách, trạng thái hay ngày hạn.                             |
| C05 | Thử tự làm cha, gán cha là hậu duệ, gán chéo dự án và đổi ngược chiều đồng thời. Không phát sinh vòng hoặc ghi một phần. Dữ liệu vòng cũ không làm treo bảng.                 |
| C06 | Lọc, đổi thứ tự, đổi chế độ xem và đăng nhập bằng vai trò khách. Cha ẩn không lộ qua dữ liệu trả về. Bỏ lọc khôi phục đúng cây theo quyền.                                    |
| C07 | Khi cha chỉ bị lọc, mở chi tiết vẫn thấy cha nếu đủ quyền. Khi không có quyền, chi tiết và kết quả lưu cũng ẩn cha. Sửa tên con trong cả hai trường hợp vẫn giữ liên kết gốc. |
| L01 | Workspace rỗng có đúng ba mẫu và một mặc định. Khởi tạo lại không tạo trùng. Dự án mới thấy cùng danh mục.                                                                    |
| L02 | Đổi tên, biểu tượng và màu trong Settings. Hai dự án trong cùng workspace thấy cập nhật sau làm mới. Một workspace khác giữ nguyên.                                           |
| L03 | Tạo thêm loại, đặt mặc định, tạo việc qua biểu mẫu, tạo nhanh và API. Cùng dùng mặc định mới nếu không chọn loại khác. Việc cũ không đổi.                                     |
| L04 | Tên trống, trùng sau chuẩn hóa, biểu tượng ngoài danh sách và yêu cầu sửa đồng thời được xử lý đúng. Hủy hoặc lỗi lưu không làm mất mặc định cũ.                              |
| L05 | Thành viên được sửa việc có thể đổi loại, không sửa danh mục. Người chỉ đọc không đổi loại được kể cả khi gửi yêu cầu trực tiếp. ID ngoài workspace bị từ chối.               |
| L06 | Việc cũ chưa có loại hiện ký hiệu trung tính. Đổi trạng thái không vô tình gán loại. Thử chuyển đổi và khôi phục vẫn giữ số việc, ID, quan hệ, lịch sử và quyền.              |
| L07 | Với loại cũ không liên kết dự án hoặc đã liên kết tất cả dự án, nếu thiếu xác nhận phạm vi thì kiểm tra trước chuyển đổi phải dừng mà chưa ghi dữ liệu.                       |
| T01 | Kiểm tra điều hướng bàn phím, màn hình hẹp, chuyển tab, phản hồi mạng đến sai thứ tự, thay đổi quyền và bộ dữ liệu lớn theo mục 5.                                            |

## 7. Kết luận rà soát phiên bản 1.1

Các quy tắc sau bổ sung và làm rõ các mục bên trên. Ba lượt rà soát độc lập đối chiếu trải nghiệm, dữ liệu và hiệu năng với bản Community.

- Đặt công tắc cây trước điều kiện trả về khi bảng phẳng trống. Chế độ xem ẩn việc con vẫn mở cây được khi chỉ con khớp bộ lọc. Dùng một vùng cuộn có hàng đệm, không tạo bộ quan sát cho từng dòng. Khi thụt sâu vượt khung, bỏ ghim tên để cuộn ngang. Điều hướng theo ID và cột, không phụ thuộc phần tử hàng xóm đang có trong DOM. Phím của nút và bộ chọn không kích hoạt thao tác trên bảng.
- Community không có sẵn công cụ sửa hàng loạt đang hoạt động. C03 dùng thao tác riêng **Đổi loại** cho các dòng đang mở được chọn, kể cả ngoài khung nhìn. Tính lại giao của các ID được phép và đang hiện trước khi gửi. Bỏ mốc chọn dải khi dòng bị ẩn. POST `projects/{project_id}/issues/tree/type/` nhận `ids` và `type_id`, tối đa 5.000 ID mỗi giao dịch. Kiểm tra lại quyền từng việc, sai một dòng thì hủy toàn bộ.
- POST đọc lô là thao tác đọc. Áp quyền đọc như sơ đồ, kiểm tra tư cách thành viên còn hiệu lực của cả workspace và dự án. Dùng cùng tập ID sau lọc để tính số con và cha hiển thị ở mọi lô. Phản hồi mỗi dòng có `visible_parent_id` và `visible_children_count`. Đối chiếu sơ đồ khi nhận, kể cả khi số dòng không đổi. Bỏ phản hồi từ lượt lọc hoặc sửa cũ. Sắp xếp theo số con chỉ đếm cạnh nhìn thấy. Kiểm tra cả hai chiều và khóa phụ ID.
- Khóa tư vấn giao dịch PostgreSQL theo dự án mà Plane đang dùng khi cấp số thứ tự thay cho một khóa dự án thứ hai. Lấy khóa đó trước khi đọc lại dòng để ghi, sau đó khóa dòng theo ID ổn định. Khi cập nhật thông tin khác phải tránh ghi đè cha hoặc loại đã thay đổi. Ghi lịch sử đổi loại theo ID sau giao dịch thành công. Tên thay đổi không viết lại lịch sử.
- Chỉ gửi loại đã chọn chủ động. Bản nháp giữ lựa chọn tường minh, kiểm tra lại lúc chuyển thành việc. Nếu chưa chọn thì dùng mặc định khi ghi. Tên loại so sánh theo cùng biểu thức PostgreSQL `lower(normalize(btrim(name), NFC))` ở bước kiểm tra và chỉ mục. Kiểm tra toàn bộ dữ liệu cũ trước lần ghi đầu và kiểm tra lại trong giao dịch. Khởi tạo workspace mới khi ghi, không khởi tạo từ GET.
- T01 chia thành kiểm tra thuật toán (chu trình không gốc, chuỗi 5.000 nút), truy vấn (100 ID mỗi lô và cha ở ngoài lô), trình duyệt (cuộn tới dòng 5.000, chọn hơn 100 dòng, bàn phím qua ranh giới lô), đồng bộ (đổi cha khi đang tải) và đo hiệu năng theo mục 5.4. Phân biệt dữ liệu thử với dữ liệu thật.

## 8. Phạm vi quyết định

Bản mô phỏng xác nhận bố cục và các thao tác ở mục 1. Các quy tắc chi tiết, phương án kỹ thuật, cách xử lý dữ liệu cũ và mục tiêu hiệu năng được xác định trong tài liệu này. Người thực hiện có thể chọn tên thành phần nội bộ, kích thước vùng đệm và cách tối ưu truy vấn nếu vẫn đáp ứng hợp đồng, phân quyền và tiêu chí nghiệm thu. Thay đổi phạm vi, cách phân loại dữ liệu đang dùng hoặc quy tắc hiển thị cần được xác nhận lại.
