# Đăng nhập Microsoft một lần cho Plane Community

**Bản đề nghị duyệt · 17/12/2026 · Phương án B · Nền mã `bc2bcda`**

> Nhân viên đăng nhập bằng Microsoft của công ty để tạo tài khoản Plane. Chỉ sau khi quản trị viên workspace mời và nhân viên chấp nhận, người đó mới có quyền vào workspace được mời.

[Sơ đồ hệ thống](#4-thiết-kế-hệ-thống-và-ranh-giới-tin-cậy) · [Thiết kế chi tiết (LLD)](./2026-12-17-microsoft-sso-lld.md) · [Đối chiếu Hangar và Altitude](./2026-12-17-microsoft-sso-forks.md) · [Kết quả rà soát và khả năng nâng cấp](./2026-12-17-microsoft-sso-review.md)

## 1. Điều cần duyệt

**Đã chốt với người dùng.** Giữ bản Community tùy chỉnh và dùng Microsoft Entra ID qua Cloudflare Access. Mọi nhân viên có tài khoản Microsoft của công ty và địa chỉ thuộc đúng miền công ty đều có thể đăng nhập. Lần đầu chỉ tạo tài khoản người dùng trên Plane. Không tự thêm vào bất kỳ workspace hay dự án nào. Giữ nguyên dữ liệu và quyền hiện có, kể cả cây và loại công việc. Giữ riêng quyền quản trị máy chủ.

**Các quy tắc đề xuất cho bản đầu**

- Quản trị viên mời sau khi nhân viên đăng nhập lần đầu. Mỗi lời mời dùng một lần và hết hạn sau **7 ngày**. Cách này gắn lời mời với đúng tài khoản, kể cả khi công ty cấp lại email cũ. Đổi lại, chưa thể mời trước ngày nhân viên vào hệ thống. Email chỉ dẫn tới danh sách lời mời trong Plane. Chuyển tiếp email không chuyển quyền cho người khác.
- Chỉ quản trị viên của từng workspace được quản lý lời mời vào workspace đó. Quản trị viên dự án chỉ mời vào dự án những người đã thuộc workspace. Nhân viên không tự tạo workspace. Quản trị viên hệ thống vẫn tạo được workspace qua trang quản trị riêng.
- Phiên ứng dụng tối đa 24 giờ. Đăng xuất Plane kết thúc phiên Plane trên trình duyệt này. Khi nhân viên nghỉ việc, người quản trị cần khóa quyền ở Plane và thu hồi phiên đang hoạt động bên cạnh việc khóa Microsoft.
- Dùng nhóm nhân viên của Microsoft cùng điều kiện email để loại tài khoản khách và tài khoản dịch vụ. Đề xuất tắt kênh chia sẻ Spaces công khai trên tên miền SSO. Giữ nguyên thiết lập Public hoặc Secret bên trong từng workspace.
- Người bị gỡ hoặc đã tự rời phải nhận và chấp nhận lời mời mới để quay lại. Quyền dự án cũ không tự khôi phục.
- Các giá trị thật của tên miền, tổ chức Microsoft, định danh ứng dụng, người quản trị và tên workspace nằm trong cấu hình vận hành riêng. Tài liệu công khai không chứa những giá trị đó.

**Tiêu chuẩn thành công.** Nhân viên không cần đặt mật khẩu Plane. Tạo tài khoản xong, người chưa được mời không thấy dữ liệu nội bộ. Mời vào một workspace chỉ cấp vai trò đã mời trong workspace đó. Quản trị viên hiện tại tiếp tục dùng đúng tài khoản cũ.

## 2. Các phương án đã cân nhắc

| Phương án                      | Trải nghiệm và chi phí                                                                                                                                              | Kết luận                    |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| A. Chỉ cấu hình Cloudflare     | Microsoft kiểm soát cửa vào. Plane vẫn cần phiên đăng nhập riêng do người dùng thiết lập. Ít thay đổi nhất.                                                         | Chưa đạt đăng nhập một lần. |
| B. Tích hợp vào Community      | Plane xác minh bằng chứng đăng nhập do Cloudflare ký, sau đó tạo phiên web. Giữ các tùy chỉnh hiện tại. Đội vận hành chịu trách nhiệm bảo trì và kiểm thử xác thực. | Người dùng chọn B.          |
| C. Dùng SSO của Plane Business | Có OIDC/SAML chính thức. Cần bản quyền và đánh giá lại việc chuyển các tùy chỉnh.                                                                                   | Chưa chọn.                  |

Phạm vi bản đầu là trình duyệt web trên một máy chủ Plane, một tổ chức Microsoft và một miền email. Không triển khai đồng bộ danh bạ theo lịch, SCIM, phân quyền theo phòng ban, đăng nhập ứng dụng di động, cổng cho khách ngoài công ty hoặc thay đổi độ công khai của dự án. Không mở quyền SSH, không đổi DNS hay tuyến Tunnel.

**Kết quả tham khảo.** Hangar tách liên kết tài khoản khỏi email và kiểm tra trạng thái lời mời khi ghi quyền. Altitude tách module riêng để giảm số điểm sửa khi cập nhật Plane. Thiết kế áp dụng hai nguyên tắc đó và giữ bước xác thực Microsoft tại Cloudflare. [Bảng đối chiếu có liên kết tới mã nguồn](./2026-12-17-microsoft-sso-forks.md) giải thích các khác biệt.

## 3. Nhân viên và quản trị viên sẽ làm gì?

1. Nhân viên mở Plane hoặc đường dẫn đến công việc. Cloudflare chuyển tới Microsoft của công ty. Microsoft có thể yêu cầu chọn tài khoản hoặc xác thực nhiều yếu tố. Nếu phiên hợp lệ, trình duyệt có thể đi thẳng vào Plane.
2. Plane kiểm tra danh tính và tạo hoặc mở đúng tài khoản. Với tài khoản mới, bỏ qua bước đặt mật khẩu, tạo workspace và mời đồng nghiệp. Người chưa tham gia workspace nào sẽ thấy màn hình dưới đây.
3. Quản trị viên vào **Workspace Settings → Members → Invite** của workspace cần cấp quyền, nhập email và chọn vai trò. Nếu chưa có tài khoản đủ điều kiện, giao diện nhắc người quản trị đề nghị nhân viên đăng nhập trước. Không lưu lời mời chờ gắn theo email.
4. Nhân viên chọn **Kiểm tra lời mời** hoặc mở liên kết mời. Plane hiển thị tên workspace, người mời và vai trò. Mỗi lời mời cần một lần xác nhận. Chọn **Tham gia** để vào đúng workspace, **Để sau** để giữ nguyên lời mời. Chỉ gửi email nếu dịch vụ gửi thư đã được cấu hình. Danh sách trong ứng dụng vẫn hoạt động khi không gửi được thư.
5. Những lần sau, ưu tiên đường dẫn nội bộ còn quyền truy cập, tiếp đến workspace gần nhất còn hiệu lực, rồi workspace đầu tiên còn quyền. Nếu không có, quay lại màn hình chờ. Người đã có workspace vẫn mở được mục **Lời mời**.

```text
Bạn đã đăng nhập bằng Microsoft
nhanvien@example.com

Bạn chưa tham gia workspace nào.
Hãy liên hệ quản trị viên để được mời.

[Kiểm tra lời mời]    [Đăng xuất Plane]
```

Không liệt kê tên, số lượng, thành viên hay dự án của workspace chưa được mời. Với lời mời hợp lệ, chỉ hiện thông tin cần để quyết định tham gia. Sau khi tham gia, quyền xem dự án theo quy tắc hiện hành của Plane. Thành viên có thể thấy dự án Public trong workspace. Quyền dự án riêng do Plane kiểm tra theo vai trò hiện có. Quản trị viên cần kiểm tra dự án Public trước khi mời.

## 4. Thiết kế hệ thống và ranh giới tin cậy

```mermaid
flowchart TB
    U["Trình duyệt nhân viên"] --> CF["Cloudflare Access · ứng dụng Plane"]
    CF <-->|Đăng nhập và kiểm tra nhóm| E["Microsoft Entra ID"]
    CF -->|Tunnel hiện có| P["Proxy Plane"]
    P --> W["Giao diện web"]
    P -->|Cookie và JWT ứng dụng| A["API Django · xác thực và phân quyền"]
    P --> L["Live · cộng tác và PDF"]
    L -->|Kiểm tra phiên và quyền trang| A
    P -->|Kiểm tra quyền tải| A
    P -->|Chỉ sau khi được phép| F["Kho tệp riêng"]
    A --> D[("PostgreSQL · danh tính, phiên, lời mời, quyền")]
    A --> K["Khóa công khai của Access"]
    A -->|Sau khi ghi lời mời| Q["Hàng đợi thông báo hiện có"]
    Q --> M["Thư điện tử nếu được cấu hình"]
    O["Quản trị nội bộ qua SSH riêng"] --> C["Lệnh đối chiếu và thu hồi"]
    C --> D
```

**Ba quyết định độc lập.** Microsoft xác nhận danh tính. Cloudflare quyết định người nào được tới ứng dụng. Plane quyết định có cấp phiên và cho phép người đó xem hay sửa tài nguyên nào. Công ty có thể cấp tài khoản cho toàn bộ nhân viên mà không công khai workspace.

| Thành phần           | Chịu trách nhiệm                                               | Nếu gặp lỗi                                                                                        |
| -------------------- | -------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Entra và Access      | Đăng nhập, nhóm nhân viên, miền email và ứng dụng đích         | Không nhận danh tính thay thế. Phiên đã cấp chịu giới hạn ở mục 7.                                 |
| Proxy, web và Live   | Phân tuyến, bảo vệ tệp, hiển thị trạng thái và duy trì kết nối | Không cấp quyền từ dữ liệu trình duyệt. Không trả tệp riêng hay duy trì kết nối sau khi mất quyền. |
| Django và PostgreSQL | Xác minh, liên kết, phiên, mời, vai trò, ghi vết               | Không cấp thêm quyền khi khóa hoặc dữ liệu chưa kiểm tra được.                                     |
| Hàng đợi và SMTP     | Chỉ thông báo khi có lời mời đã ghi                            | Vẫn nhận được lời mời trong Plane. Lỗi gửi thư không làm thay đổi quyền.                           |

Dùng lại các dịch vụ hiện có cho quy mô khoảng 30 nhân viên. Không thêm máy chủ SSO riêng. PostgreSQL là nguồn quyết định về quyền trong Plane. Không dựa vào cache hay thư đã gửi để xác nhận quyền. Cổng SSH giữ ứng dụng và chính sách riêng. Xem [LLD](./2026-12-17-microsoft-sso-lld.md) để đối chiếu từng thành phần với mã nguồn.

### Quyết định kiến trúc sau rà soát

Đề xuất tách `plane.company_sso` thành ứng dụng Django trong cùng tiến trình API. Ứng dụng này quản lý liên kết danh tính và lời mời SSO bằng bảng riêng. Plane tiếp tục quản lý tài khoản, phiên, thành viên, vai trò và công việc. Cả hai dùng chung PostgreSQL để có thể ghi quyền và đóng lời mời trong một giao dịch. Không cần thêm máy chủ hay đồng bộ hai danh sách thành viên.

Giao diện gọi API riêng có phiên bản cho trạng thái phiên và lời mời SSO. Khi bật chế độ bắt buộc, khóa các luồng cấp quyền cũ theo email. Khi tắt, hành vi gốc của Plane vẫn được kiểm thử độc lập. [Bảng điểm tích hợp và điều kiện nâng cấp](./2026-12-17-microsoft-sso-review.md) ghi rõ những phần lõi vẫn phải kiểm tra khi Plane phát hành bản mới.

### 4.1. Kiểm soát ở Cloudflare và Microsoft

- Tạo chính sách Allow riêng, chỉ gắn vào ứng dụng Plane. Thay liên kết với chính sách SSH trên Plane. Giữ nguyên nội dung và liên kết chính sách SSH ở ứng dụng SSH. Không chỉnh cấu hình đăng nhập chung nếu ảnh hưởng ứng dụng khác.
- Chỉ chọn nhà cung cấp Microsoft Entra ID của đúng tổ chức. **Include** miền email công ty. **Require** đăng nhập qua Entra của tổ chức và thuộc nhóm Entra gồm toàn bộ nhân viên đủ điều kiện. Hai điều kiện bắt buộc kết hợp bằng AND. Không thêm OTP email, Bypass hoặc phương thức thay thế. Nhóm nhân viên loại trừ khách, tài khoản dịch vụ và tài khoản cá nhân. Phải đối chiếu thành viên của nhóm trước khi mở.
- Entra cung cấp địa chỉ email công ty do quản trị viên kiểm soát. Nếu tên đăng nhập Microsoft (UPN) còn ở miền cũ, cấu hình trường email riêng và thử bằng tài khoản đó. Không suy ra địa chỉ bằng cách thay đuôi. Xác minh nguồn dữ liệu, quyền sửa email và nhóm nhân viên tại Entra.
- Điều kiện mở tính năng là JWT ứng dụng thực sự chứa các trường đã ký cho mã tổ chức (`tid`), mã người dùng (`oid`) và email công ty. Xác nhận bằng mẫu đã che dữ liệu trong môi trường thử. Chọn ánh xạ trường cố định cho nhà cung cấp này. Nếu tích hợp hiện tại thiếu trường, giữ nguyên quyền hiện tại và đánh giá cấu hình Entra riêng cho Plane. Không hạ điều kiện xuống chỉ kiểm tra email.

### 4.2. Xác thực ở máy chủ

Proxy chỉ nhận lưu lượng công khai qua Tunnel. Không mở thêm cổng. API xác minh `Cf-Access-Jwt-Assertion` ở phía máy chủ, trước khi cấp phiên hoặc trả dữ liệu. Không dùng email từ trình duyệt, header email rời, URL hay nội dung biểu mẫu làm bằng chứng danh tính.

- Dùng thư viện JWT được duy trì. Chỉ nhận một xác nhận có chữ ký RS256 với khóa công khai từ địa chỉ cố định của tổ chức Cloudflare, kiểm tra `kid`, `iss` chính xác, `aud` chứa ứng dụng Plane, `type=app`, `exp`, `iat` và `nbf` nếu có. Không lấy URL khóa từ token. Từ chối token dịch vụ và danh tính thiếu `sub`.
- Lưu đệm khóa tối đa 1 giờ. Khi gặp khóa mới, tải lại có giới hạn tần suất, dùng chung giữa các yêu cầu đang chờ. Nếu không xác minh được, không cấp phiên hay trả dữ liệu. Hết hạn bộ nhớ đệm và không tải được khóa thì trả lỗi tạm thời. Không lưu JWT vào cơ sở dữ liệu, log hay bộ nhớ trình duyệt do mã Plane quản lý.
- Kiểm tra `tid` trùng tổ chức cấu hình và `oid` là UUID hợp lệ. Chuẩn hóa email theo Plane, kiểm tra cú pháp, so sánh **toàn bộ** phần miền sau dấu @. Không nhận tên miền con hay miền chỉ giống phần đuôi. Email là điều kiện và thông tin liên hệ. Cặp `(tid, oid)` mới xác định tài khoản.
- Mọi yêu cầu có quyền người dùng đều phải khớp danh tính đã ký với phiên Plane và tài khoản đang hoạt động. Không tự đổi người dùng trên một yêu cầu đọc hoặc ghi. Khi đổi tài khoản Microsoft, hủy phiên không khớp, xóa dữ liệu giao diện trong bộ nhớ và yêu cầu mở phiên mới. Không phát lại yêu cầu ghi.

## 5. Luồng kỹ thuật và giao diện API

Khi bật chế độ SSO bắt buộc, áp dụng cùng quy tắc cho giao diện, API và luồng nhận lời mời. Các đường dẫn dưới đây là hợp đồng đề xuất. Chi tiết tổ chức mã và tên lớp do người triển khai quyết định.

| Điểm vào                                                                  | Hành vi bắt buộc                                                                                                                                                                                                                                                                                                                       |
| ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET và POST /api/company-sso/v1/session/` (mới)                          | GET chỉ kiểm tra phiên đang có. POST mở phiên sau khi kiểm tra cùng nguồn và CSRF. Danh tính đến từ JWT. Trả 200 với trạng thái `waiting`, `invited` hoặc `active` và đích nội bộ đã kiểm tra. Không trả token. Không tạo tài khoản khi chỉ tải tài nguyên hoặc gọi GET.                                                               |
| `GET /api/company-sso/v1/invitations/`                                    | Chỉ trả lời mời đang chờ dành cho ID người dùng hiện tại và email đã xác minh còn khớp. Chỉ trả thông tin cần thiết để xác nhận.                                                                                                                                                                                                       |
| `POST /api/company-sso/v1/workspaces/{slug}/invitations/` và sửa, thu hồi | Chỉ Admin đang hoạt động của workspace đó. Vai trò nhận phải thuộc tập Guest 5, Member 15, Admin 20. Yêu cầu chọn rõ vai trò. Chỉ mời tài khoản SSO đã liên kết, đang hoạt động, chưa là thành viên hoạt động. Áp giới hạn tần suất và trả thông báo chung cho địa chỉ không đủ điều kiện.                                             |
| `POST /api/company-sso/v1/invitations/{id}/accept/`                       | Dùng chung kiểm tra trong giao dịch. Đường dẫn từ email chỉ mở danh sách sau khi đăng nhập. Mỗi lần xác nhận một lời mời. Khóa bản ghi, kiểm tra đúng người, workspace, vai trò đã hiển thị, người mời vẫn là Admin, lời mời chưa bị thu hồi hoặc xử lý. Nếu vai trò thay đổi, tải lại để xác nhận. Chỉ dùng vai trò lưu trên máy chủ. |
| `POST /auth/sign-out/`                                                    | Hủy phiên ứng dụng và đóng kết nối Live của phiên. Xóa dữ liệu cục bộ theo người dùng, đồng bộ giữa các tab. Hiện “Đã đăng xuất Plane” và nút “Đăng nhập bằng Microsoft”. Không tự mở lại phiên sau khi chuyển trang hoặc tải lại màn hình đăng xuất.                                                                                  |
| API dữ liệu, tải tệp, Live và xuất PDF                                    | Kiểm tra danh tính, phiên và quyền đối tượng theo từng yêu cầu. Mọi đường dẫn trực tiếp phải tuân thủ cùng quyền. Không để bộ nhớ đệm trả dữ liệu của người khác.                                                                                                                                                                      |

**Định tuyến và lỗi.** Chỉ cho phép đích tương đối cùng ứng dụng, loại đường dẫn ra ngoài, đường dẫn xác thực lặp, URL quản trị và chuỗi chuyển hướng bất hợp lệ. Kiểm tra quyền đích tại máy chủ. Nếu không có quyền, hiển thị lỗi chung và nút quay lại. Không tiết lộ sự tồn tại của tài nguyên. Liên kết trong email chỉ mở danh sách lời mời. Không chuyển tiếp tham số nhạy cảm khi điều hướng.

| Kết quả                                                  | Phản hồi                                                                                                                                                                                                                                                                  |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Phiên hết hạn, thiếu xác nhận hoặc đổi tài khoản         | 401. Chỉ tự mở lại một lần khi phiên hết hạn trong lúc đọc và máy chủ còn xác minh được cùng người. Thiếu bằng chứng về phiên trước thì chờ người dùng đăng nhập. Nếu đổi người, dừng và yêu cầu chủ động đăng nhập. Không phát lại yêu cầu ghi. Thiếu xác nhận thì dừng. |
| Không đủ điều kiện, tài khoản bị khóa, không có quyền    | 403 hoặc 404 theo quy tắc che tài nguyên. Không ghi dữ liệu nghiệp vụ.                                                                                                                                                                                                    |
| Trùng danh tính, lời mời thay đổi hoặc không còn hợp lệ  | 409. “Không thể hoàn tất. Vui lòng kiểm tra lại hoặc liên hệ quản trị viên.” Kèm mã tra cứu.                                                                                                                                                                              |
| Không thể xác minh do dịch vụ khóa hay cơ sở dữ liệu lỗi | 503. Cho phép thử lại thủ công. Không chuyển sang đăng nhập bằng mật khẩu.                                                                                                                                                                                                |

### Các luồng hiện hữu cần xử lý

- `apps/web/lib/wrappers/authentication-wrapper.tsx` và `authentication/utils/redirection_path.py` hiện có thể đưa người chưa có workspace tới onboarding hoặc tạo workspace. Chuyển họ đến màn hình chờ, tận dụng trang `/invitations`. Với người chưa có workspace, chỉ cho dùng hồ sơ cá nhân tối thiểu, trạng thái phiên, danh sách workspace rỗng, lời mời của mình và đăng xuất. Chặn tạo workspace ở API bằng quy tắc SSO và cơ chế `DISABLE_WORKSPACE_CREATION`. Giữ API quản trị hệ thống riêng.
- `apps/api/plane/app/permissions/workspace.py` cho phép cả Member trong `WorkSpaceAdminPermission`. Áp quy tắc Admin riêng cho lời mời workspace SSO, tránh đổi quyền không liên quan. Kiểm tra cả đường gửi lại, sửa, thu hồi và thao tác hàng loạt. Không cho hạ hoặc nâng quyền thành viên hiện có qua lời mời cũ.
- Khi bật SSO, bỏ qua `process_workspace_project_invitations`. Chỉ dùng API lời mời của module mới. Chặn cả đường xem và nhận lời mời gốc. Giữ quyền tự tham gia dự án theo quy tắc Plane đối với thành viên workspace đang hoạt động. Không tạo hoặc kích hoạt lại quyền workspace từ luồng dự án.
- Khi SSO bắt buộc, khóa các đường đăng ký, đăng nhập email, magic code, OAuth khác, đặt lại mật khẩu và đổi email cá nhân trên bề mặt web nhân viên, kể cả API gọi trực tiếp và luồng Spaces có thể tạo phiên người dùng. Không cấp hoặc chấp nhận token cá nhân thay cho phiên SSO trên tên miền này. Không mở đường truy cập ẩn danh mới. Xác nhận trước khi bật rằng không có tích hợp phụ thuộc các đường bị khóa.
- `authentication/middleware/session.py` và `authentication/utils/login.py` tách phiên web với phiên quản trị. Dùng `user_login(..., is_app=True)` cho web, xoay khóa khi mở phiên mới. Không đặt `ADMIN_SESSION_KEY`. Giữ kiểm tra tài khoản quản trị hệ thống và đăng nhập quản trị độc lập. Trên tên miền công khai, thao tác đặc quyền còn cần danh tính Microsoft khớp đúng quản trị viên. Giữ các API cấu hình công khai tối thiểu mà web cần để khởi động.
- Với tệp riêng, đường dẫn đến kho lưu trữ trong `apps/proxy/Caddyfile.ce` phải đi qua bước kiểm tra quyền trước khi phục vụ tệp. Chỉ phát hành quyền tải lên cho đúng người và đối tượng, kiểm tra lại khi hoàn tất. Không để người khác tải xuống bằng bản sao URL đã ký. Tách tài nguyên giao diện công khai khỏi tệp thuộc workspace. Trong bản đầu, đề xuất tắt chia sẻ công khai (`/spaces`, `/spaces/*`, `/api/public/*` và thao tác xuất bản tương ứng) trên tên miền SSO cho mọi người, kể cả quản trị viên. Người đã có quyền vẫn xem được nội dung qua giao diện Plane chính. Giữ nguyên trường Public/Secret của dự án. Nếu phát hiện nội dung đã công bố hoặc tích hợp đang dùng Spaces trước khi bật, dừng mở rộng truy cập để chủ hệ thống duyệt phương án tương thích.
- `apps/live/src/lib/auth.ts` hiện gọi lại API bằng cookie. Với SSO, Live phải chuyển xác nhận từ yêu cầu bắt tay do proxy nhận kèm cookie phiên đến API nội bộ qua kênh tin cậy. Không lấy danh tính hoặc cookie thay thế từ nội dung do client gửi. API đối chiếu từng kết nối và quyền từng trang. Dùng cùng nguyên tắc cho xuất PDF. Không miễn kiểm tra chỉ vì yêu cầu đến từ mạng nội bộ. Tác vụ máy chủ hiện có dùng xác thực dịch vụ riêng, không được mở phiên nhân viên.

## 6. Thiết kế dữ liệu và bảo toàn tài khoản

Mô hình dưới đây tóm tắt dữ liệu chính. [LLD, mục 4–6](./2026-12-17-microsoft-sso-lld.md#5-dữ-liệu-bổ-sung-và-vòng-đời-lời-mời) quy định thêm phiên bản thu hồi phiên, trạng thái và thời hạn lời mời, chỉ mục, giao dịch và cách xử lý khi có nhiều thao tác đồng thời.

Dùng lại `users`, hồ sơ `Profile`, `sessions`, `workspace_members` và `project_members`. Tạo hai bảng thuộc `company_sso`. Không thêm cột vào bảng gốc, không ghi kép lời mời, không lưu token Microsoft. Cả hai bảng được quản lý bằng migration riêng ngay cả khi tắt SSO.

| Thay đổi đề xuất                             | Kiểu và ràng buộc                                                                                              | Mục đích                                                                                                                          |
| -------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `company_sso_identities.id`                  | UUID, khóa chính                                                                                               | Định danh liên kết nội bộ                                                                                                         |
| `tenant_id`, `object_id`                     | UUID bắt buộc, duy nhất theo cặp                                                                               | Mỗi danh tính Microsoft gắn tối đa một tài khoản                                                                                  |
| `user_id`                                    | FK duy nhất tới `users.id`, bảo vệ khi xóa                                                                     | Mỗi tài khoản Plane gắn tối đa một danh tính trong bản đầu                                                                        |
| `created_at`, `last_login_at`, `disabled_at` | Thời điểm UTC, hai trường cuối cho phép trống                                                                  | Theo dõi liên kết và khóa truy cập, không xóa lịch sử                                                                             |
| `company_sso_invitations`                    | ID, người mời, người nhận, workspace hoặc dự án, vai trò, phiên bản, ngày tạo và hạn chót, trạng thái kết thúc | Người mời và người nhận tham chiếu liên kết SSO. Chính xác một phạm vi. Chỉ một lời mời đang chờ cho mỗi người trong một phạm vi. |
| Dữ liệu phiên Django                         | ID liên kết SSO, phiên bản thu hồi và hạn tuyệt đối trong phiên máy chủ                                        | Đối chiếu mỗi yêu cầu và thu hồi qua `sessions.user_id`. Không chứa JWT.                                                          |

**Lần đầu của nhân viên.** Trong một giao dịch, tìm theo cặp định danh. Nếu chưa có liên kết và email chưa được dùng, tạo User với mật khẩu không dùng được, Profile, tùy chọn mặc định và liên kết. Email doanh nghiệp chỉ đánh dấu đã xác minh khi thỏa điều kiện nguồn ở mục 4. Không có quyền staff, bot, admin, thành viên hoặc dự án. Đánh dấu hoàn thành bước khởi tạo web cho tài khoản mới, để trống workspace gần nhất. Khi hai tab đăng nhập đồng thời, dựa vào ràng buộc duy nhất và đọc lại sau xung đột. Chỉ tiếp tục nếu cùng danh tính. Lỗi giữa chừng phải hoàn tác. Cấp phiên sau khi giao dịch thành công.

**Tài khoản có sẵn.** Trước khi mở, quản trị viên đối chiếu độc lập UUID người dùng Plane và cặp định danh lấy từ thư mục Microsoft. Công cụ quản trị nội bộ có chế độ xem trước, báo xung đột và ghi vết khi xác nhận. Giữ nguyên ID, email đã đối chiếu, mật khẩu quản trị, vai trò, lịch sử và quyền cũ. Không tự liên kết bằng email, kể cả email quản trị. Trùng email nhưng khác danh tính, tài khoản bị xóa hoặc khóa đều phải dừng. Không gán lại tài khoản cũ cho người mới.

**Thay đổi hồ sơ.** Dùng tên có trong thông tin đã ký khi tạo mới, nếu thiếu thì dùng phần trước @ và cho sửa tên hiển thị. Nếu có tên Microsoft ở lần sau, cập nhật họ tên nguồn, giữ tên hiển thị đã tùy chỉnh. Nếu email đổi mà cặp định danh giữ nguyên, dừng mở phiên, thu hồi phiên cũ và yêu cầu quản trị viên đối chiếu trước khi cập nhật email. Hủy hiệu lực lời mời chờ của liên kết cũ, không đổi quyền đã có. Nếu công ty cấp lại email cho người khác, quản trị viên phải xác minh và giải phóng địa chỉ khỏi tài khoản đã khóa. Người mới nhận ID mới và chưa có quyền. Không đồng bộ bằng tác vụ nền.

**Lời mời workspace.** Lời mời Plane cũ không có hiệu lực khi SSO bắt buộc. Kiểm kê và xử lý trước khi mở, không tự chuyển bằng email. Lúc chấp nhận, tạo hoặc kích hoạt đúng một bản ghi thành viên và xử lý lời mời trong cùng giao dịch. Xóa bộ nhớ đệm liên quan sau commit. Hai tab cùng nhận không tạo bản ghi thứ hai. Plane dùng `is_active=False` cho cả người tự rời và người bị gỡ. Khi mất quyền, vô hiệu hóa các lời mời workspace và dự án còn tồn của người đó trong workspace. Chỉ lời mời mới do Admin cấp sau thời điểm mất quyền, được người nhận xác nhận, mới kích hoạt lại bản ghi thành viên với vai trò mới. Áp dụng cùng quy tắc cho bản ghi cũ không rõ lý do mất quyền, không tự kích hoạt khi chuyển đổi dữ liệu. Nếu tài khoản hoặc liên kết SSO bị khóa thì không cho mời hoặc nhận. Không khôi phục quyền dự án cũ chỉ vì được mời lại.

**Lời mời dự án.** Giữ quyền quản lý của Admin dự án. Khi gửi, xem hoặc nhận, yêu cầu người nhận có tư cách thành viên đang hoạt động trong đúng workspace. Khi nhận, kiểm tra lại quyền quản trị dự án của người mời, ID, email và vai trò như với lời mời workspace. Nếu vẫn cần lời mời cũ, quản trị viên phải mời lại bằng SSO. Chỉ thay đổi quyền thành viên dự án. Giữ quy tắc tự tham gia dự án Public và quyền quản trị viên dự án thêm trực tiếp người đã thuộc workspace. Nếu đã cấp quyền qua hai cách này, đóng lời mời dự án còn chờ. Không gửi được thư thì người nhận vẫn có thể xác nhận lời mời dự án trong Plane.

## 7. Phiên, thu hồi quyền và khôi phục

- Hạn tuyệt đối của phiên web bằng thời điểm sớm hơn giữa hạn JWT và 24 giờ từ lúc mở phiên. Hoạt động liên tục không kéo dài hạn này. Mỗi yêu cầu đọc lại trạng thái tài khoản và liên kết. Cookie phiên cần Secure, HttpOnly, SameSite phù hợp với điều hướng đăng nhập. Giữ kiểm tra nguồn cho yêu cầu ghi và không bỏ CSRF của luồng mở phiên.
- Đăng xuất Plane chỉ đóng phiên web tương ứng. Duy trì trạng thái đã đăng xuất cho đến khi người dùng bấm đăng nhập lại. Trình duyệt có thể vẫn còn phiên Microsoft hoặc Cloudflare. Cảnh báo người dùng máy chung đóng phiên trình duyệt riêng tư. Không tự gọi đăng xuất toàn tổ chức Cloudflare vì có thể ảnh hưởng ứng dụng khác.
- Khi nhân viên nghỉ việc, quản trị viên khóa liên kết SSO tại Plane, xóa mọi phiên của người đó, khóa tài khoản Microsoft và thu hồi phiên Access. Cung cấp lệnh quản trị nội bộ cho thao tác tại Plane, kiểm tra theo cặp định danh, có xem trước và ghi vết. Khóa có hiệu lực với yêu cầu tiếp theo sau khi ghi thành công. Live kiểm tra lại phiên, danh tính và quyền trang tối đa mỗi 60 giây, đóng khi mất quyền, hết hạn hoặc không xác minh được. Chỉ khóa Microsoft không bảo đảm thu hồi ngay phiên Access đang còn hạn. Giữ công việc và lịch sử tác giả. Ngừng gửi thư và thông báo công việc cho tài khoản đã khóa. Tác vụ đang chờ phải kiểm tra lại trước lúc gửi.
- Ghi sự kiện tạo, liên kết, từ chối, đăng nhập, đăng xuất, mời, nhận lời mời, khóa và mở lại. Ghi thời gian UTC, ID nội bộ khi biết, người thao tác, kết quả, mã lý do và mã tra cứu. Dùng kênh nhật ký hạn chế quyền và thời hạn lưu hiện hành. Không ghi mật khẩu, cookie, JWT, liên kết mời, nội dung công việc hay email đầy đủ.
- Cấu hình có hai trạng thái rõ ràng, tắt và bắt buộc SSO. Trên môi trường doanh nghiệp phải khai báo chế độ rõ ràng. Khi thiếu chế độ hoặc bật mà thiếu cấu hình thì từ chối truy cập và báo lỗi vận hành. Không âm thầm trở về đăng nhập cũ. Migration chỉ bổ sung, không sửa hàng loạt người dùng. Dùng quy trình migration và tệp khóa của kho mã.
- Trước khi mở rộng quyền, thử trong môi trường cô lập với tài khoản quản trị và nhân viên, kiểm tra đường cứu hộ quản trị nội bộ qua SSH hiện có, đối chiếu danh tính, danh sách ứng dụng và nhóm nhân viên. Chỉ mở chính sách nhân viên sau khi cơ chế bắt buộc đã có hiệu lực và kiểm tra phiên cũ. Kích hoạt và mọi thay đổi quyền mạng cần được duyệt riêng. Kiểm tra các thành viên dự án còn hoạt động nhưng thiếu quyền workspace, lời mời cũ, tác vụ đang chờ và email trùng sau chuẩn hóa. Nếu chưa xử lý xong, dừng mở rộng quyền. Không tự sửa dữ liệu cũ.
- Nếu có sự cố, giới hạn lại **riêng Plane** cho quản trị viên trước, thu hồi phiên Access của ứng dụng và các phiên Plane bị ảnh hưởng, đóng Live, thu hồi lời mời SSO còn chờ, dừng tác vụ gửi liên quan, xác nhận nhân viên không còn truy cập rồi mới tắt SSO hoặc quay lại bản cũ. Giữ bảng liên kết, thành viên, công việc và lịch sử. Kiểm tra đăng nhập quản trị, SSH, cây và loại công việc. Không tự động phục hồi toàn bộ cơ sở dữ liệu.

## 8. Tiêu chí nghiệm thu

| Mã  | Tình huống                                                                                                                                     | Kết quả phải quan sát được                                                                                                                                        |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 01  | Nhân viên đúng nhóm và miền, có hoặc chưa có phiên Microsoft, có cả trường hợp UPN khác email                                                  | Đăng nhập đúng tài khoản, không hỏi mật khẩu Plane. Hai tab đồng thời chỉ tạo một người dùng và một liên kết.                                                     |
| 02  | Nhân viên mới chưa có lời mời, mở trực tiếp tên workspace hoặc đường dẫn dự án Public                                                          | Chỉ thấy màn hình chờ. Chưa là thành viên ở đâu, không lộ danh sách, dữ liệu hay tệp, không tự tạo workspace qua UI hay API.                                      |
| 03  | Quản trị viên mời, người nhận để sau rồi chấp nhận một trong hai lời mời, kể cả khi SMTP tắt                                                   | Chỉ vào workspace đã chọn theo đúng vai trò, lời mời còn lại vẫn chờ. Tải lại không làm đổi quyền.                                                                |
| 04  | Thành viên thường gửi lời mời, mời trước khi có tài khoản, lời mời cũ, sai người, bị thu hồi, thay vai trò hoặc chỉ có lời mời dự án           | Không tạo hay khôi phục quyền trái quy tắc. Xác nhận lại nếu vai trò thay đổi. Thử cả link, API danh sách và hai tab cùng nhận.                                   |
| 05  | Tài khoản quản trị cũ, chuyển người dùng trong cùng trình duyệt, email đổi hoặc được tái cấp                                                   | Giữ ID và quyền đúng người. Không vào phiên cũ, không tự liên kết, không cấp phiên quản trị bằng cookie web.                                                      |
| 06  | Khách, sai tổ chức, sai nhóm, miền gần giống, OTP email, JWT thiếu trường, giả mạo, hết hạn, sai ứng dụng, khóa thay đổi hoặc dịch vụ khóa lỗi | Từ chối trước khi ghi dữ liệu nếu không hợp lệ. Khóa mới hợp lệ hoạt động sau khi làm mới. Lỗi dịch vụ không mở đường đăng nhập khác.                             |
| 07  | Đăng xuất, khóa liên kết, đình chỉ thành viên hoặc hết hạn khi đang sửa trang                                                                  | Phiên bị thu hồi không dùng lại được. Đình chỉ theo workspace chỉ mất quyền tương ứng. Live đóng trong giới hạn mục 7. Không tự đăng nhập lại ngay sau đăng xuất. |
| 08  | Gọi trực tiếp luồng đăng nhập cũ, tạo token, mở URL ngoài, tải tệp, dùng Live hoặc xuất PDF                                                    | Không vượt phạm vi quyền. Người có quyền vẫn thao tác bình thường, phiên quản trị tách biệt.                                                                      |
| 09  | Cả người có và chưa có quyền mở Spaces, API công khai hoặc dùng lại URL tải xuống của người khác                                               | Không trả nội dung từ kênh chia sẻ đã tắt. Tệp riêng chỉ tải được khi quyền hiện tại cho phép.                                                                    |
| 10  | Người đã rời hoặc bị gỡ đăng nhập lại, thử lời mời cũ rồi nhận lời mời mới từ Admin                                                            | Chỉ lời mời mới có hiệu lực. Không khôi phục dự án cũ. Admin dự án không thể cấp quyền workspace.                                                                 |
| 11  | Mở thử rồi quay lại cấu hình trước                                                                                                             | Quyền SSH không đổi. Tài khoản, thành viên, cây công việc, loại công việc và dữ liệu cũ được bảo toàn. Không có bí mật trong log.                                 |
| 12  | Nâng cấp Plane khi module tắt và khi bắt buộc SSO                                                                                              | Không mất lịch sử migration. Không dùng nhầm API mới của Plane. Đối chiếu quyền trên bản cài mới, bản đã có cây công việc và bản quay lui.                        |
| 13  | Đổi tài khoản ở hai tab, một tab đang ngoại tuyến                                                                                              | Không hiển thị, gửi lại hoặc lưu hộ dữ liệu của người cũ dưới danh tính mới. Mở lạnh, lưu, tải lại và xuất PDF có ảnh đúng quyền.                                 |
| 14  | Gỡ hoặc hạ quyền đồng thời với lưu tùy chọn, tạo dự án, nhận lời mời hay gửi thư                                                               | Không ghi đè vai trò, kích hoạt lại quyền hoặc gửi thông tin khi không còn quyền. Không đọc được dự án chỉ vì còn hàng thành viên cũ.                             |

**Người triển khai tự quyết** thư viện tương thích, cách trình bày theo bộ giao diện sẵn có và tên cụ thể trong mã, miễn giữ hợp đồng và các ràng buộc của LLD. Các thông báo mới cần có bản dịch theo quy ước kho mã.

**Trạng thái xác minh.** Đã đối chiếu mã nguồn và cấu trúc quyền hiện tại. Chưa kiểm chứng các trường trong JWT thật, nhóm Entra, việc gửi thư hay thời gian thu hồi trên môi trường chạy. Đây là điều kiện cần kiểm tra khi được duyệt thử nghiệm. Bản đặc tả không cấp phép triển khai.

## Tài liệu đối chiếu

- [Plane và SSO của bản Business](https://docs.plane.so/authentication/sso)
- [Cloudflare Access và Microsoft Entra ID, trường email, UPN và Object ID](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/entra-id/)
- [Quy tắc Include và Require](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/)
- [Dữ liệu trong JWT của ứng dụng](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/) và [cách xác minh tại máy chủ](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/)
- [Thời hạn và đăng xuất phiên Cloudflare](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/)
- [Định danh người dùng và tổ chức trong Microsoft Entra ID](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference)
