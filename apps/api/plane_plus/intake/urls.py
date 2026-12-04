# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/intake/ : réglages des formulaires et de l'adresse e-mail d'un projet, demandeur d'une
demande entrante, et formulaire public (sans connexion)."""

from django.urls import path

from . import views

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>/"

urlpatterns = [
    path(PROJECT + "forms/", views.FormsEndpoint.as_view(), name="plus-intake-forms"),
    path(PROJECT + "forms/<uuid:form_id>/", views.FormDetailEndpoint.as_view(), name="plus-intake-form"),
    path(PROJECT + "email/", views.EmailSettingsEndpoint.as_view(), name="plus-intake-email"),
    path(PROJECT + "email/poll/", views.EmailPollEndpoint.as_view(), name="plus-intake-email-poll"),
    path(
        PROJECT + "issues/<uuid:issue_id>/requester/",
        views.WorkItemRequesterEndpoint.as_view(),
        name="plus-intake-requester",
    ),
    path("public/forms/<str:token>/", views.PublicFormView.as_view(), name="plus-intake-public-form"),
    path("public/forms/<str:token>/submit/", views.PublicFormSubmitView.as_view(), name="plus-intake-public-submit"),
]
