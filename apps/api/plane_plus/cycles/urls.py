# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>/"
CYCLE = PROJECT + "cycles/<uuid:cycle_id>/"

urlpatterns = [
    path(
        "workspaces/<str:slug>/active-cycles/", views.WorkspaceActiveCyclesEndpoint.as_view(), name="plus-active-cycles"
    ),
    path(PROJECT + "settings/", views.CycleAutomationSettingsEndpoint.as_view(), name="plus-cycle-settings"),
    path(CYCLE + "start/", views.CycleStartEndpoint.as_view(), name="plus-cycle-start"),
    path(CYCLE + "stop/", views.CycleStopEndpoint.as_view(), name="plus-cycle-stop"),
    path(CYCLE + "daily-progress/", views.CycleDailyProgressEndpoint.as_view(), name="plus-cycle-daily-progress"),
]
