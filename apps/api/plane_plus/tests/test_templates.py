# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 2 : modèles et récurrence (plane_plus.templates)."""

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import uuid4

import pytest
import pytz
from django.conf import settings
from pydantic import BaseModel, ConfigDict

from plane.db.models import (
    Intake,
    Issue,
    Label,
    Module,
    ModuleIssue,
    Page,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)

pytestmark = pytest.mark.skipif(
    "plane_plus.templates" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.templates",
)

if "plane_plus.templates" in settings.PLANE_EXTRA_APPS:
    from plane_plus.templates import recurrence, schedule, services
    from plane_plus.templates.apps import PERIODIC_TASK_NAME, register_periodic_task
    from plane_plus.templates.models import Recurrence, RecurrenceOccurrence, Template


# --- Modèles pydantic du SDK plane-sdk 0.3.3 (copie conforme) ---------------------------------
# Le paquet du SDK s'appelle « plane », comme celui de Plane : il ne peut pas être importé dans ce
# processus. Ses modèles de réponse sont donc recopiés ici à l'identique (fichiers cités) pour
# vérifier que nos réponses s'y valident. L'essai avec le SDK lui-même est décrit dans la fiche du lot.

Priority = Literal["none", "low", "medium", "high", "urgent"]


class SdkV2WorkItemTemplate(BaseModel):  # plane/models/v2/work_item_templates.py
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    description_html: str | None = None
    short_description: str | None = None
    short_id: str | None = None
    slug: str | None = None
    template_type: str | None = None
    template_data: dict[str, object] | None = None
    is_published: bool | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


class SdkOffsetStyle(BaseModel):  # plane/models/v2/common.py
    style: Literal["offset"]


class SdkOffsetPage(BaseModel):  # plane/models/v2/common.py (OffsetPage[WorkItemTemplate])
    model_config = ConfigDict(extra="allow")

    data: list[SdkV2WorkItemTemplate]
    pagination: SdkOffsetStyle
    next: int | None = None
    previous: int | None = None
    total_count: int | None = None


class SdkV2WorkItem(BaseModel):  # plane/models/v2/work_items.py:WorkItem
    model_config = ConfigDict(extra="allow")

    id: str
    archived_at: datetime | None = None
    assignee_ids: list[str] | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None
    custom_fields: dict[str, object] | None = None
    cycle_id: str | None = None
    identifier: str | None = None
    is_draft: bool | None = None
    label_ids: list[str] | None = None
    module_ids: list[str] | None = None
    name: str | None = None
    parent_id: str | None = None
    priority: Priority | None = None
    project_id: str | None = None
    sequence_id: int | None = None
    start_date: date | None = None
    state_id: str | None = None
    target_date: date | None = None
    type_id: str | None = None


class SdkV1ProjectTemplate(BaseModel):  # plane/models/project_templates.py (WorkItemTemplate, PageTemplate)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str
    short_description: str | None = None
    template_data: dict[str, object] | None = None
    template_type: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    project: str | None = None
    workspace: str | None = None


class SdkV1WorkspaceTemplate(BaseModel):  # plane/models/workspace_templates.py (les trois types)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    description: dict | str | None = None
    description_html: str | None = None
    template_data: object | None = None
    logo_props: object | None = None
    created_at: str | None = None
    updated_at: str | None = None
    workspace: str | None = None


# --- Données de test ------------------------------------------------------------------


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(project):
    return {
        name: State.objects.create(
            name=name, project=project, workspace=project.workspace, group=group, default=default
        )
        for name, group, default in (
            ("À faire", "unstarted", True),
            ("En cours", "started", False),
            ("Terminé", "completed", False),
        )
    }


@pytest.fixture
def labels(project):
    return {
        name: Label.objects.create(name=name, project=project, workspace=project.workspace)
        for name in ("Bogue", "Client")
    }


def _client_for(workspace, project, ws_role, project_role):
    from rest_framework.test import APIClient

    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{uid}@exemple.fr", username=f"u_{uid}")
    if ws_role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=ws_role)
    if project_role:
        ProjectMember.objects.create(project=project, member=user, role=project_role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client


@pytest.fixture
def member_client(db, workspace, project):
    return _client_for(workspace, project, 15, 15)


@pytest.fixture
def guest_client(db, workspace, project):
    return _client_for(workspace, project, 5, 5)


@pytest.fixture
def outsider_client(db, workspace, project):
    """Membre de l'espace mais pas du projet."""
    return _client_for(workspace, project, 15, None)


@pytest.fixture
def stranger_client(db, workspace, project):
    """Ni membre de l'espace ni du projet."""
    return _client_for(workspace, project, None, None)


def purl(workspace, project, suffix=""):
    return f"/api/plus/templates/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def wurl(workspace, suffix=""):
    return f"/api/plus/templates/workspaces/{workspace.slug}/{suffix}"


def make_template(workspace, project, template_type, data, name="Modèle", user=None):
    return services.create_template(workspace, project, template_type, {"name": name, "template_data": data}, user)


# --- Calendrier ----------------------------------------------------------------------------


@pytest.mark.unit
class TestCalendrier:
    def test_quotidien_tous_les_deux_jours(self):
        rule = {"frequency": "daily", "interval": 2, "start_date": date(2026, 1, 1)}
        assert schedule.upcoming(rule, date(2026, 1, 2), 3) == [date(2026, 1, 3), date(2026, 1, 5), date(2026, 1, 7)]

    def test_hebdomadaire_lundi_et_jeudi(self):
        rule = {"frequency": "weekly", "interval": 1, "weekdays": [0, 3], "start_date": date(2026, 12, 2)}  # mercredi
        assert schedule.upcoming(rule, date(2026, 12, 2), 3) == [
            date(2026, 12, 3),
            date(2026, 12, 7),
            date(2026, 12, 10),
        ]

    def test_hebdomadaire_une_semaine_sur_deux(self):
        rule = {"frequency": "weekly", "interval": 2, "weekdays": [0], "start_date": date(2026, 12, 7)}
        assert schedule.upcoming(rule, date(2026, 12, 8), 2) == [date(2026, 12, 21), date(2027, 1, 4)]

    def test_mensuel_le_31_ramene_au_dernier_jour(self):
        rule = {"frequency": "monthly", "interval": 1, "month_day": 31, "start_date": date(2027, 1, 1)}
        assert schedule.upcoming(rule, date(2027, 1, 1), 3) == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)]

    def test_mensuel_tous_les_trois_mois(self):
        rule = {"frequency": "monthly", "interval": 3, "month_day": 15, "start_date": date(2026, 11, 20)}
        assert schedule.upcoming(rule, date(2026, 11, 20), 2) == [date(2027, 2, 15), date(2027, 5, 15)]

    def test_fin_par_date_et_par_nombre(self):
        rule = {"frequency": "daily", "interval": 1, "start_date": date(2026, 1, 1), "end_date": date(2026, 1, 2)}
        assert schedule.upcoming(rule, date(2026, 1, 1), 5) == [date(2026, 1, 1), date(2026, 1, 2)]
        assert schedule.next_date(rule, date(2026, 1, 3)) is None
        limited = {"frequency": "daily", "interval": 1, "start_date": date(2026, 1, 1), "occurrence_limit": 2}
        assert schedule.next_date(limited, date(2026, 1, 5), already_created=2) is None

    def test_resume_en_francais(self):
        rule = {"frequency": "weekly", "interval": 2, "weekdays": [0, 3], "start_date": date(2026, 1, 1)}
        assert schedule.describe(rule) == "Toutes les 2 semaines, le lundi et jeudi"


# --- Moteur : modèles de tâches ------------------------------------------------------------


@pytest.mark.unit
class TestModelesDeTaches:
    def test_cree_une_tache_complete_avec_sous_taches(self, project, states, labels, create_user):
        module = Module.objects.create(name="Lancement", project=project, workspace=project.workspace)
        template = make_template(
            project.workspace,
            project,
            "work_item",
            {
                "name": "Revue de sprint",
                "description_html": "<p>Ordre du jour</p>",
                "priority": "high",
                "state": "en cours",  # par nom, sans tenir compte de la casse
                "labels": [str(labels["Client"].id), "Bogue"],
                "assignees": [create_user.email],
                "modules": [str(module.id)],
                "sub_work_items": [
                    {"name": "Préparer la démo"},
                    {"name": "Envoyer le compte rendu", "priority": "low"},
                ],
            },
        )
        issue = services.use_work_item_template(template, project, create_user)
        assert (issue.name, issue.priority, issue.state_id) == ("Revue de sprint", "high", states["En cours"].id)
        assert "Ordre du jour" in issue.description_html
        assert set(issue.label_issue.values_list("label__name", flat=True)) == {"Bogue", "Client"}
        assert list(issue.issue_assignee.values_list("assignee_id", flat=True)) == [create_user.id]
        assert ModuleIssue.objects.filter(issue=issue, module=module).exists()
        children = Issue.issue_objects.filter(parent=issue).order_by("sequence_id")
        assert [c.name for c in children] == ["Préparer la démo", "Envoyer le compte rendu"]
        assert issue.created_by_id == create_user.id

    def test_titre_remplace_et_references_disparues_ignorees(self, project, states, create_user):
        template = make_template(
            project.workspace,
            project,
            "work_item",
            {"name": "X", "state": str(uuid4()), "labels": ["Inexistant"], "assignees": [str(uuid4())]},
        )
        issue = services.use_work_item_template(template, project, create_user, name="Autre titre")
        assert issue.name == "Autre titre"
        assert issue.state.default  # état par défaut du projet
        assert not issue.label_issue.exists()

    def test_modele_d_un_autre_projet_refuse(self, project, workspace, create_user):
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace)
        template = make_template(workspace, other, "work_item", {"name": "X"})
        with pytest.raises(services.TemplateError, match="autre projet"):
            services.use_work_item_template(template, project, create_user)

    def test_modele_de_l_espace_utilisable_partout(self, project, workspace, create_user):
        template = make_template(workspace, None, "work_item", {"name": "Note de frais"})
        assert services.use_work_item_template(template, project, create_user).name == "Note de frais"

    def test_instantane_d_une_tache(self, project, states, labels, create_user):
        issue = services.create_work_item(
            project,
            {
                "name": "Source",
                "priority": "urgent",
                "state": "Terminé",
                "labels": ["Bogue"],
                "sub_work_items": [{"name": "Enfant"}],
            },
            create_user,
        )
        data = services.snapshot_work_item(issue)
        assert (data["name"], data["priority"], data["state"]) == ("Source", "urgent", str(states["Terminé"].id))
        assert data["labels"] == [str(labels["Bogue"].id)]
        assert [c["name"] for c in data["sub_work_items"]] == ["Enfant"]

    @pytest.mark.parametrize(
        "data, message",
        [
            ({"priority": "énorme"}, "Priorité inconnue"),
            ({"sub_work_items": [{"name": "A", "sub_work_items": [{"name": "B"}]}]}, "sous-tâches"),
            ({"sub_work_items": [{"priority": "low"}]}, "obligatoire"),
            ({"labels": 3}, "liste"),
            ([], "objet JSON"),
        ],
    )
    def test_template_data_invalide(self, data, message):
        with pytest.raises(services.TemplateError, match=message):
            services.normalize_template_data("work_item", data)

    def test_fusion_superficielle(self):
        merged = services.merge_template_data({"name": "A", "priority": "low"}, {"priority": "high", "name": None})
        assert merged == {"priority": "high"}


# --- Moteur : pages et projets -------------------------------------------------------------


@pytest.mark.unit
class TestPagesEtProjets:
    def test_page_depuis_un_modele(self, project, create_user):
        template = make_template(
            project.workspace, project, "page", {"name": "Compte rendu", "description_html": "<h1>Décisions</h1>"}
        )
        page = services.use_page_template(template, project, create_user)
        assert page.name == "Compte rendu" and "Décisions" in page.description_html
        assert page.owned_by_id == create_user.id
        assert page.project_pages.filter(project=project).exists()

    def test_projet_depuis_un_modele(self, workspace, create_user):
        template = make_template(
            workspace,
            None,
            "project",
            {
                "cycle_view": True,
                "module_view": True,
                "intake_view": True,
                "timezone": "America/Guadeloupe",
                "states": [
                    {"name": "À qualifier", "group": "backlog", "color": "#999999"},
                    {"name": "Validé", "group": "completed", "default": False},
                ],
                "labels": [{"name": "Matériel"}, {"name": "Écran", "parent": "Matériel"}],
                "modules": [{"name": "Installation"}],
                "work_items": [{"name": "Inventaire", "state": "À qualifier", "labels": ["Écran"]}],
                "pages": [{"name": "Charte", "description_html": "<p>Règles</p>"}],
            },
        )
        project = services.create_project(workspace, template, create_user, {"name": "Support", "identifier": "sup"})
        assert (project.identifier, project.cycle_view, project.timezone) == ("SUP", True, "America/Guadeloupe")
        assert ProjectMember.objects.filter(project=project, member=create_user, role=20).exists()
        assert set(State.objects.filter(project=project).values_list("name", flat=True)) == {"À qualifier", "Validé"}
        assert State.objects.get(project=project, default=True).name == "À qualifier"
        assert State.triage_objects.filter(project=project).exists()
        assert Label.objects.get(project=project, name="Écran").parent.name == "Matériel"
        assert Module.objects.filter(project=project, name="Installation").exists()
        assert Intake.objects.filter(project=project, is_default=True).exists()
        item = Issue.issue_objects.get(project=project)
        assert item.state.name == "À qualifier" and item.label_issue.get().label.name == "Écran"
        assert Page.objects.filter(projects=project, name="Charte").exists()

    def test_projet_sans_etats_dans_le_modele_recoit_ceux_de_plane(self, workspace, create_user):
        template = make_template(workspace, None, "project", {"page_view": False})
        project = services.create_project(workspace, template, create_user, {"name": "Vide", "identifier": "VID"})
        assert State.objects.filter(project=project).count() == 5 and not project.page_view

    def test_nom_de_projet_deja_pris(self, workspace, project, create_user):
        template = make_template(workspace, None, "project", {})
        with pytest.raises(services.ProjectCreationError) as exc:
            services.create_project(workspace, template, create_user, {"name": "Projet", "identifier": "NEW"})
        assert str(exc.value) == "Ce nom de projet est déjà utilisé."
        assert "PROJECT_NAME_ALREADY_EXIST" in str(exc.value.fields["name"])

    def test_instantane_d_un_projet_puis_recreation(self, workspace, project, states, labels, create_user):
        services.create_work_item(project, {"name": "Tâche", "state": "En cours", "labels": ["Client"]}, create_user)
        data = services.snapshot_project(project, include_work_items=True)
        assert {s["name"] for s in data["states"]} == {"À faire", "En cours", "Terminé"}
        assert data["work_items"][0] == {
            "name": "Tâche",
            "description_html": "<p></p>",
            "priority": "none",
            "state": "En cours",
            "labels": ["Client"],
            "sub_work_items": [],
        }
        template = make_template(workspace, None, "project", data)
        copy = services.create_project(workspace, template, create_user, {"name": "Copie", "identifier": "CPY"})
        assert Issue.issue_objects.get(project=copy).state.name == "En cours"

    @pytest.mark.parametrize(
        "data, message",
        [
            ({"states": [{"name": "A", "group": "autre"}]}, "Groupe d'état inconnu"),
            ({"states": [{"name": "A", "group": "backlog"}, {"name": "a", "group": "started"}]}, "en double"),
            ({"labels": [{"name": "B", "parent": "Absent"}]}, "parent"),
            ({"network": 1}, "network"),
            ({"timezone": "Mars/Olympus"}, "Fuseau"),
        ],
    )
    def test_modele_de_projet_invalide(self, data, message):
        with pytest.raises(services.TemplateError, match=message):
            services.normalize_template_data("project", data)

    def test_modele_de_projet_jamais_dans_un_projet(self, workspace, project):
        with pytest.raises(services.TemplateError, match="espace de travail"):
            make_template(workspace, project, "project", {})


# --- Tâches récurrentes ----------------------------------------------------------------------


@pytest.fixture
def make_recurrence(project, create_user):
    def make(**fields):
        data = {
            "frequency": "daily",
            "interval": 1,
            "start_date": services.project_today(project),
            "template_data": {"name": "Point quotidien {date}", "priority": "medium"},
            **fields,
        }
        rec = Recurrence(project=project, workspace=project.workspace, **data)
        return recurrence.save_recurrence(rec, create_user)

    return make


@pytest.mark.unit
class TestRecurrences:
    def test_cree_l_occurrence_du_jour_une_seule_fois(self, make_recurrence, project):
        rec = make_recurrence()
        first = recurrence.process(rec.id)
        assert first is not None and first.issue.name == f"Point quotidien {first.date.strftime('%d/%m/%Y')}"
        assert first.issue.start_date == first.date
        assert recurrence.process(rec.id) is None  # deuxième passage : rien
        assert recurrence.run_all()["created"] == 0
        assert Issue.issue_objects.filter(project=project).count() == 1
        rec.refresh_from_db()
        assert (rec.occurrences_count, rec.next_date) == (1, first.date + timedelta(days=1))

    def test_occurrence_deja_enregistree_jamais_recreee(self, make_recurrence, project):
        rec = make_recurrence()
        RecurrenceOccurrence.objects.create(recurrence=rec, date=rec.next_date)
        assert recurrence.process(rec.id) is None
        assert not Issue.issue_objects.filter(project=project).exists()

    def test_rattrapage_ne_cree_que_la_plus_recente(self, make_recurrence, project):
        today = services.project_today(project)
        rec = make_recurrence(start_date=today - timedelta(days=3), due_in_days=2)
        rec.next_date = today - timedelta(days=3)
        rec.save()
        occurrence = recurrence.process(rec.id)
        assert occurrence.date == today and occurrence.issue.target_date == today + timedelta(days=2)
        statuses = dict(rec.occurrences.values_list("date", "status"))
        assert sorted(statuses.values()) == ["created", "skipped", "skipped", "skipped"]

    def test_a_venir_ne_cree_rien(self, make_recurrence, project):
        rec = make_recurrence(start_date=services.project_today(project) + timedelta(days=2))
        assert recurrence.process(rec.id) is None

    def test_fuseau_du_projet(self, make_recurrence, project):
        project.timezone = "Pacific/Kiritimati"  # UTC+14
        project.save()
        rec = make_recurrence(start_date=date(2027, 1, 2))
        # 1er janvier 2027 à 11 h UTC = 2 janvier 1 h à Kiritimati : l'occurrence est due.
        now = pytz.UTC.localize(datetime(2027, 1, 1, 11, 0))
        assert recurrence.process(rec.id, now=now).date == date(2027, 1, 2)

    def test_limite_d_occurrences(self, make_recurrence):
        rec = make_recurrence(occurrence_limit=1)
        assert recurrence.process(rec.id) is not None
        rec.refresh_from_db()
        assert rec.next_date is None

    def test_auteur_parti_met_en_pause(self, make_recurrence, project, create_user):
        rec = make_recurrence()
        ProjectMember.objects.filter(project=project, member=create_user).update(is_active=False)
        assert recurrence.process(rec.id) is None
        rec.refresh_from_db()
        assert rec.is_active is False

    def test_desactivee_ne_cree_rien(self, make_recurrence):
        rec = make_recurrence()
        Recurrence.objects.filter(id=rec.id).update(is_active=False)
        assert recurrence.process(rec.id) is None

    @pytest.mark.parametrize(
        "fields, message",
        [
            ({"frequency": "weekly", "weekdays": []}, "jour de la semaine"),
            ({"frequency": "monthly", "month_day": None}, "jour du mois"),
            ({"end_date": date(2000, 1, 1)}, "date de fin"),
            ({"template_data": {"priority": "low"}}, "titre"),
        ],
    )
    def test_refus(self, make_recurrence, fields, message):
        with pytest.raises(services.TemplateError, match=message):
            make_recurrence(**fields)

    def test_tache_planifiee_inscrite_une_seule_fois(self, db):
        from django_celery_beat.models import PeriodicTask

        register_periodic_task(sender=None)
        register_periodic_task(sender=None)
        task = PeriodicTask.objects.get(name=PERIODIC_TASK_NAME)
        assert task.task == "plane_plus.templates.tasks.run_recurrences" and task.enabled


# --- API plus -------------------------------------------------------------------------------


@pytest.mark.contract
class TestApi:
    def test_creer_lister_utiliser_un_modele_de_tache(self, session_client, member_client, workspace, project, states):
        response = session_client.post(
            purl(workspace, project, "templates/"),
            {
                "name": "Anomalie",
                "template_type": "work_item",
                "template_data": {"name": "Anomalie : ", "priority": "high"},
            },
            format="json",
        )
        assert response.status_code == 201, response.json()
        template_id = response.json()["id"]
        listed = member_client.get(purl(workspace, project, "templates/?type=work_item&include_workspace=1")).json()
        assert [t["id"] for t in listed] == [template_id]
        used = member_client.post(
            purl(workspace, project, f"templates/{template_id}/use/"), {"name": "Écran noir"}, format="json"
        )
        assert used.status_code == 201, used.json()
        assert SdkV2WorkItem.model_validate(used.json()).identifier == "PRJ-1"

    def test_modifier_fusionne_template_data(self, session_client, workspace, project):
        template = make_template(workspace, project, "work_item", {"name": "A", "priority": "low"})
        response = session_client.patch(
            purl(workspace, project, f"templates/{template.id}/"),
            {"template_data": {"priority": "urgent"}},
            format="json",
        )
        assert response.json()["template_data"] == {"name": "A", "priority": "urgent"}

    def test_erreur_metier_en_400(self, session_client, workspace, project):
        response = session_client.post(
            purl(workspace, project, "templates/"),
            {"name": "X", "template_type": "work_item", "template_data": {"priority": "énorme"}},
            format="json",
        )
        assert response.status_code == 400 and "Priorité inconnue" in response.json()["error"]

    def test_sous_taches_apres_le_formulaire_de_plane(self, member_client, workspace, project, create_user):
        template = make_template(
            workspace, project, "work_item", {"name": "P", "sub_work_items": [{"name": "S1"}, {"name": "S2"}]}
        )
        parent = services.create_work_item(project, {"name": "Créée par le formulaire"}, create_user)
        response = member_client.post(
            purl(workspace, project, f"templates/{template.id}/sub-work-items/"),
            {"parent_id": str(parent.id)},
            format="json",
        )
        assert response.status_code == 201, response.json()
        assert [w["parent_id"] for w in response.json()] == [str(parent.id)] * 2

    def test_enregistrer_une_tache_et_une_page_comme_modele(self, session_client, workspace, project, create_user):
        issue = services.create_work_item(project, {"name": "Source", "priority": "low"}, create_user)
        response = session_client.post(
            purl(workspace, project, f"work-items/{issue.id}/save-as-template/"), {}, format="json"
        )
        assert response.status_code == 201 and response.json()["template_data"]["priority"] == "low"
        page = services.create_page(project, {"name": "Procédure", "description_html": "<p>1. 2. 3.</p>"}, create_user)
        response = session_client.post(
            purl(workspace, project, f"pages/{page.id}/save-as-template/"), {"name": "Procédure type"}, format="json"
        )
        assert response.status_code == 201 and response.json()["name"] == "Procédure type"

    def test_page_depuis_un_modele_de_l_espace(self, member_client, session_client, workspace, project):
        response = session_client.post(
            wurl(workspace, "templates/"),
            {"name": "Réunion", "template_type": "page", "template_data": {"description_html": "<p>Présents</p>"}},
            format="json",
        )
        assert response.status_code == 201, response.json()
        used = member_client.post(
            wurl(workspace, f"templates/{response.json()['id']}/use/"), {"project_id": str(project.id)}, format="json"
        )
        assert used.status_code == 201, used.json()
        assert Page.objects.get(id=used.json()["id"]).name == "Réunion"

    def test_projet_depuis_un_modele_et_erreurs_de_plane(self, member_client, session_client, workspace, project):
        source = session_client.post(purl(workspace, project, "save-as-template/"), {"name": "Base"}, format="json")
        assert source.status_code == 201, source.json()
        use = wurl(workspace, f"templates/{source.json()['id']}/use/")
        created = member_client.post(use, {"name": "Nouveau", "identifier": "nouv"}, format="json")
        assert created.status_code == 201, created.json()
        assert created.json()["identifier"] == "NOUV"
        taken = member_client.post(use, {"name": "Nouveau", "identifier": "AUTRE"}, format="json")
        assert taken.status_code == 400
        assert taken.json()["error"] == "Ce nom de projet est déjà utilisé."
        assert "PROJECT_NAME_ALREADY_EXIST" in str(taken.json()["name"])  # codes lus par le formulaire de Plane

    def test_recurrence_cree_la_premiere_tache_tout_de_suite(self, member_client, workspace, project):
        today = services.project_today(project)
        response = member_client.post(
            purl(workspace, project, "recurrences/"),
            {
                "frequency": "weekly",
                "weekdays": [today.weekday()],
                "start_date": today.isoformat(),
                "due_in_days": 1,
                "template_data": {"name": "Sauvegardes", "priority": "high"},
            },
            format="json",
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["created_issue_id"] is not None and body["occurrences_count"] == 1
        assert body["next_date"] == (today + timedelta(days=7)).isoformat()
        assert body["summary"].startswith("Toutes les semaines")
        listed = member_client.get(purl(workspace, project, "recurrences/")).json()
        assert listed[0]["last_occurrences"][0]["issue_identifier"] == "PRJ-1"

    def test_recurrence_depuis_un_modele_puis_pause(self, member_client, workspace, project):
        template = make_template(workspace, project, "work_item", {"priority": "low"}, name="Relevé des compteurs")
        start = services.project_today(project) + timedelta(days=3)
        created = member_client.post(
            purl(workspace, project, "recurrences/"),
            {"frequency": "monthly", "month_day": 31, "start_date": start.isoformat(), "template_id": str(template.id)},
            format="json",
        )
        assert created.status_code == 201, created.json()
        assert created.json()["template_data"]["name"] == "Relevé des compteurs"
        rid = created.json()["id"]
        paused = member_client.patch(
            purl(workspace, project, f"recurrences/{rid}/"), {"is_active": False}, format="json"
        )
        assert paused.json()["upcoming_dates"] == []
        assert member_client.delete(purl(workspace, project, f"recurrences/{rid}/")).status_code == 204

    def test_recurrence_invalide(self, member_client, workspace, project):
        response = member_client.post(
            purl(workspace, project, "recurrences/"),
            {"frequency": "weekly", "weekdays": [], "start_date": "2027-01-01", "template_data": {"name": "X"}},
            format="json",
        )
        assert response.status_code == 400 and "jour de la semaine" in response.json()["error"]


@pytest.mark.contract
class TestDroits:
    def test_membre_ne_gere_pas_les_modeles_du_projet(self, member_client, workspace, project):
        template = make_template(workspace, project, "work_item", {"name": "A"})
        assert (
            member_client.post(
                purl(workspace, project, "templates/"), {"name": "B", "template_type": "page"}, format="json"
            ).status_code
            == 403
        )
        assert (
            member_client.patch(
                purl(workspace, project, f"templates/{template.id}/"), {"name": "C"}, format="json"
            ).status_code
            == 403
        )
        assert member_client.delete(purl(workspace, project, f"templates/{template.id}/")).status_code == 403

    def test_membre_ne_gere_pas_les_modeles_de_l_espace(self, member_client, workspace):
        response = member_client.post(
            wurl(workspace, "templates/"), {"name": "B", "template_type": "page"}, format="json"
        )
        assert response.status_code == 403

    def test_invite_n_utilise_pas_les_modeles(self, guest_client, workspace, project):
        template = make_template(workspace, project, "work_item", {"name": "A"})
        assert guest_client.get(purl(workspace, project, "templates/")).status_code == 403
        assert guest_client.post(purl(workspace, project, f"templates/{template.id}/use/")).status_code == 403
        assert guest_client.get(purl(workspace, project, "recurrences/")).status_code == 403

    def test_non_membre_du_projet(self, outsider_client, workspace, project):
        template = make_template(workspace, None, "work_item", {"name": "A"})
        assert outsider_client.get(purl(workspace, project, "templates/")).status_code == 403
        response = outsider_client.post(
            wurl(workspace, f"templates/{template.id}/use/"), {"project_id": str(project.id)}, format="json"
        )
        assert response.status_code == 400 and "membre" in response.json()["error"]
        # Les modèles d'un projet dont il n'est pas membre n'apparaissent pas dans la vue large.
        make_template(workspace, project, "page", {"name": "P"})
        listed = outsider_client.get(wurl(workspace, "templates/?include_projects=1")).json()
        assert [t["name"] for t in listed] == ["Modèle"]

    def test_hors_espace(self, stranger_client, workspace, project):
        assert stranger_client.get(wurl(workspace, "templates/")).status_code == 403
        assert stranger_client.get(purl(workspace, project, "templates/")).status_code == 403

    def test_autre_espace_introuvable(self, session_client, workspace, project, create_user):
        other_ws = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-espace")
        WorkspaceMember.objects.create(workspace=other_ws, member=create_user, role=20)
        foreign = make_template(other_ws, None, "work_item", {"name": "Ailleurs"})
        assert session_client.get(wurl(workspace, f"templates/{foreign.id}/")).status_code == 404
        response = session_client.post(purl(workspace, project, f"templates/{foreign.id}/use/"))
        assert response.status_code == 404

    def test_enregistrer_un_projet_reserve_aux_administrateurs_de_l_espace(self, member_client, workspace, project):
        ProjectMember.objects.filter(project=project, member=member_client.user).update(role=20)
        assert member_client.post(purl(workspace, project, "save-as-template/"), {}, format="json").status_code == 403


# --- Clé d'API et routes du SDK --------------------------------------------------------------


@pytest.mark.contract
class TestApiParCleApi:
    def test_cle_api_lecture_et_ecriture(self, api_key_client, workspace, project):
        created = api_key_client.post(
            purl(workspace, project, "templates/"), {"name": "Par clé", "template_type": "work_item"}, format="json"
        )
        assert created.status_code == 201, created.json()
        used = api_key_client.post(purl(workspace, project, f"templates/{created.json()['id']}/use/"))
        assert used.status_code == 201 and used.json()["name"] == "Par clé"
        assert api_key_client.get(purl(workspace, project, "recurrences/")).status_code == 200

    def test_sans_authentification_refuse(self, api_client, workspace, project):
        assert api_client.get(purl(workspace, project, "templates/")).status_code in (401, 403)

    def test_cle_invalide_refusee(self, api_client, workspace, project):
        api_client.credentials(HTTP_X_API_KEY="plane_api_cle_inexistante")
        assert api_client.get(wurl(workspace, "templates/")).status_code in (401, 403)


@pytest.mark.contract
class TestSdkV2:
    """Requêtes exactes de plane.api.v2.work_item_templates (ProjectWorkItemTemplates, WorkspaceWorkItemTemplates)."""

    def base(self, workspace, project=None):
        return f"/api/v2/workspaces/{workspace.slug}/" + (f"projects/{project.id}/" if project else "")

    def test_cycle_complet_projet(self, api_key_client, workspace, project, states):
        base = self.base(workspace, project) + "work-item-templates/"
        # create(slug, project, CreateWorkItemTemplate(name, template_data=WorkItemTemplateData(name, priority)))
        body = {"name": "Bogue", "template_data": {"name": "Bogue :", "priority": "high", "state": "En cours"}}
        created = api_key_client.post(base, body, format="json")
        assert created.status_code == 201, created.json()
        template = SdkV2WorkItemTemplate.model_validate(created.json())
        # list(slug, project, per_page=1) -> OffsetPage
        api_key_client.post(base, {"name": "Second", "template_data": {"name": "S"}}, format="json")
        page = SdkOffsetPage.model_validate(api_key_client.get(base + "?per_page=1&order_by=name").json())
        assert (page.total_count, page.next, page.data[0].name) == (2, 1, "Bogue")
        # retrieve, update (PATCH), use, delete
        assert (
            SdkV2WorkItemTemplate.model_validate(api_key_client.get(f"{base}{template.id}/").json()).id == template.id
        )
        updated = api_key_client.patch(f"{base}{template.id}/", {"is_published": False}, format="json")
        assert SdkV2WorkItemTemplate.model_validate(updated.json()).is_published is False
        used = api_key_client.post(f"{base}{template.id}/use/", {"name": "Lenteur"}, format="json")
        assert used.status_code == 201, used.json()
        work_item = SdkV2WorkItem.model_validate(used.json())
        assert (work_item.name, work_item.priority, work_item.state_id) == (
            "Lenteur",
            "high",
            str(states["En cours"].id),
        )
        assert api_key_client.delete(f"{base}{template.id}/").status_code == 204

    def test_espace(self, api_key_client, workspace):
        base = self.base(workspace) + "work-item-templates/"
        created = api_key_client.post(base, {"name": "Commun", "template_data": {"name": "C"}}, format="json")
        assert created.status_code == 201, created.json()
        page = SdkOffsetPage.model_validate(api_key_client.get(base).json())
        assert [t.name for t in page.data] == ["Commun"] and page.next is None


@pytest.mark.contract
class TestSdkV1EtOutilMcpOfficiel:
    """Requêtes exactes de plane.api.project_templates et plane.api.workspace_templates (outil MCP `template`)."""

    def test_modeles_de_projet(self, api_key_client, workspace, project):
        base = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/"
        for segment in ("workitems", "pages"):
            # outil template(action=create, kind, project_id, name, description, template_data)
            created = api_key_client.post(
                f"{base}{segment}/templates/",
                {"name": f"T-{segment}", "short_description": "Résumé", "template_data": {"name": "X"}},
                format="json",
            )
            assert created.status_code == 201, created.json()
            template = SdkV1ProjectTemplate.model_validate(created.json())
            assert template.project == str(project.id)
            listed = api_key_client.get(f"{base}{segment}/templates/").json()
            assert [SdkV1ProjectTemplate.model_validate(t).name for t in listed] == [f"T-{segment}"]
            # le SDK v1 modifie un modèle de tâche sans « / » final
            suffix = "" if segment == "workitems" else "/"
            updated = api_key_client.patch(
                f"{base}{segment}/templates/{template.id}{suffix}",
                {"template_data": {"priority": "low"}},
                format="json",
            )
            assert updated.status_code == 200, updated.content
            assert updated.json()["template_data"] == {"name": "X", "priority": "low"}
            assert api_key_client.delete(f"{base}{segment}/templates/{template.id}/").status_code == 204

    def test_modeles_de_l_espace_et_vue_large(self, api_key_client, workspace, project):
        base = f"/api/v1/workspaces/{workspace.slug}/"
        make_template(workspace, project, "work_item", {"name": "Du projet"}, name="Du projet")
        # workitem : description_html ; project : description (choix de _payload dans l'outil MCP)
        created = api_key_client.post(
            f"{base}workitems/templates/", {"name": "De l'espace", "description_html": "<p>Résumé</p>"}, format="json"
        )
        assert created.status_code == 201, created.json()
        listed = [
            SdkV1WorkspaceTemplate.model_validate(t) for t in api_key_client.get(f"{base}workitems/templates/").json()
        ]
        assert {(t.name, t.model_extra["project"]) for t in listed} == {
            ("De l'espace", None),
            ("Du projet", str(project.id)),
        }
        project_template = api_key_client.post(
            f"{base}projects/templates/",
            {"name": "Support", "description": "Projet de support", "template_data": {"cycle_view": True}},
            format="json",
        )
        assert project_template.status_code == 201, project_template.json()
        assert SdkV1WorkspaceTemplate.model_validate(project_template.json()).description == "Projet de support"
        tid = project_template.json()["id"]
        assert (
            api_key_client.patch(f"{base}projects/templates/{tid}/", {"name": "Support N2"}, format="json").status_code
            == 200
        )
        assert [t["name"] for t in api_key_client.get(f"{base}projects/templates/").json()] == ["Support N2"]
        assert api_key_client.delete(f"{base}projects/templates/{tid}/").status_code == 204

    def test_modele_de_projet_refuse_dans_un_projet(self, api_key_client, workspace, project):
        response = api_key_client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/projects/templates/",
            {"name": "X"},
            format="json",
        )
        assert response.status_code == 404


@pytest.mark.unit
def test_donnees_de_demonstration_idempotentes(workspace, project, states, create_user):
    from plane_plus.templates import demo

    ids = demo.run(create_user, workspace, [project])
    assert demo.run(create_user, workspace, [project]) == ids
    daily = Recurrence.objects.get(id=ids["templates_recurrence_ids"][1])
    assert daily.occurrences.filter(status=RecurrenceOccurrence.CREATED).count() == 4
    assert Template.objects.filter(workspace=workspace).count() == 6
    assert ids["templates_issue_identifier"].startswith("PRJ-")


@pytest.mark.contract
def test_lecture_par_l_espace_d_un_modele_de_projet_reservee_a_ses_membres(
    member_client, outsider_client, workspace, project
):
    template = make_template(workspace, project, "work_item", {"name": "Du projet"})
    assert member_client.get(wurl(workspace, f"templates/{template.id}/")).status_code == 200
    assert outsider_client.get(wurl(workspace, f"templates/{template.id}/")).status_code == 404
