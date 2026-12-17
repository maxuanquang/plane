# Phụ lục · Phạm vi giữ, thay và bỏ mã cũ

Thuộc [đặc tả B](2026-12-17-plane-app-gateway-design.md). Đây là quyết định theo trách nhiệm của từng tệp tại hai mốc Git. Khi triển khai phải đối chiếu lại các đoạn thay đổi trên phiên bản đích. PR tài liệu này chưa xóa mã hay sửa lịch sử.

## PR #2 · Năm tài liệu

Giữ dấu vết lựa chọn cũ. Khi B được duyệt, đặt liên kết đến bộ mới ở đầu tài liệu cũ, đánh dấu rõ nội dung nào hết hiệu lực. Không dùng song song hai đặc tả hoặc chạy lại kế hoạch cũ.

- [2026-12-17-microsoft-sso.md](../plans/2026-12-17-microsoft-sso.md) — Ngừng dùng kế hoạch triển khai Access.
- [2026-12-17-microsoft-sso-design.md](2026-12-17-microsoft-sso-design.md) — Thay phần xác thực, cấp quyền và phiên. Giữ các bất biến về dữ liệu và lời mời.
- [2026-12-17-microsoft-sso-forks.md](2026-12-17-microsoft-sso-forks.md) — Giữ khảo sát các fork làm tham khảo.
- [2026-12-17-microsoft-sso-lld.md](2026-12-17-microsoft-sso-lld.md) — Thay giao thức Access, giữ đặc tả nghiệp vụ không thay đổi.
- [2026-12-17-microsoft-sso-review.md](2026-12-17-microsoft-sso-review.md) — Giữ kết quả review lịch sử, kiểm tra lại phần còn áp dụng.

## PR #3 · 180 tệp

Đối chiếu `git diff --name-status bc2bcda..9140d3b`, gồm 65 tệp thêm (A) và 115 tệp sửa (M). Mỗi tệp nằm ở một nhóm theo thay đổi chính.

| Nhóm | Số tệp | Cách xử lý trong bản triển khai |
| --- | ---: | --- |
| Bỏ | 2 | Bỏ bộ xác minh JWT Cloudflare, tải khóa và cache của Access trong Plane. Chuyển kiểu principal dùng chung sang principal.py trước khi bỏ file. Thay test JWT bằng test giao thức gateway và kiểm tra từ chối header cũ. |
| Thay | 5 | Thay các biến ACCESS_*, phần đọc assertion và fixture tương ứng bằng giao thức mới. Giữ kiểm tra mode, Origin, CSRF, cookie, quyền trang và deadline. |
| Phiên | 10 | Sửa binding phiên, logout, kiểm tra hạn, mã lỗi, kiểm chứng SID khi đổi tab. Giữ đăng nhập quản trị tách biệt, khóa giao dịch và quy tắc cấp quyền. |
| Nối | 6 | Chuyển import principal, cấu hình hoặc điểm nối theo LLD. Giữ logic định danh, vòng đời, thu hồi và quyền CE. Không đưa OIDC vào các tệp này. |
| Biên | 1 | Giới hạn đường vào, trusted proxies, header và cookie theo tuyến, giữ chặn Spaces, bucket và public khi required. |
| Xác nhận | 3 | Thay bằng chứng Access bằng kiểm tra cấu hình mới, tuyến riêng, mode, thử từ bên ngoài và chống đi vòng. Không yêu cầu mở lại cổng proxy cũ để chạy kiểm tra. |
| Phụ thuộc | 2 | httpx còn cần cho mTLS. Rà từng thư viện dùng riêng cho Access và chỉ bỏ khi không còn tham chiếu trực tiếp khác. Tạo lại lock bằng công cụ của kho khi thực sự thay phụ thuộc. |
| Dữ liệu | 4 | Giữ lịch sử, trigger, ràng buộc và khóa định danh. Thêm reauth_after vào Identity qua migration 0002 mới và cập nhật tệp khóa. Không sửa migration đã phát hành. |
| Kiểm thử | 19 | Giữ tình huống và assertion nghiệp vụ. Đổi fixture phụ thuộc Access, deadline và phiên thành hợp đồng mới. Bổ sung kiểm tra tương thích CE, fail closed và hai tài khoản. |
| Ngôn ngữ | 22 | Giữ thông báo nghiệp vụ. Đồng bộ khóa lỗi phiên và thông báo hết hạn ở các locale, chỉ xóa khóa cũ sau khi quét nơi sử dụng. |
| Mô-đun | 27 | Giữ nghiệp vụ nội bộ của fork. Loại nhánh hoặc chuỗi Access thừa nếu còn, cập nhật lỗi dùng chung khi cần. Đối chiếu danh sách route thủ công. |
| Hook CE | 79 | Giữ chốt kiểm soát hiện tại ở điểm nối CE. Ưu tiên thu gọn từng đoạn về lời gọi mô-đun riêng nếu cùng hiệu quả. Chỉ hoàn nguyên đoạn sửa khi thử đối chứng chứng minh vẫn chặn truy cập trái phép và giữ hành vi off. |

### Điều kiện loại mã thừa và giảm xung đột khi nâng cấp

- Trong mã chạy của Plane không còn xác minh Cf-Access-Jwt-Assertion, custom.tid, custom.oid, ACCESS_ISSUER, ACCESS_AUD, ACCESS_TID_PATH, ACCESS_OID_PATH, bộ nhớ đệm JWKS của Access, lỗi và mock chỉ phục vụ Access. Cho phép nhắc tên trong kiểm tra từ chối, hướng dẫn chuyển đổi và lịch sử. Bộ xác minh Entra nằm riêng tại gateway.
- Tách kiểm tra gateway khỏi logic cấp quyền. API chỉ nối qua SessionGuard, principal, session, lifecycle và các dịch vụ chính sách. Giữ kiểm soát ở tác vụ nền, lệnh quản trị, tệp, giao dịch thành viên và cache vì middleware HTTP không bao phủ các đường đó.
- Live chỉ dựng context tại một điểm. Các service nhận context đã định kiểu. Web và editor dùng trạng thái phiên chung, không tự phân tích header. Không bỏ chốt chặn ghi muộn, khôi phục quyền qua tác vụ hoặc chia sẻ dữ liệu cũ qua IndexedDB.
- Mỗi lần nhập upstream phải xem lại diff với bản CE tương ứng, phân loại điểm nối mới, thử đối chứng hai mode và rà luồng gián tiếp. Dùng `sso_preflight` và test_upgrade để phát hiện thay đổi. Nếu upstream đã có điểm mở rộng tương đương, chuyển logic tùy chỉnh vào đó và bỏ đoạn chỉnh CE trùng ngay trong PR nâng cấp.

### Danh sách đối chiếu

| Git | Đường dẫn | Nhóm |
| --- | --- | --- |
| M | `apps/admin/app/(all)/(home)/page.tsx` | Hook CE |
| M | `apps/admin/store/instance.store.ts` | Hook CE |
| M | `apps/api/migrations_lockfile.txt` | Dữ liệu |
| M | `apps/api/plane/app/serializers/page.py` | Hook CE |
| M | `apps/api/plane/app/serializers/user.py` | Hook CE |
| M | `apps/api/plane/app/views/asset/base.py` | Hook CE |
| M | `apps/api/plane/app/views/asset/v2.py` | Hook CE |
| M | `apps/api/plane/app/views/issue/attachment.py` | Hook CE |
| M | `apps/api/plane/app/views/page/live.py` | Hook CE |
| M | `apps/api/plane/app/views/project/base.py` | Hook CE |
| M | `apps/api/plane/app/views/project/invite.py` | Hook CE |
| M | `apps/api/plane/app/views/project/member.py` | Hook CE |
| M | `apps/api/plane/app/views/user/base.py` | Hook CE |
| M | `apps/api/plane/app/views/workspace/base.py` | Hook CE |
| M | `apps/api/plane/app/views/workspace/member.py` | Hook CE |
| M | `apps/api/plane/authentication/middleware/session.py` | Hook CE |
| M | `apps/api/plane/authentication/utils/redirection_path.py` | Hook CE |
| M | `apps/api/plane/authentication/utils/workspace_project_join.py` | Hook CE |
| M | `apps/api/plane/authentication/views/app/signout.py` | Phiên |
| M | `apps/api/plane/bgtasks/analytic_plot_export.py` | Hook CE |
| M | `apps/api/plane/bgtasks/email_notification_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/forgot_password_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/magic_link_code_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/project_add_user_email_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/project_invitation_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/user_activation_email_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/user_deactivation_email_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/user_email_update_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/webhook_task.py` | Hook CE |
| M | `apps/api/plane/bgtasks/workspace_invitation_task.py` | Hook CE |
| A | `apps/api/plane/company_sso/__init__.py` | Mô-đun |
| A | `apps/api/plane/company_sso/access.py` | Bỏ |
| A | `apps/api/plane/company_sso/admin.py` | Phiên |
| A | `apps/api/plane/company_sso/apps.py` | Mô-đun |
| A | `apps/api/plane/company_sso/assets.py` | Mô-đun |
| A | `apps/api/plane/company_sso/audit.py` | Mô-đun |
| A | `apps/api/plane/company_sso/config.py` | Thay |
| A | `apps/api/plane/company_sso/errors.py` | Mô-đun |
| A | `apps/api/plane/company_sso/guard.py` | Thay |
| A | `apps/api/plane/company_sso/identity.py` | Nối |
| A | `apps/api/plane/company_sso/invitations.py` | Mô-đun |
| A | `apps/api/plane/company_sso/lifecycle.py` | Mô-đun |
| A | `apps/api/plane/company_sso/locks.py` | Mô-đun |
| A | `apps/api/plane/company_sso/mail.py` | Mô-đun |
| A | `apps/api/plane/company_sso/management/__init__.py` | Mô-đun |
| A | `apps/api/plane/company_sso/management/commands/__init__.py` | Mô-đun |
| A | `apps/api/plane/company_sso/management/commands/sso_close_invitations.py` | Mô-đun |
| A | `apps/api/plane/company_sso/management/commands/sso_identity.py` | Mô-đun |
| A | `apps/api/plane/company_sso/management/commands/sso_preflight.py` | Xác nhận |
| A | `apps/api/plane/company_sso/memberships.py` | Mô-đun |
| A | `apps/api/plane/company_sso/migrations/0001_initial.py` | Dữ liệu |
| A | `apps/api/plane/company_sso/migrations/__init__.py` | Dữ liệu |
| A | `apps/api/plane/company_sso/models.py` | Dữ liệu |
| A | `apps/api/plane/company_sso/revocation.py` | Nối |
| A | `apps/api/plane/company_sso/routes.py` | Mô-đun |
| A | `apps/api/plane/company_sso/scopes.py` | Mô-đun |
| A | `apps/api/plane/company_sso/sessions.py` | Phiên |
| A | `apps/api/plane/company_sso/state.py` | Mô-đun |
| A | `apps/api/plane/company_sso/tasks.py` | Mô-đun |
| A | `apps/api/plane/company_sso/urls.py` | Mô-đun |
| A | `apps/api/plane/company_sso/views.py` | Mô-đun |
| M | `apps/api/plane/db/management/commands/reactivate_workspace_member.py` | Hook CE |
| M | `apps/api/plane/db/mixins.py` | Hook CE |
| M | `apps/api/plane/license/api/views/admin.py` | Phiên |
| M | `apps/api/plane/license/api/views/instance.py` | Hook CE |
| M | `apps/api/plane/middleware/db_routing.py` | Hook CE |
| M | `apps/api/plane/settings/common.py` | Nối |
| M | `apps/api/plane/settings/production.py` | Nối |
| A | `apps/api/plane/tests/company_sso/__init__.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/conftest.py` | Thay |
| A | `apps/api/plane/tests/company_sso/test_accept.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_access.py` | Bỏ |
| A | `apps/api/plane/tests/company_sso/test_assets.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_audit_logging.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_http.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_identity.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_invitations.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_lifecycle.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_live.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_mail.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_revocation.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_routes.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_schema.py` | Kiểm thử |
| A | `apps/api/plane/tests/company_sso/test_upgrade.py` | Kiểm thử |
| M | `apps/api/plane/tests/contract/app/test_static_asset_disposition_app.py` | Kiểm thử |
| M | `apps/api/plane/urls.py` | Hook CE |
| M | `apps/api/plane/utils/cache.py` | Hook CE |
| M | `apps/api/pyproject.toml` | Phụ thuộc |
| M | `apps/api/uv.lock` | Phụ thuộc |
| M | `apps/live/src/controllers/collaboration.controller.ts` | Hook CE |
| M | `apps/live/src/controllers/pdf-export.controller.ts` | Hook CE |
| M | `apps/live/src/env.ts` | Nối |
| M | `apps/live/src/extensions/database.ts` | Hook CE |
| M | `apps/live/src/extensions/title-sync.ts` | Hook CE |
| M | `apps/live/src/hocuspocus.ts` | Hook CE |
| M | `apps/live/src/lib/auth-middleware.ts` | Hook CE |
| M | `apps/live/src/lib/auth.ts` | Hook CE |
| A | `apps/live/src/lib/company-sso.ts` | Thay |
| A | `apps/live/src/lib/company-write.ts` | Mô-đun |
| M | `apps/live/src/server.ts` | Hook CE |
| M | `apps/live/src/services/api.service.ts` | Nối |
| M | `apps/live/src/services/page/core.service.ts` | Hook CE |
| M | `apps/live/src/services/page/handler.ts` | Hook CE |
| M | `apps/live/src/services/page/project-page.service.ts` | Hook CE |
| M | `apps/live/src/services/pdf-export/pdf-export.service.ts` | Hook CE |
| M | `apps/live/src/services/pdf-export/types.ts` | Hook CE |
| M | `apps/live/src/services/user.service.ts` | Hook CE |
| M | `apps/live/src/types/index.ts` | Hook CE |
| A | `apps/live/tests/company-sso.test.ts` | Thay |
| M | `apps/live/tests/integration/hocuspocus-v3.test.ts` | Kiểm thử |
| M | `apps/live/tests/lib/auth.test.ts` | Kiểm thử |
| M | `apps/proxy/Caddyfile.ce` | Biên |
| M | `apps/web/app/(all)/invitations/page.tsx` | Hook CE |
| M | `apps/web/app/(all)/workspace-invitations/page.tsx` | Hook CE |
| M | `apps/web/components/auth-screens/workspace/not-a-member.tsx` | Hook CE |
| A | `apps/web/components/company-sso/invitations.tsx` | Mô-đun |
| A | `apps/web/components/company-sso/manage.tsx` | Mô-đun |
| M | `apps/web/components/navigation/project-actions-menu.tsx` | Hook CE |
| M | `apps/web/components/pages/editor/editor-body.tsx` | Hook CE |
| M | `apps/web/components/project/member-list.tsx` | Hook CE |
| M | `apps/web/components/project/publish-project/modal.tsx` | Hook CE |
| M | `apps/web/components/project/send-project-invitation-modal.tsx` | Hook CE |
| M | `apps/web/components/settings/profile/content/pages/general/form.tsx` | Hook CE |
| M | `apps/web/components/settings/profile/sidebar/workspace-options.tsx` | Hook CE |
| M | `apps/web/components/views/view-list-item-action.tsx` | Hook CE |
| M | `apps/web/components/workspace/members/invite-modal.tsx` | Hook CE |
| M | `apps/web/components/workspace/settings/members-list.tsx` | Hook CE |
| M | `apps/web/components/workspace/sidebar/projects-list-item.tsx` | Hook CE |
| M | `apps/web/components/workspace/sidebar/workspace-menu-root.tsx` | Hook CE |
| M | `apps/web/layouts/auth-layout/workspace-wrapper.tsx` | Hook CE |
| A | `apps/web/lib/company-sso/adapter.ts` | Phiên |
| A | `apps/web/lib/company-sso/failure.ts` | Phiên |
| A | `apps/web/lib/company-sso/invitations.test.ts` | Kiểm thử |
| A | `apps/web/lib/company-sso/invitations.ts` | Mô-đun |
| A | `apps/web/lib/company-sso/profile.ts` | Mô-đun |
| A | `apps/web/lib/company-sso/session.test.ts` | Phiên |
| A | `apps/web/lib/company-sso/session.ts` | Phiên |
| M | `apps/web/lib/wrappers/authentication-wrapper.tsx` | Hook CE |
| A | `apps/web/lib/wrappers/company-session.tsx` | Phiên |
| M | `apps/web/lib/wrappers/instance-wrapper.tsx` | Hook CE |
| M | `apps/web/services/api.service.ts` | Hook CE |
| M | `apps/web/services/auth.service.ts` | Hook CE |
| A | `apps/web/services/company-invitation.service.ts` | Mô-đun |
| A | `apps/web/services/company-sso.service.ts` | Phiên |
| M | `apps/web/services/user.service.ts` | Hook CE |
| M | `apps/web/store/root.store.ts` | Hook CE |
| M | `apps/web/store/user/index.ts` | Hook CE |
| A | `docs/superpowers/verification/microsoft-sso.md` | Xác nhận |
| A | `docs/superpowers/verification/sso-release-check.sh` | Xác nhận |
| M | `packages/editor/src/components/editors/document/collaborative-editor.tsx` | Hook CE |
| M | `packages/editor/src/contexts/collaboration-context.tsx` | Hook CE |
| M | `packages/editor/src/hooks/__tests__/use-yjs-setup.test.ts` | Kiểm thử |
| A | `packages/editor/src/hooks/company-sso-cache.ts` | Mô-đun |
| M | `packages/editor/src/hooks/use-yjs-setup.ts` | Hook CE |
| M | `packages/editor/src/types/editor.ts` | Hook CE |
| M | `packages/i18n/src/locales/bg/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/cs/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/de/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/en/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/es/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/fr/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/id/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/it/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ja/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ka-ge/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ko/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/nl/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/pl/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/pt-BR/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ro/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ru/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/sk/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/tr-TR/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/ua/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/vi-VN/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/zh-CN/auth.json` | Ngôn ngữ |
| M | `packages/i18n/src/locales/zh-TW/auth.json` | Ngôn ngữ |
| M | `packages/services/src/api.service.ts` | Hook CE |
| M | `packages/services/src/index.ts` | Hook CE |
| M | `packages/types/src/instance/base.ts` | Hook CE |
