# Microsoft SSO · Kết quả rà soát và khả năng nâng cấp Plane Community

**17/12/2026 · Bản đề nghị duyệt** · [Đặc tả và kiến trúc](./2026-12-17-microsoft-sso-design.md) · [LLD](./2026-12-17-microsoft-sso-lld.md) · [So sánh hai bản fork](./2026-12-17-microsoft-sso-forks.md)

Ba agent rà soát độc lập theo ba phạm vi gồm kiến trúc và nâng cấp, dữ liệu và giao dịch, luồng người dùng và hợp đồng hệ thống. Đối tượng là [bản tài liệu trước rà soát](https://github.com/maxuanquang/plane/tree/de0ff73258aeb96b364688b171f25b7c64ec9b2f/docs/superpowers/specs) và mã Plane tại `bc2bcda`. Các quyết định bên dưới đã được phản ánh vào **tài liệu**. Chưa triển khai, chạy migration hay thử SSO trên máy chủ.

## Kết luận để duyệt

Giữ phương án Microsoft qua Cloudflare. Tách ứng dụng Django `plane.company_sso` để các lần nâng cấp ít phải sửa mã lõi. Giữ cùng cơ sở dữ liệu để có thể xác nhận lời mời và cấp quyền trong một giao dịch. Ưu tiên bảo toàn quyền cũ và dữ liệu người dùng hơn số lượng tệp sửa.

**Hai điều khác bản trước.** Thứ nhất, lời mời SSO nằm trong bảng riêng và dùng API riêng có phiên bản. Thứ hai, email chỉ đưa người nhận đến danh sách lời mời. Nhân viên vẫn phải đăng nhập đúng tài khoản và bấm xác nhận. Không cần thêm mã bí mật trong email khi danh tính đã được kiểm tra và lời mời đã gắn với một người cụ thể.

## 1. Phát hiện và quyết định

Các mục ưu tiên cao có thể ảnh hưởng đến quyền, dữ liệu hoặc khả năng quay lui. Đây là các trường hợp cần thiết kế và thử nghiệm, chưa phải kết luận về sự cố thực tế.

| Mức | Phát hiện đã đối chiếu                                                                                                                                                                                                                                                                                                                                | Quyết định và tiêu chí nghiệm thu                                                                                                                                                                       |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cao | Bản trước đổi nghĩa trường token và thêm cột vào hai bảng mời gốc. [Serializer workspace](../../../apps/api/plane/app/serializers/workspace.py#L137-L156) dựng link từ token. [Serializer dự án](../../../apps/api/plane/app/serializers/project.py#L228-L234) dùng tất cả trường.                                                                    | Tách hai bảng mới cho danh tính và lời mời, serializer và tác vụ thư riêng. Không ghi song song vào lời mời CE. Thử mã cũ trên schema mới. Nhóm 03, 11, 12.                                             |
| Cao | Tên route không duy nhất. [Đăng nhập và đăng ký quản trị](../../../apps/api/plane/license/urls.py#L48-L56) cùng tên và phương thức. [Thêm và rời dự án](../../../apps/api/plane/app/urls/project.py#L77-L90) cũng vậy.                                                                                                                                | Phân loại bằng mẫu URL, phương thức và view/action đã phân giải. Kiểm tra đường chưa phân loại và quyền từng đối tượng. Nhóm 05, 08, 12.                                                                |
| Cao | [Lưu thiết lập workspace](../../../apps/api/plane/app/views/workspace/member.py#L225-L231) và [thiết lập dự án](../../../apps/api/plane/app/views/project/base.py#L485-L504) có thể ghi lại toàn hàng sau khi quyền thay đổi. [Lệnh kích hoạt lại](../../../apps/api/plane/db/management/commands/reactivate_workspace_member.py#L37-L67) dùng email. | Chỉ cập nhật cột thiết lập khi thành viên còn hoạt động. Khóa đường khôi phục theo email. Kiểm tra cả lúc [gán trưởng dự án](../../../apps/api/plane/app/views/project/base.py#L258-L290). Nhóm 10, 14. |
| Cao | [Luồng cũ](../../../apps/api/plane/authentication/utils/workspace_project_join.py#L54-L86) ghi hai loại thành viên riêng. Có thể gặp quyền dự án còn hiệu lực khi quyền workspace đã mất. [Truy vấn Live](../../../apps/api/plane/app/views/page/live.py#L35-L46) dựa vào thành viên dự án.                                                           | Kiểm kê trước khi mở SSO. Dừng khi có dữ liệu lệch. Không mở lại dự án cũ khi mời trở lại. Kiểm tra cả hai cấp quyền. Nhóm 02, 10, 14.                                                                  |
| Cao | [Web xử lý 401](../../../apps/web/services/api.service.ts#L40-L57) có thể chuyển hướng ngay. [Trình soạn thảo](../../../packages/editor/src/hooks/use-yjs-setup.ts#L221-L300) tự kết nối lại và lưu theo ID tài liệu.                                                                                                                                 | Một nơi điều phối phiên. Phân tách cache theo người dùng, xác minh lại trước khi dùng bản nháp. Thử hai tài khoản, hai tab, một tab mất mạng. Nhóm 05, 07, 13.                                          |
| Cao | [Live](../../../apps/live/src/services/user.service.ts#L24-L66) chưa nhận hạn phiên. [Dịch vụ trang](../../../apps/live/src/services/page/project-page.service.ts#L19-L30) truyền cookie. [Xuất PDF](../../../apps/live/src/services/pdf-export/pdf-export.service.ts#L245-L264) tải ảnh riêng qua URL.                                               | Kiểm tra xuyên suốt từ bắt tay đến lưu, trả thời hạn hữu hiệu và kiểm soát tải ảnh riêng. Thử mở trang chưa cache và lưu rồi tải lại. Nhóm 07, 08, 13.                                                  |
| Cao | [Thư công việc](../../../apps/api/plane/bgtasks/email_notification_task.py#L179-L294) được xử lý sau khi xếp hàng. Quyền hoặc địa chỉ có thể đổi trong thời gian đó.                                                                                                                                                                                  | Kiểm tra lại ngay trước khi giao SMTP. Loại thông báo cũ, không phát lại khi mở khóa. Nhóm 14.                                                                                                          |
| Vừa | [Email người dùng là duy nhất](../../../apps/api/plane/db/models/user.py#L56-L64). Khóa tài khoản chưa giải phóng địa chỉ. [Số lời mời cũ](../../../apps/api/plane/app/serializers/user.py#L112-L114) dựa vào email.                                                                                                                                  | Phân biệt đổi email và chuyển địa chỉ cho người mới. Không chuyển ID hay quyền. Dùng cùng truy vấn để đếm và liệt kê lời mời theo danh tính. Nhóm 01, 04, 05.                                           |

## 2. Cách tổ chức mã nguồn đề xuất

```text
apps/api/plane/company_sso/
  apps.py, urls.py, middleware.py    Đăng ký, phân loại route, kiểm tra phiên
  models.py, migrations/             Danh tính và lời mời riêng
  verification/                      JWT, khóa công khai và ánh xạ trường
  services/                          Mở phiên, mời, thu hồi và kiểm tra quyền
  adapters/                          Mọi truy cập vào model và hàm nội bộ Plane
  views/, serializers.py             API company-sso/v1
  tasks.py, management/commands/      Thư và thao tác quản trị nội bộ
apps/api/plane/tests/                Kiểm thử riêng theo quy ước của Plane
apps/web/lib/company-sso/            Điều phối phiên và client API
apps/web/components/company-sso/     Trạng thái chờ và lời mời
apps/live/src/lib/company-sso/       Truyền ngữ cảnh tới API và giới hạn phiên
```

**Hướng phụ thuộc.** Web và Live gọi API. Logic SSO chỉ biết các thao tác cần từ Plane qua lớp kết nối. Ví dụ, lấy tài khoản theo ID, kiểm tra quyền hiện hành, ghi thành viên và tạo phiên Django. Mã nghiệp vụ SSO không nhập trực tiếp view hoặc serializer CE. Giữ quy tắc phân quyền dự án của Plane ở một nơi. Không thay thế động lớp khi chạy, không sao chép toàn bộ view hoặc tạo bản thứ hai của bảng quyền.

| Điểm phải nối vào Plane  | Giới hạn thay đổi                                                                                                                                                                                                                    | Cách phát hiện lệch khi nâng cấp                                                                                                               |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| API và worker            | Đăng ký app, middleware và URL có tiền tố riêng. [Dockerfile](../../../apps/api/Dockerfile.api#L68-L70) đã chép thư mục plane, [Celery](../../../apps/api/plane/celery.py#L121-L122) tự tìm tác vụ.                                  | Kiểm tra cả image API và worker nhập được module, cùng chế độ và cùng phiên bản schema.                                                        |
| Phiên, quyền, thư và tệp | Chỉ thêm lời gọi kiểm tra ở các điểm bắt buộc, chuyển xử lý chi tiết về module. Ghi rõ các đường ghi quyền ngoài API mời.                                                                                                            | So sánh danh sách route, điểm tạo thành viên, tác vụ gửi thư và tuyến proxy. Thử đăng nhập quản trị riêng, cookie, CSRF, tệp và API trực tiếp. |
| Web                      | Giữ trang `/invitations` làm điểm nối. Dùng [extendedRoutes](../../../apps/web/app/routes/extended.ts) cho URL mới. [Hàm gộp route](../../../apps/web/app/routes/helper.ts#L25-L50) so theo tệp nên tránh khai báo hai tệp cùng URL. | Kiểm tra đường dẫn sâu, hết phiên, trạng thái trống, đăng xuất và chế độ CE khi không dùng SSO.                                                |
| Live và trình soạn thảo  | Truyền ngữ cảnh theo kết nối cho đọc và ghi. Cô lập cache. Không sửa giao thức dữ liệu nội dung.                                                                                                                                     | Hai người cùng sửa trang, một người mất quyền. Xác nhận không dùng danh tính của người còn lại để lưu thay.                                    |

Khi có PR triển khai, hồ sơ thay đổi cần ghi rõ mỗi tệp lõi phải sửa, lý do, kiểm thử bảo vệ và commit Plane đã đối chiếu. Giữ riêng thay đổi tương thích với bản CE mới, thay đổi nghiệp vụ và thay đổi riêng của cây công việc. Không yêu cầu di chuyển phần cây đã phát hành trong phạm vi SSO.

## 3. Nâng cấp và quay lui

**Đối chiếu thực tế.** So sánh theo đường dẫn và mã băm nội dung tệp trong cây Git, không tính thư mục. Bản fork chỉ có lịch sử cục bộ rút gọn. Dùng cây Git đầy đủ trên GitHub để tránh suy diễn từ số commit trong máy.

- Giữa [v1.5.2 và mã gốc của fork](https://github.com/makeplane/plane/compare/15b99aa010c9b4657be8e3472deeb8f40dbc592c...64bcbdff3e02164be9a35b89485cd66eb83614fe), hai cây có 176 đường dẫn tệp khác nhau. Trong đó có middleware phiên, lời mời workspace, Live và phần điều hướng đăng nhập. Năm đường dẫn cũng nằm trong 64 tệp thay đổi của PR cây công việc. Giao nhau theo tên tệp chưa khẳng định gặp xung đột khi hợp nhất.
- Tại lần kiểm tra này, [nhánh preview của Plane so với mã gốc](https://github.com/makeplane/plane/compare/64bcbdff3e02164be9a35b89485cd66eb83614fe...b161884c33864957c5b16f6c2dcf82e976535a3d) đi trước 2 commit, thay đổi 4 tệp. Không tệp nào trùng 64 tệp trên, nhưng có Dockerfile của proxy và web. Vẫn phải kiểm tra image sau khi dựng. Chưa ghép mã hay chạy thử nâng cấp.

**Lịch sử dữ liệu.** [Migration cây công việc](../../../apps/api/plane/db/migrations/0126_work_item_tree.py#L104-L106) đã rẽ nhánh từ `db.0125`. [Lệnh tạo migration](../../../apps/api/plane/db/management/commands/makemigrations.py#L25-L47) theo dõi từng ứng dụng `plane.*`. Để SSO có nhánh migration riêng. Khai báo phụ thuộc cố định tới migration có đủ model đích, tránh phụ thuộc động vào bản mới nhất của `db`. Giữ tệp khóa do lệnh sinh ra.

Nếu upstream cũng thêm migration từ `0125`, đối chiếu tên đầy đủ, các nút cuối và thao tác schema. Không đổi tên hoặc xóa migration đã áp dụng. Chỉ thêm migration hợp nhất khi đã xác minh hai nhánh tương thích. Nếu cùng tên mà nội dung khác, hoặc thay đổi cùng dữ liệu, dừng nâng cấp để thiết kế chuyển đổi riêng. Không đánh dấu giả là đã chạy.

**Một nguồn lời mời trong mỗi chế độ.** Trước khi bật, kiểm kê lời mời CE chưa kết thúc, kể cả đã nhận nhưng chưa ghi thành viên, liên kết cũ và thư đang chờ. Quản trị viên đóng hoặc giải quyết qua luồng đang có, xác minh không còn quyền chờ phát sinh. Không tự chuyển lời mời theo email. Không cho cả hai bộ xử lý cùng chạy. Quay lui cũng phải giới hạn truy cập cho quản trị viên trước, ngừng tác vụ liên quan, đóng lời mời SSO còn chờ và thu hồi phiên. Không xóa bảng SSO. Kiểm tra khả năng ghi bằng mã cũ kể cả khi có khóa ngoại mới. Hoãn xóa cứng bản ghi được tham chiếu nếu mã cũ chưa biết các quan hệ đó.

### Ma trận kiểm tra mỗi lần nâng cấp

| Bối cảnh PostgreSQL cô lập                   | Bằng chứng cần có                                                                                                                                                      |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cài trống với `off` và `required`            | Cùng đồ thị migration. Chế độ tắt dùng luồng CE gốc. Chế độ bắt buộc chặn phương thức cũ.                                                                              |
| Nâng từ bản đã áp dụng `0126_work_item_tree` | So sánh ID người dùng, quyền, cây cha con và loại trước sau. Kiểm tra quyền cũ và dữ liệu bất nhất.                                                                    |
| Thử ghép bản CE ứng viên với bản fork        | Đối chiếu đồ thị, schema thật, route mới hoặc đổi action, cả API web và quản trị. Thử đọc, ghi, Live, PDF và lời mời ở hai chế độ.                                     |
| Chạy lại mã trước cập nhật trên schema mới   | Kiểm tra phiên đã thu hồi, quản trị, tạo và sửa lời mời gốc trên dữ liệu thử, thao tác xóa, hàng đợi và nâng trở lại. Không mở cho nhân viên trong thời gian quay lui. |

[Kiểm tra migration của kho mã](../../../.github/workflows/migration-check.yml#L67-L97) kiểm tra đồ thị và tệp khóa. [Cấu hình pytest](../../../apps/api/pytest.ini#L13-L16) mặc định bỏ qua migration. Cần kiểm thử bổ sung chạy migration thật trên PostgreSQL. Có thể tận dụng [cách duyệt URL hiện có](../../../apps/api/plane/tests/unit/views/test_routed_action_authorization.py#L33-L74) và mở rộng cho mọi loại view liên quan. Kiểm thử phiên qua middleware với cookie và CSRF thực. Không chỉ dùng xác thực giả lập.

**Điều kiện dừng.** Không phát hành khi còn route chưa phân loại, phiên hoặc quyền có thể phục hồi sai, khác biệt migration chưa giải thích, mã cũ không quay lại được an toàn, hoặc chưa chứng minh được danh tính qua Entra và Cloudflare. Đây là tiêu chí nghiệm thu của thiết kế. Chưa có kết quả thử nghiệm vận hành cho các mục này.
