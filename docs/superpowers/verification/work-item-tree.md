# Kiểm chứng cây công việc và danh mục loại

Bản ứng dụng `3ffcacc` từ nhánh `feat/work-item-tree-types`, dựa trên `preview` tại `64bcbdf`. [Đặc tả](../specs/2026-12-16-work-item-tree-and-types-design.md) · [Kế hoạch](../plans/2026-12-16-work-item-tree-and-types.md)

## Kết quả trước phát hành

| Kiểm tra                  | Kết quả                                                                                                                                                                                                                            |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| API Django với PostgreSQL | 90/90 ca chọn lọc đạt, gồm 20 ca về cây, loại và quyền cùng 70 ca hồi quy.                                                                                                                                                         |
| Toàn bộ API               | 2.134/2.140 đạt. Chạy năm nhóm tệp riêng với cơ sở dữ liệu và Redis tách biệt. Bản gốc cũng lỗi đúng sáu ca đó khi chạy lại 142 ca trong các tệp liên quan.                                                                        |
| Giao diện                 | 4/4 ca Node đạt, gồm chuỗi 5.000 cấp. TypeScript, bản dựng web và kiểm tra đồng bộ 22 ngôn ngữ đạt.                                                                                                                                |
| Kiểm tra mã               | Ruff, oxlint, kiểm tra định dạng các tệp thay đổi, Django check và đối chiếu migration.                                                                                                                                            |
| Ubuntu dùng thử           | PostgreSQL 15.7. Bản cũ thiếu cả hai đường dẫn. Khôi phục bản sao từ pg_dump, so khớp ID, liên kết, loại, số dòng lịch sử và thành viên. Chạy 0126 trên bản sao, kiểm tra ba loại, một mặc định mỗi workspace và nhánh mẫu ba con. |

Sáu lỗi trùng với bản gốc nằm trong `test_generic_asset_patch_scope` (2), `test_static_asset_disposition_app` (2), `test_module_reorder` (1) và `test_undecorated_action_authz_app` (1). Trường hợp cuối nhận 404 khi mong đợi 403. Người ngoài dự án vẫn bị từ chối. Không đổi kết quả kỳ vọng của các ca cũ.

## Kiểm thử qua trình duyệt

- Bảng phẳng ẩn con vẫn cho bật cây. Với chín việc, số dòng khi tăng cấp là 2, 3, 6, 8, 9. Hạ một cấp còn 8. Đóng một nhánh sau khi chọn cả cha và con rồi đổi loại chỉ gửi ID còn hiện. Nút mở nhánh, nút đổi loại và tên có hành vi riêng.
- Chế độ xem lưu chỉ khớp một con cho đúng một gốc tạm. Trở lại bảng phẳng giữ chế độ ẩn con. Giữ phản hồi lô đầu, chuyển sang phẳng rồi quay về cây và thu nhánh, sau đó thả phản hồi cũ. Số dòng không thay đổi.
- Thử tên trùng, tạo loại và đặt mặc định. Biểu mẫu hiện mặc định mới. Lựa chọn tường minh được lưu khi tạo. Hai tab cùng mở một việc, tab thứ hai đổi loại rồi tab đầu chỉ sửa tên. PATCH bỏ trường loại và giữ thay đổi từ tab thứ hai. Khi giả lập từ chối quyền ở máy chủ, cây xóa các dòng sau khi xác minh lại.
- Thử giao diện tiếng Việt, tiếng Anh, sáng, tối, 1.280 × 800 và 390 × 740. Người dùng có thể cuộn ngang ở nhánh sâu. Trong môi trường cục bộ, Chrome ghi cảnh báo React 418 lúc khởi động và dự án thử không có trạng thái Intake trả 404. Các thao tác trên vẫn hoàn tất.

## Đo hiệu năng

Máy Apple M1 Pro, RAM 16 GB, Chrome 159.0.8154.107 chạy không cửa sổ, bản web production, API cục bộ qua loopback. Dữ liệu tổng hợp có 5.000 việc, chuỗi 100 cấp, một nhóm con rộng và nhiều gốc. Đo từ khi bấm đến khung hình kế tiếp sau khi có dòng thật hoặc trạng thái nhánh đã thay đổi. Bỏ lượt làm nóng. Không suy diễn độ trễ mạng qua Cloudflare từ các số này.

| Thao tác            | Số mẫu | Phân vị 95 | Lớn nhất |
| ------------------- | -----: | ---------: | -------: |
| Mở cây đến dòng đầu |     30 |     276 ms |   277 ms |
| Thu nhánh đã tải    |     30 |      96 ms |    97 ms |
| Mở lại nhánh        |     30 |      91 ms |    93 ms |

Máy chủ dùng 5 truy vấn cho sơ đồ, 6 cho một lô dòng trong mẫu đo. 31 sơ đồ và 33 lô đến hết phần đo, gồm làm nóng. Bộ nhớ JavaScript mà Chrome báo tăng từ 65 lên 162 MiB trong cả phiên, chưa ép thu gom bộ nhớ. Chưa kiểm tra độ ổn định trong phiên nhiều giờ.

Để chạy lại [bài đo](./tree-browser.mjs), dùng một trang Playwright đã đăng nhập trên localhost, giao diện tiếng Việt, bảng phẳng, ẩn việc con và sắp theo số thứ tự tăng dần. Dùng mã dự án QA, tên QA row 1 đến QA row 5000. Các dòng 2–100 có cha là dòng liền trước, 101–200 có cha là dòng 1, số còn lại là gốc. Gọi `measureTree(page, url)`. Bài đo còn kiểm tra cuộn tới dòng 5.000, chuyển từ 100 sang 101 bằng bàn phím và chọn cả 5.000 việc. Không gửi lệnh sửa hàng loạt trên tập này.

## Vận hành

Bản chạy thử dùng tài nguyên tĩnh đã dựng và ảnh API cục bộ dựa trên môi trường v1.5.2. Giữ quy ước đổi tên tệp tài nguyên theo cấu hình trình duyệt đã có. Không thay đổi tunnel, chính sách truy cập hay ứng dụng khác. Chỉ áp dụng migration sau khi so khớp bản sao. Không tự phân loại công việc cũ.

Khi cần quay lại, ngừng ghi, sao lưu phần phát sinh, khôi phục cấu hình Compose cũ và chạy lại các dịch vụ Plane chịu ảnh hưởng. Bản cũ đã có cột loại và cha. Có thể giữ dữ liệu mới khi quay lại mã cũ. Chỉ khôi phục toàn bộ cơ sở dữ liệu từ bản sao trước cập nhật sau khi đã bảo toàn và đối chiếu các thay đổi phát sinh. Không tự động ghi đè dữ liệu.

## Sau phát hành

Ngày 16/12/2026, bản dùng thử Ubuntu đã chuyển sang mã ứng dụng `3ffcacc`. Tệp tĩnh được gắn vào máy chủ web hiện có. API, worker và beat-worker dùng cùng bản mã. Trong khi Gunicorn khởi động lại, điểm kiểm tra API tạm trả 502, sau đó trả 200. Cả 12 dịch vụ đều chạy. Hai địa chỉ giao diện và tệp manifest khớp với bản dựng qua proxy nội bộ. Hai địa chỉ bên ngoài trả 302 đến Cloudflare Access khi chưa đăng nhập.

Kiểm tra bằng APIClient trong container ở chế độ đọc xác nhận danh mục, sơ đồ và các dòng mẫu. Mã kiểm tra của tập ID, liên kết cha và loại cũ khớp trước và sau. Số bản ghi lịch sử và thành viên giữ nguyên. Đã xóa cơ sở dữ liệu kiểm thử tạm trên máy chủ, giữ bản sao lưu và cấu hình cũ. Chưa đăng nhập qua Cloudflare bằng tài khoản người dùng trong lần kiểm chứng này.
