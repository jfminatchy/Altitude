# SPDX-License-Identifier: AGPL-3.0-only
"""Règles métier du lot 10 : équipes (2.7), initiatives (1.19), versions (1.20), fonctionnalités de l'espace.

Les tableaux de bord (2.8) sont dans charts.py. Les vues restent minces : elles appellent ces fonctions,
qui lèvent PortfolioError (400, message en français) ou PortfolioNotFound (404).

Règle de visibilité commune : une personne ne voit les comptes de tâches que des projets dont elle est
membre actif (comme partout dans Plane) ; un projet rattaché à une équipe, une initiative ou une version
qu'elle ne voit pas reste invisible pour elle.
"""

import uuid
from datetime import date, timedelta

from django.apps import apps as django_apps
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.html import strip_tags

from plane.db.models import Cycle, Issue, Project, ProjectMember, User, WorkspaceMember
from plane.utils.content_validator import validate_html_content

from .models import (
    INITIATIVE_STATES,
    RELEASE_STATUSES,
    UPDATE_STATUSES,
    Initiative,
    InitiativeLabel,
    InitiativeProject,
    InitiativeUpdate,
    InitiativeWorkItem,
    Release,
    ReleaseComment,
    ReleaseLabel,
    ReleaseLink,
    ReleaseTag,
    ReleaseWorkItem,
    Teamspace,
    TeamspaceMember,
    TeamspaceProject,
    WorkspaceFeatures,
)

ADMIN, MEMBER, GUEST = 20, 15, 5
ISSUE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
OPEN_GROUPS = ("backlog", "unstarted", "started")
MAX_IDS = 100


class PortfolioError(Exception):
    """Action refusée : le message est renvoyé tel quel à l'utilisateur (400)."""


class PortfolioNotFound(PortfolioError):
    """Objet introuvable (404)."""


# --- Outils --------------------------------------------------------------------------------


def parse_date(value, label="La date"):
    """None, "" ou "AAAA-MM-JJ" (une date-heure ISO est tronquée au jour)."""
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise PortfolioError(f"{label} doit être au format AAAA-MM-JJ.") from None


def parse_uuid(value, label="Identifiant"):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        raise PortfolioError(f"{label} invalide : « {value} ».") from None


def text(data, key, label, required=True, max_length=255):
    value = data.get(key)
    value = "" if value is None else str(value).strip()
    if required and not value:
        raise PortfolioError(f"{label} ne peut pas être vide.")
    if max_length and len(value) > max_length:
        raise PortfolioError(f"{label} ne doit pas dépasser {max_length} caractères.")
    return value


def clean_html(value):
    if not value:
        return ""
    _, _, cleaned = validate_html_content(str(value))
    return cleaned if cleaned is not None else str(value)


def stripped(html):
    return strip_tags(html or "").strip()


def to_bool(value, label):
    if isinstance(value, bool):
        return value
    if str(value).lower() in ("true", "1", "oui"):
        return True
    if str(value).lower() in ("false", "0", "non"):
        return False
    raise PortfolioError(f"{label} doit valoir true ou false.")


def id_list(value, label="La liste d'identifiants"):
    """Liste d'UUID (liste JSON ou chaîne « a,b,c »), sans doublon, au plus 100."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",") if part.strip()]
    if not isinstance(value, list | tuple):
        raise PortfolioError(f"{label} doit être une liste d'identifiants.")
    if len(value) > MAX_IDS:
        raise PortfolioError(f"{label} : {MAX_IDS} identifiants au plus par appel.")
    ids = []
    for item in value:
        parsed = parse_uuid(item, label)
        if parsed not in ids:
            ids.append(parsed)
    return ids


def workspace_role(user, workspace_id):
    member = WorkspaceMember.objects.filter(workspace_id=workspace_id, member=user, is_active=True).first()
    return member.role if member else None


def is_workspace_admin(user, workspace_id):
    return workspace_role(user, workspace_id) == ADMIN


def visible_project_ids(user, workspace_id):
    """Projets (non archivés) dont la personne est membre actif."""
    return set(
        ProjectMember.objects.filter(
            workspace_id=workspace_id,
            member=user,
            is_active=True,
            project__archived_at__isnull=True,
            project__deleted_at__isnull=True,
        ).values_list("project_id", flat=True)
    )


def workspace_member_ids(workspace_id, ids, label="Membre"):
    ids = id_list(ids, label)
    found = set(
        WorkspaceMember.objects.filter(workspace_id=workspace_id, member_id__in=ids, is_active=True).values_list(
            "member_id", flat=True
        )
    )
    missing = [str(i) for i in ids if i not in found]
    if missing:
        raise PortfolioError(f"{label} : « {missing[0]} » n'est pas membre de l'espace.")
    return ids


def workspace_project_ids(workspace_id, ids, label="Projet"):
    ids = id_list(ids, label)
    found = set(Project.objects.filter(workspace_id=workspace_id, id__in=ids).values_list("id", flat=True))
    missing = [str(i) for i in ids if i not in found]
    if missing:
        raise PortfolioError(f"{label} : « {missing[0]} » n'existe pas dans cet espace.")
    return ids


def workspace_issue_ids(workspace_id, ids, label="Tâche"):
    ids = id_list(ids, label)
    found = set(Issue.issue_objects.filter(workspace_id=workspace_id, id__in=ids).values_list("id", flat=True))
    missing = [str(i) for i in ids if i not in found]
    if missing:
        raise PortfolioError(f"{label} : « {missing[0]} » n'existe pas dans cet espace.")
    return ids


def lead_of(workspace_id, data, key):
    """Responsable : None / "" efface ; sinon un membre de l'espace."""
    value = data.get(key)
    if value in (None, ""):
        return None
    return workspace_member_ids(workspace_id, [value], "Responsable")[0]


def with_percent(counts):
    total = sum(counts[g] for g in ISSUE_GROUPS)
    useful = total - counts["cancelled"]
    counts["total"] = total
    counts["percent"] = round(100 * counts["completed"] / useful) if useful else (100 if total else 0)
    return counts


def progress(issues):
    """Nombre de tâches par groupe d'état, total et pourcentage terminé (tâches annulées exclues)."""
    counts = dict.fromkeys(ISSUE_GROUPS, 0)
    for row in issues.order_by().values("state__group").annotate(n=Count("id", distinct=True)):
        if row["state__group"] in counts:
            counts[row["state__group"]] = row["n"]
    return with_percent(counts)


def project_rows(project_ids):
    """Résumé de projets : nom, identifiant, avancement."""
    projects = list(Project.objects.filter(id__in=project_ids).order_by("name"))
    counts = {p.id: dict.fromkeys(ISSUE_GROUPS, 0) for p in projects}
    rows = (
        Issue.issue_objects.filter(project_id__in=counts)
        .order_by()
        .values("project_id", "state__group")
        .annotate(n=Count("id"))
    )
    for row in rows:
        if row["state__group"] in ISSUE_GROUPS:
            counts[row["project_id"]][row["state__group"]] = row["n"]
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "identifier": p.identifier,
            "logo_props": p.logo_props or {},
            "progress": with_percent(counts[p.id]),
        }
        for p in projects
    ]


def overdue_q(today=None):
    today = today or timezone.now().date()
    return Q(target_date__lt=today) & Q(state__group__in=OPEN_GROUPS)


# --- Fonctionnalités de l'espace (SDK v1 : workspaces.get_features / update_features) -------

TOGGLES = ("teams", "initiatives", "releases", "dashboards")


def features_of(workspace):
    row, _ = WorkspaceFeatures.objects.get_or_create(workspace=workspace)
    return row


def features_payload(workspace):
    row = features_of(workspace)
    installed = django_apps.is_installed
    return {
        "teams": row.teams,
        "initiatives": row.initiatives,
        "releases": row.releases,
        "dashboards": row.dashboards,
        "customers": installed("plane_plus.customers"),
        "wiki": installed("plane_plus.wiki"),
        "project_grouping": installed("plane_plus.pilotage"),
        "pi": False,
        "work_item_types": False,
        "states_owned_by_workspace": False,
    }


def update_features(workspace, data):
    if not isinstance(data, dict):
        raise PortfolioError("Le corps doit être un objet JSON.")
    current = features_payload(workspace)
    row = features_of(workspace)
    for key, value in data.items():
        if key not in current:
            raise PortfolioError(f"Fonctionnalité inconnue : « {key} ».")
        flag = to_bool(value, key)
        if key in TOGGLES:
            setattr(row, key, flag)
        elif flag != current[key]:
            raise PortfolioError(f"« {key} » ne se règle pas ici : la fonctionnalité dépend des extensions activées.")
    row.save()
    return features_payload(workspace)


def require_feature(workspace, name, label):
    if not getattr(features_of(workspace), name):
        raise PortfolioNotFound(f"{label} : la fonctionnalité est désactivée dans cet espace.")


# --- 2.7 Équipes ----------------------------------------------------------------------------


def can_manage_team(user, team):
    return team.lead_id == user.id or is_workspace_admin(user, team.workspace_id)


def _unique_team_name(workspace_id, name, exclude=None):
    qs = Teamspace.objects.filter(workspace_id=workspace_id, name__iexact=name)
    if exclude:
        qs = qs.exclude(id=exclude)
    if qs.exists():
        raise PortfolioError(f"Une équipe s'appelle déjà « {name} ».")


def set_team_members(team, ids):
    ids = workspace_member_ids(team.workspace_id, ids)
    TeamspaceMember.objects.filter(teamspace=team).exclude(member_id__in=ids).delete()
    for member_id in ids:
        TeamspaceMember.objects.get_or_create(teamspace=team, member_id=member_id)


def set_team_projects(team, ids):
    ids = workspace_project_ids(team.workspace_id, ids)
    TeamspaceProject.objects.filter(teamspace=team).exclude(project_id__in=ids).delete()
    for project_id in ids:
        TeamspaceProject.objects.get_or_create(teamspace=team, project_id=project_id)


@transaction.atomic
def create_team(user, workspace, data):
    name = text(data, "name", "Le nom de l'équipe")
    _unique_team_name(workspace.id, name)
    team = Teamspace.objects.create(
        workspace=workspace,
        name=name,
        description_html=clean_html(data.get("description_html")),
        lead_id=lead_of(workspace.id, data, "lead_id" if "lead_id" in data else "lead") or user.id,
        logo_props=data.get("logo_props") or {},
        created_by=user,
    )
    members = data.get("member_ids")
    set_team_members(team, (members if members is not None else []) + [str(team.lead_id)])
    if data.get("project_ids") is not None:
        set_team_projects(team, data.get("project_ids"))
    return team


@transaction.atomic
def update_team(team, data):
    if "name" in data:
        team.name = text(data, "name", "Le nom de l'équipe")
        _unique_team_name(team.workspace_id, team.name, exclude=team.id)
    if "description_html" in data:
        team.description_html = clean_html(data.get("description_html"))
    for key in ("lead_id", "lead"):
        if key in data:
            team.lead_id = lead_of(team.workspace_id, data, key)
    if "logo_props" in data:
        team.logo_props = data.get("logo_props") or {}
    team.save()
    if data.get("member_ids") is not None:
        set_team_members(team, data["member_ids"])
    if data.get("project_ids") is not None:
        set_team_projects(team, data["project_ids"])
    if team.lead_id:
        TeamspaceMember.objects.get_or_create(teamspace=team, member_id=team.lead_id)
    return team


def team_bridge(team, kind, add=(), remove=()):
    """Ajoute / retire des membres ou projets ; renvoie (ajoutés, retirés)."""
    model, field, check = (
        (TeamspaceMember, "member_id", workspace_member_ids)
        if kind == "members"
        else (TeamspaceProject, "project_id", workspace_project_ids)
    )
    remove_ids = id_list(remove)
    add_ids = check(team.workspace_id, add) if add else []
    removed = []
    if remove_ids:
        existing = set(
            model.objects.filter(teamspace=team, **{f"{field}__in": remove_ids}).values_list(field, flat=True)
        )
        if kind == "members" and team.lead_id in existing:
            raise PortfolioError(
                "Le responsable de l'équipe ne peut pas en être retiré : changez d'abord de responsable."
            )
        model.objects.filter(teamspace=team, **{f"{field}__in": existing}).delete()
        removed = [str(i) for i in remove_ids if i in existing]
    added = []
    for item in add_ids:
        _, created = model.objects.get_or_create(teamspace=team, **{field: item})
        if created:
            added.append(str(item))
    return added, removed


def team_overview(user, team, today=None):
    """Page d'équipe : projets, cycles en cours, charge des membres, tâches de l'équipe."""
    today = today or timezone.now().date()
    now = timezone.now()
    visible = visible_project_ids(user, team.workspace_id)
    project_ids = [pid for pid in team.project_links.values_list("project_id", flat=True) if pid in visible]
    member_ids = list(team.memberships.values_list("member_id", flat=True))
    issues = Issue.issue_objects.filter(project_id__in=project_ids)

    cycles = []
    for cycle in (
        Cycle.objects.filter(
            project_id__in=project_ids, start_date__lte=now, end_date__gte=now, archived_at__isnull=True
        )
        .select_related("project")
        .order_by("end_date")
    ):
        cycle_issues = issues.filter(issue_cycle__cycle_id=cycle.id, issue_cycle__deleted_at__isnull=True)
        cycles.append(
            {
                "id": str(cycle.id),
                "name": cycle.name,
                "project_id": str(cycle.project_id),
                "project_name": cycle.project.name,
                "start_date": cycle.start_date.date().isoformat() if cycle.start_date else None,
                "end_date": cycle.end_date.date().isoformat() if cycle.end_date else None,
                "progress": progress(cycle_issues),
            }
        )

    assigned = issues.filter(issue_assignee__assignee_id__in=member_ids, issue_assignee__deleted_at__isnull=True)
    load = {mid: {"open": 0, "started": 0, "overdue": 0, "completed_30d": 0} for mid in member_ids}
    since = now - timedelta(days=30)
    rows = (
        assigned.order_by()
        .values("issue_assignee__assignee_id")
        .annotate(
            open=Count("id", filter=Q(state__group__in=OPEN_GROUPS), distinct=True),
            started=Count("id", filter=Q(state__group="started"), distinct=True),
            overdue=Count("id", filter=overdue_q(today), distinct=True),
            completed_30d=Count("id", filter=Q(state__group="completed", completed_at__gte=since), distinct=True),
        )
    )
    for row in rows:
        load[row["issue_assignee__assignee_id"]] = {k: row[k] for k in ("open", "started", "overdue", "completed_30d")}
    users = {u.id: u for u in User.objects.filter(id__in=member_ids)}
    workload = sorted(
        (
            {
                "member_id": str(mid),
                "display_name": users[mid].display_name if mid in users else "",
                "avatar_url": getattr(users.get(mid), "avatar_url", "") or "",
                **load[mid],
            }
            for mid in member_ids
            if mid in users
        ),
        key=lambda row: (-row["open"], row["display_name"].lower()),
    )

    open_items = (
        issues.filter(state__group__in=OPEN_GROUPS)
        .filter(Q(issue_assignee__assignee_id__in=member_ids, issue_assignee__deleted_at__isnull=True))
        .select_related("project", "state")
        .distinct()
        .order_by("target_date", "-priority", "sequence_id")[:50]
    )
    return {
        "teamspace_id": str(team.id),
        "projects": project_rows(project_ids),
        "progress": progress(issues),
        "cycles": cycles,
        "workload": workload,
        "work_items": [issue_row(issue, today) for issue in open_items],
        "overdue_count": issues.filter(overdue_q(today)).distinct().count(),
    }


def issue_row(issue, today=None):
    today = today or timezone.now().date()
    return {
        "id": str(issue.id),
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "project_identifier": issue.project.identifier,
        "state_name": issue.state.name if issue.state_id else None,
        "state_group": issue.state.group if issue.state_id else None,
        "state_color": issue.state.color if issue.state_id else None,
        "priority": issue.priority,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "is_overdue": bool(
            issue.target_date and issue.target_date < today and issue.state_id and issue.state.group in OPEN_GROUPS
        ),
    }


# --- 1.19 Initiatives -----------------------------------------------------------------------

STATES = {value for value, _ in INITIATIVE_STATES}


def _initiative_fields(workspace_id, data, initiative=None):
    fields = {}
    if initiative is None or "name" in data:
        fields["name"] = text(data, "name", "Le nom de l'initiative")
    if "description_html" in data:
        fields["description_html"] = clean_html(data.get("description_html"))
    elif "description" in data and data.get("description") is not None:
        fields["description_html"] = clean_html(f"<p>{data.get('description')}</p>")
    for key in ("start_date", "end_date"):
        if key in data:
            fields[key] = parse_date(data.get(key), "La date de début" if key == "start_date" else "La date de fin")
    if "state" in data and data.get("state") not in (None, ""):
        state = str(data["state"]).upper()
        if state not in STATES:
            raise PortfolioError(f"État d'initiative inconnu « {data['state']} » : {', '.join(sorted(STATES))}.")
        fields["state"] = state
    for key in ("lead_id", "lead"):
        if key in data:
            fields["lead_id"] = lead_of(workspace_id, data, key)
    if "logo_props" in data:
        fields["logo_props"] = data.get("logo_props") or {}
    start = fields.get("start_date", initiative.start_date if initiative else None)
    end = fields.get("end_date", initiative.end_date if initiative else None)
    if start and end and end < start:
        raise PortfolioError("La date de fin ne peut pas précéder la date de début.")
    return fields


@transaction.atomic
def create_initiative(user, workspace, data):
    fields = _initiative_fields(workspace.id, data)
    fields.setdefault("lead_id", user.id)
    initiative = Initiative.objects.create(workspace=workspace, created_by=user, **fields)
    if data.get("project_ids"):
        initiative_bridge(initiative, "projects", add=data["project_ids"])
    if data.get("label_ids"):
        initiative_bridge(initiative, "labels", add=data["label_ids"])
    return initiative


@transaction.atomic
def update_initiative(initiative, data):
    for key, value in _initiative_fields(initiative.workspace_id, data, initiative).items():
        setattr(initiative, key, value)
    initiative.save()
    if data.get("project_ids") is not None:
        wanted = workspace_project_ids(initiative.workspace_id, data["project_ids"])
        InitiativeProject.objects.filter(initiative=initiative).exclude(project_id__in=wanted).delete()
        initiative_bridge(initiative, "projects", add=[str(i) for i in wanted])
    if data.get("label_ids") is not None:
        initiative.labels.set(_initiative_labels(initiative.workspace_id, data["label_ids"]))
    return initiative


def _initiative_labels(workspace_id, ids):
    ids = id_list(ids, "Étiquette")
    labels = list(InitiativeLabel.objects.filter(workspace_id=workspace_id, id__in=ids))
    if len(labels) != len(ids):
        raise PortfolioError("Étiquette d'initiative introuvable dans cet espace.")
    return labels


def initiative_bridge(initiative, kind, add=(), remove=()):
    """Rattache / détache projets, tâches ou étiquettes ; renvoie (ajoutés, retirés)."""
    ws = initiative.workspace_id
    if kind == "labels":
        add_objs = _initiative_labels(ws, add) if add else []
        remove_ids = id_list(remove)
        current = set(initiative.labels.values_list("id", flat=True))
        removed = [str(i) for i in remove_ids if i in current]
        initiative.labels.remove(*[i for i in remove_ids if i in current])
        added = [str(label.id) for label in add_objs if label.id not in current]
        initiative.labels.add(*add_objs)
        return added, removed
    model, field, check = (
        (InitiativeProject, "project_id", workspace_project_ids)
        if kind == "projects"
        else (InitiativeWorkItem, "issue_id", workspace_issue_ids)
    )
    remove_ids = id_list(remove)
    add_ids = check(ws, add) if add else []
    existing = set(
        model.objects.filter(initiative=initiative, **{f"{field}__in": remove_ids}).values_list(field, flat=True)
    )
    model.objects.filter(initiative=initiative, **{f"{field}__in": existing}).delete()
    added = []
    for item in add_ids:
        _, created = model.objects.get_or_create(initiative=initiative, **{field: item})
        if created:
            added.append(str(item))
    return added, [str(i) for i in remove_ids if i in existing]


def initiative_issues(initiative, project_ids=None):
    """Tâches de l'initiative : celles de ses projets et celles rattachées directement."""
    projects = list(initiative.project_links.values_list("project_id", flat=True))
    if project_ids is not None:
        projects = [p for p in projects if p in project_ids]
    linked = Issue.issue_objects.filter(plus_portfolio_initiative_links_q(initiative))
    if project_ids is not None:
        linked = linked.filter(project_id__in=project_ids)
    return Issue.issue_objects.filter(Q(project_id__in=projects) | Q(id__in=linked.values("id")))


def plus_portfolio_initiative_links_q(initiative):
    return Q(id__in=InitiativeWorkItem.objects.filter(initiative=initiative).values("issue_id"))


def initiatives_progress(user, initiatives):
    """Avancement agrégé de chaque initiative, sur les projets visibles par la personne."""
    if not initiatives:
        return {}
    visible = visible_project_ids(user, initiatives[0].workspace_id)
    return {i.id: progress(initiative_issues(i, visible)) for i in initiatives}


def initiative_overview(user, initiative):
    visible = visible_project_ids(user, initiative.workspace_id)
    project_ids = [p for p in initiative.project_links.values_list("project_id", flat=True) if p in visible]
    direct = (
        Issue.issue_objects.filter(plus_portfolio_initiative_links_q(initiative), project_id__in=visible)
        .select_related("project", "state")
        .order_by("project__identifier", "sequence_id")
    )
    today = timezone.now().date()
    latest = initiative.updates.select_related("created_by").first()
    return {
        "initiative_id": str(initiative.id),
        "progress": progress(initiative_issues(initiative, visible)),
        "projects": project_rows(project_ids),
        "work_items": [issue_row(issue, today) for issue in direct[:200]],
        "health": latest.status if latest else None,
        "latest_update": update_payload(latest) if latest else None,
    }


UPDATE_VALUES = {value for value, _ in UPDATE_STATUSES}


def _update_fields(data, creating):
    fields = {}
    if creating or "status" in data:
        value = str(data.get("status") or "")
        if value not in UPDATE_VALUES:
            raise PortfolioError(
                "Statut inconnu : on_track (en bonne voie), at_risk (à risque) ou off_track (en retard)."
            )
        fields["status"] = value
    if creating or "description" in data:
        fields["description"] = text(data, "description", "Le texte de la mise à jour", max_length=10000)
    return fields


def create_initiative_update(user, initiative, data):
    return InitiativeUpdate.objects.create(initiative=initiative, created_by=user, **_update_fields(data, True))


def edit_initiative_update(user, update, data):
    if update.created_by_id != user.id:
        raise PortfolioError("Seul l'auteur d'une mise à jour peut la modifier.")
    for key, value in _update_fields(data, False).items():
        setattr(update, key, value)
    update.edited_at = timezone.now()
    update.save()
    return update


def update_payload(update):
    author = update.created_by
    return {
        "id": str(update.id),
        "initiative_id": str(update.initiative_id),
        "status": update.status,
        "description": update.description,
        "created_by_id": str(update.created_by_id) if update.created_by_id else None,
        "author_name": author.display_name if author else "",
        "created_at": update.created_at.isoformat(),
        "edited_at": update.edited_at.isoformat() if update.edited_at else None,
    }


def create_initiative_label(workspace, user, data):
    name = text(data, "name", "Le nom de l'étiquette")
    if InitiativeLabel.objects.filter(workspace=workspace, name__iexact=name).exists():
        raise PortfolioError(f"L'étiquette « {name} » existe déjà.")
    return InitiativeLabel.objects.create(
        workspace=workspace,
        name=name,
        color=text(data, "color", "La couleur", required=False, max_length=20) or "#6366f1",
        description=text(data, "description", "La description", required=False, max_length=2000),
        sort_order=_number(data.get("sort_order"), 65535),
        created_by=user,
    )


def update_label(label, data, model_label="L'étiquette"):
    if "name" in data:
        name = text(data, "name", "Le nom de l'étiquette")
        if type(label).objects.filter(workspace_id=label.workspace_id, name__iexact=name).exclude(id=label.id).exists():
            raise PortfolioError(f"{model_label} « {name} » existe déjà.")
        label.name = name
    if "color" in data:
        label.color = text(data, "color", "La couleur", required=False, max_length=20) or label.color
    if "description" in data and hasattr(label, "description"):
        label.description = text(data, "description", "La description", required=False, max_length=2000)
    if "sort_order" in data and data["sort_order"] is not None:
        label.sort_order = _number(data["sort_order"], label.sort_order, integer=isinstance(label, ReleaseLabel))
    label.save()
    return label


def _number(value, default, integer=False):
    if value in (None, ""):
        return default
    try:
        return int(value) if integer else float(value)
    except (TypeError, ValueError):
        raise PortfolioError("sort_order doit être un nombre.") from None


# --- 1.20 Versions --------------------------------------------------------------------------

RELEASE_VALUES = {value for value, _ in RELEASE_STATUSES}


def tag_lookup(workspace_id, value):
    """Une étiquette de version par son UUID ou par « version:<valeur> » (comme le SDK)."""
    value = str(value)
    if value.startswith("version:"):
        tag = ReleaseTag.objects.filter(workspace_id=workspace_id, version=value[len("version:") :]).first()
    else:
        try:
            tag = ReleaseTag.objects.filter(workspace_id=workspace_id, id=uuid.UUID(value)).first()
        except ValueError:
            tag = None
    if tag is None:
        raise PortfolioNotFound("Étiquette de version introuvable.")
    return tag


def _release_fields(workspace_id, data, release=None):
    fields = {}
    if release is None or "name" in data:
        fields["name"] = text(data, "name", "Le nom de la version")
    if "status" in data and data.get("status") not in (None, ""):
        if data["status"] not in RELEASE_VALUES:
            raise PortfolioError("Statut de version inconnu : unreleased, released ou cancelled.")
        fields["status"] = data["status"]
    if "description_html" in data:
        fields["description_html"] = clean_html(data.get("description_html"))
    if "description_json" in data:
        fields["description_json"] = data.get("description_json")
    for key, label in (("release_date", "La date de version"), ("target_date", "La date cible")):
        if key in data:
            fields[key] = parse_date(data.get(key), label)
    for key in ("is_latest", "is_prerelease"):
        if key in data and data[key] is not None:
            fields[key] = to_bool(data[key], key)
    for key in ("lead_id", "lead"):
        if key in data:
            fields["lead_id"] = lead_of(workspace_id, data, key)
    for key in ("tag_id", "tag"):
        if key in data:
            fields["tag_id"] = tag_lookup(workspace_id, data[key]).id if data[key] not in (None, "") else None
    for key in ("external_source", "external_id"):
        if key in data:
            fields[key] = data.get(key) or None
    return fields


def _apply_latest(release):
    if release.is_latest:
        Release.objects.filter(workspace_id=release.workspace_id, is_latest=True).exclude(id=release.id).update(
            is_latest=False
        )


@transaction.atomic
def create_release(user, workspace, data):
    fields = _release_fields(workspace.id, data)
    if fields.get("status") == "released" and not fields.get("release_date"):
        fields["release_date"] = timezone.now().date()
    try:
        with transaction.atomic():
            release = Release.objects.create(workspace=workspace, created_by=user, updated_by=user, **fields)
    except IntegrityError:
        raise PortfolioError("Une version porte déjà cette source et cet identifiant externes.") from None
    _apply_latest(release)
    if data.get("project_ids"):
        release.projects.set(workspace_project_ids(workspace.id, data["project_ids"]))
    if data.get("label_ids"):
        release_bridge(release, "labels", add=data["label_ids"])
    return release


@transaction.atomic
def update_release(user, release, data):
    fields = _release_fields(release.workspace_id, data, release)
    if fields.get("status") == "released" and release.status != "released" and not release.release_date:
        fields.setdefault("release_date", timezone.now().date())
    for key, value in fields.items():
        setattr(release, key, value)
    release.updated_by = user
    try:
        with transaction.atomic():
            release.save()
    except IntegrityError:
        raise PortfolioError("Une version porte déjà cette source et cet identifiant externes.") from None
    _apply_latest(release)
    if data.get("project_ids") is not None:
        release.projects.set(workspace_project_ids(release.workspace_id, data["project_ids"]))
    if data.get("label_ids") is not None:
        release.labels.set(_release_labels(release.workspace_id, data["label_ids"]))
    return release


def _release_labels(workspace_id, ids):
    ids = id_list(ids, "Étiquette")
    labels = list(ReleaseLabel.objects.filter(workspace_id=workspace_id, id__in=ids))
    if len(labels) != len(ids):
        raise PortfolioError("Étiquette de version introuvable dans cet espace.")
    return labels


def release_bridge(release, kind, add=(), remove=()):
    """Rattache / détache tâches ou étiquettes ; renvoie (ajoutés, retirés).

    Une tâche rattachée ajoute son projet aux projets de la version."""
    ws = release.workspace_id
    remove_ids = id_list(remove)
    if kind == "labels":
        add_objs = _release_labels(ws, add) if add else []
        current = set(release.labels.values_list("id", flat=True))
        release.labels.remove(*[i for i in remove_ids if i in current])
        release.labels.add(*add_objs)
        return [str(label.id) for label in add_objs if label.id not in current], [
            str(i) for i in remove_ids if i in current
        ]
    add_ids = workspace_issue_ids(ws, add) if add else []
    existing = set(
        ReleaseWorkItem.objects.filter(release=release, issue_id__in=remove_ids).values_list("issue_id", flat=True)
    )
    ReleaseWorkItem.objects.filter(release=release, issue_id__in=existing).delete()
    added = []
    for issue_id in add_ids:
        _, created = ReleaseWorkItem.objects.get_or_create(release=release, issue_id=issue_id)
        if created:
            added.append(str(issue_id))
    if add_ids:
        release.projects.add(*set(Issue.issue_objects.filter(id__in=add_ids).values_list("project_id", flat=True)))
    return added, [str(i) for i in remove_ids if i in existing]


def release_issues(release, project_ids=None):
    issues = Issue.issue_objects.filter(id__in=ReleaseWorkItem.objects.filter(release=release).values("issue_id"))
    return issues if project_ids is None else issues.filter(project_id__in=project_ids)


def releases_progress(user, releases):
    if not releases:
        return {}
    visible = visible_project_ids(user, releases[0].workspace_id)
    return {r.id: progress(release_issues(r, visible)) for r in releases}


def release_changes(user, release):
    """Liste de changements : tâches de la version visibles, groupées par état (terminées d'abord)."""
    visible = visible_project_ids(user, release.workspace_id)
    today = timezone.now().date()
    issues = (
        release_issues(release, visible)
        .select_related("project", "state")
        .prefetch_related("labels")
        .order_by("project__identifier", "sequence_id")
    )
    rows = []
    for issue in issues:
        row = issue_row(issue, today)
        row["labels"] = [label.name for label in issue.labels.all()]
        rows.append(row)
    return {
        "release_id": str(release.id),
        "progress": progress(release_issues(release, visible)),
        "projects": project_rows([p for p in release.projects.values_list("id", flat=True) if p in visible]),
        "work_items": rows,
    }


def generate_changelog(user, release):
    """Brouillon de notes de version : tâches terminées, par étiquette (« Autres » sans étiquette)."""
    changes = release_changes(user, release)
    done = [row for row in changes["work_items"] if row["state_group"] == "completed"]
    sections = {}
    for row in done:
        for label in row["labels"] or ["Autres changements"]:
            sections.setdefault(label, []).append(row)
    from html import escape

    parts = [f"<h2>{escape(release.name)}</h2>"]
    if not done:
        parts.append("<p>Aucune tâche terminée dans cette version pour l'instant.</p>")
    for label in sorted(sections, key=lambda name: (name == "Autres changements", name.lower())):
        parts.append(f"<h3>{escape(label)}</h3><ul>")
        parts += [
            f"<li>{escape(row['project_identifier'])}-{row['sequence_id']} : {escape(row['name'])}</li>"
            for row in sections[label]
        ]
        parts.append("</ul>")
    return "".join(parts)


def update_changelog(user, release, data):
    if "description_html" in data:
        release.changelog_html = clean_html(data.get("description_html"))
    if "description_json" in data:
        release.changelog_json = data.get("description_json")
    release.changelog_updated_at = timezone.now()
    release.updated_by = user
    release.save(update_fields=["changelog_html", "changelog_json", "changelog_updated_at", "updated_by", "updated_at"])
    return release


def create_tag(workspace, user, data):
    version = text(data, "version", "La version")
    if ReleaseTag.objects.filter(workspace=workspace, version=version).exists():
        raise PortfolioError(f"L'étiquette de version « {version} » existe déjà.")
    return ReleaseTag.objects.create(
        workspace=workspace,
        version=version,
        description=text(data, "description", "La description", required=False, max_length=5000),
        git_tag=text(data, "git_tag", "L'étiquette git", required=False),
        commit_hash=text(data, "commit_hash", "Le commit", required=False),
        created_by=user,
    )


def update_tag(tag, data):
    if "version" in data:
        version = text(data, "version", "La version")
        if ReleaseTag.objects.filter(workspace_id=tag.workspace_id, version=version).exclude(id=tag.id).exists():
            raise PortfolioError(f"L'étiquette de version « {version} » existe déjà.")
        tag.version = version
    for key, label in (("description", "La description"), ("git_tag", "L'étiquette git"), ("commit_hash", "Le commit")):
        if key in data:
            tag_value = text(data, key, label, required=False, max_length=5000 if key == "description" else 255)
            setattr(tag, key, tag_value)
    tag.save()
    return tag


def create_release_label(workspace, user, data):
    name = text(data, "name", "Le nom de l'étiquette")
    if ReleaseLabel.objects.filter(workspace=workspace, name__iexact=name).exists():
        raise PortfolioError(f"L'étiquette « {name} » existe déjà.")
    return ReleaseLabel.objects.create(
        workspace=workspace,
        name=name,
        color=text(data, "color", "La couleur", required=False, max_length=20) or "#0ea5e9",
        sort_order=_number(data.get("sort_order"), 65535, integer=True),
        created_by=user,
    )


def create_comment(user, release, data):
    html = clean_html(data.get("comment_html"))
    if not stripped(html):
        raise PortfolioError("Le commentaire ne peut pas être vide.")
    parent = None
    parent_id = data.get("parent_id", data.get("parent"))
    if parent_id:
        parent = ReleaseComment.objects.filter(release=release, id=parent_id_of(parent_id)).first()
        if parent is None:
            raise PortfolioError("Commentaire parent introuvable dans cette version.")
    return ReleaseComment.objects.create(
        release=release,
        comment_html=html,
        parent=parent,
        is_resolved=to_bool(data.get("is_resolved", False), "is_resolved"),
        created_by=user,
    )


def parent_id_of(value):
    return parse_uuid(value, "Commentaire parent")


def update_comment(user, comment, data):
    if "comment_html" in data:
        if comment.created_by_id != user.id:
            raise PortfolioError("Seul l'auteur d'un commentaire peut en changer le texte.")
        html = clean_html(data.get("comment_html"))
        if not stripped(html):
            raise PortfolioError("Le commentaire ne peut pas être vide.")
        comment.comment_html = html
        comment.edited_at = timezone.now()
    if "is_resolved" in data and data["is_resolved"] is not None:
        comment.is_resolved = to_bool(data["is_resolved"], "is_resolved")
    comment.save()
    return comment


def link_fields(data, creating):
    fields = {}
    if creating or "url" in data:
        url = text(data, "url", "L'adresse du lien", max_length=2000)
        if not url.startswith(("http://", "https://")):
            raise PortfolioError("L'adresse du lien doit commencer par http:// ou https://.")
        fields["url"] = url
    if "title" in data:
        fields["title"] = text(data, "title", "Le titre", required=False)
    if "metadata" in data:
        fields["metadata"] = data.get("metadata") or {}
    return fields


def create_link(user, release, data):
    return ReleaseLink.objects.create(release=release, created_by=user, **link_fields(data, True))


def can_delete(user, obj, workspace_id):
    return obj.created_by_id == user.id or is_workspace_admin(user, workspace_id)
