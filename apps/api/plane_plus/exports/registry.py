# SPDX-License-Identifier: AGPL-3.0-only
"""Registre des types d'export : l'interface que les autres applications utilisent.

Une application qui veut proposer un export déclare un ExportKind dans son AppConfig.ready() :

    from django.conf import settings

    def ready(self):
        if "plane_plus.exports" in settings.INSTALLED_APPS:
            from plane_plus.exports.registry import ExportKind, register
            register(ExportKind(key="pages", label="Pages", formats=("md",), validate=..., render=...))

Deux façons de produire le fichier :
- `build(job) -> ExportTable | list[ExportTable]` : des tableaux ; la file les écrit dans le
  format demandé (CSV : un fichier, ou un zip s'il y a plusieurs tableaux ; XLSX : une feuille
  par tableau). C'est le cas des temps passés.
- `render(job) -> RenderedFile` : le type produit lui-même ses octets (Markdown, PDF, zip...),
  pour les formats que la file ne sait pas écrire. C'est ce que fera l'export des pages (lot 8).

`validate(user, workspace, params) -> dict` contrôle les droits et nettoie les paramètres au
moment de la demande (dans la requête HTTP). Il lève ExportError avec un message en français.
Les paramètres nettoyés sont enregistrés dans la demande et relus par `build` / `render` dans
le worker Celery : ils doivent donc être sérialisables en JSON.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any


class ExportError(Exception):
    """Demande refusée : le message est renvoyé tel quel à l'utilisateur."""


@dataclass
class ExportTable:
    """Un tableau à écrire : titre (nom de la feuille XLSX ou du fichier CSV), colonnes, lignes."""

    title: str
    columns: Sequence[str]
    rows: list[Sequence[Any]] = field(default_factory=list)


@dataclass
class RenderedFile:
    """Fichier déjà produit par un type d'export (`render`)."""

    file_name: str
    content: bytes
    content_type: str
    row_count: int = 0


@dataclass(frozen=True)
class ExportKind:
    key: str
    label: str
    validate: Callable[[Any, Any, dict], dict]
    formats: tuple[str, ...] = ("csv", "xlsx")
    build: Callable[[Any], "ExportTable | list[ExportTable]"] | None = None
    render: Callable[[Any], RenderedFile] | None = None
    # Nom du fichier sans extension (le format est ajouté par la file) ; reçoit la demande.
    file_stem: Callable[[Any], str] | None = None
    description: str = ""

    def __post_init__(self):
        if (self.build is None) == (self.render is None):
            raise ValueError(f"Type d'export « {self.key} » : fournir build OU render")


_KINDS: dict[str, ExportKind] = {}


def register(kind: ExportKind) -> ExportKind:
    """Déclare (ou remplace) un type d'export. Idempotent : ready() peut être rappelé."""
    _KINDS[kind.key] = kind
    return kind


def get(key: str) -> ExportKind | None:
    return _KINDS.get(key)


def all_kinds() -> list[ExportKind]:
    return sorted(_KINDS.values(), key=lambda k: k.key)
