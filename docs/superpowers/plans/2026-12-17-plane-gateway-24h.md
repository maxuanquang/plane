# Kế hoạch triển khai Plane qua App Gateway

> **For agentic workers** — Use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox syntax.

**Goal** — Đăng nhập Microsoft vào Plane với phiên gateway tối đa 24 giờ. Người mới phải được mời vào workspace.

**Architecture** — Nginx → OAuth2 Proxy → Redis cho riêng Plane. API tin danh tính từ mạng riêng, đối chiếu phiên Django. Web dùng màn hình mời CE. Giữ Live, PDF và vai trò CE.

**Tech Stack** — OAuth2 Proxy v7.15.6, Nginx, Django, PostgreSQL, React, Docker Compose.

**Spec** — [Thiết kế](../specs/2026-12-17-plane-app-gateway-design.md) và [LLD](../specs/2026-12-17-plane-app-gateway-lld.md).

## Global Constraints

Dùng hai worktree mới từ Plane `bc2bcda` và App Gateway `127e3e3`. Chỉ giữ 0001 của PR #3. Không chép cấu hình thật vào Git. Chỉ chạy Docker trên Ubuntu, dùng project, mạng, cổng và dữ liệu thử riêng. Không thay đổi phiên Excel, SSH hoặc webhook.

## Review Focus

- Vé cũ sau 24 giờ hoặc sau khi khóa phải bị từ chối tại lớp tương ứng.
- Cookie của A và danh tính B không được đọc dữ liệu A.
- Tài khoản mới không thể tự gia nhập bằng API lời mời dự án, email hoặc tạo workspace.
- Link mời chưa đăng nhập không để lộ token qua chuyển hướng.
- Nâng cấp và quay lui phải giữ nguyên ID, quyền và dữ liệu.

### 1. Cấu hình App Gateway

**Files** — `config/nginx/plane/`, `config/oauth2-proxy/`, `deploy/ubuntu/plane.compose.yaml`, `tests/` trong kho App Gateway.

**Interfaces** — Chuyển bảy header theo LLD mục 1 tới `proxy:80` trên mạng riêng. Không chuyển cookie gateway. Chỉ lắng nghe 127.0.0.1.

- [ ] Viết thử nghiệm role, header giả, cookie, phiên 24 giờ, TTL, chuyển hướng và Upgrade. Chạy kiểm tra cấu hình trước khi thêm tuyến và xác nhận thiếu cấu hình.
- [ ] Thêm cấu hình Plane riêng. Chạy thử với OIDC giả và kiểm tra cấu hình, giữ nguyên bộ thử Excel. Xác nhận kết quả và commit riêng.

### 2. Tài khoản, dữ liệu và API

**Files** — `apps/api/plane/company_sso/`, `apps/api/plane/{settings/common.py,urls.py,authentication/middleware/session.py,license/api/views/admin.py}`, điểm nối lời mời tại LLD mục 2, `apps/api/plane/tests/company_sso/` và `apps/api/migrations_lockfile.txt`.

**Interfaces** — `GET|POST /api/company-sso/v1/session/`, 404 khi off, 401 khi chưa có phiên, 200 với `{status: "waiting" | "active"}` khi thành công. Đăng xuất qua `POST /auth/sign-out/` rồi `/oauth2/sign_out`. Giữ CSRF của Django.

- [ ] Thêm ca tạo tài khoản đúng một lần, tráo danh tính, khóa, sai miền, nhận lời mời qua CE, từ chối tự gia nhập và kiểm tra quản trị. Xác minh chưa chạy được trên PR #1.
- [ ] Tạo mô-đun và điểm nối tối thiểu. Chạy makemigrations tạo 0002 xóa Invitation, kiểm tra lockfile, trigger và bảo toàn Identity.
- [ ] Chạy `pytest plane/tests/company_sso` và thử hồi quy cây, loại công việc, quyền CE, kiểm tra `manage.py makemigrations --check` trong môi trường thử Ubuntu. Commit phần API.

### 3. Web và Admin

**Files** — `apps/web/lib/wrappers/authentication-wrapper.tsx`, `apps/web/services/api.service.ts`, trang mời, điểm đăng xuất, bản dịch và kiểm thử Web. Giữ giao diện Admin của CE khi dùng được.

**Interfaces** — Dùng API mục 2 và `GET /auth/get-csrf-token/`. Không suy ra quyền dựa trên địa chỉ.

- [ ] Viết kiểm thử chuyển hướng khi chờ, nhận hoặc từ chối, URL có token, 401 và 404. Xác nhận thất bại trước khi sửa.
- [ ] Mở phiên trước khi onboarding, bỏ trạng thái khi đổi người, hỗ trợ đăng xuất hai lớp, giữ luồng off. Chạy kiểm thử và build Web. Commit phần giao diện.

### 4. Tích hợp và phát hành

**Files** — Cấu hình Compose và hướng dẫn vận hành riêng của Plane. Thông số thật chỉ lưu trên máy vận hành.

- [ ] Dựng nhánh tích hợp từ preview cập nhật. Áp dụng đúng chênh lệch với PR #1 theo phụ lục, đối chiếu 180 đường dẫn. Kiểm tra `git diff --check` và duyệt diff cả hai kho.
- [ ] Dùng DB thử độc lập. Thử 0001 → 0002 → 0001, phục hồi bản sao, đối chiếu và nâng lại. Kiểm tra cổng, web, quản trị, trạng thái waiting, thành viên cũ, lỗi xác thực, hồi quy Excel và dịch vụ chung. Xác minh cấu hình 24 giờ bằng TTL và thử biên rút ngắn biệt lập.
- [ ] Tạo PR, rà soát kết quả kiểm thử, xử lý phát hiện và merge theo Mục tiêu đã duyệt. Giữ nguyên dịch vụ đang chạy nếu kiểm tra chưa đạt.
- [ ] Đối soát ứng dụng Entra, callback và danh sách nhân viên đủ điều kiện. Sao lưu, thử khôi phục, chuyển riêng host Plane, xác minh bằng tài khoản thật trước khi mở rộng. Nếu không bảo đảm đăng nhập, giữ hoặc khôi phục đường cũ theo LLD mục 2. Báo rõ mức truy cập và việc còn lại.
