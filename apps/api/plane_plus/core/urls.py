# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from .views import StatusView

urlpatterns = [
    path("status/", StatusView.as_view(), name="plus-core-status"),
]
