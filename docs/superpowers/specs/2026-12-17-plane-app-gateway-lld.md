# Thiết kế chi tiết và dữ liệu · Plane qua App Gateway

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Các mã R đối chiếu mục 6. Chỉ áp dụng tích hợp khi `SSO_MODE=required`. Chế độ `off` giữ hành vi PR #1. Triển khai công ty phải từ chối khởi động nếu chế độ thực tế khác `required` hoặc thiếu cấu hình bắt buộc.

## 1. App Gateway và phiên 24 giờ

```mermaid
sequenceDiagram
  participant B as Trình duyệt
  participant G as Nginx
  participant O as OAuth2 Proxy
  participant E as Microsoft Entra
  participant P as Plane
  B->>G: Mở Plane
  G->>O: auth_request cho Plane.Access
  opt Chưa có phiên và đang mở trang
    O-->>G: Yêu cầu đăng nhập
    G-->>B: Chuyển sang luồng OIDC có sẵn
    B->>E: Đăng nhập Microsoft
    E-->>B: Quay lại callback của gateway
    B->>O: Callback qua Nginx
    O->>E: Đổi mã và xác minh danh tính
    O-->>B: Cookie phiên Plane qua Nginx
    B->>G: Mở lại Plane
    G->>O: auth_request cho Plane.Access
  end
  O-->>G: Cho phép và trả trường danh tính nội bộ
  G->>P: Chuyển yêu cầu cùng danh tính đã xác thực
  P-->>B: Tài khoản đang chờ hoặc workspace đã tham gia
```

### Cấu hình riêng cho Plane

Dùng Nginx, OAuth2 Proxy `v7.15.6` và Redis theo cấu hình App Gateway `127e3e3`. Tách cấu hình Plane khỏi mặc định và Excel. Giữ cơ chế OIDC một tenant, issuer v2 cố định, TLS, nonce, state và PKCE S256. Giữ `openid profile email`, `preferred_username`, `sub`, ánh xạ `roles` và callback HTTPS đúng host. Không nhận token từ trình duyệt thay cookie đăng nhập.

| Tham số | Giá trị cho Plane |
| --- | --- |
| `cookie_expire` | `24h` tương đương 86.400 giây từ lúc cấp phiên |
| `cookie_refresh` | `0` để hoạt động thông thường không kéo dài hạn |
| Cookie | `__Host-plane_gateway`, Secure, HttpOnly, SameSite=Lax, Path=/, không Domain |
| Phiên phía máy chủ | Kho Redis gốc của OAuth2 Proxy, tách dữ liệu và bí mật Plane. Không thêm bản ghi do Plane quản lý. |
| Quyền | Nginx đặt cố định `allowed_groups=Plane.Access` trên yêu cầu nội bộ. Không lấy vai trò từ query hay header của trình duyệt. |

[OAuth2 Proxy lưu vé theo hạn cookie](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/sessions/persistence/ticket.go#L153-L173). Kiểm cả cookie lẫn TTL trong Redis bằng bản đóng gói thật. Mục tiêu là phiên gateway tối đa 24 giờ. Không thay thời hạn token Entra, phiên quản trị, thời hạn của app khác hay cấu hình Microsoft dùng chung. Không giả định cứ gửi yêu cầu là Microsoft kiểm tra lại vai trò.

Khi thử trên Ubuntu, so thời hạn lúc đăng nhập và sau nhiều yêu cầu. Dùng cùng vé qua mốc 10 phút, lúc 23 giờ 59 phút, đúng 24 giờ và sau đó. Thử cả hoạt động liên tục và để yên. Vé hết hạn không được chuyển tiếp, kể cả khi còn phiên Django. Nếu Microsoft đăng nhập lại tự động, phải phân biệt callback mới với việc gia hạn vé cũ. Thử riêng cookie, TTL và đăng xuất Excel trước và sau khi bật Plane.

### Danh tính chuyển vào Plane

Nginx bỏ toàn bộ header danh tính từ client và dựng lại từ cấu hình cùng phản hồi nội bộ thành công của `/oauth2/auth`. Giữ năm trường của gateway. Bổ sung đúng hai trường cho Plane.

| Header | Nguồn |
| --- | --- |
| `X-Gateway-Subject` | `sub` từ phiên OIDC |
| `X-Gateway-Issuer` | Issuer cố định của tenant đã xác minh |
| `X-Gateway-Username` | `preferred_username` theo quy ước UPN của tổ chức |
| `X-Gateway-App` | Hằng số `plane` |
| `X-Request-ID` | Do Nginx tạo |
| `X-Gateway-Tenant-Id` | `tid` của Microsoft |
| `X-Gateway-Object-Id` | `oid` của Microsoft |

Dùng `--alpha-config` riêng cho Plane. Đặt `providers[].additionalClaims` cùng cấp `oidcConfig`. Ánh xạ `user`, `preferred_username`, `tid`, `oid` sang các trường phản hồi nội bộ của OAuth2 Proxy. Giới hạn Redis ACL ở tiền tố `__Host-plane_gateway-` trên instance riêng. Dùng [additionalClaims](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/apis/options/providers.go) và [injectResponseHeaders](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/apis/options/alpha_options.go) trong cấu hình riêng. Ánh xạ tường minh các trường gốc và hai trường bổ sung từ phiên OIDC. Tắt lấy thêm dữ liệu từ userinfo. Kiểm tra trên Ubuntu với đúng image và token thật vì đây là cấu hình alpha. Nếu không nhận được hai UUID hợp lệ hoặc các trường cũ bị đổi, dừng phát hành. Không tự suy ra oid từ email hoặc sub. Xem [ý nghĩa các trường Microsoft](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference).

- Chỉ đường nội bộ từ Nginx qua Caddy mới chuyển danh tính tới API. Cô lập mạng và chặn đường vòng qua origin cũ. Không tin header từ Internet, kể cả tên trùng hoặc biến thể. Không đưa token Microsoft, cookie gateway hay header danh tính về Web, Live, log hoặc phản hồi trình duyệt.
- Chuyển đúng cookie CE, mã CSRF, Origin và thông tin nâng cấp WebSocket theo từng tuyến. Phân biệt cookie web với cookie quản trị theo tiền tố `/api/instances/`. Không chép query nhạy cảm vào đích quay lại. Giữ chức năng tải tệp của CE.
- Chỉ chuyển hướng đăng nhập cho điều hướng trang hợp lệ. Với API, thao tác ghi, tệp và WebSocket, dừng yêu cầu khi chưa xác thực. Không phát lại thao tác ghi. Giữ trang thoát và callback của App Gateway.

**R2.4 · Lỗi xác thực.** Nếu OAuth2 Proxy, Redis hoặc kết nối nội bộ lỗi, không chuyển tiếp khi thiếu phản hồi cho phép. Giữ cách báo lỗi của gateway. Không giả định mọi lỗi Redis đều trả 503. Kiểm thử mất kho phiên và tránh chuyển hướng lặp.

## 2. Database design

### Một bảng SSO ở trạng thái đích

Dùng lại tên ứng dụng Django `company_sso`, hai tên bảng cũ và khóa định danh đã phát hành. Đề xuất giữ nguyên byte của `apps/api/plane/company_sso/migrations/0001_initial.py` tại `9140d3b`, SHA-256 `fe2a6d6ec74d8293c7dd116e201e06ebbb6fb096b9c566b74ab35a02ba4a1287`. Migration phụ thuộc `db.0126_work_item_tree` và mô hình User đã cấu hình.

| Bảng | Kết quả sau nâng cấp |
| --- | --- |
| `company_sso_identities` | Giữ id, tenant_id, object_id, user_id, created_at, last_login_at, disabled_at, session_version. Giữ cặp UUID duy nhất, liên kết User 1:1 PROTECT, phiên bản dương và trigger `company_sso_identity_immutable`. Không thêm cột. |
| `company_sso_invitations` | Xóa cả bảng và model bằng migration `company_sso.0002_delete_invitation`. Không còn đọc, ghi, khóa ngoại, chỉ mục hoặc tác vụ phụ thuộc vào bảng này. |
| `workspace_member_invites` và `project_member_invites` | Giữ nguyên các bảng lời mời CE, dữ liệu và quan hệ hiện có. Không tự chuyển lời mời từ bảng bị xóa. |

```mermaid
erDiagram
  USER ||--o| COMPANY_SSO_IDENTITY : owns
  USER ||--o{ WORKSPACE_MEMBER : joins
  WORKSPACE ||--o{ WORKSPACE_MEMBER : contains
  WORKSPACE ||--o{ WORKSPACE_MEMBER_INVITE : scopes
  USER ||--o{ PROJECT_MEMBER : joins
  PROJECT ||--o{ PROJECT_MEMBER : contains
  PROJECT ||--o{ PROJECT_MEMBER_INVITE : scopes
```

### Xóa bảng cũ và quay lui

1. **Kiểm tra chỉ đọc.** So lịch sử Django, schema, ràng buộc và trigger với 0001. Đối soát danh tính theo mục 4 của đặc tả. Nếu lệch, dừng trước khi ghi. Đếm toàn bộ lời mời SSO, coi `closed_at IS NULL` là còn mở kể cả khi đã quá hạn. Đối chiếu người nhận lời mời CE chưa phản hồi với tài khoản hiện tại ở cả hai bảng. Dừng nếu không xác nhận được đúng người. Kiểm tra cả thư chờ gửi.
2. **Dữ liệu cần giữ.** Nếu còn lời mời mở, dừng để quản trị viên đối soát và quyết định lời mời nào cần cấp lại bằng CE. Dùng bản cũ đóng các lời mời đã được duyệt xử lý. Không tự chấp nhận, gửi lại hay xóa hàng loạt. Khi đã ngừng ghi và dừng tác vụ cũ, sao lưu và thử phục hồi riêng bảng cùng dữ liệu đã đóng. Lưu bản sao có kiểm soát ngoài Git. Kiểm tra lại số hàng, ID, trạng thái và liên kết. Dừng nếu thiếu bản sao khôi phục được hoặc còn lời mời mở.
3. **Migration.** Dùng `makemigrations company_sso -n delete_invitation` và tệp khóa do công cụ sinh. Kiểm tra thao tác [DeleteModel](https://docs.djangoproject.com/en/5.2/ref/migration-operations/#deletemodel) chỉ áp dụng cho `Invitation`. Cài mới hoặc nâng từ PR #1 chạy 0001 rồi 0002. Bản đã có 0001 chỉ chạy 0002. Bản đã có 0002 chạy lại không đổi dữ liệu. Không sửa 0001 hoặc đánh dấu migration giả.
4. **Xác minh.** So schema của các đường nâng cấp, xác nhận bảng cũ không tồn tại và không có migration chờ. Kiểm tra ID định danh, số lượng thành viên, vai trò, lịch sử, cây, loại công việc, lời mời CE và dữ liệu tệp. Chỉ cho phép bản mới nhận lưu lượng khi kết quả khớp.
5. **Quay lui nếu cần.** Bản PR #3 cần bảng cũ. Khi đã ngừng ghi, dùng mã mới để đảo riêng 0002 về 0001 sau khi kiểm tra kế hoạch đảo không ảnh hưởng ứng dụng khác. Bước này chỉ tạo lại cấu trúc. Khôi phục dữ liệu đã đóng từ bản sao và kiểm tra khóa ngoại trước khi chạy bản cũ. Nếu có xung đột hoặc thiếu dữ liệu, giữ host đóng. Không mở lại lời mời đã thu hồi, hoàn tác thay đổi thành viên hay ghi đè lời mời CE mới.

### Định danh và thu hồi

Dùng DB chính. Trong giao dịch, tra `(tid, oid)`, khóa liên kết và User liên quan. Chỉ POST mở phiên hợp lệ mới được tạo User với mật khẩu không dùng được, Profile và Identity khi chưa có liên kết và địa chỉ chưa thuộc tài khoản khác. Nếu tranh chấp ràng buộc duy nhất, đọc lại đúng cặp sau rollback. Không gắn người dùng cũ theo email. Với cài mới, khởi tạo quản trị hệ thống trong môi trường cô lập và đối soát liên kết trước khi bật SSO.

**R1.3 · Khóa và mở lại.** Khi khóa, đặt `disabled_at`, tăng `session_version` và thu hồi phiên Django của đúng người trong cùng giao dịch. Xóa cookie phía trình duyệt không đủ để thu hồi phiên gateway. Trước khi mở lại, xác nhận vé gateway cũ đã bị vô hiệu hoặc chờ đủ 24 giờ tính từ lúc Entra đã ngừng cấp vé cho người đó và các lượt đăng nhập đang xử lý đã kết thúc. Sau khi đối soát đúng người, tăng phiên bản khi mở lại và yêu cầu đăng nhập mới. Không tự xóa phiên của ứng dụng khác.

**R1.4 · Người chưa từng đăng nhập.** Khi chưa có Identity, Plane không thể khóa riêng người đó. Gỡ quyền trong Entra, không mời vào workspace và đối soát lại sau khi hết hiệu lực các vé cũ. Thời gian cập nhật của Entra có thể làm tổng thời gian thu hồi vượt 24 giờ kể từ lúc thay đổi. Nếu đã phát sinh liên kết, xử lý như R1.3.

**R2.1 · Cấp lại email.** Khi UPN đổi, khóa liên kết để đối soát. Trùng địa chỉ với cặp khác thì từ chối liên kết. Trước khi cấp lại địa chỉ, xác nhận oid mới, khóa tài khoản cũ, thu hồi lời mời đang mở ở cả hai bảng CE và kiểm tra thư còn chờ. Chặn mời mới trong lúc chuyển. Chỉ sau khi đối soát mới chuyển địa chỉ cũ sang giá trị duy nhất dưới miền `.invalid` và bỏ trạng thái xác minh email. Giữ nguyên tác giả, lịch sử, thành viên và cặp ID cũ. Người mới đăng nhập bằng tài khoản mới, chờ lời mời mới.

### Lời mời workspace

Đăng nhập và mở lại phiên không được tạo thành viên. Chặn nhân viên tạo workspace qua cả giao diện và API. Giữ chức năng tạo của quản trị hệ thống tại `license/api/views/workspace.py`. Tài khoản chờ chỉ dùng hồ sơ tối thiểu, trạng thái phiên, danh sách workspace rỗng, đăng xuất và lời mời của chính mình. Không thêm dịch vụ mời, tác vụ gửi thư hoặc lịch hết hạn riêng.

| Đường CE sau `/api/` | Điều kiện ở chế độ required |
| --- | --- |
| `workspaces/{slug}/invitations/` và chi tiết | Trong chế độ bắt buộc SSO, chỉ Admin workspace được quản lý lời mời. Đây là ngoại lệ vì `WorkSpaceAdminPermission` của PR #1 còn cho phép Member. Mời đúng tài khoản đã liên kết, đang hoạt động. Giữ thao tác quản lý của CE. Hiển thị vai trò hiện tại. Kiểm tra lại trong DB khi chấp nhận. |
| `workspaces/{slug}/invitations/{pk}/join/` | Chỉ người đã đăng nhập đúng địa chỉ được xem và phản hồi. POST cần token hợp lệ và `accepted` kiểu boolean. GET không cấp quyền. |
| `users/me/workspaces/invitations/` | Giữ `can_claim_invites_by_email` cho cả GET và POST. Không tự đặt `is_email_verified` từ UPN. Chỉ xử lý các ID đã chọn và còn hợp lệ của người nhận, kể cả khi nhận theo lô. |
| `workspaces/{slug}/projects/{project_id}/join/{pk}/` | Với lời mời CE đã đối soát, kiểm tra đúng người, dự án và thành viên workspace còn hiệu lực cả khi xem lẫn khi nhận. POST cần token. `ProjectJoinEndpoint` của PR #1 có nhánh thêm hoặc kích hoạt thành viên workspace. Trong required không chạy nhánh đó. |
| `users/me/workspaces/{slug}/projects/invitations/` và API thành viên dự án | GET giới hạn theo người, workspace đang hoạt động và quyền hiện tại. POST với `project_ids` là tự tham gia theo quyền CE. Giữ quyền tự tham gia dự án Public và giới hạn của CE với dự án riêng tư. Quản trị viên thêm thành viên workspace qua `projects/{project_id}/members/`. |

Không chuyển tiếp `/api/v1/` hay khóa API bên ngoài. Chặn tự đổi email trong chế độ bắt buộc SSO. Kiểm tra tác động tới tích hợp đang hoạt động trước khi chuyển.

Khi nhận, chỉ cấp quyền theo lời mời CE đúng người, còn hiệu lực và chưa phản hồi. Trong cùng giao dịch, đọc lại lời mời và thành viên trước khi ghi. Thử nhận đồng thời với thu hồi, nhận lại sau từ chối và dùng liên kết cũ sau khi đã bị gỡ. Không khôi phục quyền bằng đăng nhập. Bỏ qua `process_workspace_project_invitations` khi mở phiên SSO.

**Giao diện và gửi thư.** Tận dụng `/invitations` cho email đã xác minh và `/workspace-invitations/` cho liên kết có token. Đề xuất thử với SMTP tắt. Không tự đổi cấu hình thư đang dùng. Quản trị viên dùng nút sao chép `invite_link` của CE và chuyển riêng cho người nhận. Nếu phải đăng nhập lại, hướng dẫn mở lại liên kết sau khi đăng nhập. Dùng `Referrer-Policy: no-referrer` trên trang mời. Loại query chứa token khỏi state, next_path, log và theo dõi lỗi. Loại `message` chứa liên kết khỏi phản hồi xem trước. Khi lưu thư, chỉ cập nhật nội dung trên lời mời còn hiệu lực để tác vụ cũ không khôi phục lời mời đã thu hồi. Muốn mời lại sau khi từ chối, gỡ lời mời cũ trước. Chỉ bật thư CE sau khi đối soát địa chỉ nhận và cấu hình gửi. Không cam kết thu hồi thư CE đã gửi hoặc tự kiểm tra lại quyền tại worker.

**R2.2 · Dự án.** Dùng quyền dự án của CE. Giữ ranh giới bắt buộc của luồng mời workspace ở trên. Không xây bộ kiểm tra vai trò riêng trong SSO.

**Giới hạn đề xuất.** [Giao diện PR #1](https://github.com/maxuanquang/plane/blob/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833/apps/web/components/project/send-project-invitation-modal.tsx#L98-L103) gọi `bulkAddMembersToProject`. Giữ luồng này. [API mời dự án qua thư](https://github.com/maxuanquang/plane/blob/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833/apps/api/plane/app/views/project/invite.py#L73-L127) đọc `.role` trên QuerySet rồi gọi `.delay()` trên danh sách. Chưa mở POST tạo lời mời ở `workspaces/{slug}/projects/{project_id}/invitations/` trong `required`. Tách việc sửa hai lỗi CE này. Không chặn mời workspace, thu hồi lời mời hay tự tham gia dự án theo quyền CE.

## 3. Plane và phạm vi tích hợp

### Phiên Django

- Khi `required`, Web đọc trạng thái bằng GET `/api/company-sso/v1/session/`. POST cùng đường dẫn để mở phiên. Kiểm tra nguồn nội bộ, app, issuer, đúng tenant, UUID hợp lệ, sub không rỗng và UPN đúng miền công ty. Kiểm tra tài khoản hoạt động và liên kết không bị khóa. Trả `waiting` hoặc `active` theo tư cách thành viên. Không mở đăng nhập thay thế cho nhân viên. Khi `off`, endpoint SSO trả 404.
- Phiên web và quản trị lưu ID liên kết, phiên bản và nguồn đăng nhập. Khi dùng phiên từ trình duyệt, đối chiếu với người do gateway xác nhận. Chặn khi sai người, phiên bản cũ hoặc tài khoản đã khóa. Phiên Django không thay thế phiên gateway. Không tra Redis gateway từ Plane. Các dịch vụ CE nội bộ giữ luồng cookie gốc trên mạng cô lập, không mở tuyến nội bộ cho trình duyệt.
- Đăng xuất bằng POST có CSRF để hủy phiên Plane của người dùng, rồi dùng `/oauth2/sign_out` của gateway riêng cho Plane. Thử dùng lại vé cũ. Nếu chưa xác nhận được đăng xuất ở gateway, thông báo rõ. Đăng xuất riêng God Mode chỉ kết thúc phiên quản trị. Không đăng xuất Microsoft hoặc Excel.

**R1.5 · Nhiều tab.** Dùng cookie hiện hành. Khi phát hiện đổi người, bỏ trạng thái giao diện cũ và tải lại. Không tự gửi lại thao tác ghi. Xác định phiên trước khi chuyển vào onboarding. Cho người chờ mở hai trang mời, đọc lại danh sách workspace sau khi nhận. Khi phải đăng nhập giữa chừng, bỏ query nhạy cảm và hướng dẫn mở lại liên kết.

**R1.6 · CSRF.** Dùng mã CSRF và kiểm tra Origin của Plane cho các thao tác SSO. Lấy mã mới khi xoay phiên. Giữ cách CE xử lý yêu cầu của ứng dụng.

**R2.5 · Quản trị hệ thống.** Giữ yêu cầu đúng người, liên kết hoạt động, mật khẩu CE dùng được và InstanceAdmin role 20. Tách phiên quản trị. Chọn cookie theo cùng tiền tố khi đọc và ghi, kể cả khi slug chứa `instances`. Giữ các đường khởi tạo cấu hình, CSRF và đăng nhập trước khi có phiên quản trị. Không tự kích hoạt lại tài khoản bị khóa. Không cấp InstanceAdmin cho tài khoản chỉ có SSO. Từ chối yêu cầu quản trị khi mất vai trò. Quản trị workspace chỉ cần SSO.

### Hành vi kế thừa

**R1.1 · Quyền thành viên.** Dùng mã CE cho lưu tùy chọn và quản lý thành viên. Phát hiện về ghi đồng thời được lưu để xử lý riêng, chưa được sửa trong SSO.

**R1.2 · Live và PDF.** Giữ nguyên mã tại PR #1, kể cả đường gọi API nội bộ, WebSocket và xuất tệp. Không có tác vụ kiểm tra phiên định kỳ, API cấp quyền xuất tệp hoặc sửa trình soạn thảo trong SSO. Gateway kiểm tra yêu cầu HTTP bên ngoài và lúc thiết lập kết nối. Live và PDF xác thực bằng cookie CE. Luồng nội bộ này không đối chiếu danh tính gateway như API của trình duyệt. Kết nối đang mở có thể tiếp tục sau khi gỡ quyền.

**R1.7 · Webhook.** Giữ mã CE. Chỉ kiểm tra thủ công cấu hình và tác vụ đang chờ trước khi chuyển.

**R2.3 · Cây và loại công việc.** Dùng quyền, hành vi và kiểm thử gốc của PR #1, không bổ sung quy tắc của SSO.

Không ghi token, mã mời, nội dung công việc, cookie, mật khẩu, địa chỉ đầy đủ hay query của callback vào Git, log hoặc công cụ theo dõi. Bằng chứng kiểm thử tích hợp phải lấy trên Ubuntu.
