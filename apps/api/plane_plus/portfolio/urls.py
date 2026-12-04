# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/portfolio/ : front de plane-plus et outil MCP plus_project."""

from .routes import PLUS, patterns

urlpatterns = patterns("workspaces/<str:slug>/", PLUS, "plus-portfolio")
