# SPDX-License-Identifier: AGPL-3.0-only
"""Formats des réponses. Un même dictionnaire sert l'API v1 et l'API v2 du SDK plane-sdk 0.3.3 :
il porte les noms des deux (`lead` et `lead_id`, `tag` et `tag_id`, `description` objet et
`description_html`…), et les modèles pydantic du SDK acceptent les champs en trop (extra="allow").
"""

from .services import stripped


def _iso(value):
    return value.isoformat() if value else None


def _id(value):
    return str(value) if value else None


def _base(obj):
    return {
        "id": str(obj.id),
        "created_at": _iso(obj.created_at),
        "updated_at": _iso(obj.updated_at),
        "created_by": _id(obj.created_by_id),
        "created_by_id": _id(obj.created_by_id),
        "deleted_at": None,
    }


def features(row):
    return row


def teamspace(team):
    members = [str(m) for m in team.memberships.values_list("member_id", flat=True)]
    projects = [str(p) for p in team.project_links.values_list("project_id", flat=True)]
    return {
        **_base(team),
        "name": team.name,
        "description_html": team.description_html,
        "description_stripped": stripped(team.description_html),
        "description_json": None,
        "logo_props": team.logo_props or {},
        "lead": _id(team.lead_id),
        "lead_id": _id(team.lead_id),
        "member_ids": members,
        "project_ids": projects,
        "workspace": str(team.workspace_id),
    }


def initiative_label(label):
    return {
        **_base(label),
        "name": label.name,
        "color": label.color,
        "description": label.description,
        "sort_order": label.sort_order,
        "workspace": str(label.workspace_id),
    }


def initiative(obj, progress=None):
    row = {
        **_base(obj),
        "name": obj.name,
        "description": stripped(obj.description_html),
        "description_html": obj.description_html,
        "description_stripped": stripped(obj.description_html),
        "start_date": _iso(obj.start_date),
        "end_date": _iso(obj.end_date),
        "state": obj.state,
        "lead": _id(obj.lead_id),
        "lead_id": _id(obj.lead_id),
        "label_ids": [str(i) for i in obj.labels.values_list("id", flat=True)],
        "project_ids": [str(p) for p in obj.project_links.values_list("project_id", flat=True)],
        "work_item_ids": [str(i) for i in obj.work_item_links.values_list("issue_id", flat=True)],
        "logo_props": obj.logo_props or {},
        "archived_at": _iso(obj.archived_at),
        "workspace": str(obj.workspace_id),
    }
    if progress is not None:
        row["progress"] = progress
    return row


def dashboard(obj, user=None):
    shared = [str(u) for u in obj.shared_with.values_list("id", flat=True)]
    return {
        **_base(obj),
        "name": obj.name,
        "access": obj.access,
        "owned_by_id": _id(obj.owned_by_id),
        "project_ids": [str(p) for p in obj.projects.values_list("id", flat=True)],
        "teamspace_id": _id(obj.teamspace_id),
        "shared_member_ids": shared,
        "is_shared": bool(shared),
        "is_published": False,
        "filters": obj.filters or {},
        "pql_filters": obj.pql_filters or {},
        "logo_props": obj.logo_props or {},
        "archived_at": _iso(obj.archived_at),
        "updated_by_id": _id(obj.updated_by_id),
        "can_edit": bool(user and obj.owned_by_id == user.id),
    }


def widget(obj):
    return {
        **_base(obj),
        "dashboard_id": str(obj.dashboard_id),
        "name": obj.name,
        "chart_type": obj.chart_type,
        "chart_model": obj.chart_model,
        "config": {
            **(obj.config or {}),
            **{k: getattr(obj, k) for k in ("x_axis_property", "y_axis_metric", "group_by") if getattr(obj, k)},
        },
        "x_axis_property": obj.x_axis_property or "",
        "x_axis_date_grouping": obj.x_axis_date_grouping or "",
        "y_axis_metric": obj.y_axis_metric or "",
        "group_by": obj.group_by or "",
        "width": obj.width,
        "height": obj.height,
        "x_axis_coord": obj.x_axis_coord,
        "y_axis_coord": obj.y_axis_coord,
        "filters": obj.filters or {},
        "pql_filters": obj.pql_filters or {},
        "rich_filters": obj.rich_filters or {},
        "last_used_filter": obj.last_used_filter or "rich_filters",
        "updated_by_id": _id(obj.updated_by_id),
    }


def release_tag(tag):
    return {
        **_base(tag),
        "version": tag.version,
        "description": tag.description,
        "git_tag": tag.git_tag,
        "commit_hash": tag.commit_hash,
        "workspace": str(tag.workspace_id),
    }


def release_label(label):
    return {
        **_base(label),
        "name": label.name,
        "color": label.color,
        "sort_order": label.sort_order,
        "workspace": str(label.workspace_id),
    }


def release(obj, progress=None):
    row = {
        **_base(obj),
        "name": obj.name,
        "status": obj.status,
        "description": {"description_html": obj.description_html, "description_json": obj.description_json},
        "description_html": obj.description_html,
        "description_id": None,
        "release_date": _iso(obj.release_date),
        "target_date": _iso(obj.target_date),
        "is_latest": obj.is_latest,
        "is_prerelease": obj.is_prerelease,
        "lead": _id(obj.lead_id),
        "lead_id": _id(obj.lead_id),
        "tag": _id(obj.tag_id),
        "tag_id": _id(obj.tag_id),
        "tag_version": obj.tag.version if obj.tag_id else None,
        "label_ids": [str(i) for i in obj.labels.values_list("id", flat=True)],
        "project_ids": [str(p) for p in obj.projects.values_list("id", flat=True)],
        "work_item_count": obj.work_item_links.count(),
        "external_id": obj.external_id,
        "external_source": obj.external_source,
        "updated_by": _id(obj.updated_by_id),
        "workspace": str(obj.workspace_id),
        "logo_props": {},
    }
    if progress is not None:
        row["progress"] = progress
    return row


def changelog(obj):
    return {
        "id": str(obj.id),
        "release": str(obj.id),
        "release_id": str(obj.id),
        "changelog_id": None,
        "changelog": {"description_html": obj.changelog_html, "description_json": obj.changelog_json},
        "description_html": obj.changelog_html,
        "description_json": obj.changelog_json,
        "created_at": _iso(obj.created_at),
        "updated_at": _iso(obj.changelog_updated_at or obj.created_at),
        "created_by": _id(obj.created_by_id),
        "updated_by": _id(obj.updated_by_id),
        "workspace": str(obj.workspace_id),
    }


def release_comment(comment):
    author = comment.created_by
    return {
        **_base(comment),
        "release": str(comment.release_id),
        "release_id": str(comment.release_id),
        "comment": {"comment_html": comment.comment_html, "description_html": comment.comment_html},
        "comment_html": comment.comment_html,
        "comment_id": None,
        "is_resolved": comment.is_resolved,
        "is_hidden": False,
        "parent": _id(comment.parent_id),
        "parent_id": _id(comment.parent_id),
        "edited_at": _iso(comment.edited_at),
        "author_name": author.display_name if author else "",
        "workspace": str(comment.release.workspace_id),
    }


def release_link(link):
    return {
        **_base(link),
        "release": str(link.release_id),
        "release_id": str(link.release_id),
        "title": link.title,
        "url": link.url,
        "metadata": link.metadata or {},
        "workspace": str(link.release.workspace_id),
    }


def project_lite(project):
    """Format v1 Project du SDK (name et identifier obligatoires)."""
    return {
        "id": str(project.id),
        "name": project.name,
        "identifier": project.identifier,
        "description": project.description,
        "logo_props": project.logo_props or {},
        "network": project.network,
        "workspace": str(project.workspace_id),
        "project_lead": _id(project.project_lead_id),
        "created_at": _iso(project.created_at),
        "updated_at": _iso(project.updated_at),
    }


def work_item_lite(issue):
    """Format v1 WorkItem / ReleaseWorkItem du SDK."""
    return {
        "id": str(issue.id),
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project": str(issue.project_id),
        "project_id": str(issue.project_id),
        "state": _id(issue.state_id),
        "priority": issue.priority,
        "start_date": _iso(issue.start_date),
        "target_date": _iso(issue.target_date),
        "workspace": str(issue.workspace_id),
        "created_at": _iso(issue.created_at),
        "updated_at": _iso(issue.updated_at),
    }


def user_lite(user):
    return {
        "id": str(user.id),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "display_name": user.display_name,
        "avatar": user.avatar or "",
        "avatar_url": user.avatar_url or "",
    }
