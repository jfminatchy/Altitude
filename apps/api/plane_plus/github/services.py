# SPDX-License-Identifier: AGPL-3.0-only
"""7.4 : dépôts reliés, traitement des webhooks GitHub (push, create, delete, pull_request), liens aux tâches.

Aucun appel sortant n'est nécessaire : tout arrive par le webhook. Le jeton facultatif ne sert qu'à
« Vérifier le dépôt ». Les tâches sont reconnues par leur identifiant (« WEB-12 », casse indifférente)
dans le message d'un commit, le nom d'une branche, le titre, la description ou la branche d'une PR.
"""

import hashlib
import hmac
import re
import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from plane.db.models import Issue, State

from plane_plus.events import flow
from plane_plus.events.bots import get_bot
from plane_plus.events.signals import issue_display, issue_identifier

from .models import GithubDelivery, GithubReference, GithubRepository

KEEP_DELIVERIES = 200
PR_ACTIONS = ("opened", "reopened", "edited", "synchronize", "ready_for_review", "converted_to_draft", "closed")
REPO_RE = re.compile(r"^(?:https?://[^/]+/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


class GithubError(Exception):
    """Refus métier, message en français."""


def normalize_repository(value) -> str:
    match = REPO_RE.match(str(value or "").strip())
    if not match:
        raise GithubError("Dépôt attendu sous la forme « propriétaire/nom » (ou son adresse GitHub).")
    return f"{match.group(1)}/{match.group(2)}".lower()


def _state(project, state_id):
    if state_id in (None, ""):
        return None
    state = State.objects.filter(project=project, id=state_id).first()
    if state is None:
        raise GithubError("Cet état n'appartient pas au projet.")
    return state


def hook_path(repo) -> str:
    return f"/api/plus/github/hooks/{repo.id}/"


def repository_data(repo) -> dict:
    return {
        "id": str(repo.id),
        "project_id": str(repo.project_id),
        "repository": repo.repository,
        "html_url": f"https://github.com/{repo.repository}" if "api.github.com" in repo.api_url else "",
        "webhook_path": hook_path(repo),
        "webhook_secret": repo.webhook_secret,
        "has_token": bool(repo.token),
        "api_url": repo.api_url,
        "merged_state_id": str(repo.merged_state_id) if repo.merged_state_id else None,
        "is_active": repo.is_active,
        "last_delivery_at": repo.last_delivery_at.isoformat() if repo.last_delivery_at else None,
        "reference_count": repo.references.count(),
        "created_at": repo.created_at.isoformat(),
    }


def _audit(repo, user, name, old=None, new=None):
    flow.emit(
        workspace_id=repo.workspace_id,
        project_id=repo.project_id,
        event_name=name,
        category="integration",
        target_type="github_repository",
        target_id=repo.id,
        target_display_name=repo.repository,
        old_value=old,
        new_value=new,
        actor=user,
    )


def _api_url(value):
    url = str(value or "").strip().rstrip("/") or "https://api.github.com"
    if not url.startswith("https://"):
        raise GithubError(
            "L'adresse de l'API GitHub doit commencer par https:// (GitHub Enterprise : https://<serveur>/api/v3)."
        )
    return url


def link_repository(project, user, data) -> GithubRepository:
    name = normalize_repository(data.get("repository"))
    if GithubRepository.objects.filter(project=project, repository=name).exists():
        raise GithubError(f"Le dépôt {name} est déjà relié à ce projet.")
    repo = GithubRepository.objects.create(
        workspace_id=project.workspace_id,
        project=project,
        repository=name,
        webhook_secret=secrets.token_hex(20),
        token=str(data.get("token") or "").strip(),
        api_url=_api_url(data.get("api_url")),
        merged_state=_state(project, data.get("merged_state_id")),
        created_by=user,
    )
    _audit(repo, user, "github.repository_linked", new={"repository": name})
    return repo


def update_repository(repo, user, data) -> GithubRepository:
    old, new = {}, {}
    if "merged_state_id" in data:
        state = _state(repo.project, data.get("merged_state_id"))
        if repo.merged_state_id != (state.id if state else None):
            old["merged_state_id"], new["merged_state_id"] = repo.merged_state_id, state.id if state else None
            repo.merged_state = state
    if "is_active" in data and bool(data["is_active"]) != repo.is_active:
        old["is_active"], new["is_active"] = repo.is_active, bool(data["is_active"])
        repo.is_active = bool(data["is_active"])
    if "token" in data:
        repo.token = str(data.get("token") or "").strip()
        new["token"] = "modifié" if repo.token else "retiré"
    if "api_url" in data:
        repo.api_url = _api_url(data.get("api_url"))
    if data.get("regenerate_secret"):
        repo.webhook_secret = secrets.token_hex(20)
        new["webhook_secret"] = "régénéré"
    repo.save()
    if new:
        _audit(repo, user, "github.repository_updated", old=old or None, new=new)
    return repo


def unlink_repository(repo, user):
    _audit(repo, user, "github.repository_unlinked", old={"repository": repo.repository})
    repo.delete()


def check_repository(repo) -> dict:
    """Vérifie le dépôt avec le jeton (seul appel sortant, facultatif)."""
    import requests

    from plane.utils.url_security import pinned_fetch

    if not repo.token:
        raise GithubError("Ajoutez un jeton d'accès pour vérifier le dépôt (le webhook fonctionne sans).")
    try:
        response = pinned_fetch(
            "GET",
            f"{repo.api_url}/repos/{repo.repository}",
            allowed_ips=getattr(settings, "WEBHOOK_ALLOWED_IPS", None),
            allowed_hosts=getattr(settings, "WEBHOOK_ALLOWED_HOSTS", None),
            headers={
                "Authorization": f"Bearer {repo.token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "plane-plus",
            },
            timeout=10,
        )
    except ValueError as exc:
        raise GithubError(f"Adresse de l'API refusée : {exc}") from None
    except requests.RequestException as exc:
        raise GithubError(f"GitHub injoignable : {exc.__class__.__name__}") from None
    if response.status_code == 404:
        return {"ok": False, "message": "Dépôt introuvable avec ce jeton (nom ou droits du jeton)."}
    if response.status_code in (401, 403):
        return {"ok": False, "message": "Jeton refusé par GitHub."}
    if response.status_code != 200:
        return {"ok": False, "message": f"GitHub a répondu {response.status_code}."}
    body = response.json()
    return {
        "ok": True,
        "message": "Dépôt accessible.",
        "full_name": body.get("full_name"),
        "private": body.get("private"),
        "default_branch": body.get("default_branch"),
    }


# --- Webhook entrant ---------------------------------------------------------------------


def signature_ok(secret: str, body: bytes, header: str) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def find_issues(project, *texts):
    """Tâches du projet citées dans les textes (identifiant du projet, casse indifférente)."""
    pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(project.identifier)}-(\d+)(?![0-9])", re.IGNORECASE)
    numbers = set()
    for text in texts:
        numbers.update(int(n) for n in pattern.findall(text or ""))
    if not numbers:
        return []
    return list(
        Issue.issue_objects.filter(project=project, sequence_id__in=numbers)
        .select_related("project")
        .order_by("sequence_id")
    )


def _emit(repo, issue, name, ref):
    flow.emit(
        workspace_id=repo.workspace_id,
        project_id=repo.project_id,
        event_name=name,
        category="integration",
        target_type="work_item",
        target_id=issue.id,
        target_display_name=issue_display(issue),
        new_value={"kind": ref.kind, "ref": ref.ref, "title": ref.title, "url": ref.url, "state": ref.state},
        metadata={
            "work_item_id": str(issue.id),
            "identifier": issue_identifier(issue),
            "repository": repo.repository,
            "author": ref.author,
        },
    )


def _upsert(repo, issue, kind, ref, **values):
    obj, created = GithubReference.objects.update_or_create(
        repository=repo, issue=issue, kind=kind, ref=str(ref)[:255], defaults=values
    )
    return obj, created


def _branch_url(payload, branch):
    base = (payload.get("repository") or {}).get("html_url") or ""
    return f"{base}/tree/{branch}" if base else ""


def _handle_push(repo, payload):
    linked = 0
    ref = payload.get("ref") or ""
    branch = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else ""
    for commit in payload.get("commits") or []:
        message = commit.get("message") or ""
        for issue in find_issues(repo.project, message):
            obj, created = _upsert(
                repo,
                issue,
                "commit",
                commit.get("id") or "",
                title=message.splitlines()[0][:500] if message else "",
                url=commit.get("url") or "",
                author=((commit.get("author") or {}).get("username") or (commit.get("author") or {}).get("name") or "")[
                    :255
                ],
                extra={"branch": branch, "timestamp": commit.get("timestamp")},
            )
            if created:
                linked += 1
                _emit(repo, issue, "github.commit_linked", obj)
    if branch and payload.get("created"):
        linked += _link_branch(repo, payload, branch)
    return linked


def _link_branch(repo, payload, branch):
    linked = 0
    sender = (payload.get("sender") or {}).get("login") or ""
    for issue in find_issues(repo.project, branch):
        obj, created = _upsert(
            repo, issue, "branch", branch, title=branch, url=_branch_url(payload, branch), author=sender, state="open"
        )
        if created:
            linked += 1
            _emit(repo, issue, "github.branch_linked", obj)
    return linked


def _handle_delete(repo, payload):
    if payload.get("ref_type") != "branch":
        return 0
    GithubReference.objects.filter(repository=repo, kind="branch", ref=payload.get("ref") or "").update(
        state="deleted", updated_at=timezone.now()
    )
    return 0


def _move_to_merged_state(repo, issues):
    """Passe les tâches dans l'état choisi, comme une modification faite dans Plane (par le robot GitHub)."""
    if repo.merged_state_id is None:
        return 0
    from crum import impersonate

    from plane_plus.bulk import services as bulk

    bot = get_bot(repo.workspace, "github")
    moved = 0
    with flow.acting(bot, source="system"), impersonate(bot):
        for issue in issues:
            current = bulk._load(repo.project, issue.id)
            if current is None or current.state_id == repo.merged_state_id:
                continue
            try:
                moved += bool(
                    bulk.update_issue(bot, current, bulk.Changes(set={"state_id": str(repo.merged_state_id)}))
                )
            except bulk.BulkError:
                continue
    return moved


def _handle_pull_request(repo, payload):
    action = payload.get("action") or ""
    pr = payload.get("pull_request") or {}
    number = str(pr.get("number") or payload.get("number") or "")
    if action not in PR_ACTIONS or not number:
        return 0, "Action de pull request non suivie."
    merged = bool(pr.get("merged"))
    state = "merged" if merged else (pr.get("state") or "open")
    head = (pr.get("head") or {}).get("ref") or ""
    cited = find_issues(repo.project, pr.get("title") or "", pr.get("body") or "", head)
    known = {
        r.issue_id: r.issue
        for r in GithubReference.objects.filter(repository=repo, kind="pull_request", ref=number).select_related(
            "issue", "issue__project"
        )
        if r.issue.deleted_at is None
    }
    issues = {i.id: i for i in [*cited, *known.values()]}
    linked = 0
    values = {
        "title": (pr.get("title") or "")[:500],
        "url": pr.get("html_url") or "",
        "state": state,
        "author": ((pr.get("user") or {}).get("login") or "")[:255],
        "extra": {
            "head": head,
            "base": (pr.get("base") or {}).get("ref") or "",
            "draft": bool(pr.get("draft")),
            "merged_at": pr.get("merged_at"),
        },
    }
    for issue in issues.values():
        obj, created = _upsert(repo, issue, "pull_request", number, **values)
        linked += created
        if action == "closed":
            _emit(repo, issue, "github.pull_request_merged" if merged else "github.pull_request_closed", obj)
        elif action in ("opened", "reopened") or created:
            _emit(repo, issue, "github.pull_request_opened", obj)
        elif action in ("edited", "synchronize", "ready_for_review", "converted_to_draft"):
            _emit(repo, issue, "github.pull_request_updated", obj)
    moved = _move_to_merged_state(repo, issues.values()) if action == "closed" and merged else 0
    message = f"PR #{number} : {len(issues)} tâche(s)"
    if moved:
        message += f", {moved} passée(s) à l'état choisi"
    return linked, message + "."


def process(repo, event, delivery_id, payload) -> GithubDelivery:
    """Traite un appel GitHub dont la signature a été vérifiée."""
    action = str((payload or {}).get("action") or "")[:50]
    if delivery_id and GithubDelivery.objects.filter(repository=repo, delivery_id=delivery_id).exists():
        return GithubDelivery(repository=repo, event=event, action=action, status="ignored", message="Déjà reçu.")
    status_, message, linked = "processed", "", 0
    full_name = ((payload or {}).get("repository") or {}).get("full_name") or ""
    try:
        with transaction.atomic():
            if not repo.is_active:
                status_, message = "ignored", "Liaison désactivée."
            elif full_name and full_name.lower() != repo.repository:
                status_, message = "ignored", f"Appel pour un autre dépôt ({full_name})."
            elif event == "ping":
                message = "Webhook relié."
            elif event == "push":
                linked = _handle_push(repo, payload)
                message = f"{len(payload.get('commits') or [])} commit(s) lu(s)."
            elif event == "create":
                if payload.get("ref_type") == "branch":
                    linked = _link_branch(repo, payload, payload.get("ref") or "")
                message = f"Création de {payload.get('ref_type')} « {payload.get('ref')} »."
            elif event == "delete":
                _handle_delete(repo, payload)
                message = f"Suppression de {payload.get('ref_type')} « {payload.get('ref')} »."
            elif event == "pull_request":
                linked, message = _handle_pull_request(repo, payload)
            else:
                status_, message = "ignored", f"Événement « {event} » non suivi."
    except Exception as exc:  # tracé dans le journal du dépôt, GitHub reçoit 200 pour ne pas réessayer en boucle
        import logging

        logging.getLogger("plane.plus.github").exception("Webhook GitHub %s", repo.id)
        status_, message = "error", f"Erreur pendant le traitement ({exc.__class__.__name__})."
    delivery = GithubDelivery.objects.create(
        repository=repo,
        delivery_id=(delivery_id or "")[:100],
        event=event[:50],
        action=action,
        status=status_,
        message=message,
        linked=linked,
    )
    GithubRepository.objects.filter(pk=repo.pk).update(last_delivery_at=timezone.now())
    stale = (
        GithubDelivery.objects.filter(repository=repo)
        .order_by("-received_at")
        .values_list("id", flat=True)[KEEP_DELIVERIES:]
    )
    GithubDelivery.objects.filter(id__in=list(stale)).delete()
    return delivery


def delivery_data(d) -> dict:
    return {
        "id": str(d.id),
        "delivery_id": d.delivery_id,
        "event": d.event,
        "action": d.action,
        "status": d.status,
        "message": d.message,
        "linked": d.linked,
        "received_at": d.received_at.isoformat() if d.received_at else None,
    }


def reference_data(r) -> dict:
    return {
        "id": str(r.id),
        "repository": r.repository.repository,
        "kind": r.kind,
        "ref": r.ref,
        "title": r.title,
        "url": r.url,
        "state": r.state,
        "author": r.author,
        "extra": r.extra,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


def issue_references(issue) -> list:
    rows = GithubReference.objects.filter(issue=issue).select_related("repository")
    order = {"pull_request": 0, "branch": 1, "commit": 2}
    data = sorted((reference_data(r) for r in rows), key=lambda r: r["updated_at"], reverse=True)
    return sorted(data, key=lambda r: order[r["kind"]])
