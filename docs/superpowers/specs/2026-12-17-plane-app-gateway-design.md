# Plane qua App Gateway · Đặc tả phương án B

17/12/2026 · Chờ duyệt thiết kế. Phạm vi PR #4 chỉ gồm tài liệu.

**Microsoft Entra quyết định ai được mở Plane. Quản trị viên workspace quyết định mời ai.** Lần đăng nhập đầu tiên chỉ tạo tài khoản. Người nhận phải chủ động chấp nhận lời mời của Plane Community (CE) để trở thành thành viên.

[Thiết kế chi tiết và dữ liệu](2026-12-17-plane-app-gateway-lld.md) quy định giao thức, dữ liệu và các điểm kiểm tra. [Phụ lục tích hợp](2026-12-17-plane-app-gateway-inventory.md) đối chiếu mã và tài liệu cũ. Bộ này thay thế thiết kế và kế hoạch SSO cũ khi được duyệt.

## 1. Phạm vi

- Viết mới SSO từ [PR #1](https://github.com/maxuanquang/plane/commit/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833), giữ cây và loại công việc. Chỉ mang sang migration 0001 đã phát hành của PR #3. Migration 0002 xóa bảng lời mời SSO cũ sau khi đối soát và sao lưu. Bảng định danh giữ nguyên.
- Dùng cấu hình App Gateway riêng cho Plane. Thời hạn phiên cố định **24 giờ**. Chỉ Plane nhận thêm `tid` và `oid`. Giữ nguyên thời hạn phiên, giao thức của các ứng dụng khác, SSH và tích hợp Microsoft dùng chung của Cloudflare.
- Dùng giao diện, API, bảng lời mời và vai trò của CE. Bỏ dịch vụ mời riêng, phiên bản lời mời, hạn bảy ngày tự đặt, danh sách xác minh hộp thư và tác vụ gửi thư SSO.
- Dùng nguyên Live, PDF, phân quyền và webhook của CE. Không phát triển lớp kiểm quyền bổ sung, cơ chế điều phối nhiều tab, danh sách chặn riêng hoặc đồng bộ danh bạ.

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
| Hết phiên hoặc không xác thực được | Dừng yêu cầu. Không tự gửi lại thao tác ghi. Khi cần, người dùng đăng nhập lại qua Microsoft. |

**Ví dụ.** Lan đăng nhập lần đầu và chưa thấy dự án nào. Quản trị viên mời Lan làm Member của workspace A. Sau khi Lan chấp nhận, Lan có thể tham gia dự án Public của A theo quyền CE. Nếu Lan bị gỡ khỏi A, liên kết mời dự án cũ không thể đưa Lan trở lại A.

Nhân viên không tự tạo workspace. Quản trị viên hệ thống vẫn tạo được workspace qua trang quản trị. Quản trị workspace dùng SSO. Quản trị hệ thống (God Mode) cần thêm InstanceAdmin, liên kết đã đối soát và xác minh mật khẩu riêng. Chỉ cấp quyền hệ thống cho tài khoản đã có mật khẩu dùng được.

## 3. System design

```mermaid
flowchart LR
  B[Trình duyệt] --> T[Cloudflare Tunnel] --> G[Nginx riêng cho Plane]
  G -->|auth_request| O[OAuth2 Proxy của Plane] --> E[Microsoft Entra ID]
  O --> R[(Redis riêng)]
  G -->|Đã xác minh| C[Caddy nội bộ]
  C --> W[Web và Admin]
  C --> A[Plane API]
  C --> L[Live và PDF]
  L -->|Luồng CE hiện có| A
  A --> D[(PostgreSQL)]
  A --> F[Kho tệp riêng]
```

**App Gateway** dùng Nginx, OAuth2 Proxy và Redis theo mẫu Excel tại `main@127e3e3`. OAuth2 Proxy đảm nhiệm đăng nhập Microsoft và kiểm tra phiên. Nginx chỉ chuyển tiếp khi được phép. Không có dịch vụ xác minh bổ sung và Plane không gọi lại gateway. Chỉ công bố Nginx trên loopback cho Tunnel. Tách cookie, mạng và kho phiên của Plane. Đóng đường trực tiếp từ bên ngoài tới Caddy và dịch vụ nội bộ.

**Plane** nhận danh tính qua đường nội bộ đã giới hạn, đối chiếu tài khoản và mở phiên Django. Yêu cầu từ trình duyệt phải qua cổng, kể cả khi cookie Django vẫn còn hạn. Phiên quản trị hệ thống giữ thời hạn riêng của CE. Web xóa trạng thái cũ khi phát hiện đổi người.

**Thời hạn và giới hạn.** Phiên gateway của Plane hết hạn sau 24 giờ kể từ khi cấp. Hoạt động không kéo dài thời hạn. Đăng xuất, mất phiên hoặc chính sách xác thực có thể khiến người dùng phải đăng nhập lại sớm hơn. Việc gỡ vai trò tại Microsoft có thể chưa tác động đến phiên đã cấp. Live dùng kết nối gốc của CE, nên một kết nối đang mở có thể tiếp tục sau khi phiên gateway hết hạn. Không cam kết đóng kết nối trong một khoảng thời gian cố định.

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

- **Trước khi chuyển**, thử trên Ubuntu, diễn tập khôi phục bản sao lưu và kiểm tra đường cứu hộ SSH. Đối chiếu theo ID người dùng, thành viên, vai trò, workspace, dự án, công việc, cây, loại và tệp. Kiểm tra email trùng, thành viên mồ côi và lời mời theo LLD mục 2. Thử khôi phục riêng bảng lời mời cũ và dữ liệu của bảng trước khi cho phép xóa. Kiểm tra thủ công webhook và tác vụ đang chờ, báo quản trị viên nếu có. Không tự thay đổi tích hợp hoặc xóa tác vụ.
- **Bảo toàn quản trị viên.** Với cùng `(tid, oid)`, so email Access, email Plane và UPN Entra sau khi bỏ khoảng trắng ngoài và chuyển chữ thường. Thiếu hoặc lệch thì dừng trước khi ghi. Áp dụng cho mọi liên kết đang hoạt động trong đợt chuyển. Thử đủ hai bước quản trị trên bản sao.
- **Chuyển có kiểm soát.** Khóa host, đóng Live, dừng ghi và tác vụ liên quan. Vô hiệu phiên cũ. Không chạy song song hai bản. Bật gateway giới hạn quản trị trước khi gỡ Access riêng của Plane. Thử đường mới và xác nhận đường cũ đã đóng từ trong và ngoài mạng. Chỉ mở cho nhân viên khi được duyệt riêng.
- **Nghỉ việc.** Gỡ vai trò tại Entra. Nếu có liên kết, khóa tài khoản tại Plane, thu hồi phiên cục bộ và lời mời. Nếu chưa có, không gửi lời mời. Kiểm tra lại sau khi Entra ngừng cấp quyền và các phiên đã cấp hết hạn. Người được cấp lại địa chỉ phải có oid mới và lời mời mới.
- **Quay lui.** Khi sai người, lộ dữ liệu, mất quyền quản trị hoặc ảnh hưởng ứng dụng khác, khóa host, ngắt kết nối và dừng ghi. Phục hồi riêng cấu trúc và dữ liệu mà bản cũ cần theo LLD mục 2. Không phục hồi đè toàn bộ cơ sở dữ liệu. Chỉ trả Tunnel về bản cũ `required` sau khi xác minh Access giới hạn quản trị, trạng thái tài khoản và lịch sử lời mời.
- **Nâng cấp.** Gom phần đăng nhập trong `company_sso` và điểm nối Web. Dùng quyền gốc của CE, giữ yêu cầu phải có lời mời workspace. Không duy trì danh mục quyền riêng cho từng URL. Đối chiếu kết quả tích hợp vào `preview` theo phụ lục.

## 5. Điều kiện nghiệm thu

Kiểm thử Docker trên Ubuntu khi có bản triển khai. Các điều kiện dưới đây chưa được kiểm chứng trên hệ thống chạy thật.

| Nhóm | Bằng chứng cần có |
| --- | --- |
| Mã nền và nâng cấp | Đối chiếu 180 đường dẫn PR #3. Kiểm tra cài mới, nâng từ PR #1 và #3, chế độ `off`, xóa bảng cũ và diễn tập quay lui. So sánh dữ liệu theo ID. |
| Đăng nhập | Token thật, sai issuer, audience, nonce, role, tenant, khóa đổi, thiếu mail, UPN đổi, email tái cấp, trùng ID. Không lộ token qua callback, log, header hoặc lỗi. |
| Lời mời CE | Thử có và không có SMTP, email chưa xác minh, mở liên kết sau đăng nhập, nhận qua danh sách, từ chối rồi thử lại, sai người, thu hồi đồng thời, lời mời cũ và cấp lại địa chỉ. Không tự vào qua đăng nhập, tạo workspace, API trực tiếp hay dự án. |
| Phiên 24 giờ | Xác minh cookie và thời hạn thực tế trong Redis. Phiên còn hợp lệ qua mốc 10 phút. Kiểm tra trước, đúng và sau 24 giờ bằng cùng vé, kể cả khi liên tục thao tác. Phân biệt phiên mới do Microsoft đăng nhập lại với việc kéo dài vé cũ. |
| Thu hồi | Thử gỡ vai trò, đăng xuất, khóa và mở lại tài khoản. Đo riêng đăng nhập mới, phiên gateway đã cấp và phiên Plane. Xác nhận việc khóa tại Plane chặn yêu cầu HTTP tiếp theo của tài khoản đã liên kết. |
| Tương thích và tải | Chạy ma trận mục 3, kiểm tra SSH, nhiều role, đăng xuất, header và quyền dữ liệu cũ. So độ trễ p95, CPU, RAM, Redis, Live, lỗi 5xx của Plane và Excel với mốc ban đầu khi 30 người cùng thao tác. |

## 6. Đối chiếu 12 phát hiện sau rà soát

Các mục dưới đây ghi nhận cả những yêu cầu đã loại khỏi phạm vi. Mã R tương ứng trong [LLD](2026-12-17-plane-app-gateway-lld.md) nêu ranh giới giữa SSO và hành vi của CE.

| Mục | Nội dung | Kết quả cần kiểm tra hoặc giới hạn đã chấp nhận |
| --- | --- | --- |
| 1.1 | Lưu tùy chọn | Giữ mã CE. Sửa lỗi ghi đồng thời và thay đổi lệnh quản trị thành viên nằm ngoài SSO. |
| 1.2 | Live | Giữ mã PR #1. Không bổ sung kiểm tra định kỳ, xử lý từng thay đổi hay thời hạn ngắt kết nối. |
| 1.3 | Mở khóa | Chỉ mở lại sau khi các phiên gateway cũ đã hết hiệu lực. Không dùng lại phiên Django đã thu hồi. |
| 1.4 | Thu hồi qua Entra | Một vé đã cấp có thể còn dùng được đến cuối 24 giờ. Trong thời gian chuyển tiếp, tài khoản mới vẫn cần lời mời. |
| 1.5 | Nhiều tab | Thử cùng và khác người. Từ chối phiên Django không khớp danh tính, bỏ dữ liệu giao diện cũ. |
| 1.6 | CSRF | Thử mở và kết thúc phiên với mã hợp lệ và sai mã. PDF giữ luồng CE. |
| 1.7 | Webhook ngoài phạm vi · mục 3 | Đối chiếu với PR #1 để xác nhận không thêm thay đổi dành riêng cho webhook. Kiểm tra thủ công cấu hình và các tác vụ đang chờ trước khi chuyển. |
| 2.1 | Cấp lại địa chỉ · mục 2 | Email cũ với oid mới chỉ tạo tài khoản chờ mời. Từ chối chuyển cùng oid cho người khác khi đối soát. Lịch sử tác giả và quyền cũ không đổi chủ. |
| 2.2 | Dự án | Thêm thành viên theo CE. Lời mời dự án không được cấp hay khôi phục quyền workspace. |
| 2.3 | Cây và loại công việc | Dùng bộ kiểm thử PR #1. Không thêm ma trận vai trò SSO. |
| 2.4 | Lỗi cổng | Khi OAuth2 Proxy không xác thực được, không chuyển tiếp yêu cầu vào Plane. Không xây bộ phân loại lỗi kho phiên. |
| 2.5 | Quản trị · mục 3 | Thử quản trị viên đã đối soát, người dùng SSO mới, Admin workspace, tài khoản vừa mất InstanceAdmin và cookie bị tráo. Chỉ đúng quản trị viên đã qua bước xác minh riêng được vào. |
