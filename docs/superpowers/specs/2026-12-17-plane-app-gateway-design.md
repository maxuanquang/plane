# Plane qua App Gateway · Đặc tả phương án B

17/12/2026 · Chờ duyệt thiết kế. Phạm vi PR #4 chỉ gồm tài liệu.

**Microsoft Entra quyết định ai được mở Plane. Quản trị viên workspace quyết định mời ai.** Lần đăng nhập đầu tiên chỉ tạo tài khoản. Người nhận phải chủ động chấp nhận lời mời của Plane Community (CE) để trở thành thành viên.

[Thiết kế chi tiết và dữ liệu](2026-12-17-plane-app-gateway-lld.md) quy định giao thức, dữ liệu và các điểm kiểm tra. [Phụ lục tích hợp](2026-12-17-plane-app-gateway-inventory.md) đối chiếu mã và tài liệu cũ. Bộ này thay thế thiết kế và kế hoạch SSO cũ khi được duyệt.

## 1. Phạm vi

- Viết mới SSO từ [PR #1](https://github.com/maxuanquang/plane/commit/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833), giữ cây và loại công việc. Chỉ mang sang migration 0001 đã phát hành của PR #3. Bổ sung một cột `reauth_after` để vé cũ không dùng được sau khi mở khóa.
- Dùng App Gateway với hai trường Microsoft bổ sung riêng cho Plane. Giữ giao thức ứng dụng khác, cấu hình SSH và tích hợp Microsoft dùng chung của Cloudflare. Tunnel vẫn chuyển lưu lượng.
- Dùng giao diện, API, bảng lời mời và vai trò của CE. Bỏ dịch vụ mời riêng, phiên bản lời mời, hạn bảy ngày tự đặt, danh sách xác minh hộp thư và tác vụ gửi thư SSO.
- Giữ cách CE lưu tài liệu Live và xử lý nhiều tab độc lập. Loại khỏi phạm vi việc kiểm tra từng thay đổi trước khi gộp, danh sách chặn riêng, đồng bộ danh bạ và tùy chỉnh webhook.

## 2. Đăng nhập và cấp quyền

Gán trực tiếp `Plane.Access` cho nhân viên đang làm việc có tài khoản cá nhân Member đang hoạt động trong đúng tenant và UPN thuộc miền công ty. Loại khách, tài khoản dịch vụ, hộp thư chung và tài khoản bị khóa. Người quản trị cũng cần vai trò này. Quản trị viên đối soát khi tiếp nhận, thay đổi hoặc nghỉ việc. Hậu tố địa chỉ không chứng minh tư cách nhân viên.

| Tình huống | Hành vi |
| --- | --- |
| Chưa đăng nhập | Đăng nhập Microsoft và quay lại đường dẫn nội bộ an toàn. Không đưa mã mời vào chuyển hướng đăng nhập. |
| Sai tenant, miền hoặc thiếu vai trò | Từ chối trước khi tạo tài khoản. |
| Đủ điều kiện, chưa có workspace | Tạo User, Profile và liên kết theo `(tid, oid)` đúng một lần. Hiện hướng dẫn chờ mời và đăng xuất. Chỉ cho xem lời mời hợp lệ của chính mình. Không xem danh sách workspace của công ty, tạo hay tự gia nhập workspace. |
| Quản trị viên workspace mời | Mời tài khoản đã đăng nhập lần đầu, chọn vai trò trong CE. Nếu không gửi thư, quản trị viên sao chép liên kết từ CE và chuyển riêng cho đúng người. |
| Nhân viên nhận lời mời | Đăng nhập rồi mở liên kết và chọn chấp nhận. Nếu CE đã xác minh email, có thể dùng danh sách lời mời sẵn có. Từ chối hoặc chưa trả lời thì chưa có quyền. |
| Đã là thành viên | Giữ ID, lịch sử và quyền hiện có. Quản trị viên dự án thêm trực tiếp thành viên workspace. Người dùng vẫn có thể tự tham gia dự án theo quyền CE. Lời mời dự án không được tạo hay kích hoạt lại thành viên workspace. |
| Đổi tài khoản hoặc địa chỉ | Dừng giao diện cũ. Khi UPN đổi hoặc trùng địa chỉ, yêu cầu đối soát. Không chuyển quyền theo email. |
| Hết phiên hoặc lỗi dịch vụ | Dừng ghi, cảnh báo nội dung chưa đồng bộ, không tự gửi lại. Phân biệt hết phiên cần đăng nhập lại với lỗi tạm thời có thể thử lại. |

**Ví dụ.** Lan đăng nhập lần đầu và chưa thấy dự án nào. Quản trị viên mời Lan làm Member của workspace A. Sau khi Lan chấp nhận, Lan có thể tham gia dự án Public của A theo quyền CE. Nếu Lan bị gỡ khỏi A, liên kết mời dự án cũ không thể đưa Lan trở lại A.

Nhân viên không tự tạo workspace. Quản trị viên hệ thống vẫn tạo được workspace qua trang quản trị. Quản trị workspace dùng SSO. Quản trị hệ thống (God Mode) cần thêm InstanceAdmin, liên kết đã đối soát và xác minh mật khẩu riêng. Chỉ cấp quyền hệ thống cho tài khoản đã có mật khẩu dùng được.

## 3. System design

```mermaid
flowchart LR
  B[Trình duyệt] --> T[Cloudflare Tunnel] --> G[Nginx riêng cho Plane]
  G --> V[Bộ kiểm tra phiên]
  V --> O[OAuth2 Proxy] --> E[Microsoft Entra ID]
  V -->|Khóa xác minh| E
  O --> R[(Redis riêng)]
  V --> R
  G -->|Đã xác minh| C[Caddy nội bộ]
  C --> W[Web và Admin]
  C --> A[Plane API]
  C --> L[Live và PDF]
  L -->|Phiên và quyền trang| A
  A -->|mTLS| V
  A --> D[(PostgreSQL)]
  A --> F[Kho tệp riêng]
```

**Gateway** dùng cấu hình riêng theo mẫu Excel tại `main@127e3e3`. Giữ năm header cũ. Chỉ Plane nhận thêm tenant ID, object ID và mã tham chiếu phiên. Mỗi vé có hạn tối đa 10 phút. Chỉ Nginx của Plane nghe trên loopback cho Tunnel. Cô lập mạng, cookie, khóa và tài nguyên của Plane. Đóng cổng Caddy cũ và chặn đường trực tiếp tới dịch vụ nội bộ.

**Plane API** kiểm tra mã phiên qua TLS xác thực hai chiều (mTLS), đối chiếu liên kết, trạng thái và quyền trên cơ sở dữ liệu chính. Web và Admin lấy lại mã CSRF sau khi đổi phiên. Các tab dùng cookie hiện hành, bỏ trạng thái cũ khi phát hiện đổi người. Đăng xuất một phiên không bảo đảm thu hồi các phiên khác.

**Live** kiểm tra phiên và quyền trang khi mở và định kỳ. Sau khi mất quyền, kết nối có thể tiếp tục tối đa 60 giây hoặc tới lúc hết phiên nếu sớm hơn. Nội dung đã gộp có thể được lưu chung. Xuất PDF cần kiểm tra CSRF và quyền trước khi dựng tệp.

### Tương thích với ứng dụng khác

Giữ yêu cầu gán quyền tại Enterprise Application. Chỉ bổ sung vai trò User `Plane.Access` có ID mới và callback HTTPS chính xác cho Plane. So cấu hình trước và sau, giữ nguyên ID, URI, assignment, quyền Graph, `user_id_claim=sub`, issuer, cookie và cách đăng xuất của ứng dụng cũ. Không khởi động lại ứng dụng khác.

| Quyền trực tiếp | Plane | Excel |
| --- | --- | --- |
| Không có role của hai ứng dụng | Từ chối | Từ chối |
| Chỉ Plane.Access | Qua cổng, vẫn cần lời mời | Từ chối |
| Chỉ Excel.Access | Từ chối | Như trước |
| Có cả hai | Qua cổng | Như trước, giữ dữ liệu theo issuer và sub |

Thử cả `Excel.Catalog.Manage` đứng riêng và cùng quyền Plane. Tuyến sử dụng Excel chấp nhận một trong hai vai trò Excel, tuyến quản lý chỉ nhận vai trò quản lý. Nếu có ứng dụng chỉ kiểm tra đăng nhập hoặc không xử lý được nhiều vai trò, dừng mở quyền. Trình phương án tách đăng ký Entra để duyệt riêng. Không sửa mã ứng dụng đó.

## 4. Vận hành, nâng cấp và quay lui

- **Trước khi chuyển**, thử trên Ubuntu, diễn tập khôi phục bản sao lưu và kiểm tra đường cứu hộ SSH. Đối chiếu theo ID người dùng, thành viên, vai trò, workspace, dự án, công việc, cây, loại và tệp. Kiểm tra email trùng, thành viên mồ côi và lời mời theo LLD mục 2. Kiểm tra thủ công webhook và tác vụ đang chờ, báo quản trị viên nếu có. Không tự thay đổi tích hợp hoặc xóa tác vụ.
- **Bảo toàn quản trị viên.** Với cùng `(tid, oid)`, so email Access, email Plane và UPN Entra sau khi bỏ khoảng trắng ngoài và chuyển chữ thường. Thiếu hoặc lệch thì dừng trước khi ghi. Áp dụng cho mọi liên kết đang hoạt động trong đợt chuyển. Thử đủ hai bước quản trị trên bản sao.
- **Chuyển có kiểm soát.** Khóa host, đóng Live, dừng ghi và tác vụ liên quan. Vô hiệu phiên cũ. Không chạy song song hai bản. Bật gateway giới hạn quản trị trước khi gỡ Access riêng của Plane. Thử đường mới và xác nhận đường cũ đã đóng từ trong và ngoài mạng. Chỉ mở cho nhân viên khi được duyệt riêng.
- **Nghỉ việc.** Gỡ vai trò tại Entra. Nếu đã có liên kết, khóa trong Plane và thu hồi phiên, lời mời. Nếu chưa có, người còn vé hợp lệ có thể tạo tài khoản trong lúc Entra cập nhật. Không mời họ. Đối soát lại sau khi quyền và vé cũ hết hiệu lực. Người nhận lại địa chỉ phải có oid mới và được mời lại.
- **Quay lui** khi sai người, lộ dữ liệu, mất quyền quản trị, mất kiểm soát phiên hoặc ảnh hưởng ứng dụng khác. Khóa host trước, thu hồi phiên, đóng Live, dừng tác vụ. Đối soát cả hai nguồn lời mời và tài khoản bị khóa. Khôi phục Access giới hạn quản trị trước khi trả Tunnel về bản cũ `required`. Chỉ rút cấu hình riêng khi hết phụ thuộc. Không hạ migration, ghi đè dữ liệu hay chuyển `off` để cứu hộ.
- **Nâng cấp.** Gom xác thực vào `company_sso` và các điểm nối Web, Live. Mỗi thay đổi vào CE cần có lý do, kiểm thử và điều kiện gỡ. Dùng resolver của Django để phát hiện tuyến mới, mặc định từ chối đến khi duyệt. Đối chiếu kết quả tích hợp vào `preview` theo phụ lục.

## 5. Điều kiện nghiệm thu

Kiểm thử Docker trên Ubuntu khi có bản triển khai. Các điều kiện dưới đây chưa được kiểm chứng trên hệ thống chạy thật.

| Nhóm | Bằng chứng cần có |
| --- | --- |
| Mã nền và nâng cấp | Đối chiếu 180 đường dẫn PR #3, bản cài mới, DB PR #1 và #3, chế độ `off`, tuyến chưa duyệt, diễn tập quay lui và so dữ liệu theo ID. |
| Đăng nhập | Token thật, sai issuer, audience, nonce, role, tenant, khóa đổi, thiếu mail, UPN đổi, email tái cấp, trùng ID. Không lộ token qua callback, log, header hoặc lỗi. |
| Lời mời CE | Thử có và không có SMTP, email chưa xác minh, mở liên kết sau đăng nhập, nhận qua danh sách, từ chối rồi thử lại, sai người, thu hồi đồng thời, lời mời cũ và cấp lại địa chỉ. Không tự vào qua đăng nhập, tạo workspace, API trực tiếp hay dự án. |
| Phiên và tệp | Thử đổi người, offline, đăng xuất chậm, chứng thư hết hạn, lỗi mạng, tải tệp chéo quyền, Live và PDF có ảnh. |
| Thu hồi | Đo riêng khi bỏ role, khóa tài khoản và thu hồi phiên Microsoft. Mục tiêu thử là chặn cả vé cũ và đăng nhập mới trong 15 phút sau khi gỡ role hoặc khóa. Nếu vượt, chưa mở rộng. Hạn 10 phút của một vé không bảo đảm tổng thời gian vì Entra có thể còn cấp vé mới. |
| Tương thích và tải | Chạy ma trận mục 3, kiểm tra SSH, nhiều role, đăng xuất, header và quyền dữ liệu cũ. So độ trễ p95, CPU, RAM, Redis, Live, lỗi 5xx của Plane và Excel với mốc ban đầu khi 30 người cùng thao tác. |

## 6. Đối chiếu 12 phát hiện sau rà soát

Mã R trong LLD tương ứng với từng dòng. Mục 1.2 và 1.5 chỉ kiểm tra phần còn giữ. Mục 1.7 chỉ đối chiếu phạm vi.

| Mục | Nội dung và vị trí trong LLD | Tình huống và kết quả bắt buộc |
| --- | --- | --- |
| 1.1 | Lưu tùy chọn · mục 2 | Dừng giữa lúc đọc và ghi, hạ quyền hoặc gỡ thành viên ở giao dịch khác. Không khôi phục role hay is_active ở workspace hoặc dự án. Lệnh tái kích hoạt theo email bị chặn. |
| 1.2 | Live · mục 3 | Hai người cùng sửa nội dung và tiêu đề, lưu rồi tải lại theo cơ chế CE. Thử mất quyền khi đang mở trang. Đo thời gian đóng kết nối và kiểm tra không thể kết nối lại khi thiếu quyền. |
| 1.3 | Thời điểm buộc đăng nhập lại · mục 2 | Đồng hồ Entra nhanh 20 giây, khóa rồi mở sau 5 giây. Xóa cookie Django, gọi POST mở phiên bằng vé cũ. Từ chối vé cũ và vé có iat bằng mốc mở khóa cộng 30 giây. Cho qua khi iat vượt mốc 30 giây và các điều kiện khác hợp lệ. Kiểm cả Web, Admin và Live. |
| 1.4 | Thu hồi qua Entra · mục 2 và 3 | Thử gỡ vai trò trước lần đầu và giữa lúc đăng nhập. Đo đến khi cả vé cũ và lần đăng nhập mới đều bị từ chối. Nếu tài khoản đã được tạo trong thời gian chờ, xác nhận không tự gia nhập workspace và kiểm tra khóa cục bộ sau đối soát. |
| 1.5 | Phiên trên nhiều tab · mục 1 và 3 | Mở nhiều tab, thử cùng và khác tài khoản. Kiểm tra từng phiên theo cookie hiện hành, dừng giao diện cũ khi nhận ra đổi người. Không tự gửi lại thao tác của người trước. |
| 1.6 | CSRF · mục 3 | Tải dòng cây, gán loại, ghi từ Admin và xuất PDF sau khi đăng nhập và xoay phiên. Mã mới hoạt động. Thiếu mã, mã cũ, sai nguồn hoặc sai phiên đều bị chặn trước khi ghi hoặc dựng PDF. |
| 1.7 | Webhook ngoài phạm vi · mục 3 | Đối chiếu với PR #1 để xác nhận không thêm thay đổi dành riêng cho webhook. Kiểm tra thủ công cấu hình và các tác vụ đang chờ trước khi chuyển. |
| 2.1 | Cấp lại địa chỉ · mục 2 | Email cũ với oid mới chỉ tạo tài khoản chờ mời. Từ chối chuyển cùng oid cho người khác khi đối soát. Lịch sử tác giả và quyền cũ không đổi chủ. |
| 2.2 | Vai trò dự án · mục 2 | Thử chín tổ hợp khi thêm trực tiếp, liệt kê và nhận lời mời còn hiệu lực. Kiểm tra chặn tạo lời mời dự án qua email trong required. Hạ Member xuống Guest sau khi mời làm Admin dự án thì lời mời không thể cấp quyền. |
| 2.3 | Quyền gán loại · mục 0 | Thử Guest thông thường, Guest là Admin workspace, Admin ngoài dự án và việc bị ẩn. Đối chiếu cả hai chế độ trên cây, PATCH, sub-issues và chuyển bản nháp. |
| 2.4 | Mã lỗi kho phiên · mục 1 | So sánh hết hạn thật với mất Redis và lỗi quyền đọc riêng của OAuth2 Proxy. Không chuyển tiếp khi lỗi. Phân biệt 401 với 503 và không tạo vòng lặp. |
| 2.5 | Quản trị · mục 3 | Thử quản trị viên đã đối soát, người dùng SSO mới, Admin workspace, tài khoản vừa mất InstanceAdmin và cookie bị tráo. Chỉ đúng quản trị viên đã qua bước xác minh riêng được vào. |

## 7. Những phần còn phức tạp

| Ưu tiên rà tiếp | Chi phí còn lại | Lý do giữ và hướng giảm |
| --- | --- | --- |
| 1. Xác minh phiên | OAuth2 Proxy, bộ kiểm tra riêng, Redis và lượt tra mTLS cho mỗi yêu cầu API. Vé hết hạn sau tối đa 10 phút có thể làm gián đoạn công việc. | Giao thức gateway hiện chưa chuyển cặp `(tid, oid)` mà Plane đang dùng. Live cần phát hiện phiên bị thu hồi. Chỉ giữ một bản ghi bổ sung cho mỗi vé. Đo độ trễ trước khi cân nhắc bỏ lượt tra. |
| 2. Bảo trì khi nâng CE | Các điểm nối phiên, lời mời, quyền dự án, tệp, Live và PDF đều phải thử lại. | Tận dụng quyền CE, sinh danh sách tuyến từ mã và chỉ duyệt phần thay đổi. Đề xuất chưa mở API tạo lời mời dự án qua email trong `required` do hai lỗi CE nêu ở R2.2. Giao diện thêm trực tiếp vẫn hoạt động theo thiết kế. |
| 3. Dữ liệu cũ | Migration 0001 vẫn tạo bảng lời mời SSO kể cả khi cài mới. Lời mời CE lại gắn với địa chỉ có thể cấp lại. | Giữ lịch sử nâng cấp và khả năng quay lui. Đối soát khi chuyển hoặc cấp lại địa chỉ. Chỉ xem xét xóa bảng sau khi hết nhu cầu quay lui và có quyết định lưu trữ. |
