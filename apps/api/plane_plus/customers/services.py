# SPDX-License-Identifier: AGPL-3.0-only
"""Logique métier des clients (5.4). Les vues ne font qu'appeler ces fonctions.

Erreurs métier : CustomerError, message en français rendu tel quel (400).
"""

import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils.html import strip_tags
from django.utils.text import slugify

from plane.db.models import Issue, ProjectMember, WorkspaceMember
from plane.utils.content_validator import validate_html_content

from .models import (
    Customer,
    CustomerProperty,
    CustomerPropertyOption,
    CustomerPropertyValue,
    CustomerRequest,
    CustomerWorkItem,
)

MAX_LINKS = 100

# Messageries grand public : une adresse @gmail.com ne désigne pas un client.
PUBLIC_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.fr",
    "hotmail.com",
    "hotmail.fr",
    "outlook.com",
    "outlook.fr",
    "live.com",
    "live.fr",
    "msn.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "gmx.com",
    "gmx.fr",
    "protonmail.com",
    "proton.me",
    "orange.fr",
    "wanadoo.fr",
    "free.fr",
    "sfr.fr",
    "laposte.net",
    "bbox.fr",
    "neuf.fr",
    "yandex.com",
}

DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")

TEXT_FIELDS = {
    "name": 255,
    "email": 255,
    "website_url": 800,
    "domain": 255,
    "stage": 50,
    "contract_status": 50,
    "revenue": 100,
    "contact_name": 255,
    "phone": 50,
}
NULLABLE_TEXT = ("external_source", "external_id")


class CustomerError(Exception):
    pass


# --- Domaines de messagerie -------------------------------------------------------------------


def normalize_domain(value):
    """« https://www.Acme.fr/contact » ou « @acme.fr » -> « acme.fr » ; None si ce n'est pas un domaine."""
    if not value:
        return None
    value = str(value).strip().lower()
    if "@" in value:
        value = value.rsplit("@", 1)[1]
    if "//" in value:
        value = urlparse(value).hostname or ""
    value = value.split("/")[0].split(":")[0].strip(".")
    if value.startswith("www."):
        value = value[4:]
    return value if DOMAIN_RE.match(value) else None


def email_domain(email):
    if not email or "@" not in str(email):
        return None
    return normalize_domain(str(email).rsplit("@", 1)[1])


def customer_domains(customer):
    """Domaines du client : ceux saisis, plus ceux de son e-mail et de son site (hors messageries publiques)."""
    domains = {d for d in (normalize_domain(v) for v in customer.email_domains or []) if d}
    for derived in (email_domain(customer.email), normalize_domain(customer.website_url)):
        if derived and derived not in PUBLIC_EMAIL_DOMAINS:
            domains.add(derived)
    return domains


def _clean_domains(values):
    if values in (None, ""):
        return []
    if isinstance(values, str):
        values = [v for v in re.split(r"[,;\s]+", values) if v]
    if not isinstance(values, list):
        raise CustomerError('email_domains : une liste de domaines, par exemple ["acme.fr"].')
    cleaned = []
    for raw in values:
        domain = normalize_domain(raw)
        if not domain:
            raise CustomerError(f"« {raw} » n'est pas un nom de domaine valide.")
        if domain in PUBLIC_EMAIL_DOMAINS:
            raise CustomerError(f"« {domain} » est une messagerie grand public : elle ne peut pas désigner un client.")
        if domain not in cleaned:
            cleaned.append(domain)
    return cleaned


def customers_for_email(workspace_id, email):
    """Clients dont un domaine correspond à l'adresse (domaine exact ou sous-domaine)."""
    domain = email_domain(email)
    if not domain or domain in PUBLIC_EMAIL_DOMAINS:
        return []
    matches = []
    for customer in Customer.objects.filter(workspace_id=workspace_id, archived_at__isnull=True):
        for candidate in customer_domains(customer):
            if domain == candidate or domain.endswith("." + candidate):
                matches.append(customer)
                break
    return matches


# --- Clients ----------------------------------------------------------------------------------


def _clean_customer(data, partial):
    fields = {}
    for key, limit in TEXT_FIELDS.items():
        if key in data:
            value = "" if data[key] is None else str(data[key]).strip()
            if len(value) > limit:
                raise CustomerError(f"{key} : {limit} caractères au plus.")
            fields[key] = value
    for key in NULLABLE_TEXT:
        if key in data:
            fields[key] = (str(data[key]).strip() or None) if data[key] is not None else None
    if not partial or "name" in data:
        if not fields.get("name"):
            raise CustomerError("Le nom du client est obligatoire.")
    if fields.get("email"):
        try:
            validate_email(fields["email"])
        except ValidationError:
            raise CustomerError(f"« {fields['email']} » n'est pas une adresse e-mail valide.") from None
    if fields.get("website_url"):
        url = fields["website_url"]
        if "//" not in url:
            url = "https://" + url
        try:
            URLValidator()(url)
        except ValidationError:
            raise CustomerError(f"« {fields['website_url']} » n'est pas une adresse de site valide.") from None
        fields["website_url"] = url
    if "employees" in data:
        value = data["employees"]
        if value in (None, ""):
            fields["employees"] = None
        else:
            try:
                fields["employees"] = int(value)
            except (TypeError, ValueError):
                raise CustomerError("employees : un nombre entier.") from None
            if fields["employees"] < 0:
                raise CustomerError("employees : un nombre positif.")
    if "description_html" in data:
        html = data["description_html"] or ""
        _, _, clean = validate_html_content(html) if html else (True, None, "")
        fields["description_html"] = clean or ""
        fields["description_stripped"] = strip_tags(fields["description_html"]).strip()
    if "logo_props" in data and isinstance(data["logo_props"], dict):
        fields["logo_props"] = data["logo_props"]
    if "email_domains" in data:
        fields["email_domains"] = _clean_domains(data["email_domains"])
    return fields


def upsert_customer(workspace, data, user):
    """Création au format du SDK : met à jour le client qui correspond (référence externe, sinon nom)."""
    fields = _clean_customer(data, partial=False)
    existing = None
    if fields.get("external_source") and fields.get("external_id"):
        existing = Customer.objects.filter(
            workspace=workspace, external_source=fields["external_source"], external_id=fields["external_id"]
        ).first()
    if existing is None:
        existing = Customer.objects.filter(workspace=workspace, name__iexact=fields["name"]).first()
    if existing is not None:
        return _save(existing, fields, user), False
    customer = Customer(workspace=workspace, created_by=user, updated_by=user)
    return _save(customer, fields, user), True


def update_customer(customer, data, user):
    return _save(customer, _clean_customer(data, partial=True), user)


def _save(customer, fields, user):
    for key, value in fields.items():
        setattr(customer, key, value)
    customer.updated_by = user
    try:
        with transaction.atomic():
            customer.save()
    except IntegrityError:
        raise CustomerError("Un autre client a déjà cette référence externe (external_source, external_id).") from None
    return customer


def annotate_counts(queryset):
    return queryset.annotate(
        customer_request_count=Count("requests", distinct=True),
        work_item_count=Count(
            "work_item_links__issue",
            filter=Q(work_item_links__issue__deleted_at__isnull=True),
            distinct=True,
        ),
    )


def search_customers(queryset, query):
    if not query:
        return queryset
    return queryset.filter(
        Q(name__icontains=query)
        | Q(email__icontains=query)
        | Q(contact_name__icontains=query)
        | Q(domain__icontains=query)
        | Q(email_domains__icontains=query)
    )


# --- Tâches liées ----------------------------------------------------------------------------


def member_project_ids(workspace_id, user):
    return ProjectMember.objects.filter(
        workspace_id=workspace_id, member=user, is_active=True, project__archived_at__isnull=True
    ).values("project_id")


def visible_issues(workspace_id, user):
    """Tâches des projets dont l'utilisateur est membre (comme partout dans Plane).

    Les demandes encore dans la réception (état « Triage ») en font partie : c'est ce qu'on rattache à un
    client. Issue.issue_objects les exclurait ; on écarte seulement brouillons et archives.
    """
    return Issue.objects.filter(
        workspace_id=workspace_id,
        project_id__in=member_project_ids(workspace_id, user),
        is_draft=False,
        archived_at__isnull=True,
    )


def _parse_ids(values, what):
    if not isinstance(values, list) or not values:
        raise CustomerError(f"{what} : une liste d'identifiants non vide.")
    if len(values) > MAX_LINKS:
        raise CustomerError(f"{what} : {MAX_LINKS} identifiants au plus par appel.")
    ids = []
    for value in values:
        try:
            ids.append(uuid.UUID(str(value)))
        except ValueError:
            raise CustomerError(f"« {value} » n'est pas un identifiant valide.") from None
    return ids


def link_work_items(customer, issue_ids, user, customer_request=None):
    """Relie des tâches au client ; refuse tout l'appel si l'une est introuvable. Renvoie les tâches ajoutées."""
    ids = _parse_ids(issue_ids, "issue_ids")
    issues = {i.id: i for i in visible_issues(customer.workspace_id, user).filter(id__in=ids)}
    missing = [str(i) for i in ids if i not in issues]
    if missing:
        raise CustomerError(f"Tâche introuvable ou inaccessible : {', '.join(missing)}.")
    added = []
    for issue_id in dict.fromkeys(ids):
        _, created = CustomerWorkItem.objects.get_or_create(
            customer=customer,
            issue_id=issue_id,
            customer_request=customer_request,
            defaults={"workspace_id": customer.workspace_id, "created_by": user, "updated_by": user},
        )
        if created:
            added.append(issues[issue_id])
    return added


def unlink_work_item(customer, issue_id, customer_request_id=None):
    links = CustomerWorkItem.objects.filter(customer=customer, issue_id=issue_id)
    if customer_request_id:
        links = links.filter(customer_request_id=customer_request_id)
    count, _ = links.delete()
    return count


def customer_work_items(customer, user, customer_request_id=None, search=None):
    links = CustomerWorkItem.objects.filter(customer=customer)
    if customer_request_id:
        links = links.filter(customer_request_id=customer_request_id)
    issues = (
        visible_issues(customer.workspace_id, user)
        .filter(id__in=links.values("issue_id"))
        .select_related("project", "state")
        .order_by("-created_at")
    )
    if search:
        term = Q(name__icontains=search) | Q(project__identifier__icontains=search)
        digits = re.sub(r"\D", "", search)
        if digits:
            term |= Q(sequence_id=int(digits))
        issues = issues.filter(term)
    return issues


# --- Demandes ---------------------------------------------------------------------------------


def _clean_request(data, partial):
    fields = {}
    if not partial or "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            raise CustomerError("Le titre de la demande est obligatoire.")
        fields["name"] = name[:255]
    if "description_html" in data:
        html = data["description_html"] or ""
        _, _, clean = validate_html_content(html) if html else (True, None, "")
        fields["description_html"] = clean or ""
    if "link" in data:
        link = str(data["link"] or "").strip()
        if link:
            try:
                URLValidator()(link)
            except ValidationError:
                raise CustomerError(f"« {link} » n'est pas une adresse valide.") from None
        fields["link"] = link
    return fields


@transaction.atomic
def create_request(customer, data, user):
    request = CustomerRequest(customer=customer, workspace_id=customer.workspace_id, created_by=user, updated_by=user)
    for key, value in _clean_request(data, partial=False).items():
        setattr(request, key, value)
    request.save()
    work_item_ids = data.get("work_item_ids") or data.get("issue_ids")
    if work_item_ids:
        link_work_items(customer, work_item_ids, user, customer_request=request)
    return request


@transaction.atomic
def update_request(request, data, user):
    for key, value in _clean_request(data, partial=True).items():
        setattr(request, key, value)
    request.updated_by = user
    request.save()
    if data.get("work_item_ids"):
        link_work_items(request.customer, data["work_item_ids"], user, customer_request=request)
    return request


def link_intake_issue(intake_issue):
    """Rattache une demande entrante aux clients dont le domaine correspond à l'e-mail du demandeur.

    Crée une demande du client (liée à la demande entrante) et relie la tâche au client par elle.
    Idempotent : une demande entrante déjà rattachée à un client ne l'est pas deux fois.
    """
    if not intake_issue.source_email:
        return []
    issue = intake_issue.issue
    created = []
    for customer in customers_for_email(intake_issue.workspace_id, intake_issue.source_email):
        if CustomerRequest.objects.filter(customer=customer, intake_issue=intake_issue).exists():
            continue
        request = CustomerRequest.objects.create(
            customer=customer,
            workspace_id=customer.workspace_id,
            name=issue.name[:255],
            description_html=issue.description_html or "",
            intake_issue=intake_issue,
            source_email=intake_issue.source_email,
        )
        CustomerWorkItem.objects.get_or_create(
            customer=customer,
            issue=issue,
            customer_request=request,
            defaults={"workspace_id": customer.workspace_id},
        )
        created.append(request)
    return created


# --- Propriétés -------------------------------------------------------------------------------

TEXT_FORMATS = ("single-line", "multi-line", "readonly")
DATE_FORMATS = ("MMM dd, yyyy", "dd/MM/yyyy", "MM/dd/yyyy", "yyyy/MM/dd")


def _clean_settings(property_type, settings):
    settings = settings if isinstance(settings, dict) else {}
    if property_type == CustomerProperty.TEXT:
        fmt = settings.get("display_format") or "single-line"
        if fmt not in TEXT_FORMATS:
            raise CustomerError(f"display_format d'un texte : {', '.join(TEXT_FORMATS)}.")
        return {"display_format": fmt}
    if property_type == CustomerProperty.DATETIME:
        fmt = settings.get("display_format") or "dd/MM/yyyy"
        if fmt not in DATE_FORMATS:
            raise CustomerError(f"display_format d'une date : {', '.join(DATE_FORMATS)}.")
        return {"display_format": fmt}
    return {}


def _unique_display_name(workspace_id, display_name, exclude_id=None):
    others = CustomerProperty.objects.filter(workspace_id=workspace_id, display_name__iexact=display_name)
    if exclude_id:
        others = others.exclude(id=exclude_id)
    if others.exists():
        raise CustomerError(f"Une propriété « {display_name} » existe déjà.")


def _apply_options(prop, options, user, replace_defaults=True):
    if options is None:
        return
    if not isinstance(options, list):
        raise CustomerError("options : une liste d'objets {name, description, is_default}.")
    existing = {str(o.id): o for o in prop.options.all()}
    order = max([o.sort_order for o in existing.values()] or [0])
    for raw in options:
        if not isinstance(raw, dict):
            raise CustomerError("options : une liste d'objets {name, description, is_default}.")
        option = existing.get(str(raw.get("id") or ""))
        if option is None:
            name = str(raw.get("name") or "").strip()
            if not name:
                raise CustomerError("Chaque option a un nom.")
            order += 1000
            option = CustomerPropertyOption(
                property=prop, workspace_id=prop.workspace_id, sort_order=order, created_by=user
            )
        for key in ("name", "description"):
            if raw.get(key) is not None:
                setattr(option, key, str(raw[key]).strip())
        if raw.get("is_default") is not None:
            option.is_default = bool(raw["is_default"])
        option.updated_by = user
        option.save()


@transaction.atomic
def create_property(workspace, data, user):
    display_name = str(data.get("display_name") or data.get("name") or "").strip()
    if not display_name:
        raise CustomerError("Le nom affiché de la propriété est obligatoire (display_name).")
    property_type = str(data.get("property_type") or "").upper()
    if property_type not in CustomerProperty.TYPES:
        raise CustomerError(f"property_type : {', '.join(CustomerProperty.TYPES)}.")
    if property_type == CustomerProperty.FILE:
        raise CustomerError("Les propriétés de type fichier ne sont pas prises en charge.")
    relation_type = data.get("relation_type") or None
    if property_type == CustomerProperty.RELATION and relation_type not in CustomerProperty.RELATION_TYPES:
        raise CustomerError("relation_type obligatoire pour une relation : ISSUE ou USER.")
    _unique_display_name(workspace.id, display_name)
    last = CustomerProperty.objects.filter(workspace=workspace).order_by("-sort_order").first()
    prop = CustomerProperty.objects.create(
        workspace=workspace,
        name=slugify(display_name).replace("-", "_") or "propriete",
        display_name=display_name,
        description=str(data.get("description") or ""),
        logo_props=data.get("logo_props") if isinstance(data.get("logo_props"), dict) else {},
        sort_order=(last.sort_order + 1000) if last else 65535,
        property_type=property_type,
        relation_type=relation_type if property_type == CustomerProperty.RELATION else None,
        is_required=bool(data.get("is_required", False)),
        is_multi=bool(data.get("is_multi", False)),
        is_active=bool(data.get("is_active", True)) if data.get("is_active") is not None else True,
        settings=_clean_settings(property_type, data.get("settings")),
        external_source=data.get("external_source") or None,
        external_id=data.get("external_id") or None,
        created_by=user,
        updated_by=user,
    )
    _apply_options(prop, data.get("options"), user)
    if data.get("default_value"):
        prop.default_value = validate_values(prop, data["default_value"])
        prop.save(update_fields=["default_value"])
    return prop


@transaction.atomic
def update_property(prop, data, user):
    if "property_type" in data and data["property_type"] and str(data["property_type"]).upper() != prop.property_type:
        raise CustomerError("Le type d'une propriété ne change pas : créez-en une autre.")
    if data.get("display_name"):
        display_name = str(data["display_name"]).strip()
        _unique_display_name(prop.workspace_id, display_name, exclude_id=prop.id)
        prop.display_name = display_name
    if "relation_type" in data and data["relation_type"] and prop.property_type == CustomerProperty.RELATION:
        if data["relation_type"] not in CustomerProperty.RELATION_TYPES:
            raise CustomerError("relation_type : ISSUE ou USER.")
        prop.relation_type = data["relation_type"]
    for key in ("description",):
        if data.get(key) is not None:
            setattr(prop, key, str(data[key]))
    for key in ("is_required", "is_multi", "is_active"):
        if data.get(key) is not None:
            setattr(prop, key, bool(data[key]))
    if data.get("settings") is not None:
        prop.settings = _clean_settings(prop.property_type, data["settings"])
    for key in ("external_source", "external_id"):
        if key in data:
            setattr(prop, key, data[key] or None)
    if isinstance(data.get("logo_props"), dict):
        prop.logo_props = data["logo_props"]
    if data.get("sort_order") is not None:
        prop.sort_order = float(data["sort_order"])
    prop.updated_by = user
    prop.save()
    _apply_options(prop, data.get("options"), user)
    if "default_value" in data and data["default_value"] is not None:
        prop.default_value = validate_values(prop, data["default_value"]) if data["default_value"] else []
        prop.save(update_fields=["default_value"])
    return prop


def validate_values(prop, values):
    """Valeurs d'une propriété au format du SDK (liste de chaînes), contrôlées selon le type."""
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list):
        raise CustomerError(f"{prop.display_name} : une liste de valeurs.")
    values = [str(v).strip() for v in values if v is not None and str(v).strip() != ""]
    if not prop.is_multi and len(values) > 1:
        raise CustomerError(f"{prop.display_name} : une seule valeur.")
    cleaned = []
    for value in values:
        cleaned.append(_validate_value(prop, value))
    return cleaned


def _validate_value(prop, value):
    name = prop.display_name
    kind = prop.property_type
    if kind == CustomerProperty.DECIMAL:
        try:
            Decimal(value.replace(",", "."))
        except InvalidOperation:
            raise CustomerError(f"{name} : « {value} » n'est pas un nombre.") from None
        return value.replace(",", ".")
    if kind == CustomerProperty.BOOLEAN:
        lowered = value.lower()
        if lowered in ("true", "1", "oui", "vrai"):
            return "True"
        if lowered in ("false", "0", "non", "faux"):
            return "False"
        raise CustomerError(f"{name} : True ou False.")
    if kind == CustomerProperty.DATETIME:
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            raise CustomerError(f"{name} : une date AAAA-MM-JJ.") from None
    if kind == CustomerProperty.URL:
        try:
            URLValidator()(value)
        except ValidationError:
            raise CustomerError(f"{name} : « {value} » n'est pas une adresse valide.") from None
        return value
    if kind == CustomerProperty.EMAIL:
        try:
            validate_email(value)
        except ValidationError:
            raise CustomerError(f"{name} : « {value} » n'est pas une adresse e-mail valide.") from None
        return value
    if kind == CustomerProperty.OPTION:
        if not prop.options.filter(id=_uuid(value, name)).exists():
            raise CustomerError(f"{name} : option inconnue « {value} ».")
        return value
    if kind == CustomerProperty.RELATION:
        target = _uuid(value, name)
        if prop.relation_type == "USER":
            ok = WorkspaceMember.objects.filter(workspace_id=prop.workspace_id, member_id=target, is_active=True)
        else:
            ok = Issue.issue_objects.filter(workspace_id=prop.workspace_id, id=target)
        if not ok.exists():
            raise CustomerError(f"{name} : « {value} » introuvable dans l'espace.")
        return value
    return value


def _uuid(value, name):
    try:
        return uuid.UUID(value)
    except ValueError:
        raise CustomerError(f"{name} : « {value} » n'est pas un identifiant valide.") from None


def values_map(customer, prop=None):
    rows = CustomerPropertyValue.objects.filter(customer=customer, property__is_active=True)
    if prop is not None:
        rows = rows.filter(property=prop)
    return {str(row.property_id): row.values for row in rows if row.values}


@transaction.atomic
def set_values(customer, mapping, user):
    """Remplace les valeurs des propriétés nommées ; les autres gardent les leurs."""
    if not isinstance(mapping, dict):
        raise CustomerError("customer_property_values : un objet {id de propriété : [valeurs]}.")
    props = {
        str(p.id): p
        for p in CustomerProperty.objects.filter(
            workspace_id=customer.workspace_id, id__in=[_uuid(k, "propriété") for k in mapping]
        )
    }
    for key, values in mapping.items():
        prop = props.get(str(uuid.UUID(key)))
        if prop is None:
            raise CustomerError(f"Propriété introuvable : {key}.")
        cleaned = validate_values(prop, values)
        if not cleaned and prop.is_required:
            raise CustomerError(f"{prop.display_name} est obligatoire.")
        if cleaned:
            row, created = CustomerPropertyValue.objects.get_or_create(
                customer=customer,
                property=prop,
                defaults={"values": cleaned, "created_by": user, "updated_by": user},
            )
            if not created:
                row.values, row.updated_by = cleaned, user
                row.save(update_fields=["values", "updated_by", "updated_at"])
        else:
            CustomerPropertyValue.objects.filter(customer=customer, property=prop).delete()
    return values_map(customer)
