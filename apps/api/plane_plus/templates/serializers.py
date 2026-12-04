# SPDX-License-Identifier: AGPL-3.0-only
from rest_framework import serializers

from plane.db.models import Issue

from . import schedule, services
from .models import Recurrence, RecurrenceOccurrence


def template_to_dict(template):
    """Un modèle dans le format commun aux routes du SDK (v1 et v2), du MCP et du front.

    Les champs couvrent les modèles pydantic WorkItemTemplate / PageTemplate / ProjectTemplate
    du SDK plane-sdk (v1 : project_templates et workspace_templates ; v2 : work_item_templates).
    """
    return {
        "id": str(template.id),
        "name": template.name,
        "template_type": template.template_type,
        "short_description": template.short_description,
        "description": template.short_description,
        "description_html": template.description_html,
        "template_data": template.template_data,
        "logo_props": template.logo_props,
        "is_published": template.is_published,
        "short_id": None,
        "slug": None,
        "project": str(template.project_id) if template.project_id else None,
        "workspace": str(template.workspace_id),
        "created_at": template.created_at.isoformat() if template.created_at else None,
        "updated_at": template.updated_at.isoformat() if template.updated_at else None,
        "created_by_id": str(template.created_by_id) if template.created_by_id else None,
    }


def work_item_to_v2(issue):
    """Une tâche au format WorkItem de l'API v2 (réponse de l'action `use` du SDK)."""
    issue = Issue.objects.select_related("project").get(id=issue.id)
    return {
        "id": str(issue.id),
        "name": issue.name,
        "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "state_id": str(issue.state_id) if issue.state_id else None,
        "priority": issue.priority,
        "parent_id": str(issue.parent_id) if issue.parent_id else None,
        "type_id": str(issue.type_id) if issue.type_id else None,
        "assignee_ids": [
            str(i) for i in issue.issue_assignee.filter(deleted_at__isnull=True).values_list("assignee_id", flat=True)
        ],
        "label_ids": [
            str(i) for i in issue.label_issue.filter(deleted_at__isnull=True).values_list("label_id", flat=True)
        ],
        "module_ids": [
            str(i) for i in issue.issue_module.filter(deleted_at__isnull=True).values_list("module_id", flat=True)
        ],
        "cycle_id": None,
        "start_date": issue.start_date.isoformat() if issue.start_date else None,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "is_draft": issue.is_draft,
        "archived_at": issue.archived_at.isoformat() if issue.archived_at else None,
        "created_at": issue.created_at.isoformat() if issue.created_at else None,
        "created_by_id": str(issue.created_by_id) if issue.created_by_id else None,
        "custom_fields": {},
    }


def page_to_dict(page, project_id):
    return {
        "id": str(page.id),
        "name": page.name,
        "project_id": str(project_id),
        "access": page.access,
        "owned_by": str(page.owned_by_id),
        "created_at": page.created_at.isoformat() if page.created_at else None,
    }


def project_to_dict(project):
    return {
        "id": str(project.id),
        "name": project.name,
        "identifier": project.identifier,
        "workspace": str(project.workspace_id),
        "network": project.network,
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


class RecurrenceOccurrenceSerializer(serializers.ModelSerializer):
    issue_identifier = serializers.SerializerMethodField()
    issue_name = serializers.SerializerMethodField()

    class Meta:
        model = RecurrenceOccurrence
        fields = ("date", "status", "issue", "issue_identifier", "issue_name", "created_at")

    def get_issue_identifier(self, obj):
        if not obj.issue_id or obj.issue is None:
            return None
        return f"{obj.issue.project.identifier}-{obj.issue.sequence_id}"

    def get_issue_name(self, obj):
        return obj.issue.name if obj.issue_id and obj.issue is not None else None


class RecurrenceSerializer(serializers.ModelSerializer):
    """Récurrence : calendrier + contenu de la tâche (template_data, format d'un modèle de tâche)."""

    weekdays = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=6), required=False)
    template_id = serializers.UUIDField(required=False, allow_null=True, write_only=True)
    summary = serializers.SerializerMethodField()
    upcoming_dates = serializers.SerializerMethodField()
    last_occurrences = serializers.SerializerMethodField()

    class Meta:
        model = Recurrence
        fields = (
            "id",
            "project",
            "template",
            "template_id",
            "template_data",
            "frequency",
            "interval",
            "weekdays",
            "month_day",
            "start_date",
            "end_date",
            "occurrence_limit",
            "due_in_days",
            "is_active",
            "next_date",
            "occurrences_count",
            "owner",
            "summary",
            "upcoming_dates",
            "last_occurrences",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "project",
            "template",
            "next_date",
            "occurrences_count",
            "owner",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {"template_data": {"required": False}}

    def validate_template_data(self, value):
        try:
            return services.normalize_template_data("work_item", value)
        except services.TemplateError as exc:
            raise serializers.ValidationError(str(exc))

    def get_summary(self, obj):
        return schedule.describe(obj)

    def get_upcoming_dates(self, obj):
        if not obj.is_active or obj.next_date is None:
            return []
        return [d.isoformat() for d in schedule.upcoming(obj, obj.next_date, 5, obj.occurrences_count)]

    def get_last_occurrences(self, obj):
        occurrences = obj.occurrences.select_related("issue__project").order_by("-date")[:5]
        return RecurrenceOccurrenceSerializer(occurrences, many=True).data
