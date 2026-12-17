# Thiết kế chi tiết và dữ liệu · Plane qua App Gateway

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Các giao thức mới dưới đây là đề xuất. Tên host, ID, chứng thư và bí mật thực tế nằm ngoài kho mã.

## 0. Phạm vi viết mới từ PR #1

Mốc `bc2bcda` đã có cây và loại công việc. Mốc này chưa có ứng dụng Django `company_sso`, các bảng SSO, giao diện chờ lời mời hoặc mã xác thực Cloudflare của PR #3. Mọi tên tệp, dịch vụ và lệnh SSO của Plane bên dưới mô tả trách nhiệm cần xây mới. Các API và dữ liệu đã phát hành là yêu cầu tương thích. Ngoại lệ về mã nguồn chỉ dành cho migration 0001 tại mục 2.

| Điểm nối tại PR #1 | Hành vi đích và giới hạn sửa CE |
| --- | --- |
| `apps/api/plane/settings/common.py` và `urls.py` | Đăng ký ứng dụng riêng, tách URL phiên và lời mời trước các đường tổng quát. Kiểm tra sau khi Django đã nạp phiên và danh tính. Bảo đảm cả view DRF và view Django đều được kiểm tra. |
| `authentication/middleware/session.py` | PR #1 chọn cookie theo chuỗi `instances` ở bất kỳ đâu trong URL. Trong required chỉ dùng cookie admin cho tiền tố `/api/instances/` khi đọc và ghi. Thử với slug có chữ instances. Giữ hành vi CE khi off. |
| `authentication/utils/workspace_project_join.py` | Chặn luồng nhận lời mời CE theo email trong required, kể cả khi is_email_verified đúng. Không gọi luồng tự tham gia từ đăng nhập gateway. Kiểm tra cả API trực tiếp và tác vụ nền. |
| `app/views/page/live.py` và `apps/live` | Dùng endpoint kiểm quyền trang sẵn có của PR #1. Bổ sung kiểm tra workspace, danh tính và thời hạn cho required. Giữ kết quả gốc khi off. |
| `apps/proxy/Caddyfile.ce` | PR #1 chuyển tiếp trực tiếp Spaces và bucket. Bản required phải chặn các tuyến công khai đó trước khi chuyển tiếp. Tệp riêng đi qua kiểm tra quyền ở API. |
| Web, Admin, editor và worker | Cô lập logic phiên, lời mời, hủy kết nối và chính sách gửi trong mô-đun riêng. Chỉ thêm lời gọi tại ranh giới cần thiết và kiểm tra lại quyền phía máy chủ. |

Danh mục quyền phải dựng từ resolver thực tế của PR #1 cộng các endpoint mới. Dùng chính sách mặc định từ chối cho route, method, view hoặc action chưa duyệt. Không nhập bảng route, mã băm, fixture hoặc tệp khóa phụ thuộc từ PR #3. Xác minh các API về cây và loại công việc bằng kiểm thử độc lập. Giữ các quyền của PR #1 trong `app/urls/issue.py` và `app/views/issue/{tree,types}.py`, kể cả khi bật required. Quyền gateway chỉ cho phép vào ứng dụng.

| Đường dẫn sau `/api/workspaces/{slug}/` | Kiểm tra hồi quy bắt buộc |
| --- | --- |
| `projects/{project_id}/issues/tree/` và `projects/{project_id}/issues/tree/rows/` | GET cây và POST lấy các dòng cho Admin, Member, Guest còn quyền dự án trong workspace. Giữ giới hạn dữ liệu theo quyền xem, thứ tự, quan hệ cha con và độ sâu. |
| `projects/{project_id}/issues/tree/type/` | POST gán loại cho Admin hoặc Member có quyền dự án. Từ chối Guest và loại thuộc workspace khác. |
| `work-item-types/` và `work-item-types/{id}/` | GET danh sách theo quyền workspace hiện có. Chỉ Admin workspace được POST tạo và PATCH sửa. Giữ ID, tên, biểu tượng và loại mặc định, kể cả loại đã tùy chỉnh. |

Thử riêng người chỉ có vai trò Plane, người đã rời workspace nhưng còn dòng thành viên dự án, và người đã bị khóa. Không trả dữ liệu hay cho phép ghi ở cả ba trường hợp.

## 1. Hợp đồng của gateway

### 1.1. Cấu hình và trách nhiệm

App Gateway sở hữu một cấu hình Plane tùy chọn, ngang hàng với cấu hình Excel. Đề xuất đặt ở `deploy/ubuntu/plane.compose.yaml`, `config/nginx/plane/`, `config/oauth2-proxy/plane.cfg.example` và `services/plane-session/`. Giữ cấu hình và kiểm thử mặc định riêng. Khi không bật Plane, không cần bí mật, cổng, mạng hoặc dịch vụ mới.

Bộ kiểm tra phiên là dịch vụ nội bộ, có hai giao diện tách biệt. Nginx chỉ gọi giao diện đăng nhập và kiểm tra request. Plane API chỉ gọi giao diện kiểm tra hoặc thu hồi mã phiên qua mTLS. Tách CA và khóa riêng theo môi trường, kiểm tra SAN, hạn, chuỗi chứng thư và đúng danh tính dịch vụ ở cả hai đầu. Luân chuyển theo khoảng chồng lấn có hạn rồi loại CA cũ. Chỉ Nginx và bộ kiểm tra dùng mạng đầu vào riêng. OAuth2 Proxy chỉ nhận yêu cầu từ bộ kiểm tra. Không cho trình duyệt gọi trực tiếp OAuth2 Proxy.

- Dùng OAuth2 Proxy `v7.15.6` theo digest đã ghim, OIDC single tenant, cùng client ID App Gateway, secret riêng cho instance nếu đăng ký hỗ trợ, redirect chính xác `https://plane.example.org/oauth2/callback`. Bật kiểm tra issuer, TLS, state, nonce và PKCE S256. Giữ `openid profile email`, `user_id_claim=sub`, `oidc_groups_claim=roles`, `oidc_email_claim=preferred_username`. Không lấy thêm claims từ profile URL, không nhận bearer từ client, không chuyển access token. Không đổi cấu hình gốc.
- **Chỉ instance Plane** bật `set_authorization_header=true`. [Mã nguồn v7.15.6](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/apis/options/legacy_options.go) ánh xạ tùy chọn này sang header phản hồi Bearer của ID token. Bộ kiểm tra đọc duy nhất từ phản hồi nội bộ `/oauth2/auth` thành công. Dựng lại phản hồi theo danh sách cho phép trên mọi đường, kể cả callback và lỗi. Không chuyển Authorization, token, nhóm hoặc claims thô ra Nginx, trình duyệt, Plane, log hay công cụ theo dõi.
- Kiểm chứng trên Ubuntu với đúng image và token thật trước khi chấp nhận thiết kế chạy được. Nếu thiếu trường, loại token sai, mất role, cookie bị chia không như dự kiến hoặc header bị lộ, dừng phát hành. Không suy diễn oid từ sub, không chuyển sang dùng email, không bật cờ này trên instance dùng chung.

### 1.2. Đăng nhập và xác minh

```mermaid
sequenceDiagram
  participant B as Trình duyệt
  participant G as Gateway Plane
  participant V as Bộ kiểm tra
  participant O as OAuth2 Proxy
  participant P as Plane API
  B->>G: GET trang cần mở
  G->>V: Kiểm tra cookie
  V-->>G: 401 nếu chưa đăng nhập
  G-->>B: Chuyển đến /oauth2/start
  B->>G: Đăng nhập Microsoft và quay về callback
  G->>V: Callback có state
  V->>O: Xác minh callback, nhận cookie trên đường nội bộ
  V->>O: /oauth2/auth với cookie mới
  O-->>V: Danh tính và ID token
  V->>V: Kiểm tra, lưu grant có hạn cố định
  V-->>G: Cookie host và đường dẫn đã lọc
  G-->>B: 302 về trang đích
  B->>G: POST mở phiên Plane kèm CSRF
  G->>V: Kiểm tra lại cookie và grant
  G->>P: Qua Caddy với 8 header nội bộ
  P->>V: Tra grant qua mTLS
  P->>P: Đối chiếu, khóa và mở phiên Django
  P-->>B: waiting, invited hoặc active
```

1. Chỉ công khai GET chính xác `/oauth2/start`, `/oauth2/callback` và trang tĩnh `/signed-out`, `/access-denied` không chứa dữ liệu. Bảo vệ mọi đường ứng dụng kể cả tài nguyên tĩnh. Với yêu cầu điều hướng HTML GET chưa đăng nhập, chuyển đến start tối đa một lượt cho mỗi lần điều hướng. Chỉ chấp nhận đường nội bộ đã chuẩn hóa, loại URL tuyệt đối, dấu gạch chéo kép, mã hóa lồng, ký tự điều khiển, backslash, đường đăng nhập và query nhạy cảm. Mặc định về `/`. Callback phải kiểm lại đích. Lỗi hiện trang dừng có nút thử lại. Không chuyển hướng API, thao tác ghi, tải tệp, WebSocket hay fetch đến Microsoft.
2. Bộ kiểm tra chuyển đúng cookie CSRF của OAuth2 Proxy khi start/callback. Không tự theo redirect upstream. Chỉ chấp nhận Location đến đúng endpoint Entra khi start và đường tương đối hợp lệ sau callback. Sau callback thành công, lấy đúng một cookie phiên mới, gọi `/oauth2/auth?allowed_groups=Plane.Access` với query do dịch vụ ấn định trước khi trả cookie cho trình duyệt. Chỉ callback hợp lệ được tạo bản ghi phiên. Trùng cookie, phản hồi sai hình thức, thiếu trường hoặc lưu thất bại thì hủy kết quả.
3. Mỗi lần kiểm tra, gọi cùng đường nội bộ với tham số role cố định, yêu cầu xác minh thành công ở OAuth2 Proxy và kiểm ID token bằng thư viện OIDC. Cố định issuer tenant v2, audience duy nhất là client đã cấu hình, chữ ký RS256, kid, nbf, iat, exp, sub không rỗng, tid đúng tenant, oid và tid là UUID hợp lệ khác zero. Chỉ lấy khóa theo metadata HTTPS đã cấu hình, cấm URL do token cung cấp. Cache khóa tối đa một giờ, làm mới có giới hạn khi gặp kid mới, không dùng khóa quá hạn khi lỗi. Chấp nhận lệch đồng hồ tối đa 30 giây ở đầu phiên, không cộng vào hạn cuối. Nonce và state được OAuth2 Proxy xác minh khi đổi code.
4. `roles` là mảng chuỗi có phần tử bằng chính xác `Plane.Access`. So sub với `X-Auth-Request-User` và UPN với `X-Auth-Request-Preferred-Username`. UPN là giá trị `preferred_username` theo hợp đồng tenant, phải dạng địa chỉ công ty hợp lệ, một @, miền trùng toàn bộ sau chuẩn hóa chữ thường, không nhận khách dạng #EXT#. Đối chiếu với danh sách UPN quản lý khi cấp quyền. Bất đồng thì từ chối. Các trường này có thể thay đổi, xem [Microsoft về sub, oid và preferred_username](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference).
5. Cookie `__Host-plane_gateway`, Secure, HttpOnly, SameSite=Lax, Path=/, không Domain, Redis store, expire 10m, refresh 0. Trình duyệt chỉ giữ vé của OAuth2 Proxy. Tính hạn tuyệt đối `D = min(exp, iat + 600, thời điểm bắt đầu xử lý callback + 600)` theo giây UTC. Token có iat cũ sẽ rút ngắn phiên. Từ chối nếu D đã qua. Không tạo lại hoặc gia hạn grant bằng kiểm tra thông thường.

### 1.3. Chuyển tiếp và mã lỗi

Nginx dùng [auth_request](https://nginx.org/en/docs/http/ngx_http_auth_request_module.html) nội bộ không chuyển body. Bộ kiểm tra nhận các cookie cần lọc cùng metadata cần thiết, chỉ chuyển cookie gateway sang OAuth2 Proxy, so với grant còn hiệu lực. Trả 204 với trường đã kiểm tra, 401 khi mất phiên, 403 khi sai quyền. Lỗi khác của auth_request có thể thành 500 ở Nginx, phải ánh xạ lỗi riêng của bước kiểm tra sang 503 và không gọi upstream. Kiểm thử cả mã HTTP thực tế và body.

| Header vào Plane | Quy định |
| --- | --- |
| `X-Gateway-Subject` | sub nguyên dạng, phân biệt hoa thường |
| `X-Gateway-Issuer` | Issuer cố định đã xác minh |
| `X-Gateway-Username` | UPN đã chuẩn hóa |
| `X-Gateway-App` | Đúng `plane` |
| `X-Request-ID` | Nginx tạo 32 chữ số hex cho từng yêu cầu, chuyển sang UUID khi ghi audit |
| `X-Gateway-Tenant-Id`, `X-Gateway-Object-Id` | Hai UUID chữ thường dạng chuẩn, chỉ cho Plane |
| `X-Gateway-Context` | 32 byte ngẫu nhiên mã hóa base64url không padding, chỉ cho Plane, không đưa về trình duyệt |

- Bỏ toàn bộ header đến theo mặc định. Loại mọi biến thể của `X-Gateway-*`, `X-Auth-Request-*`, `Cf-Access-*`, Forwarded và ID do client tự đặt. Từ chối Authorization, X-API-Key, cookie bảo mật lặp, tên mơ hồ, header trùng hoặc nối bằng dấu phẩy ở trường định danh. Chặn Host lạ và đường dẫn gây khác biệt parser. Chỉ tin Host và giao thức HTTPS đã cấu hình. Thực hiện cả trên callback và Upgrade.
- Dựng lại danh sách cần thiết cho CE gồm Accept, Content-Type, Origin, Referer cùng nguồn, X-CSRFToken, Range, If-Range, If-None-Match, If-Modified-Since và các trường thương lượng nội dung cần thiết. Để proxy quản lý framing. Bộ kiểm tra lọc Cookie riêng cho upstream theo đường dẫn gốc do Nginx truyền nội bộ. Chỉ giữ `csrftoken` và tối đa một trong `session-id` hoặc `admin-session-id` theo quy tắc tiền tố admin tại mục 0. Đường Live chỉ nhận cookie web và CSRF. Không chuyển cookie OAuth, Access hay cookie dịch vụ khác. Cookie phản hồi từ ứng dụng không được đặt tên dành riêng của gateway. Tắt cache dữ liệu cá nhân và X-Accel-Redirect. Caddy gỡ header nhạy cảm trước khi chuyển Web, Admin hay tệp tĩnh. Không chép header vào URL.
- Chỉ cho phép [WebSocket Upgrade](https://nginx.org/en/docs/http/websocket.html) trên GET `/live/collaboration` với Origin chính xác, HTTP/1.1 và trường đàm phán WebSocket hợp lệ. `POST /live/pdf-export/` dùng HTTP thường và CSRF. Chấp nhận biến thể dấu / cuối đã được router thực tế hỗ trợ sau kiểm thử. Chặn Live path khác trừ health nội bộ. Giữ giới hạn body, multipart, Range, streaming của tệp và timeout phù hợp. Đối chiếu header thật của CE và mở rộng theo từng route qua review nếu cần.
- `401 GATEWAY_SESSION_REQUIRED` yêu cầu xác thực lại qua điều hướng web, `403 ACCESS_DENIED` không tự thử lại, `503 IDENTITY_UNAVAILABLE` hiển thị thử lại có chủ đích. JSON `{code, request_id}` và no-store cho lỗi API, không trả HTML login. Giữ lỗi Plane `NO_SESSION`, `SESSION_EXPIRED`, `409 LINK_REQUIRED` và `429` kèm Retry-After. Không biến lỗi phân quyền thành đăng nhập lặp.

## 2. Database design

### PostgreSQL

Dùng lại tên ứng dụng Django `company_sso`, hai tên bảng và khóa định danh đã phát hành. Đề xuất giữ nguyên byte của `apps/api/plane/company_sso/migrations/0001_initial.py` tại `9140d3b`, SHA-256 `fe2a6d6ec74d8293c7dd116e201e06ebbb6fb096b9c566b74ab35a02ba4a1287`. Migration phụ thuộc `db.0126_work_item_tree` và mô hình User đã cấu hình. Tạo lại gói Python và mô hình từ hợp đồng bên dưới. Không tạo migration 0001 khác cùng tên.

| Trạng thái DB đầu vào | Kết quả phải đạt |
| --- | --- |
| Cài mới hoặc DB PR #1 chưa có SSO | Chạy các migration phụ thuộc rồi tạo hai bảng, chỉ mục và trigger bằng 0001. Chạy 0002. Trên bản cài trống, tạo quản trị viên đầu tiên bằng luồng khởi tạo CE trong môi trường cô lập trước khi mở cổng. Trên DB PR #1 dùng quản trị viên sẵn có. Xác minh và liên kết thủ công đúng tài khoản với tenant và object ID qua lệnh nội bộ trước khi nhận lưu lượng required. Không tự nhận tài khoản qua email. |
| DB PR #3, 0001 đã áp dụng | Đối chiếu lịch sử Django, hai bảng, ràng buộc, chỉ mục và trigger. Chỉ áp dụng 0002 cho SSO. Giữ nguyên ID, phiên bản, trạng thái khóa, vai trò, hạn và revision lời mời. Buộc đăng nhập lại. |
| DB đã có 0002 | Chạy lại không tạo thay đổi dữ liệu hoặc schema. Khi quay lui về bản PR #3 đã triển khai, giữ cột nullable và kiểm tra bản cũ trên bản sao trước khi chuyển lưu lượng. |
| Bảng và lịch sử không khớp, migration lạ hoặc thiếu trigger | Dừng trước khi ghi. Không dùng migrate --fake, không xóa bảng, không sửa lịch sử hoặc khôi phục đè dữ liệu. |

Trên Ubuntu, so sánh schema cuối của các đường nâng cấp hợp lệ và đối chiếu dữ liệu trước/sau theo khóa. Không chép dữ liệu thật vào Git. Đề xuất migration bổ sung `company_sso.0002_identity_reauth_after` và cập nhật tệp khóa migration theo quy trình của kho. Bản cũ tiếp tục đọc các trường cũ khi quay lui. Không thay User, bảng thành viên hoặc khóa ngoại của Plane. ERD dưới đây mô tả liên kết logic, hai đích lời mời loại trừ nhau.

```mermaid
erDiagram
  USER ||--o| IDENTITY : owns
  IDENTITY ||--o{ INVITATION : sends
  IDENTITY ||--o{ INVITATION : receives
  WORKSPACE o|--o{ INVITATION : scopes
  PROJECT o|--o{ INVITATION : scopes
  USER ||--o{ WORKSPACE_MEMBER : joins
  USER ||--o{ PROJECT_MEMBER : joins
```

| Bảng | Trường và ràng buộc phải bảo toàn |
| --- | --- |
| `company_sso_identities` | id UUID PK, tenant_id và object_id UUID duy nhất theo cặp, user_id 1:1 PROTECT, created_at, last_login_at và disabled_at có thể trống với hai mốc sau, session_version bigint dương mặc định 1. Thêm `reauth_after` timestamptz nullable, mặc định NULL, không cần chỉ mục vì tra theo cặp ID. Tạo migration và tệp khóa bằng makemigrations. |
| `company_sso_invitations` | id UUID PK, inviter_id và invitee_id trỏ Identity, PROTECT. Đúng một FK workspace_id hoặc project_id, CASCADE. role thuộc 5/15/20, revision dương, expires_at sau created_at. closed_at đi cùng close_reason thuộc accepted/revoked/expired/already_member. |
| Chỉ mục | Một lời mời mở cho mỗi cặp đích và người nhận theo hai unique index có điều kiện. Giữ chỉ mục lời mời mở theo invitee_id và expires_at. |

**Chống dùng lại phiên cũ sau khi mở khóa.** `session_version` chỉ bảo vệ phiên Django đã tạo. Nếu phiên đó mất, người đang giữ vé gateway cũ có thể yêu cầu cấp phiên Django mới. Vì vậy khi khóa, mở lại, đổi hoặc thu hồi email, liên kết thủ công hay thu hồi tất cả phiên vì sự cố, ghi `reauth_after` bằng giờ UTC của DB trong cùng giao dịch khóa Identity và tăng version. Mở lại phải cập nhật mốc lần nữa. Không đặt mốc cho lần tự tạo đầu tiên. So sánh `issued_at` (iat của ID token Entra đã xác minh, không phải lúc resolve) với mốc mỗi khi mở, tiếp tục hoặc sử dụng phiên web và quản trị. Khi có mốc, chỉ chấp nhận iat **sau** mốc. Nếu trùng giây thì yêu cầu xác thực mới. Kiểm tra dưới khóa trước khi ghi phiên. Sai lệch đồng hồ quá ngưỡng phải chặn phát hành. Thử cả trường hợp khóa rồi mở lại trong 10 phút, xóa cookie Django và gọi initial từ grant cũ.

**Tính nhất quán.** Sau khi tra grant thành công, dùng DB chính và giao dịch trong `identity.py`, `locks.py`, `sessions.py`. Tra cặp ID trước, khóa lại Identity và User theo thứ tự thống nhất Identity → User → Workspace → Project → WorkspaceMember → ProjectMember → lời mời workspace → lời mời dự án → phiên, trong mỗi nhóm tăng dần theo khóa chính. Bỏ qua nhóm không liên quan. Sau khi khóa, xác nhận active, chưa bị che, không phải bot, email khớp, không bị khóa. Khi chưa có liên kết và địa chỉ chưa ai dùng, chỉ POST mở phiên hợp lệ được tạo User có mật khẩu không dùng được, Profile và Identity. Tranh chấp unique phải rollback rồi đọc lại đúng cặp, không nhận tài khoản cùng email khác cặp. Kiểm tra lại hạn và phiên bản trước khi lưu phiên. Không giữ khóa DB trong khi gọi mạng. Đăng nhập thất bại không lưu phiên trong middleware phản hồi.

Trigger `company_sso_identity_immutable` bảo vệ liên kết đã tạo. Trùng địa chỉ với tài khoản chưa liên kết hoặc cặp khác trả 409. Cùng cặp nhưng UPN đổi thì khóa liên kết, tăng version và thu hồi phiên theo quy tắc ở trên. Quản trị viên đối soát bằng `sso_identity` với xem trước, xác nhận và audit. Không thay oid theo địa chỉ. Tài khoản được cấp lại phải có quyền và lời mời mới. Đối chiếu ID quản trị cũ trước khi chuyển, không tạo quản trị viên thay thế.

**Kiểm tra trước chuyển đổi chỉ được đọc dữ liệu.** So khớp email Access, email User và UPN theo mục 4 của đặc tả. Dùng bản sao cô lập để thử đăng nhập hai chiều. Không gọi luồng đăng nhập có thể khóa Identity trên DB thật để dò sai lệch. Khi phát hiện giá trị khác nhau, dừng trước khi ghi, bảo toàn session_version, disabled_at và toàn bộ trạng thái lời mời. Khi quay lui, kiểm tra lại ba giá trị trước khi mở lưu lượng cho quản trị viên. Nếu sai lệch mới phát sinh, giữ host đóng và dùng đường quản trị nội bộ đã kiểm chứng. Phân biệt kiểm tra này với việc khóa liên kết khi phát hiện UPN thay đổi trong quá trình vận hành sau chuyển đổi.

**API cần xây mới.** Tiền tố `/api/company-sso/v1/`. Kiểm tra quyền theo phạm vi lấy từ URL, không tin ID người thao tác trong payload.

| Đường dẫn tương đối | Hợp đồng |
| --- | --- |
| `session/` | GET và POST theo mục 3, trả trạng thái waiting, invited hoặc active và redirect_to nội bộ. |
| `invitations/` và `invitations/{id}/accept/` | GET danh sách riêng người nhận. POST nhận với revision hiện tại, thành công trả 204. |
| `workspaces/{slug}/invitations/` và `workspaces/{slug}/projects/{project_id}/invitations/` | GET danh sách thuộc phạm vi quản trị. POST danh sách emails gồm email và role, trả 201 với id, revision và expires_at. Lời mời mới có hạn 7 ngày. |
| Thêm `{id}/` vào đường quản trị lời mời | DELETE thu hồi trong phạm vi tương ứng. PATCH đổi role kèm revision chỉ cho lời mời workspace, tăng revision và buộc xác nhận lại. Muốn đổi role lời mời dự án phải thu hồi và mời lại. |
| `assets/{asset_id}/` | POST tải tệp lên sau khi kiểm tra chủ thể, phạm vi, loại tệp và giới hạn kích thước. Không cho phép truy cập bucket trực tiếp. |

**Lời mời.** Admin đúng phạm vi chỉ mời tài khoản đã liên kết, đang hoạt động. Khi nhận phải kiểm tra lại người mời, người nhận, trạng thái, hạn, revision, role và phạm vi dưới khóa. Mời dự án đòi hỏi thành viên workspace còn hiệu lực. Cấp quyền và đóng lời mời trong cùng giao dịch. Không kích hoạt lại thành viên đã rời bằng lời mời cũ. Không gửi email, webhook hoặc thông báo từ tác vụ nền nếu quyền liên quan đã mất. Giữ chặn các thư CE cũ khi required. Đề xuất mặc định tắt gửi thư mời khi chuyển đổi, vẫn nhận lời mời trong Plane. Khi bật gửi, quản trị viên đối soát địa chỉ với hộp thư doanh nghiệp và ghi danh sách riêng ngoài Git, chỉ đọc cho worker. Mỗi dòng phải khớp (tid, oid, UPN, session_version) và có hạn xác nhận tối đa 90 ngày. Tác vụ đọc lại ngay trước khi gửi, thiếu, lỗi, hết hạn hoặc thay đổi thì bỏ gửi. Nếu mail trống hoặc khác UPN, chỉ gửi sau khi xác nhận chính UPN nhận thư đúng người. Không tự chuyển sang địa chỉ khác. Không suy ra khả năng nhận thư từ cờ xác thực tài khoản CE. Gỡ role tại Microsoft không thay cho thao tác khóa cục bộ ở Plane.

### Redis và phiên Django

`grant` là bản ghi xác nhận một lần đăng nhập đã qua kiểm tra. Cùng Redis riêng của Plane, ACL và namespace riêng cho OAuth2 Proxy và bộ kiểm tra, cấm app khác truy cập. Dùng TTL tuyệt đối cùng D, không phục hồi snapshot phiên sau sự cố, giới hạn bộ nhớ và từ chối ghi khi đầy. Không lưu thêm token thô trong grant.

| Khóa | Giá trị và quy tắc |
| --- | --- |
| `plane:v1:ticket:<HMAC-SHA256(cookie)>` | context ngẫu nhiên. Khóa HMAC dành riêng dịch vụ. Chỉ tạo trong callback. |
| `plane:v1:grant:<SHA256(context)>` | sid UUID ngẫu nhiên của lần đăng nhập, digest vé, app, issuer, sub, username, tid, oid, issued_at, D. Bất biến. |
| `plane:v1:flow:<digest(state)>` | Liên kết một lần giữa lần bắt đầu đăng nhập và digest vé đang bị thay thế nếu có. TTL tối đa 5 phút. Không ghi state thô. |
| Phiên Django trong bảng phiên hiện có | Giữ sso_identity_id, sso_version, sso_deadline. Thêm sso_source=app-gateway-v1, sso_sid và sso_subject. Không lưu context, cookie gateway, JWT hay bí mật vào DB. |

**Đổi tài khoản và tranh chấp giữa các tab.** Khi start, lưu liên kết flow với vé gateway hiện tại, nếu có. Tại callback phải khớp state do OAuth2 Proxy xác thực và vé trên trình duyệt vẫn đúng như khi bắt đầu. Trong một thao tác Redis nguyên tử, dùng flow một lần, kiểm tra vé cũ vẫn hoạt động nếu có, hủy cặp khóa của vé cũ rồi tạo cặp mới. Khi vé cũ đã hết hạn, bỏ cookie cũ tại lần start tiếp theo và bắt đầu lại mà không gắn vé cũ. Hai callback thay cùng một vé thì chỉ lần đầu thắng, lần sau không đặt hay xóa cookie. Với hai lần đăng nhập mới từ trình duyệt chưa có vé, mỗi lần là một phiên độc lập. Cookie cuối cùng quyết định yêu cầu tiếp theo, phiên không dùng hết hạn tự nhiên. Sau khi tạo phiên mới, web phát sự kiện thay phiên giữa các tab bằng BroadcastChannel, không gửi sid hoặc context. Mọi socket gắn vé bị thay bị chặn ở lần kiểm tra kế tiếp trong tối đa 60 giây. Không thu hồi các thiết bị khác. Thử đồng thời đổi người, thu hồi, callback lỗi và Live đang mở.

Ghi hai khóa ticket và grant nguyên tử nếu chưa tồn tại và cùng hạn. Đọc phải khớp hai chiều, còn hạn, cùng grant và cùng danh tính. Xóa nguyên tử cả hai khi thu hồi đúng sid, không tái tạo từ vé cũ. Khi lỗi Redis giữa chừng, thiếu một khóa cũng vô hiệu. Khi thay khóa HMAC phải xóa các grant liên quan và buộc đăng nhập mới. Việc kiểm tra lại Live dựa vào grant, không đọc nội dung Redis của OAuth2 Proxy. Xóa vé OAuth đơn lẻ có thể chỉ chặn HTTP mới. Quy trình thu hồi phải vô hiệu cả grant hoặc khóa Identity trong Plane.

### 2.1. API nội bộ

| Endpoint chỉ cho chứng thư Plane API | Đầu vào JSON | Kết quả |
| --- | --- | --- |
| `POST /internal/v1/resolve` | context, request_id | 200 với schema=1, app, sid, issuer, sub, username, tid, oid, issued_at, expires_at=D. |
| `POST /internal/v1/revoke` | context, sid, request_id | 204 khi đã xóa hoặc không còn. 409 nếu sid không khớp. Không thu hồi grant khác. |

Chỉ URL cố định, không theo redirect hoặc proxy môi trường, giới hạn body 8 KiB, kết nối 0,5 giây, tổng 2 giây, không retry ngầm. Mất grant hay hết hạn trả 401, sai quyền 403, hạ tầng lỗi 503. API kiểm kiểu, trường bắt buộc, UUID, URL issuer, app, tenant, miền, giới hạn thời gian, khớp đủ sáu trường danh tính từ header với kết quả và không cache kết quả qua request. Lỗi giao thức trả 503, trường danh tính mâu thuẫn trả 403. Mã tham chiếu không đủ để gọi nội bộ nếu thiếu chứng thư.

## 3. Plane theo thành phần

### API và quản trị

- Tạo `company_sso/config.py` hỗ trợ `SSO_MODE=off|required`, `SSO_EXPECTED_MODE`, `WEB_URL`, `ENTRA_TENANT_ID` và `COMPANY_EMAIL_DOMAIN`. Bản công ty đặt cả hai mode là required. Thêm `GATEWAY_ISSUER`, `GATEWAY_SESSION_ORIGIN` cố định HTTPS, `GATEWAY_CA_FILE`, `GATEWAY_CLIENT_CERT_FILE`, `GATEWAY_CLIENT_KEY_FILE` cho tiến trình API. Tách cấu hình chung và trình nạp client API, worker không giữ private key. Sai mode, issuer, URL, chứng thư hay biến Access cũ còn trong bản required phải chặn phát hành. CE off độc lập không cần cổng hay bí mật, endpoint SSO trả 404. Không có chế độ tự chọn nhà cung cấp.
- Tạo `gateway.py` và kiểu `VerifiedPrincipal` độc lập trong `principal.py`. Mở rộng principal bằng sid, subject, giữ tên trường email dùng UPN chuẩn hóa, display_name có thể trống, expires_at theo D. `SessionGuard` từ chối mặc định theo route, method, view, action, ngoại lệ health nội bộ tối thiểu, kiểm tra CSRF và Origin chính xác trước mọi ghi. Kiểm grant cả bootstrap, chỉ bỏ đòi phiên Django cho đúng route BOOTSTRAP. Không mở lại đăng nhập local của nhân viên, API token, Spaces, public board hoặc bucket. `/api/instances/` dùng cookie quản trị theo tiền tố, chỉ cho phép bootstrap tối thiểu. Giữ bước xác minh quản trị riêng, kiểm InstanceAdmin role 20, khớp identity và phiên admin. Vai trò ở gateway không thay bước này.
- `GET /auth/get-csrf-token/` rồi `GET /api/company-sso/v1/session/` đọc trạng thái. `POST` cùng endpoint session với `intent=initial|resume|interactive` và next_path nội bộ. initial dùng khi chưa có phiên Django và trình duyệt chưa đánh dấu đăng xuất. Ba giá trị intent chỉ diễn đạt ý định của giao diện, không phải chứng cứ bảo mật. Máy chủ luôn đòi grant còn hoạt động và kiểm tra mốc reauth_after. Khi mất cookie Django, initial có thể tạo lại phiên từ grant hợp lệ. Đăng xuất thành công phải hủy grant ở máy chủ nên đổi intent không phục hồi được phiên đó. resume chỉ cho cùng sid, cùng người và version còn hiệu lực, khi phiên cục bộ cần mở lại trong hạn D. Khi sid thay đổi, bỏ phiên Django cũ và buộc mở phiên mới sau khi giao diện đã xóa trạng thái cũ. Phiên không có sso_source mới bị loại kể cả khi trùng email. interactive cần thao tác người dùng sau logout hoặc đổi người. Xoay khóa phiên và CSRF khi đăng nhập.
- Mỗi request kiểm tra lại grant, sso_sid, sub, cặp ID, User, Identity, loại phiên, version, quyền hiện tại và hạn sớm nhất giữa D, hạn cục bộ và hạn phiên Django. Không cộng 10 phút mỗi lần gọi. Xử lý lệch sid trước khi ghi, không lưu lại session đã bị xóa. Giữ kiểm tra tệp từng lần tải, kể cả ảnh trong PDF. Không cấp URL công khai có thể dùng lại.

### Web, Live và kết thúc phiên

- Web phân biệt mất gateway với mất phiên Django. Chỉ thử lại GET an toàn một lần sau xác minh cùng người. 401 từ gateway khóa giao diện và mời đăng nhập lại bằng điều hướng cấp trang. Khi còn nội dung chưa đồng bộ, cảnh báo và cho người dùng xác nhận trước khi rời trang. Không hứa phục hồi bản nháp chưa lưu. Mỗi lần đổi danh tính, hết phiên hoặc logout phải dừng kết nối, hủy yêu cầu đang chờ, tăng generation, bỏ cache store, IndexedDB/Yjs và loại phản hồi cũ. Đồng bộ trạng thái giữa các tab, kiểm tra lại khi online, focus và pageshow. Không gửi context vào JavaScript.
- Live kiểm tra đủ tám header gateway khi mở kết nối. Giữ trong bộ nhớ theo socket, chuyển chúng cùng đúng cookie web, CSRF và Origin chỉ cho Plane API nội bộ qua danh sách đích cố định. Không chuyển tới URL ảnh ngoài hoặc log. Kiểm tra `live-access` khi mở, trước ghi, trước xuất và khi kiểm lại. Ràng buộc user, project, page và read_only. `effective_until` lấy hạn sớm nhất như API. Viết bộ kiểm tra định kỳ để xác minh lại sau tối đa 55 giây và đóng chậm nhất ở giây 60 hoặc đúng hạn sớm hơn, kể cả khi API treo. Mất quyền thì đóng, không ghi bù dưới người khác. Kiểm thử cold load và PDF có ảnh.
- `POST /auth/sign-out/` dùng CSRF, Origin, grant và phiên web khớp. API thu hồi đúng context và sid qua mTLS, xóa phiên web, trả 204. Gateway xóa cookie riêng của Plane khi 204, đưa người dùng tới trang tĩnh đã đăng xuất. Phiên admin chung sid cũng mất hiệu lực. Đăng xuất riêng trang quản trị chỉ kết thúc phiên admin. Không gọi logout toàn Microsoft, Cloudflare hoặc Excel. Gateway đặt cookie đánh dấu đã thoát dành riêng cho host, chỉ để điều hướng về `/signed-out` trong trình duyệt cho đến khi người dùng bấm đăng nhập. Không dùng dấu này để cấp quyền. Chặn GET logout của OAuth2 Proxy. Nếu phiên web đã mất, không thu hồi một grant mới chỉ vì nhận yêu cầu trễ. Nếu revoke timeout, khóa giao diện, xóa phiên web cục bộ và yêu cầu Nginx xóa cookie gateway trên đúng phản hồi logout đã qua CSRF, báo chưa xác nhận đăng xuất toàn bộ, không tự đăng nhập. Vé bị sao chép trước đó có thể còn hiệu lực tới D nếu chưa thu hồi được. Khi nghi lộ vé, dùng khóa Identity khẩn cấp. Khi grant mất, 401 giữ trạng thái đã thoát. Thử chéo hai tab và trường hợp phản hồi đến muộn.
- Nghỉ việc hoặc sự cố khẩn cấp cần khóa Identity bằng lệnh nội bộ, tăng version và xóa mọi phiên Plane, dừng thông báo, gỡ role và khóa tài khoản Entra theo quy trình công ty. Nếu chưa từng có Identity, tạm khóa truy cập host hoặc thu hồi tất cả grant Plane cho đến khi xác nhận Entra đã từ chối cấp mới. Không dựa riêng vào TTL hoặc thời gian lan truyền quyền Microsoft.

### Theo dõi và kiểm tra trước khi phát hành

Đếm permit, deny theo mã lý do, timeout resolve, lỗi chứng thư, số grant, lỗi logout, thời gian đóng socket, độ trễ auth và 5xx theo ứng dụng. Ghi UTC, request_id, ID nội bộ cần thiết và kết quả vào kênh hạn chế. Cấm log cookie, token, context, URL callback có query, toàn bộ header, email đầy đủ, nội dung công việc hoặc thân request. Kiểm tra cả log lỗi proxy, debug, báo lỗi ứng dụng và tracing. Khi mất kiểm soát xác thực, giữ trạng thái từ chối và khóa riêng host Plane.

Bằng chứng cần kèm theo bản phát hành gồm kết quả [ma trận nghiệm thu](2026-12-17-plane-app-gateway-design.md), đối chiếu phiên bản hai kho, chứng cứ đã che dữ liệu nhạy cảm và diễn tập hồi phục. Hành vi chính xác của OAuth2 Proxy, Entra, WebSocket và tệp qua Tunnel cần xác nhận trên Ubuntu. Tài liệu tham chiếu thêm gồm [tùy chọn OAuth2 Proxy](https://oauth2-proxy.github.io/oauth2-proxy/configuration/overview/) và [cách cấu hình role của Entra](https://learn.microsoft.com/en-us/entra/identity-platform/howto-add-app-roles-in-apps).
