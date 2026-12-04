# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

WS = "workspaces/<str:slug>/"
PROJECT = WS + "projects/<uuid:project_id>/"
ISSUE = PROJECT + "issues/<uuid:issue_id>/"

urlpatterns = [
    path(ISSUE + "worklogs/", views.IssueWorklogsEndpoint.as_view(), name="plus-issue-worklogs"),
    path(ISSUE + "worklogs/<uuid:worklog_id>/", views.IssueWorklogDetailEndpoint.as_view(), name="plus-issue-worklog"),
    path(PROJECT + "timesheet/", views.ProjectTimesheetEndpoint.as_view(), name="plus-project-timesheet"),
    path(WS + "access/", views.AccessEndpoint.as_view(), name="plus-worklogs-access"),
    path(WS + "timesheet/", views.TimesheetEndpoint.as_view(), name="plus-timesheet"),
    path(WS + "timesheet/submit/", views.TimesheetSubmitEndpoint.as_view(), name="plus-timesheet-submit"),
    path(WS + "timesheet/withdraw/", views.TimesheetWithdrawEndpoint.as_view(), name="plus-timesheet-withdraw"),
    path(WS + "approvals/", views.ApprovalsEndpoint.as_view(), name="plus-approvals"),
    path(WS + "submissions/<uuid:submission_id>/", views.SubmissionEndpoint.as_view(), name="plus-submission"),
    path(
        WS + "submissions/<uuid:submission_id>/<str:action>/",
        views.SubmissionDecisionEndpoint.as_view(),
        name="plus-submission-decision",
    ),
]
