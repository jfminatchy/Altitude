# SPDX-License-Identifier: AGPL-3.0-only
"""Tests du point d'extension (plane_plus/extension.py et ses deux branchements)."""

import pytest
from django.conf import settings
from django.urls import get_resolver, resolve

from plane_plus.extension import extra_apps, extra_urlpatterns, url_prefix

pytestmark = pytest.mark.unit


class TestExtraApps:
    def test_vide_par_defaut(self):
        assert extra_apps("") == []

    def test_liste_separee_par_virgules_sans_doublon(self):
        assert extra_apps(" plane_plus.core, ,plane_plus.core") == ["plane_plus.core"]

    @pytest.mark.parametrize("value", ["plane.app", "plane_plus.", "django.contrib.admin", "plane_plusx.core"])
    def test_refuse_une_application_hors_plane_plus(self, value):
        with pytest.raises(ValueError, match="plane_plus"):
            extra_apps(value)

    def test_refuse_une_application_introuvable(self):
        with pytest.raises(ValueError, match="introuvable"):
            extra_apps("plane_plus.nexiste_pas")


class TestUrls:
    def test_prefixe(self):
        assert url_prefix("plane_plus.worklogs") == "api/plus/worklogs/"

    def test_application_sans_urls_ignoree(self):
        # plane_plus.tests n'a pas de module urls
        assert extra_urlpatterns(["plane_plus.tests"]) == []

    def test_application_avec_urls(self):
        (pattern,) = extra_urlpatterns(["plane_plus.core"])
        assert str(pattern.pattern) == "api/plus/core/"


@pytest.mark.skipif(
    "plane_plus.core" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core",
)
@pytest.mark.contract
class TestBranchementDansPlane:
    """Vérifie que les deux modifications de Plane sont toujours en place."""

    def test_application_installee(self):
        assert "plane_plus.core" in settings.INSTALLED_APPS

    def test_route_resolue(self):
        assert resolve("/api/plus/core/status/").url_name == "plus-core-status"

    def test_routes_de_plane_intactes(self):
        routes = [str(p.pattern) for p in get_resolver().url_patterns]
        assert routes[0] == "api/plus/core/"
        assert {"api/", "api/v1/", "auth/"} <= set(routes)

    @pytest.mark.django_db
    def test_status_anonyme_refuse(self, api_client):
        assert api_client.get("/api/plus/core/status/").status_code in (401, 403)

    @pytest.mark.django_db
    def test_status_connecte(self, session_client):
        response = session_client.get("/api/plus/core/status/")
        assert response.status_code == 200
        assert response.json() == {
            "extensions": [name.removeprefix("plane_plus.") for name in settings.PLANE_EXTRA_APPS]
        }
