# Microsoft SSO · Thiết kế chi tiết (LLD)

**Chờ duyệt · 17/12/2026** · [Đặc tả và thiết kế hệ thống](./2026-12-17-microsoft-sso-design.md) · [Đối chiếu hai bản fork](./2026-12-17-microsoft-sso-forks.md) · [Báo cáo rà soát](./2026-12-17-microsoft-sso-review.md)

Tài liệu này mô tả các thành phần, dữ liệu và hành vi đề xuất cho phương án B. Mã nền là `bc2bcda`. Tên lớp có thể đổi. Quyền vào workspace chỉ xuất hiện sau khi có lời mời hợp lệ của quản trị viên và người nhận đồng ý. Không có thao tác ghi quyền thành viên trong luồng đăng nhập.

## 1. Thành phần và hợp đồng nội bộ

Đăng ký `apps/api/plane/company_sso/` thành ứng dụng Django riêng, có URL, tác vụ Celery, model, migration và kiểm thử riêng. Đăng ký ở cả hai chế độ để đồ thị migration không tùy thuộc biến môi trường. Giữ nguyên ứng dụng `plane.db` và các bảng gốc. Module gọi Plane qua lớp kết nối nhỏ. Không thêm dịch vụ mạng hay cơ sở dữ liệu.

| Thành phần đề xuất        | Đầu vào → đầu ra                                                         | Điểm kết nối và giới hạn                                                                                                                                                                         |
| ------------------------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `AccessVerifier.verify`   | Một JWT ứng dụng → `VerifiedPrincipal` hoặc lỗi có mã                    | Dùng chung cho mở phiên và kiểm tra yêu cầu. Chỉ đọc cấu hình tin cậy và khóa công khai. Không gọi Microsoft Graph.                                                                              |
| `IdentityService.resolve` | Principal đã kiểm tra → ID liên kết, user, cờ tạo mới                    | Chỉ endpoint mở phiên được tạo mới. Dùng giao dịch ở mục 4. Không tham chiếu lời mời để cấp quyền.                                                                                               |
| `SessionGuard.require`    | Principal, phiên Django, loại đường dẫn → user đã đối chiếu hoặc từ chối | Trong `settings/common.py`, đặt sau AuthenticationMiddleware, trước xử lý nghiệp vụ và bộ nhớ đệm trả kết quả. Dùng `process_view` và khóa gồm mẫu URL đã phân giải, phương thức và view/action. |
| `AccessState.read`        | User và đường dẫn đề nghị → trạng thái, đích                             | Dùng quyền hiện thời trong PostgreSQL. Dùng chung cho phiên mới và tải lại. Không trả tên workspace ngoài quyền.                                                                                 |
| `InvitationService`       | Người thao tác, phạm vi, ID lời mời và phiên bản → kết quả xác nhận      | Các view trong `company_sso` dùng chung dịch vụ. Khóa các luồng mời cũ khi bật. Giữ kiểm tra quyền trên từng đối tượng.                                                                          |
| `SessionRevoker`          | ID liên kết, lý do, người thao tác → số phiên bị thu hồi                 | Lệnh quản trị Django nội bộ. Không có endpoint công khai để liên kết hoặc mở khóa tài khoản.                                                                                                     |
| Web                       | Trạng thái → đăng nhập, chờ, lời mời hoặc workspace                      | `apps/web/lib/wrappers/authentication-wrapper.tsx`, trang `/invitations`, `apps/web/store/user/index.ts` và giao diện mời. Cùng quy tắc với `authentication/utils/redirection_path.py`.          |
| Live và proxy             | Cookie phiên cùng xác nhận đã ký → quyết định của API                    | `apps/live/src/lib/auth.ts`, `services/user.service.ts`, bộ xử lý PDF, `apps/proxy/Caddyfile.ce` và cấu hình tương ứng đang vận hành. Không lấy ID người dùng làm bằng chứng từ client.          |

### Phân loại yêu cầu khi bật SSO

| Nhóm                                                                    | Điều kiện                                                                                                                                                                                                                                                          |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Tài nguyên giao diện tĩnh và kiểm tra sức khỏe nội bộ                   | Chỉ đường dẫn xác định trước, không trả dữ liệu người dùng. Điểm kiểm tra nội bộ không công khai qua Tunnel.                                                                                                                                                       |
| Cấu hình khởi động tối thiểu, lấy CSRF, mở phiên                        | JWT hợp lệ. Chỉ POST mở phiên được tạo tài khoản. Chế độ SSO do máy chủ quyết định.                                                                                                                                                                                |
| Chưa tham gia workspace                                                 | Phiên đã đối chiếu. Chỉ đọc hồ sơ và cài đặt tối thiểu của mình, danh sách workspace rỗng, xem và nhận lời mời workspace của mình, đăng xuất. Từ chối các điểm vào khác theo mặc định.                                                                             |
| Có membership                                                           | Phiên đã đối chiếu, kiểm tra quyền workspace, dự án và đối tượng cho từng yêu cầu. Có quyền ở A vẫn không mở được B.                                                                                                                                               |
| Quản trị hệ thống                                                       | Tách route quản trị, cookie `admin-session-id` và dấu `ADMIN_SESSION_KEY`. Đăng nhập quản trị công khai cần principal liên kết trước với đúng InstanceAdmin và bước đăng nhập quản trị hiện hành. Kiểm tra khớp cả khi mở và dùng phiên. Chặn tự đăng ký quản trị. |
| Dịch vụ nội bộ                                                          | Chỉ thao tác dịch vụ hiện đã xác thực riêng và chỉ qua kênh nội bộ. Không giả lập người dùng. Không miễn kiểm tra bằng header do client gửi.                                                                                                                       |
| Phương thức đăng nhập khác, Spaces, token cá nhân, đường chưa phân loại | Chặn trên tên miền SSO. Chỉ cho đi tiếp khi đã phân loại và có kiểm thử quyền.                                                                                                                                                                                     |

Bộ chọn cookie trong `authentication/middleware/session.py` phải đồng nhất với phân loại quản trị. Dùng tiền tố chính xác `/api/instances/` cho nhánh cookie quản trị, tách API cấu hình khởi động chỉ đọc. Tránh nhận diện quản trị chỉ vì một phần đường dẫn có chuỗi `instances`. Phiên web không bao giờ có cờ quản trị.

Phân loại cookie ở đầu yêu cầu rồi kiểm tra lại view thực tế trước khi cấp quyền. Không dùng riêng tên URL. Ví dụ đăng nhập và đăng ký quản trị cùng mang tên `instance-admin-sign-in`, nhưng phải cho phép đăng nhập có điều kiện và chặn đăng ký. Đối chiếu cả HTTP HEAD, OPTIONS, view hàm, view lớp và action DRF. Từ chối route chưa phân loại. Kiểm tra trước khi lấy dữ liệu cache. Buộc đọc quyền từ cơ sở dữ liệu chính, kể cả với view thông thường dùng bản sao đọc.

Chặn đọc hoặc ghi lời mời gốc qua web, API v1, mã mời cũ và các tác vụ tự nhận. Ngoại lệ riêng cho thao tác tự gia nhập dự án hợp lệ bằng `project_ids` theo mục 6. Lệnh nội bộ `reactivate_workspace_member` không được kích hoạt lại quyền theo email khi bật SSO. Chỉ cho đóng lời mời cũ qua công cụ quản trị nội bộ có xem trước và ghi vết.

## 2. Giao thức tin cậy

| Cấu hình đề xuất                          | Kiểm tra bắt buộc                                                                                                                                                                                                                                                 |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SSO_MODE`                                | `off` giữ hành vi CE, `required` bắt buộc SSO. Cấu hình phát hành công ty phải khai báo rõ và kiểm tra chế độ kỳ vọng ở proxy, API, Live và worker. Thiếu, sai hoặc không đồng nhất thì không mở lưu lượng. Tắt phải thực hiện trong điều kiện quay lui ở đặc tả. |
| `ACCESS_ISSUER`, `ACCESS_AUD`, `WEB_URL`  | Một URL tổ chức HTTPS cố định, đúng mã ứng dụng Plane, đúng nguồn web công khai. Không dùng mã ứng dụng SSH.                                                                                                                                                      |
| `ENTRA_TENANT_ID`, `COMPANY_EMAIL_DOMAIN` | UUID tổ chức và tên miền chính xác, không có ký tự đại diện. Chỉ một nhà cung cấp Entra đã giới hạn tổ chức cho ứng dụng này.                                                                                                                                     |
| `ACCESS_TID_PATH`, `ACCESS_OID_PATH`      | Hai đường dẫn khác nhau tới trường đã ký trong phần `custom`, xác định từ JWT ứng dụng thật. Cấu hình tĩnh từ máy chủ, chỉ duyệt khóa đối tượng. Không tìm đệ quy, không đoán trường khi thiếu.                                                                   |

1. Cloudflare kiểm tra miền email, phương thức Microsoft và nhóm nhân viên. Không chuyển toàn bộ danh sách nhóm vào Plane. Đối chiếu cấu hình này với nhóm thử có cả tài khoản được phép và bị từ chối trước khi mở. API không nhìn thấy mọi thay đổi ở Entra ngay lập tức.
2. Chỉ nhận một `Cf-Access-Jwt-Assertion`. Thư viện JWT kiểm tra RS256, `kid`, chữ ký, `iss`, `aud`, `type=app`, `sub` không rỗng, `iat`, `exp` và `nbf` nếu có. Không chấp nhận token đã hết hạn. Đồng bộ đồng hồ máy chủ. Không cho `iat` muộn hơn đồng hồ quá 60 giây.
3. Đọc khóa từ `{ACCESS_ISSUER}/cdn-cgi/access/certs` qua HTTPS, không chuyển hướng. Cache khóa công khai theo issuer và kid tối đa 1 giờ. Khi gặp kid mới, mỗi tiến trình chỉ thực hiện một lần tải đồng thời cho issuer, cách nhau ít nhất 30 giây, giới hạn 3 giây mỗi lần. Chấp nhận các khóa còn hiệu lực trong tập khóa nhận được. Kid không có sau lần tải thành công trả 401. Không còn khóa dùng được và nguồn khóa lỗi trả 503. Không cần gọi ra ngoài trên mỗi lần tải danh sách công việc.
4. Trích hai UUID và trường `email` do Entra quản lý. Chuẩn hóa email theo `User.save`, xác thực cú pháp, kiểm tra miền đầy đủ. `VerifiedPrincipal = {tenant_id, object_id, email, display_name?, expires_at}`. Không cho thay `oid` bằng `sub`, UPN hoặc email. Thiếu mã do trường bị lược bỏ cũng từ chối. Không chuyển JWT xuống JavaScript.
5. Khi bật SSO, các yêu cầu mang phiên được kiểm tra trên cơ sở dữ liệu chính trước khi vào view. So sánh user đã xác thực, liên kết, cặp UUID, email, trạng thái hoạt động và hạn phiên. Không cho quyết định từ bộ nhớ đệm thay thế kiểm tra quyền. Phản hồi cá nhân dùng `Cache-Control: private, no-store`.

## 3. Mở phiên và điều hướng

```mermaid
sequenceDiagram
    participant W as Trình duyệt
    participant C as Cloudflare Access
    participant E as Microsoft Entra
    participant A as API Plane
    participant D as PostgreSQL
    W->>C: Mở Plane
    opt Cần xác thực
        C->>E: Đăng nhập tổ chức
        E-->>C: Danh tính và nhóm
    end
    alt Không đủ điều kiện
        C-->>W: Từ chối trước khi vào Plane
    else Đủ điều kiện
        C-->>W: Tải giao diện qua proxy
        W->>C: GET CSRF rồi POST mở phiên
        C->>A: Gắn JWT ứng dụng cho mỗi yêu cầu
        A->>A: Kiểm tra JWT, nguồn và CSRF
        A->>D: Tìm hoặc tạo tài khoản và liên kết
        D-->>A: ID người dùng ổn định
        A->>D: Lưu phiên và đọc quyền hiện có
        A-->>W: Cookie phiên và trạng thái điều hướng
    end
```

Web gọi `GET /api/company-sso/v1/session/` trước mọi yêu cầu dữ liệu khác. Nếu có phiên, trả cùng trạng thái và đích như POST. GET không cấp phiên, tạo tài khoản hay gia hạn. Nếu chưa có cookie, trả 401 `NO_SESSION` khi JWT hợp lệ. Dùng cờ đã đăng xuất hoặc đổi danh tính được đồng bộ giữa các tab để chặn tự mở. Ghi nhớ tại trình duyệt rằng thiết bị đã có phiên, không dùng cờ này để cấp quyền. Khi có cờ hoặc tab đang giữ dữ liệu cũ mà GET trả `NO_SESSION`, không tự POST. Xóa ngữ cảnh cũ, yêu cầu bấm đăng nhập. Chỉ máy chủ được xác nhận người dùng cũ khớp người hiện tại, dựa trên phiên đọc được từ kho Django và liên kết đã kiểm tra. Trường hợp còn phiên trong kho nhưng đã tới hạn SSO, chỉ trả `SESSION_EXPIRED` có thể thử lại khi đã xác minh cùng người. POST mở lại phải kiểm tra lại dưới khóa. Nếu bản ghi đã biến mất, dừng và yêu cầu thao tác chủ động. Không dùng ID do web tự khai. Nếu khác người, xử lý như `IDENTITY_CHANGED` trước khi hiển thị dữ liệu. Khi vào lần đầu và chưa chủ động đăng xuất, dùng `GET /auth/get-csrf-token/` lấy `csrf_token`, gửi `X-CSRFToken` cùng cookie trong POST cùng nguồn. POST có `intent` thuộc `initial`, `resume` hoặc `interactive` tương ứng lần đầu, thử lại sau hết hạn hoặc người dùng bấm nút. `resume` buộc kiểm tra phiên trước. Intent chỉ diễn đạt thao tác, không chứng minh danh tính. Xác thực CSRF thực sự trên máy chủ kể cả khi người gọi chưa đăng nhập. Không dựa riêng vào xác thực phiên DRF. Lấy lại mã sau khi Django xoay CSRF.

**Ví dụ hợp đồng mới** cho `POST /api/company-sso/v1/session/`. Không nhận email, vai trò, nhóm hay ID người dùng từ trình duyệt.

```json
{ "intent": "initial", "next_path": "/" }
```

```json
{ "state": "waiting", "redirect_to": "/invitations" }
```

| Quy tắc xét theo thứ tự              | Trạng thái và hành động                                                                                                                                                         |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Đã chủ động đăng xuất                | Web dừng trên trang đã đăng xuất. Chỉ mở lại khi người dùng chọn đăng nhập.                                                                                                     |
| Có ít nhất một workspace hoạt động   | `active`. Ưu tiên đích được phép, kể cả liên kết xem lời mời đúng người. Nếu không có đích, chọn workspace lần gần nhất còn quyền, rồi workspace cũ nhất theo `created_at, id`. |
| Chưa có workspace, có lời mời hợp lệ | `invited`. Mở `/invitations` với đúng các lời mời của mình. Không tự nhận.                                                                                                      |
| Còn lại                              | `waiting`. Cũng mở `/invitations`, hiển thị trạng thái trống và nút kiểm tra lại.                                                                                               |

Chỉ dùng đường dẫn tương đối nội bộ đã chuẩn hóa và kiểm tra quyền. Đích ngoài ứng dụng hoặc mang tham số bí mật bị loại. Đích không có quyền trả lỗi chung. Sau khi mất workspace cuối, bỏ dữ liệu cũ và quay lại `invited` hoặc `waiting`, không đi vào luồng tạo workspace. Danh sách và số đếm cùng dùng `InvitationService`. Không dùng số lời mời theo email từ `UserMeSettingsSerializer`, kể cả khi đã ở workspace khác. Ẩn số đếm đó trong phản hồi chế độ bắt buộc.

Bộ điều phối phiên của web xử lý 401 trước logic chuyển trang mặc định của `services/api.service.ts`. Gộp yêu cầu đồng thời, chỉ một lần thử lại với `SESSION_EXPIRED` khi đọc. Không gửi lại lệnh ghi. Sau đổi người, đăng xuất hoặc phản hồi không xác minh được, khóa giao diện, hủy dữ liệu trong bộ nhớ và ngừng kết nối lại. Thông báo các tab bằng tín hiệu đổi phiên, không truyền cookie hay token. Chỉ mở lại khi người dùng chủ động chọn đăng nhập. Nếu Access trả HTML thay vì JSON, không coi là đăng nhập thành công, hiển thị nút đăng nhập cấp trang. Kiểm tra lại quyền sau khi tab lấy lại tiêu điểm hoặc có mạng.

## 4. Giao dịch tài khoản và phiên

**T1 · Xác định người dùng.** Kiểm tra phiên không khớp trước mọi thao tác tạo hoặc cập nhật. Tìm và khóa liên kết theo cặp UUID rồi khóa người dùng khi đã có liên kết. Nếu chưa có, kiểm tra email chuẩn hóa trên toàn bộ người dùng, kể cả tài khoản đang bị khóa. Không có tài khoản trùng mới được tạo User, Profile và liên kết trong một giao dịch. Dùng mật khẩu không sử dụng được, email đã xác minh theo mục 2, hồ sơ đã hoàn thành khởi tạo web, chưa có workspace gần nhất. Không gọi `post_user_auth_workflow` để nhận lời mời. Chỉ đồng bộ họ tên tùy chọn ngoài giao dịch sau khi đã có liên kết, chỉ ghi các cột họ tên. Không lấy ảnh từ URL bên ngoài.

| Kết quả                                     | Hành vi                                                                                                                                                    |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Đúng liên kết, tài khoản và email           | Giữ ID, quyền, dữ liệu và tên hiển thị đã tùy chỉnh.                                                                                                       |
| Chưa có liên kết, email đã thuộc người dùng | Dừng với `LINK_REQUIRED`. Chỉ công cụ quản trị nội bộ có thể liên kết.                                                                                     |
| Liên kết đã tồn tại, email thay đổi         | Ghi trạng thái khóa chờ đối chiếu, thu hồi phiên và lời mời cũ trong giao dịch riêng có commit trước khi trả lỗi. Chỉ xử lý nếu hai UUID đã xác minh khớp. |
| User hoặc liên kết bị vô hiệu hóa, bot      | Từ chối. Đăng nhập không tự mở khóa.                                                                                                                       |
| Hai yêu cầu tạo đồng thời                   | Khi xung đột duy nhất, thoát giao dịch thất bại và đọc lại một lần. Chỉ tiếp tục khi cả hai UUID và email khớp. Lỗi khác hoàn tác.                         |

**T2 · Mở phiên.** Sau khi T1 hoàn tất, khóa lại liên kết và user, kiểm tra còn quyền. Tạo phiên web qua `user_login(is_app=True)`, lưu ID liên kết, phiên bản thu hồi và thời điểm hết hạn tuyệt đối. Lưu bằng kho phiên Django hiện có trước khi trả cookie. Nếu T2 thất bại, không trả phiên. Tài khoản T1 vẫn ở trạng thái hợp lệ để thử lại. Có phiên đúng người còn hiệu lực thì đọc trạng thái hiện thời, không gia hạn. Có phiên khác người thì hủy phiên và trả 401 `IDENTITY_CHANGED`, không đổi người âm thầm.

**T3 · Thu hồi.** Khóa liên kết, tăng `session_version`, đặt `disabled_at`, vô hiệu hóa lời mời đã gửi và đã nhận còn chờ và xóa các phiên theo `sessions.user_id` trong cùng giao dịch. Phiên ghi lại muộn vẫn bị loại vì sai phiên bản. Mở khóa là thao tác quản trị có ghi vết sau đối chiếu, tăng phiên bản lần nữa. Không khôi phục phiên hay lời mời cũ. Đăng xuất thông thường chỉ xóa phiên web hiện tại và không tăng phiên bản toàn tài khoản.

**Liên kết quản trị viên cũ.** Lệnh quản trị nhận UUID người dùng Plane, tenant và object ID đã xác minh độc lập. Xem trước cho biết `new`, `unchanged` hoặc `conflict`. Khi xác nhận phải kiểm tra lại đúng dữ liệu đã xem trước dưới khóa. Cùng bộ ba là thao tác lặp an toàn. Xung đột bất kỳ hủy giao dịch. Không có thao tác chuyển liên kết từ người này sang người khác. Chỉ cho khôi phục nội bộ qua kênh quản trị hiện hữu, không thêm URL bỏ qua đăng nhập.

**Đổi email và cấp lại email.** Nếu cùng cặp định danh, quản trị viên xác nhận địa chỉ mới còn trống, thu hồi phiên và lời mời, cập nhật địa chỉ rồi mở khóa. Nếu người mới nhận lại email cũ, dừng ở `LINK_REQUIRED`. Đề xuất cho quản trị viên đối chiếu riêng và thay địa chỉ của người đã khóa bằng định danh email duy nhất thuộc miền dành riêng `.invalid`, cấm gửi thư. Giữ ID và lịch sử cũ. Không tự chuyển quyền hay liên kết. Chỉ sau đó, người mới đăng nhập với object ID mới, tạo tài khoản khác không có workspace. Kiểm tra lại dưới khóa, hủy nếu trùng người thứ ba hoặc dữ liệu đã đổi. Không tự động thực hiện khi đăng nhập.

## 5. Dữ liệu bổ sung và vòng đời lời mời

Các trường dưới đây bổ sung cho [mô hình dữ liệu ở mục 6](./2026-12-17-microsoft-sso-design.md#6-thiết-kế-dữ-liệu-và-bảo-toàn-tài-khoản). Không chạy migration ở bước duyệt thiết kế.

| Bảng                      | Ràng buộc và chỉ mục đề xuất                                                                                                                                                                                                                                                                     |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `company_sso_identities`  | UUID PK, UNIQUE `(tenant_id, object_id)`, UNIQUE FK `user_id` với PROTECT. `session_version` bigint dương mặc định 1. Ba trường xác định liên kết bất biến sau tạo. Không có đường cập nhật chúng trong API hoặc admin.                                                                          |
| `sessions`                | Dùng kho phiên sẵn có và chỉ mục `user_id`. Thêm vào dữ liệu phiên `sso_identity_id`, `sso_version`, `sso_deadline` dạng giây UTC. Phiên web cũ thiếu trường bị hủy khi bật bắt buộc.                                                                                                            |
| `company_sso_invitations` | UUID PK, `inviter_id` và `invitee_id` là FK tới liên kết SSO, `workspace_id` hoặc `project_id` là FK tới Plane. CHECK đúng một FK phạm vi khác NULL. Với dự án, lấy workspace từ dự án và đối chiếu slug. Xóa cứng phạm vi xóa lời mời liên quan. Xóa mềm hoặc lưu trữ làm lời mời mất hiệu lực. |
| Trạng thái lời mời        | `role` thuộc 5, 15, 20, `revision` dương mặc định 1, `created_at`, `expires_at` bắt buộc theo UTC. `closed_at` và `close_reason` cùng trống hoặc cùng có giá trị. Lý do gồm đã dùng, thu hồi, hết hạn, đã có quyền. Hạn phải sau lúc tạo. FK hai bên mời bảo vệ khi xóa.                         |
| Chỉ mục                   | Hai UNIQUE có điều kiện cho `(workspace_id, invitee_id)` hoặc `(project_id, invitee_id)` khi phạm vi tương ứng có giá trị và `closed_at IS NULL`. Chỉ mục `(invitee_id, expires_at)` trên hàng chưa đóng. Không dùng đồng hồ trong điều kiện chỉ mục.                                            |
| Hai bảng thành viên       | Dùng lại UNIQUE hiện có trên phạm vi và người dùng khi `deleted_at IS NULL`. Bản ghi không hoạt động được dùng lại khi đủ điều kiện. Không thay đổi cấu trúc quyền sẵn có.                                                                                                                       |

Đề xuất **7 ngày kể từ lúc tạo** theo UTC. Mọi lần liệt kê, đếm, sửa và nhận đều kiểm tra tài khoản và liên kết hai bên, email công ty hiện hành, phạm vi, quyền quản trị người mời, `closed_at IS NULL` và `expires_at > now`. Không lưu bản sao email để phân quyền. Thay email, gỡ hoặc hạ quyền người mời khiến họ mất quyền mời thì đóng lời mời liên quan ngay trong giao dịch. Không tự hồi sinh khi họ được cấp quyền lại.

```text
Đang chờ ── xác nhận thành công ──► Đã dùng
         ├─ quản trị viên thu hồi ─► Đã thu hồi
         ├─ đã được cấp quyền khác ─► Đã có quyền
         └─ đến hạn              ─► Hết hạn
```

- **Để sau** không ghi dữ liệu. Đổi vai trò tăng revision và giữ nguyên hạn. Mời lại đóng lời mời trước, tạo ID mới. Xóa mềm hoặc lưu trữ phạm vi đóng mọi lời mời đang chờ để khi phục hồi không tự cấp lại.
- Quyền và trạng thái đã dùng ghi cùng giao dịch. Hết hạn có hiệu lực khi đọc. Khóa và đóng hàng đã hết hạn trước khi tạo lời mời thay thế. Không phụ thuộc tác vụ định kỳ.
- Thư chỉ thông báo và dẫn tới `/invitations` sau đăng nhập. Không có mã mời, email hay quyền trong URL. Không dùng trường `token` hoặc serializer của Plane. Sau commit, giao cho worker ID lời mời và `session_version` của người nhận đã đọc dưới khóa lúc ghi lời mời. Không gửi địa chỉ hay nội dung thư qua hàng đợi. Lỗi hàng đợi hoặc SMTP không đảo ngược giao dịch, không báo thư đã gửi. Nhận lời mời trong ứng dụng luôn hoạt động.
- Mọi thư chứa thông tin dự án, kể cả thông báo công việc gốc, phải kiểm tra lại trên DB chính ngay trước khi giao SMTP. Đối chiếu ID người nhận, phiên bản thu hồi khi xếp hàng, địa chỉ đã xác minh và quyền trên đối tượng. Hủy tác vụ cũ khi thu hồi quyền, thay địa chỉ hoặc thiếu bằng chứng. Không phát lại lúc mở khóa. Nếu một loại thư chưa có kiểm tra này, tắt riêng loại đó ở chế độ bắt buộc. Thư đã giao cho dịch vụ ngoài không thể thu hồi bằng Plane.

## 6. Hợp đồng lời mời và tranh chấp

Tiền tố mới `/api/company-sso/v1/`. Phạm vi bằng `workspaces/{slug}/` hoặc `workspaces/{slug}/projects/{project_id}/`. Đăng ký riêng, không ghi đè các URL Plane. Các endpoint này không phục vụ khi tắt SSO. Mọi thao tác ghi SSO kiểm tra Origin và CSRF cùng nguồn.

| Tác vụ                | Yêu cầu                                                                                                        | Kết quả                                                                                                                                                                 |
| --------------------- | -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Mời                   | POST `{phạm_vi}invitations/`, mảng `emails` với từng `email` và `role` nguyên. Kiểm tra toàn bộ trước khi ghi. | 201 với ID, revision và hạn dùng. Giao dịch toàn bộ hoặc không ghi. Không tiết lộ lý do từng địa chỉ bị từ chối cho người không có quyền.                               |
| Xem của tôi           | GET `invitations/`                                                                                             | 200, chỉ lời mời đủ điều kiện của mình. Gồm ID, tên workspace và dự án nếu có, tên người mời, vai trò, revision và hạn. Chưa thuộc workspace sẽ không có lời mời dự án. |
| Sửa vai trò workspace | PATCH `{phạm_vi}invitations/{id}/` gửi role và revision hiện có                                                | 200 với revision mới. Với dự án, thu hồi và mời lại thay vì thêm đường sửa mới.                                                                                         |
| Thu hồi               | DELETE `{phạm_vi}invitations/{id}/`                                                                            | 204 khi đã đóng. Không xóa thành viên đã nhận trước đó.                                                                                                                 |
| Nhận từ danh sách     | POST `invitations/{id}/accept/`                                                                                | 204. Đọc phạm vi từ lời mời, chỉ nhận một ID mỗi lần, xác minh người nhận qua phiên. Tải lại trạng thái và chuyển tới phạm vi vừa nhận nếu còn quyền.                   |
| Quản lý lời mời       | GET `{phạm_vi}invitations/`                                                                                    | 200 với các lời mời trong đúng phạm vi quản trị. Không dùng danh sách lời mời gốc.                                                                                      |

**Quyền dự án được giữ riêng.** POST danh sách dự án với `project_ids` hiện dùng để tự tham gia theo quyền Plane. Giữ nguyên đường đó và không dùng nó để xác nhận lời mời. Giữ thao tác thêm hoặc kích hoạt lại thành viên dự án trực tiếp qua `ProjectMemberViewSet.create` nếu người thao tác đủ quyền theo Plane và người được thêm đang là thành viên hoạt động **của đúng workspace**. Kiểm tra lại dưới khóa, giữ các giới hạn vai trò hiện có, đóng mọi lời mời dự án tương ứng khi đã cấp quyền. Cả hai luồng đều không được tạo hay kích hoạt thành viên workspace.

Ví dụ thân yêu cầu xác nhận cho ID trên đường dẫn.

```json
{ "revision": 2 }
```

```mermaid
sequenceDiagram
    participant M as Quản trị viên
    participant A as API Plane
    participant D as PostgreSQL
    participant N as Nhân viên
    M->>A: Mời tài khoản đã đăng nhập
    A->>D: Kiểm tra quyền và ghi lời mời
    A-->>M: Xác nhận đã tạo
    N->>A: Xem lời mời của tôi
    A-->>N: Tên workspace, vai trò, hạn và phiên bản
    N->>A: Xác nhận một ID và phiên bản
    A->>D: Khóa, kiểm tra lại và cập nhật trong giao dịch
    alt Thành công
        D-->>A: Quyền đã ghi và lời mời đã dùng
        A-->>N: 204, tải lại workspace
    else Không còn hợp lệ
        D-->>A: Không phát sinh quyền
        A-->>N: Từ chối hoặc yêu cầu xem lại
    end
```

**Quy tắc giao dịch.** Đọc trước để tìm các ID cần khóa, không dùng lần đọc đó để cấp quyền. Các thao tác cạnh tranh lấy khóa theo cùng thứ tự trên những bản ghi liên quan, trong mỗi nhóm sắp theo UUID. Thứ tự là liên kết SSO, user, workspace, dự án nếu có, thành viên workspace, thành viên dự án, lời mời workspace rồi lời mời dự án. Các luồng đổi vai trò, gỡ thành viên, thu hồi và nhận lời mời phải dùng chung quy tắc. Khóa workspace giúp tuần tự hóa lúc chưa có hàng thành viên. Giao dịch ngắn, không gọi mạng. Tác vụ khóa tài khoản vô hiệu hóa cả lời mời đi do người này phát hành để tránh khôi phục chúng khi mở khóa. Khi xung đột khóa, hủy và yêu cầu đọc lại.

Dưới khóa, đọc lại trạng thái của hai người, quyền mời hiện tại, phạm vi, email, người nhận, phiên bản và hạn. Chỉ lấy vai trò đã hiển thị từ bản ghi. Với lời mời dự án, áp dụng lại các giới hạn vai trò của `ProjectMemberViewSet.create` kể cả khi vai trò workspace đã thay đổi. Nếu đã là thành viên hoạt động thì đóng lời mời thừa, giữ nguyên quyền. Nếu thành viên cũ không hoạt động, chỉ dùng lời mời mới sau lần gỡ. Lời mời dự án tuyệt đối không thêm người vào workspace. Ghi quyền và đánh dấu đã dùng trong một commit. Sau commit xóa cache thành viên, danh sách, cài đặt và lời mời. Hai lần nhận cùng lúc chỉ một lần có thể ghi. Lần còn lại tải lại, không nâng quyền.

**Đường ghi quyền khác.** Lúc tạo dự án và gán trưởng dự án, kiểm tra lại người tạo và người được gán trong đúng workspace dưới khóa. Khi thay đổi thiết lập hiển thị, chỉ cập nhật các cột thiết lập trên hàng còn hoạt động. Không lưu toàn bộ bản ghi đã đọc trước đó. Khi nhận lại workspace, nếu còn quyền dự án hoạt động từ lần tham gia trước, dừng cấp quyền, báo quản trị viên đối chiếu và xử lý riêng. Mọi đường đọc, kể cả Live và tệp, phải kiểm tra đồng thời đúng workspace và quyền đối tượng. Không lấy quyền ở workspace khác làm căn cứ.

## 7. Các thao tác ngoài trang đăng nhập

- **Live.** Lúc bắt tay, lấy cookie phiên web và JWT từ yêu cầu HTTP tin cậy. Không dùng cookie hoặc user ID do nội dung WebSocket cung cấp để chọn người dùng. Chuyển thông tin xác thực trong bộ nhớ tới API theo kênh nội bộ khi gọi `currentUser` và `getPageAccess`. Gắn ID từ API vào kết nối. API nội bộ trả `user_id`, `project_id`, `read_only` và `effective_until` (giây UTC, lấy mốc sớm nhất giữa JWT và phiên) cho Live khi kiểm tra quyền trang. Không cho client truyền các giá trị này để cấp quyền. Hẹn đóng ở hạn đó. Chuyển ngữ cảnh xác thực theo từng kết nối tới dịch vụ đọc, lưu nội dung, ảnh và thuộc tính trang. Không dùng phiên của người mở đầu tiên cho những người khác. Không tự đổi sang người khác khi một lượt lưu bị từ chối. Kiểm tra lại quyền ít nhất mỗi 60 giây kể cả khi không có sửa đổi. Nếu không còn quyền đọc hoặc API không xác nhận được, đóng kết nối. Nếu mất quyền ghi, ngừng nhận sửa đổi và buộc kết nối lại. Không ghi thông tin xác thực vào dữ liệu tài liệu hoặc log.
- **PDF và tệp riêng.** Cùng điều kiện với API xem đối tượng. Proxy xác thực yêu cầu tải trước khi chuyển tới kho riêng. API phân giải khóa tệp thành tài nguyên và kiểm tra quyền sở hữu hoặc quyền đọc đối tượng, kể cả với URL ký sẵn. Chặn đường tải trực tiếp bỏ qua kiểm tra. Tải lên cần quyền ghi, giới hạn tệp và kiểm tra lại khi hoàn tất. Ảnh nội bộ của PDF đi qua API tải theo ID tài nguyên có kiểm tra quyền của người xuất. Không chỉ dựa vào URL đã ký. Chỉ gửi cookie phiên và JWT cho API cố định, không chuyển tới kho, URL ngoài hoặc điểm chuyển hướng. Không cache dùng chung phản hồi cá nhân.
- **Bộ nhớ trình soạn thảo.** Phân tách dữ liệu IndexedDB theo người dùng Plane, workspace và tài liệu. Không đọc cache cũ chỉ có docId. Chỉ khôi phục sau khi xác nhận đúng tài khoản, phiên và quyền trang. Hủy provider, ngắt đồng bộ và chặn hiển thị khi đổi phiên. Tab ngoại tuyến phải xác minh lại trước khi hiển thị cache sau khi mở lại hoặc đồng bộ bản nháp. Không chuyển dữ liệu chưa gửi sang người khác. Không hứa xóa từ xa nội dung đã tải trên thiết bị mất mạng.
- **Đăng xuất.** POST cùng nguồn, hủy phiên hiện tại, xóa dữ liệu người dùng trong bộ nhớ, thông báo tất cả tab cùng trình duyệt và đóng socket. Cờ đã đăng xuất chỉ phục vụ giao diện, không cấp quyền. Nếu yêu cầu thất bại, khóa giao diện cục bộ, thông báo chưa xác nhận đăng xuất phía máy chủ và cho phép thử lại. Không gọi đăng xuất toàn bộ Cloudflare.
- **Nghỉ việc.** Sau khi khóa liên kết tại Plane, yêu cầu mới bị từ chối từ lần kiểm tra tiếp theo. Giao dịch ghi quyền phải kiểm tra lại dưới khóa. Thu hồi cả quyền Microsoft và phiên Access trong quy trình vận hành. Không cam kết phát hiện tức thời nếu chỉ khóa ở Microsoft. Dữ liệu đã tải về máy người dùng nằm ngoài phạm vi thu hồi.

## 8. Lỗi, kiểm thử và vận hành

Phản hồi lỗi dùng `{code, request_id}` và thông báo bản địa hóa tương ứng. Nhật ký hạn chế quyền giữ chi tiết kỹ thuật. Lỗi từ Cloudflare trước API có thể dùng trang riêng của nhà cung cấp.

| Mã HTTP  | Mã ứng dụng tiêu biểu                                                    | Quy tắc xử lý                                                                                                         |
| -------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| 400      | `INVALID_REQUEST`                                                        | Sửa dữ liệu, không tự phát lại.                                                                                       |
| 401      | `NO_SESSION`, `SESSION_EXPIRED`, `IDENTITY_CHANGED`, `INVALID_ASSERTION` | Xóa phiên không còn phù hợp. `NO_SESSION` theo quy tắc vào lần đầu. Chỉ tự xác thực lại cho phiên hết hạn theo mục 3. |
| 403, 404 | `ACCESS_DENIED`, `NOT_FOUND`                                             | Ẩn thông tin đối tượng khi không có quyền. Không hiển thị danh sách người dùng.                                       |
| 409      | `LINK_REQUIRED`, `INVITE_CHANGED`, `INVITE_UNAVAILABLE`                  | Liên hệ quản trị viên hoặc tải lại để xác nhận. Không tiết lộ liên kết của người khác.                                |
| 429      | `RATE_LIMITED`                                                           | Dùng giới hạn tần suất của Plane và thời gian chờ do máy chủ trả về.                                                  |
| 503      | `IDENTITY_UNAVAILABLE`                                                   | Dừng mở phiên, giữ trạng thái an toàn và cho thử lại thủ công.                                                        |

### Kiểm thử đối chiếu với mục 8 của đặc tả

| Nhóm           | Kiểm thử bắt buộc và bằng chứng cần có                                                                                                                                                                                                                                                                                                                             |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 01, 05, 06     | Unit với khóa kiểm thử cục bộ và JWT tổng hợp. Đổi kid, bỏ trường custom, khác tenant, email đổi chủ, hết hạn, sai audience. Kiểm tra không có người dùng hay liên kết thừa. Xác minh nhóm và UPN ở môi trường thử bằng tài khoản đại diện, không lưu token.                                                                                                       |
| 02, 03, 04, 10 | Kiểm thử API bằng PostgreSQL thật và các kết nối độc lập. Hai tab cùng nhận, thu hồi đồng thời, hạ quyền người mời, sửa revision, thời điểm đúng hạn, lỗi giữa ghi thành viên và đóng lời mời. Kiểm tra số hàng và vai trò sau commit hoặc rollback. Thử nhận dự án không SMTP, thêm thành viên trực tiếp trong và ngoài workspace, kiểm tra lời mời thừa bị đóng. |
| 07, 08, 09     | Kiểm thử trình duyệt và Live với hai danh tính, nhiều tab và máy dùng chung. Đo thời gian từ thu hồi đến đóng socket. Xác minh gọi trực tiếp API quản trị, Spaces, tải tệp, PDF và URL ký sẵn không vượt quyền.                                                                                                                                                    |
| 11, 12         | Chạy migration thật trên PostgreSQL tách biệt theo ma trận trong báo cáo rà soát. Diễn tập trên dữ liệu thử đã ẩn danh, so sánh ID, quyền và cây trước sau chuyển đổi. Kiểm tra quản trị, SSH và trạng thái tắt SSO. Không mở lại đăng nhập cũ trong khi chính sách nhân viên còn hiệu lực.                                                                        |
| 13             | Hai tab và hai danh tính, có tab ngoại tuyến. Khi mất cookie A và Access chuyển sang B, tab cũ có mạng trở lại phải chờ xác nhận đăng nhập, không tự mở B. Gửi nhiều yêu cầu hết phiên, kiểm tra không tự gửi lại thao tác ghi. Đọc và lưu trang chưa cache, xuất PDF có ảnh riêng, thử khi phiên Plane hết trước JWT.                                             |
| 14             | Cùng lúc gửi thư, lưu thiết lập, tạo dự án, nhận lời mời và thu hồi. Kiểm tra lỗi dữ liệu thành viên cũ, lệnh kích hoạt lại theo email và hộp thư được cấp lại.                                                                                                                                                                                                    |

Theo dõi số phiên mở thành công, từ chối theo nhóm mã lỗi, tải khóa lỗi, xung đột liên kết và độ trễ đóng Live. Dùng mã yêu cầu để đối chiếu sự cố, không đưa email hoặc ID người dùng vào nhãn thống kê. Không chấp nhận mở rộng quyền nếu chưa xác minh được trường định danh, chính sách nhân viên, tài khoản quản trị cũ và kênh khôi phục.

**Giới hạn của tài liệu.** Đây là hợp đồng đề xuất để duyệt trước khi lập kế hoạch. Tên trường tùy chỉnh thực tế, tư cách thành viên nhóm, việc gửi thư, cấu hình proxy đang chạy và độ trễ thu hồi vẫn phải được xác minh ở môi trường thử.
