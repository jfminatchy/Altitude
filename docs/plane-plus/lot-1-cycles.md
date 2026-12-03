# Lot 1 : cycles

Fait le 03/12/2026 sur la branche `plus` (Plane v1.5.1). Application serveur `plane_plus.cycles`, front dans `apps/web/plus/cycles/`.

## Ce que fait chaque fonctionnalité

| #   | Fonctionnalité              | Où la trouver                                       | Comportement                                                                                                                                                                                                                                                                                                                                             |
| --- | --------------------------- | --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.1 | Cycles en cours de l'espace | Barre latérale > Cycles (`/<espace>/active-cycles`) | Un bloc par projet dont l'utilisateur est membre actif et qui a un cycle en cours. Chaque bloc reprend le tableau de bord « cycle actif » de Plane (avancement, graphique, priorités). Réservé aux administrateurs et membres de l'espace, comme dans Plane.                                                                                             |
| 1.2 | Démarrer / arrêter          | Menu « … » d'un cycle                               | **Démarrer** (cycle à venir) : la date de début devient maintenant, la date de fin ne change pas. Refusé si un autre cycle du projet est en cours sur la période. **Arrêter** (cycle en cours) : la date de fin devient maintenant ; la fenêtre propose de reporter les tâches non terminées vers le prochain cycle (choix modifiable, ou aucun report). |
| 1.3 | Report automatique          | Réglages du projet > Automatisations                | Toutes les heures, chaque cycle terminé **après l'activation** voit ses tâches non terminées (backlog, à faire, en cours) passer au prochain cycle non terminé du projet. Un cycle n'est traité qu'une fois (journal `plus_cycle_transfer_logs`). Sans cycle suivant, nouvel essai l'heure d'après.                                                      |
| 1.4 | Planification automatique   | Réglages du projet > Automatisations                | Garde toujours N cycles à venir (2 par défaut), de durée fixe (14 jours), avec une pause éventuelle entre deux cycles. Ils s'enchaînent après le dernier cycle du projet, ou commencent aujourd'hui s'il n'y en a pas. Nom : modèle avec `{n}` (« Cycle {n} »). Ne crée jamais un cycle qui chevauche un cycle saisi à la main.                          |
| 1.5 | Avancement jour par jour    | Barre latérale d'un cycle (panneau d'analyse)       | Diagramme de flux cumulé : nombre de tâches du cycle par groupe d'état, un relevé par jour (dans le fuseau du projet). Le haut de la pile est le périmètre : les ajouts en cours de cycle se voient. Le jour en cours est calculé en direct.                                                                                                             |

Le report par l'arrêt manuel et le report automatique utilisent la fonction de Plane `transfer_cycle_issues`, qui enregistre aussi le bilan du cycle (`progress_snapshot`) et l'activité des tâches.

## Droits

| Action                                                             | Rôles du projet        |
| ------------------------------------------------------------------ | ---------------------- |
| Voir les cycles en cours, l'avancement jour par jour, les réglages | Administrateur, membre |
| Démarrer, arrêter                                                  | Administrateur, membre |
| Modifier les réglages d'automatisation                             | Administrateur         |

Les invités n'ont pas accès au graphique jour par jour : il donne des comptes globaux, comme le détail d'un cycle dans Plane, que les invités ne voient pas non plus.

## Tâche planifiée

`plane_plus.cycles.tasks.run_cycle_automations`, à la 5ᵉ minute de chaque heure. Elle est inscrite dans `django_celery_beat` par `migrate` (signal `post_migrate`). L'heure de passage tient compte du fait que chaque projet a son propre fuseau : un cycle finit à 23 h 59 heure du projet. Le worker et le beat doivent avoir `PLANE_EXTRA_APPS` avec `plane_plus.cycles`.

Une erreur sur un projet est journalisée (`plane.plus.cycles`) et n'empêche pas de traiter les autres.

## Données

| Table                            | Contenu                                                                                        |
| -------------------------------- | ---------------------------------------------------------------------------------------------- |
| `plus_cycle_automation_settings` | Réglages par projet (un par projet, créé au premier enregistrement)                            |
| `plus_cycle_transfer_logs`       | Un enregistrement par cycle dont les tâches ont été reportées (ou classé sans rien à reporter) |
| `plus_cycle_daily_snapshots`     | Un relevé par cycle et par jour                                                                |

Aucune table de Plane n'est modifiée.

## Vérifications faites

- 44 tests `plane_plus` (services, tâche, API, droits), plus la suite complète de Plane avec l'extension activée.
- Essai dans l'application locale (`seed_demo`) :
  - page des cycles en cours sur deux projets ;
  - démarrage refusé tant qu'un cycle est en cours, avec un message clair ;
  - arrêt du Sprint 12 avec report de ses 5 tâches non terminées vers le Sprint 13, puis démarrage du Sprint 13 ;
  - activation des deux automatisations, qui crée 2 cycles de 14 jours enchaînés ;
  - modification de la durée, conservée après rechargement de la page ;
  - graphique jour par jour dans la barre latérale ;
  - exécution de la tâche horaire par le worker Celery.

## Limites connues

- **Textes en français uniquement.** Ils ne passent pas par le système de traduction de Plane.
- **Pas d'avancement en points d'estimation.** Le graphique jour par jour compte des tâches.
- **Changer la durée ou la pause ne touche pas les cycles déjà créés.** Seuls les prochains cycles sont concernés.
- **Le front ne vérifie pas que l'extension est activée côté serveur** (voir `PATCHES.md`).
