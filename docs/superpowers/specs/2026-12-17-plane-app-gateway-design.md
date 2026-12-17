# Plane qua App Gateway · Đặc tả phương án B

17/12/2026 · Chờ duyệt thiết kế · Chưa thay đổi dịch vụ hay quyền truy cập.

**Nền mã nguồn đã chốt** — Viết mới phần SSO của Plane trên đúng mã sau khi hợp nhất [PR #1](https://github.com/maxuanquang/plane/pull/1), commit [bc2bcda](https://github.com/maxuanquang/plane/commit/bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833). Giữ cây công việc và loại công việc. PR #3 cung cấp mốc đối chiếu hành vi và dữ liệu đã triển khai. Đề xuất chỉ mang sang một tệp từ PR #3 là migration `company_sso.0001_initial` đã phát hành.

**Kiến trúc đã chốt** — Dùng App Gateway cho đăng nhập Microsoft của Plane. Các ứng dụng đang chạy giữ nguyên mã nguồn, giao thức nhận danh tính và quyền hiện có. Nhân viên đủ điều kiện được tạo tài khoản Plane khi đăng nhập lần đầu. Quản trị viên vẫn phải mời họ vào workspace.

**Đề xuất để duyệt** — Dùng vai trò `Plane.Access` gán trực tiếp cho từng nhân viên. Tách cấu hình và phiên của Plane trong App Gateway. Giữ khóa người dùng `(tid, oid)` của Plane. Giới hạn mỗi phiên ở cổng trong 10 phút như cấu hình gateway hiện có. Thêm cột `reauth_after` trong bảng định danh của module SSO để vé cũ không mở lại được phiên sau khi quản trị viên mở khóa tài khoản. Chi phí là thêm một bộ kiểm tra phiên nội bộ và đôi lúc phải quay lại Microsoft để xác thực khi đang làm việc.

Đọc cùng [thiết kế chi tiết và dữ liệu](2026-12-17-plane-app-gateway-lld.md) và [bảng xử lý từng tệp PR #2, #3](2026-12-17-plane-app-gateway-inventory.md). Ba tệp tạo thành một đặc tả. Khi có khác biệt với tài liệu Microsoft SSO cũ, bộ này quy định hành vi đích sau khi được duyệt. Kế hoạch cũ không áp dụng cho thay đổi này. Mục 6 liên kết đủ 12 phát hiện của lần rà soát tại `2aa4a8d` với quy tắc thiết kế và ca nghiệm thu.

## 1. Mục đích và giới hạn

Dùng chung cách cấp quyền ứng dụng qua Microsoft Entra ID, bỏ kiểm tra Cloudflare Access trong Plane và tránh duy trì hai nơi xác thực cùng một người. Cloudflare Tunnel vẫn chuyển lưu lượng. Plane quyết định người dùng có quyền làm gì với dữ liệu sau khi qua cổng.

Phạm vi gồm đường vào web, quản trị, API, tệp, cộng tác Live, xuất PDF, phiên, lời mời và thu hồi. Không chuyển ứng dụng khác, đổi cấu hình SSH, sửa tích hợp Microsoft dùng chung của Cloudflare, thay giao diện công việc, tự đồng bộ danh bạ hay cấp quyền quản trị từ vai trò Entra. Không dùng nhóm trả phí, email OTP hoặc liên kết công khai để thay vai trò. Chưa cho phép mở quyền nhân viên, merge hay triển khai trong lần duyệt tài liệu này.

**Phạm vi đã thu gọn.** Microsoft Entra quản lý quyền vào ứng dụng. Plane chỉ khóa cục bộ những danh tính đã liên kết. Không lập danh sách chặn riêng hoặc đồng bộ lệnh khóa tới gateway. Giữ nguyên webhook của Plane Community tại PR #1. Việc phát triển, tùy chỉnh và cấu hình webhook nằm ngoài phạm vi SSO. Live dùng cơ chế gộp và lưu tài liệu của PR #1. Đăng nhập dùng luồng OIDC của App Gateway, không điều phối các lượt đăng nhập giữa các tab.

### Vì sao bắt đầu từ PR #1

| Cách tổ chức mã | Lợi ích | Chi phí |
| --- | --- | --- |
| **Viết mới từ PR #1, đã chọn** | Mỗi thay đổi vào mã gốc phải có lý do riêng. Có thể đo chính xác phạm vi tùy chỉnh để nâng cấp CE. | Phải viết lại và kiểm thử phần cấp quyền, lời mời, phiên, tệp và cộng tác mà PR #1 chưa có. |
| Sửa tiếp PR #3 | Tận dụng các mô-đun và kiểm thử đã có. | Mang theo 115 tệp đã sửa cùng 65 tệp đã thêm, phải tách phần phụ thuộc Cloudflare Access khỏi phần nghiệp vụ. |

Nhánh viết mã phải tách từ `bc2bcda` trong worktree riêng. Bản thiết kế ở PR #4 vẫn gửi vào `preview` để người duyệt đọc cùng lịch sử. Khi đưa mã mới về `preview`, phải loại các thay đổi của PR #3 khỏi kết quả cuối cùng, kể cả những tệp mà nhánh mới chưa từng sửa. Chỉ mở PR tích hợp khi đã đối chiếu cây mã như [phụ lục](2026-12-17-plane-app-gateway-inventory.md) quy định. Không viết lại lịch sử nhánh chung, không hạ phiên bản dịch vụ hoặc cơ sở dữ liệu về PR #1.

### Các phương án xác thực đã cân nhắc

| Cách làm | Lợi ích | Hạn chế và quyết định |
| --- | --- | --- |
| Dùng các trường sẵn có của gateway, nhận diện bằng issuer và sub | Ít thay đổi ở cổng | sub phụ thuộc ứng dụng đăng nhập. Phải di chuyển hoặc liên kết lại tài khoản cũ. Dùng email để tự nối có thể trao nhầm dữ liệu. |
| **B · Bổ sung định danh riêng cho Plane** | Giữ nguyên khóa hiện có của Plane và giao thức ứng dụng khác. Có thể gỡ riêng Plane. | Cần thêm kiểm chứng nguồn danh tính và vòng đời phiên ở cổng. Đã chọn. |
| Duy trì bộ xác minh Cloudflare Access cũ cùng gateway | Có thể tận dụng đường cũ | Hai nơi tính hạn phiên và quyết định quyền. Chỉ giữ bản phát hành cũ làm phương án quay lui. |

Mốc đối chiếu gồm Plane `preview@4832afa` sau khi hợp nhất tài liệu PR #2, bản SSO cũ `9140d3b` của PR #3 và App Gateway `main@127e3e3`. Trong kho gateway, xem `config/nginx/snippets/{auth,identity,oauth,logout}.conf`, `config/oauth2-proxy/oauth2-proxy.cfg.example`, `deploy/ubuntu/excel.compose.yaml` và `docs/operations/app-onboarding.md`. Cấu hình gốc chỉ chuyển năm trường, lọc cookie ứng dụng và tắt chuyển Authorization. Plane cần thêm cookie phiên, CSRF và kết nối WebSocket.

## 2. Ai được vào và sẽ thấy gì

| Điều kiện | Kết quả |
| --- | --- |
| Chưa đăng nhập, mở liên kết web | Đăng nhập Microsoft rồi quay lại đường dẫn nội bộ an toàn. Có thể dùng phiên Microsoft còn hiệu lực. |
| Sai tenant, tài khoản ngoài công ty, thiếu vai trò hoặc sai miền | Từ chối trước khi tạo tài khoản. Quyền ở app khác không mở Plane. |
| Đủ điều kiện, lần đầu, chưa có lời mời | Tạo User, Profile và Identity đúng một lần. Hiện “Bạn chưa được mời vào không gian làm việc nào” và nút đăng xuất. Không lộ danh sách workspace hay dự án. |
| Được mời | Xem tên, người mời, vai trò và hạn từng lời mời trong Plane. Có thể để sau hoặc chấp nhận riêng từng lời mời. SMTP tắt vẫn dùng được. |
| Đã là thành viên | Giữ nguyên ID, lịch sử, quyền và đường dẫn hợp lệ. Chỉ được tự tham gia dự án Public trong workspace đã có quyền theo quy tắc hiện hành. |
| Đổi tài khoản, thay UPN hoặc trùng email | Khóa giao diện cũ. Khi cần đối soát, hiện mã tra cứu cho quản trị viên. Không chuyển quyền bằng so khớp email. |
| Hết phiên khi đang sửa | Dừng ghi, báo “Phiên đã hết hạn. Đăng nhập lại để tiếp tục”. Cảnh báo nếu còn thay đổi chưa đồng bộ. Không tự phát lại thao tác ghi. |
| Nhiều tab cùng đăng nhập | Trình duyệt dùng cookie hiện hành. Khi phát hiện đổi phiên hoặc đổi người, tab cũ dừng gửi, bỏ dữ liệu cục bộ của phiên cũ và tải lại theo phiên hiện hành. |
| Dịch vụ phiên gặp sự cố | Dừng truy cập, báo tạm thời không xác minh được phiên. Người dùng có thể thử lại, không bị chuyển về Microsoft liên tục. |
| Đã gỡ vai trò trước lần đăng nhập đầu tiên | Khi Entra đã ngừng cấp vai trò và các vé cũ hết hiệu lực, gateway từ chối. Trong thời gian cập nhật quyền, người có vé hợp lệ vẫn có thể tạo tài khoản Plane. Họ vẫn cần được mời và chấp nhận lời mời để vào workspace. |

**Cấp quyền.** Duy trì yêu cầu gán quyền tại Enterprise Application hiện hữu. Thêm vai trò dành cho User, giá trị chính xác `Plane.Access` với ID mới và URI HTTPS callback chính xác cho host Plane. Giữ mọi role ID, URI, người dùng, assignment và yêu cầu quyền khác. Đối chiếu bản trước/sau, tránh thay cả danh sách bằng cấu hình thiếu. Không cấp quyền Microsoft Graph mới cho ứng dụng. Cấp trực tiếp theo danh sách nhân viên đang làm việc, tài khoản cá nhân loại Member, đang hoạt động và có UPN thuộc đúng miền. Loại khách, tài khoản dịch vụ, hộp thư chung, tài khoản bị khóa và người đã nghỉ. Tài khoản mới cần được gán khi tiếp nhận. Không suy ra tư cách nhân viên từ hậu tố email. Người quản trị Plane cũng cần vai trò vào cổng.

**Giới hạn cần hiểu.** Việc xác nhận là nhân viên dựa vào quy trình gán và rà soát quyền của quản trị viên. Token không chứng minh riêng rằng một Member là người thật, còn đi làm hay đang dùng hộp thư chung. Dùng UPN do tổ chức quản lý làm địa chỉ tài khoản, kể cả khi trường mail trống. Đối soát UPN khác mail trước khi mở quyền. Không gửi nội dung riêng tới địa chỉ chưa được xác nhận nhận thư đúng người.

### Quy tắc quản trị và bàn giao tài khoản

- **Quản trị workspace** dùng SSO. Quyền quản trị hệ thống đòi hỏi thêm liên kết đã đối soát, vai trò InstanceAdmin hợp lệ và bước xác minh mật khẩu riêng. Bản này chỉ hỗ trợ quản trị hệ thống đã có mật khẩu dùng được. Chặn cấp vai trò đó cho tài khoản chỉ có SSO. Không hạn chế việc bổ nhiệm quản trị workspace theo quyền hiện hành.
- **Khi nhân viên nghỉ việc**, gỡ vai trò `Plane.Access` và xử lý tài khoản Microsoft theo quy trình công ty. Nếu đã có Identity, khóa ngay trong Plane và thu hồi phiên. Nếu chưa có, kiểm tra lại sau khi Entra cập nhật quyền để xử lý trường hợp vừa đăng nhập lần đầu. Khi cấp lại địa chỉ cho người khác, yêu cầu đối tượng Entra mới với oid mới. Không chuyển tài khoản Microsoft, liên kết Plane hoặc tư cách thành viên giữa hai người.
- **Cấp quyền dự án** phải phù hợp với quyền workspace khi cấp và khi nhận. Việc cấp mới và kiểm tra quyền đã tồn tại là hai thao tác riêng. Giữ ngoại lệ của PR #1 cho quản trị workspace đang là Guest dự án khi gán loại cho việc họ được xem. Xem ma trận ở mục 2 của LLD.

## 3. System design

```mermaid
flowchart LR
  B[Trình duyệt] --> T[Cloudflare Tunnel]
  T --> G[Nginx của App Gateway cho Plane]
  G -->|Kiểm tra và callback| V[Bộ kiểm tra phiên Plane]
  V --> O[OAuth2 Proxy riêng]
  O --> E[Microsoft Entra ID]
  V -->|Khóa xác minh| E
  O --> R[(Redis riêng cho Plane)]
  V -->|Kiểm tra phiên| R
  G -->|Yêu cầu đã kiểm tra| C[Caddy nội bộ]
  C --> W[Web và Admin]
  C --> A[Plane API]
  C --> L[Live và PDF]
  L -->|Quyền trang khi kết nối, kiểm tra định kỳ và xuất PDF| A
  A -->|mTLS nội bộ| V
  A --> D[(PostgreSQL)]
  A --> F[Kho tệp riêng]
  M[Lệnh quản trị nội bộ] -->|Khóa hoặc mở lại liên kết hiện có| D
  A --> Q[Hàng đợi tác vụ]
  Q --> J[Worker kiểm tra lại quyền]
  J --> D
```

- **App Gateway** sở hữu đăng nhập, kiểm tra role, xác minh token và cấp mã tham chiếu phiên. Đề xuất một cấu hình triển khai tùy chọn theo mẫu Excel, dùng cùng kho mã, ảnh cơ sở và đăng ký Entra. Riêng Plane có Nginx, OAuth2 Proxy, Redis, bí mật cookie, thông tin xác thực dịch vụ và bộ kiểm tra riêng. Không khởi động lại các dịch vụ app khác khi cập nhật Plane. Phân bổ giới hạn CPU, RAM, kết nối, dung lượng Redis và đo tải trước khi dùng chung máy.
- **Plane** chỉ nhận thông tin qua tuyến nội bộ. API xác nhận mã phiên qua kết nối TLS xác thực hai chiều (mTLS), rồi mới cho phép tạo hoặc dùng phiên Django. Mã này cho phép kiểm tra lại kết nối Live sau khi đã nâng cấp WebSocket mà không chuyển token Microsoft qua Plane. Không cho Web, Live hoặc worker truy cập trực tiếp kho phiên gateway.
- **Hạ tầng** chỉ đưa cổng Nginx của Plane ra loopback cho Tunnel. Caddy, API, Live, OAuth2 Proxy, Redis và đường kiểm tra nội bộ không công bố cổng ra máy chủ. Gỡ đường tới cổng Caddy cũ khi chuyển. Mạng Docker riêng, chỉ cặp dịch vụ cần liên lạc mới dùng chung mạng. Thiết lập kiểm tra ở Caddy và API cho truy cập trực tiếp, thu hẹp trusted proxies. Không dùng IP làm bằng chứng danh tính người dùng.

### Ranh giới trách nhiệm sau rà soát

| Thành phần | Điều kiện phải bảo đảm |
| --- | --- |
| Gateway và Redis | Xác minh vai trò Plane trong token và kiểm tra riêng từng vé. Lỗi kho phiên phải dừng truy cập. |
| Plane API và PostgreSQL | Kiểm tra trạng thái tài khoản, liên kết, phiên bản và quyền trên DB chính. Áp dụng khóa cục bộ khi đã có Identity. Không cho phép lần lưu tùy chọn khôi phục vai trò cũ. |
| Web và Admin | Lấy mã CSRF mới sau khi xoay phiên, ngừng gửi yêu cầu cũ khi đổi người. Tách quyền quản trị hệ thống, workspace và dự án. |
| Live và PDF | Kiểm tra phiên và quyền trang khi mở kết nối và định kỳ. Giữ cách gộp, đồng bộ tiêu đề và lưu trang của CE. Kiểm tra CSRF và quyền xuất PDF trước khi dựng tệp. |
| Worker | Kiểm tra quyền và địa chỉ trước khi gửi thư mời SSO. Không thay đổi luồng webhook của CE. |

**Giới hạn của thiết kế.** Khi thu hồi quyền, kết nối Live có thể tiếp tục nhận thay đổi cho đến lần kiểm tra kế tiếp, tối đa 60 giây hoặc sớm hơn nếu phiên hết hạn. Thay đổi đã gộp có thể được lưu cùng nội dung của người khác. Khi nhiều tab đăng nhập đồng thời, từng lượt hợp lệ có thể tạo phiên riêng. Việc trình duyệt nhận cookie mới không tự thu hồi phiên khác trên máy chủ.

### Tương thích ngược có thể kiểm chứng

Gán một role trên ứng dụng Entra dùng chung có thể khiến người đó vượt qua bước đăng nhập chung, hoặc làm token có thêm phần tử trong `roles`. Phải chứng minh từng ứng dụng kiểm tra đúng vai trò của mình, không chỉ kiểm tra đã đăng nhập. Nếu có ứng dụng chỉ kiểm tra đăng nhập hoặc so cả chuỗi vai trò, **dừng mở quyền**. Không tự sửa ứng dụng đó. Trình phương án tách đăng ký Entra để duyệt lại nếu cần.

| Quyền trực tiếp | Plane | Excel |
| --- | --- | --- |
| Không có role của hai ứng dụng | Từ chối | Từ chối |
| Chỉ Plane.Access | Qua cổng, vẫn cần lời mời | Từ chối |
| Chỉ Excel.Access | Từ chối | Như trước |
| Có cả hai | Qua cổng | Như trước, giữ dữ liệu theo issuer và sub |

Theo `config/nginx/snippets/excel-routes.conf`, tuyến sử dụng chấp nhận `Excel.Access` hoặc `Excel.Catalog.Manage`, còn tuyến quản lý chỉ chấp nhận `Excel.Catalog.Manage`. Thử cả trường hợp người chỉ có quyền quản lý và trường hợp họ được cấp thêm Plane. Không giả định mọi ứng dụng kiểm tra role giống Excel. Giữ nguyên `user_id_claim=sub`, issuer, cookie, giới hạn phiên, redirect, đăng xuất, cấu hình mặc định và năm header của các ứng dụng cũ. Không gửi header bổ sung sang các ứng dụng này. Nguy cơ còn lại là lỗi thao tác trên đăng ký dùng chung, gián đoạn Entra hoặc cạn tài nguyên máy chủ.

## 4. Vận hành, nâng cấp và quay lui

**Điều kiện chuyển** — Có bản phát hành tương thích của hai kho, chứng cứ kiểm thử Docker trên Ubuntu riêng, bản sao lưu đã kiểm tra khôi phục, danh sách cấu hình và quyền trước/sau, đường quản trị cứu hộ qua SSH hoạt động. Kiểm tra định danh quản trị bằng đúng cặp ID, phiên quản trị, danh sách lời mời cũ, thành viên mồ côi, email trùng, hàng đợi và tác vụ gửi. Ghi mốc đối chiếu ID, số lượng và quyền trên người dùng, workspace, dự án, công việc, cây, loại công việc và tệp. Chặn chuyển nếu còn sai lệch. Kiểm tra ít nhất một quản trị viên đăng nhập được bằng cả hai bước. Trước khi chuyển, kiểm tra thủ công các webhook đang hoạt động và tác vụ gửi đang chờ, kể cả thử lại. Nếu có, báo quản trị viên để đối soát ảnh hưởng. Không tự tắt tích hợp, sửa cấu hình hoặc xóa tác vụ.

**Điều kiện bảo toàn quyền quản trị** — Trước khi chuyển, kiểm tra email do Access trả cho bản cũ, email trong Plane và UPN đã xác minh từ Entra cho cùng cặp `(tid, oid)` của quản trị viên. Sau khi bỏ khoảng trắng ngoài và chuyển chữ thường, ba giá trị phải trùng nhau. Nếu khác hoặc thiếu dữ kiện, giữ nguyên hệ thống đang chạy và dừng chuyển đổi. Không tự đổi email rồi đổi ngược khi quay lui. Bất kỳ yêu cầu đổi địa chỉ nào phải được xử lý riêng trước khi thử lại. Áp dụng cùng nguyên tắc đối soát cho các liên kết đang hoạt động thuộc đợt chuyển.

**Trạng thái chuyển an toàn** — Khóa lưu lượng Plane và đóng Live, dừng ghi và tác vụ liên quan. Không chạy lẫn bản cũ và mới. Vô hiệu phiên web và quản trị cũ, bật bản mới bắt buộc gateway, kiểm tra origin cũ đã đóng. Đưa Tunnel riêng của Plane qua gateway giới hạn quản trị trước khi bỏ Access riêng của Plane. Kiểm tra lại từ bên ngoài, kể cả đường cũ và từ mạng nội bộ. Chỉ mở cho danh sách nhân viên sau kiểm tra và phê duyệt riêng. Không sửa tích hợp Access dùng chung hay xóa trường được app khác sử dụng.

**Quay lui** — Khi sai người, lộ dữ liệu, quản trị viên bị chặn, ảnh hưởng app khác hoặc mất kiểm soát phiên, khóa host Plane trước. Thu hồi grant và phiên Plane, đóng Live, dừng tác vụ gửi và đối chiếu lời mời phát sinh. Giữ lịch sử, giữ các lời mời cũ còn hiệu lực. Chỉ đóng các lời mời phát sinh có rủi ro đã xác nhận theo quy trình có nhật ký. Không mở lại lời mời đã nhận, hết hạn hoặc bị thu hồi. Khôi phục Access giới hạn quản trị và xác nhận chặn người khác trước khi trả Tunnel về bản cũ `required` và cấu hình tương ứng. Chỉ rút role, assignment, callback và bí mật riêng của Plane sau khi xác nhận không còn phụ thuộc. Không tự phục hồi đè PostgreSQL, hạ migration hoặc chuyển `off` để xử lý sự cố. Xác minh lại trạng thái các Identity đã khóa và khả năng đăng nhập của quản trị viên đã đối soát.

**Nâng cấp** — Giữ mã cổng trong kho gateway. Plane gom giao tiếp vào `company_sso`, một bộ chuyển đổi Live và lớp quản lý phiên web. Không tạo nhánh sửa riêng cho từng phiên bản CE. Đối chiếu đường dẫn, hành động, quyền, cookie, hợp đồng Live, luồng tệp và hook trước mỗi lần cập nhật. Mỗi điểm sửa mã PR #1 phải ghi rõ lý do, phương án dùng cơ chế mở rộng sẵn có, kiểm thử tương ứng và điều kiện gỡ bỏ. Dùng PR #1 làm chuẩn so sánh hành vi `off`. Đường mới mặc định bị từ chối đến khi được phân loại. Không tự cập nhật dấu kiểm tra danh sách route để vượt CI. Xem điều kiện theo tệp ở phụ lục.

## 5. Điều kiện nghiệm thu

Tất cả là yêu cầu kiểm thử cho bản triển khai tương lai. Chưa có kết quả runtime cho B.

| Nhóm | Bằng chứng bắt buộc |
| --- | --- |
| Nền mã | Xác minh commit khởi điểm và danh sách thay đổi so với PR #1. Đối chiếu cả 180 đường dẫn PR #3 trong kết quả tích hợp. Không còn mã xác thực Access cũ. Kiểm tra cây, độ sâu, loại công việc và quyền cấu hình trong cả hai chế độ. |
| Tương thích | Chạy kiểm thử gateway mặc định và Excel khi tắt và bật cấu hình Plane. Thử ma trận trên, nhiều role theo thứ tự khác, tên gần giống, logout hai chiều, chủ dữ liệu cũ, SSH và ứng dụng ngoài gateway. Đối chiếu cấu hình đã render và từng header. |
| Danh tính | Token thật của môi trường thử đúng phiên bản, sai issuer/audience/nonce/role/tenant, khóa đổi, tài khoản không có mail, UPN đổi, email tái cấp, trùng ID, hai tab đăng nhập đồng thời. Không rò token ở callback, lỗi, log hay upstream. |
| Phân quyền | Dùng 14 trường hợp ở [mục 8 đặc tả cũ](2026-12-17-microsoft-sso-design.md) làm cơ sở. Thay nhóm bằng role và JWT Access bằng phiên gateway. Giữ nguyên yêu cầu về workspace, dự án, lời mời, tệp, tác vụ, tranh chấp đồng thời và quản trị. Với Live và nhiều tab, áp dụng phạm vi ở mục 6. |
| Phiên | Thử hết hạn khi đang gõ, đăng xuất chậm, đổi người giữa hai tab, offline, mất Redis, hết hạn chứng thư, lỗi DNS, timeout, thu hồi khi mở Live, PDF có ảnh và tải tệp. Đo từ lúc khóa cục bộ đến yêu cầu kế tiếp và đóng Live trong 60 giây. |
| Thu hồi Entra | Thử bỏ role, khóa tài khoản, thu hồi phiên Microsoft riêng biệt. Đo đến khi yêu cầu cũ và xác thực lại đều bị từ chối. Mục tiêu kiểm thử là từ chối cả hai trong 15 phút sau khi gỡ vai trò hoặc khóa tài khoản. Nếu vượt mức thì chưa mở rộng. Giới hạn 10 phút của từng vé không bảo đảm thời gian thu hồi tổng thể vì có thể phát sinh vé mới trong lúc Entra cập nhật quyền. Thu hồi phiên Microsoft đơn thuần có thể vẫn cho phép đăng nhập mới khi người đó còn quyền. |
| Nâng cấp và hồi phục | Cài mới, nâng cấp từ DB PR #1 chưa có SSO và DB PR #3 đã có dữ liệu, CE tắt SSO, đổi phiên bản CE, route chưa xét, diễn tập quay lui và so dữ liệu theo ID. Thử lưu, tải, tải lại, truy cập chéo và gián đoạn mạng. |
| Chất lượng vận hành | Đo độ trễ p95, tải Redis, CPU/RAM, số kết nối Live và lỗi khi 30 người dùng cùng thao tác. So với mốc trước thay đổi của Plane và Excel. Điều tra mọi 5xx, lỗi chéo hoặc suy giảm đáng kể trước khi duyệt. |

Người triển khai chọn thư viện, cấu trúc mã nội bộ, cách đóng gói và công cụ kiểm thử trong các ràng buộc trên. Thay đổi khóa định danh, mô hình cấp quyền, cách tin cậy phiên hoặc tác động ứng dụng khác phải được duyệt lại.

## 6. Đối chiếu 12 phát hiện sau rà soát

Mã ở cột đầu tương ứng với số mục trong báo cáo ngày 17/12. R1.2 và R1.5 ghi nhận hai cơ chế đã bỏ và phạm vi kiểm tra còn lại. R1.4 ghi nhận giới hạn thu hồi quyền. R1.7 chỉ yêu cầu đối chiếu phạm vi và kiểm tra thủ công trước khi chuyển. Các ca thử hệ thống chạy trên Ubuntu. Các ca này bổ sung cho mục 5, chưa phải kết quả chạy thử. Trong [LLD](2026-12-17-plane-app-gateway-lld.md), tìm mã có tiền tố R, ví dụ `R1.1`.

| Mục | Nội dung và vị trí trong LLD | Tình huống và kết quả bắt buộc |
| --- | --- | --- |
| 1.1 | Lưu tùy chọn · mục 2 | Dừng giữa lúc đọc và ghi, hạ quyền hoặc gỡ thành viên ở giao dịch khác. Không khôi phục role hay is_active ở workspace hoặc dự án. Lệnh tái kích hoạt theo email bị chặn. |
| 1.2 | Live · mục 3 | Hai người cùng sửa nội dung và tiêu đề, lưu rồi tải lại theo cơ chế CE. Thử mất quyền khi đang mở trang. Đo thời gian đóng kết nối và kiểm tra không thể kết nối lại khi thiếu quyền. |
| 1.3 | Thời điểm buộc đăng nhập lại · mục 2 | Đồng hồ Entra nhanh 20 giây, khóa rồi mở sau 5 giây. Xóa cookie Django, gọi initial bằng vé cũ. Từ chối tại mốc 0 và +30 giây. Thử vé mới ở +31 giây, cùng các điều kiện khác hợp lệ. Kiểm cả Web, Admin và Live. |
| 1.4 | Thu hồi qua Entra · mục 2 và 3 | Thử gỡ vai trò trước lần đầu và giữa lúc đăng nhập. Đo đến khi cả vé cũ và lần đăng nhập mới đều bị từ chối. Nếu tài khoản đã được tạo trong thời gian chờ, xác nhận không tự gia nhập workspace và kiểm tra khóa cục bộ sau đối soát. |
| 1.5 | Phiên trên nhiều tab · mục 1 và 3 | Mở nhiều tab, thử cùng và khác tài khoản. Kiểm tra từng phiên theo cookie hiện hành, dừng giao diện cũ khi nhận ra đổi người. Không tự gửi lại thao tác của người trước. |
| 1.6 | CSRF · mục 3 | Tải dòng cây, gán loại, ghi từ Admin và xuất PDF sau khi đăng nhập và xoay phiên. Mã mới hoạt động. Thiếu mã, mã cũ, sai nguồn hoặc sai phiên đều bị chặn trước khi ghi hoặc dựng PDF. |
| 1.7 | Webhook ngoài phạm vi · mục 3 | Đối chiếu với PR #1 để xác nhận không thêm thay đổi dành riêng cho webhook. Kiểm tra thủ công cấu hình và các tác vụ đang chờ trước khi chuyển. |
| 2.1 | Cấp lại địa chỉ · mục 2 | Email cũ với oid mới chỉ tạo tài khoản chờ mời. Từ chối chuyển cùng oid cho người khác khi đối soát. Lịch sử tác giả và quyền cũ không đổi chủ. |
| 2.2 | Vai trò dự án · mục 2 | Thử đủ chín tổ hợp vai trò khi mời, liệt kê, nhận và thêm trực tiếp. Hạ Member xuống Guest sau khi mời làm Admin dự án thì lời mời không thể cấp quyền. |
| 2.3 | Quyền gán loại · mục 0 | Thử Guest thông thường, Guest là Admin workspace, Admin ngoài dự án và việc bị ẩn. Đối chiếu cả hai chế độ trên cây, PATCH, sub-issues và chuyển bản nháp. |
| 2.4 | Mã lỗi kho phiên · mục 1 | So sánh hết hạn thật với mất Redis và lỗi quyền đọc riêng của OAuth2 Proxy. Không chuyển tiếp khi lỗi. Phân biệt 401 với 503 và không tạo vòng lặp. |
| 2.5 | Quản trị · mục 3 | Thử quản trị viên đã đối soát, người dùng SSO mới, Admin workspace, tài khoản vừa mất InstanceAdmin và cookie bị tráo. Chỉ đúng quản trị viên đã qua bước xác minh riêng được vào. |
