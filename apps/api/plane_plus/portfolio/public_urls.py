# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3 que Plane open source ne sert pas, montés à la racine avant Plane.

- v1 (plane/api/teamspaces, initiatives, releases ; workspaces.get_features) : outils MCP officiels
  initiative, release, release_label, release_tag et workspace (get_features / update_features) ;
- v2 (plane/api/v2/teamspaces, initiatives, dashboards, releases) : client v2 et outil MCP officiel dashboard.
"""

from .routes import V1, V2, patterns

urlpatterns = patterns("api/v1/workspaces/<str:slug>/", V1, "plus-sdk-v1-portfolio") + patterns(
    "api/v2/workspaces/<str:slug>/", V2, "plus-sdk-v2-portfolio"
)
