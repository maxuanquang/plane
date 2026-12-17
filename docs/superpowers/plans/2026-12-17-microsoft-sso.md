# Microsoft SSO Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nhân viên đăng nhập Microsoft để tạo tài khoản Plane và chỉ tham gia từng workspace khi chính họ chấp nhận lời mời hợp lệ của quản trị viên.

**Architecture:** Cloudflare Access kiểm tra điều kiện nhân viên tại cổng vào. Ứng dụng Django riêng xác minh danh tính đã ký, quản lý liên kết và lời mời, dùng lại phiên và quyền thành viên của Plane. Web, Live và proxy cùng dựa vào quyết định của API để tránh cấp quyền khác nhau cho cùng tài nguyên.

**Tech Stack:** Django 5.2, DRF, PyJWT, PostgreSQL, Celery, TypeScript, React, Live, Caddy CE, pytest, node:test và Vitest.

**Spec:** [Đặc tả và thiết kế hệ thống](../specs/2026-12-17-microsoft-sso-design.md) · [LLD và dữ liệu](../specs/2026-12-17-microsoft-sso-lld.md) · [Rà soát và nâng cấp](../specs/2026-12-17-microsoft-sso-review.md) · [Đối chiếu hai fork](../specs/2026-12-17-microsoft-sso-forks.md). Bản thiết kế đã duyệt ở `7f1e7e8`, mã nền `bc2bcda`. Kế hoạch này chờ duyệt.

## Global Constraints

- Chỉ bắt đầu sau khi duyệt kế hoạch. Làm trên nhánh và worktree tính năng riêng. Chỉ đưa mã vào PR để duyệt. Merge và triển khai từng môi trường cần phê duyệt riêng.
- `SSO_MODE=off|required`. Bản CE thông thường mặc định tắt. Bản công ty phải khai báo rõ và kiểm tra đồng nhất ở API, worker, Live và proxy trước khi nhận lưu lượng. Giữ tắt trong suốt quá trình phát triển ngoài môi trường kiểm thử cô lập.
- Chỉ Microsoft Entra của một tổ chức qua Access, đúng nhóm nhân viên **và** miền email. Tách ứng dụng Plane khỏi SSH. Không thêm cổng, OTP, Bypass hoặc dịch vụ định danh khác.
- Danh tính là `(tenant_id, object_id)`. Không tự ghép theo email, UPN hoặc `sub`. Không tự nhận lời mời. Mỗi lần đăng nhập chỉ được tạo User, Profile, liên kết và phiên nếu cần.
- Hai bảng mới trong `plane.company_sso`. Dùng lại bảng Plane. Không sửa migration đã phát hành. Mọi quyết định quyền đọc DB chính trước cache. Không gọi mạng trong giao dịch giữ khóa.
- Mọi yêu cầu ghi qua trình duyệt kiểm tra Origin và CSRF. Phản hồi cá nhân dùng `Cache-Control: private, no-store`. Lỗi trả `{code, request_id}` theo LLD §8. Không ghi JWT, cookie, bí mật, cấu hình thật hoặc danh tính thật vào Git, log và bằng chứng thử.
- Dùng phiên bản khóa trong repo, uv 0.12.21, Node ≥22.22.0, pnpm 11.10.0. Dùng thư viện hiện có. Tuân thủ AGENTS.md về bản quyền, TypeScript, thành phần giao diện và dịch thuật. Viết khóa tiếng Anh trước rồi đồng bộ đủ locale, kiểm tra bản tiếng Việt.

## Review Focus

1. **R1** · Người dùng đổi tài khoản trong lúc tab cũ đang chờ trả dữ liệu. Kết quả về muộn phải bị bỏ, kể cả sau khi mạng phục hồi (việc 11).
2. **R2** · Hai địa chỉ chỉ khác hoa thường xuất hiện trong một lần mời với hai vai trò khác nhau. Từ chối cả lô trước khi ghi (việc 5).
3. **R3** · Tên workspace chứa chữ `instances` hoặc hai đường quản trị trùng tên. Chọn đúng cookie, không mở quyền quản trị (việc 8).
4. **R4** · Thu hồi rồi cấp lại quyền quản trị cho người mời. Lời mời cũ phải tiếp tục bị đóng (việc 7).
5. **R5** · Hai người cùng sửa một trang, một người bị thu hồi quyền. Không lưu thay bằng phiên của người còn lại (việc 14).

---

## Cấu trúc và thứ tự

| Việc  | Nơi chịu trách nhiệm                               | Kết quả có thể kiểm tra riêng                                       |
| ----- | -------------------------------------------------- | ------------------------------------------------------------------- |
| 1–4   | `apps/api/plane/company_sso/`                      | Xác minh JWT, tạo hai bảng, xác định đúng người và thu hồi phiên.   |
| 5–7   | Dịch vụ lời mời và các điểm ghi thành viên hiện có | Chỉ cấp đúng quyền đã xác nhận, kể cả khi hai giao dịch tranh chấp. |
| 8–10  | Middleware, URL, phiên, quản trị và Celery         | Kiểm soát mọi đường vào và thư đang chờ.                            |
| 11–12 | `apps/web/` và `packages/i18n/`                    | Mở phiên, chờ mời, quản lý lời mời và đăng xuất.                    |
| 13–15 | Proxy, API tệp, Live, PDF và `packages/editor/`    | Kiểm tra lại quyền trên mọi kênh đọc và ghi.                        |
| 16    | Kiểm thử nâng cấp và tài liệu vận hành             | Đủ bằng chứng để quyết định có thể mở thử hay phải dừng.            |

Thực hiện theo thứ tự. Các phần dùng chung hợp đồng phiên và thành viên, chỉ nghiệm thu toàn bộ sau việc 16. Mỗi việc có một lần kiểm tra riêng. Nếu chưa phân loại được đường vào, mặc định từ chối trong chế độ bắt buộc và giữ điều kiện chặn phát hành.

### Chạy thử từ thư mục gốc

Dùng worktree tính năng sạch với `apps/api/.env` chỉ dành cho test (khởi tạo bằng `./setup.sh` nếu chưa có), dịch vụ Compose tách biệt và `pnpm install --frozen-lockfile`. Xác minh DB, kho tệp và hàng đợi đều là dịch vụ thử trước khi chạy. Định nghĩa hai hàm trong shell của phiên làm việc.

```bash
sso_api_test() {
  docker compose -p plane-sso-test -f docker-compose-test.yml run --rm --build api-tests pytest --migrations --create-db "$@"
}
sso_node_test() {
  node --experimental-strip-types --test "$@"
}
```

Dùng PostgreSQL thật, `pytest.mark.django_db(transaction=True)`, kết nối riêng và hàng rào đồng bộ cho thử nghiệm tranh chấp. Các ví dụ kiểm thử dưới đây là phần xác nhận chính. Mỗi việc bổ sung dữ liệu đầu vào và hàm trợ giúp của riêng nó ngay trong tệp test tương ứng. Không giả lập kết quả đang kiểm tra. Với HTTP, dùng `Client(enforce_csrf_checks=True)`, cookie thật, JWT ký bằng khóa kiểm thử và thời gian điều khiển được. Không dùng `force_authenticate` để chứng minh middleware hoạt động. Test TypeScript thuần nhập đường dẫn tương đối có đuôi `.ts`.

### Task 1: Xác minh danh tính do Access ký

**Files:**

- Tạo `apps/api/plane/company_sso/access.py`, `apps/api/plane/company_sso/config.py`, `apps/api/plane/company_sso/errors.py`, `apps/api/plane/company_sso/__init__.py`, `apps/api/plane/tests/company_sso/__init__.py`, `apps/api/plane/tests/company_sso/conftest.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_access.py`.

**Interfaces:**

- Dùng `Mapping[str, str] từ môi trường và JWT ứng dụng`.
- Cung cấp `SSOConfig.from_env(env: Mapping[str, str]) -> SSOConfig, AccessVerifier.verify(assertion: str) -> VerifiedPrincipal`.

- [ ] **1. Viết kiểm thử trước.** Kiểm tra thêm chữ ký, token dịch vụ, thiếu hoặc trùng header, trường bị lược, UUID sai, sai tenant, miền gần giống, iat +60/+61 giây, exp đúng hiện tại, nbf tương lai. Dùng đồng hồ giả để đo số lần tải khóa khi đổi kid và khi lỗi mạng.

```python
def test_exact_domain_and_upn(verifier, signed):
    assert verifier.verify(signed(email='a@corp.example', upn='a@other.example')).email == 'a@corp.example'
    with pytest.raises(SSOError, match='INVALID_ASSERTION'):
        verifier.verify(signed(email='a@sub.corp.example'))
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_access.py`. Lỗi mong đợi do chưa có bộ xác minh.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/access.py` và nối các tệp đã liệt kê.** Trong config.py đọc SSO_MODE, ACCESS_ISSUER, ACCESS_AUD, WEB_URL, ENTRA_TENANT_ID, COMPANY_EMAIL_DOMAIN, ACCESS_TID_PATH, ACCESS_OID_PATH. Trong access.py chỉ nhận một Cf-Access-Jwt-Assertion, từ chối cả giá trị ghép nhiều token. Kiểm tra HTTPS cố định, hai đường khác nhau trong custom chỉ theo khóa đối tượng. PyJWT chỉ RS256, kid, iss, aud Plane, type=app, sub khác rỗng, exp và iat bắt buộc, nbf nếu có. Chỉ cho sai số 60 giây với iat. Đọc tid, oid, email chuẩn hóa theo User.save, display_name tùy chọn và expires_at. Tải /cdn-cgi/access/certs không chuyển hướng, tối đa 3 giây, cache theo issuer/kid tối đa 1 giờ. Gộp lần tải theo issuer trong tiến trình, cách ít nhất 30 giây. Khóa lạ sau lần tải thành công trả 401, hết khóa dùng được khi nguồn lỗi trả 503. Khai báo SSOError(code, status) theo LLD §8. Trong conftest.py cung cấp hàm ký JWT thử, máy chủ khóa giả, client CSRF và fixture thời gian. Bổ sung fixture riêng tại từng bài thử.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_access.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/access.py apps/api/plane/company_sso/config.py apps/api/plane/company_sso/errors.py apps/api/plane/company_sso/__init__.py apps/api/plane/tests/company_sso/__init__.py apps/api/plane/tests/company_sso/conftest.py apps/api/plane/tests/company_sso/test_access.py
git commit -m "feat(sso): verify signed Access application identities"
```

### Task 2: Tạo hai bảng riêng và quy định thứ tự khóa

**Files:**

- Tạo `apps/api/plane/company_sso/models.py`, `apps/api/plane/company_sso/apps.py`, `apps/api/plane/company_sso/locks.py`, `apps/api/plane/company_sso/migrations/__init__.py`, `apps/api/plane/company_sso/migrations/0001_initial.py`.
- Sửa `apps/api/plane/settings/common.py`, `apps/api/migrations_lockfile.txt`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_schema.py`.

**Interfaces:**

- Dùng `User, Workspace, Project và db.0126_work_item_tree`.
- Cung cấp `Identity, Invitation, lock_rows(keys: LockKeys) -> LockedRows`.

- [ ] **1. Viết kiểm thử trước.** Thử liên kết thứ hai cùng user, hai phạm vi, không phạm vi, role 0, revision 0, hạn bằng lúc tạo, trạng thái đóng thiếu lý do, lời mời trùng đang chờ và tạo lại sau đóng. Kiểm tra PROTECT và CASCADE.

```python
def test_identity_pair_unique(identity, other):
    with pytest.raises(IntegrityError), transaction.atomic():
        Identity.objects.create(tenant_id=identity.tenant_id, object_id=identity.object_id, user=other)
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_schema.py`. Lỗi mong đợi do chưa đăng ký model.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/models.py` và nối các tệp đã liệt kê.** Đăng ký plane.company_sso cả hai chế độ. Dùng đúng tên bảng, cột, UUID, timestamp, FK và chỉ mục ở LLD §5. session_version bigint và revision dương mặc định 1. Bất biến ba cột liên kết. Vai trò 5, 15, 20. Hai UNIQUE có điều kiện và một chỉ mục mở theo người nhận và hạn. Chạy `(cd apps/api && uv run python manage.py makemigrations company_sso -n initial)` trên DB thử. Kiểm tra phụ thuộc cố định, không sửa lockfile bằng tay. LockKeys chứa tập ID từng loại. Trong atomic, khóa theo UUID tăng dần từng nhóm liên kết, user, workspace, dự án, thành viên workspace, thành viên dự án, lời mời workspace rồi dự án. Trả LockedRows đã đọc lại. Luôn khóa workspace cả khi chưa có thành viên.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_schema.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/models.py apps/api/plane/company_sso/apps.py apps/api/plane/company_sso/locks.py apps/api/plane/company_sso/migrations/__init__.py apps/api/plane/company_sso/migrations/0001_initial.py apps/api/plane/settings/common.py apps/api/migrations_lockfile.txt apps/api/plane/tests/company_sso/test_schema.py
git commit -m "feat(sso): isolate SSO schema and ordered row locks"
```

### Task 3: Tạo tài khoản và liên kết quản trị viên cũ

**Files:**

- Tạo `apps/api/plane/company_sso/identity.py`, `apps/api/plane/company_sso/management/__init__.py`, `apps/api/plane/company_sso/management/commands/__init__.py`, `apps/api/plane/company_sso/management/commands/sso_identity.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_identity.py`.

**Interfaces:**

- Dùng `VerifiedPrincipal, Identity, lock_rows(keys: LockKeys) -> LockedRows`.
- Cung cấp `IdentityService.resolve(principal: VerifiedPrincipal) -> Identity và link(user_id: UUID, tenant_id: UUID, object_id: UUID, *, expected: str | None) -> str`.

- [ ] **1. Viết kiểm thử trước.** Dùng DB trống cho hai lần resolve. Kiểm tra Profile duy nhất, mật khẩu không dùng được, giữ ID và tên tùy chỉnh, chặn bot, inactive và email đã có kể cả tài khoản khóa. Đổi dữ liệu giữa preview và xác nhận phải trả conflict.

```python
def test_parallel_first_login(principal):
    assert len(set(run_two_logins(principal))) == 1
    assert Identity.objects.count() == 1
    assert not WorkspaceMember.objects.exists()
    assert not ProjectMember.objects.exists()
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_identity.py`. Lỗi mong đợi do chưa có giao dịch T1.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/identity.py` và nối các tệp đã liệt kê.** Tạo User, Profile đã hoàn tất khởi tạo, email xác minh và liên kết trong T1. Để trống workspace gần nhất. Bỏ qua post_user_auth_workflow, process_workspace_project_invitations và tải ảnh. Khi trùng UNIQUE, thoát atomic rồi đọc lại một lần, đối chiếu đủ hai UUID và email. Trùng email khác danh tính trả LINK_REQUIRED. Địa chỉ thay đổi cùng danh tính phải dừng, việc 4 bổ sung thu hồi. Lệnh sso_identity link nhận ba UUID đã xác minh riêng, mặc định xem trước new, unchanged hoặc conflict. Chỉ ghi khi --apply kèm dấu đối chiếu expected của bản xem trước khớp dữ liệu dưới khóa. Ghi vết quản trị, không chuyển liên kết.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_identity.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/identity.py apps/api/plane/company_sso/management/__init__.py apps/api/plane/company_sso/management/commands/__init__.py apps/api/plane/company_sso/management/commands/sso_identity.py apps/api/plane/tests/company_sso/test_identity.py
git commit -m "feat(sso): provision unassigned accounts and prelink existing admins"
```

### Task 4: Khóa tài khoản, đổi email và thu hồi phiên

**Files:**

- Tạo `apps/api/plane/company_sso/revocation.py`.
- Sửa `apps/api/plane/company_sso/identity.py`, `apps/api/plane/company_sso/management/commands/sso_identity.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_revocation.py`.

**Interfaces:**

- Dùng `Identity, Invitation, lock_rows(keys: LockKeys) -> LockedRows`.
- Cung cấp `SessionRevoker.disable(identity_id: UUID, reason: str, actor: str) -> int và reconcile(identity_id: UUID, action: str, expected: str, email: str | None) -> None`.

- [ ] **1. Viết kiểm thử trước.** Khóa rồi mở khóa, thử ghi lại phiên muộn, thay địa chỉ cùng oid và tái cấp địa chỉ cho oid khác. Kiểm tra thu hồi vẫn còn sau khi resolve trả lỗi. Thay dữ liệu sau preview phải hủy thao tác.

```python
def test_stale_session_after_unlock(identity):
    original_version = identity.session_version
    refreshed = disable_then_enable(identity)
    assert refreshed.session_version == original_version + 2
    assert not Session.objects.filter(user_id=refreshed.user_id).exists()
    assert not pending_in_either_direction(refreshed).exists()
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_revocation.py`. Lỗi mong đợi do thiếu dịch vụ thu hồi.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/revocation.py` và nối các tệp đã liệt kê.** Thực hiện T3 riêng và commit trước khi báo lỗi đổi email đã xác minh đúng cặp UUID. Đặt disabled_at, tăng phiên bản, đóng lời mời cả hai chiều, xóa mọi phiên theo user_id và trả số phiên. Mở khóa tăng phiên bản lần nữa. Mở rộng lệnh với disable, enable, change-email và retire-email, cùng chế độ xem trước, kiểm tra lại và ghi vết. Đổi email cùng người chỉ khi địa chỉ trống, thu hồi trước khi đổi. Cấp lại địa chỉ chỉ sau khi quản trị viên chuyển tài khoản đã khóa sang địa chỉ duy nhất thuộc .invalid, giữ lịch sử. Không mở endpoint quản trị công khai.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_revocation.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/revocation.py apps/api/plane/company_sso/identity.py apps/api/plane/company_sso/management/commands/sso_identity.py apps/api/plane/tests/company_sso/test_revocation.py
git commit -m "feat(sso): revoke linked sessions and protect reassigned addresses"
```

### Task 5: Quản lý lời mời theo đúng phạm vi

**Files:**

- Tạo `apps/api/plane/company_sso/invitations.py`, `apps/api/plane/company_sso/scopes.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_invitations.py`.

**Interfaces:**

- Dùng `Identity, Invitation, lock_rows(keys: LockKeys) -> LockedRows`.
- Cung cấp `InvitationService.issue(actor: Identity, scope: Scope, emails: list[dict]) -> list[Invitation], visible(actor: Identity, scope: Scope | None) -> QuerySet[Invitation], revise(actor: Identity, id: UUID, revision: int, role: int) -> Invitation, revoke(actor: Identity, id: UUID) -> None`.

- [ ] **1. Viết kiểm thử trước.** R2. Thử một địa chỉ chưa liên kết trong cả lô, người gửi không đủ quyền, nhầm slug, dự án ngoài workspace, vai trò kiểu bool, đúng thời điểm hết hạn và mời lại sau hết hạn. Kiểm tra sửa vai trò tăng revision nhưng giữ hạn.

```python
def test_duplicate_in_batch(service, admin, scope):
    with pytest.raises(SSOError, match='INVALID_REQUEST'):
        service.issue(admin, scope, [{'email':'A@corp.example','role':5}, {'email':'a@corp.example','role':20}])
    assert Invitation.objects.count() == 0
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_invitations.py`. Lỗi mong đợi do thiếu dịch vụ lời mời.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/invitations.py` và nối các tệp đã liệt kê.** Scope gồm workspace_id và project_id tùy chọn đã đối chiếu slug. Chỉ Admin hoạt động đúng phạm vi mời tài khoản đã liên kết, còn hoạt động và đủ điều kiện. Mời dự án yêu cầu thành viên workspace hiện hành. Áp quy tắc Admin riêng, không dùng WorkSpaceAdminPermission vốn cho phép cả Member. Không mời thành viên đã có quyền. Chuẩn hóa, kiểm tra toàn bộ, ghi một giao dịch, hạn UTC 7 ngày, revision 1. Đóng hàng cũ trước khi mời lại với ID mới. visible không có scope trả danh sách của tôi, có scope kiểm tra quyền quản trị. Dùng chung điều kiện LLD §5 ở mọi thao tác. Chỉ sửa role workspace, dự án phải thu hồi và mời lại. Không tạo token.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_invitations.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/invitations.py apps/api/plane/company_sso/scopes.py apps/api/plane/tests/company_sso/test_invitations.py
git commit -m "feat(sso): manage scoped identity-bound invitations"
```

### Task 6: Nhận một lời mời trong một giao dịch

**Files:**

- Tạo `apps/api/plane/company_sso/memberships.py`.
- Sửa `apps/api/plane/company_sso/invitations.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_accept.py`.

**Interfaces:**

- Dùng `InvitationService.visible(actor: Identity, scope: Scope | None), lock_rows(keys: LockKeys)`.
- Cung cấp `InvitationService.accept(actor: Identity, id: UUID, revision: int) -> None và grant_project(actor: Identity, member: Identity, scope: Scope, role: int) -> None`.

- [ ] **1. Viết kiểm thử trước.** Quy đổi kết quả thành công thành 204 trong hàm thử. Thử sai người, thiếu revision, đã đổi vai trò, người mời mất quyền, thu hồi đồng thời, lỗi giữa ghi quyền và đóng lời mời, đã là thành viên, quyền dự án cũ còn hoạt động và nhận dự án khi đã mất workspace.

```python
def test_accept_once(invite):
    assert run_two_accepts(invite).count(204) == 1
    assert active_roles(invite) == [15]
    assert other_invite_is_open()
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_accept.py`. Lỗi mong đợi do chưa có accept.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/memberships.py` và nối các tệp đã liệt kê.** Tìm ID để khóa rồi kiểm tra lại theo LLD §6 từ DB chính. Sai revision trả INVITE_CHANGED, không còn hợp lệ trả INVITE_UNAVAILABLE. Chỉ lấy vai trò đã lưu. Dùng lại hàng không hoạt động khi có lời mời mới sau lần gỡ. Dừng nếu còn quyền dự án cũ hoạt động lúc tái gia nhập. Thành viên đang hoạt động giữ nguyên quyền và đóng lời mời thừa. Áp lại giới hạn ProjectMemberViewSet.create. Không cấp workspace khi nhận dự án. Đóng lời mời và ghi quyền cùng commit, sau commit xóa cache thành viên, danh sách, cài đặt và lời mời.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_accept.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/memberships.py apps/api/plane/company_sso/invitations.py apps/api/plane/tests/company_sso/test_accept.py
git commit -m "feat(sso): accept exactly one invitation atomically"
```

### Task 7: Chặn đường cấp lại quyền ngoài ý muốn

**Files:**

- Tạo `apps/api/plane/company_sso/lifecycle.py`.
- Sửa `apps/api/plane/company_sso/memberships.py`, `apps/api/plane/app/views/workspace/base.py`, `apps/api/plane/app/views/workspace/member.py`, `apps/api/plane/app/views/workspace/invite.py`, `apps/api/plane/app/views/project/base.py`, `apps/api/plane/app/views/project/member.py`, `apps/api/plane/app/views/project/invite.py`, `apps/api/plane/db/management/commands/reactivate_workspace_member.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_lifecycle.py`.

**Interfaces:**

- Dùng `grant_project(actor: Identity, member: Identity, scope: Scope, role: int), lock_rows(keys: LockKeys)`.
- Cung cấp `close_invalid(scope: Scope, affected: set[UUID]) -> int và require_member(actor: Identity, scope: Scope) -> None`.

- [ ] **1. Viết kiểm thử trước.** R4. Cho thao tác gỡ chạy đồng thời với lưu thiết lập, nhận lời mời hoặc gán trưởng dự án. Kiểm tra xóa mềm rồi phục hồi, tự rời, xóa quyền cuối, lệnh kích hoạt qua email, tự tham gia dự án Public và thêm trực tiếp cả trong lẫn ngoài workspace.

```python
def test_demotion_is_final_for_pending_invites(sender, invite):
    change_role(sender, 15)
    change_role(sender, 20)
    invite.refresh_from_db()
    assert invite.closed_at is not None
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_lifecycle.py`. Lỗi mong đợi do thao tác cũ còn giữ lời mời hoặc khôi phục thành viên.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/lifecycle.py` và nối các tệp đã liệt kê.** Đưa các thao tác gỡ, hạ quyền, lưu trữ và cấp trực tiếp qua thứ tự khóa việc 2. Đóng mọi lời mời mất điều kiện ngay trong giao dịch, gồm quyền dự án phụ thuộc. Gỡ quyền dự án khi rời workspace. Kiểm tra cả hai phía khi tạo dự án và gán lead. Giữ project_ids và ProjectMemberViewSet.create với giới hạn Plane, chỉ cho thành viên hoạt động đúng workspace. Đóng lời mời thừa. Chỉ UPDATE các cột thiết lập trên hàng còn hoạt động. Cấm reactivate_workspace_member theo email khi required.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_lifecycle.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/lifecycle.py apps/api/plane/company_sso/memberships.py apps/api/plane/app/views/workspace/base.py apps/api/plane/app/views/workspace/member.py apps/api/plane/app/views/workspace/invite.py apps/api/plane/app/views/project/base.py apps/api/plane/app/views/project/member.py apps/api/plane/app/views/project/invite.py apps/api/plane/db/management/commands/reactivate_workspace_member.py apps/api/plane/tests/company_sso/test_lifecycle.py
git commit -m "feat(sso): serialize membership changes and invalidate stale invitations"
```

### Task 8: Phân loại đường vào và tách quản trị

**Files:**

- Tạo `apps/api/plane/company_sso/routes.py`, `apps/api/plane/company_sso/guard.py`, `apps/api/plane/company_sso/admin.py`, `apps/api/plane/company_sso/sessions.py`.
- Sửa `apps/api/plane/settings/common.py`, `apps/api/plane/authentication/middleware/session.py`, `apps/api/plane/license/api/views/admin.py`, `apps/api/plane/middleware/db_routing.py`, `apps/api/plane/license/api/views/instance.py`, `apps/api/plane/app/views/workspace/base.py`, `apps/api/plane/authentication/utils/workspace_project_join.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_routes.py`.

**Interfaces:**

- Dùng `AccessVerifier.verify(assertion: str), require_member(actor: Identity, scope: Scope)`.
- Cung cấp `classify(pattern: str, method: str, view: str, action: str | None) -> RouteKind và SessionGuard.require(request: HttpRequest, kind: RouteKind) -> Identity | None`.

- [ ] **1. Viết kiểm thử trước.** R3. Duyệt resolver như test_routed_action_authorization.py, so cả HEAD, OPTIONS, FBV, CBV và DRF action. Thử hai route quản trị cùng tên, phiên web cũ, cookie tráo, token cá nhân, route mới, cache nóng của người khác, replica chậm, dữ liệu A khi chỉ còn B và hai chế độ.

```python
def test_instance_cookie_boundary():
    assert cookie_for('/api/workspaces/instances-team/projects/') == 'session-id'
    assert cookie_for('/api/instances/admins/') == 'admin-session-id'
    assert admin_signup_status() in (403, 404)
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_routes.py`. Lỗi mong đợi do cookie đang chọn theo chuỗi con hoặc route chưa phân loại.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/guard.py` và nối các tệp đã liệt kê.** Định nghĩa cookie_for(path: str) -> str theo tiền tố chính xác /api/instances/ ở session.py khi required cho cả request và response. Đặt guard sau AuthenticationMiddleware, kiểm tra process_view trước cache và buộc đọc quyền từ DB chính. Liệt kê rõ các nhóm LLD §1. Chặn mặc định, đăng ký, email, magic code, OAuth cũ, đặt lại mật khẩu, lời mời gốc cả API v1, token, Spaces, /api/public/, đăng ký admin, tạo workspace bằng phiên web và sửa email hay mật khẩu. Buộc DISABLE_WORKSPACE_CREATION ở luồng web. Ngăn cả tác vụ tự nhận theo email. Tách cấu hình tối thiểu (chỉ thêm cờ sso_required để web đọc), CSRF, sức khỏe nội bộ, dịch vụ riêng. Chỉ chấp nhận admin đã liên kết khớp InstanceAdmin qua bước đăng nhập hiện hữu, ADMIN_SESSION_KEY và cookie riêng cả khi mở lẫn sử dụng. Giữ tạo workspace qua quản trị. Trong sessions.py đối chiếu user, cặp UUID, email, trạng thái, phiên bản và hạn mỗi yêu cầu. Không thay đổi CE khi off.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_routes.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/routes.py apps/api/plane/company_sso/guard.py apps/api/plane/company_sso/admin.py apps/api/plane/company_sso/sessions.py apps/api/plane/settings/common.py apps/api/plane/authentication/middleware/session.py apps/api/plane/license/api/views/admin.py apps/api/plane/middleware/db_routing.py apps/api/plane/license/api/views/instance.py apps/api/plane/app/views/workspace/base.py apps/api/plane/authentication/utils/workspace_project_join.py apps/api/plane/tests/company_sso/test_routes.py
git commit -m "feat(sso): enforce route policies before cached data and split admin sessions"
```

### Task 9: Mở phiên và nối API lời mời

**Files:**

- Tạo `apps/api/plane/company_sso/urls.py`, `apps/api/plane/company_sso/views.py`, `apps/api/plane/company_sso/state.py`.
- Sửa `apps/api/plane/urls.py`, `apps/api/plane/company_sso/routes.py`, `apps/api/plane/company_sso/guard.py`, `apps/api/plane/authentication/views/app/signout.py`, `apps/api/plane/app/serializers/user.py`, `apps/api/plane/company_sso/sessions.py`, `apps/api/plane/authentication/utils/redirection_path.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_http.py`.

**Interfaces:**

- Dùng `IdentityService.resolve(principal: VerifiedPrincipal), SessionGuard.require(request: HttpRequest, kind: RouteKind), InvitationService của việc 5–6`.
- Cung cấp `open_session(request: HttpRequest, intent: str) -> Identity, AccessState.read(actor: Identity, next_path: str) -> dict[str, str] và HTTP LLD §3, §6`.

- [ ] **1. Viết kiểm thử trước.** Thử Origin sai, thiếu token khi chưa đăng nhập, CSRF xoay, T2 lỗi sau T1, phiên khác người, hết hạn khi còn hoặc mất hàng phiên, URL ngoài và tài nguyên trái quyền. Qua HTTP kiểm tra toàn bộ mã 200/201/204, 400/401/403/404/409/429/503, danh sách và số đếm không rò lời mời gốc.

```python
def test_first_session_has_no_grants():
    assert get_session().json()['code'] == 'NO_SESSION'
    assert not Identity.objects.exists()
    assert post_session('initial', csrf=False).status_code == 403
    assert post_session('initial', csrf=True).json() == {'state':'waiting','redirect_to':'/invitations'}
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_http.py`. Lỗi mong đợi do chưa có endpoint session.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/sessions.py` và nối các tệp đã liệt kê.** Mount /api/company-sso/v1/ chỉ hoạt động khi required. GET session/ chỉ đọc. Khi chưa có workspace, chỉ cho đọc hồ sơ và cài đặt tối thiểu, workspace rỗng, danh sách và xác nhận lời mời workspace của mình, kiểm tra phiên và đăng xuất. POST chỉ nhận intent initial, resume, interactive và next_path. Kiểm tra JWT, Origin, CSRF thực, phiên cũ trước T1, khóa lại tại T2. Trong sessions.py xoay khóa khi mở mới. Gọi user_login(is_app=True) bên trong T2 vì hàm lưu phiên ngay. Không đặt ADMIN_SESSION_KEY. Nếu T2 lỗi, hủy phiên trong bộ nhớ để middleware không lưu lại. Khi thành công, lưu sso_identity_id, sso_version, sso_deadline bằng min(exp, lúc mở + 24 giờ) trước cookie Secure, HttpOnly, SameSite=Lax. Không gia hạn. Chỉ resume khi chứng minh lại cùng người. Đổi người hủy phiên và trả IDENTITY_CHANGED. Giữ bằng chứng phiên trong kho để đối chiếu nếu còn. Trạng thái active ưu tiên đích nội bộ được phép, gần nhất rồi created_at,id. Chặn URL quản trị, bí mật, vòng lặp và đích ngoài quyền. Trong state.py và redirection_path.py, invited hoặc waiting về /invitations. Nối GET invitations/, POST invitations/{id}/accept/ chỉ nhận revision, GET/POST invitations/ dưới workspaces/{slug}/ hoặc workspaces/{slug}/projects/{project_id}/, PATCH workspace và DELETE theo ID đúng LLD §6. Dùng giới hạn tần suất Plane. Ẩn đếm theo email. POST /auth/sign-out/ chỉ xóa phiên hiện tại.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_http.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/urls.py apps/api/plane/company_sso/views.py apps/api/plane/company_sso/state.py apps/api/plane/urls.py apps/api/plane/company_sso/routes.py apps/api/plane/company_sso/guard.py apps/api/plane/authentication/views/app/signout.py apps/api/plane/app/serializers/user.py apps/api/plane/company_sso/sessions.py apps/api/plane/authentication/utils/redirection_path.py apps/api/plane/tests/company_sso/test_http.py
git commit -m "feat(sso): expose guarded session and invitation contracts"
```

### Task 10: Ngăn gửi thư sau khi thu hồi quyền

**Files:**

- Tạo `apps/api/plane/company_sso/tasks.py`, `apps/api/plane/company_sso/mail.py`.
- Sửa `apps/api/plane/company_sso/invitations.py`, `apps/api/plane/bgtasks/email_notification_task.py`, `apps/api/plane/bgtasks/project_add_user_email_task.py`, `apps/api/plane/bgtasks/workspace_invitation_task.py`, `apps/api/plane/bgtasks/project_invitation_task.py`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_mail.py`.

**Interfaces:**

- Dùng `InvitationService.visible(actor: Identity, scope: Scope | None), Identity.session_version`.
- Cung cấp `send_invitation(invitation_id: str, session_version: int) -> None và can_deliver(identity_id: UUID, version: int, scope: Scope) -> bool`.

- [ ] **1. Viết kiểm thử trước.** Thử rollback, broker lỗi, SMTP tắt, đổi email, mất quyền đối tượng, thư thiếu phiên bản, thư đã xếp trước khi bật SSO. Kiểm tra hộp thư thử chỉ có URL /invitations khi hợp lệ, vẫn nhận được trong ứng dụng khi gửi lỗi.

```python
def test_mail_not_replayed_on_unlock(recipient):
    enqueue_then_disable_and_enable(recipient)
    drain_test_queue()
    assert mail.outbox == []
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_mail.py`. Lỗi mong đợi do worker cũ chưa xét phiên bản.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/tasks.py` và nối các tệp đã liệt kê.** Dùng transaction.on_commit sau khi lưu lời mời với ID và phiên bản đã lấy dưới khóa. Lỗi xếp hàng không đảo giao dịch. Trước SMTP đọc lại DB chính để kiểm tra người, phiên bản, email, quyền đối tượng hoặc lời mời còn hiệu lực. Không gửi tới .invalid. Tắt từng loại thư và thông báo gốc chưa chứng minh được quyền khi required. Rà mọi nơi gọi gửi bằng `git grep -nE 'send_mail|send_messages|EmailMultiAlternatives' -- apps/api/plane`. Không chuyển địa chỉ, token hay nội dung qua hàng đợi lời mời.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_mail.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/tasks.py apps/api/plane/company_sso/mail.py apps/api/plane/company_sso/invitations.py apps/api/plane/bgtasks/email_notification_task.py apps/api/plane/bgtasks/project_add_user_email_task.py apps/api/plane/bgtasks/workspace_invitation_task.py apps/api/plane/bgtasks/project_invitation_task.py apps/api/plane/tests/company_sso/test_mail.py
git commit -m "feat(sso): recheck recipients at delivery time"
```

### Task 11: Điều phối phiên web và đăng xuất nhiều tab

**Files:**

- Tạo `apps/web/lib/company-sso/session.ts`, `apps/web/services/company-sso.service.ts`.
- Sửa `apps/web/lib/wrappers/authentication-wrapper.tsx`, `apps/web/services/api.service.ts`, `apps/web/services/auth.service.ts`, `apps/web/store/user/index.ts`.
- Kiểm thử `apps/web/lib/company-sso/session.test.ts`.

**Interfaces:**

- Dùng `GET/POST session/, GET /auth/get-csrf-token/ và POST /auth/sign-out/`.
- Cung cấp `decideSession(input: SessionInput): 'initial' | 'resume' | 'prompt' | 'stop', canApply(start: number, current: number): boolean và resetSession(): void`.

- [ ] **1. Viết kiểm thử trước.** R1. Thử GET đồng thời, 401 lặp, HTML từ Access, hết hạn sau ghi, hai tab đổi người, đăng xuất thất bại, tải lại khi mất cookie, trả kết quả sau reset và tab trực tuyến lại. Kiểm tra số POST tự mở tối đa một cho cùng lượt đọc.

```typescript
test("late results and writes stay blocked", () => {
  assert.equal(canApply(1, 2), false);
  assert.equal(decideSession({ code: "NO_SESSION", seen: true, method: "GET", retried: false }), "prompt");
  assert.equal(decideSession({ code: "SESSION_EXPIRED", seen: true, method: "POST", retried: false }), "stop");
});
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_node_test apps/web/lib/company-sso/session.test.ts`. Lỗi mong đợi do thiếu bộ điều phối.

- [ ] **3. Thực hiện phần chính tại `apps/web/lib/company-sso/session.ts` và nối các tệp đã liệt kê.** SessionInput gồm code, seen, method, retried như test. Lấy chế độ từ cờ sso_required của cấu hình tối thiểu, gọi GET session/ trước dữ liệu khác. Chỉ tự initial lần đầu. Gộp các GET, chỉ resume một lần khi SESSION_EXPIRED. Lấy csrf_token gửi X-CSRFToken, lấy lại sau xoay. Không phát lại ghi. Bỏ phản hồi khác thế hệ, hủy yêu cầu, gỡ store và kết nối khi đổi phiên. Đồng bộ tín hiệu giữa tab, lưu cờ đã có phiên và đã đăng xuất, không lưu thông tin xác thực. Kiểm tra lại khi focus/online. Hiện Đã đăng xuất Plane và Đăng nhập bằng Microsoft. Khi chưa xác nhận đăng xuất máy chủ, khóa cục bộ và cho thử lại. Không đăng xuất toàn bộ Access.

- [ ] **4. Kiểm tra lại.** Chạy `sso_node_test apps/web/lib/company-sso/session.test.ts`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/web/lib/company-sso/session.ts apps/web/services/company-sso.service.ts apps/web/lib/wrappers/authentication-wrapper.tsx apps/web/services/api.service.ts apps/web/services/auth.service.ts apps/web/store/user/index.ts apps/web/lib/company-sso/session.test.ts
git commit -m "feat(sso): coordinate browser sessions without replaying writes"
```

### Task 12: Màn hình chờ và quản lý lời mời

**Files:**

- Tạo `apps/web/lib/company-sso/invitations.ts`, `apps/web/components/company-sso/invitations.tsx`.
- Sửa `apps/web/services/company-sso.service.ts`, `apps/web/app/(all)/invitations/page.tsx`, `apps/web/app/(all)/workspace-invitations/page.tsx`, `apps/web/components/workspace/members/invite-modal.tsx`, `apps/web/components/workspace/invite-modal/form.tsx`, `apps/web/components/workspace/settings/invitations-list-item.tsx`, `apps/web/components/project/send-project-invitation-modal.tsx`, `apps/web/hooks/use-workspace-invitation.tsx`, `packages/i18n/src/locales/*/auth.json`, `apps/web/components/workspace/sidebar/user-menu.tsx`, `apps/web/components/workspace/sidebar/workspace-menu.tsx`, `apps/web/components/project/publish-project/modal.tsx`.
- Kiểm thử `apps/web/lib/company-sso/invitations.test.ts`.

**Interfaces:**

- Dùng `GET invitations/, POST invitations/{id}/accept/, API quản trị theo phạm vi của việc 9`.
- Cung cấp `acceptBody(revision: number): {revision: number} và invitationAction(action: 'defer' | 'accept', id: string, revision: number): RequestSpec | null`.

- [ ] **1. Viết kiểm thử trước.** Thử trạng thái waiting, invited, active có lời mời khác, lỗi 409, bấm hai lần và chỉ còn dự án chưa đủ điều kiện. Kiểm tra thông báo không tiết lộ địa chỉ chưa có tài khoản.

```typescript
test("defer and accept are isolated", () => {
  assert.equal(invitationAction("defer", "a", 2), null);
  assert.deepEqual(acceptBody(2), { revision: 2 });
  assert.equal(invitationAction("accept", "a", 2)?.path, "/api/company-sso/v1/invitations/a/accept/");
});
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_node_test apps/web/lib/company-sso/invitations.test.ts`. Lỗi mong đợi do chưa có hợp đồng hành động.

- [ ] **3. Thực hiện phần chính tại `apps/web/lib/company-sso/invitations.ts` và nối các tệp đã liệt kê.** RequestSpec gồm path, method POST và body. Dùng đúng nội dung tiếng Việt đặc tả §3, email hiện tại, nút Kiểm tra lời mời và Đăng xuất Plane. Thêm lối vào Lời mời khi active. Hiện đúng phạm vi, người mời, vai trò, hạn. Tham gia từng lời mời, Để sau không ghi. Khi 409 yêu cầu đọc và xác nhận lại, thành công tải lại quyền trước khi chuyển. Tách dịch vụ SSO khỏi luồng CE. Admin chọn rõ vai trò, quản lý danh sách, sửa và thu hồi theo phạm vi. Nhắc đăng nhập lần đầu khi chưa đủ điều kiện. Ẩn tạo workspace, onboarding cũ và chia sẻ công khai khi required. Kiểm tra thêm `pnpm --filter web check:types`, `pnpm --filter=@plane/i18n sync:check` và `pnpm --filter=@plane/i18n check:hardcoded`. Dùng skill `translate` theo AGENTS.md khi chỉnh locale.

- [ ] **4. Kiểm tra lại.** Chạy `sso_node_test apps/web/lib/company-sso/invitations.test.ts`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/web/lib/company-sso/invitations.ts apps/web/components/company-sso/invitations.tsx apps/web/services/company-sso.service.ts 'apps/web/app/(all)/invitations/page.tsx' 'apps/web/app/(all)/workspace-invitations/page.tsx' apps/web/components/workspace/members/invite-modal.tsx apps/web/components/workspace/invite-modal/form.tsx apps/web/components/workspace/settings/invitations-list-item.tsx apps/web/components/project/send-project-invitation-modal.tsx apps/web/hooks/use-workspace-invitation.tsx packages/i18n/src/locales/*/auth.json apps/web/components/workspace/sidebar/user-menu.tsx apps/web/components/workspace/sidebar/workspace-menu.tsx apps/web/components/project/publish-project/modal.tsx apps/web/lib/company-sso/invitations.test.ts
git commit -m "feat(sso): show waiting state and explicit invitation choices"
```

### Task 13: Bảo vệ tài nguyên và đường tải trực tiếp

**Files:**

- Tạo `apps/api/plane/company_sso/assets.py`.
- Sửa `apps/api/plane/company_sso/urls.py`, `apps/api/plane/company_sso/routes.py`, `apps/api/plane/app/views/asset/base.py`, `apps/api/plane/app/views/asset/v2.py`, `apps/proxy/Caddyfile.ce`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_assets.py`.

**Interfaces:**

- Dùng `SessionGuard.require(request: HttpRequest, kind: RouteKind), require_member(actor: Identity, scope: Scope)`.
- Cung cấp `authorize_asset(actor: Identity, key: str, write: bool) -> FileAsset`.

- [ ] **1. Viết kiểm thử trước.** Kiểm tra tệp cá nhân, dự án Secret, URL ký còn hạn, đường bucket gốc, tải lên quá giới hạn, xóa quyền giữa hai bước, Spaces và /api/public/ với cả thành viên lẫn người ngoài. Kiểm tra cùng URL khi off.

```python
def test_signed_link_cannot_transfer_access(owner, outsider):
    signed_url = file_url_for(owner)
    assert download(owner, signed_url).status_code == 200
    assert download(outsider, signed_url).status_code in (403, 404)
    assert complete_upload_after_removal().status_code in (403, 404)
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_assets.py`. Lỗi mong đợi do đường tải cũ chưa ràng buộc quyền hiện tại.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/assets.py` và nối các tệp đã liệt kê.** Phân giải khóa sang bản ghi tài sản và đối tượng thật. Xác thực cả quyền workspace và quyền đọc hoặc ghi đối tượng, kể cả lúc hoàn tất. Trong required chặn /spaces, /spaces/\* và thao tác xuất bản kể cả của admin, bucket trực tiếp và đường công khai tại proxy trước reverse_proxy. Chuyển yêu cầu tệp qua API để kiểm tra và truyền nội dung từ kho riêng, không chuyển cookie hoặc JWT sang kho. Giữ giới hạn tệp. Thử đường thực qua image proxy ở việc 16.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_assets.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/assets.py apps/api/plane/company_sso/urls.py apps/api/plane/company_sso/routes.py apps/api/plane/app/views/asset/base.py apps/api/plane/app/views/asset/v2.py apps/proxy/Caddyfile.ce apps/api/plane/tests/company_sso/test_assets.py
git commit -m "feat(sso): guard private file reads and uploads at the proxy"
```

### Task 14: Ràng buộc từng kết nối Live và PDF

**Files:**

- Tạo `apps/live/src/lib/company-sso.ts`, `apps/api/plane/tests/company_sso/test_live.py`.
- Sửa `apps/api/plane/app/views/page/live.py`, `apps/api/plane/company_sso/routes.py`, `apps/live/src/env.ts`, `apps/live/src/lib/auth.ts`, `apps/live/src/lib/auth-middleware.ts`, `apps/live/src/services/user.service.ts`, `apps/live/src/services/page/handler.ts`, `apps/live/src/services/page/project-page.service.ts`, `apps/live/src/services/page/core.service.ts`, `apps/live/src/services/pdf-export/pdf-export.service.ts`, `apps/live/src/controllers/collaboration.controller.ts`, `apps/live/src/hocuspocus.ts`.
- Kiểm thử `apps/live/tests/company-sso.test.ts`.

**Interfaces:**

- Dùng `SessionGuard.require(request: HttpRequest, kind: RouteKind), authorize_asset(actor: Identity, key: str, write: bool)`.
- Cung cấp `getPageAccess(context: ConnectionAuth, pageId: string): Promise<PageGrant> và nextCheckMs(now: number, effectiveUntil: number): number`.

- [ ] **1. Viết kiểm thử trước.** R5. Dùng đồng hồ giả và hai kết nối thật trong bộ thử Live. Mất quyền ghi ở A phải từ chối lưu của A, không đổi thành B. Thử socket im lặng, API lỗi, chỉ còn quyền đọc, mất workspace, trang chưa cache, xuất PDF có ảnh riêng, chuyển hướng ảnh và hạn Plane sớm hơn JWT. API Django phải trả đúng bốn trường của PageGrant và từ chối khi còn quyền dự án nhưng thiếu workspace.

```typescript
test("revocation is per connection", () => {
  expect(nextCheckMs(100, 200)).toBe(60000);
  expect(nextCheckMs(100, 104)).toBe(4000);
  expect(nextCheckMs(105, 104)).toBe(0);
});
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `pnpm --filter live test tests/company-sso.test.ts && sso_api_test plane/tests/company_sso/test_live.py`. Lỗi mong đợi do thiếu thời hạn theo kết nối.

- [ ] **3. Thực hiện phần chính tại `apps/live/src/lib/company-sso.ts` và nối các tệp đã liệt kê.** ConnectionAuth giữ trong bộ nhớ cookie web và JWT từ bắt tay HTTP, danh tính lấy từ currentUser của API. Không tin ID hoặc cookie do nội dung socket khai. API trả PageGrant gồm user_id, project_id, read_only và effective_until theo giây UTC, lấy hạn sớm nhất. Truyền theo từng kết nối khi đọc, lưu, lấy ảnh và thuộc tính. Chỉ gửi xác thực tới API nội bộ cố định, không đi theo redirect. Xác minh lại tối đa 60 giây, đóng khi hết hạn, mất quyền hoặc lỗi xác minh. Khi mất quyền ghi buộc nối lại. PDF dùng quyền người xuất, lấy ảnh nội bộ theo ID qua API. Kiểm tra thêm `pnpm --filter live build`.

- [ ] **4. Kiểm tra lại.** Chạy `pnpm --filter live test tests/company-sso.test.ts && sso_api_test plane/tests/company_sso/test_live.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/live/src/lib/company-sso.ts apps/api/plane/tests/company_sso/test_live.py apps/api/plane/app/views/page/live.py apps/api/plane/company_sso/routes.py apps/live/src/env.ts apps/live/src/lib/auth.ts apps/live/src/lib/auth-middleware.ts apps/live/src/services/user.service.ts apps/live/src/services/page/handler.ts apps/live/src/services/page/project-page.service.ts apps/live/src/services/page/core.service.ts apps/live/src/services/pdf-export/pdf-export.service.ts apps/live/src/controllers/collaboration.controller.ts apps/live/src/hocuspocus.ts apps/live/tests/company-sso.test.ts
git commit -m "feat(sso): bind Live and PDF authorization to each connection"
```

### Task 15: Cách ly bản nháp trên máy dùng chung

**Files:**

- Tạo `packages/editor/src/hooks/company-sso-cache.ts`.
- Sửa `packages/editor/src/hooks/use-yjs-setup.ts`, `packages/editor/src/contexts/collaboration-context.tsx`, `packages/editor/src/components/editors/document/collaborative-editor.tsx`, `apps/web/lib/company-sso/session.ts`, `packages/editor/src/types/editor.ts`, `apps/web/components/pages/editor/editor-body.tsx`.
- Kiểm thử `packages/editor/src/hooks/__tests__/use-yjs-setup.test.ts`.

**Interfaces:**

- Dùng `PageGrant từ API, canApply(start: number, current: number), resetSession(): void`.
- Cung cấp `cacheKey(userId: string, workspaceId: string, docId: string): string và disposeSession(): void`.

- [ ] **1. Viết kiểm thử trước.** Hai người cùng docId, một tab ngoại tuyến, chuyển tài khoản rồi kết nối lại. Kiểm tra DOM không hiện dữ liệu cũ, provider cũ bị hủy, cache chỉ theo docId không được đọc. Giữ các bài thử CE hiện tại.

```typescript
test("cache is isolated by user and workspace", () => {
  expect(cacheKey("a", "w", "d")).not.toBe(cacheKey("b", "w", "d"));
  expect(cacheKey("a", "w", "d")).not.toBe(cacheKey("a", "x", "d"));
  expect(cacheKey("a", "w", "d")).not.toBe("d");
});
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `pnpm --filter @plane/editor test src/hooks/__tests__/use-yjs-setup.test.ts`. Lỗi mong đợi do khóa cache chỉ có docId.

- [ ] **3. Thực hiện phần chính tại `packages/editor/src/hooks/company-sso-cache.ts` và nối các tệp đã liệt kê.** Chuyển danh tính Plane, workspace và tài liệu đã được xác nhận từ web vào editor. Dùng bộ ba mã hóa không va chạm. Chỉ mở IndexedDB sau khi xác minh lại phiên và quyền trang. Gọi disposeSession khi mất phiên hoặc đổi người, hủy provider và ngắt đồng bộ trước khi hiển thị lại. Không tự gửi bản nháp sang phiên khác. Giữ cơ chế cũ khi off.

- [ ] **4. Kiểm tra lại.** Chạy `pnpm --filter @plane/editor test src/hooks/__tests__/use-yjs-setup.test.ts`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- packages/editor/src/hooks/company-sso-cache.ts packages/editor/src/hooks/use-yjs-setup.ts packages/editor/src/contexts/collaboration-context.tsx packages/editor/src/components/editors/document/collaborative-editor.tsx apps/web/lib/company-sso/session.ts packages/editor/src/types/editor.ts apps/web/components/pages/editor/editor-body.tsx packages/editor/src/hooks/__tests__/use-yjs-setup.test.ts
git commit -m "feat(sso): isolate editor persistence across account changes"
```

### Task 16: Kiểm tra nâng cấp và khả năng quay lui

**Files:**

- Tạo `apps/api/plane/company_sso/management/commands/sso_preflight.py`, `apps/api/plane/company_sso/management/commands/sso_close_invitations.py`, `docs/superpowers/verification/microsoft-sso.md`.
- Sửa `apps/api/plane/company_sso/config.py`, `apps/api/plane/company_sso/apps.py`, `apps/live/src/env.ts`, `apps/proxy/Caddyfile.ce`.
- Kiểm thử `apps/api/plane/tests/company_sso/test_upgrade.py`.

**Interfaces:**

- Dùng `SSOConfig.from_env(env: Mapping[str, str]), classify(pattern: str, method: str, view: str, action: str | None), SessionRevoker.disable(identity_id: UUID, reason: str, actor: str)`.
- Cung cấp `preflight(expected_mode: str) -> list[str], lệnh sso_preflight --expected-mode required và sso_close_invitations --source legacy|sso`.

- [ ] **1. Viết kiểm thử trước.** Dùng MigrationExecutor trên DB thử từ db.0126_work_item_tree, có một thành viên dự án thiếu quyền workspace. Kiểm tra phát hiện trùng email chuẩn hóa, admin chưa liên kết, lời mời cũ, thiếu chế độ, route mới, tác vụ thiếu bằng chứng và không sửa dữ liệu khi xem trước.

```python
def test_upgrade_preserves_application_data():
    before = snapshot_ids_roles_tree_types()
    apply_sso_migrations()
    assert snapshot_ids_roles_tree_types() == before
    assert 'orphan_members' in preflight('required')
```

- [ ] **2. Xác nhận kiểm thử thất bại.** Chạy `sso_api_test plane/tests/company_sso/test_upgrade.py`. Lỗi mong đợi do chưa có preflight hoặc không phát hiện dữ liệu lỗi.

- [ ] **3. Thực hiện phần chính tại `apps/api/plane/company_sso/management/commands/sso_preflight.py` và nối các tệp đã liệt kê.** Công cụ báo mã lỗi và số lượng, trả mã thoát khác 0 khi còn lỗi. Lệnh đóng lời mời mặc định chỉ xem trước, ghi khi có --apply và xác nhận đúng tập đã xem dưới khóa, lưu vết nội bộ. Đối chiếu chế độ kỳ vọng từ cấu hình phát hành với API, worker, Live và proxy trước khi nhận lưu lượng. Không mở nếu thiếu bằng chứng ở bất cứ thành phần nào. Ghi quy trình và mẫu biên bản bên dưới trong tài liệu vận hành. Đo số phiên, nhóm lỗi, lỗi tải khóa, xung đột và thời gian đóng Live. Không dùng email hoặc ID cá nhân làm nhãn. Dừng nếu còn nội dung đã công bố trên Spaces hoặc tích hợp cần đường bị khóa, cho tới khi chủ hệ thống duyệt cách xử lý.

- [ ] **4. Kiểm tra lại.** Chạy `sso_api_test plane/tests/company_sso/test_upgrade.py`. Tất cả trường hợp phải đạt.

- [ ] **5. Ghi nhận thay đổi.**

```bash
git add -- apps/api/plane/company_sso/management/commands/sso_preflight.py apps/api/plane/company_sso/management/commands/sso_close_invitations.py docs/superpowers/verification/microsoft-sso.md apps/api/plane/company_sso/config.py apps/api/plane/company_sso/apps.py apps/live/src/env.ts apps/proxy/Caddyfile.ce apps/api/plane/tests/company_sso/test_upgrade.py
git commit -m "feat(sso): verify SSO upgrade paths and document restricted rollback"
```

## Đối chiếu nghiệm thu

| ID đặc tả | Việc            | Bằng chứng chính                                                                 |
| --------- | --------------- | -------------------------------------------------------------------------------- |
| 01        | 1, 3, 9, 16     | UPN khác email, hai tab, một tài khoản và liên kết.                              |
| 02        | 7–9, 11–13      | Tài khoản mới không có workspace, không tạo hoặc xem được dự án Public bằng URL. |
| 03        | 5, 6, 9, 10, 12 | Nhận một trong hai lời mời khi SMTP tắt, giữ đúng vai trò.                       |
| 04        | 5–9, 12         | Sai người, sai quyền, lời mời cũ, tranh chấp và revision thay đổi.               |
| 05        | 3, 4, 8, 9, 11  | Giữ ID quản trị, tách cookie, không kế thừa quyền theo địa chỉ.                  |
| 06        | 1, 8, 16        | JWT tổng hợp, luân chuyển khóa và chính sách Entra thật ở bước thử được duyệt.   |
| 07        | 4, 7, 9, 11, 14 | Thu hồi, đăng xuất, đình chỉ riêng workspace, thời gian đóng socket.             |
| 08        | 8, 9, 13, 14    | Kiểm tra trực tiếp cả đường được phép và bị cấm.                                 |
| 09        | 8, 13           | Spaces, API công khai, URL tệp còn hạn.                                          |
| 10        | 5–7             | Rời rồi được mời lại, không làm sống lại quyền dự án cũ.                         |
| 11        | 4, 10, 16       | Phiên, hàng đợi, SSH và dữ liệu sau quay lui.                                    |
| 12        | 2, 8, 16        | Đồ thị migration và phân loại route trên từng bản CE thử.                        |
| 13        | 11, 14, 15      | Hai tab, ngoại tuyến, bản nháp, PDF và ảnh riêng.                                |
| 14        | 4–7, 10         | Hạ quyền đồng thời với ghi, cấp quyền, gửi thư và thao tác quản trị cũ.          |

## Kiểm tra toàn nhánh trước khi xin duyệt mã

- [ ] Chạy các lệnh sau trên bản ứng viên. Chỉ ghi đạt khi mã thoát bằng 0. Kiểm tra quy trình migration của repo và thử lại đường đăng nhập gốc khi tắt SSO.

```bash
sso_api_test plane/tests/company_sso plane/tests/unit/views/test_routed_action_authorization.py
(cd apps/api && uv run python manage.py makemigrations --check --dry-run && uv run ruff check plane/company_sso plane/tests/company_sso)
sso_node_test apps/web/lib/company-sso/*.test.ts
pnpm --filter live test
pnpm --filter live build
pnpm --filter @plane/editor test src/hooks/__tests__/use-yjs-setup.test.ts
pnpm --filter web check:types
pnpm --filter web build
pnpm --filter=@plane/i18n sync:check
pnpm --filter=@plane/i18n check:hardcoded
git diff --check origin/preview...HEAD
```

- [ ] Dựng image CE của proxy, web, API, worker và Live trong mạng thử cô lập. Từ hai trình duyệt với hai danh tính thử, đi qua proxy và thử đủ 14 dòng. Ghi mã commit, phiên bản, chế độ, kết quả mong đợi, thực tế và thời gian đóng Live. Đánh dấu riêng các trường hợp chỉ chạy được với Entra thật. Không lưu cookie, JWT, ảnh dữ liệu nội bộ hay tệp HAR thô.
- [ ] Dùng bốn bối cảnh PostgreSQL của [ma trận nâng cấp](../specs/2026-12-17-microsoft-sso-review.md#3-nâng-cấp-và-quay-lui). Cài trống ở hai chế độ, nâng từ bản có cây công việc, thử ghép ứng viên CE với fork trong nhánh thử, chạy mã cũ trên schema mới rồi nâng trở lại. So sánh ID, quyền, cây, loại công việc, phiên và thao tác tạo, sửa, xóa lời mời gốc. Kiểm tra cả giao diện quản trị, đọc, ghi, Live, PDF và worker.
- [ ] Đối chiếu tên đầy đủ, nội dung và các nút cuối của migration, đặc biệt khi CE cũng rẽ từ db.0125. Chỉ thêm migration hợp nhất nếu hai nhánh tương thích. Dừng khi cùng tên khác nội dung, xung đột dữ liệu, route chưa phân loại hoặc không thể quay lui. Không dùng migrate --fake.
- [ ] Rà soát toàn nhánh, lập PR vào `preview` kèm kết quả từng nhóm và các bước chưa chạy. Chưa merge, chưa triển khai.

## Quy trình thử với hệ thống thật, cần phê duyệt riêng

Đây là nội dung cần ghi trong hướng dẫn vận hành ở việc 16. Không thực hiện các thay đổi môi trường trong PR mã nguồn.

1. **Trước khi thử** · Sau khi được duyệt bản phát hành và môi trường, xác nhận bản sao lưu có thể khôi phục, đường quản trị qua SSH và quyền truy cập phục hồi. Giữ nguyên SSH. Kiểm tra chế độ từng tiến trình, chạy preflight, rà hàng đợi, liên kết admin bằng hai UUID xác minh độc lập và xử lý riêng từng lỗi dữ liệu. Không tự sửa hàng loạt.
2. **Xác minh danh tính** · Trong phạm vi mạng thử đã được duyệt, xác nhận Access chỉ dùng Entra của đúng tổ chức. Include đúng miền, Require đồng thời nhà cung cấp và nhóm nhân viên. Kiểm tra cả nhân viên, khách, tài khoản dịch vụ, người ngoài nhóm, UPN khác email, OTP và sai ứng dụng. Xác minh JWT ứng dụng thực sự giữ đủ hai UUID đã ký trong custom và email do tổ chức quản lý. Chỉ ghi kết quả có hay thiếu. Nếu bị lược trường hoặc không chứng minh được nguồn, dừng, không dùng email thay thế.
3. **Mở thử có giới hạn** · Xác minh chế độ bắt buộc đã hoạt động trước khi xin phép mở rộng chính sách. Thử quản trị viên cũ, nhân viên mới, lời mời, email bật và tắt, thu hồi khi đang sửa trang, tải riêng và PDF. Kiểm tra dự án Public trước khi mời. Khi nhân viên nghỉ việc, khóa liên kết tại Plane, thu hồi phiên Access và quyền Microsoft. Chỉ khóa Microsoft không bảo đảm phiên hiện có hết ngay.
4. **Diễn tập quay lui** · Giới hạn riêng Plane về quản trị viên trước. Thu hồi phiên Access và Plane bị ảnh hưởng, đóng Live, đóng lời mời SSO đang chờ, dừng thư liên quan và xác nhận nhân viên không còn truy cập. Sau đó mới tắt SSO hoặc quay về mã cũ. Giữ hai bảng và lịch sử, kiểm tra SSH, quản trị, cây và loại công việc. Không tự khôi phục toàn bộ DB.
5. **Quyết định mở rộng** · Chỉ đề nghị mở cho toàn bộ nhân viên sau khi đủ bằng chứng và đã thử quay lui. Mỗi thay đổi quyền mạng và từng lần phát hành cần phê duyệt đúng phạm vi.
