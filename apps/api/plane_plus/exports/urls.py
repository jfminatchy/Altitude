# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

WS = "workspaces/<str:slug>/"

urlpatterns = [
    path(WS + "kinds/", views.ExportKindsEndpoint.as_view(), name="plus-export-kinds"),
    path(WS + "jobs/", views.ExportJobsEndpoint.as_view(), name="plus-export-jobs"),
    path(WS + "jobs/<uuid:job_id>/", views.ExportJobDetailEndpoint.as_view(), name="plus-export-job"),
    path(WS + "jobs/<uuid:job_id>/download/", views.ExportJobDownloadEndpoint.as_view(), name="plus-export-download"),
]
