# SPDX-License-Identifier: AGPL-3.0-only
"""Point d'extension de plane-plus.

Plane l'appelle à deux endroits seulement (voir PATCHES.md) :
- plane/settings/common.py : extra_apps() complète INSTALLED_APPS ;
- plane/urls.py : extra_urlpatterns() ajoute les routes sous api/plus/<nom>/.

Ce module est importé pendant le chargement des réglages : il ne doit importer
aucun modèle Django.
"""

import importlib.util
import os

ENV_VAR = "PLANE_EXTRA_APPS"
PREFIX = "plane_plus."
URL_ROOT = "api/plus/"


def extra_apps(value=None):
    """Applications listées dans PLANE_EXTRA_APPS, séparées par des virgules.

    Seules les applications du paquet plane_plus sont acceptées : une faute de
    frappe doit faire échouer le démarrage, pas charger un module inattendu.
    """
    raw = os.environ.get(ENV_VAR, "") if value is None else value
    apps = []
    for name in (part.strip() for part in raw.split(",")):
        if not name:
            continue
        if not name.startswith(PREFIX) or name == PREFIX:
            raise ValueError(f"{ENV_VAR} : « {name} » n'est pas une application plane_plus.<nom>")
        if importlib.util.find_spec(name) is None:
            raise ValueError(f"{ENV_VAR} : l'application « {name} » est introuvable")
        if name not in apps:
            apps.append(name)
    return apps


def url_prefix(app_name):
    """Préfixe d'URL d'une application : plane_plus.worklogs -> api/plus/worklogs/."""
    return f"{URL_ROOT}{app_name.removeprefix(PREFIX)}/"


def extra_urlpatterns(app_names=None):
    """Routes des applications activées qui ont un module urls."""
    from django.conf import settings
    from django.urls import include, path

    names = settings.PLANE_EXTRA_APPS if app_names is None else app_names
    patterns = [
        path(url_prefix(name), include(f"{name}.urls"))
        for name in names
        if importlib.util.find_spec(f"{name}.urls") is not None
    ]
    # Routes compatibles avec l'API de la version payante de Plane (chemins du SDK plane-sdk,
    # ex. api/v2/workspaces/<slug>/projects/<id>/work-item-templates/) : le SDK et le serveur MCP
    # officiels fonctionnent alors sans modification. Montées à la racine, avant les routes de Plane ;
    # une application n'y déclare que des chemins que Plane open source ne sert pas.
    patterns += [
        path("", include(f"{name}.public_urls"))
        for name in names
        if importlib.util.find_spec(f"{name}.public_urls") is not None
    ]
    return patterns
