# SPDX-License-Identifier: AGPL-3.0-only
"""6.10 : export du journal d'audit par la file d'export du lot 3 (type « audit_log », CSV ou XLSX).

Paramètres : les filtres de l'écran et du SDK (category, actor_id, project_id, event_name, target_type,
created_after, created_before, search…). Réservé aux administrateurs de l'espace : contrôlé à la demande
et de nouveau au moment de produire le fichier.
"""

from plane.db.models import Workspace, WorkspaceMember

from plane_plus.exports.registry import ExportError, ExportKind, ExportTable, register

from . import services

KIND = "audit_log"
MAX_ROWS = 100_000
FILTERS = (
    "category",
    "actor_id",
    "actor_type",
    "project_id",
    "target_id",
    "target_type",
    "event_name",
    "outcome",
    "source",
    "ip_address",
    "created_after",
    "created_before",
    "search",
)


def _is_admin(user_id, workspace_id) -> bool:
    return WorkspaceMember.objects.filter(
        member_id=user_id, workspace_id=workspace_id, role=20, is_active=True
    ).exists()


def validate_params(user, workspace, params: dict) -> dict:
    if not _is_admin(user.id, workspace.id):
        raise ExportError("Seuls les administrateurs de l'espace peuvent exporter le journal d'audit.")
    clean = {key: str(params[key]) for key in FILTERS if params.get(key) not in (None, "")}
    try:
        services.filtered(workspace, clean).exists()
    except services.AuditError as exc:
        raise ExportError(str(exc)) from None
    return clean


def _changes(event) -> str:
    old, new = event.old_value or {}, event.new_value or {}
    labels = (event.metadata or {}).get("display", {})
    parts = []
    for key in list(dict.fromkeys([*old.keys(), *new.keys()])):
        before = labels.get(key, {}).get("old") or old.get(key)
        after = labels.get(key, {}).get("new") or new.get(key)
        name = services.FIELD_LABELS.get(key, key)
        if key in old and key in new:
            parts.append(f"{name} : {before or '∅'} → {after or '∅'}")
        elif key in new:
            parts.append(f"{name} : {after}")
        else:
            parts.append(f"{name} (avant) : {before}")
    return " ; ".join(parts)


def build(job):
    if not _is_admin(job.requested_by_id, job.workspace_id):
        raise ExportError("Seuls les administrateurs de l'espace peuvent exporter le journal d'audit.")
    workspace = Workspace.objects.get(pk=job.workspace_id)
    events = services.filtered(workspace, job.params or {}).select_related("project").order_by("-sequence_number")
    table = ExportTable(
        title="Journal d'audit",
        columns=(
            "Date (UTC)",
            "Personne",
            "E-mail",
            "Type d'auteur",
            "Action",
            "Catégorie",
            "Projet",
            "Objet",
            "Type d'objet",
            "Modifications",
            "Résultat",
            "Origine",
            "Adresse IP",
            "Événement",
            "N°",
        ),
    )
    for event in events[:MAX_ROWS]:
        table.rows.append(
            (
                event.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                event.actor_display_name,
                event.actor_email,
                event.actor_type,
                services.event_label(event.event_name),
                services.CATEGORY_LABELS.get(event.category, event.category),
                event.project.name if event.project_id and event.project else "",
                event.target_display_name,
                event.target_type,
                _changes(event),
                "Réussite" if event.outcome == "success" else "Échec",
                event.source,
                event.ip_address or "",
                event.event_name,
                event.sequence_number,
            )
        )
    return table


def register_kinds():
    register(
        ExportKind(
            key=KIND,
            label="Journal d'audit",
            description="Qui a fait quoi, quand et sur quel objet (avant / après), avec les filtres de l'écran.",
            validate=validate_params,
            build=build,
            file_stem=lambda job: "journal-audit",
        )
    )
