# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/intake/ : réglages (front, API, MCP plus_project) et formulaire public (sans connexion)."""

from django.apps import apps
from django.http import HttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import IntakeIssue, Project

from plane_plus.core.api import PlusAPIView

from . import mail, public_page, services
from .models import IntakeEmailMessage, IntakeForm

PUBLIC_PREFIX = "/api/plus/intake/public/forms/"


def _error(message, code=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({"error": message, **extra}, status=code)


def _project(slug, project_id):
    return Project.objects.filter(workspace__slug=slug, id=project_id, archived_at__isnull=True).first()


def form_to_dict(form):
    return {
        "id": str(form.id),
        "project_id": str(form.project_id),
        "name": form.name,
        "description": form.description,
        "token": form.token,
        "public_path": f"{PUBLIC_PREFIX}{form.token}/",
        "is_active": form.is_active,
        "is_available": services.form_available(form),
        "ask_priority": form.ask_priority,
        "default_priority": form.default_priority,
        "fields": form.fields,
        "success_message": form.success_message,
        "submission_count": form.submission_count,
        "last_submission_at": form.last_submission_at.isoformat() if form.last_submission_at else None,
        "created_at": form.created_at.isoformat(),
        "updated_at": form.updated_at.isoformat(),
    }


def email_settings_to_dict(email_settings, with_log=True):
    project = email_settings.project
    data = {
        "project_id": str(project.id),
        "is_enabled": email_settings.is_enabled,
        "tag": email_settings.tag,
        "address": services.tagged_address(email_settings.tag) or None,
        "custom_address": email_settings.custom_address or None,
        "addresses": services.project_addresses(email_settings),
        "default_priority": email_settings.default_priority,
        "mailbox_configured": services.mailbox_configured(),
        "base_address": services.base_address() or None,
        "intake_enabled": services.intake_enabled(project),
    }
    if with_log:
        data["recent_messages"] = [
            {
                "id": str(m.id),
                "sender": m.sender,
                "subject": m.subject,
                "status": m.status,
                "status_label": m.get_status_display(),
                "reason": m.reason,
                "attachment_count": m.attachment_count,
                "work_item_id": str(m.intake_issue.issue_id) if m.intake_issue_id else None,
                "created_at": m.created_at.isoformat(),
            }
            for m in IntakeEmailMessage.objects.filter(project=project).select_related("intake_issue")[:20]
        ]
    return data


# --- Formulaires (réglages du projet) ------------------------------------------------------------


class FormsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        forms = IntakeForm.objects.filter(project_id=project_id, workspace__slug=slug).select_related("project")
        return Response([form_to_dict(f) for f in forms])

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            form = services.create_form(project, request.data, request.user)
        except services.IntakeError as exc:
            return _error(str(exc))
        return Response(form_to_dict(form), status=status.HTTP_201_CREATED)


class FormDetailEndpoint(PlusAPIView):
    def _get(self, slug, project_id, form_id):
        return (
            IntakeForm.objects.filter(workspace__slug=slug, project_id=project_id, id=form_id)
            .select_related("project")
            .first()
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, form_id):
        form = self._get(slug, project_id, form_id)
        return Response(form_to_dict(form)) if form else _error("Formulaire introuvable.", status.HTTP_404_NOT_FOUND)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, form_id):
        form = self._get(slug, project_id, form_id)
        if form is None:
            return _error("Formulaire introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            form = services.update_form(form, request.data, request.user)
        except services.IntakeError as exc:
            return _error(str(exc))
        return Response(form_to_dict(form))

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, form_id):
        form = self._get(slug, project_id, form_id)
        if form is None:
            return _error("Formulaire introuvable.", status.HTTP_404_NOT_FOUND)
        form.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Adresse e-mail (réglages du projet) ---------------------------------------------------------


class EmailSettingsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN])
    def get(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(email_settings_to_dict(services.email_settings_for(project, request.user)))

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        email_settings = services.email_settings_for(project, request.user)
        try:
            email_settings = services.update_email_settings(email_settings, request.data, request.user)
        except services.IntakeError as exc:
            return _error(str(exc))
        return Response(email_settings_to_dict(email_settings))


class EmailPollEndpoint(PlusAPIView):
    """Relève la boîte tout de suite (sinon : toutes les 2 minutes par la tâche planifiée)."""

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        try:
            summary = mail.poll_mailbox()
        except services.IntakeError as exc:
            return _error(str(exc))
        except Exception as exc:  # connexion IMAP refusée, réseau…
            return _error(f"Relève impossible : {exc}")
        return Response(summary)


# --- Demandeur d'une demande entrante ------------------------------------------------------------


class WorkItemRequesterEndpoint(PlusAPIView):
    """Origine d'une demande entrante : formulaire ou e-mail, demandeur, champs libres, clients rattachés."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        intake_issue = (
            IntakeIssue.objects.filter(project_id=project_id, workspace__slug=slug, issue_id=issue_id)
            .order_by("-created_at")
            .first()
        )
        if intake_issue is None:
            return _error("Cette tâche ne vient pas d'une demande entrante.", status.HTTP_404_NOT_FOUND)
        extra = intake_issue.extra or {}
        customers = []
        if apps.is_installed("plane_plus.customers"):  # application clients activée
            from plane_plus.customers.models import CustomerRequest

            customers = [
                {"id": str(r.customer_id), "name": r.customer.name, "request_id": str(r.id)}
                for r in CustomerRequest.objects.filter(intake_issue=intake_issue).select_related("customer")
            ]
        return Response(
            {
                "intake_issue_id": str(intake_issue.id),
                "source": intake_issue.source,
                "source_label": {"FORMS": "Formulaire", "EMAIL": "E-mail"}.get(intake_issue.source, "Application"),
                "source_email": intake_issue.source_email,
                "requester_name": extra.get("requester_name") or "",
                "form_name": extra.get("plus_form_name") or "",
                "fields": extra.get("fields") or [],
                "customers": customers,
            }
        )


# --- Formulaire public (sans connexion) ----------------------------------------------------------


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")


def _payload(request):
    """Une valeur par clé, que l'envoi soit un formulaire HTML ou du JSON."""
    return {key: request.data.get(key) for key in request.data}


def _public_form(token):
    return IntakeForm.objects.filter(token=token).select_related("project").first()


def _html(content, code=200):
    response = HttpResponse(content, status=code, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


class PublicFormView(APIView):
    """Page HTML du formulaire : GET l'affiche, POST (application/x-www-form-urlencoded) l'envoie."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []
    parser_classes = [FormParser, MultiPartParser]

    def get(self, request, token):
        form = _public_form(token)
        if form is None:
            return _html(public_page.unavailable_page("Ce formulaire n'existe pas."), 404)
        if not services.form_available(form):
            return _html(public_page.unavailable_page(), 410)
        return _html(public_page.form_page(form, services.form_ticket(form)))

    def post(self, request, token):
        form = _public_form(token)
        if form is None:
            return _html(public_page.unavailable_page("Ce formulaire n'existe pas."), 404)
        data = _payload(request)
        try:
            services.submit_form(form, data, client_ip(request))
        except services.RateLimited as exc:
            return _html(public_page.form_page(form, services.form_ticket(form), data, message=str(exc)), 429)
        except services.IntakeError as exc:
            if not services.form_available(form):
                return _html(public_page.unavailable_page(), 410)
            errors = getattr(exc, "fields", {})
            message = "" if errors else str(exc)
            return _html(public_page.form_page(form, services.form_ticket(form), data, errors, message), 400)
        return _html(public_page.success_page(form), 201)


class PublicFormSubmitView(APIView):
    """Même formulaire en JSON : GET renvoie sa définition et un ticket, POST l'envoie."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []
    parser_classes = [JSONParser, FormParser]

    def get(self, request, token):
        form = _public_form(token)
        if form is None or not services.form_available(form):
            return _error("Ce formulaire n'accepte pas de demandes.", status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "name": form.name,
                "project_name": form.project.name,
                "description": form.description,
                "ask_priority": form.ask_priority,
                "priorities": list(services.PRIORITIES),
                "fields": form.fields,
                "ticket": services.form_ticket(form),
                "honeypot": services.HONEYPOT,
            }
        )

    def post(self, request, token):
        form = _public_form(token)
        if form is None:
            return _error("Ce formulaire n'accepte pas de demandes.", status.HTTP_404_NOT_FOUND)
        try:
            services.submit_form(form, _payload(request), client_ip(request))
        except services.RateLimited as exc:
            return _error(str(exc), status.HTTP_429_TOO_MANY_REQUESTS)
        except services.IntakeError as exc:
            return _error(str(exc), fields=getattr(exc, "fields", {}))
        return Response(
            {"status": "received", "message": form.success_message or "Votre demande a bien été reçue."},
            status=status.HTTP_201_CREATED,
        )
