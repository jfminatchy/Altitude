# SPDX-License-Identifier: AGPL-3.0-only
"""Logique métier des demandes entrantes (formulaires et e-mail). Erreurs métier : IntakeError (400)."""

import json
import os
import re
import secrets
import time

from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape
from django.utils.text import slugify

from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import Intake, IntakeIssue, Issue, State, StateGroup
from plane.utils.content_validator import validate_html_content

from .models import IntakeEmailSettings, IntakeForm

PRIORITIES = IntakeForm.PRIORITIES
PRIORITY_LABELS = {"none": "Aucune", "low": "Basse", "medium": "Moyenne", "high": "Haute", "urgent": "Urgente"}
FIELD_TYPES = ("text", "textarea", "email", "number", "date", "select")
MAX_FIELDS = 10
MAX_DESCRIPTION = 20000
# Délai minimal entre l'affichage du formulaire et son envoi : un robot remplit en moins d'une seconde.
MIN_FILL_SECONDS = 2
TICKET_MAX_AGE = 24 * 3600
SIGNER_SALT = "plane_plus.intake.form"


class IntakeError(Exception):
    pass


class RateLimited(IntakeError):
    pass


def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def text_to_html(text):
    """Texte brut (e-mail, formulaire) -> paragraphes HTML échappés."""
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return "<p></p>"
    paragraphs = re.split(r"\n{2,}", text)
    return "".join(f"<p>{escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphs)


# --- Création d'une demande dans l'Intake de Plane -------------------------------------------------


def intake_enabled(project):
    return bool(project.intake_view) and project.archived_at is None and project.deleted_at is None


@transaction.atomic
def create_intake_request(
    project,
    *,
    name,
    description_html="<p></p>",
    priority="none",
    source,
    source_email=None,
    extra=None,
    actor=None,
):
    """Crée la tâche (état « Triage ») et la demande Intake, comme l'API v1 de Plane."""
    if not intake_enabled(project):
        raise IntakeError("Les demandes entrantes (Intake) sont désactivées pour ce projet.")
    name = (name or "").strip()[: Issue._meta.get_field("name").max_length] or "(sans titre)"
    if priority not in PRIORITIES:
        priority = "none"
    _, _, clean_html = validate_html_content(description_html or "<p></p>")
    intake = Intake.objects.filter(project=project).order_by("-is_default", "created_at").first()
    if intake is None:
        intake = Intake.objects.create(name=f"{project.name} Intake", project=project, is_default=True)
    triage = State.triage_objects.filter(project=project).first()
    if triage is None:
        triage = State.objects.create(
            name="Triage",
            group=StateGroup.TRIAGE.value,
            project=project,
            workspace_id=project.workspace_id,
            color="#4E5355",
            sequence=65000,
            default=False,
        )
    issue = Issue.objects.create(
        name=name,
        description_html=clean_html or "<p></p>",
        priority=priority,
        project=project,
        state=triage,
    )
    intake_issue = IntakeIssue.objects.create(
        intake=intake,
        project=project,
        issue=issue,
        source=source,
        source_email=source_email or None,
        extra=extra or {},
    )
    issue_activity.delay(
        type="issue.activity.created",
        requested_data=json.dumps({"name": name, "priority": priority}, cls=DjangoJSONEncoder),
        actor_id=str(actor.id) if actor else None,
        issue_id=str(issue.id),
        project_id=str(project.id),
        current_instance=None,
        epoch=int(timezone.now().timestamp()),
        intake=str(intake_issue.id),
    )
    return intake_issue


# --- Formulaires -------------------------------------------------------------------------------


def _clean_fields(fields):
    if fields in (None, ""):
        return []
    if not isinstance(fields, list):
        raise IntakeError("fields : une liste de champs {label, type, required, options}.")
    if len(fields) > MAX_FIELDS:
        raise IntakeError(f"{MAX_FIELDS} champs libres au plus.")
    cleaned, keys = [], set()
    for raw in fields:
        if not isinstance(raw, dict):
            raise IntakeError("fields : une liste de champs {label, type, required, options}.")
        label = str(raw.get("label") or "").strip()
        if not label:
            raise IntakeError("Chaque champ libre a un libellé.")
        kind = raw.get("type") or "text"
        if kind not in FIELD_TYPES:
            raise IntakeError(f"Type de champ inconnu « {kind} » : {', '.join(FIELD_TYPES)}.")
        key = slugify(raw.get("key") or label).replace("-", "_")[:40] or f"champ_{len(cleaned) + 1}"
        while key in keys:
            key += "_2"
        keys.add(key)
        field = {"key": key, "label": label[:120], "type": kind, "required": bool(raw.get("required", False))}
        if kind == "select":
            options = [str(o).strip() for o in (raw.get("options") or []) if str(o).strip()]
            if not options:
                raise IntakeError(f"Le champ « {label} » est une liste : donnez ses choix (options).")
            field["options"] = options[:30]
        cleaned.append(field)
    return cleaned


def _clean_form(data, partial):
    fields = {}
    if not partial or "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            raise IntakeError("Le nom du formulaire est obligatoire.")
        fields["name"] = name[:255]
    for key in ("description", "success_message"):
        if key in data:
            fields[key] = str(data[key] or "")[:5000]
    for key in ("is_active", "ask_priority"):
        if key in data and data[key] is not None:
            fields[key] = bool(data[key])
    if "default_priority" in data:
        if data["default_priority"] not in PRIORITIES:
            raise IntakeError(f"default_priority : {', '.join(PRIORITIES)}.")
        fields["default_priority"] = data["default_priority"]
    if "fields" in data:
        fields["fields"] = _clean_fields(data["fields"])
    return fields


def create_form(project, data, user):
    form = IntakeForm(workspace_id=project.workspace_id, project=project, created_by=user, updated_by=user)
    for key, value in _clean_form(data, partial=False).items():
        setattr(form, key, value)
    form.save()
    return form


def update_form(form, data, user):
    for key, value in _clean_form(data, partial=True).items():
        setattr(form, key, value)
    if data.get("regenerate_token"):
        form.token = secrets.token_urlsafe(16)
    form.updated_by = user
    form.save()
    return form


def forms_enabled():
    """Interrupteur général : PLANE_PLUS_INTAKE_FORMS_ENABLED=false coupe tous les formulaires publics."""
    return os.environ.get("PLANE_PLUS_INTAKE_FORMS_ENABLED", "true").strip().lower() not in ("0", "false", "no", "non")


def form_available(form):
    return forms_enabled() and form.is_active and intake_enabled(form.project)


def form_ticket(form):
    """Jeton signé remis avec le formulaire : prouve qu'il a été affiché, et quand."""
    return signing.dumps({"t": form.token, "at": int(time.time())}, salt=SIGNER_SALT, compress=True)


def check_ticket(form, ticket):
    try:
        data = signing.loads(ticket or "", salt=SIGNER_SALT, max_age=TICKET_MAX_AGE)
    except signing.BadSignature:
        raise IntakeError("Le formulaire a expiré : rechargez la page et envoyez-le à nouveau.") from None
    if data.get("t") != form.token:
        raise IntakeError("Le formulaire a expiré : rechargez la page et envoyez-le à nouveau.")
    return time.time() - data.get("at", 0) >= MIN_FILL_SECONDS


def rate_limit(form, ip):
    """Au plus N envois par heure et par adresse IP pour un formulaire (PLANE_PLUS_INTAKE_FORM_MAX_PER_HOUR)."""
    limit = env_int("PLANE_PLUS_INTAKE_FORM_MAX_PER_HOUR", 20)
    if limit <= 0:
        return
    key = f"plus_intake_form:{form.token}:{ip or 'inconnue'}"
    try:
        if cache.add(key, 1, timeout=3600):
            count = 1
        else:
            count = cache.incr(key)
    except Exception:  # cache indisponible : on ne bloque pas les demandes
        return
    if count > limit:
        raise RateLimited("Trop d'envois depuis cette adresse. Réessayez dans une heure.")


HONEYPOT = "site_web"


def _field_value(field, raw, errors):
    value = str(raw or "").strip()
    if not value:
        if field["required"]:
            errors[field["key"]] = f"« {field['label']} » est obligatoire."
        return ""
    kind = field["type"]
    if kind == "email":
        try:
            validate_email(value)
        except ValidationError:
            errors[field["key"]] = f"« {field['label']} » : adresse e-mail invalide."
    elif kind == "number":
        if not re.fullmatch(r"-?\d+([.,]\d+)?", value):
            errors[field["key"]] = f"« {field['label']} » : un nombre."
    elif kind == "date":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            errors[field["key"]] = f"« {field['label']} » : une date."
    elif kind == "select" and value not in field.get("options", []):
        errors[field["key"]] = f"« {field['label']} » : choix inconnu."
    return value[:2000]


def validate_submission(form, data):
    """Contrôle un envoi ; renvoie (valeurs nettoyées, erreurs par champ)."""
    errors = {}
    title = str(data.get("title") or "").strip()
    if not title:
        errors["title"] = "L'objet de la demande est obligatoire."
    elif len(title) > 255:
        errors["title"] = "L'objet tient en 255 caractères."
    email = str(data.get("email") or "").strip()
    if not email:
        errors["email"] = "Votre adresse e-mail est obligatoire."
    else:
        try:
            validate_email(email)
        except ValidationError:
            errors["email"] = "Adresse e-mail invalide."
    description = str(data.get("description") or "").strip()
    if len(description) > MAX_DESCRIPTION:
        errors["description"] = f"La description tient en {MAX_DESCRIPTION} caractères."
    priority = form.default_priority
    if form.ask_priority and data.get("priority"):
        if data["priority"] not in PRIORITIES:
            errors["priority"] = "Priorité inconnue."
        else:
            priority = data["priority"]
    values = {}
    for field in form.fields:
        values[field["key"]] = _field_value(field, data.get(field["key"]), errors)
    cleaned = {
        "title": title,
        "email": email.lower(),
        "name": str(data.get("name") or "").strip()[:255],
        "description": description,
        "priority": priority,
        "fields": values,
    }
    return cleaned, errors


def submission_html(form, cleaned):
    """Description de la tâche : le texte du demandeur, puis les informations du formulaire."""
    parts = [text_to_html(cleaned["description"])]
    rows = []
    requester = cleaned["email"] if not cleaned["name"] else f"{cleaned['name']} <{cleaned['email']}>"
    rows.append(("Demandeur", requester))
    for field in form.fields:
        value = cleaned["fields"].get(field["key"])
        if value:
            rows.append((field["label"], value))
    items = "".join(f"<li><strong>{escape(label)}</strong> : {escape(value)}</li>" for label, value in rows)
    parts.append(f"<p><strong>Formulaire « {escape(form.name)} »</strong></p><ul>{items}</ul>")
    return "".join(parts)


def submit_form(form, data, ip=None):
    """Envoi d'un formulaire public. Renvoie la demande créée, ou None pour un robot (champ piège rempli,
    envoi trop rapide) : on lui répond comme si tout allait bien. Lève IntakeError ou RateLimited."""
    if not form_available(form):
        raise IntakeError("Ce formulaire n'accepte plus de demandes.")
    rate_limit(form, ip)
    human = check_ticket(form, data.get("ticket"))
    if str(data.get(HONEYPOT) or "").strip() or not human:
        return None
    cleaned, errors = validate_submission(form, data)
    if errors:
        error = IntakeError(next(iter(errors.values())))
        error.fields = errors
        raise error
    extra = {
        "plus_form_id": str(form.id),
        "plus_form_name": form.name,
        "requester_name": cleaned["name"],
        "fields": [
            {"key": f["key"], "label": f["label"], "value": cleaned["fields"].get(f["key"], "")} for f in form.fields
        ],
    }
    intake_issue = create_intake_request(
        form.project,
        name=cleaned["title"],
        description_html=submission_html(form, cleaned),
        priority=cleaned["priority"],
        source="FORMS",
        source_email=cleaned["email"],
        extra=extra,
    )
    IntakeForm.objects.filter(id=form.id).update(
        submission_count=form.submission_count + 1, last_submission_at=timezone.now()
    )
    return intake_issue


# --- Adresse e-mail d'un projet ----------------------------------------------------------------


def base_address():
    """PLANE_PLUS_INTAKE_EMAIL_ADDRESS : l'adresse de la boîte relevée, ex. demandes@exemple.fr."""
    value = os.environ.get("PLANE_PLUS_INTAKE_EMAIL_ADDRESS", "").strip().lower()
    return value if "@" in value else ""


def mailbox_configured():
    return bool(os.environ.get("PLANE_PLUS_INTAKE_IMAP_HOST") and os.environ.get("PLANE_PLUS_INTAKE_IMAP_USER"))


def tagged_address(tag):
    base = base_address()
    if not base:
        return ""
    local, domain = base.split("@", 1)
    return f"{local}+{tag}@{domain}"


def project_addresses(email_settings):
    addresses = [a for a in (tagged_address(email_settings.tag), email_settings.custom_address.lower()) if a]
    return addresses


def email_settings_for(project, user=None):
    existing = IntakeEmailSettings.objects.filter(project=project).first()
    if existing:
        return existing
    prefix = slugify(project.identifier).lower()[:20] or "projet"
    tag = f"{prefix}-{secrets.token_hex(3)}"
    while IntakeEmailSettings.objects.filter(tag=tag).exists():
        tag = f"{prefix}-{secrets.token_hex(3)}"
    return IntakeEmailSettings.objects.create(
        workspace_id=project.workspace_id, project=project, tag=tag, created_by=user, updated_by=user
    )


def update_email_settings(email_settings, data, user):
    if "is_enabled" in data and data["is_enabled"] is not None:
        email_settings.is_enabled = bool(data["is_enabled"])
    if "custom_address" in data:
        address = str(data["custom_address"] or "").strip().lower()
        if address:
            try:
                validate_email(address)
            except ValidationError:
                raise IntakeError(f"« {address} » n'est pas une adresse e-mail valide.") from None
            clash = IntakeEmailSettings.objects.filter(custom_address=address).exclude(id=email_settings.id)
            if clash.exists() or address == base_address():
                raise IntakeError(f"L'adresse « {address} » est déjà utilisée.")
        email_settings.custom_address = address
    if "default_priority" in data:
        if data["default_priority"] not in PRIORITIES:
            raise IntakeError(f"default_priority : {', '.join(PRIORITIES)}.")
        email_settings.default_priority = data["default_priority"]
    if data.get("regenerate_tag"):
        prefix = email_settings.tag.rsplit("-", 1)[0]
        email_settings.tag = f"{prefix}-{secrets.token_hex(3)}"
    email_settings.updated_by = user
    email_settings.save()
    return email_settings
