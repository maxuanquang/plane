# Thiết kế chi tiết và dữ liệu · Plane qua App Gateway

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Các giao thức mới dưới đây là đề xuất. Tên host, ID, chứng thư và bí mật thực tế nằm ngoài kho mã.

## 0. Phạm vi viết mới từ PR #1

Các ký hiệu R1.1 đến R2.5 trỏ tới từng phát hiện trong bảng nghiệm thu ở mục 6 của đặc tả.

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
| `projects/{project_id}/issues/tree/type/` | POST gán loại cho Admin hoặc Member dự án còn quyền xem. Với Guest, áp dụng ngoại lệ R2.3 bên dưới. Từ chối loại ngoài workspace. |
| `work-item-types/` và `work-item-types/{id}/` | GET danh sách theo quyền workspace hiện có. Chỉ Admin workspace được POST tạo và PATCH sửa. Giữ ID, tên, biểu tượng và loại mặc định, kể cả loại đã tùy chỉnh. |

Thử riêng người chỉ có vai trò Plane, người đã rời workspace nhưng còn dòng thành viên dự án, và người đã bị khóa. Không trả dữ liệu hay cho phép ghi ở cả ba trường hợp.

**R2.3 · Phân biệt cấp vai trò mới và quyền trên dữ liệu cũ.** Theo `app/permissions/base.py`, `utils/issue_tree.py` và `app/views/issue/tree.py` của PR #1, Guest dự án thông thường không được gán loại. Nếu người đó đồng thời là Admin workspace và là thành viên đang hoạt động của dự án, cho phép gán loại trong phạm vi công việc họ được xem. Admin workspace ngoài dự án không được hưởng ngoại lệ. Không tự nâng vai trò trên bản ghi cũ. Kiểm tra toàn bộ ID trong lô trước khi ghi, từ chối cả lô nếu có việc bị ẩn.

Rà từng action trong `PATCH issues/{id}/`, `POST issues/{id}/sub-issues/` và `draft-to-issue/{id}/` theo `tests/contract/test_tree.py`. Giữ kiểm tra quyền riêng của từng đường, phạm vi cha con, chống vòng lặp và loại cùng workspace. Không mở rộng quyền gán loại thành quyền sửa mọi thuộc tính.

## 1. Hợp đồng của gateway

### 1.1. Cấu hình và trách nhiệm

App Gateway sở hữu một cấu hình Plane tùy chọn, ngang hàng với cấu hình Excel. Đề xuất đặt ở `deploy/ubuntu/plane.compose.yaml`, `config/nginx/plane/`, `config/oauth2-proxy/plane.cfg.example` và `services/plane-session/`. Giữ cấu hình và kiểm thử mặc định riêng. Khi không bật Plane, không cần bí mật, cổng, mạng hoặc dịch vụ mới.

Bộ kiểm tra phiên là dịch vụ nội bộ, tách ba giao diện. Nginx chỉ gọi giao diện đăng nhập và kiểm tra request. Plane API chỉ gọi giao diện kiểm tra hoặc thu hồi mã phiên qua mTLS. Lệnh quản trị dùng chứng thư riêng để đồng bộ chính sách chặn. Chứng thư API không có quyền sửa chính sách. Tách CA và khóa riêng theo môi trường, kiểm tra SAN, hạn, chuỗi chứng thư và đúng danh tính dịch vụ ở cả hai đầu. Luân chuyển theo khoảng chồng lấn có hạn rồi loại CA cũ. Chỉ Nginx và bộ kiểm tra dùng mạng đầu vào riêng. OAuth2 Proxy chỉ nhận yêu cầu từ bộ kiểm tra. Không cho trình duyệt gọi trực tiếp OAuth2 Proxy.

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
  G-->>B: Trang khởi tạo đăng nhập riêng cho Plane
  B->>G: Khởi tạo cookie trình duyệt dưới khóa liên tab
  B->>G: Bắt đầu lượt OIDC với cookie đã xác nhận
  B->>G: Đăng nhập Microsoft và quay về callback
  G->>V: Callback có state
  V->>O: Xác minh callback, nhận cookie trên đường nội bộ
  V->>O: /oauth2/auth với cookie mới
  O-->>V: Danh tính và ID token
  V->>V: Kiểm quyền, chặn và xác nhận một lượt thắng trong Redis
  V-->>G: Cookie host và đường dẫn đã lọc
  G-->>B: 302 về trang đích
  B->>G: POST mở phiên Plane kèm CSRF
  G->>V: Kiểm tra lại cookie và grant
  G->>P: Qua Caddy với 8 header nội bộ
  P->>V: Tra grant qua mTLS
  P->>P: Khóa theo cặp ID, kiểm tra chặn và mở phiên Django
  P-->>B: waiting, invited hoặc active
```

1. Công khai đúng GET `/oauth2/start`, `/oauth2/callback` và trang tĩnh `/signed-out`, `/access-denied` không chứa dữ liệu. Chỉ bổ sung hai POST cùng nguồn `/oauth2/browser` và `/oauth2/begin` cho trang khởi tạo theo R1.5 bên dưới. Bảo vệ mọi đường ứng dụng kể cả tài nguyên tĩnh. Với yêu cầu điều hướng HTML GET chưa đăng nhập, chuyển đến start tối đa một lượt cho mỗi lần điều hướng. Chỉ chấp nhận đường nội bộ đã chuẩn hóa, loại URL tuyệt đối, dấu gạch chéo kép, mã hóa lồng, ký tự điều khiển, backslash, đường đăng nhập và query nhạy cảm. Mặc định về `/`. Callback phải kiểm lại đích. Lỗi hiện trang dừng có nút thử lại. Không chuyển hướng API, thao tác ghi, tải tệp, WebSocket hay fetch đến Microsoft.
2. Bộ kiểm tra chuyển đúng cookie CSRF của OAuth2 Proxy khi dịch vụ gọi start/callback nội bộ. Không tự theo redirect upstream. Chỉ chấp nhận Location đến đúng endpoint Entra khi start và đường tương đối hợp lệ sau callback. Sau callback thành công, lấy đúng một cookie phiên mới, gọi `/oauth2/auth?allowed_groups=Plane.Access` với query do dịch vụ ấn định trước khi trả cookie cho trình duyệt. Chỉ callback hợp lệ thắng kiểm tra nguyên tử ở mục Redis mới được tạo bản ghi phiên. Trùng cookie, phản hồi sai hình thức, thiếu trường hoặc lưu thất bại thì hủy kết quả.
3. Mỗi lần kiểm tra, gọi cùng đường nội bộ với tham số role cố định, yêu cầu xác minh thành công ở OAuth2 Proxy và kiểm ID token bằng thư viện OIDC. Cố định issuer tenant v2, audience duy nhất là client đã cấu hình, chữ ký RS256, kid, nbf, iat, exp, sub không rỗng, tid đúng tenant, oid và tid là UUID hợp lệ khác zero. Chỉ lấy khóa theo metadata HTTPS đã cấu hình, cấm URL do token cung cấp. Cache khóa tối đa một giờ, làm mới có giới hạn khi gặp kid mới, không dùng khóa quá hạn khi lỗi. Ngân sách sai số tổng giữa Entra và DB là 30 giây, gồm cả độ lệch của gateway, không cấp thêm 30 giây cho mỗi chặng. Không cộng vào hạn cuối. Nonce và state được OAuth2 Proxy xác minh khi đổi code.
4. `roles` là mảng chuỗi có phần tử bằng chính xác `Plane.Access`. So sub với `X-Auth-Request-User` và UPN với `X-Auth-Request-Preferred-Username`. UPN là giá trị `preferred_username` theo hợp đồng tenant, phải dạng địa chỉ công ty hợp lệ, một @, miền trùng toàn bộ sau chuẩn hóa chữ thường, không nhận khách dạng #EXT#. Đối chiếu với danh sách UPN quản lý khi cấp quyền. Bất đồng thì từ chối. Các trường này có thể thay đổi, xem [Microsoft về sub, oid và preferred_username](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference).
5. Cookie `__Host-plane_gateway`, Secure, HttpOnly, SameSite=Lax, Path=/, không Domain, Redis store, expire 10m, refresh 0. Vé là cookie tham chiếu của OAuth2 Proxy. Cookie điều phối giữa các tab không cấp quyền truy cập. Tính hạn tuyệt đối `D = min(exp, iat + 600, thời điểm bắt đầu xử lý callback + 600)` theo giây UTC. Token có iat cũ sẽ rút ngắn phiên. Từ chối nếu D đã qua. Không tạo lại hoặc gia hạn grant bằng kiểm tra thông thường.

**R1.5 · Đăng nhập lần đầu trên nhiều tab.** GET `/oauth2/start` trả trang khởi tạo tối thiểu, no-store, không nhúng nội dung ngoài. Trong cùng origin, dùng [Web Locks](https://developer.mozilla.org/en-US/docs/Web/API/Web_Locks_API) để tuần tự hóa việc cấp cookie điều phối. Trong khóa, POST `/oauth2/browser` đặt `__Host-plane_browser` nếu chưa có, hoặc giữ nguyên giá trị đã xác thực. Chỉ thả khóa sau khi trình duyệt đã nhận phản hồi. Cookie là số ngẫu nhiên 256 bit có xác thực của dịch vụ, Secure, HttpOnly, SameSite=Lax, Path=/, không Domain, dùng trong phiên trình duyệt. Không có Web Locks, thiếu cookie hoặc không xác nhận được trạng thái thì dừng và hiển thị cách thử lại, không khởi tạo hai luồng riêng.

POST `/oauth2/begin` cần cookie điều phối đã được máy chủ cấp. Cả hai POST phải có Origin chính xác và mã chống giả mạo dùng một lần do trang khởi tạo cấp riêng từng bước, ràng buộc đường dẫn, TTL 5 phút. Không cho truy cập chéo nguồn. Dịch vụ gọi start nội bộ, lưu mã băm state theo lượt và chỉ trả URL Entra đã lọc cùng cookie CSRF của OAuth2 Proxy. Nếu lúc mở trang chưa có phiên mà lúc begin đã có phiên, dừng và tải lại. Thay thế một phiên còn hiệu lực phải là thao tác đổi tài khoản có chủ ý, gắn với đúng phiên lúc người dùng bấm. Không dùng ID trình duyệt để xác định con người.

### 1.3. Chuyển tiếp và mã lỗi

Nginx dùng [auth_request](https://nginx.org/en/docs/http/ngx_http_auth_request_module.html) nội bộ không chuyển body. Bộ kiểm tra nhận các cookie cần lọc cùng metadata cần thiết, chỉ chuyển cookie gateway sang OAuth2 Proxy, so với grant còn hiệu lực. Chỉ khi OAuth2 Proxy trả 202 hợp lệ và mọi kiểm tra đều đạt, bộ kiểm tra trả 204 với trường đã kiểm tra, 401 khi mất phiên, 403 khi sai quyền. Lỗi khác của auth_request có thể thành 500 ở Nginx, phải ánh xạ lỗi riêng của bước kiểm tra sang 503 và không gọi upstream. Kiểm thử cả mã HTTP thực tế và body.

**R2.4 · Phân biệt lỗi hạ tầng và hết phiên.** [Bộ đọc phiên OAuth2 Proxy](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/pkg/middleware/stored_session.go) có thể mất phiên khi đọc Redis lỗi. [AuthOnly](https://github.com/oauth2-proxy/oauth2-proxy/blob/v7.15.6/oauthproxy.go) khi đó có thể trả 401. Bộ kiểm tra áp dụng bảng sau trước khi quyết định chuyển hướng.

| Trạng thái | Phản hồi ra ngoài |
| --- | --- |
| Thiếu vé, hết hạn D hoặc không còn grant sau khi xác nhận kho hoạt động và đã đồng bộ | 401. Chỉ điều hướng trang HTML theo quy tắc ở trên. |
| Chặn danh tính hoặc sai quyền | 403. Không tự đăng nhập lại. |
| Không xác minh được trạng thái kho, lỗi đọc, thiếu bản sao chính sách, dữ liệu nửa chừng hoặc timeout | 503. Không gọi Plane hoặc tự đổi cookie. |
| Grant còn hạn, OAuth2 Proxy trả 401 không rõ nguyên nhân | 503. Không chuyển tiếp lệnh xóa cookie từ phản hồi nội bộ. Cho thử lại thủ công, hoặc chủ động bắt đầu lần xác thực mới ràng buộc với vé cũ. Chỉ hủy vé cũ khi thay thành công. |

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

Dùng lại tên ứng dụng Django `company_sso`, hai tên bảng cũ và khóa định danh đã phát hành. Đề xuất giữ nguyên byte của `apps/api/plane/company_sso/migrations/0001_initial.py` tại `9140d3b`, SHA-256 `fe2a6d6ec74d8293c7dd116e201e06ebbb6fb096b9c566b74ab35a02ba4a1287`. Migration phụ thuộc `db.0126_work_item_tree` và mô hình User đã cấu hình. Tạo lại gói Python và mô hình từ hợp đồng bên dưới. Không tạo migration 0001 khác cùng tên.

| Trạng thái DB đầu vào | Kết quả phải đạt |
| --- | --- |
| Cài mới hoặc DB PR #1 chưa có SSO | Chạy các migration phụ thuộc rồi tạo hai bảng, chỉ mục và trigger bằng 0001. Chạy 0002 và 0003. Trên bản cài trống, tạo quản trị viên đầu tiên bằng luồng khởi tạo CE trong môi trường cô lập trước khi mở cổng. Trên DB PR #1 dùng quản trị viên sẵn có. Xác minh và liên kết thủ công đúng tài khoản với tenant và object ID qua lệnh nội bộ trước khi nhận lưu lượng required. Không tự nhận tài khoản qua email. |
| DB PR #3, 0001 đã áp dụng | Đối chiếu lịch sử Django, hai bảng, ràng buộc, chỉ mục và trigger. Chỉ áp dụng 0002 và 0003 cho SSO. Giữ nguyên ID, phiên bản, trạng thái khóa, vai trò, hạn và revision lời mời. Buộc đăng nhập lại. |
| DB đã có 0002 hoặc 0003 | Nếu mới có 0002 thì áp dụng 0003. Nếu đủ cả ba, chạy lại không đổi dữ liệu hay schema. Quay lui giữ cột nullable và bảng chặn, thử trên bản sao và khóa đường vào theo mục 4 của đặc tả. |
| Bảng và lịch sử không khớp, migration lạ hoặc thiếu trigger | Dừng trước khi ghi. Không dùng migrate --fake, không xóa bảng, không sửa lịch sử hoặc khôi phục đè dữ liệu. |

Trên Ubuntu, so sánh schema cuối của các đường nâng cấp hợp lệ và đối chiếu dữ liệu trước/sau theo khóa. Không chép dữ liệu thật vào Git. Đề xuất migration bổ sung `company_sso.0002_identity_reauth_after` và `company_sso.0003_access_block` phụ thuộc 0002. Tạo migration và cập nhật tệp khóa bằng makemigrations. Với 0003, giữ nguyên mọi hàng của hai bảng đã phát hành. Bảng mới bắt đầu rỗng. Trước khi mở cổng, đối soát các Identity đã có disabled_at và đưa các cặp đang bị khóa vào bảng chặn bằng lệnh quản trị có xem trước. Không tự mở khóa do thiếu bản ghi trong bảng mới. Bản cũ tiếp tục đọc các trường cũ khi quay lui. Không thay cấu trúc User, bảng thành viên hoặc khóa ngoại của Plane. ERD dưới đây mô tả liên kết logic, hai đích lời mời loại trừ nhau.

```mermaid
erDiagram
  USER ||--o| IDENTITY : owns
  IDENTITY ||--o{ INVITATION : sends
  IDENTITY ||--o{ INVITATION : receives
  WORKSPACE o|--o{ INVITATION : scopes
  PROJECT o|--o{ INVITATION : scopes
  USER ||--o{ WORKSPACE_MEMBER : joins
  USER ||--o{ PROJECT_MEMBER : joins
  ACCESS_BLOCK {
    uuid tenant_id PK
    uuid object_id PK
    timestamptz blocked_at
    timestamptz released_at
    bigint revision
  }
```

| Bảng | Trường và ràng buộc phải bảo toàn |
| --- | --- |
| `company_sso_identities` | id UUID PK, tenant_id và object_id UUID duy nhất theo cặp, user_id 1:1 PROTECT, created_at, last_login_at và disabled_at có thể trống với hai mốc sau, session_version bigint dương mặc định 1. Thêm `reauth_after` timestamptz nullable, mặc định NULL, không cần chỉ mục vì tra theo cặp ID. Tạo migration và tệp khóa bằng makemigrations. |
| `company_sso_invitations` | id UUID PK, inviter_id và invitee_id trỏ Identity, PROTECT. Đúng một FK workspace_id hoặc project_id, CASCADE. role thuộc 5/15/20, revision dương, expires_at sau created_at. closed_at đi cùng close_reason thuộc accepted/revoked/expired/already_member. |
| `company_sso_access_blocks` (0003) | Khóa chính ghép (tenant_id, object_id) kiểu UUID. blocked_at bắt buộc, released_at để trống khi đang chặn, nếu có phải từ blocked_at trở đi. revision bigint dương, tăng mỗi lần thay đổi. Không có FK đến User hay Identity để có thể chặn trước lần đăng nhập đầu tiên. Ghi người thao tác, mã lý do và request_id trong audit. |
| Chỉ mục | Một lời mời mở cho mỗi cặp đích và người nhận theo hai unique index có điều kiện. Giữ chỉ mục lời mời mở theo invitee_id và expires_at. |

**R1.3 · Chống dùng lại vé trước khi khóa.** Cập nhật `reauth_after` và tăng `session_version` khi khóa, mở lại, đổi hoặc thu hồi địa chỉ, liên kết thủ công hay thu hồi mọi phiên. Không đặt mốc khi tự tạo tài khoản lần đầu. Sau khi giữ đủ khóa, lấy [clock_timestamp() của PostgreSQL](https://www.postgresql.org/docs/current/functions-datetime.html) trong cùng giao dịch, không lấy giờ bắt đầu giao dịch. Khi mở lại, ghi mốc mới và giữ bản ghi đã giải chặn. Mốc hiệu lực là giá trị muộn nhất có dữ liệu trong `Identity.reauth_after` và `AccessBlock.released_at`. Đang bị chặn thì từ chối vô điều kiện.

Nếu có mốc, yêu cầu `iat > mốc + 30 giây`. Dùng iat trong ID token Entra đã xác minh, so theo UTC không làm tròn giảm mốc. Áp dụng khi cấp grant cho cặp vừa giải chặn, mở hoặc dùng phiên Django, đăng nhập quản trị và kiểm tra lại Live. Kiểm tra lại dưới khóa trước khi cấp phiên. Nếu token quá cũ, yêu cầu xác thực mới sau khoảng an toàn. Nếu sai số thực vượt ngân sách hoặc mất thông tin đồng bộ giờ, dừng cấp và xác minh phiên, báo 503. Không gia hạn D.

**R1.4 · Tuần tự hóa việc chặn và lần đăng nhập đầu tiên.** Lệnh chặn, mở lại, liên kết thủ công và giao dịch mở phiên phải lấy cùng khóa advisory theo giao dịch trên DB chính, theo cặp UUID chuẩn hóa, trước khi khóa hàng. Dùng khóa 64 bit dẫn xuất ổn định từ cặp ID. Luôn đọc lại đúng cặp trong bảng sau khi giữ khóa, kể cả khi chưa có hàng. Va chạm khóa chỉ làm các giao dịch phải chờ nhau. Nếu chặn hoàn tất trước, từ chối tạo User, Identity và phiên. Nếu mở phiên hoàn tất trước, giao dịch chặn tiếp theo phải thấy Identity vừa tạo và vô hiệu hóa mọi phiên của người đó. Đọc trạng thái chặn từ DB chính cho mọi yêu cầu có danh tính. Không tin riêng bản sao Redis.

**Tính nhất quán.** Sau khi tra grant thành công, dùng DB chính và giao dịch trong `identity.py`, `locks.py`, `sessions.py`. Sau khóa advisory ở trên, khóa các hàng theo cặp ID và phạm vi theo thứ tự thống nhất AccessBlock → Identity → User → Workspace → Project → WorkspaceMember → ProjectMember → lời mời workspace → lời mời dự án → phiên, trong mỗi nhóm tăng dần theo khóa chính. Bỏ qua nhóm không liên quan. Sau khi khóa, xác nhận active, chưa bị che, không phải bot, email khớp, không bị khóa. Khi chưa có liên kết và địa chỉ chưa ai dùng, chỉ POST mở phiên hợp lệ được tạo User có mật khẩu không dùng được, Profile và Identity. Tranh chấp unique phải rollback rồi đọc lại đúng cặp, không nhận tài khoản cùng email khác cặp. Kiểm tra lại hạn và phiên bản trước khi lưu phiên. Không giữ khóa DB trong khi gọi mạng. Đăng nhập thất bại không lưu phiên trong middleware phản hồi.

Trigger `company_sso_identity_immutable` bảo vệ liên kết đã tạo. Trùng địa chỉ với tài khoản chưa liên kết hoặc cặp khác trả 409. Cùng cặp nhưng UPN đổi thì khóa liên kết, tăng version và thu hồi phiên theo quy tắc ở trên. Quản trị viên đối soát bằng `sso_identity` với xem trước, xác nhận và audit. Không thay oid theo địa chỉ. Tài khoản được cấp lại phải có quyền và lời mời mới. Đối chiếu ID quản trị cũ trước khi chuyển, không tạo quản trị viên thay thế.

**R2.1 · Cấp lại email.** Kiểm tra ngoài hệ thống rằng người mới được tạo đối tượng Entra khác. Nếu trùng oid của người cũ, dừng cấp quyền. Plane không thể phân biệt hai người dùng chung một đối tượng. Khóa liên kết cũ trước, thu hồi phiên và lời mời chưa đóng liên quan. Lệnh nội bộ có xem trước và xác nhận độc lập bằng cặp ID, User ID và phiên bản. Trong giao dịch, kiểm tra lại trạng thái khóa và tính duy nhất, thay địa chỉ cũ bằng địa chỉ không giao thư duy nhất dưới miền `.invalid`, ghi audit không chứa địa chỉ đầy đủ. Cấm gửi thư đến địa chỉ đã thu hồi. Không xóa User cũ, chuyển tác giả hay sửa cặp ID. Sau khi giải phóng thành công, người nhận với oid mới được dùng lại địa chỉ, nhận User và Identity mới, chờ mời lại.

**Kiểm tra trước chuyển đổi chỉ được đọc dữ liệu.** So khớp email Access, email User và UPN theo mục 4 của đặc tả. Dùng bản sao cô lập để thử đăng nhập hai chiều. Không gọi luồng đăng nhập có thể khóa Identity trên DB thật để dò sai lệch. Khi phát hiện giá trị khác nhau, dừng trước khi ghi, bảo toàn session_version, disabled_at và toàn bộ trạng thái lời mời. Khi quay lui, kiểm tra lại ba giá trị trước khi mở lưu lượng cho quản trị viên. Nếu sai lệch mới phát sinh, giữ host đóng và dùng đường quản trị nội bộ đã kiểm chứng. Phân biệt kiểm tra này với việc khóa liên kết khi phát hiện UPN thay đổi trong quá trình vận hành sau chuyển đổi.

**API cần xây mới.** Tiền tố `/api/company-sso/v1/`. Kiểm tra quyền theo phạm vi lấy từ URL, không tin ID người thao tác trong payload.

| Đường dẫn tương đối | Hợp đồng |
| --- | --- |
| `session/` | GET và POST theo mục 3, trả trạng thái waiting, invited hoặc active và redirect_to nội bộ. |
| `invitations/` và `invitations/{id}/accept/` | GET danh sách riêng người nhận. POST nhận với revision hiện tại, thành công trả 204. |
| `workspaces/{slug}/invitations/` và `workspaces/{slug}/projects/{project_id}/invitations/` | GET danh sách thuộc phạm vi quản trị. POST danh sách emails gồm email và role, trả 201 với id, revision và expires_at. Lời mời mới có hạn 7 ngày. |
| Thêm `{id}/` vào đường quản trị lời mời | DELETE thu hồi trong phạm vi tương ứng. PATCH đổi role kèm revision chỉ cho lời mời workspace, tăng revision và buộc xác nhận lại. Muốn đổi role lời mời dự án phải thu hồi và mời lại. |
| `assets/{asset_id}/` | POST tải tệp lên sau khi kiểm tra chủ thể, phạm vi, loại tệp và giới hạn kích thước. Không cho phép truy cập bucket trực tiếp. |

**Lời mời.** Admin đúng phạm vi chỉ mời tài khoản đã liên kết, đang hoạt động. Khi nhận phải kiểm tra lại người mời, người nhận, trạng thái, hạn, revision, role và phạm vi dưới khóa. Mời dự án đòi hỏi thành viên workspace còn hiệu lực. Cấp quyền và đóng lời mời trong cùng giao dịch. Không kích hoạt lại thành viên đã rời bằng lời mời cũ. Không gửi email hoặc thông báo từ tác vụ nền nếu quyền liên quan đã mất. Webhook bị chặn trong required theo mục 3. Giữ chặn các thư CE cũ khi required. Đề xuất mặc định tắt gửi thư mời khi chuyển đổi, vẫn nhận lời mời trong Plane. Khi bật gửi, quản trị viên đối soát địa chỉ với hộp thư doanh nghiệp và ghi danh sách riêng ngoài Git, chỉ đọc cho worker. Mỗi dòng phải khớp (tid, oid, UPN, session_version) và có hạn xác nhận tối đa 90 ngày. Tác vụ đọc lại ngay trước khi gửi, thiếu, lỗi, hết hạn hoặc thay đổi thì bỏ gửi. Nếu mail trống hoặc khác UPN, chỉ gửi sau khi xác nhận chính UPN nhận thư đúng người. Không tự chuyển sang địa chỉ khác. Không suy ra khả năng nhận thư từ cờ xác thực tài khoản CE. Gỡ role tại Microsoft không thay cho thao tác khóa cục bộ ở Plane.

**R2.2 · Vai trò hợp lệ khi cấp quyền dự án.** Kiểm tra cả quyền của người cấp và vai trò hiện tại của người nhận khi lập danh sách, mời, nhận, thêm trực tiếp hoặc thay đổi vai trò. Kiểm tra lại dưới khóa trước khi ghi. Lời mời mất hiệu lực phải bị loại khỏi danh sách có thể nhận, không tự đổi thành vai trò khác. Thu hồi lời mời cũ và mời lại khi cần.

| Vai trò workspace của người nhận | Guest dự án (5) | Member dự án (15) | Admin dự án (20) |
| --- | --- | --- | --- |
| Guest (5) | Cho phép | Từ chối | Từ chối |
| Member (15) | Cho phép | Cho phép | Cho phép |
| Admin (20) | Từ chối | Từ chối | Cho phép |

Không có thành viên workspace hợp lệ thì từ chối cả ba. Ma trận chỉ áp dụng khi cấp quyền. Không tự sửa dữ liệu cũ theo ma trận, xem ngoại lệ gán loại ở mục 0.

**R1.1 · Chống ghi lại quyền cũ.** Các thao tác lưu tùy chọn workspace và dự án chỉ được ghi những cột có trong yêu cầu thuộc danh sách cho phép. Workspace chỉ có `view_props`. Dự án có `view_props`, `default_props`, `preferences` và `sort_order`. Đọc lại các hàng liên quan dưới khóa, kiểm tra đúng người, phạm vi, quyền hiện tại, chưa xóa và đang hoạt động. Cập nhật có điều kiện trên chính hàng đó. Nếu không cập nhật được đúng một hàng, hủy giao dịch. Không lưu toàn bộ đối tượng đã đọc từ trước, không ghi role, is_active hay khóa ngoại. Chặn `reactivate_workspace_member` theo email ngay khi vào lệnh trong required, kể cả lệnh chạy ngoài HTTP.

### Redis và phiên Django

`grant` là bản ghi cho một lần đăng nhập đã qua kiểm tra. Redis riêng của Plane có tài khoản và vùng khóa tách biệt cho OAuth2 Proxy và bộ kiểm tra phiên. Không cho các ứng dụng khác truy cập. Không phục hồi snapshot phiên sau sự cố. Giới hạn bộ nhớ, từ chối ghi khi đầy và dừng xác thực khi thiếu trạng thái cần thiết. Không lưu token thô trong grant. Hai khóa ticket và grant dưới đây dùng chung hạn D. Vé trong kho OAuth2 Proxy có thể tồn tại lâu hơn D nhưng không thể dùng riêng để qua cổng. Các khóa điều phối có vòng đời riêng.

| Khóa | Giá trị và quy tắc |
| --- | --- |
| `plane:v1:ticket:<HMAC-SHA256(cookie)>` | context ngẫu nhiên. Khóa HMAC dành riêng dịch vụ. Chỉ tạo trong callback. |
| `plane:v1:grant:<SHA256(context)>` | sid UUID ngẫu nhiên, digest vé, khóa trình duyệt băm, thế hệ đăng nhập, revision chặn của cặp ID, app, issuer, sub, username, tid, oid, issued_at, D. Bất biến. |
| `plane:v1:browser:<HMAC(cookie điều phối)>` | Mã thế hệ ngẫu nhiên, tham chiếu vé thắng nếu có. Giữ ít nhất đến khi hết cả grant và các lượt liên quan. TTL 20 phút từ begin hoặc callback thành công. Đọc thông thường không gia hạn. |
| `plane:v1:flow:<digest(state)>` | Khóa trình duyệt, thế hệ lúc bắt đầu, digest vé trước nếu có, thế hệ chính sách và thời điểm bắt đầu. Dùng một lần, TTL 5 phút. Không lưu state thô. |
| `plane:v1:policy` | Bản sao đầy đủ danh sách chặn và mốc mở lại theo cặp ID, số revision từng cặp (0 khi chưa có hàng), trạng thái sẵn sàng và thế hệ chính sách. Không dùng TTL phiên cho lệnh chặn. Sau khi mất dữ liệu, phải nạp từ DB trước khi cấp quyền. |
| Phiên Django trong bảng phiên hiện có | Dùng tên trường tương thích sso_identity_id, sso_version, sso_deadline. Thêm sso_source=app-gateway-v1, sso_sid và sso_subject. Không lưu context, cookie gateway, JWT hay bí mật vào DB. |

**R1.5 · Chỉ một callback thắng.** Khi begin, khởi tạo một thế hệ dùng chung nếu chưa có, lưu thế hệ đó vào từng flow cùng cookie điều phối. Với đăng nhập thay thế, giữ cả digest của vé bị thay. Khi callback quay về, xác minh state, nonce, cookie điều phối và vé ban đầu. Trường hợp đầu tiên phải khớp trạng thái chưa có vé. Nếu vé hết hạn giữa chừng, dừng và bắt đầu lại.

Sau khi kiểm tra Entra, trong một thao tác Redis nguyên tử, đối chiếu lại flow, thế hệ trình duyệt, thế hệ chính sách, trạng thái chặn và tham chiếu vé cũ. Chỉ khi tất cả khớp và việc cấp quyền vẫn được phép mới tiêu thụ flow, hủy cặp khóa cũ nếu có, ghi vé và grant mới rồi đổi thế hệ trình duyệt. Hai callback chưa có vé sẽ tranh cùng một thế hệ. Lần thua trả 409 và trang yêu cầu tải lại, không đặt hoặc xóa cookie phiên, không thay thế grant thắng. Nếu mất phản hồi sau khi ghi, chỉ cho khởi tạo lại có chủ ý sau khi vô hiệu hóa grant không còn vé tương ứng. Không điều phối hai thiết bị độc lập bằng cùng khóa.

Mỗi lần kiểm tra HTTP và resolve nội bộ cho Live phải đối chiếu grant với thế hệ hiện tại. Khi đăng xuất hợp lệ, đổi thế hệ và hủy đúng vé, khiến flow trước đó không thể hoàn tất. Phản hồi chậm không có quyền hủy grant khác. BroadcastChannel chỉ để báo các tab xóa giao diện cũ, không mang sid hoặc context. Live dừng ghi dưới phiên cũ ngay khi kiểm tra thất bại và đóng trong tối đa 60 giây.

Ghi hai khóa ticket và grant cùng hạn, chỉ khi chưa tồn tại và trong cùng thao tác chuyển thế hệ. Đọc phải khớp hai chiều, cùng grant, còn hạn và revision chính sách của cặp ID chưa thay đổi. Khi thu hồi, xóa nguyên tử cả hai nếu đúng sid, không tạo lại từ vé cũ. Thiếu một trong hai khóa khi vẫn có tham chiếu là lỗi 503. Thay khóa HMAC phải hủy các grant và flow liên quan. Không dựa vào việc xóa riêng vé OAuth2 Proxy để ngắt Live.

### API nội bộ

| Endpoint chỉ cho chứng thư Plane API | Đầu vào JSON | Kết quả |
| --- | --- | --- |
| `POST /internal/v1/resolve` | context, request_id | 200 với schema=1, app, sid, issuer, sub, username, tid, oid, issued_at, expires_at=D. |
| `POST /internal/v1/revoke` | context, sid, request_id | 204 khi đã xóa hoặc không còn. 409 nếu sid không khớp. Không thu hồi grant khác. |

Chỉ URL cố định, không theo redirect hoặc proxy môi trường, giới hạn body 8 KiB, kết nối 0,5 giây, tổng 2 giây, không retry ngầm. Mất grant hay hết hạn trả 401, sai quyền 403, hạ tầng lỗi 503. API kiểm kiểu, trường bắt buộc, UUID, URL issuer, app, tenant, miền, giới hạn thời gian, khớp đủ sáu trường danh tính từ header với kết quả và không cache kết quả qua request. Lỗi giao thức trả 503, trường danh tính mâu thuẫn trả 403. Mã tham chiếu không đủ để gọi nội bộ nếu thiếu chứng thư.

**R1.4 · Giao diện vận hành riêng.** Chỉ chứng thư của lệnh quản trị được gọi `POST /internal/v1/policy/freeze` và `POST /internal/v1/policy/sync`. Không công bố hai đường này ở Nginx. Lệnh gửi request_id, phiên bản dự kiến và cặp ID cần khóa. Freeze chặn ngay cặp đó tại gateway, đổi thế hệ chính sách để vô hiệu hóa các flow đang chờ, trả mã của lần cập nhật. Callback chưa xác định được người dùng trước khi đăng nhập có thể phải bắt đầu lại. Grant của những người khác vẫn hoạt động. Kiểm tra cặp ID và revision ở cả bước cấp grant và resolve, kể cả khi ID token vẫn có vai trò cũ.

Sync dùng mã cập nhật một lần và ảnh chụp nhất quán từ DB chính. Chỉ cho một lệnh cập nhật chính sách chạy tại một thời điểm. Áp dụng nguyên tử, không nhận snapshot cũ, revision giảm hoặc lệnh mở khóa khi chưa có xác nhận từ DB. Sau khởi động lại hoặc lỗi Redis, chỉ chấp nhận lần nạp đầy đủ bằng mã mới do dịch vụ cấp, mặc định từ chối cho đến khi xác nhận. Đối chiếu cả các lệnh freeze chưa có xác nhận đồng bộ trong nhật ký quản trị bền vững. Giữ chặn nếu kết quả giao dịch còn chưa rõ. Mã đã dùng, mã thuộc lần khởi động trước và yêu cầu đến trễ không được ghi đè chính sách mới. Không mở lại bằng bộ nhớ đệm cũ. Hai đường quản trị có giới hạn riêng 256 KiB mỗi yêu cầu, từ chối nếu vượt, không cắt danh sách. Lỗi đồng bộ phải duy trì trạng thái chặn và báo vận hành.

## 3. Plane theo thành phần

### API và quản trị

- Tạo `company_sso/config.py` hỗ trợ `SSO_MODE=off|required`, `SSO_EXPECTED_MODE`, `WEB_URL`, `ENTRA_TENANT_ID` và `COMPANY_EMAIL_DOMAIN`. Bản công ty đặt cả hai mode là required. Thêm `GATEWAY_ISSUER`, `GATEWAY_SESSION_ORIGIN` cố định HTTPS, `GATEWAY_CA_FILE`, `GATEWAY_CLIENT_CERT_FILE`, `GATEWAY_CLIENT_KEY_FILE` cho tiến trình API. Tách cấu hình chung và trình nạp client API, worker không giữ private key. Sai mode, issuer, URL, chứng thư hay biến Access cũ còn trong bản required phải chặn phát hành. CE off độc lập không cần cổng hay bí mật, endpoint SSO trả 404. Không có chế độ tự chọn nhà cung cấp.
- Tạo `gateway.py` và kiểu `VerifiedPrincipal` độc lập trong `principal.py`. Mở rộng principal bằng sid, subject, giữ tên trường email dùng UPN chuẩn hóa, display_name có thể trống, expires_at theo D. `SessionGuard` từ chối mặc định theo route, method, view, action, ngoại lệ health nội bộ tối thiểu, kiểm tra CSRF và Origin chính xác trước mọi ghi. Kiểm grant cả bootstrap, chỉ bỏ đòi phiên Django cho đúng route BOOTSTRAP. Không mở lại đăng nhập local của nhân viên, API token, Spaces, public board hoặc bucket. `/api/instances/` dùng cookie quản trị theo tiền tố, chỉ cho phép bootstrap tối thiểu. Giữ bước xác minh quản trị riêng, kiểm InstanceAdmin role 20, khớp identity và phiên admin. Vai trò ở gateway không thay bước này.

**R2.5 · Quản trị hệ thống.** Trước khi cấp hoặc thay đổi InstanceAdmin, kiểm tra liên kết hoạt động, User đúng người, đã có mật khẩu dùng được và đã đối soát qua quy trình quản trị. Từ chối tài khoản chỉ có SSO ngay tại API, không chỉ ẩn thao tác trên giao diện. Không tạo mật khẩu tạm hay mở đường tự đặt lại. Khi đăng nhập quản trị, kiểm tra grant, CSRF, đúng người, mật khẩu CE và InstanceAdmin role 20 trước khi tạo phiên có dấu quản trị riêng. Kiểm tra lại vai trò ở từng yêu cầu. Thu hồi vai trò phải chặn ngay yêu cầu sau. Không suy ra vai trò này từ Admin workspace hay Plane.Access. Duy trì đường cứu hộ nội bộ trước khi đóng phiên quản trị cuối cùng.
- `GET /auth/get-csrf-token/` rồi `GET /api/company-sso/v1/session/` đọc trạng thái. `POST` cùng endpoint session với `intent=initial|resume|interactive` và next_path nội bộ. initial dùng khi chưa có phiên Django và trình duyệt chưa đánh dấu đăng xuất. Ba giá trị intent chỉ diễn đạt ý định của giao diện, không phải chứng cứ bảo mật. Máy chủ luôn đòi grant còn hoạt động và kiểm tra mốc reauth_after. Khi mất cookie Django, initial có thể tạo lại phiên từ grant hợp lệ. Đăng xuất thành công phải hủy grant ở máy chủ nên đổi intent không phục hồi được phiên đó. resume chỉ cho cùng sid, cùng người và version còn hiệu lực, khi phiên cục bộ cần mở lại trong hạn D. Khi sid thay đổi, bỏ phiên Django cũ và buộc mở phiên mới sau khi giao diện đã xóa trạng thái cũ. Phiên không có sso_source mới bị loại kể cả khi trùng email. interactive cần thao tác người dùng sau logout hoặc đổi người. Xoay khóa phiên và CSRF khi đăng nhập.
- Mỗi request kiểm tra lại grant, sso_sid, sub, cặp ID, User, Identity, loại phiên, version, quyền hiện tại và hạn sớm nhất giữa D, hạn cục bộ và hạn phiên Django. Không cộng 10 phút mỗi lần gọi. Xử lý lệch sid trước khi ghi, không lưu lại session đã bị xóa. Giữ kiểm tra tệp từng lần tải, kể cả ảnh trong PDF. Không cấp URL công khai có thể dùng lại.

### R1.6 · Luồng CSRF giữa Web, Admin, API và Live

Dùng lớp HTTP chung cho các yêu cầu cùng nguồn, kể cả dịch vụ cây và SDK. Gọi `GET /auth/get-csrf-token/` qua gateway để nhận `csrf_token` trước POST mở phiên. Gắn [X-CSRFToken theo hướng dẫn Django](https://docs.djangoproject.com/en/5.2/howto/csrf/) cho mọi POST, PUT, PATCH và DELETE, kể cả `tree/rows/`, `tree/type/` và yêu cầu gửi tệp. Biểu mẫu HTML dùng trường CSRF của Django. Không gửi mã ra ngoài origin. Sau mỗi lần đăng nhập web hoặc quản trị, xoay phiên hay đổi tài khoản, loại mã cũ, chặn gửi trong lúc lấy lại mã mới và thông báo các tab khác. Không phát lại thao tác ghi bị từ chối.

Trong required, API dùng kiểm tra CSRF chuẩn của Django cùng Origin chính xác kể cả trên view DRF và trước khi có phiên Django. Lỗi trả 403 trước thao tác nghiệp vụ. `POST /live/pdf-export/` phải chuyển đúng mã do trình duyệt gửi, Origin, cookie web, cookie CSRF, tám header nội bộ và ID trang tới `POST /api/company-sso/v1/live/pdf-authorize/` chỉ cho Live trên mạng riêng. Chặn URL này từ trình duyệt tại gateway và Caddy. API kiểm CSRF, phiên, định danh, quyền xem và xuất đúng trang. Chỉ dựng PDF sau khi được phép. Thiếu mã thì từ chối, không lấy giá trị từ cookie để tự tạo header cho PDF. Không dùng GET kiểm quyền trang thay cho bước này. Mỗi ảnh riêng vẫn phải qua kiểm tra quyền.

WebSocket dùng Origin chuẩn, grant và phiên ở handshake. Vì trình duyệt không đặt được header tùy ý khi mở socket, yêu cầu thông điệp xác thực đầu tiên gửi mã CSRF từ Web, không đặt trong URL. Live chuyển mã cùng cặp cookie tới API khi kiểm tra thao tác ghi. Mã hết hiệu lực thì đóng socket và yêu cầu xác thực lại. Không nhận nội dung tài liệu trước khi xác thực thành công. Đổi tài khoản hoặc xoay mã phải hủy yêu cầu và ngắt socket cũ trước khi cho phép gửi tiếp. Hai endpoint Live nội bộ chỉ nhận lưu lượng từ dịch vụ Live đã xác thực bằng chứng thư chuyên biệt, trên listener nội bộ của API. Chứng thư này không gọi được giao diện quản trị hoặc resolve của gateway. Không chấp nhận header do client tự khai để chứng minh danh tính dịch vụ.

### Web, Live và kết thúc phiên

- Web phân biệt mất gateway với mất phiên Django. Chỉ thử lại GET an toàn một lần sau xác minh cùng người. 401 từ gateway khóa giao diện và mời đăng nhập lại bằng điều hướng cấp trang. Khi còn nội dung chưa đồng bộ, cảnh báo và cho người dùng xác nhận trước khi rời trang. Không hứa phục hồi bản nháp chưa lưu. Mỗi lần đổi danh tính, hết phiên hoặc logout phải dừng kết nối, hủy yêu cầu đang chờ, tăng generation, bỏ cache store, IndexedDB/Yjs và loại phản hồi cũ. Đồng bộ trạng thái giữa các tab, kiểm tra lại khi online, focus và pageshow. Không gửi context vào JavaScript.
- Live kiểm tra đủ tám header gateway khi mở kết nối. Giữ trong bộ nhớ theo socket, chuyển chúng cùng đúng cookie web, CSRF và Origin chỉ cho Plane API nội bộ qua danh sách đích cố định. Không chuyển tới URL ảnh ngoài hoặc log. Kiểm tra `live-access` khi mở, trước ghi, trước xuất và khi kiểm lại. Ràng buộc user, project, page và read_only. `effective_until` lấy hạn sớm nhất như API. Viết bộ kiểm tra định kỳ để xác minh lại sau tối đa 55 giây và đóng chậm nhất ở giây 60 hoặc đúng hạn sớm hơn, kể cả khi API treo. Mất quyền thì đóng, không ghi bù dưới người khác. Kiểm thử cold load và PDF có ảnh.

**R1.2 · Ghi Live theo từng người gửi.** Trong required, xử lý tuần tự theo trang ở một tiến trình Live. Không bật nhiều replica ghi đồng thời nếu chưa có cơ chế điều phối theo trang đã kiểm chứng. Không dùng cơ chế gộp rồi lưu sau 10 giây của PR #1 làm điểm kiểm quyền duy nhất.

1. Giữ dữ liệu đến trong bản tạm riêng của bên gửi, kể cả đổi tiêu đề và đồng bộ lại sau khi mất mạng. Chưa gộp vào Yjs chung, chưa phát cho người khác. Ràng buộc người gửi theo socket đã xác minh, không đọc user_id từ payload.
2. Với từng thay đổi, tạo bản dự kiến từ phiên bản đã xác nhận gần nhất. Gọi `POST /api/company-sso/v1/live/commit/` chỉ cho Live với cùng điều kiện mạng, CSRF, phiên và grant như trên. Gửi ID trang, dự án, mã kiểm tra của bản gốc, tiêu đề và nội dung dự kiến. API xác minh lại quyền sửa trước khi ghi, khóa các hàng quyền rồi khóa trang, đối chiếu phạm vi, phiên bản và điều kiện sửa. Mã kiểm tra dùng SHA-256 của tiêu đề và dữ liệu nhị phân gốc với độ dài từng trường mã hóa rõ ràng, phân biệt null và rỗng. Không cần cột mới trên Page. Lưu nội dung, tiêu đề và lịch sử đúng người trong cùng giao dịch.
3. Chỉ sau xác nhận commit mới cập nhật trạng thái chung, phát và xác nhận với bên gửi. Xung đột bản gốc trả 409, tải lại bản đã lưu và yêu cầu đồng bộ lại. Khi mất phản hồi, đọc lại DB trước khi xử lý tiếp, không tự ghi lại. Nếu bị từ chối, bỏ bản tạm và ngắt nguồn gửi. Không để đường lưu trễ, đồng bộ tiêu đề hoặc client ngoại tuyến đưa lại phần bị từ chối dưới tên người khác. Trong off giữ quy trình CE. Đo độ trễ khi nhiều người sửa cùng trang và khi xuất PDF.
- `POST /auth/sign-out/` dùng CSRF, Origin, grant và phiên web khớp. API thu hồi đúng context và sid qua mTLS, xóa phiên web, trả 204. Gateway xóa cookie riêng của Plane khi 204, đưa người dùng tới trang tĩnh đã đăng xuất. Phiên admin chung sid cũng mất hiệu lực. Đăng xuất riêng trang quản trị chỉ kết thúc phiên admin. Không gọi logout toàn Microsoft, Cloudflare hoặc Excel. Gateway đặt cookie đánh dấu đã thoát dành riêng cho host, chỉ để điều hướng về `/signed-out` trong trình duyệt cho đến khi người dùng bấm đăng nhập. Không dùng dấu này để cấp quyền. Chặn GET logout của OAuth2 Proxy. Nếu phiên web đã mất, không thu hồi một grant mới chỉ vì nhận yêu cầu trễ. Nếu revoke timeout, khóa giao diện, xóa phiên web cục bộ và yêu cầu Nginx xóa cookie gateway trên đúng phản hồi logout đã qua CSRF, báo chưa xác nhận đăng xuất toàn bộ, không tự đăng nhập. Vé bị sao chép trước đó có thể còn hiệu lực tới D nếu chưa thu hồi được. Khi nghi lộ vé, dùng khóa Identity khẩn cấp. Khi grant mất, 401 giữ trạng thái đã thoát. Thử chéo hai tab và trường hợp phản hồi đến muộn.
**R1.4 · Thu hồi khẩn cấp.** Xác minh độc lập cặp ID, xem trước và xác nhận lệnh. Đóng cấp mới cho cặp đó bằng freeze, ghi chặn bền vững trên DB chính theo mục 2, tăng revision rồi đồng bộ chính sách. Không giữ khóa DB khi gọi mạng. Nếu freeze lỗi, khóa riêng đường vào Plane, ngắt Live và vẫn ghi chặn ở DB. Không báo hoàn tất hoặc mở lại lưu lượng nếu chưa đối chiếu được kết quả. Khi đã có Identity, cùng giao dịch phải khóa Identity, tăng phiên bản, xóa phiên web và quản trị, thu hồi lời mời đang mở mà người đó gửi hoặc nhận. Tác vụ gửi kiểm tra lại trạng thái. Nếu chưa có Identity, không tạo tài khoản giả. Khi chặn có hiệu lực, grant cũ không qua được resolve, không cho callback hay lần mở phiên mới tạo quyền. Hoàn tất cả việc gỡ vai trò và xử lý tài khoản Entra theo quy trình công ty.

Mở lại cần quyết định riêng sau đối soát cùng người. Giữ gateway chặn khi cập nhật DB, ghi released_at và mốc xác thực mới, tăng revision, rồi đồng bộ thành công mới cho đăng nhập mới. Không tự phục hồi phiên hoặc lời mời. Tình trạng chưa đồng bộ phải có cảnh báo. Không dùng thời gian hết hạn vé hay thao tác xóa grant đơn lẻ thay cho lệnh chặn.

### R1.7 · Worker và webhook

Đề xuất bản đầu không hỗ trợ webhook đi trong required. Chặn tạo, bật lại, xếp hàng và phát webhook. Worker kiểm tra mode trước mọi lần gửi, kể cả retry từ phiên bản cũ, trước khi đọc đích, dựng payload hoặc gọi mạng. Tác vụ không đủ thông tin hoặc thuộc lần chạy trước chuyển đổi phải được cách ly, không tự thử lại. Không chuyển tác vụ cũ tới đích mới. Chỉ ghi request_id, mã sự kiện, thời điểm, kết quả, số lần thử và lý do đã lọc. Cấm ghi payload, URL, header và nội dung phản hồi vào WebhookLog, log lỗi hoặc tracing.

Trước chuyển đổi và quay lui, ngừng tiến trình gửi cũ, kiểm kê cả hàng đợi trì hoãn và tác vụ đang giữ trong worker. Tách hàng đợi của phiên bản mới, không tự phát lại tác vụ cách ly khi trở về off. Xác nhận không có webhook hoạt động trước khi mở lưu lượng. Nếu cần webhook trong required sau này, cần thiết kế riêng về quyền gửi, phiên bản đích, phạm vi, kiểm tra mỗi lần thử và lưu vết.

### Theo dõi và kiểm tra trước khi phát hành

Đếm permit, deny theo mã lý do, timeout resolve, lỗi chứng thư, số grant, lỗi logout, thời gian đóng socket, độ trễ auth và 5xx theo ứng dụng. Ghi UTC, request_id, ID nội bộ cần thiết và kết quả vào kênh hạn chế. Cấm log cookie, token, context, URL callback có query, toàn bộ header, email đầy đủ, nội dung công việc hoặc thân request. Kiểm tra cả log lỗi proxy, debug, báo lỗi ứng dụng và tracing. Khi mất kiểm soát xác thực, giữ trạng thái từ chối và khóa riêng host Plane.

Bằng chứng cần kèm theo bản phát hành gồm kết quả [ma trận nghiệm thu](2026-12-17-plane-app-gateway-design.md), đối chiếu phiên bản hai kho, chứng cứ đã che dữ liệu nhạy cảm và diễn tập hồi phục. Hành vi chính xác của OAuth2 Proxy, Entra, WebSocket và tệp qua Tunnel cần xác nhận trên Ubuntu. Tài liệu tham chiếu thêm gồm [tùy chọn OAuth2 Proxy](https://oauth2-proxy.github.io/oauth2-proxy/configuration/overview/) và [cách cấu hình role của Entra](https://learn.microsoft.com/en-us/entra/identity-platform/howto-add-app-roles-in-apps).
