# Kiểm tra nâng cấp Microsoft SSO và diễn tập quay lui

Đây là quy trình và mẫu ghi kết quả. Các ô trống chưa có bằng chứng. Dữ liệu thử đều là giả lập. Không mở lưu lượng nếu thiếu bằng chứng, lệnh kiểm tra lỗi hoặc kết quả khác dự kiến. Duyệt mã, cho phép phát hành vào từng môi trường và mở rộng quyền mạng là các quyết định riêng.

## Chuẩn bị trong mạng cô lập

1. Xác nhận bản phát hành và môi trường đã được duyệt. Kiểm tra khả năng khôi phục từ bản sao lưu, quyền quản trị và phiên SSH dự phòng. Giữ nguyên ứng dụng SSH. Chỉ giới hạn ứng dụng Plane cho quản trị viên. Đóng các đường truy cập trực tiếp đến origin, API, Live, MinIO và kho đối tượng. Kiểm tra cả URL ký sẵn từ mạng người dùng. Kho phải riêng tư, kể cả khi proxy đã chặn đường dẫn bucket.
2. Tạm ngừng ghi, lịch Celery và giao thư ra ngoài. Kiểm kê tác vụ đang chạy, đã giữ chỗ, hẹn giờ, chờ và thử lại trên từng hàng đợi. Kiểm tra cả thư đã chuyển sang dịch vụ ngoài. Cô lập tác vụ cũ theo nguồn. Không phát lại khi mở khóa. Không xóa toàn bộ hàng đợi. Kiểm kê lời mời CE và liên kết cũ, kể cả lời mời đã nhận nhưng chưa ghi thành viên. Xử lý từng trường hợp với chủ hệ thống.
3. Trên PostgreSQL thử riêng, chạy `python manage.py showmigrations --plan`, `python manage.py migrate --plan` và kiểm tra tệp khóa theo workflow migration của kho mã. Đối chiếu tên đầy đủ, nội dung, thao tác và các nút cuối của đồ thị với bản đã cài. Đặc biệt kiểm tra hai nhánh cùng xuất phát từ `db.0125`. Dừng nếu cùng tên khác nội dung hoặc thay đổi dữ liệu xung đột. Chỉ thêm migration hợp nhất sau khi chứng minh hai nhánh tương thích. Không dùng `--fake`. Sau khi đối chiếu mới chạy `python manage.py migrate` trên DB thử.
4. Dựng image CE của API, worker, Live, web, admin và proxy từ cùng bản ứng viên. Ghi mã băm image. Dùng một bản chạy Live cho lần xác minh này. Hàng đợi ghi của Live nằm trong từng tiến trình. Thử tải với nhiều người sửa cùng lúc và nhiều bản chạy trước khi tăng số bản chạy. Giữ toàn bộ dịch vụ sau rào chắn mạng trong khi kiểm tra.

| Bối cảnh thử PostgreSQL                                  | Nội dung đối chiếu                                                                                                                                      |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cài trống lần lượt với `off` và `required`               | Đồ thị như nhau. Đăng nhập CE hoạt động khi tắt. Chế độ bắt buộc chặn đăng nhập CE. Thiếu quản trị viên đã liên kết phải chặn mở thử.                   |
| Nâng từ `db.0126_work_item_tree`                         | Giữ ID người dùng, quyền workspace và dự án, cây cha con, loại công việc. Phát hiện thành viên dự án còn hoạt động nhưng thiếu quyền workspace.         |
| Ghép ứng viên CE với fork trên nhánh thử                 | Kiểm tra schema, toàn bộ route, quản trị, đọc, ghi, Live, PDF, tệp, lời mời và worker ở cả hai chế độ.                                                  |
| Chạy mã trước cập nhật trên schema mới, rồi nâng trở lại | Kiểm tra phiên đã thu hồi, tạo, sửa và xóa lời mời CE, tác vụ cũ, quản trị và các quan hệ khóa ngoại. Hoãn xóa cứng dữ liệu mà bảng mới còn tham chiếu. |

## Cấu hình và bằng chứng của từng tiến trình

CE độc lập mặc định tắt. Với bản công ty, khai báo tường minh `SSO_EXPECTED_MODE` từ quyết định phát hành và `SSO_MODE` của từng dịch vụ trong cấu hình triển khai riêng, kể cả khi giá trị là `off`. Dùng cùng cấu hình Django cho API, migrator, worker và beat-worker. Truyền cả hai biến vào Live và proxy. Compose mặc định không tự chuyển đủ các biến này. Không đưa tệp môi trường thật vào Git.

Ví dụ giả lập cho Django trong mạng thử, ngoài các biến CE sẵn có.

```dotenv
SSO_EXPECTED_MODE=required
SSO_MODE=required
ACCESS_ISSUER=https://team.example
ACCESS_AUD=plane-test
ENTRA_TENANT_ID=a673426d-06c2-4b81-8701-f92491e745e0
COMPANY_EMAIL_DOMAIN=corp.example
ACCESS_TID_PATH=custom.identity.tid
ACCESS_OID_PATH=custom.identity.oid
WEB_URL=https://plane.example
SESSION_COOKIE_NAME=session-id
```

- Live cần `WEB_URL` đúng origin HTTPS, không có dấu gạch chéo cuối, và `SESSION_COOKIE_NAME` trùng API. Tách riêng cookie quản trị `admin-session-id`. Chỉ định `API_BASE_URL` nội bộ cố định. Proxy cần `BUCKET_NAME` đúng tên kho riêng. Kiểm tra slug workspace trùng tên bucket và các đường dành riêng, nhất là `auth` vì proxy chuyển `/auth/*` đến API.
- Khi Live ghi dữ liệu qua API nội bộ, Live gửi `Origin` bằng `WEB_URL` công khai của Plane. Ở chế độ `required`, API tự đặt `CSRF_TRUSTED_ORIGINS` theo `WEB_URL`. Kiểm tra hai dịch vụ dùng cùng giá trị. Nếu giới hạn `ALLOWED_HOSTS` của Django, hãy cho phép cả tên máy chủ nội bộ mà API nhận trong tiêu đề `Host`.
- Trong hộp thư thử, xác nhận `required` chặn thư CE về mời, cấp quyền, xác thực, thông báo công việc, xuất phân tích và cảnh báo webhook. Thư mời SSO kiểm tra lại phiên bản, liên kết và quyền trước khi giao, chỉ dẫn tới `/invitations`. Thử cả tác vụ thiếu phiên bản, phiên bản cũ và SMTP tắt. Với `off`, thử thư CE và xác nhận tác vụ SSO không gửi. Đối chiếu mọi tác vụ mới hoặc đổi mã với danh mục này. Thiếu bằng chứng thì giữ dừng thư và dừng mở truy cập.
- Sau khi kiểm tra hàng đợi và thử thư đạt, người phụ trách đặt `SSO_MAIL_REVIEW` bằng chế độ đã kiểm tra, chỉ trong lần chạy này. Đây là xác nhận thủ công. Lệnh không đọc nội dung hàng đợi. Không lưu biến này trong Compose. Khởi động các tiến trình thử với hàng đợi đã cô lập và chưa nhận lưu lượng nhân viên.

Từ thư mục gốc trên máy quản trị Compose, chọn đúng dự án bằng `COMPOSE_FILE` và `COMPOSE_PROJECT_NAME`. Chạy [lệnh kiểm tra](sso-release-check.sh) bằng Bash 4 trở lên. Đặt `PROXY_PORT` theo cổng HTTP bên trong proxy, mặc định 80. Ví dụ cho cổng 8080 trong mạng thử.

```bash
SSO_MAIL_REVIEW=required PROXY_PORT=8080 bash docs/superpowers/verification/sso-release-check.sh required
```

Lệnh yêu cầu đúng một container cho mỗi dịch vụ `api`, `worker`, `beat-worker`, `live`, `proxy` và kiểm tra dịch vụ không khởi động lại giữa chừng. Lệnh thu thập riêng chế độ từng container, URL và tên cookie Live khi bật, rồi truyền kết quả qua `SSO_API_MODE`, `SSO_WORKER_MODE`, `SSO_LIVE_MODE`, `SSO_PROXY_MODE`, `SSO_LIVE_WEB_URL`, `SSO_LIVE_SESSION_COOKIE_NAME` cho `python manage.py sso_preflight --expected-mode required`. Không tự điền các kết quả này từ giá trị kỳ vọng. Chỉ đọc các trường cần thiết. Không in môi trường hoặc nội dung phản hồi.

Khi bật, yêu cầu trực tiếp trong proxy tới `/spaces`, `/api/public/` và một khóa giả trong bucket phải trả 403 cùng `Cache-Control: private, no-store`. Khi tắt, `/spaces` chuyển hướng 301, đường public phản hồi qua dịch vụ gốc và khóa thiếu trả 403 hoặc 404 từ kho. Kiểm tra thêm bằng trình duyệt để xác nhận tiến trình đang chạy thực sự áp dụng cấu hình. Chỉ tiếp tục nếu mã thoát 0 và có dòng `PASS`. Chạy lại sau mỗi lần thay image, cấu hình hay dữ liệu cần xử lý.

### Xử lý khi bị chặn

- Xem số lượng theo mã lỗi. `unexpired_sessions` đếm hàng phiên có người dùng và chưa hết hạn, có thể bao gồm phiên đã mất hiệu lực. Kiểm tra riêng các phiên phải thu hồi. Thiếu bằng chứng, lệch chế độ, origin hoặc cookie thì sửa cấu hình nguồn và kiểm tra lại toàn bộ.
- Với `routes_changed`, so sánh `route_inventory(get_resolver())` trong module lệnh với bản đã duyệt. Rà tất cả URL theo thứ tự, view hàm và lớp, phương thức kể cả HEAD và OPTIONS, action DRF và quyết định cho phép hoặc từ chối. Kiểm tra cả đường mới mặc định bị từ chối. Chỉ cập nhật `REVIEWED_ROUTES` từ `route_digest()` trong PR có kết quả kiểm thử quyền và giải thích từng thay đổi.
- Nếu có lỗi `missing_admin`, kiểm tra xem hệ thống có ít nhất một quản trị viên cấp instance với vai trò `20`, đã liên kết đúng danh tính, còn đủ điều kiện truy cập và có mật khẩu dùng được hay chưa. Lệnh chỉ kiểm tra định dạng mã băm và trạng thái mật khẩu theo Django. Trước khi mở cho nhóm thử, dùng chính tài khoản này đăng nhập trang quản trị qua Access bằng mật khẩu hiện có và kiểm tra quyền quản trị thực tế. Dừng nếu không đăng nhập được.
- Đối chiếu riêng email trùng sau chuẩn hóa, quản trị viên thiếu liên kết hoặc không đủ điều kiện, thành viên dự án thiếu quyền workspace và slug xung đột. Không tự ghép theo email, UPN hoặc `sub`. Không tự cấp quyền để hết lỗi. Kiểm tra cả hai bảng công bố Spaces, tích hợp, webhook và token. Dừng nếu còn công bố hoặc tích hợp cần đường bị chặn, kể cả hệ thống bên ngoài không có bản ghi trong DB. Chờ chủ hệ thống duyệt phương án rồi xử lý và chạy lại.
- Chỉ thao tác trong phiên SSH được xác thực và phân quyền. `--operator-id` là UUID nội bộ do người vận hành khai báo. Đối chiếu nó cùng UID hiệu lực, thời gian UTC và `request_id` với phiên SSH đã xác thực và nhật ký sudo. UID container có thể dùng chung. Giới hạn quyền đọc nhật ký cho nhóm kiểm toán và quản trị được phân công. Bảo vệ khỏi sửa đổi, áp dụng thời hạn lưu và xóa theo chính sách đã duyệt. Không ghi đối số nhạy cảm, email, JWT, cookie, khóa, mã xác nhận hoặc kết quả xem trước vào nhật ký hay biên bản.

Trong môi trường API hạn chế, dùng biến cục bộ từ kênh quản trị an toàn. Không bật ghi vết shell. Xác minh độc lập hai UUID Entra và ID tài khoản Plane hiện có trước khi liên kết. Dùng `sso_identity link` để giữ nguyên ID và quyền quản trị.

```bash
python manage.py sso_identity link "$user" "$tenant" "$object" --operator-id "$operator"
python manage.py sso_identity disable "$identity" --tenant-id "$tenant" --object-id "$object" --operator-id "$operator"
python manage.py sso_close_invitations --source legacy --operator-id "$operator"
```

Mỗi dòng là một thao tác xem trước độc lập. Kiểm tra tài khoản, phạm vi, trạng thái hoặc số lượng với hồ sơ đã duyệt. Chỉ khi đúng, chạy lại đúng dòng tương ứng, thêm `--apply --request-id "$request" --expected "$expected"` từ lần xem trước đó, cùng người vận hành và UID. Nếu xung đột hoặc không lấy được khóa, kiểm kê lại từ đầu. Lệnh đóng áp dụng **toàn bộ nguồn đã chọn**. Chỉ xác nhận sau khi đã giải quyết các ngoại lệ. `legacy` xóa mềm mọi lời mời CE workspace và dự án chưa xóa, kể cả hàng đã phản hồi. `sso` ghi thu hồi mọi lời mời SSO chưa đóng. Không chuyển đổi giữa hai nguồn. Kiểm tra lại số còn chờ bằng 0 và đối chiếu sự kiện sau commit.

## Xác minh danh tính và mở thử có giới hạn

1. Sau khi được phép thử chính sách thật, xác nhận ứng dụng Plane chỉ dùng Entra của đúng tổ chức. Trong Access, đặt Include cho miền email chính xác và Require cho **cả** nhà cung cấp lẫn nhóm nhân viên. Không dùng OTP, Bypass hoặc cổng mới. Kiểm tra chính sách từ chối khách, tài khoản dịch vụ, người ngoài nhóm, sai miền, sai ứng dụng và OTP. Giữ riêng chính sách SSH.
2. Dùng tài khoản đại diện có UPN khác email. Xác minh tại API rằng JWT ứng dụng đã ký chứa cả UUID tenant và UUID đối tượng trong `custom`, cùng email do tổ chức quản lý. Ghi có hoặc thiếu cho từng trường. Nếu Access lược trường hoặc không chứng minh được nguồn, dừng. Không suy ra danh tính từ email.
3. Chỉ sau khi xác minh chế độ bắt buộc mới xin phép mở cho nhóm thử. Dùng hai trình duyệt, hai danh tính thử và nhiều tab qua proxy. Thử quản trị viên cũ và nhân viên mới theo bảng dưới đây. Khi nhân viên nghỉ việc, khóa liên kết tại Plane, thu hồi phiên Access và quyền Microsoft. Nếu chỉ khóa Microsoft, phiên đã cấp có thể vẫn còn hiệu lực. Không thể thu hồi dữ liệu đã tải xuống hoặc thư đã giao ra ngoài.

### Mẫu biên bản cho từng lần chạy

Ghi giờ UTC bắt đầu và kết thúc, mã commit, phiên bản CE và image, loại môi trường, chế độ, bối cảnh PostgreSQL, dữ liệu giả lập A/B và loại bằng chứng (tự động, trình duyệt hoặc Entra thật). Điền kết quả thực tế, thời gian đo và trạng thái đạt, lỗi hoặc chưa chạy cho từng dòng. Không đính kèm ảnh nội bộ, HAR thô hoặc thông tin định danh. Dùng mã yêu cầu để đối chiếu trong kho nhật ký hạn chế.

| ID  | Thao tác và kết quả cần thấy                                                                                                                                           | Thực tế, thời gian và trạng thái |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| 01  | Mở hai tab cùng danh tính có UPN khác email. Chỉ có một User, Profile và liên kết.                                                                                     |                                  |
| 02  | Trước khi mời, tài khoản mới không có workspace. Không thể tạo workspace hoặc xem dự án Public bằng URL trực tiếp.                                                     |                                  |
| 03  | Mời vào hai workspace, thử SMTP bật và tắt. Chỉ lời mời tự chọn được chấp nhận, đúng vai trò.                                                                          |                                  |
| 04  | Thử sai người, sai quyền, hết hạn, thay revision, hai tab nhận đồng thời và lô trùng email khác vai trò. Không cấp thừa quyền.                                         |                                  |
| 05  | Quản trị viên giữ nguyên ID. Tách cookie quản trị với web. Thử trùng tên đường quản trị, slug chứa `instances` và cấp lại địa chỉ email cho người khác.                |                                  |
| 06  | Kiểm tra JWT tổng hợp, đổi khóa, mất kết nối máy chủ khóa, thiếu trường và sai audience. Ghi riêng phép thử Entra thật ở trên.                                         |                                  |
| 07  | Đăng xuất, khóa liên kết, đình chỉ một workspace. Xác minh phạm vi ảnh hưởng và đo thời gian đóng Live khi đang sửa và khi rảnh.                                       |                                  |
| 08  | Gọi trực tiếp đường cho phép và đường cấm qua proxy, gồm API quản trị, API v1 và đường đăng nhập cũ. Thử Origin và CSRF sai.                                           |                                  |
| 09  | Thử Spaces, công bố, API public, tệp riêng và URL ký còn hạn sau thu hồi. Không đọc được dữ liệu đã mất quyền.                                                         |                                  |
| 10  | Rời workspace rồi được mời lại. Quyền dự án cũ không tự phục hồi.                                                                                                      |                                  |
| 11  | Sau quay lui, kiểm tra phiên, hàng đợi, SSH, quản trị, ID, quyền, cây và loại công việc.                                                                               |                                  |
| 12  | Kiểm tra đồ thị migration và phân loại route trên từng bản CE trong ma trận.                                                                                           |                                  |
| 13  | Tab A ngoại tuyến khi B đăng nhập. Khi có mạng, không hiển thị dữ liệu hoặc bản nháp của A cho B, không phát lại lệnh ghi. Thử PDF có ảnh riêng theo quyền từng người. |                                  |
| 14  | Hạ quyền khi đang ghi, cấp quyền, gửi thư hoặc sửa chung trang. Không lưu thay người mất quyền. Cấp lại quyền cho người mời không làm sống lại lời mời cũ.             |                                  |

Trong cửa sổ đo, đếm số lần mở phiên thành công qua phản hồi mở phiên, số lần từ chối theo mã lỗi, số lần tải khóa thất bại từ phép thử lỗi có kiểm soát và số xung đột liên kết từ kết quả đối chiếu. Tách số phiên mở mới khỏi số hàng phiên chưa hết hạn. Với Live, ghi chênh lệch mili giây từ lúc xác nhận giao dịch thu hồi tới sự kiện đóng socket trên cùng đồng hồ đo. Ghi số lần thử, giá trị lớn nhất và mọi lần quá 60 giây hoặc vượt hạn phiên sớm hơn. Dừng nếu quá hạn hoặc lưu được thay đổi sau khi mất quyền. Không dùng email hoặc ID cá nhân làm nhãn thống kê.

## Quay lui khi vẫn giới hạn quyền

1. Giới hạn **riêng Plane** cho quản trị viên trước. Xác nhận nhân viên đã bị chặn. Giữ SSH và đường khôi phục hoạt động. Dừng tác vụ liên quan và chặn giao thư. Kiểm kê lại hàng đợi.
2. Thu hồi phiên Access và Plane bị ảnh hưởng. Với liên kết cần khóa, dùng quy trình `sso_identity disable` trên từng tài khoản đã đối chiếu. Đóng Live và xác nhận socket đã ngắt. Đóng lời mời SSO còn chờ bằng quy trình xem trước ở trên với `--source sso`. Kiểm tra cả phiên CE cũ, đường trực tiếp và tác vụ đang chạy. Xác nhận nhân viên không còn truy cập.
3. Chỉ sau đó, trong phạm vi quay lui đã duyệt, đổi đồng bộ sang `off` trên bản có lệnh kiểm tra. Thử thư CE trong hàng đợi cô lập rồi chạy `SSO_MAIL_REVIEW=off bash docs/superpowers/verification/sso-release-check.sh off` với đúng cổng nội bộ. Nếu phải quay về mã cũ, hoàn tất kiểm tra trước khi thay mã và xác minh lại từng dịch vụ sau khi thay. Giữ hai bảng SSO và lịch sử migration. Không tự khôi phục toàn bộ DB.
4. Kiểm tra lại SSH, quản trị, dữ liệu và thao tác CE theo ma trận. Giữ phạm vi quản trị viên trong suốt thời gian quay lui. Chỉ đề nghị mở rộng cho nhân viên khi đủ bằng chứng, đã diễn tập quay lui và đã xác minh lại chế độ bắt buộc. Chờ duyệt riêng trước khi đổi quyền mạng.

## Phạm vi bằng chứng trên ứng viên thử

Đã thử trong Docker cô lập với danh tính giả lập. Kiểm tra PostgreSQL gồm cài trống ở hai chế độ, nâng từ bản có cây công việc, chạy lại mã cũ trên schema mới và nâng trở lại. Bản ghép thử lấy bốn thay đổi từ CE `b161884`. Đã thử kiểm tra kiểu và dựng web, tách phiên trên máy dùng chung, trình soạn thảo, xuất PDF theo quyền và thu hồi trên trình duyệt. Lần kiểm tra Compose `required` dùng Live biên dịch chạy trong Node và cấu hình Caddy gắn vào container. Kết quả đó chỉ áp dụng cho tổ hợp đã thử. Cần đối chiếu lại image phát hành thực tế, chính sách Entra, SSH phục hồi, thời gian đóng Live và tải đồng thời trong môi trường được duyệt. Chưa có quyết định mở lưu lượng.
