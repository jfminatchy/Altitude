# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3 v1 (plane/api/customers/), montés à la racine avant ceux de Plane,
qui ne les sert pas : outils MCP officiels customer, customer_property et customer_request."""

from .routes import patterns

urlpatterns = patterns("api/v1/workspaces/<str:slug>/", "plus-sdk-v1")
