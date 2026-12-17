# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Browser-facing URLs never grant access to storage in required mode."""

from functools import wraps

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.views import View

from plane.db.models import DraftIssue, FileAsset, Issue, IssueComment, Page, Project, ProjectPage
from plane.settings.storage import S3Storage

from .errors import SSOError
from .guard import failure
from .lifecycle import require_member, require_personal_write, required
from .models import Identity
from .scopes import Scope, project_members, workspace_members

T = FileAsset.EntityTypeContext
BINDINGS = {
    T.PAGE_DESCRIPTION: "page_id",
    T.COMMENT_DESCRIPTION: "comment_id",
    T.ISSUE_DESCRIPTION: "issue_id",
    T.ISSUE_ATTACHMENT: "issue_id",
    T.DRAFT_ISSUE_ATTACHMENT: "draft_issue_id",
    T.DRAFT_ISSUE_DESCRIPTION: "draft_issue_id",
    T.PROJECT_COVER: "project_id",
}


def check(condition):
    if not condition:
        raise SSOError("ACCESS_DENIED", 403)


def _accessible_issues(actor):
    # A draft may already have attachments before it is published.
    return Issue.objects.using("default").filter(Q(is_draft=False) | Q(created_by_id=actor.user_id))


def _authorize(actor, asset, write):
    uid = actor.user_id
    owner = asset.created_by_id == uid
    kind = asset.entity_type
    if kind in (T.USER_AVATAR, T.USER_COVER) or (not kind and not asset.workspace_id):
        check(not asset.workspace_id and (asset.user_id or asset.created_by_id) == uid)
        if write:
            require_personal_write(actor)
        return
    check(asset.workspace_id and not asset.user_id)
    workspace = asset.workspace_id
    project = asset.project_id
    field = BINDINGS.get(kind)
    for relation in ("issue_id", "comment_id", "page_id", "draft_issue_id"):
        check(not getattr(asset, relation) or relation == field)

    # Derive the real project even for older editor rows with no project FK.
    issue = None
    page = None
    if asset.page_id:
        links = ProjectPage.objects.using("default").filter(
            page_id=asset.page_id, workspace_id=workspace, page__workspace_id=workspace, page__deleted_at=None
        )
        if project:
            links = links.filter(project_id=project)
        matches = list(links.select_related("page")[:2])
        check(len(matches) == 1)
        project = matches[0].project_id
        page = matches[0].page
    elif asset.issue_id or asset.comment_id:
        issue_id = asset.issue_id
        if asset.comment_id:
            comment = IssueComment.objects.using("default").filter(pk=asset.comment_id, workspace_id=workspace).first()
            check(comment and (not write or comment.actor_id == uid))
            issue_id = comment.issue_id
        issue = _accessible_issues(actor).filter(pk=issue_id, workspace_id=workspace).first()
        check(issue and project in (None, issue.project_id))
        check(not asset.comment_id or comment.project_id == issue.project_id)
        project = issue.project_id
    elif asset.draft_issue_id:
        draft = (
            DraftIssue.objects.using("default")
            .filter(pk=asset.draft_issue_id, workspace_id=workspace, created_by_id=uid)
            .first()
        )
        check(draft and (not draft.project_id or project in (None, draft.project_id)))
        project = draft.project_id or project
    elif kind != T.WORKSPACE_LOGO and not (kind == T.PROJECT_COVER and project):
        # Before a new page/issue exists, only the uploader may preview its images.
        check(owner and (field or not kind))
    require_member(actor, Scope(workspace, asset.workspace.slug, project))
    workspace_role = workspace_members(workspace).get(member_id=uid, is_active=True).role
    if kind == T.WORKSPACE_LOGO:
        check(not project and (not write or workspace_role == 20))
        return
    if not project:
        check(not write or workspace_role >= 15)
        return
    member = project_members(workspace, project).select_related("project").get(member_id=uid, is_active=True)
    guest = member.role == 5
    restricted = guest and not member.project.guest_view_all_features
    if page:
        check(
            page.owned_by_id == uid or (page.access == Page.PUBLIC_ACCESS and not restricted and not (write and guest))
        )
        check(not write or not (page.is_locked or page.archived_at))
    if issue:
        check(not restricted or issue.created_by_id == uid)
        check(not write or not guest or issue.created_by_id == uid)
    if write:
        if kind == T.PROJECT_COVER:
            check(20 in (workspace_role, member.role))
        elif kind == T.ISSUE_ATTACHMENT:
            check(owner or member.role == 20)
        elif not page and not issue:
            check(not guest)


def authorize_asset(actor: Identity, key: str, write: bool) -> FileAsset:
    try:
        asset = FileAsset.objects.using("default").select_related("workspace").get(asset=key)
    except (FileAsset.DoesNotExist, FileAsset.MultipleObjectsReturned):
        raise SSOError("NOT_FOUND", 404) from None
    check(not asset.is_deleted and not asset.is_archived and (write or asset.is_uploaded))
    _authorize(actor, asset, write)
    return asset


def _lookup(actor, kwargs, write):
    if "asset_key" in kwargs:
        key = kwargs["asset_key"]
        if "workspace_id" in kwargs:
            key = f"{kwargs['workspace_id']}/{key}"
    else:
        pk = kwargs.get("asset_id") or kwargs.get("pk")
        key = FileAsset.objects.using("default").filter(pk=pk).values_list("asset", flat=True).first()
    check(key)
    asset = authorize_asset(actor, key, write)
    check(not kwargs.get("slug") or (asset.workspace_id and asset.workspace.slug == kwargs["slug"]))
    for field in ("workspace_id", "project_id", "issue_id"):
        check(field not in kwargs or kwargs[field] == getattr(asset, field))
    return asset


@transaction.atomic
def _bind(actor, data, slug, project_id, entity_id):
    """Check each pending image against its destination before binding any of them."""
    ids = data.get("asset_ids")
    check(isinstance(ids, list) and ids and all(isinstance(pk, str) for pk in ids))
    assets = list(
        FileAsset.objects.using("default")
        .select_for_update(of=("self",))
        .filter(
            Q(project_id=None) | Q(project_id=project_id),
            workspace__slug=slug,
            pk__in=ids,
            created_by_id=actor.user_id,
            is_uploaded=True,
            is_deleted=False,
            is_archived=False,
        )
        .order_by("pk")
    )
    check(len(assets) == len(ids))
    for asset in assets:
        field = BINDINGS.get(asset.entity_type)
        check(field and asset.entity_type not in (T.ISSUE_ATTACHMENT, T.DRAFT_ISSUE_ATTACHMENT))
        check(getattr(asset, field) in (None, entity_id))
        if field == "project_id":
            check(entity_id == project_id)
        setattr(asset, field, entity_id)
        asset.project_id = project_id
        _authorize(actor, asset, True)
        FileAsset.objects.using("default").filter(pk=asset.pk).update(**{field: entity_id, "project_id": project_id})
        if field == "project_id":
            Project.objects.using("default").filter(pk=project_id).update(cover_image_asset_id=asset.pk)
    return HttpResponse(status=204)


def _stream(asset, attachment):
    storage = S3Storage()
    result = storage.s3_client.get_object(Bucket=storage.aws_storage_bucket_name, Key=asset.asset.name)
    attrs = asset.attributes if isinstance(asset.attributes, dict) else {}
    mime = attrs.get("type")
    inline = not attachment and isinstance(mime, str) and mime in settings.INLINE_SAFE_MIME_TYPES
    response = FileResponse(
        result["Body"],
        as_attachment=not inline,
        filename=str(attrs.get("name") or "file"),
        content_type=mime if inline else "application/octet-stream",
    )
    response["Content-Length"] = result["ContentLength"]
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


def asset_endpoint(handler):
    """Keep CE validation and entity updates. Gate each stage independently."""

    @wraps(handler)
    def wrapped(view, request, *args, **kwargs):
        if not required():
            return handler(view, request, *args, **kwargs)
        try:
            actor = request.sso_identity
            if request.method == "POST":
                check(isinstance(request.data, dict))
                if "entity_id" in kwargs:
                    return _bind(actor, request.data, **kwargs)
                # The web editor sends "" for images uploaded before creating the entity.
                if "slug" in kwargs and "issue_id" not in kwargs and not request.data.get("entity_identifier"):
                    check(request.content_type == "application/json")
                    request.data["entity_identifier"] = None
                size = request.data.get("size", settings.FILE_SIZE_LIMIT)
                if type(size) is not int or not 0 < size <= settings.FILE_SIZE_LIMIT:
                    raise SSOError("INVALID_REQUEST", 413)
                if "project_id" in kwargs:
                    check(request.data.get("entity_type") != T.PROJECT_COVER)
                with transaction.atomic():
                    if "slug" not in kwargs:
                        require_personal_write(actor, lock=True)
                    return handler(view, request, *args, **kwargs)
            if "issue_id" in kwargs and "pk" not in kwargs:
                check(
                    _accessible_issues(actor)
                    .filter(pk=kwargs["issue_id"], project_id=kwargs["project_id"], workspace__slug=kwargs["slug"])
                    .exists()
                )
                return handler(view, request, *args, **kwargs)
            write = request.method in ("DELETE", "PATCH")
            asset = _lookup(actor, kwargs, write)
            if not write:
                if "/check/" in request.resolver_match.route:
                    return handler(view, request, *args, **kwargs)
                return _stream(
                    asset, "/download/" in request.resolver_match.route or asset.entity_type == T.ISSUE_ATTACHMENT
                )
            if request.method == "PATCH":
                check(
                    asset.created_by_id == actor.user_id
                    and not asset.is_uploaded
                    and (asset.storage_metadata or {}).get("received") == asset.size
                )
                check(not request.data)
            if not asset.workspace_id:
                with transaction.atomic():
                    require_personal_write(actor, lock=True)
                    return handler(view, request, *args, **kwargs)
            return handler(view, request, *args, **kwargs)
        except SSOError as exc:
            return failure(exc, request)
        except (ClientError, BotoCoreError):
            return failure(SSOError("NOT_FOUND", 404), request)
        except (ValueError, ValidationError):
            return failure(SSOError("INVALID_REQUEST", 400), request)

    return wrapped


def upload_data(request, asset, storage_class):
    if required():
        authorize_asset(request.sso_identity, asset.asset.name, True)
        FileAsset.objects.using("default").filter(pk=asset.pk).update(storage_metadata={"pending": True})
        return {"url": f"/api/company-sso/v1/assets/{asset.pk}/", "fields": {}}
    return storage_class(request=request).generate_presigned_post(
        object_name=asset.asset.name, file_type=asset.attributes["type"], file_size=asset.size
    )


class UploadView(View):
    def post(self, request, asset_id):
        try:
            asset = _lookup(request.sso_identity, {"asset_id": asset_id}, True)
            check(asset.created_by_id == request.sso_identity.user_id and not asset.is_uploaded)
            body = request.FILES.get("file")
            if not body or not 0 < body.size <= min(asset.size, settings.FILE_SIZE_LIMIT):
                raise SSOError("INVALID_REQUEST", 413)
            storage = S3Storage()
            # Claim only tickets issued in required mode. A failed upload must
            # start again with a fresh key, even after an ambiguous S3 timeout.
            check(
                FileAsset.objects.using("default")
                .filter(pk=asset.pk, is_uploaded=False, storage_metadata={"pending": True})
                .update(storage_metadata={"uploading": True})
            )
            storage.s3_client.put_object(
                Bucket=storage.aws_storage_bucket_name,
                Key=asset.asset.name,
                Body=body,
                ContentType=asset.attributes["type"],
            )
            FileAsset.objects.using("default").filter(pk=asset.pk, is_uploaded=False).update(
                size=body.size, storage_metadata={"received": body.size}
            )
            return HttpResponse(status=204)
        except SSOError as exc:
            return failure(exc, request)
        except (ClientError, BotoCoreError):
            return failure(SSOError("ACCESS_DENIED", 403), request)
