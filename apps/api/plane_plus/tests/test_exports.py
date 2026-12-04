# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 3 (3.6) : file d'export (plane_plus.exports) et exports des temps passés."""

import csv
import io
import zipfile
from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.conf import settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, WorkspaceMember

pytestmark = pytest.mark.skipif(
    not {"plane_plus.exports", "plane_plus.worklogs"} <= set(settings.PLANE_EXTRA_APPS),
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.worklogs,plane_plus.exports",
)

if {"plane_plus.exports", "plane_plus.worklogs"} <= set(settings.PLANE_EXTRA_APPS):
    from plane_plus.exports import registry, services, storage, tasks
    from plane_plus.exports.apps import PERIODIC_TASK_NAME, register_periodic_task
    from plane_plus.exports.models import ExportJob
    from plane_plus.exports.registry import ExportError, ExportKind, ExportTable, RenderedFile
    from plane_plus.worklogs import services as worklogs


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@exemple.fr", username=f"{prefix}_{uid}", display_name=prefix)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="À faire", project=project, workspace=workspace, group="unstarted", default=True)
    return project


@pytest.fixture
def member(workspace, project):
    user = make_user("membre")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
    return user


@pytest.fixture
def issues(project):
    return [
        Issue.objects.create(name=name, project=project, workspace=project.workspace, priority="high")
        for name in ("Maquette", "Intégration", "Sans temps")
    ]


@pytest.fixture
def logged(issues, create_user, member, project):
    today = worklogs.project_today(project)
    worklogs.create_worklog(issues[0], create_user, 90, "Ébauche ; maquette", day=today - timedelta(days=1))
    worklogs.create_worklog(issues[0], member, 30, "=SOMME(A1)", day=today)
    worklogs.create_worklog(issues[1], member, 45, "", day=today)
    return today


@pytest.fixture
def uploaded():
    """Remplace le dépôt S3 : garde le contenu déposé pour le relire."""
    files = {}

    def fake_upload(key, content, content_type):
        files[key] = (content, content_type)
        return True

    with mock.patch.object(storage, "upload", side_effect=fake_upload):
        yield files


def job_for(user, workspace, kind, file_format="csv", params=None):
    cleaned = registry.get(kind).validate(user, workspace, params or {})
    return ExportJob.objects.create(
        workspace=workspace, requested_by=user, kind=kind, format=file_format, params=cleaned
    )


def read_csv(content: bytes):
    text = content.decode("utf-8")
    assert text.startswith("﻿")
    return list(csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=";"))


# --- Registre et file ---------------------------------------------------------------------


@pytest.mark.unit
class TestRegistre:
    def test_build_ou_render_obligatoire(self):
        with pytest.raises(ValueError):
            ExportKind(key="x", label="X", validate=lambda u, w, p: p)
        with pytest.raises(ValueError):
            ExportKind(key="x", label="X", validate=lambda u, w, p: p, build=lambda j: None, render=lambda j: None)

    def test_types_des_temps_declares(self):
        keys = {k.key for k in registry.all_kinds()}
        assert {"worklogs", "work_items_time"} <= keys

    def test_tache_de_menage_inscrite_par_migrate(self, db):
        from django_celery_beat.models import PeriodicTask

        register_periodic_task(sender=None)
        register_periodic_task(sender=None)
        task = PeriodicTask.objects.get(name=PERIODIC_TASK_NAME)
        assert task.task == "plane_plus.exports.tasks.purge_expired_exports" and task.enabled

    def test_type_inconnu_ou_format_refuse(self, workspace, create_user, project):
        with pytest.raises(ExportError, match="inconnu"):
            services.request_export(create_user, workspace, "bidon", "csv", {})
        with pytest.raises(ExportError, match="Format"):
            services.request_export(create_user, workspace, "worklogs", "pdf", {})

    def test_limite_des_exports_en_attente(self, workspace, create_user, project):
        for _ in range(services.MAX_PENDING_PER_USER):
            ExportJob.objects.create(workspace=workspace, requested_by=create_user, kind="worklogs", format="csv")
        with pytest.raises(ExportError, match="exports en cours"):
            services.request_export(create_user, workspace, "worklogs", "csv", {})

    def test_demande_mise_en_file_apres_validation(
        self, workspace, create_user, project, django_capture_on_commit_callbacks
    ):
        with mock.patch.object(tasks.run_export, "delay") as delay:
            with django_capture_on_commit_callbacks(execute=True):
                job = services.request_export(
                    create_user,
                    workspace,
                    "worklogs",
                    "XLSX",
                    {"date_from": "2026-11-01", "project_ids": [str(project.id)]},
                )
        delay.assert_called_once_with(str(job.id))
        assert (job.status, job.format, job.params["date_from"]) == ("queued", "xlsx", "2026-11-01")

    def test_type_qui_produit_ses_propres_octets(self, workspace, create_user, uploaded):
        """Interface prévue pour les exports de pages du lot 8 : render() au lieu de build()."""
        registry.register(
            ExportKind(
                key="essai_render",
                label="Essai",
                formats=("md",),
                validate=lambda user, ws, params: {"titre": params.get("titre", "")},
                render=lambda job: RenderedFile("page.md", f"# {job.params['titre']}".encode(), "text/markdown", 1),
            )
        )
        job = ExportJob.objects.create(
            workspace=workspace, requested_by=create_user, kind="essai_render", format="md", params={"titre": "Bonjour"}
        )
        services.produce(job)
        assert job.status == "completed" and job.file_name == "page.md"
        assert list(uploaded.values())[0] == (b"# Bonjour", "text/markdown")

    def test_plusieurs_tableaux_en_csv_donnent_un_zip(self, workspace, create_user, uploaded):
        registry.register(
            ExportKind(
                key="essai_zip",
                label="Essai",
                validate=lambda user, ws, params: {},
                build=lambda job: [ExportTable("Un", ["a"], [[1]]), ExportTable("Deux", ["b"], [[2], [3]])],
            )
        )
        job = ExportJob.objects.create(workspace=workspace, requested_by=create_user, kind="essai_zip", format="csv")
        services.produce(job)
        content, content_type = list(uploaded.values())[0]
        assert job.file_name.endswith(".zip") and content_type == "application/zip" and job.row_count == 3
        assert sorted(zipfile.ZipFile(io.BytesIO(content)).namelist()) == ["Deux.csv", "Un.csv"]

    def test_echec_lisible(self, workspace, create_user, project):
        job = job_for(create_user, workspace, "worklogs")
        with mock.patch.object(storage, "upload", return_value=False):
            services.produce(job)
        assert job.status == "failed" and "stockage" in job.error

    def test_erreur_inattendue_masquee(self, workspace, create_user, project):
        import dataclasses

        job = job_for(create_user, workspace, "worklogs")

        def boom(job):
            raise RuntimeError("secret interne")

        broken = dataclasses.replace(registry.get("worklogs"), build=boom)
        with mock.patch.object(registry, "get", return_value=broken):
            services.produce(job)
        assert job.status == "failed" and "secret" not in job.error

    def test_tache_celery_ignore_une_demande_deja_traitee(self, workspace, create_user, project, uploaded):
        job = job_for(create_user, workspace, "worklogs")
        tasks.run_export(str(job.id))
        job.refresh_from_db()
        assert job.status == "completed"
        tasks.run_export(str(job.id))
        assert len(uploaded) == 1

    def test_menage_des_fichiers_expires(self, workspace, create_user):
        old = ExportJob.objects.create(
            workspace=workspace,
            requested_by=create_user,
            kind="worklogs",
            format="csv",
            status="completed",
            file_key="k/old.csv",
            expires_at=timezone.now() - timedelta(hours=1),
        )
        fresh = ExportJob.objects.create(
            workspace=workspace,
            requested_by=create_user,
            kind="worklogs",
            format="csv",
            status="completed",
            file_key="k/new.csv",
            expires_at=timezone.now() + timedelta(days=3),
        )
        with mock.patch.object(storage, "delete", return_value=True) as delete:
            assert tasks.purge_expired_exports() == 1
        delete.assert_called_once_with(["k/old.csv"])
        old.refresh_from_db()
        fresh.refresh_from_db()
        assert (old.status, old.file_key, fresh.status) == ("expired", "", "completed")
        with pytest.raises(ExportError, match="expiré"):
            services.download_link(old)

    def test_depot_reel_dans_le_stockage(self, workspace, create_user, project, logged):
        """Dépôt dans le MinIO de l'environnement de test, avec la classe S3Storage de Plane."""
        job = job_for(create_user, workspace, "worklogs")
        try:
            services.produce(job)
        except Exception:  # noqa: BLE001
            pytest.skip("stockage S3 indisponible")
        if job.status != "completed":
            pytest.skip(f"stockage S3 indisponible : {job.error}")
        assert job.file_key.startswith(f"{workspace.id}/plus-exports/{job.id}/")
        assert services.download_link(job).startswith("http")


# --- Exports des temps passés -------------------------------------------------------------


@pytest.mark.unit
class TestExportsDesTemps:
    def test_temps_passes_en_csv(self, workspace, create_user, logged, uploaded):
        job = services.produce(job_for(create_user, workspace, "worklogs", "csv"))
        assert job.status == "completed" and job.row_count == 3 and job.file_name.endswith(".csv")
        rows = read_csv(list(uploaded.values())[0][0])
        assert rows[0][:3] == ["Date", "Semaine du", "Projet"]
        assert len(rows) == 4
        descriptions = {r[9] for r in rows[1:]}
        assert "Ébauche ; maquette" in descriptions
        assert "'=SOMME(A1)" in descriptions  # protection contre l'injection de formules (brique de Plane)
        assert {r[10] for r in rows[1:]} == {"Non soumise"}

    def test_un_membre_nexporte_que_son_temps(self, workspace, member, logged, uploaded):
        services.produce(job_for(member, workspace, "worklogs"))
        rows = read_csv(list(uploaded.values())[0][0])
        assert len(rows) == 3 and {r[5] for r in rows[1:]} == {"membre"}

    def test_filtres_personne_et_periode(self, workspace, create_user, member, logged, uploaded):
        params = {"user_ids": [str(member.id)], "date_from": logged.isoformat(), "date_to": logged.isoformat()}
        job = services.produce(job_for(create_user, workspace, "worklogs", "csv", params))
        assert job.row_count == 2

    def test_etat_de_validation_dans_lexport(self, workspace, create_user, member, project, issues, uploaded):
        monday = worklogs.week_start(worklogs.project_today(project)) - timedelta(days=7)
        worklogs.create_worklog(issues[0], member, 60, day=monday)
        worklogs.submit_week(workspace, member, monday)
        services.produce(job_for(create_user, workspace, "worklogs"))
        rows = read_csv(list(uploaded.values())[0][0])
        assert rows[1][10] == "En attente de validation"

    def test_taches_avec_leurs_temps_en_xlsx(self, workspace, create_user, logged, issues, uploaded):
        job = services.produce(job_for(create_user, workspace, "work_items_time", "xlsx"))
        content, content_type = list(uploaded.values())[0]
        assert job.file_name.endswith(".xlsx") and "spreadsheetml" in content_type
        sheet = load_workbook(io.BytesIO(content)).active
        assert sheet.title == "Tâches et temps"
        values = list(sheet.values)
        assert values[0][0] == "Tâche" and len(values) == 3
        totals = {row[1]: row[8] for row in values[1:]}
        assert totals == {"Maquette": 120, "Intégration": 45}

    def test_taches_sans_temps_incluses_sur_demande(self, workspace, create_user, logged, issues, uploaded):
        job = services.produce(
            job_for(create_user, workspace, "work_items_time", "csv", {"include_without_time": True})
        )
        rows = read_csv(list(uploaded.values())[0][0])
        assert job.row_count == 3 and {r[1]: r[8] for r in rows[1:]}["Sans temps"] == "0"

    def test_parametres_controles(self, workspace, member, project):
        kind = registry.get("worklogs")
        with pytest.raises(ExportError, match="précéder"):
            kind.validate(member, workspace, {"date_from": "2026-12-01", "date_to": "2026-11-01"})
        with pytest.raises(ExportError, match="AAAA-MM-JJ"):
            kind.validate(member, workspace, {"date_from": "hier"})
        with pytest.raises(ExportError, match="invalide"):
            kind.validate(member, workspace, {"project_ids": ["pas-un-uuid"]})
        with pytest.raises(ExportError, match="accès"):
            kind.validate(member, workspace, {"project_ids": [str(uuid4())]})
        assert kind.validate(member, workspace, {"project_ids": str(project.id)})["project_ids"] == [str(project.id)]

    def test_non_membre_dun_projet(self, workspace):
        loner = make_user("seul")
        WorkspaceMember.objects.create(workspace=workspace, member=loner, role=15)
        with pytest.raises(ExportError, match="aucun projet"):
            registry.get("worklogs").validate(loner, workspace, {})


# --- API ----------------------------------------------------------------------------------


def url(workspace, suffix):
    return f"/api/plus/exports/workspaces/{workspace.slug}/{suffix}"


@pytest.mark.unit
class TestApi:
    def test_types_disponibles(self, session_client, workspace):
        response = session_client.get(url(workspace, "kinds/"))
        assert response.status_code == 200
        assert {"key": "worklogs", "label": "Temps passés", "formats": ["csv", "xlsx"]}.items() <= response.data[
            [k["key"] for k in response.data].index("worklogs")
        ].items()

    def test_demande_suivi_et_telechargement(
        self, session_client, workspace, project, logged, uploaded, django_capture_on_commit_callbacks
    ):
        with mock.patch.object(tasks.run_export, "delay", side_effect=tasks.run_export):
            with django_capture_on_commit_callbacks(execute=True):
                created = session_client.post(
                    url(workspace, "jobs/"), {"kind": "worklogs", "format": "xlsx", "params": {}}, format="json"
                )
        assert created.status_code == 201, created.data
        job_id = created.data["id"]
        detail = session_client.get(url(workspace, f"jobs/{job_id}/"))
        assert detail.data["status"] == "completed" and detail.data["kind_label"] == "Temps passés"
        assert detail.data["row_count"] == 3
        with mock.patch.object(storage, "download_url", return_value="https://stockage/fichier") as link:
            download = session_client.get(url(workspace, f"jobs/{job_id}/download/"))
        assert download.status_code == 200 and download.data["url"] == "https://stockage/fichier"
        assert link.call_args.args[1].endswith(".xlsx")
        assert [j["id"] for j in session_client.get(url(workspace, "jobs/")).data] == [job_id]

    def test_refus_lisible(self, session_client, workspace, project):
        response = session_client.post(url(workspace, "jobs/"), {"kind": "worklogs", "format": "pdf"}, format="json")
        assert response.status_code == 400 and "Format" in response.data["error"]

    def test_fichier_pas_encore_pret(self, session_client, workspace, create_user):
        job = ExportJob.objects.create(workspace=workspace, requested_by=create_user, kind="worklogs", format="csv")
        response = session_client.get(url(workspace, f"jobs/{job.id}/download/"))
        assert response.status_code == 400 and "pas encore prêt" in response.data["error"]

    def test_exports_des_autres_invisibles(self, workspace, create_user, member):
        job = ExportJob.objects.create(workspace=workspace, requested_by=create_user, kind="worklogs", format="csv")
        client = APIClient()
        client.force_authenticate(user=member)
        assert client.get(url(workspace, "jobs/")).data == []
        assert client.get(url(workspace, f"jobs/{job.id}/")).status_code == 404
        assert client.get(url(workspace, f"jobs/{job.id}/download/")).status_code == 404

    def test_invite_refuse(self, workspace, project):
        guest = make_user("invite")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        client = APIClient()
        client.force_authenticate(user=guest)
        assert client.get(url(workspace, "jobs/")).status_code == 403

    def test_cle_api_acceptee(self, api_key_client, workspace, project, django_capture_on_commit_callbacks):
        with mock.patch.object(tasks.run_export, "delay"):
            with django_capture_on_commit_callbacks(execute=True):
                response = api_key_client.post(
                    url(workspace, "jobs/"), {"kind": "work_items_time", "format": "csv"}, format="json"
                )
        assert response.status_code == 201
        assert api_key_client.get(url(workspace, "jobs/")).data[0]["kind"] == "work_items_time"
