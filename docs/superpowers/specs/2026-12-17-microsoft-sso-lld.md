# Microsoft SSO · Thiết kế chi tiết (LLD)

**Chờ duyệt · 17/12/2026** · [Đặc tả và thiết kế hệ thống](./2026-12-17-microsoft-sso-design.md) · [Đối chiếu hai bản fork](./2026-12-17-microsoft-sso-forks.md)

Tài liệu này mô tả các thành phần, dữ liệu và hành vi đề xuất cho phương án B. Mã nền là `bc2bcda`. Tên lớp có thể đổi. Quyền vào workspace chỉ xuất hiện sau khi có lời mời hợp lệ của quản trị viên và người nhận đồng ý. Không có thao tác ghi quyền thành viên trong luồng đăng nhập.

## 1. Thành phần và hợp đồng nội bộ

Gom phần mới vào `apps/api/plane/authentication/sso/`. Giữ model và migration trong ứng dụng Django `db` đang quản lý người dùng và lời mời. Không thêm dịch vụ mạng, cơ sở dữ liệu hoặc hệ thống hàng đợi mới.

| Thành phần đề xuất        | Đầu vào → đầu ra                                                         | Điểm kết nối và giới hạn                                                                                                                                                                |
| ------------------------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `AccessVerifier.verify`   | Một JWT ứng dụng → `VerifiedPrincipal` hoặc lỗi có mã                    | Dùng chung cho mở phiên và kiểm tra yêu cầu. Chỉ đọc cấu hình tin cậy và khóa công khai. Không gọi Microsoft Graph.                                                                     |
| `IdentityService.resolve` | Principal đã kiểm tra → ID liên kết, user, cờ tạo mới                    | Chỉ endpoint mở phiên được tạo mới. Dùng giao dịch ở mục 4. Không tham chiếu lời mời để cấp quyền.                                                                                      |
| `SessionGuard.require`    | Principal, phiên Django, loại đường dẫn → user đã đối chiếu hoặc từ chối | Trong `settings/common.py`, đặt sau AuthenticationMiddleware, trước xử lý nghiệp vụ và bộ nhớ đệm trả kết quả. Dùng tên route đã phân giải và phương thức để phân loại.                 |
| `AccessState.read`        | User và đường dẫn đề nghị → trạng thái, đích                             | Dùng quyền hiện thời trong PostgreSQL. Dùng chung cho phiên mới và tải lại. Không trả tên workspace ngoài quyền.                                                                        |
| `InvitationService`       | Người thao tác, phạm vi, ID lời mời và phiên bản → kết quả xác nhận      | Các view lời mời trong `app/views/workspace/invite.py` và `app/views/project/invite.py` gọi cùng dịch vụ. Giữ kiểm tra quyền trên từng đối tượng.                                       |
| `SessionRevoker`          | ID liên kết, lý do, người thao tác → số phiên bị thu hồi                 | Lệnh quản trị Django nội bộ. Không có endpoint công khai để liên kết hoặc mở khóa tài khoản.                                                                                            |
| Web                       | Trạng thái → đăng nhập, chờ, lời mời hoặc workspace                      | `apps/web/lib/wrappers/authentication-wrapper.tsx`, trang `/invitations`, `apps/web/store/user/index.ts` và giao diện mời. Cùng quy tắc với `authentication/utils/redirection_path.py`. |
| Live và proxy             | Cookie phiên cùng xác nhận đã ký → quyết định của API                    | `apps/live/src/lib/auth.ts`, `services/user.service.ts`, bộ xử lý PDF, `apps/proxy/Caddyfile.ce` và cấu hình tương ứng đang vận hành. Không lấy ID người dùng làm bằng chứng từ client. |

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

## 2. Giao thức tin cậy

| Cấu hình đề xuất                          | Kiểm tra bắt buộc                                                                                                                                                                               |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SSO_MODE`                                | `off` khi chưa cấu hình. `required` bật bắt buộc. Giá trị khác hoặc thiếu thành phần trong chế độ bắt buộc làm kiểm tra sẵn sàng thất bại. Không tự hạ chế độ.                                  |
| `ACCESS_ISSUER`, `ACCESS_AUD`, `WEB_URL`  | Một URL tổ chức HTTPS cố định, đúng mã ứng dụng Plane, đúng nguồn web công khai. Không dùng mã ứng dụng SSH.                                                                                    |
| `ENTRA_TENANT_ID`, `COMPANY_EMAIL_DOMAIN` | UUID tổ chức và tên miền chính xác, không có ký tự đại diện. Chỉ một nhà cung cấp Entra đã giới hạn tổ chức cho ứng dụng này.                                                                   |
| `ACCESS_TID_PATH`, `ACCESS_OID_PATH`      | Hai đường dẫn khác nhau tới trường đã ký trong phần `custom`, xác định từ JWT ứng dụng thật. Cấu hình tĩnh từ máy chủ, chỉ duyệt khóa đối tượng. Không tìm đệ quy, không đoán trường khi thiếu. |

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

Web kiểm tra phiên hiện có trước. Nếu chưa có phiên và chưa chủ động đăng xuất, dùng `GET /auth/get-csrf-token/` lấy `csrf_token`, gửi `X-CSRFToken` cùng cookie trong POST cùng nguồn. Xác thực CSRF thực sự trên máy chủ kể cả khi người gọi chưa đăng nhập. Không dựa riêng vào xác thực phiên DRF. Lấy lại mã sau khi Django xoay CSRF.

**Ví dụ hợp đồng mới** cho `POST /auth/microsoft/session/`. Không nhận email, vai trò, nhóm hay ID người dùng từ trình duyệt.

```json
{ "next_path": "/" }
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

Chỉ chấp nhận đường dẫn nội bộ đã chuẩn hóa và thuộc danh sách route web được phép. Xác nhận quyền trên đích. Không chuyển tiếp tham số chứa bí mật sang URL khác. Đường dẫn không hợp lệ quay về đích an toàn, đường dẫn thiếu quyền báo lỗi chung. Khi nhận 401 từ yêu cầu đọc, cho phép mở lại tối đa một lần cho cùng lượt điều hướng, trừ trường hợp đổi danh tính hoặc đã đăng xuất. Không tự gửi lại yêu cầu ghi. Nếu Access chuyển tới trang HTML thay vì JSON, thực hiện điều hướng cấp trang để đăng nhập lại theo cùng giới hạn.

## 4. Giao dịch tài khoản và phiên

**T1 · Xác định người dùng.** Tìm và khóa liên kết theo cặp UUID rồi khóa người dùng khi đã có liên kết. Nếu chưa có, kiểm tra email chuẩn hóa trên toàn bộ người dùng, kể cả tài khoản đang bị khóa. Không có tài khoản trùng mới được tạo User, Profile và liên kết trong một giao dịch. Dùng mật khẩu không sử dụng được, email đã xác minh theo mục 2, hồ sơ đã hoàn thành khởi tạo web, chưa có workspace gần nhất. Không gọi `post_user_auth_workflow` để nhận lời mời. Chỉ đồng bộ họ tên tùy chọn ngoài giao dịch sau khi đã có liên kết. Không lấy ảnh từ URL bên ngoài.

| Kết quả                                     | Hành vi                                                                                                                                                    |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Đúng liên kết, tài khoản và email           | Giữ ID, quyền, dữ liệu và tên hiển thị đã tùy chỉnh.                                                                                                       |
| Chưa có liên kết, email đã thuộc người dùng | Dừng với `LINK_REQUIRED`. Chỉ công cụ quản trị nội bộ có thể liên kết.                                                                                     |
| Liên kết đã tồn tại, email thay đổi         | Ghi trạng thái khóa chờ đối chiếu, thu hồi phiên và lời mời cũ trong giao dịch riêng có commit trước khi trả lỗi. Chỉ xử lý nếu hai UUID đã xác minh khớp. |
| User hoặc liên kết bị vô hiệu hóa, bot      | Từ chối. Đăng nhập không tự mở khóa.                                                                                                                       |
| Hai yêu cầu tạo đồng thời                   | Khi xung đột duy nhất, thoát giao dịch thất bại và đọc lại một lần. Chỉ tiếp tục khi cả hai UUID và email khớp. Lỗi khác hoàn tác.                         |

**T2 · Mở phiên.** Sau khi T1 hoàn tất, khóa lại liên kết và user, kiểm tra còn quyền. Tạo phiên web qua `user_login(is_app=True)`, lưu ID liên kết, phiên bản thu hồi và thời điểm hết hạn tuyệt đối. Lưu bằng kho phiên Django hiện có trước khi trả cookie. Nếu T2 thất bại, không trả phiên. Tài khoản T1 vẫn ở trạng thái hợp lệ để thử lại. Có phiên đúng người còn hiệu lực thì đọc trạng thái hiện thời, không gia hạn. Có phiên khác người thì hủy phiên và trả 401 `IDENTITY_CHANGED`, không đổi người âm thầm.

**T3 · Thu hồi.** Khóa liên kết, tăng `session_version`, đặt `disabled_at`, vô hiệu hóa lời mời đến còn chờ và xóa các phiên theo `sessions.user_id` trong cùng giao dịch. Phiên ghi lại muộn vẫn bị loại vì sai phiên bản. Mở khóa là thao tác quản trị có ghi vết sau đối chiếu, tăng phiên bản lần nữa. Không khôi phục phiên hay lời mời cũ. Đăng xuất thông thường chỉ xóa phiên web hiện tại và không tăng phiên bản toàn tài khoản.

**Liên kết quản trị viên cũ.** Lệnh quản trị nhận UUID người dùng Plane, tenant và object ID đã xác minh độc lập. Xem trước cho biết `new`, `unchanged` hoặc `conflict`. Khi xác nhận phải kiểm tra lại đúng dữ liệu đã xem trước dưới khóa. Cùng bộ ba là thao tác lặp an toàn. Xung đột bất kỳ hủy giao dịch. Không có thao tác chuyển liên kết từ người này sang người khác. Chỉ cho khôi phục nội bộ qua kênh quản trị hiện hữu, không thêm URL bỏ qua đăng nhập.

## 5. Dữ liệu bổ sung và vòng đời lời mời

Các trường dưới đây bổ sung cho [mô hình dữ liệu ở mục 6](./2026-12-17-microsoft-sso-design.md#6-thiết-kế-dữ-liệu-và-bảo-toàn-tài-khoản). Không chạy migration ở bước duyệt thiết kế.

| Bảng                                                 | Ràng buộc và chỉ mục đề xuất                                                                                                                                                                                                                                                                                              |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sso_identities`                                     | UUID PK, UNIQUE `(tenant_id, object_id)`, UNIQUE FK `user_id` với PROTECT. `session_version` bigint dương mặc định 1. Ba trường xác định liên kết bất biến sau tạo. Không có đường cập nhật chúng trong API hoặc admin.                                                                                                   |
| `sessions`                                           | Dùng kho phiên sẵn có và chỉ mục `user_id`. Thêm vào dữ liệu phiên `sso_identity_id`, `sso_version`, `sso_deadline` dạng giây UTC. Phiên web cũ thiếu trường bị hủy khi bật bắt buộc.                                                                                                                                     |
| `workspace_member_invites`, `project_member_invites` | Thêm FK `invitee_user_id`, `expires_at`, `revoked_at`, `consumed_at` dạng thời điểm UTC và `revision` số nguyên dương mặc định 1. Các trường ngoài revision cho phép trống để giữ dữ liệu cũ. Tạo chỉ mục tra cứu theo `(invitee_user_id, expires_at)` cho hàng chưa xóa.                                                 |
| Hai bảng lời mời                                     | Mỗi phạm vi và người nhận chỉ có một lời mời SSO chưa kết thúc. UNIQUE có điều kiện trên `(workspace_id, invitee_user_id)` hoặc `(project_id, invitee_user_id)` khi ID có giá trị, chưa xóa, chưa thu hồi và chưa dùng. Giữ ràng buộc workspace và email hiện tại. Không dùng thời gian hiện tại trong điều kiện chỉ mục. |
| Hai bảng thành viên                                  | Dùng lại UNIQUE hiện có trên phạm vi và người dùng khi `deleted_at IS NULL`. Bản ghi không hoạt động được dùng lại khi đủ điều kiện. Không thay đổi cấu trúc quyền sẵn có.                                                                                                                                                |

Đề xuất **7 ngày kể từ lúc gửi** theo đồng hồ UTC. Lời mời đủ điều kiện phải còn tồn tại, đúng người nhận và email, chưa được xử lý, chưa bị thu hồi, chưa dùng, có `expires_at > now`, người mời còn quyền. Bản ghi thiếu người nhận hoặc hạn dùng không hợp lệ khi bật SSO. Hiển thị cho quản trị viên để thu hồi và mời lại. Không tự gán ID theo email trong migration.

```text
Đang chờ ── xác nhận thành công ──► Đã dùng
         ├─ quản trị viên thu hồi ─► Đã thu hồi
         └─ đến hạn              ─► Hết hạn
```

- **Để sau** không sửa trạng thái. Đổi vai trò tăng revision, giữ nguyên hạn. Việc thay đổi người nhận hoặc gửi lại yêu cầu kết thúc bản cũ rồi tạo ID và mã mời mới. Mã cũ không còn hiệu lực.
- **Đã dùng** ghi `accepted=true`, `responded_at=consumed_at=now`. **Đã thu hồi** ghi `revoked_at`. **Hết hạn** được tính khi đọc, không phụ thuộc tác vụ nền. Mọi lần kết thúc ghi xóa mềm để giải phóng khóa duy nhất của Plane, riêng hàng đã hết hạn hoặc thiếu trường được khóa và đóng chậm nhất trước khi tạo lời mời thay thế. Giữ lịch sử kiểm toán. Dùng cùng giao dịch với thao tác gỡ thành viên để vô hiệu hóa lời mời chưa dùng.
- Khi tạo bản ghi, đặt giá trị giữ chỗ không thể dùng làm mã trong `token`. Tác vụ hậu commit chỉ nhận loại và ID lời mời. Worker kiểm tra lại trạng thái rồi sinh mã ngẫu nhiên 32 byte, lưu giá trị băm có tiền tố phiên bản vào `token` dưới khóa. Chỉ mã gốc được so sánh qua hàm băm với thời gian cố định. Worker không tạo mã thứ hai cho cùng ID đã có giá trị băm. Nếu gửi thư lỗi, nhân viên vẫn nhận từ danh sách. Nếu cần gửi lại, quản trị viên phát hành lời mời mới.
- Sửa nhánh SSO của `workspace_invitation_task.py`, `project_invitation_task.py` và serializer tương ứng. Không đưa mã vào tham số Celery, trường `message`, log, URL truy vấn hoặc phản hồi danh sách. Thư mang mã trong phần sau dấu #. Web đọc một lần, bỏ khỏi thanh địa chỉ và chỉ gửi trong thân POST. Nếu mất mã sau chuyển hướng đăng nhập, dùng danh sách của tài khoản đã xác minh. Không hiển thị liên kết được dựng từ giá trị băm. Trước khi quay về mã cũ phải đóng mọi lời mời SSO đang chờ và dừng tác vụ gửi liên quan để mã cũ không diễn giải nhầm.

## 6. Hợp đồng lời mời và tranh chấp

Dùng các URL hiện có cùng một đường nhận lời mời dự án mới, áp dụng hợp đồng dưới đây trong chế độ bắt buộc. Phần đầu API là `/api/`. Phạm vi workspace là `workspaces/{slug}/`, dự án là `workspaces/{slug}/projects/{project_id}/`. Tên trong ngoặc nhọn đại diện tham số.

| Tác vụ                        | Yêu cầu                                                                                                                     | Kết quả                                                                                                                                   |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Mời                           | POST `{phạm_vi}invitations/`, mảng `emails` với từng `email` và `role` nguyên. Kiểm tra toàn bộ trước khi ghi.              | 201 với ID, revision và hạn dùng. Giao dịch toàn bộ hoặc không ghi. Không tiết lộ lý do từng địa chỉ bị từ chối cho người không có quyền. |
| Xem của tôi                   | GET `users/me/workspaces/invitations/`                                                                                      | 200, chỉ các lời mời hợp lệ của mình. Từng dòng có ID, tên và slug workspace, tên người mời, role, revision, expires_at.                  |
| Sửa vai trò workspace         | PATCH `{phạm_vi}invitations/{id}/` gửi role và revision hiện có                                                             | 200 với revision mới. Với dự án, thu hồi và mời lại thay vì thêm đường sửa mới.                                                           |
| Thu hồi                       | DELETE `{phạm_vi}invitations/{id}/`                                                                                         | 204 khi đã đóng. Không xóa thành viên đã nhận trước đó.                                                                                   |
| Nhận từ danh sách             | POST `users/me/workspaces/invitations/`                                                                                     | 204, sau đó cập nhật danh sách và chuyển tới workspace. Chỉ chấp nhận một ID mỗi lần.                                                     |
| Xem lời mời dự án             | GET `users/me/workspaces/{slug}/projects/invitations/`                                                                      | 200 với lời mời đúng tài khoản, đúng workspace còn quyền, thêm tên và ID dự án. Dùng cùng bộ lọc trạng thái với workspace.                |
| Nhận dự án từ danh sách (mới) | POST `users/me/workspaces/{slug}/projects/invitations/{id}/accept/` gửi `revision`                                          | 204. Dùng cùng giao dịch xác nhận với liên kết, thay mã thư bằng kiểm tra phiên SSO, ID người nhận và email đã xác minh. Không cần SMTP.  |
| Nhận qua liên kết             | GET xem trước rồi POST `workspaces/{slug}/invitations/{id}/join/` hoặc `workspaces/{slug}/projects/{project_id}/join/{id}/` | GET không thay đổi trạng thái. POST cần `accepted=true`, revision và mã gốc bên cạnh phiên đúng người. Trả 204 khi thành công.            |

**Quyền dự án được giữ riêng.** POST danh sách dự án với `project_ids` hiện dùng để tự tham gia theo quyền Plane. Giữ nguyên đường đó và không dùng nó để xác nhận lời mời. Giữ thao tác thêm hoặc kích hoạt lại thành viên dự án trực tiếp qua `ProjectMemberViewSet.create` nếu người thao tác đủ quyền theo Plane và người được thêm đang là thành viên hoạt động **của đúng workspace**. Kiểm tra lại dưới khóa, giữ các giới hạn vai trò hiện có, đóng mọi lời mời dự án tương ứng khi đã cấp quyền. Cả hai luồng đều không được tạo hay kích hoạt thành viên workspace.

Ví dụ xác nhận workspace trong danh sách, dùng ID minh họa.

```json
{ "invitations": ["27d8af62-e897-4ca4-9678-15e86cb63a5b"], "revision": 2 }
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

Dưới khóa, đọc lại trạng thái của hai người, quyền mời hiện tại, phạm vi, email, người nhận, phiên bản, hạn và mã nếu đi từ liên kết. Chỉ lấy vai trò đã hiển thị từ bản ghi. Với lời mời dự án, áp dụng lại các giới hạn vai trò của `ProjectMemberViewSet.create` kể cả khi vai trò workspace đã thay đổi. Nếu đã là thành viên hoạt động thì đóng lời mời thừa, giữ nguyên quyền. Nếu thành viên cũ không hoạt động, chỉ dùng lời mời mới sau lần gỡ. Lời mời dự án tuyệt đối không thêm người vào workspace. Ghi quyền và đánh dấu đã dùng trong một commit. Sau commit xóa cache thành viên, danh sách, cài đặt và lời mời. Hai lần nhận cùng lúc chỉ một lần có thể ghi. Lần còn lại tải lại, không trả lại token hay nâng quyền.

## 7. Các thao tác ngoài trang đăng nhập

- **Live.** Lúc bắt tay, lấy cookie phiên web và JWT từ yêu cầu HTTP tin cậy. Không dùng cookie hoặc user ID do nội dung WebSocket cung cấp để chọn người dùng. Chuyển thông tin xác thực trong bộ nhớ tới API theo kênh nội bộ khi gọi `currentUser` và `getPageAccess`. Gắn ID từ API vào kết nối. Hẹn đóng ở hạn sớm nhất của JWT và phiên. Kiểm tra lại quyền ít nhất mỗi 60 giây kể cả khi không có sửa đổi. Nếu không còn quyền đọc hoặc API không xác nhận được, đóng kết nối. Nếu mất quyền ghi, ngừng nhận sửa đổi và buộc kết nối lại. Không ghi thông tin xác thực vào dữ liệu tài liệu hoặc log.
- **PDF và tệp riêng.** Cùng điều kiện với API xem đối tượng. Proxy xác thực yêu cầu tải trước khi chuyển tới kho riêng. API phân giải khóa tệp thành tài nguyên và kiểm tra quyền sở hữu hoặc quyền đọc đối tượng, kể cả với URL ký sẵn. Chặn đường tải trực tiếp bỏ qua kiểm tra. Tải lên cần quyền ghi, giới hạn tệp và kiểm tra lại khi hoàn tất. Không chuyển cookie hay JWT xuống kho lưu trữ. Không cache dùng chung phản hồi cá nhân.
- **Đăng xuất.** POST cùng nguồn, hủy phiên hiện tại, xóa dữ liệu người dùng trong bộ nhớ, thông báo tất cả tab cùng trình duyệt và đóng socket. Cờ đã đăng xuất chỉ phục vụ giao diện, không cấp quyền. Nếu yêu cầu thất bại, khóa giao diện cục bộ, thông báo chưa xác nhận đăng xuất phía máy chủ và cho phép thử lại. Không gọi đăng xuất toàn bộ Cloudflare.
- **Nghỉ việc.** Sau khi khóa liên kết tại Plane, yêu cầu mới bị từ chối từ lần kiểm tra tiếp theo. Giao dịch ghi quyền phải kiểm tra lại dưới khóa. Thu hồi cả quyền Microsoft và phiên Access trong quy trình vận hành. Không cam kết phát hiện tức thời nếu chỉ khóa ở Microsoft. Dữ liệu đã tải về máy người dùng nằm ngoài phạm vi thu hồi.

## 8. Lỗi, kiểm thử và vận hành

Phản hồi lỗi dùng `{code, request_id}` và thông báo bản địa hóa tương ứng. Nhật ký hạn chế quyền giữ chi tiết kỹ thuật. Lỗi từ Cloudflare trước API có thể dùng trang riêng của nhà cung cấp.

| Mã HTTP  | Mã ứng dụng tiêu biểu                                      | Quy tắc xử lý                                                                          |
| -------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| 400      | `INVALID_REQUEST`                                          | Sửa dữ liệu, không tự phát lại.                                                        |
| 401      | `SESSION_EXPIRED`, `IDENTITY_CHANGED`, `INVALID_ASSERTION` | Xóa phiên không còn phù hợp. Chỉ tự xác thực lại cho phiên hết hạn theo mục 3.         |
| 403, 404 | `ACCESS_DENIED`, `NOT_FOUND`                               | Ẩn thông tin đối tượng khi không có quyền. Không hiển thị danh sách người dùng.        |
| 409      | `LINK_REQUIRED`, `INVITE_CHANGED`, `INVITE_UNAVAILABLE`    | Liên hệ quản trị viên hoặc tải lại để xác nhận. Không tiết lộ liên kết của người khác. |
| 429      | `RATE_LIMITED`                                             | Dùng giới hạn tần suất của Plane và thời gian chờ do máy chủ trả về.                   |
| 503      | `IDENTITY_UNAVAILABLE`                                     | Dừng mở phiên, giữ trạng thái an toàn và cho thử lại thủ công.                         |

### Kiểm thử đối chiếu với mục 8 của đặc tả

| Nhóm           | Kiểm thử bắt buộc và bằng chứng cần có                                                                                                                                                                                                                                                                                                                             |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 01, 05, 06     | Unit với khóa kiểm thử cục bộ và JWT tổng hợp. Đổi kid, bỏ trường custom, khác tenant, email đổi chủ, hết hạn, sai audience. Kiểm tra không có người dùng hay liên kết thừa. Xác minh nhóm và UPN ở môi trường thử bằng tài khoản đại diện, không lưu token.                                                                                                       |
| 02, 03, 04, 10 | Kiểm thử API bằng PostgreSQL thật và các kết nối độc lập. Hai tab cùng nhận, thu hồi đồng thời, hạ quyền người mời, sửa revision, thời điểm đúng hạn, lỗi giữa ghi thành viên và đóng lời mời. Kiểm tra số hàng và vai trò sau commit hoặc rollback. Thử nhận dự án không SMTP, thêm thành viên trực tiếp trong và ngoài workspace, kiểm tra lời mời thừa bị đóng. |
| 07, 08, 09     | Kiểm thử trình duyệt và Live với hai danh tính, nhiều tab và máy dùng chung. Đo thời gian từ thu hồi đến đóng socket. Xác minh gọi trực tiếp API quản trị, Spaces, tải tệp, PDF và URL ký sẵn không vượt quyền.                                                                                                                                                    |
| 11             | Diễn tập trên dữ liệu thử đã ẩn danh, so sánh ID, quyền và cây trước sau chuyển đổi. Kiểm tra quản trị, SSH và trạng thái tắt SSO. Không mở lại đăng nhập cũ trong khi chính sách nhân viên còn hiệu lực.                                                                                                                                                          |

Theo dõi số phiên mở thành công, từ chối theo nhóm mã lỗi, tải khóa lỗi, xung đột liên kết và độ trễ đóng Live. Dùng mã yêu cầu để đối chiếu sự cố, không đưa email hoặc ID người dùng vào nhãn thống kê. Không chấp nhận mở rộng quyền nếu chưa xác minh được trường định danh, chính sách nhân viên, tài khoản quản trị cũ và kênh khôi phục.

**Giới hạn của tài liệu.** Đây là hợp đồng đề xuất để duyệt trước khi lập kế hoạch. Tên trường tùy chỉnh thực tế, tư cách thành viên nhóm, việc gửi thư, cấu hình proxy đang chạy và độ trễ thu hồi vẫn phải được xác minh ở môi trường thử.
