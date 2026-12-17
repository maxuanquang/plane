# Phụ lục · Đối chiếu bản viết mới từ PR #1 với PR #2 và PR #3

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Bảng cuối là danh sách kiểm tra khi tích hợp. Số tệp trong bảng mô tả thay đổi cũ, không phải chỉ tiêu số tệp cần sửa. PR #4 chỉ thay đổi tài liệu.

## Mốc mã nguồn và điều kiện tích hợp

- **Nhánh viết mới** bắt đầu từ commit hợp nhất PR #1 `bc2bcdaea6bed7ce7bc9ef8b9d0c459d438da833`, cây Git `41936d7223cba8025331181d68a6d540d912714d`. Giữ nguyên phần công việc cha con và loại công việc. Không merge hoặc cherry-pick PR #3 vào nhánh này. Ghi nhận riêng mọi đường dẫn sửa so với PR #1, kể cả tệp mới ngoài bảng.
- **Nhánh tích hợp** dùng để gửi PR vào `preview`. Git có thể giữ các thay đổi chỉ có ở nhánh đích nếu merge thẳng nhánh viết mới. Đề xuất tạo nhánh tích hợp từ `preview` mới nhất, đảo riêng phần thay đổi của PR #3 theo diff `bc2bcda..9140d3b` rồi áp dụng phần thay đổi đã duyệt từ PR #1 đến đầu nhánh viết mới. Không đưa bản trung gian thiếu SSO lên môi trường chạy. Giữ lịch sử Git, các tài liệu PR #2, PR #4 và các thay đổi độc lập về sau. Nếu trùng đoạn sửa, phải giải quyết và kiểm tra riêng. Không đặt lại nhánh chung, ghi đè cả cây thư mục hoặc tự merge.
- **Bằng chứng khi review** gồm commit nền, đầu nhánh viết mới, đầu nhánh đích, kết quả tích hợp, diff so với PR #1 và diff so với `preview`. Trong phạm vi không có thay đổi độc lập, nội dung và danh sách tệp của kết quả tích hợp phải trùng nhánh viết mới, kể cả tệp cần xóa. Ngoại lệ ngoài phạm vi này phải có danh sách và lý do theo từng đường dẫn. So sánh cả tệp mới và đoạn sửa, không chỉ đếm tệp. Phải kiểm tra lại nếu nhánh đích thay đổi.

## PR #2 · Năm tài liệu lịch sử

Các tài liệu này chỉ có trên nhánh đích. Giữ liên kết để truy vết quyết định và tình huống kiểm thử. Bộ tài liệu B được duyệt sẽ thay thế hướng dẫn triển khai cũ.

- [2026-12-17-microsoft-sso.md](../plans/2026-12-17-microsoft-sso.md) — Ngừng dùng kế hoạch triển khai Access.
- [2026-12-17-microsoft-sso-design.md](2026-12-17-microsoft-sso-design.md) — Giữ nguyên tắc phải mời và chấp nhận. Dùng luồng CE theo thiết kế B.
- [2026-12-17-microsoft-sso-forks.md](2026-12-17-microsoft-sso-forks.md) — Giữ khảo sát các fork làm tham khảo.
- [2026-12-17-microsoft-sso-lld.md](2026-12-17-microsoft-sso-lld.md) — Chỉ dùng để đối chiếu lịch sử và dữ liệu đã phát hành.
- [2026-12-17-microsoft-sso-review.md](2026-12-17-microsoft-sso-review.md) — Giữ kết quả review lịch sử, kiểm tra lại phần còn áp dụng.

## PR #3 · 180 đường dẫn cần đối chiếu

Theo `git diff --name-status bc2bcda..9140d3b`, PR #3 thêm 65 tệp (A) và sửa 115 tệp (M). Mỗi tệp chỉ thuộc một nhóm. Với tệp A, mặc định tệp cũ phải biến mất khi tích hợp. Với tệp M, mặc định phần sửa của PR #3 phải biến mất. Các ngoại lệ và yêu cầu viết mới được nêu dưới đây.

| Nhóm | Số tệp | Quy tắc |
| --- | ---: | --- |
| Migration đã phát hành | 1 | Sao chép nguyên tệp 0001 từ commit đã ghim. Xác minh SHA-256 trong LLD. Đây là ngoại lệ duy nhất. |
| Loại khỏi bản mới | 15 | Bỏ bộ xác minh Access, kiểm thử JWT cũ, bộ xử lý từng thay đổi Live và 12 tệp liên quan đến hệ thống lời mời, thư và kiểm thử riêng. Kiểm thử quyền nhận lời mời trên API CE. |
| Kiểm chứng phát hành | 2 | Bỏ hướng dẫn và script kiểm chứng dành cho Access khỏi bản phát hành. Viết tài liệu và kiểm tra mới cho gateway, không yêu cầu mở lại cổng Caddy. |
| Kiểm thử mới | 14 | Kiểm thử theo thiết kế B. Các bộ cũ chỉ giúp tìm tình huống hồi quy. |
| Mã mới | 33 | Chỉ xây phần cần thiết trong mô-đun riêng. Không lấy tên tệp cũ làm yêu cầu tạo lại từng tệp. |
| Tạo lại tệp khóa | 2 | Tạo bằng công cụ của dự án từ đầu vào mới, giữ lịch sử migration và chỉ thay phụ thuộc khi có nhu cầu thực tế. |
| Bản dịch | 22 | Bắt đầu từ bản dịch PR #1, thêm khóa phục vụ luồng mới và kiểm tra tính nhất quán giữa các ngôn ngữ. |
| Kiểm soát bắt buộc | 10 | Chứng minh hành vi ở từng điểm dưới đây bằng kiểm thử. Ưu tiên mô-đun riêng, chỉ thay mã CE nếu không có điểm mở rộng phù hợp. |
| Mã gốc PR #1 | 81 | Giữ nội dung tại PR #1 theo mặc định. Chỉ thêm phần cần cho B sau khi xác định điểm nối và kiểm thử. Không chép bản vá PR #3. |

### Các điểm nối cần đối chiếu sau rà soát

Các số trong bảng trỏ đến mục 6 của [đặc tả](2026-12-17-plane-app-gateway-design.md). Đường dẫn API tương đối với `apps/api/plane/`, đường dẫn Live tương đối với `apps/live/src/`.

| Mục | Điểm nối | Ràng buộc khi viết mới |
| --- | --- | --- |
| 1.1 | `app/views/workspace/member.py`, `app/views/project/base.py`, `db/management/commands/reactivate_workspace_member.py` | Chỉ ghi cột tùy chọn sau kiểm tra lại quyền. Chặn kích hoạt theo email trong required. |
| 1.6 | `app/views/page/live.py`, `controllers/pdf-export.controller.ts` | Tách quyền đọc trang khỏi POST kiểm tra CSRF và quyền xuất PDF. |
| 2.2 | `app/views/project/member.py`, `app/views/project/invite.py` | Kiểm tra ma trận vai trò và thành viên workspace đang hoạt động. Không cho lời mời dự án tự cấp lại quyền workspace. |
| Lời mời CE | `app/views/workspace/base.py`, `authentication/utils/workspace_project_join.py` và `app/views/workspace/invite.py` (ngoài 180 tệp) | Chặn nhân viên tạo workspace và tự gia nhập khi đăng nhập. Kiểm tra cả luồng nhận bằng liên kết và nhận theo danh sách. |
| 2.5 | `license/api/views/admin.py` | Kiểm tra mật khẩu riêng, đúng vai trò và đúng liên kết. |

Ngoài 180 đường dẫn cũ, đối chiếu `authentication/session.py`, các lớp HTTP của Web và Admin, `use-tree-source.ts`, `app/permissions/base.py`, `utils/issue_tree.py` và `app/views/issue/tree.py` cho 1.6 và 2.3. Ghi nhận riêng migration 0002 và quy tắc khóa, mở lại Identity đã tồn tại, cấp lại email (1.3, 1.4, 2.1). Kiểm tra lỗi kho phiên (2.4) trong cấu hình Plane của App Gateway. Không mang mã runtime PR #3 sang để đáp ứng các yêu cầu trên.

**1.2 và 1.5 · Thu gọn phạm vi.** Giữ cách gộp và lưu tài liệu trong `hocuspocus.ts`, `extensions/database.ts` và `extensions/title-sync.ts` từ PR #1. Không dựng lại `lib/company-write.ts` của PR #3. Điểm nối Live còn lại phục vụ xác thực kết nối, kiểm tra phiên định kỳ, kiểm tra HTTP theo luồng CE và xuất PDF. Dùng OIDC và cookie sẵn có cho các tab, không thêm lớp điều phối đăng nhập. Khi phát hiện thay đổi danh tính, Web phải bỏ trạng thái cũ và tải lại.

**1.7 · Ngoài phạm vi phát triển.** Giữ `apps/api/plane/bgtasks/webhook_task.py` theo PR #1. Đường dẫn này có trong bảng để đối chiếu lịch sử. Khi tích hợp, không giữ phần sửa riêng cho SSO từ PR #3. Chỉ kiểm tra thủ công cấu hình và tác vụ đang chờ trước khi chuyển.

### Kiểm tra trước khi duyệt mã

- Trong mã chạy của Plane không còn xác minh Cf-Access-Jwt-Assertion, custom.tid, custom.oid, ACCESS_ISSUER, ACCESS_AUD, ACCESS_TID_PATH, ACCESS_OID_PATH hoặc bộ nhớ đệm JWKS của Access. Cho phép nhắc tên khi từ chối cấu hình cũ, kiểm thử phủ định và lưu lịch sử. Bộ xác minh Entra chỉ nằm tại gateway.
- Dùng 14 tình huống cũ để tìm ca kiểm thử còn phù hợp. Khi có khác biệt, áp dụng mục 5 và 6 của thiết kế B, kể cả cách nhận lời mời, Live và nhiều tab. Kiểm tra thêm lệnh quản trị, cache, tệp và giao dịch đồng thời. Bản `off` phải qua kiểm thử CE và PR #1.
- Ghi lại điểm nối nào buộc phải sửa tệp CE và lý do không thể đặt hoàn toàn trong mô-đun riêng. Đối chiếu route, cookie, quyền, hợp đồng Live và migration sau mỗi lần nâng cấp. Không coi việc giảm số tệp là lý do bỏ kiểm soát quyền.

### Danh sách đối chiếu

| Git | Đường dẫn | Nhóm |
| --- | --- | --- |
| M | `apps/admin/app/(all)/(home)/page.tsx` | Mã gốc PR #1 |
| M | `apps/admin/store/instance.store.ts` | Mã gốc PR #1 |
| M | `apps/api/migrations_lockfile.txt` | Tạo lại tệp khóa |
| M | `apps/api/plane/app/serializers/page.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/serializers/user.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/views/asset/base.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/views/asset/v2.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/views/issue/attachment.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/views/page/live.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/app/views/project/base.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/app/views/project/invite.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/app/views/project/member.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/app/views/user/base.py` | Mã gốc PR #1 |
| M | `apps/api/plane/app/views/workspace/base.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/app/views/workspace/member.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/authentication/middleware/session.py` | Mã gốc PR #1 |
| M | `apps/api/plane/authentication/utils/redirection_path.py` | Mã gốc PR #1 |
| M | `apps/api/plane/authentication/utils/workspace_project_join.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/authentication/views/app/signout.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/analytic_plot_export.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/email_notification_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/forgot_password_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/magic_link_code_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/project_add_user_email_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/project_invitation_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/user_activation_email_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/user_deactivation_email_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/user_email_update_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/webhook_task.py` | Mã gốc PR #1 |
| M | `apps/api/plane/bgtasks/workspace_invitation_task.py` | Mã gốc PR #1 |
| A | `apps/api/plane/company_sso/__init__.py` | Mã mới |
| A | `apps/api/plane/company_sso/access.py` | Loại khỏi bản mới |
| A | `apps/api/plane/company_sso/admin.py` | Mã mới |
| A | `apps/api/plane/company_sso/apps.py` | Mã mới |
| A | `apps/api/plane/company_sso/assets.py` | Mã mới |
| A | `apps/api/plane/company_sso/audit.py` | Mã mới |
| A | `apps/api/plane/company_sso/config.py` | Mã mới |
| A | `apps/api/plane/company_sso/errors.py` | Mã mới |
| A | `apps/api/plane/company_sso/guard.py` | Mã mới |
| A | `apps/api/plane/company_sso/identity.py` | Mã mới |
| A | `apps/api/plane/company_sso/invitations.py` | Loại khỏi bản mới |
| A | `apps/api/plane/company_sso/lifecycle.py` | Mã mới |
| A | `apps/api/plane/company_sso/locks.py` | Mã mới |
| A | `apps/api/plane/company_sso/mail.py` | Loại khỏi bản mới |
| A | `apps/api/plane/company_sso/management/__init__.py` | Mã mới |
| A | `apps/api/plane/company_sso/management/commands/__init__.py` | Mã mới |
| A | `apps/api/plane/company_sso/management/commands/sso_close_invitations.py` | Loại khỏi bản mới |
| A | `apps/api/plane/company_sso/management/commands/sso_identity.py` | Mã mới |
| A | `apps/api/plane/company_sso/management/commands/sso_preflight.py` | Mã mới |
| A | `apps/api/plane/company_sso/memberships.py` | Mã mới |
| A | `apps/api/plane/company_sso/migrations/0001_initial.py` | Migration đã phát hành |
| A | `apps/api/plane/company_sso/migrations/__init__.py` | Mã mới |
| A | `apps/api/plane/company_sso/models.py` | Mã mới |
| A | `apps/api/plane/company_sso/revocation.py` | Mã mới |
| A | `apps/api/plane/company_sso/routes.py` | Mã mới |
| A | `apps/api/plane/company_sso/scopes.py` | Mã mới |
| A | `apps/api/plane/company_sso/sessions.py` | Mã mới |
| A | `apps/api/plane/company_sso/state.py` | Mã mới |
| A | `apps/api/plane/company_sso/tasks.py` | Loại khỏi bản mới |
| A | `apps/api/plane/company_sso/urls.py` | Mã mới |
| A | `apps/api/plane/company_sso/views.py` | Mã mới |
| M | `apps/api/plane/db/management/commands/reactivate_workspace_member.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/db/mixins.py` | Mã gốc PR #1 |
| M | `apps/api/plane/license/api/views/admin.py` | Kiểm soát bắt buộc |
| M | `apps/api/plane/license/api/views/instance.py` | Mã gốc PR #1 |
| M | `apps/api/plane/middleware/db_routing.py` | Mã gốc PR #1 |
| M | `apps/api/plane/settings/common.py` | Mã gốc PR #1 |
| M | `apps/api/plane/settings/production.py` | Mã gốc PR #1 |
| A | `apps/api/plane/tests/company_sso/__init__.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/conftest.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_accept.py` | Loại khỏi bản mới |
| A | `apps/api/plane/tests/company_sso/test_access.py` | Loại khỏi bản mới |
| A | `apps/api/plane/tests/company_sso/test_assets.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_audit_logging.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_http.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_identity.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_invitations.py` | Loại khỏi bản mới |
| A | `apps/api/plane/tests/company_sso/test_lifecycle.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_live.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_mail.py` | Loại khỏi bản mới |
| A | `apps/api/plane/tests/company_sso/test_revocation.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_routes.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_schema.py` | Kiểm thử mới |
| A | `apps/api/plane/tests/company_sso/test_upgrade.py` | Kiểm thử mới |
| M | `apps/api/plane/tests/contract/app/test_static_asset_disposition_app.py` | Mã gốc PR #1 |
| M | `apps/api/plane/urls.py` | Mã gốc PR #1 |
| M | `apps/api/plane/utils/cache.py` | Mã gốc PR #1 |
| M | `apps/api/pyproject.toml` | Mã gốc PR #1 |
| M | `apps/api/uv.lock` | Tạo lại tệp khóa |
| M | `apps/live/src/controllers/collaboration.controller.ts` | Mã gốc PR #1 |
| M | `apps/live/src/controllers/pdf-export.controller.ts` | Kiểm soát bắt buộc |
| M | `apps/live/src/env.ts` | Mã gốc PR #1 |
| M | `apps/live/src/extensions/database.ts` | Mã gốc PR #1 |
| M | `apps/live/src/extensions/title-sync.ts` | Mã gốc PR #1 |
| M | `apps/live/src/hocuspocus.ts` | Mã gốc PR #1 |
| M | `apps/live/src/lib/auth-middleware.ts` | Mã gốc PR #1 |
| M | `apps/live/src/lib/auth.ts` | Mã gốc PR #1 |
| A | `apps/live/src/lib/company-sso.ts` | Mã mới |
| A | `apps/live/src/lib/company-write.ts` | Loại khỏi bản mới |
| M | `apps/live/src/server.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/api.service.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/page/core.service.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/page/handler.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/page/project-page.service.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/pdf-export/pdf-export.service.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/pdf-export/types.ts` | Mã gốc PR #1 |
| M | `apps/live/src/services/user.service.ts` | Mã gốc PR #1 |
| M | `apps/live/src/types/index.ts` | Mã gốc PR #1 |
| A | `apps/live/tests/company-sso.test.ts` | Kiểm thử mới |
| M | `apps/live/tests/integration/hocuspocus-v3.test.ts` | Mã gốc PR #1 |
| M | `apps/live/tests/lib/auth.test.ts` | Mã gốc PR #1 |
| M | `apps/proxy/Caddyfile.ce` | Mã gốc PR #1 |
| M | `apps/web/app/(all)/invitations/page.tsx` | Mã gốc PR #1 |
| M | `apps/web/app/(all)/workspace-invitations/page.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/auth-screens/workspace/not-a-member.tsx` | Mã gốc PR #1 |
| A | `apps/web/components/company-sso/invitations.tsx` | Loại khỏi bản mới |
| A | `apps/web/components/company-sso/manage.tsx` | Loại khỏi bản mới |
| M | `apps/web/components/navigation/project-actions-menu.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/pages/editor/editor-body.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/project/member-list.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/project/publish-project/modal.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/project/send-project-invitation-modal.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/settings/profile/content/pages/general/form.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/settings/profile/sidebar/workspace-options.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/views/view-list-item-action.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/workspace/members/invite-modal.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/workspace/settings/members-list.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/workspace/sidebar/projects-list-item.tsx` | Mã gốc PR #1 |
| M | `apps/web/components/workspace/sidebar/workspace-menu-root.tsx` | Mã gốc PR #1 |
| M | `apps/web/layouts/auth-layout/workspace-wrapper.tsx` | Mã gốc PR #1 |
| A | `apps/web/lib/company-sso/adapter.ts` | Mã mới |
| A | `apps/web/lib/company-sso/failure.ts` | Mã mới |
| A | `apps/web/lib/company-sso/invitations.test.ts` | Loại khỏi bản mới |
| A | `apps/web/lib/company-sso/invitations.ts` | Loại khỏi bản mới |
| A | `apps/web/lib/company-sso/profile.ts` | Mã mới |
| A | `apps/web/lib/company-sso/session.test.ts` | Kiểm thử mới |
| A | `apps/web/lib/company-sso/session.ts` | Mã mới |
| M | `apps/web/lib/wrappers/authentication-wrapper.tsx` | Mã gốc PR #1 |
| A | `apps/web/lib/wrappers/company-session.tsx` | Mã mới |
| M | `apps/web/lib/wrappers/instance-wrapper.tsx` | Mã gốc PR #1 |
| M | `apps/web/services/api.service.ts` | Mã gốc PR #1 |
| M | `apps/web/services/auth.service.ts` | Mã gốc PR #1 |
| A | `apps/web/services/company-invitation.service.ts` | Loại khỏi bản mới |
| A | `apps/web/services/company-sso.service.ts` | Mã mới |
| M | `apps/web/services/user.service.ts` | Mã gốc PR #1 |
| M | `apps/web/store/root.store.ts` | Mã gốc PR #1 |
| M | `apps/web/store/user/index.ts` | Mã gốc PR #1 |
| A | `docs/superpowers/verification/microsoft-sso.md` | Kiểm chứng phát hành |
| A | `docs/superpowers/verification/sso-release-check.sh` | Kiểm chứng phát hành |
| M | `packages/editor/src/components/editors/document/collaborative-editor.tsx` | Mã gốc PR #1 |
| M | `packages/editor/src/contexts/collaboration-context.tsx` | Mã gốc PR #1 |
| M | `packages/editor/src/hooks/__tests__/use-yjs-setup.test.ts` | Mã gốc PR #1 |
| A | `packages/editor/src/hooks/company-sso-cache.ts` | Mã mới |
| M | `packages/editor/src/hooks/use-yjs-setup.ts` | Mã gốc PR #1 |
| M | `packages/editor/src/types/editor.ts` | Mã gốc PR #1 |
| M | `packages/i18n/src/locales/bg/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/cs/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/de/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/en/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/es/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/fr/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/id/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/it/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ja/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ka-ge/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ko/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/nl/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/pl/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/pt-BR/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ro/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ru/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/sk/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/tr-TR/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/ua/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/vi-VN/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/zh-CN/auth.json` | Bản dịch |
| M | `packages/i18n/src/locales/zh-TW/auth.json` | Bản dịch |
| M | `packages/services/src/api.service.ts` | Mã gốc PR #1 |
| M | `packages/services/src/index.ts` | Mã gốc PR #1 |
| M | `packages/types/src/instance/base.ts` | Mã gốc PR #1 |
