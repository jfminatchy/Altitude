# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 8 : recherche plein texte des pages (4.7) et statistiques de consultation (4.12)."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max
from django.utils import timezone

from plane.db.models import Page, PageVersion, User

from plane_plus.wiki import access as wiki_access

from . import access
from .indexing import reindex_stale
from .models import PageSearchIndex, PageView
from .text import START, STOP, fallback_snippet, fold, headline_payload, highlight_parts, terms

SCOPES = ("all", "wiki", "projects")
MAX_LIMIT = 50
MAX_DAYS = 365
# Pages réindexées au plus à chaque recherche (le reste attend le rattrapage nocturne).
LAZY_REINDEX_LIMIT = 200


class PageSearchError(Exception):
    """Refus métier : 400 {"error": message}."""


class PageNotFound(Exception):
    """Page absente ou illisible : 404 (on ne confirme jamais qu'une page privée existe)."""


# --- Outils ------------------------------------------------------------------------------------


def _int(value, default, minimum, maximum, label):
    if value in (None, ""):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise PageSearchError(f"« {label} » doit être un nombre entier.") from None
    if number < minimum or number > maximum:
        raise PageSearchError(f"« {label} » doit être compris entre {minimum} et {maximum}.")
    return number


def user_today(user) -> date:
    """Le jour en cours dans le fuseau de la personne (réglage de son profil Plane)."""
    try:
        tz = ZoneInfo(user.user_timezone or "UTC")
    except Exception:  # noqa: BLE001 — fuseau inconnu : UTC
        tz = ZoneInfo("UTC")
    return timezone.now().astimezone(tz).date()


def user_payload(user):
    if user is None:
        return None
    return {
        "id": str(user.id),
        "display_name": user.display_name,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "avatar_url": getattr(user, "avatar_url", None) or "",
    }


def readable_page(user, workspace, page_id) -> Page:
    page = Page.objects.filter(pk=page_id, workspace=workspace).first()
    if page is None or wiki_access.page_access(user, page) is None:
        raise PageNotFound("Page introuvable.")
    return page


def project_info(page_ids, user, workspace_id):
    """Projets (lisibles par la personne) de chaque page : {page_id: [(project_id, identifier)]}."""
    mine = set(access.readable_project_ids(user, workspace_id).values_list("project_id", flat=True))
    info: dict = {}
    links = (
        wiki_access.active_project_links()
        .filter(page_id__in=page_ids)
        .values_list("page_id", "project_id", "project__identifier")
    )
    for page_id, project_id, identifier in links:
        if project_id in mine:
            info.setdefault(page_id, []).append((project_id, identifier))
    return info


def page_ref(page, projects, workspace_slug):
    """Une page dans une liste (recherche, statistiques) : de quoi l'afficher et l'ouvrir."""
    project_ids = [str(p) for p, _ in projects]
    identifiers = [i for _, i in projects]
    return {
        "id": str(page.id),
        "name": page.name,
        "is_wiki": bool(page.is_global) and not projects,
        "project_id": project_ids[0] if project_ids else None,
        "project_identifier": identifiers[0] if identifiers else None,
        "project_ids": project_ids,
        "project_identifiers": identifiers,
        # Mêmes clés que la recherche de Plane (Ctrl+K) pour réutiliser son affichage.
        "project__identifiers": identifiers,
        "workspace__slug": workspace_slug,
        "access": page.access,
        "archived_at": page.archived_at,
        "updated_at": page.updated_at,
        "owned_by_id": str(page.owned_by_id),
        "logo_props": page.logo_props,
    }


# --- 4.7 Recherche plein texte ----------------------------------------------------------------


def build_query(query_terms):
    """Requête PostgreSQL : chaque mot comme préfixe (« proc » trouve « procédure »), en `french`
    (racines) OU en `simple` sans accents. Les mots ne contiennent que lettres et chiffres."""
    french = SearchQuery(" & ".join(f"{t.lower()}:*" for t in query_terms), config="french", search_type="raw")
    simple = SearchQuery(" & ".join(f"{fold(t)}:*" for t in query_terms), config="simple", search_type="raw")
    return french, simple


def search_pages(user, workspace, params) -> dict:
    """Pages lisibles dont le titre ou le contenu correspond, de la plus pertinente à la moins.

    params : q (obligatoire), scope (all | wiki | projects), project_id, include_archived,
    limit (20, max 50), offset.
    """
    raw_query = (params.get("q") or params.get("search") or params.get("query") or "").strip()
    scope = params.get("scope") or "all"
    if scope not in SCOPES:
        raise PageSearchError(f"« scope » doit valoir {', '.join(SCOPES)}.")
    limit = _int(params.get("limit"), 20, 1, MAX_LIMIT, "limit")
    offset = _int(params.get("offset"), 0, 0, 100_000, "offset")
    include_archived = str(params.get("include_archived", "")).lower() in ("1", "true", "oui", "yes")
    project_id = params.get("project_id") or None
    result = {"query": raw_query, "count": 0, "limit": limit, "offset": offset, "results": []}

    query_terms = terms(raw_query)
    if not query_terms:
        return result
    if project_id is not None and not access.readable_project_ids(user, workspace.id).filter(project_id=project_id):
        raise PageNotFound("Projet introuvable.")

    reindex_stale(workspace.id, limit=LAZY_REINDEX_LIMIT)
    pages = access.readable_pages(user, workspace.id, scope=scope, project_id=project_id)
    if not include_archived:
        pages = pages.filter(archived_at__isnull=True)
    french, simple = build_query(query_terms)
    combined = french | simple
    matches = (
        PageSearchIndex.objects.filter(page_id__in=pages.values("id"), search_vector=combined)
        .annotate(rank=SearchRank(F("search_vector"), combined))
        .select_related("page")
        .order_by("-rank", "-page__updated_at")
    )
    result["count"] = matches.count()
    rows = list(
        matches.annotate(
            headline=SearchHeadline(
                "content",
                french,
                config="french",
                start_sel=START,
                stop_sel=STOP,
                max_words=30,
                min_words=12,
                max_fragments=2,
                fragment_delimiter=" … ",
            )
        )[offset : offset + limit]
    )
    projects = project_info([r.page_id for r in rows], user, workspace.id)
    for row in rows:
        raw = row.headline or ""
        if START not in raw:
            raw = fallback_snippet(row.content, query_terms)
        headline, headline_parts = headline_payload(raw)
        result["results"].append(
            {
                **page_ref(row.page, projects.get(row.page_id, []), workspace.slug),
                "rank": round(float(row.rank), 4),
                "headline": headline,
                "headline_parts": headline_parts,
                "name_parts": highlight_parts(row.page.name or "", query_terms),
            }
        )
    return result


# --- 4.12 Statistiques -------------------------------------------------------------------------


def record_view(user, page) -> dict:
    """Enregistre la consultation du jour (une par personne et par jour au plus)."""
    now = timezone.now()
    today = user_today(user)
    updated = PageView.objects.filter(page=page, user=user, date=today).update(last_viewed_at=now)
    if updated:
        return {"recorded": False, "date": today}
    try:
        with transaction.atomic():
            PageView.objects.create(
                page=page, user=user, workspace_id=page.workspace_id, date=today, viewed_at=now, last_viewed_at=now
            )
    except IntegrityError:  # deux onglets ouverts au même instant
        return {"recorded": False, "date": today}
    return {"recorded": True, "date": today}


def _days(params, key="days", default=30):
    return _int(params.get(key), default, 1, MAX_DAYS, key)


def _series(rows, since: date, until: date, key="date"):
    by_day = {row[key]: row for row in rows}
    out = []
    day = since
    while day <= until:
        row = by_day.get(day, {})
        out.append({"date": day, "views": row.get("views", 0), "readers": row.get("readers", 0)})
        day += timedelta(days=1)
    return out


def page_stats(user, workspace, page, params) -> dict:
    """Vues et lecteurs par jour, dernières consultations, contributeurs et modifications d'une page."""
    days = _days(params)
    until = user_today(user)
    since = until - timedelta(days=days - 1)
    views = PageView.objects.filter(page=page)
    period = views.filter(date__gte=since, date__lte=until)
    per_day = period.values("date").annotate(views=Count("id"), readers=Count("user", distinct=True))
    recent = views.select_related("user").order_by("-last_viewed_at")[:10]
    last_view = views.aggregate(last=Max("last_viewed_at"))["last"]

    versions = PageVersion.objects.filter(page=page)
    per_author = versions.values("owned_by").annotate(modifications=Count("id"), last_modified_at=Max("last_saved_at"))
    by_author = {row["owned_by"]: row for row in per_author}
    contributor_ids = set(by_author) | {page.owned_by_id}
    users = {u.id: u for u in User.objects.filter(id__in=contributor_ids)}
    contributors = []
    for uid in contributor_ids:
        row = by_author.get(uid, {})
        contributors.append(
            {
                "user": user_payload(users.get(uid)),
                "is_owner": uid == page.owned_by_id,
                "modifications": row.get("modifications", 0),
                "last_modified_at": row.get("last_modified_at"),
            }
        )
    contributors.sort(key=lambda c: (-c["modifications"], not c["is_owner"]))
    projects = project_info([page.id], user, workspace.id)
    return {
        "page": page_ref(page, projects.get(page.id, []), workspace.slug),
        "days": days,
        "since": since,
        "until": until,
        "created_at": page.created_at,
        "updated_at": page.updated_at,
        "owner": user_payload(page.owned_by),
        "total_views": views.count(),
        "total_readers": views.values("user").distinct().count(),
        "period_views": period.count(),
        "period_readers": period.values("user").distinct().count(),
        "last_viewed_at": last_view,
        "per_day": _series(per_day, since, until),
        "recent_views": [{"user": user_payload(v.user), "viewed_at": v.last_viewed_at} for v in recent],
        "modifications": versions.count(),
        "last_modified_at": versions.aggregate(last=Max("last_saved_at"))["last"],
        "contributors": contributors,
    }


def workspace_stats(user, workspace, params) -> dict:
    """Pages les plus lues et pages orphelines parmi les pages lisibles par la personne."""
    days = _days(params)
    orphan_days = _days(params, "orphan_days", 90)
    limit = _int(params.get("limit"), 10, 1, MAX_LIMIT, "limit")
    scope = params.get("scope") or "all"
    if scope not in SCOPES:
        raise PageSearchError(f"« scope » doit valoir {', '.join(SCOPES)}.")
    project_id = params.get("project_id") or None
    if project_id is not None and not access.readable_project_ids(user, workspace.id).filter(project_id=project_id):
        raise PageNotFound("Projet introuvable.")
    until = user_today(user)
    since = until - timedelta(days=days - 1)
    orphan_since = until - timedelta(days=orphan_days - 1)

    pages = access.readable_pages(user, workspace.id, scope=scope, project_id=project_id).filter(
        archived_at__isnull=True
    )
    page_ids = pages.values("id")
    period = PageView.objects.filter(page_id__in=page_ids, date__gte=since, date__lte=until)
    top = list(
        period.values("page_id")
        .annotate(views=Count("id"), readers=Count("user", distinct=True), last_viewed_at=Max("last_viewed_at"))
        .order_by("-views", "-readers", "-last_viewed_at")[:limit]
    )
    orphans_qs = (
        pages.annotate(last_view=Max("plus_views__last_viewed_at"))
        .exclude(plus_views__date__gte=orphan_since)
        .order_by(F("last_view").asc(nulls_first=True), "created_at")
    )
    orphan_count = orphans_qs.count()
    orphans = list(orphans_qs[:limit])

    wanted = [row["page_id"] for row in top] + [p.id for p in orphans]
    page_map = {p.id: p for p in Page.objects.filter(id__in=wanted)}
    projects = project_info(wanted, user, workspace.id)
    per_day = period.values("date").annotate(views=Count("id"), readers=Count("user", distinct=True))
    return {
        "days": days,
        "since": since,
        "until": until,
        "orphan_days": orphan_days,
        "page_count": pages.count(),
        "period_views": period.count(),
        "period_readers": period.values("user").distinct().count(),
        "per_day": _series(per_day, since, until),
        "most_read": [
            {
                **page_ref(page_map[row["page_id"]], projects.get(row["page_id"], []), workspace.slug),
                "views": row["views"],
                "readers": row["readers"],
                "last_viewed_at": row["last_viewed_at"],
            }
            for row in top
            if row["page_id"] in page_map
        ],
        "orphan_count": orphan_count,
        "orphans": [
            {
                **page_ref(page, projects.get(page.id, []), workspace.slug),
                "created_at": page.created_at,
                "last_viewed_at": page.last_view,
            }
            for page in orphans
        ],
    }
