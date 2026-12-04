# SPDX-License-Identifier: AGPL-3.0-only
"""Réponses au format du SDK plane-sdk 0.3.3 (plane/models/customers.py), plus quelques champs du fork."""

from .services import customer_domains


def _iso(value):
    return value.isoformat() if value else None


def _id(value):
    return str(value) if value else None


def customer_to_dict(customer):
    return {
        "id": str(customer.id),
        "name": customer.name,
        "description": None,
        "description_html": customer.description_html,
        "description_stripped": customer.description_stripped,
        "description_binary": None,
        "email": customer.email,
        "website_url": customer.website_url,
        "logo_props": customer.logo_props,
        "logo_url": None,
        "logo_asset": None,
        "domain": customer.domain,
        "employees": customer.employees,
        "stage": customer.stage,
        "contract_status": customer.contract_status,
        "revenue": customer.revenue,
        "external_source": customer.external_source,
        "external_id": customer.external_id,
        "archived_at": _iso(customer.archived_at),
        "deleted_at": None,
        "created_at": _iso(customer.created_at),
        "updated_at": _iso(customer.updated_at),
        "created_by": _id(customer.created_by_id),
        "updated_by": _id(customer.updated_by_id),
        "workspace": str(customer.workspace_id),
        "customer_request_count": (
            customer.customer_request_count
            if hasattr(customer, "customer_request_count")
            else customer.requests.count()
        ),
        # Champs du fork
        "contact_name": customer.contact_name,
        "phone": customer.phone,
        "email_domains": customer.email_domains,
        "matched_domains": sorted(customer_domains(customer)),
        "work_item_count": getattr(customer, "work_item_count", None),
    }


def option_to_dict(option):
    return {
        "id": str(option.id),
        "name": option.name,
        "description": option.description,
        "sort_order": option.sort_order,
        "logo_props": option.logo_props,
        "is_active": option.is_active,
        "is_default": option.is_default,
        "external_source": option.external_source,
        "external_id": option.external_id,
        "property": str(option.property_id),
        "workspace": str(option.workspace_id),
        "parent": None,
        "deleted_at": None,
        "created_at": _iso(option.created_at),
        "updated_at": _iso(option.updated_at),
        "created_by": _id(option.created_by_id),
        "updated_by": _id(option.updated_by_id),
    }


def property_to_dict(prop):
    return {
        "id": str(prop.id),
        "name": prop.name,
        "display_name": prop.display_name,
        "description": prop.description,
        "logo_props": prop.logo_props,
        "sort_order": prop.sort_order,
        "property_type": prop.property_type,
        "relation_type": prop.relation_type,
        "is_required": prop.is_required,
        "default_value": prop.default_value,
        "settings": prop.settings,
        "is_active": prop.is_active,
        "is_multi": prop.is_multi,
        "validation_rules": prop.validation_rules,
        "external_source": prop.external_source,
        "external_id": prop.external_id,
        "workspace": str(prop.workspace_id),
        "deleted_at": None,
        "created_at": _iso(prop.created_at),
        "updated_at": _iso(prop.updated_at),
        "created_by": _id(prop.created_by_id),
        "updated_by": _id(prop.updated_by_id),
        "options": [option_to_dict(o) for o in prop.options.all()],
    }


def request_to_dict(request):
    intake = request.intake_issue
    return {
        "id": str(request.id),
        "name": request.name,
        "description": None,
        "description_html": request.description_html,
        "link": request.link or None,
        "work_item_ids": [str(i) for i in request.work_item_links.values_list("issue_id", flat=True)],
        "attachment_count": intake.issue.assets.filter(entity_type="ISSUE_ATTACHMENT", deleted_at__isnull=True).count()
        if intake
        else 0,
        "created_at": _iso(request.created_at),
        "updated_at": _iso(request.updated_at),
        # Champs du fork : la demande entrante d'origine
        "customer": str(request.customer_id),
        "source_email": request.source_email or None,
        "intake_issue_id": _id(request.intake_issue_id),
        "intake_status": intake.status if intake else None,
        "intake_source": intake.source if intake else None,
        "intake_work_item_id": _id(intake.issue_id) if intake else None,
        "project_id": _id(intake.project_id) if intake else None,
    }


def work_item_to_dict(issue, customer_request_id=None):
    return {
        "id": str(issue.id),
        "name": issue.name,
        "state_id": _id(issue.state_id),
        "priority": issue.priority,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "project__identifier": issue.project.identifier,
        "created_at": _iso(issue.created_at),
        "updated_at": _iso(issue.updated_at),
        # Champs du fork, pour l'affichage
        "state_name": issue.state.name if issue.state_id else None,
        "state_group": issue.state.group if issue.state_id else None,
        "project_name": issue.project.name,
    }


def linked_work_item_to_dict(issue):
    return {
        "id": str(issue.id),
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "project__identifier": issue.project.identifier,
    }
