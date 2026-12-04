# SPDX-License-Identifier: AGPL-3.0-only
"""Comptes robots des automatisations et de GitHub (un par espace et par sorte).

Les modifications faites par une règle ou par un webhook GitHub sont attribuées à ces comptes
(`is_bot=True`, sans mot de passe utilisable, jamais membres de l'espace) : l'activité de la tâche
affiche « Automatisations » ou « GitHub » au lieu d'une personne.
"""

from plane.db.models import User

BOTS = {
    "automation": ("Automatisations", "PLUS_AUTOMATION"),
    "github": ("GitHub", "PLUS_GITHUB"),
}


def get_bot(workspace, kind: str = "automation") -> User:
    label, bot_type = BOTS[kind]
    key = f"{kind}-{workspace.id.hex[:16]}"
    user = User.objects.filter(username=f"plus-{key}").first()
    if user is not None:
        return user
    user = User(
        username=f"plus-{key}",
        email=f"{key}@bots.plane-plus.invalid",
        display_name=label,
        first_name=label,
        last_name="",
        is_bot=True,
        bot_type=bot_type,
        is_active=True,
        is_email_verified=True,
    )
    user.set_unusable_password()
    user.save()
    return user
