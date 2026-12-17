# Thiết kế chi tiết và dữ liệu · Plane qua App Gateway

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Các giao thức mới dưới đây là đề xuất. Tên host, ID, chứng thư và bí mật thực tế nằm ngoài kho mã.

## 0. Phạm vi viết mới từ PR #1

Các ký hiệu R1.1 đến R2.5 trỏ tới từng phát hiện trong bảng nghiệm thu ở mục 6 của đặc tả.

Chỉ kế thừa migration 0001 của PR #3. Các thành phần SSO khác viết trên nền `bc2bcda`. Giữ màn hình, API và bảng lời mời CE. Các giới hạn bổ sung dưới đây áp dụng khi `required`. Chế độ `off` giữ hành vi của PR #1.

| Điểm nối tại PR #1 | Hành vi đích và giới hạn sửa CE |
| --- | --- |
| `apps/api/plane/settings/common.py` và `urls.py` | Đăng ký ứng dụng, URL phiên và tệp. Kiểm tra cả Django và DRF sau khi nạp phiên và danh tính. |
| `authentication/middleware/session.py` | PR #1 chọn cookie theo chuỗi `instances` ở bất kỳ đâu trong URL. Trong required chỉ dùng cookie admin cho tiền tố `/api/instances/` khi đọc và ghi. Thử với slug có chữ instances. Giữ hành vi CE khi off. |
| `authentication/utils/workspace_project_join.py` và `app/views/{workspace,project}/invite.py` | Không chạy `process_workspace_project_invitations` khi đăng nhập. Dùng luồng CE theo mục 2. |
| `app/views/page/live.py` và `apps/live` | Dùng endpoint kiểm quyền trang sẵn có của PR #1. Bổ sung kiểm tra workspace, danh tính và thời hạn cho required. Giữ kết quả gốc khi off. |
| `apps/proxy/Caddyfile.ce` | PR #1 chuyển tiếp trực tiếp Spaces và bucket. Bản required phải chặn các tuyến công khai đó trước khi chuyển tiếp. Tệp riêng đi qua kiểm tra quyền ở API. |
| Web, Admin và editor | Cô lập kiểm tra phiên và hủy kết nối. Cho phép mở trang mời CE ngay cả khi chưa có workspace. |

Sinh danh mục tuyến từ resolver Django và so phần thay đổi trong CI. Phân loại theo view, action và HTTP method. Tuyến chưa duyệt bị từ chối. Dùng quyền theo đối tượng của CE, không duy trì thêm bảng vai trò cho từng URL. Không sao chép danh mục và mã băm PR #3. Kiểm thử các tuyến cây và loại công việc ở cả hai chế độ.

| Đường dẫn sau `/api/workspaces/{slug}/` | Kiểm tra hồi quy bắt buộc |
| --- | --- |
| `projects/{project_id}/issues/tree/` và `projects/{project_id}/issues/tree/rows/` | GET cây và POST lấy các dòng cho Admin, Member, Guest còn quyền dự án trong workspace. Giữ giới hạn dữ liệu theo quyền xem, thứ tự, quan hệ cha con và độ sâu. |
| `projects/{project_id}/issues/tree/type/` | POST gán loại cho Admin hoặc Member dự án còn quyền xem. Với Guest, áp dụng ngoại lệ R2.3 bên dưới. Từ chối loại ngoài workspace. |
| `work-item-types/` và `work-item-types/{id}/` | GET danh sách theo quyền workspace hiện có. Chỉ Admin workspace được POST tạo và PATCH sửa. Giữ ID, tên, biểu tượng và loại mặc định, kể cả loại đã tùy chỉnh. |

Thử riêng người chỉ có vai trò Plane, người đã rời workspace nhưng còn dòng thành viên dự án, và người đã bị khóa. Không trả dữ liệu hay cho phép ghi ở cả ba trường hợp.

**R2.3 · Phân biệt cấp vai trò mới và quyền trên dữ liệu cũ.** Theo `app/permissions/base.py`, `utils/issue_tree.py` và `app/views/issue/tree.py` của PR #1, Guest dự án thông thường không được gán loại. Nếu người đó đồng thời là Admin workspace và là thành viên đang hoạt động của dự án, cho phép gán loại trong phạm vi công việc họ được xem. Admin workspace ngoài dự án không được hưởng ngoại lệ. Không tự nâng vai trò trên bản ghi cũ. Kiểm tra toàn bộ ID trong lô trước khi ghi, từ chối cả lô nếu có việc bị ẩn.

Rà từng action trong `PATCH issues/{id}/`, `POST issues/{id}/sub-issues/` và `draft-to-issue/{id}/` theo `tests/contract/test_tree.py`. Giữ kiểm tra quyền riêng của từng đường, phạm vi cha con, chống vòng lặp và loại cùng workspace. Không mở rộng quyền gán loại thành quyền sửa mọi thuộc tính.

## 1. Hợp đồng của gateway

### 1.1. Cấu hình và trách nhiệm

App Gateway sở hữu một cấu hình Plane tùy chọn, ngang hàng với cấu hình Excel. Đề xuất đặt ở `deploy/ubuntu/plane.compose.yaml`, `config/nginx/plane/`, `config/oauth2-proxy/plane.cfg.example` và `services/plane-session/`. Giữ cấu hình và kiểm thử mặc định riêng. Khi không bật Plane, không cần bí mật, cổng, mạng hoặc dịch vụ mới.

Bộ kiểm tra phiên là dịch vụ nội bộ, tách hai giao diện. Nginx chỉ gọi giao diện đăng nhập và kiểm tra request. Plane API chỉ gọi giao diện kiểm tra hoặc thu hồi mã phiên qua mTLS. Tách CA và khóa riêng theo môi trường, kiểm tra SAN, hạn, chuỗi chứng thư và đúng danh tính dịch vụ ở cả hai đầu. Luân chuyển theo khoảng chồng lấn có hạn rồi loại CA cũ. Chỉ Nginx và bộ kiểm tra dùng mạng đầu vào riêng. OAuth2 Proxy chỉ nhận yêu cầu từ bộ kiểm tra. Không cho trình duyệt gọi trực tiếp OAuth2 Proxy.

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
  B->>G: GET /oauth2/start
  G->>V: Khởi tạo OIDC qua OAuth2 Proxy
  V-->>G: Địa chỉ Entra và cookie CSRF
  G-->>B: Chuyển đến Microsoft
  B->>G: Đăng nhập Microsoft và quay về callback
  G->>V: Callback có state
  V->>O: Xác minh callback, nhận cookie trên đường nội bộ
  V->>O: /oauth2/auth với cookie mới
  O-->>V: Danh tính và ID token
  V->>V: Xác minh vai trò và lưu phiên có hạn cố định
  V-->>G: Cookie host và đường dẫn đã lọc
  G-->>B: 302 về trang đích
  B->>G: POST mở phiên Plane kèm CSRF
  G->>V: Kiểm tra lại cookie và grant
  G->>P: Qua Caddy với 8 header nội bộ
  P->>V: Tra grant qua mTLS
  P->>P: Đối chiếu danh tính, kiểm tra trạng thái và mở phiên Django
  P-->>B: waiting hoặc active
```

1. Công khai đúng GET `/oauth2/start`, `/oauth2/callback` và trang tĩnh `/signed-out`, `/access-denied` không chứa dữ liệu. Bảo vệ mọi đường ứng dụng kể cả tài nguyên tĩnh. Với yêu cầu điều hướng HTML GET chưa đăng nhập, chuyển đến start tối đa một lượt cho mỗi lần điều hướng. Chỉ chấp nhận đường nội bộ đã chuẩn hóa, loại URL tuyệt đối, dấu gạch chéo kép, mã hóa lồng, ký tự điều khiển, backslash, đường đăng nhập và query nhạy cảm. Mặc định về `/`. Callback phải kiểm lại đích. Lỗi hiện trang dừng có nút thử lại. Không chuyển hướng API, thao tác ghi, tải tệp, WebSocket hay fetch đến Microsoft.
2. Bộ kiểm tra chuyển đúng cookie CSRF của OAuth2 Proxy khi dịch vụ gọi start/callback nội bộ. Không tự theo redirect upstream. Chỉ chấp nhận Location đến đúng endpoint Entra khi start và đường tương đối hợp lệ sau callback. Sau callback thành công, lấy đúng một cookie phiên mới, gọi `/oauth2/auth?allowed_groups=Plane.Access` với query do dịch vụ ấn định trước khi trả cookie cho trình duyệt. Chỉ tạo bản ghi phiên sau khi callback và danh tính đã được xác minh. Trùng cookie, phản hồi sai hình thức, thiếu trường hoặc lưu thất bại thì hủy kết quả.
3. Mỗi lần kiểm tra, gọi cùng đường nội bộ với tham số role cố định, yêu cầu xác minh thành công ở OAuth2 Proxy và kiểm ID token bằng thư viện OIDC. Cố định issuer tenant v2, audience duy nhất là client đã cấu hình, chữ ký RS256, kid, nbf, iat, exp, sub không rỗng, tid đúng tenant, oid và tid là UUID hợp lệ khác zero. Chỉ lấy khóa theo metadata HTTPS đã cấu hình, cấm URL do token cung cấp. Cache khóa tối đa một giờ, làm mới có giới hạn khi gặp kid mới, không dùng khóa quá hạn khi lỗi. Ngân sách sai số tổng giữa Entra và DB là 30 giây, gồm cả độ lệch của gateway, không cấp thêm 30 giây cho mỗi chặng. Không cộng vào hạn cuối. Nonce và state được OAuth2 Proxy xác minh khi đổi code.
4. `roles` là mảng chuỗi có phần tử bằng chính xác `Plane.Access`. So sub với `X-Auth-Request-User` và UPN với `X-Auth-Request-Preferred-Username`. UPN là giá trị `preferred_username` theo hợp đồng tenant, phải dạng địa chỉ công ty hợp lệ, một @, miền trùng toàn bộ sau chuẩn hóa chữ thường, không nhận khách dạng #EXT#. Đối chiếu với danh sách UPN quản lý khi cấp quyền. Bất đồng thì từ chối. Các trường này có thể thay đổi, xem [Microsoft về sub, oid và preferred_username](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference).
5. Cookie `__Host-plane_gateway`, Secure, HttpOnly, SameSite=Lax, Path=/, không Domain, Redis store, expire 10m, refresh 0. Vé là cookie tham chiếu của OAuth2 Proxy. Tính hạn tuyệt đối `D = min(exp, iat + 600, thời điểm bắt đầu xử lý callback + 600)` theo giây UTC. Token có iat cũ sẽ rút ngắn phiên. Từ chối nếu D đã qua. Không tạo lại hoặc gia hạn grant bằng kiểm tra thông thường.

**R1.5 · Đăng nhập qua nhiều tab.** Mỗi `GET /oauth2/start` dùng state, nonce, PKCE và CSRF của OAuth2 Proxy. Mỗi callback hợp lệ có thể tạo phiên riêng. Không điều phối các tab.

Các tab cùng hồ sơ dùng cookie hiện hành. Khi sid, danh tính và phiên Django không còn khớp, từ chối yêu cầu, xóa trạng thái cũ và tải lại. Đăng xuất chỉ thu hồi phiên tương ứng. Phiên khác và Live gắn với phiên đó có thể còn hiệu lực tới D hoặc khi bị thu hồi riêng.

### 1.3. Chuyển tiếp và mã lỗi

Nginx dùng [auth_request](https://nginx.org/en/docs/http/ngx_http_auth_request_module.html) nội bộ, không chuyển body. Bộ kiểm tra chỉ gửi cookie gateway đến OAuth2 Proxy. Yêu cầu 202, đối chiếu danh tính với grant và hạn trước khi trả 204 kèm header. Ánh xạ lỗi riêng của auth_request sang 503 khi cần. Kiểm tra mã HTTP và body thực tế.

**R2.4 · Phân biệt lỗi hạ tầng và hết phiên.** [Bộ đọc phiên OAuth2 Proxy](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/middleware/stored_session.go) có thể mất phiên khi đọc Redis lỗi. [AuthOnly](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/oauthproxy.go) khi đó có thể trả 401. Bộ kiểm tra áp dụng bảng sau trước khi quyết định chuyển hướng.

| Trạng thái | Phản hồi ra ngoài |
| --- | --- |
| Thiếu vé, hết hạn D hoặc không còn grant sau khi xác nhận kho hoạt động | 401. Chỉ điều hướng trang HTML theo quy tắc ở trên. |
| Sai tenant, miền hoặc vai trò | 403. Không tự đăng nhập lại. |
| Không xác minh được trạng thái kho, lỗi đọc, dữ liệu nửa chừng hoặc timeout | 503. Không gọi Plane hoặc tự đổi cookie. |
| Grant còn hạn, OAuth2 Proxy trả 401 không rõ nguyên nhân | 503. Không chuyển tiếp lệnh xóa cookie từ phản hồi nội bộ. Cho phép thử lại thủ công hoặc chủ động bắt đầu lượt xác thực mới qua đường đăng nhập chuẩn. |

| Header vào Plane | Quy định |
| --- | --- |
| `X-Gateway-Subject` | sub nguyên dạng, phân biệt hoa thường |
| `X-Gateway-Issuer` | Issuer cố định đã xác minh |
| `X-Gateway-Username` | UPN đã chuẩn hóa |
| `X-Gateway-App` | Đúng `plane` |
| `X-Request-ID` | Nginx tạo 32 chữ số hex cho từng yêu cầu, chuyển sang UUID khi ghi audit |
| `X-Gateway-Tenant-Id`, `X-Gateway-Object-Id` | Hai UUID chữ thường dạng chuẩn, chỉ cho Plane |
| `X-Gateway-Context` | Mã tham chiếu 32 byte theo mục 2, chỉ cho Plane, không đưa về trình duyệt |

- Bỏ toàn bộ header đến theo mặc định. Loại mọi biến thể của `X-Gateway-*`, `X-Auth-Request-*`, `Cf-Access-*`, Forwarded và ID do client tự đặt. Từ chối Authorization, X-API-Key, cookie bảo mật lặp, tên mơ hồ, header trùng hoặc nối bằng dấu phẩy ở trường định danh. Chặn Host lạ và đường dẫn gây khác biệt parser. Chỉ tin Host và giao thức HTTPS đã cấu hình. Thực hiện cả trên callback và Upgrade.
- Dựng lại danh sách cần thiết cho CE gồm Accept, Content-Type, Origin, Referer cùng nguồn, X-CSRFToken, Range, If-Range, If-None-Match, If-Modified-Since và các trường thương lượng nội dung cần thiết. Để proxy quản lý framing. Bộ kiểm tra lọc Cookie riêng cho upstream theo đường dẫn gốc do Nginx truyền nội bộ. Chỉ giữ `csrftoken` và tối đa một trong `session-id` hoặc `admin-session-id` theo quy tắc tiền tố admin tại mục 0. Đường Live chỉ nhận cookie web và CSRF. Không chuyển cookie OAuth, Access hay cookie dịch vụ khác. Cookie phản hồi từ ứng dụng không được đặt tên dành riêng của gateway. Tắt cache dữ liệu cá nhân và X-Accel-Redirect. Caddy gỡ header nhạy cảm trước khi chuyển Web, Admin hay tệp tĩnh. Không chép header vào URL.
- Chỉ cho phép [WebSocket Upgrade](https://nginx.org/en/docs/http/websocket.html) trên GET `/live/collaboration` với Origin chính xác, HTTP/1.1 và trường đàm phán WebSocket hợp lệ. `POST /live/pdf-export/` dùng HTTP thường và CSRF. Chấp nhận biến thể dấu / cuối đã được router thực tế hỗ trợ sau kiểm thử. Chặn Live path khác trừ health nội bộ. Giữ giới hạn body, multipart, Range, streaming của tệp và timeout phù hợp. Đối chiếu header thật của CE và mở rộng theo từng route qua review nếu cần.
- `401 GATEWAY_SESSION_REQUIRED` yêu cầu xác thực lại qua điều hướng web, `403 ACCESS_DENIED` không tự thử lại, `503 IDENTITY_UNAVAILABLE` hiển thị thử lại có chủ đích. JSON `{code, request_id}` và no-store cho lỗi API, không trả HTML login. Giữ lỗi Plane `NO_SESSION`, `SESSION_EXPIRED`, `409 LINK_REQUIRED` và `429` kèm Retry-After. Không biến lỗi phân quyền thành đăng nhập lặp.

## 2. Database design

### PostgreSQL

Dùng lại tên ứng dụng Django `company_sso`, hai tên bảng cũ và khóa định danh đã phát hành. Đề xuất giữ nguyên byte của `apps/api/plane/company_sso/migrations/0001_initial.py` tại `9140d3b`, SHA-256 `fe2a6d6ec74d8293c7dd116e201e06ebbb6fb096b9c566b74ab35a02ba4a1287`. Migration phụ thuộc `db.0126_work_item_tree` và mô hình User đã cấu hình. Tạo lại gói Python và mô hình từ hợp đồng bên dưới. Không tạo migration 0001 khác cùng tên.

| Trạng thái DB đầu vào | Kết quả phải đạt |
| --- | --- |
| Cài mới hoặc DB PR #1 chưa có SSO | Chạy các migration phụ thuộc rồi tạo hai bảng, chỉ mục và trigger bằng 0001. Chạy 0002. Trên bản cài trống, tạo quản trị viên đầu tiên bằng luồng khởi tạo CE trong môi trường cô lập trước khi mở cổng. Trên DB PR #1 dùng quản trị viên sẵn có. Xác minh và liên kết thủ công đúng tài khoản với tenant và object ID qua lệnh nội bộ trước khi nhận lưu lượng required. Không tự nhận tài khoản qua email. |
| DB PR #3, 0001 đã áp dụng | So lịch sử Django, bảng, ràng buộc, chỉ mục và trigger. Chỉ áp dụng 0002. Bảo toàn dữ liệu và buộc đăng nhập lại. |
| DB đã có 0002 | Chạy lại không đổi dữ liệu hay schema. Quay lui giữ cột nullable, thử trên bản sao và hạn chế đường vào theo mục 4 của đặc tả. |
| Bảng và lịch sử không khớp, migration lạ hoặc thiếu trigger | Dừng trước khi ghi. Không dùng migrate --fake, không xóa bảng, không sửa lịch sử hoặc khôi phục đè dữ liệu. |

Migration `company_sso.0002_identity_reauth_after` chỉ thêm một cột nullable vào Identity. Dùng makemigrations và cập nhật tệp khóa. Không tạo bảng, thay User, bảng thành viên hay khóa ngoại. So schema và dữ liệu theo ID trên Ubuntu. Sơ đồ chỉ thể hiện quan hệ dùng trong vận hành mới.

```mermaid
erDiagram
  USER ||--o| IDENTITY : owns
  WORKSPACE ||--o{ WORKSPACE_MEMBER_INVITE : scopes
  PROJECT ||--o{ PROJECT_MEMBER_INVITE : scopes
  WORKSPACE ||--o{ WORKSPACE_MEMBER : contains
  PROJECT ||--o{ PROJECT_MEMBER : contains
  USER ||--o{ WORKSPACE_MEMBER : joins
  USER ||--o{ PROJECT_MEMBER : joins
```

| Bảng | Trường và ràng buộc phải bảo toàn |
| --- | --- |
| `company_sso_identities` | id UUID PK, (tenant_id, object_id) duy nhất, user_id 1:1 PROTECT, created_at, last_login_at, disabled_at, session_version dương mặc định 1. Thêm `reauth_after` timestamptz mặc định NULL. Tra theo cặp ID, không thêm chỉ mục. |
| `workspace_member_invites` và `project_member_invites` | Bảng CE hiện có. Dùng email chuẩn hóa, phạm vi, created_by, role, token, accepted và responded_at theo luồng gốc. Không tạo bản sao hay thêm khóa ngoại tới Identity. |
| `company_sso_invitations` | Bảng lịch sử của 0001. Giữ khai báo model, ràng buộc và chỉ mục để Django không sinh DeleteModel. Không dùng để nhận, gửi hoặc cấp quyền. Giữ nguyên quy tắc CASCADE của 0001 khi xóa đích. |

**Chuyển đổi lời mời.** Khi kiểm tra trước chuyển đổi, chỉ đọc hai nguồn và hàng đợi thư. Nếu còn lời mời mở của PR #3, dừng chuyển để người quản trị quyết định, ghi lại danh sách cần mời lại và đóng lời mời bằng bản cũ sau khi được duyệt. Chỉ giữ lời mời CE còn đúng người, đúng quyền và chưa phản hồi sau đối soát. Không nhập tự động giữa hai nguồn. Khi đã dừng ghi, kiểm tra lại trước khi đổi bản. Khi quay lui, đối soát cả các lời mời CE mới và tác vụ còn chờ, không khôi phục lời mời đã đóng hay phát lại thư. Không ghi danh tính hoặc mã mời vào Git.

**R1.3 · Chống dùng lại vé trước khi khóa.** Cập nhật `reauth_after` và tăng `session_version` khi khóa, mở lại, đổi hoặc thu hồi địa chỉ, liên kết thủ công hay thu hồi mọi phiên. Không đặt mốc khi tự tạo tài khoản lần đầu. Sau khi giữ đủ khóa, lấy [clock_timestamp() của PostgreSQL](https://www.postgresql.org/docs/current/functions-datetime.html) trong cùng giao dịch, không lấy giờ bắt đầu giao dịch. Khi mở lại, ghi mốc mới vào `Identity.reauth_after`. Nếu `disabled_at` có giá trị thì luôn từ chối, kể cả khi gateway vẫn xác nhận phiên.

Nếu có mốc, yêu cầu `iat > mốc + 30 giây`. Dùng iat trong ID token Entra đã xác minh, so theo UTC không làm tròn giảm mốc. Plane API áp dụng khi mở hoặc dùng phiên Django, đăng nhập quản trị và kiểm tra lại Live. Gateway không lưu mốc này. Kiểm tra lại dưới khóa trước khi cấp phiên. Nếu token quá cũ, yêu cầu xác thực mới sau khoảng an toàn. Nếu sai số thực vượt ngân sách hoặc mất thông tin đồng bộ giờ, dừng cấp và xác minh phiên, báo 503. Không gia hạn D.

**R1.4 · Đăng nhập lần đầu và khóa tài khoản.** Khóa, mở lại, liên kết và mở phiên dùng chung khóa giao dịch theo cặp UUID trước khi tra Identity. Nếu chưa có hàng, lệnh khóa trả “Chưa có tài khoản Plane”, không ghi dữ liệu. Sau giao dịch, người còn quyền vẫn có thể đăng nhập. Xem mục 3.

**Tính nhất quán.** Sau khi tra grant thành công, dùng DB chính và giao dịch trong `identity.py`, `locks.py`, `sessions.py`. Sau khi lấy khóa giao dịch theo cặp ID, khóa các hàng liên quan theo thứ tự Identity → User → Workspace → Project → WorkspaceMember → ProjectMember → lời mời workspace → lời mời dự án → phiên, trong mỗi nhóm tăng dần theo khóa chính. Bỏ qua nhóm không liên quan. Sau khi khóa, xác nhận active, chưa bị che, không phải bot, email khớp, không bị khóa. Khi chưa có liên kết và địa chỉ chưa ai dùng, chỉ POST mở phiên hợp lệ được tạo User có mật khẩu không dùng được, Profile và Identity. Tranh chấp unique phải rollback rồi đọc lại đúng cặp, không nhận tài khoản cùng email khác cặp. Kiểm tra lại hạn và phiên bản trước khi lưu phiên. Không giữ khóa DB trong khi gọi mạng. Đăng nhập thất bại không lưu phiên trong middleware phản hồi.

Trigger `company_sso_identity_immutable` bảo vệ liên kết đã tạo. Trùng địa chỉ với tài khoản chưa liên kết hoặc cặp khác trả 409. Cùng cặp nhưng UPN đổi thì khóa liên kết, tăng version và thu hồi phiên theo quy tắc ở trên. Quản trị viên đối soát bằng `sso_identity` với xem trước, xác nhận và audit. Không thay oid theo địa chỉ. Tài khoản được cấp lại phải có quyền và lời mời mới. Đối chiếu ID quản trị cũ trước khi chuyển, không tạo quản trị viên thay thế.

**R2.1 · Cấp lại email.** Xác nhận người mới có oid khác. Khóa liên kết cũ và thu hồi phiên. Trước khi giải phóng địa chỉ, thu hồi lời mời CE còn mở theo địa chỉ chuẩn hóa ở cả hai bảng và theo ID người gửi, đối soát thư đã xếp hàng. Chặn mời mới trong lúc chuyển bằng cùng khóa trên tài khoản. Nếu chưa đối soát được, dừng. Lệnh nội bộ cho xem trước, yêu cầu xác nhận cặp ID, User ID và phiên bản. Trong giao dịch, xác nhận lại trạng thái khóa và tính duy nhất, thay địa chỉ cũ bằng địa chỉ duy nhất dưới miền `.invalid`. Xóa trạng thái xác minh email khi đổi địa chỉ. Ghi nhật ký không chứa email đầy đủ. Giữ tác giả và tài khoản cũ. Người mới đăng nhập với oid mới nhận tài khoản chờ mời. Không cho người dùng tự đổi địa chỉ để nhận lời mời.

**Trước khi chuyển và quay lui.** So ba địa chỉ theo mục 4 của đặc tả bằng truy vấn chỉ đọc. Thử đăng nhập hai chiều trên bản sao cô lập. Khi lệch, dừng trước khi ghi, giữ nguyên liên kết và lời mời. Nếu đang quay lui, giữ host đóng và dùng đường cứu hộ nội bộ.

### API của mô-đun SSO

Tiền tố `/api/company-sso/v1/`. Lấy chủ thể từ phiên và kiểm tra phạm vi phía máy chủ.

| Đường dẫn tương đối | Hợp đồng |
| --- | --- |
| `session/` | GET và POST theo mục 3. Trả `waiting` khi chưa có workspace hoạt động hoặc `active` khi đã có, cùng redirect_to nội bộ an toàn. |
| `assets/{asset_id}/` | POST tải tệp lên sau khi kiểm tra chủ thể, phạm vi, loại tệp và giới hạn kích thước. Không cho phép truy cập bucket trực tiếp. |
| `live/pdf-authorize/` | POST nội bộ dành riêng cho Live theo R1.6. |

### Lời mời và quyền thành viên của CE

Đăng nhập và mở lại phiên không được tạo thành viên. Chặn nhân viên tạo workspace qua cả giao diện và API. Giữ chức năng tạo của quản trị hệ thống tại `license/api/views/workspace.py`. Tài khoản chờ chỉ dùng hồ sơ tối thiểu, trạng thái phiên, danh sách workspace rỗng, đăng xuất và lời mời của chính mình. Không thêm dịch vụ mời, tác vụ gửi thư hoặc lịch hết hạn riêng.

| Đường CE sau `/api/` | Điều kiện ở chế độ required |
| --- | --- |
| `workspaces/{slug}/invitations/` và chi tiết | Admin workspace mời đúng tài khoản đã liên kết, đang hoạt động. Giữ thao tác quản lý của CE. Hiển thị vai trò hiện tại. Kiểm tra lại trong DB khi chấp nhận. |
| `workspaces/{slug}/invitations/{pk}/join/` | Chỉ người đã đăng nhập đúng địa chỉ được xem và phản hồi. POST cần token hợp lệ và `accepted` kiểu boolean. GET không cấp quyền. |
| `users/me/workspaces/invitations/` | Giữ `can_claim_invites_by_email` cho cả GET và POST. Không tự đặt `is_email_verified` từ UPN. Chỉ xử lý các ID đã chọn và còn hợp lệ của người nhận, kể cả khi nhận theo lô. |
| `workspaces/{slug}/projects/{project_id}/join/{pk}/` | Với lời mời CE đã đối soát, kiểm tra đúng người, dự án và thành viên workspace còn hiệu lực cả khi xem lẫn khi nhận. POST cần token. `ProjectJoinEndpoint` của PR #1 có nhánh thêm hoặc kích hoạt thành viên workspace. Trong required không chạy nhánh đó. |
| `users/me/workspaces/{slug}/projects/invitations/` và API thành viên dự án | GET giới hạn theo người, workspace đang hoạt động và quyền hiện tại. POST với `project_ids` là tự tham gia theo quyền CE. Giữ quyền tự tham gia dự án Public và giới hạn của CE với dự án riêng tư. Quản trị viên thêm thành viên workspace qua `projects/{project_id}/members/`. |

**Một lần cấp quyền.** Trong cùng giao dịch, khóa theo thứ tự đã nêu, đọc lại quyền của người mời, người nhận, đích và lời mời chưa xóa, chưa phản hồi. Từ chối sai phạm vi, sai địa chỉ, người đã mất quyền hoặc lời mời bị thu hồi. Chỉ thao tác đồng ý rõ ràng mới ghi thành viên và hoàn tất lời mời. Sau khi ghi thành công, làm mới cache quyền. Từ chối, gọi lại hay nhận đồng thời không được cấp thêm quyền hoặc ghi đè vai trò hiện có. Khi gỡ thành viên, vô hiệu các lời mời còn mở trong phạm vi đó, kể cả dự án con. Muốn trở lại workspace cần lời mời mới. Kiểm tra cả khi bỏ qua giao diện.

**Giao diện và gửi thư.** Tận dụng `/invitations` cho email đã xác minh và `/workspace-invitations/` cho liên kết có token. Đề xuất thử với SMTP tắt. Không tự đổi cấu hình thư đang dùng. Quản trị viên dùng nút sao chép `invite_link` của CE và chuyển riêng cho người nhận. Nếu phải đăng nhập lại, hướng dẫn mở lại liên kết sau khi đăng nhập. Dùng `Referrer-Policy: no-referrer` trên trang mời. Loại query chứa token khỏi state, next_path, log và theo dõi lỗi. Không trả mã mời trong phản hồi công khai hoặc nội dung thông báo xem trước. Chỉ bật thư CE sau khi đối soát địa chỉ nhận và cấu hình gửi. Không cam kết thu hồi thư CE đã gửi hoặc tự kiểm tra lại quyền tại worker.

**R2.2 · Vai trò hợp lệ khi cấp quyền dự án.** Đối chiếu quyền người cấp và vai trò người nhận khi liệt kê và nhận lời mời còn hiệu lực, thêm trực tiếp hay đổi quyền. Kiểm tra lại dưới khóa trước khi ghi. Từ chối lời mời mất hiệu lực.

**Giới hạn đề xuất.** [Giao diện PR #1](https://github.com/maxuanquang/plane/blob/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833/apps/web/components/project/send-project-invitation-modal.tsx#L98-L103) gọi `bulkAddMembersToProject`. Giữ luồng này. [API mời dự án qua thư](https://github.com/maxuanquang/plane/blob/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833/apps/api/plane/app/views/project/invite.py#L73-L127) đọc `.role` trên QuerySet rồi gọi `.delay()` trên danh sách. Chưa mở POST tạo lời mời ở `workspaces/{slug}/projects/{project_id}/invitations/` trong `required`. Tách việc sửa hai lỗi CE này. Không chặn mời workspace, thu hồi lời mời hay tự tham gia dự án theo quyền CE.

| Vai trò workspace của người nhận | Guest dự án (5) | Member dự án (15) | Admin dự án (20) |
| --- | --- | --- | --- |
| Guest (5) | Cho phép | Từ chối | Từ chối |
| Member (15) | Cho phép | Cho phép | Cho phép |
| Admin (20) | Từ chối | Từ chối | Cho phép |

Không có thành viên workspace hợp lệ thì từ chối cả ba. Ma trận chỉ áp dụng khi cấp quyền. Không tự sửa dữ liệu cũ theo ma trận, xem ngoại lệ gán loại ở mục 0.

**R1.1 · Chống ghi lại quyền cũ.** Các thao tác lưu tùy chọn workspace và dự án chỉ được ghi những cột có trong yêu cầu thuộc danh sách cho phép. Workspace chỉ có `view_props`. Dự án có `view_props`, `default_props`, `preferences` và `sort_order`. Đọc lại các hàng liên quan dưới khóa, kiểm tra đúng người, phạm vi, quyền hiện tại, chưa xóa và đang hoạt động. Cập nhật có điều kiện trên chính hàng đó. Nếu không cập nhật được đúng một hàng, hủy giao dịch. Không lưu toàn bộ đối tượng đã đọc từ trước, không ghi role, is_active hay khóa ngoại. Chặn `reactivate_workspace_member` theo email ngay khi vào lệnh trong required, kể cả lệnh chạy ngoài HTTP.

### Redis và phiên Django

OAuth2 Proxy giữ vé gốc trong Redis riêng của Plane. Bộ kiểm tra chỉ thêm một bản ghi `grant` cho mỗi lần đăng nhập. Tách quyền và vùng khóa của hai dịch vụ. Giới hạn bộ nhớ, từ chối ghi khi đầy, không khôi phục snapshot phiên. Vé OAuth2 Proxy có thể còn sau D nhưng không đủ để vào ứng dụng.

| Khóa | Giá trị và quy tắc |
| --- | --- |
| `plane:v1:grant:<SHA256(context)>` | sid UUID ngẫu nhiên, app, issuer, sub, username, tid, oid, issued_at, D. Bất biến, không lưu cookie hoặc token thô. |
| Phiên Django trong bảng phiên hiện có | Dùng tên trường tương thích sso_identity_id, sso_version, sso_deadline. Thêm sso_source=app-gateway-v1, sso_sid và sso_subject. Không lưu context, cookie gateway, JWT hay bí mật vào DB. |

Bộ kiểm tra tính `context = base64url(HMAC-SHA256(K, cookie))` không padding trên giá trị duy nhất, nguyên vẹn của cookie phiên OAuth2 Proxy. Khóa K ngẫu nhiên dành riêng cho Plane theo môi trường. Chỉ callback hợp lệ được tạo grant với điều kiện khóa chưa tồn tại và hạn tuyệt đối D trong một lệnh. Mỗi yêu cầu tính lại context từ cookie để tra cùng bản ghi. API nội bộ tra bằng context qua mTLS. Khi thu hồi, so sid và xóa nguyên tử. Không tái tạo từ vé cũ. Đổi K phải hủy các grant cũ để ngắt cả Live. Thử cookie đã sao chép sau logout, cookie thay đổi, mất Redis và thu hồi đồng thời với resolve.

### API nội bộ

| Endpoint chỉ cho chứng thư Plane API | Đầu vào JSON | Kết quả |
| --- | --- | --- |
| `POST /internal/v1/resolve` | context, request_id | 200 với schema=1, app, sid, issuer, sub, username, tid, oid, issued_at, expires_at=D. |
| `POST /internal/v1/revoke` | context, sid, request_id | 204 khi đã xóa hoặc không còn. 409 nếu sid không khớp. Không thu hồi grant khác. |

Chỉ URL cố định, không theo redirect hoặc proxy môi trường, giới hạn body 8 KiB, kết nối 0,5 giây, tổng 2 giây, không retry ngầm. Mất grant hay hết hạn trả 401, sai quyền 403, hạ tầng lỗi 503. API kiểm kiểu, trường bắt buộc, UUID, URL issuer, app, tenant, miền, giới hạn thời gian, khớp đủ sáu trường danh tính từ header với kết quả và không cache kết quả qua request. Lỗi giao thức trả 503, trường danh tính mâu thuẫn trả 403. Mã tham chiếu không đủ để gọi nội bộ nếu thiếu chứng thư.

## 3. Plane theo thành phần

### API và quản trị

- Tạo `company_sso/config.py` hỗ trợ `SSO_MODE=off|required`, `SSO_EXPECTED_MODE`, `WEB_URL`, `ENTRA_TENANT_ID` và `COMPANY_EMAIL_DOMAIN`. Bản công ty đặt cả hai mode là required. Thêm `GATEWAY_ISSUER`, `GATEWAY_SESSION_ORIGIN` cố định HTTPS, `GATEWAY_CA_FILE`, `GATEWAY_CLIENT_CERT_FILE`, `GATEWAY_CLIENT_KEY_FILE` cho tiến trình API. Tách cấu hình chung và trình nạp client API, worker không giữ private key. Sai mode, issuer, URL, chứng thư hay biến Access cũ còn trong bản required phải chặn phát hành. CE off độc lập không cần cổng hay bí mật, endpoint SSO trả 404. Không có chế độ tự chọn nhà cung cấp.
- `gateway.py` trả `VerifiedPrincipal` gồm các trường đã xác minh theo mục 2. `SessionGuard` áp dụng danh mục ở mục 0. Chỉ ngoại lệ health nội bộ tối thiểu. Khởi tạo phiên cần grant nhưng chưa cần phiên Django. Đóng đăng nhập local của nhân viên, API token, Spaces, bảng công khai và bucket. `/api/instances/` dùng cookie quản trị, chỉ mở tối thiểu cho khởi tạo.

**R2.5 · Quản trị hệ thống.** API chỉ cho cấp InstanceAdmin khi liên kết đúng người đã đối soát, đang hoạt động và đã có mật khẩu dùng được. Không cấp mật khẩu tạm hoặc mở tự đặt lại. Đăng nhập quản trị cần grant, CSRF, mật khẩu CE và InstanceAdmin role 20. Tạo phiên quản trị riêng. Kiểm tra lại vai trò từng yêu cầu. Giữ đường cứu hộ trước khi đóng phiên quản trị cuối cùng.

- Đọc trạng thái bằng GET `/api/company-sso/v1/session/`. Dùng một POST cùng URL để mở phiên với CSRF và next_path nội bộ. Máy chủ quyết định theo grant, `reauth_after` và phiên Django. Khi còn phiên, chỉ tiếp tục nếu cùng sid, người dùng, nguồn và phiên bản. Khi mất cookie Django, cho mở lại trong hạn grant hợp lệ. Khi phát hiện đổi phiên, từ chối lần gọi cũ và hủy trạng thái cũ. Sau logout hoặc đổi người, chờ người dùng chủ động đăng nhập. Xoay phiên và CSRF khi đăng nhập.
- Mỗi request kiểm tra lại grant, sso_sid, sub, cặp ID, User, Identity, loại phiên, version, quyền hiện tại và hạn sớm nhất giữa D, hạn cục bộ và hạn phiên Django. Không cộng 10 phút mỗi lần gọi. Xử lý lệch sid trước khi ghi, không lưu lại session đã bị xóa. Giữ kiểm tra tệp từng lần tải, kể cả ảnh trong PDF. Không cấp URL công khai có thể dùng lại.

### R1.6 · Luồng CSRF giữa Web, Admin, API và Live

Dùng lớp HTTP chung cho các yêu cầu cùng nguồn, kể cả dịch vụ cây và SDK. Gọi `GET /auth/get-csrf-token/` qua gateway để nhận `csrf_token` trước POST mở phiên. Gắn [X-CSRFToken theo hướng dẫn Django](https://docs.djangoproject.com/en/5.2/howto/csrf/) cho mọi POST, PUT, PATCH và DELETE, kể cả `tree/rows/`, `tree/type/` và yêu cầu gửi tệp. Biểu mẫu HTML dùng trường CSRF của Django. Không gửi mã ra ngoài origin. Sau mỗi lần đăng nhập web hoặc quản trị, xoay phiên hay đổi tài khoản, loại mã cũ, chặn gửi trong lúc lấy lại mã mới. Mỗi tab phải xác minh lại danh tính trước khi dùng mã mới cho thao tác của người dùng. Không phát lại thao tác ghi bị từ chối.

Trong required, API dùng kiểm tra CSRF chuẩn của Django cùng Origin chính xác kể cả trên view DRF và trước khi có phiên Django. Lỗi trả 403 trước thao tác nghiệp vụ. `POST /live/pdf-export/` phải chuyển đúng mã do trình duyệt gửi, Origin, cookie web, cookie CSRF, tám header nội bộ và ID trang tới `POST /api/company-sso/v1/live/pdf-authorize/` chỉ cho Live trên mạng riêng. Chặn URL này từ trình duyệt tại gateway và Caddy. API kiểm CSRF, phiên, định danh, quyền xem và xuất đúng trang. Chỉ dựng PDF sau khi được phép. Thiếu mã thì từ chối, không lấy giá trị từ cookie để tự tạo header cho PDF. Không dùng GET kiểm quyền trang thay cho bước này. Mỗi ảnh riêng vẫn phải qua kiểm tra quyền.

WebSocket kiểm tra Origin, grant và phiên khi mở kết nối. Thông điệp xác thực đầu tiên gửi mã CSRF của Web, không đặt trong URL. Khi Live gọi API để lưu trang theo luồng CE, chuyển mã cùng cookie của kết nối tương ứng. Không nhận nội dung trước khi xác thực thành công. Nếu phát hiện đổi tài khoản hoặc mã hết hiệu lực, hủy yêu cầu và đóng socket cũ trước khi gửi tiếp. Endpoint nội bộ xác minh quyền xuất PDF chỉ nhận yêu cầu từ Live qua chứng thư riêng. Chứng thư này không được phép gọi resolve hoặc revoke của gateway.

### Web, Live và kết thúc phiên

- Chỉ thử lại GET an toàn một lần sau khi xác minh cùng người. Khi hết phiên, khóa giao diện và cảnh báo nội dung chưa đồng bộ trước khi rời trang. Khi đổi người, hết phiên hoặc đăng xuất, dừng kết nối, hủy yêu cầu đang chờ, bỏ phản hồi cũ và xóa dữ liệu phiên khỏi store và IndexedDB/Yjs. Xác minh lại lúc kích hoạt tab, khôi phục trang hoặc có mạng trở lại. Không đưa context vào JavaScript.
- Live kiểm tra đủ tám header gateway khi mở kết nối. Giữ trong bộ nhớ theo socket, chuyển chúng cùng đúng cookie web, CSRF và Origin chỉ cho Plane API nội bộ qua danh sách đích cố định. Không chuyển tới URL ảnh ngoài hoặc log. Kiểm tra `live-access` khi mở kết nối và định kỳ. Kiểm tra quyền xuất riêng theo R1.6. Ràng buộc user, project, page và read_only. `effective_until` lấy hạn sớm nhất như API. Viết bộ kiểm tra định kỳ để xác minh lại sau tối đa 55 giây và đóng chậm nhất ở giây 60 hoặc đúng hạn sớm hơn, kể cả khi API treo. Khi phát hiện mất quyền thì đóng kết nối và không tự kết nối lại bằng phiên cũ. Kiểm thử cold load và PDF có ảnh.

**R1.2 · Giữ cơ chế cộng tác của PR #1.** Giữ đồng bộ Yjs, cập nhật tiêu đề và lưu sau khoảng chờ 10 giây. Yêu cầu HTTP vẫn cần phiên, CSRF và quyền. Không tách hay xác minh từng thay đổi trước khi gộp.

Nội dung đã gộp trong khoảng chờ kiểm tra có thể được lưu chung. Thử hai người cùng sửa, sau đó cho một người hết phiên, mất quyền và kết nối lại.

- `POST /auth/sign-out/` dùng CSRF, Origin, grant và phiên web khớp. API thu hồi đúng context và sid qua mTLS, xóa phiên web, trả 204. Gateway xóa cookie riêng của Plane khi 204, đưa người dùng tới trang tĩnh đã đăng xuất. Phiên admin chung sid cũng mất hiệu lực. Đăng xuất riêng trang quản trị chỉ kết thúc phiên admin. Không gọi logout toàn Microsoft, Cloudflare hoặc Excel. Gateway đặt cookie đánh dấu đã thoát dành riêng cho host, chỉ để điều hướng về `/signed-out` trong trình duyệt cho đến khi người dùng bấm đăng nhập. Không dùng dấu này để cấp quyền. Chặn GET logout của OAuth2 Proxy. Nếu phiên web đã mất, không thu hồi một grant mới chỉ vì nhận yêu cầu trễ. Nếu revoke timeout, khóa giao diện, xóa phiên web cục bộ và yêu cầu Nginx xóa cookie gateway trên đúng phản hồi logout đã qua CSRF, báo chưa xác nhận đăng xuất toàn bộ, không tự đăng nhập. Vé bị sao chép trước đó có thể còn hiệu lực tới D nếu chưa thu hồi được. Khi nghi lộ vé, dùng khóa Identity khẩn cấp. Khi grant mất, 401 giữ trạng thái đã thoát. Thử chéo hai tab và trường hợp phản hồi đến muộn.

**R1.4 · Thu hồi quyền khi nhân viên nghỉ việc.** Gỡ `Plane.Access`, khóa tài khoản và thu hồi phiên Microsoft theo quy trình Entra. Đối soát bằng `(tid, oid)` trên DB chính. Không xác định người dùng bằng email.

- **Đã có Identity.** Dùng lệnh quản trị nội bộ có xem trước, xác nhận và audit. Trong cùng giao dịch, đặt `disabled_at`, cập nhật `reauth_after`, tăng `session_version`, xóa phiên web và quản trị, thu hồi lời mời đang mở mà người đó gửi hoặc nhận. Plane từ chối yêu cầu kế tiếp sau khi giao dịch hoàn tất. Live đóng khi phát hiện mất quyền, chậm nhất trong 60 giây hoặc khi hết hạn nếu sớm hơn. Không cần đợi Entra cập nhật quyền.
- **Chưa có Identity.** Không thể khóa riêng người đó tại Plane. Khi Entra còn cấp quyền hoặc vé cũ còn hạn, họ có thể tạo tài khoản nhưng không tự gia nhập workspace. Tạm ngừng mời. Sau khi Entra cập nhật và các lượt đăng nhập cùng vé cũ đã hết hạn, tra lại cặp ID. Nếu có liên kết mới, thực hiện bước trên.
- **Mở lại.** Chỉ áp dụng cho đúng người sau khi được xác nhận. Kiểm tra lại quyền Entra, xóa `disabled_at`, tăng phiên bản và đặt mốc mới theo R1.3. Yêu cầu đăng nhập mới, không khôi phục phiên hoặc lời mời cũ.

### R1.7 · Webhook nằm ngoài phạm vi SSO

Giữ webhook của PR #1. Không thêm cờ, thay đổi cấu hình hay xử lý riêng theo SSO. Không đưa mã phiên vào dữ liệu ứng dụng.

Kiểm tra thủ công theo mục 4 của đặc tả. Khóa người dùng không bảo đảm hủy tác vụ CE đã xếp hàng.

### Theo dõi và kiểm tra trước khi phát hành

Với các thành phần SSO, đếm permit, deny theo mã lý do, timeout resolve, lỗi chứng thư, số grant, lỗi logout, thời gian đóng socket, độ trễ auth và 5xx theo ứng dụng. Ghi UTC, request_id, ID nội bộ cần thiết và kết quả vào kênh hạn chế. Cấm log cookie, token, context, URL callback có query, toàn bộ header, email đầy đủ, nội dung công việc hoặc thân request. Kiểm tra cả log lỗi proxy, debug, báo lỗi ứng dụng và tracing. Khi mất kiểm soát xác thực, giữ trạng thái từ chối và khóa riêng host Plane.

Bằng chứng cần kèm theo bản phát hành gồm kết quả [ma trận nghiệm thu](2026-12-17-plane-app-gateway-design.md), đối chiếu phiên bản hai kho, chứng cứ đã che dữ liệu nhạy cảm và diễn tập hồi phục. Hành vi chính xác của OAuth2 Proxy, Entra, WebSocket và tệp qua Tunnel cần xác nhận trên Ubuntu. Tài liệu tham chiếu thêm gồm [tùy chọn OAuth2 Proxy](https://oauth2-proxy.github.io/oauth2-proxy/configuration/overview/) và [cách cấu hình role của Entra](https://learn.microsoft.com/en-us/entra/identity-platform/howto-add-app-roles-in-apps).
