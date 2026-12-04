# Fork Plane : quelles fonctionnalités payantes ajouter ?

Tableau de décision pour le fork de Plane open source (auto-hébergé, licence AGPL-3.0).
Sources : page tarifs plane.so et dépôt `makeplane/plane`, branche `preview`, consultés le 03/12/2026.

**Comment l'utiliser :** remplir la colonne **Décision** avec ✅ (on la fait), ⏳ (plus tard) ou ❌ (non), et la colonne **Priorité** (1 = d'abord).

## Légende

**Effort** (ordre de grandeur pour un développeur qui connaît Django et React, tests compris) :

| Code   | Durée estimée      |
| ------ | ------------------ |
| **S**  | 3 jours ou moins   |
| **M**  | 1 à 2 semaines     |
| **L**  | 3 à 6 semaines     |
| **XL** | plus de 6 semaines |

**Conflits** : risque de conflit avec le code de Plane lors des mises à jour.

| Niveau    | Signification                                                         |
| --------- | --------------------------------------------------------------------- |
| 🟢 Faible | Le code reste dans nos dossiers ou dans un service à part             |
| 🟡 Moyen  | Quelques points d'accroche dans le code de Plane                      |
| 🔴 Fort   | Modifie des zones centrales de Plane (permissions, modèle des tâches) |

**Approche** : où vit le code.

| Approche    | Où vit le code                                                                |
| ----------- | ----------------------------------------------------------------------------- |
| **Service** | Service séparé qui utilise l'API et les webhooks de Plane (aucun conflit)     |
| **App**     | Notre application Django `plane_plus` et notre dossier front `apps/web/plus/` |
| **Patch**   | Modification directe du code de Plane, à garder la plus courte possible       |

**Palier** : premier palier payant qui inclut la fonctionnalité (Pro, Business ou Enterprise).

---

## 1. Gestion de projet

| #    | Fonctionnalité                                                        | Palier   | Effort | Conflits      | Approche    | Ce qui existe déjà dans le code ouvert                                  | Décision | Priorité |
| ---- | --------------------------------------------------------------------- | -------- | ------ | ------------- | ----------- | ----------------------------------------------------------------------- | -------- | -------- |
| 1.1  | Cycles en cours vus sur tout l'espace de travail                      | Pro      | S      | 🟢            | App         | Écran d'appel à payer `workspace-active-cycles-upgrade.tsx` à remplacer | ✅       |          |
| 1.2  | Démarrage et arrêt manuels des cycles                                 | Pro      | S      | 🟡            | Patch       | Modèle des cycles                                                       | ✅       |          |
| 1.3  | Report automatique des tâches non finies au cycle suivant             | Business | S      | 🟢            | App         | Tâches planifiées Celery                                                | ✅       |          |
| 1.4  | Planification automatique des cycles                                  | Business | M      | 🟢            | App         | Tâches planifiées Celery                                                | ✅       |          |
| 1.5  | Graphiques d'avancement des cycles                                    | Pro      | M      | 🟢            | App         | Composants `chart`, `analytics`                                         | ✅       |          |
| 1.6  | Vues publiques et privées                                             | Pro      | S      | 🟡            | Patch       | Modèle `view.py`                                                        | ❌       |          |
| 1.7  | Publication des vues                                                  | Pro      | M      | 🟡            | Patch       | Publication des projets (`deploy_board`, appli `space`)                 | ❌       |          |
| 1.8  | Modifications en masse sur toutes les propriétés                      | Pro      | M      | 🟡            | App + Patch | Modification en masse partielle déjà présente                           | ✅       |          |
| 1.9  | Transferts et conversions en masse (tâche vers épopée, entre projets) | Business | M      | 🟢 (avant 🟡) | App         | —                                                                       | ❌       |          |
| 1.10 | Estimations avancées (points, temps)                                  | Pro      | M      | 🟡            | Patch       | Estimations simples (`estimate.py`)                                     | ❌       |          |
| 1.11 | Dépendances dans le diagramme de Gantt                                | Pro      | M      | 🟡            | Patch       | Composant `gantt-chart`, relations entre tâches                         | ✅       |          |
| 1.12 | Vue d'ensemble du projet                                              | Pro      | M      | 🟢            | App         | —                                                                       | ✅       |          |
| 1.13 | Vue d'ensemble du module                                              | Pro      | S      | 🟢            | App         | —                                                                       | ✅       |          |
| 1.14 | Projets publics, privés et secrets                                    | Pro      | M      | 🔴            | Patch       | Projets publics et privés seulement                                     | ❌       |          |
| 1.15 | États de projet (en cours, en pause…)                                 | Pro      | S      | 🟢            | App         | Dossier `project-states`                                                | ✅       |          |
| 1.16 | Mises à jour (statuts publiés sur projets et cycles)                  | Pro      | M      | 🟢            | App         | —                                                                       | ✅       |          |
| 1.17 | Jalons                                                                | Pro      | M      | 🟢            | App         | —                                                                       | ✅       |          |
| 1.18 | Tâches récurrentes                                                    | Business | M      | 🟢            | App         | Tâches planifiées Celery                                                | ✅       |          |
| 1.19 | Initiatives (regroupent plusieurs projets)                            | Pro      | L      | 🟢            | App         | —                                                                       | ✅       |          |
| 1.20 | Versions (releases)                                                   | Business | L      | 🟢            | App         | —                                                                       | ✅       |          |

## 2. Gestion de projet avancée

| #   | Fonctionnalité                                                          | Palier          | Effort | Conflits      | Approche    | Ce qui existe déjà dans le code ouvert                  | Décision | Priorité |
| --- | ----------------------------------------------------------------------- | --------------- | ------ | ------------- | ----------- | ------------------------------------------------------- | -------- | -------- |
| 2.1 | Types de tâches                                                         | Pro             | L      | 🟡 (avant 🔴) | App + Patch | Table `issue_types` (modèle `IssueType`)                | ❌       |          |
| 2.2 | Propriétés personnalisées au niveau du projet                           | Pro             | L      | 🔴            | App + Patch | — (formulaires et filtres de tâches à étendre)          | ❌       |          |
| 2.3 | Propriétés personnalisées au niveau de l'espace de travail, avec cumuls | Enterprise      | L      | 🔴            | App         | Suppose le 2.2                                          | ❌       |          |
| 2.4 | Épopées                                                                 | Pro (implicite) | M      | 🟡            | App + Patch | Champ `is_epic` sur `IssueType`, composant `epic-modal` | ❌       |          |
| 2.5 | Modèles de tâches                                                       | Pro             | M      | 🟢            | App         | —                                                       | ✅       |          |
| 2.6 | Modèles de projets                                                      | Business        | M      | 🟢            | App         | —                                                       | ✅       |          |
| 2.7 | Équipes (teamspaces)                                                    | Pro / Business  | L      | 🟢 (avant 🟡) | App         | —                                                       | ✅       |          |
| 2.8 | Tableaux de bord avec widgets                                           | Pro / Business  | L      | 🟢            | App         | Composants `chart`, `analytics`, `home`                 | ✅       |          |
| 2.9 | Délais de traitement contractuels (SLA) personnalisés                   | Enterprise      | M      | 🟢            | App         | —                                                       | ❌       |          |

## 3. Workflows et automatisations

| #   | Fonctionnalité                                  | Palier     | Effort | Conflits      | Approche      | Ce qui existe déjà dans le code ouvert          | Décision | Priorité |
| --- | ----------------------------------------------- | ---------- | ------ | ------------- | ------------- | ----------------------------------------------- | -------- | -------- |
| 3.1 | Suivi du temps et feuilles de temps             | Pro        | M      | 🟢            | App           | —                                               | ✅       |          |
| 3.2 | Validation des feuilles de temps                | Business   | M      | 🟢            | App           | Suppose le 3.1                                  | ✅       |          |
| 3.3 | Workflow unique (transitions d'état autorisées) | Business   | L      | 🟡 (avant 🔴) | App (signaux) | Dossier `components/workflow` (glisser-déposer) | ❌       |          |
| 3.4 | Workflows multiples avec approbations           | Enterprise | XL     | 🟡 (avant 🔴) | App (signaux) | Suppose le 3.3                                  | ❌       |          |
| 3.5 | Automatisations déclencheur → action            | Business   | L      | 🟢            | Service       | Webhooks (`webhook.py`), dossier `automation`   | ✅       |          |
| 3.6 | Exports avancés                                 | Pro        | M      | 🟢            | App           | Export simple (`exporter.py`)                   | ✅       |          |

## 4. Pages et wiki

| #    | Fonctionnalité                                     | Palier     | Effort | Conflits | Approche    | Ce qui existe déjà dans le code ouvert          | Décision | Priorité                                          |
| ---- | -------------------------------------------------- | ---------- | ------ | -------- | ----------- | ----------------------------------------------- | -------- | ------------------------------------------------- |
| 4.1  | Wiki de l'espace de travail (pages hors projet)    | Pro        | L      | 🟡       | App + Patch | Pages de projet, serveur temps réel `apps/live` | ✅       |                                                   |
| 4.2  | Collections du wiki                                | Pro        | M      | 🟢       | App         | Suppose le 4.1                                  | ✅       |                                                   |
| 4.3  | Modèles de pages                                   | Pro        | S      | 🟢       | App         | —                                               | ✅       |                                                   |
| 4.4  | Historique des versions de pages                   | Pro        | M      | 🟡       | Patch       | Versions de pages déjà en partie présentes      | ✅       |                                                   |
| 4.5  | Tâches intégrées dans une page, liens page ↔ tâche | Pro        | M      | 🟡       | Patch       | Éditeur (`packages/editor`)                     | ✅       |                                                   |
| 4.6  | Publication des pages                              | Pro        | M      | 🟡       | Patch       | Appli `space`                                   | ❌       |                                                   |
| 4.7  | Recherche améliorée                                | Pro        | M      | 🟡       | Patch       | —                                               | ✅       |                                                   |
| 4.8  | Pages imbriquées                                   | Business   | M      | 🟡       | Patch       | —                                               | ✅       |                                                   |
| 4.9  | Pages partagées avec des personnes précises        | Business   | M      | 🟡       | Patch       | —                                               | ✅       |                                                   |
| 4.10 | Commentaires sur les pages                         | Business   | M      | 🟡       | App + Patch | —                                               | ❌       |                                                   |
| 4.11 | Exports de pages en file d'attente                 | Business   | S      | 🟢       | App         | —                                               | ✅       |                                                   |
| 4.12 | Statistiques avancées des pages                    | Pro        | S      | 🟢       | App         | —                                               | ✅       |                                                   |
| 4.13 | Bases de données dans les pages                    | Enterprise | XL     | 🔴       | App + Patch | —                                               | ✅       | bien après tout le reste comme une grosse feature |

## 5. Demandes entrantes et clients

| #   | Fonctionnalité                            | Palier   | Effort | Conflits      | Approche      | Ce qui existe déjà dans le code ouvert        | Décision | Priorité |
| --- | ----------------------------------------- | -------- | ------ | ------------- | ------------- | --------------------------------------------- | -------- | -------- |
| 5.1 | Demandes entrantes par formulaire public  | Business | M      | 🟢            | App           | Demandes entrantes dans l'appli (`intake.py`) | ✅       |          |
| 5.2 | Demandes entrantes par e-mail             | Business | M      | 🟢            | Service       | `intake.py`                                   | ✅       |          |
| 5.3 | Responsable des demandes entrantes        | Business | S      | 🟢 (avant 🟡) | App (signaux) | `intake.py`                                   | ❌       |          |
| 5.4 | Clients (fiches clients liées aux tâches) | Business | L      | 🟢            | App           | —                                             | ✅       |          |

## 6. Sécurité et accès

| #    | Fonctionnalité                                              | Palier                      | Effort | Conflits      | Approche      | Ce qui existe déjà dans le code ouvert             | Décision                                                     | Priorité |
| ---- | ----------------------------------------------------------- | --------------------------- | ------ | ------------- | ------------- | -------------------------------------------------- | ------------------------------------------------------------ | -------- |
| 6.1  | Connexion OIDC (Keycloak, Entra ID, Authentik…)             | Pro auto-hébergé / Business | S      | 🟢 (avant 🟡) | App           | Fournisseurs OAuth Google, GitHub, GitLab à copier | ❌                                                           |          |
| 6.2  | Connexion SAML                                              | Pro auto-hébergé / Business | M      | 🟢 (avant 🟡) | App           | Même module d'authentification                     | ❌                                                           |          |
| 6.3  | Annuaire LDAP                                               | Enterprise                  | M      | 🟡            | Patch         | Même module d'authentification                     | ❌                                                           |          |
| 6.4  | Synchronisation des groupes (SSO ou LDAP vers rôles Plane)  | Enterprise                  | L      | 🟢 (avant 🟡) | App           | Suppose le 6.1, 6.2 ou 6.3                         | ❌                                                           |          |
| 6.5  | Suppression de la limite de 12 utilisateurs                 | Toutes payantes             | S      | 🟡            | Patch         | Contrôle à localiser dans `plane/license`          | ➖ sans objet (aucune limite de membres dans le code v1.5.1) |          |
| 6.6  | Invités plus nombreux (5 par membre)                        | Pro                         | S      | 🟡            | Patch         | Rôle invité limité                                 | ➖ sans objet (aucune limite d'invités dans le code v1.5.1)  |          |
| 6.7  | Rôles personnalisés (RBAC)                                  | Pro                         | XL     | 🔴            | Patch         | Rôles fixes (admin, membre, invité)                | ❌                                                           |          |
| 6.8  | Droits fins par ressource (GAC)                             | Enterprise                  | XL     | 🔴            | Patch         | Suppose le 6.7                                     | ❌                                                           |          |
| 6.9  | Sécurité par tâche (tâches visibles par certains seulement) | Enterprise                  | XL     | 🔴            | Patch         | —                                                  | ❌                                                           |          |
| 6.10 | Journal d'audit consultable par API                         | Enterprise                  | L      | 🟢 (avant 🟡) | App (signaux) | Historique d'activité des tâches                   | ✅                                                           |          |

## 7. Imports et intégrations

| #   | Fonctionnalité                            | Palier   | Effort | Conflits | Approche | Ce qui existe déjà dans le code ouvert      | Décision | Priorité |
| --- | ----------------------------------------- | -------- | ------ | -------- | -------- | ------------------------------------------- | -------- | -------- |
| 7.1 | Import des membres de l'espace de travail | Pro      | S      | 🟢       | Service  | API                                         | ❌       |          |
| 7.2 | Import Notion                             | Business | L      | 🟢       | Service  | API                                         | ❌       |          |
| 7.3 | Import Confluence                         | Business | L      | 🟢       | Service  | API                                         | ❌       |          |
| 7.4 | Intégration GitHub (y compris Enterprise) | Pro      | L      | 🟢       | Service  | Webhooks + API, ancien modèle `integration` | ✅       |          |
| 7.5 | Intégration GitLab (y compris Enterprise) | Pro      | L      | 🟢       | Service  | Webhooks + API                              | ❌       |          |
| 7.6 | Intégration Slack                         | Pro      | M      | 🟢       | Service  | Webhooks + API                              | ❌       |          |
| 7.7 | Intégration Sentry                        | Pro      | M      | 🟢       | Service  | Webhooks + API                              | ❌       |          |
| 7.8 | Diagrammes Draw.io dans les pages         | Pro      | M      | 🟡       | Patch    | Éditeur (`packages/editor`)                 | ✅       |          |

## 8. Intelligence artificielle

Plane ne vend ces fonctionnalités que dans sa version cloud : il n'existe aucune version auto-hébergée de référence.

| #   | Fonctionnalité                         | Palier      | Effort | Conflits | Approche | Ce qui existe déjà dans le code ouvert                    | Décision | Priorité |
| --- | -------------------------------------- | ----------- | ------ | -------- | -------- | --------------------------------------------------------- | -------- | -------- |
| 8.1 | Agents IA dans Plane                   | Pro (cloud) | L      | 🟢       | Service  | API ; un serveur MCP Plane connecté à Claude peut suffire | ❌       |          |
| 8.2 | Tableau de suivi de la consommation IA | Pro (cloud) | M      | 🟢       | Service  | Suppose le 8.1                                            | ❌       |          |

---

## Point d'extension du fork

### Ce que Plane propose aujourd'hui

Plane ouvert n'a **pas de système d'extensions** (vérifié dans le code, branche `preview`, le 03/12/2026) :

| Partie                     | Constat                                                                 | Fichier                                                |
| -------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------ |
| Serveur                    | La liste des modules Django est écrite en dur                           | `apps/api/plane/settings/common.py` (`INSTALLED_APPS`) |
| Serveur                    | Les routes sont figées                                                  | `apps/api/plane/urls.py`                               |
| Front                      | Tout est compilé dans l'image au build, aucun chargement à l'exécution  | `apps/web` (Vite + React Router)                       |
| Marketplace                | Réservée aux paliers payants, absente du code ouvert                    | —                                                      |
| `apps/live/src/extensions` | Modules internes du serveur d'édition temps réel, pas un point d'entrée | —                                                      |

Deux choses existent et servent de base :

1. **L'API REST publique `/api/v1/` (avec jetons d'API) et les webhooks** : la seule interface stable. Toutes les lignes en approche **Service** passent par là.
2. **Des fichiers vides laissés là où la version payante se branche** : par exemple `apps/web/hooks/oauth/extended.tsx`, qui renvoie une liste vide de fournisseurs de connexion, et les écrans d'appel à payer (`workspace-active-cycles-upgrade.tsx`…). Plane les modifie rarement : les remplacer crée peu de conflits.

### Ce qu'on met en place (une seule fois)

**Serveur : un point d'entrée par variable d'environnement.** Posé le 03/12/2026 sur la branche `plus` (Plane v1.5.1), testé. Trois modifications du code de Plane, listées dans `PATCHES.md` :

```python
# apps/api/plane/settings/common.py, après INSTALLED_APPS
from plane_plus.extension import extra_apps  # noqa: E402

PLANE_EXTRA_APPS = extra_apps()
INSTALLED_APPS += PLANE_EXTRA_APPS
```

```python
# apps/api/plane/urls.py, après urlpatterns
from plane_plus.extension import extra_urlpatterns  # noqa: E402

urlpatterns = extra_urlpatterns() + urlpatterns
```

```dockerfile
# apps/api/Dockerfile.api, après COPY plane plane/
COPY plane_plus plane_plus/
```

La logique vit dans `plane_plus/extension.py`. Elle refuse au démarrage toute valeur hors `plane_plus.*` ou introuvable. L'application socle `plane_plus.core` expose `GET /api/plus/core/status/`, qui renvoie la liste des extensions activées.

**Pourquoi `apps/api/plane_plus/` et pas `apps/api/plane/plus/` :** le `makemigrations` de Plane inscrit toutes les applications `plane.*` dans `migrations_lockfile.txt`. Une application placée sous `plane/` modifierait ce fichier à chaque migration, ce qui provoquerait un conflit à chaque version.

Ensuite, tout notre code serveur vit dans `apps/api/plane_plus/` :

- un module Django par fonctionnalité (`plane_plus.worklogs`, `plane_plus.recurring`…), avec **ses propres modèles et migrations** : aucune migration ajoutée dans l'application `db` de Plane, donc aucun conflit de numérotation ;
- des clés étrangères vers les tables de Plane (`db.Issue`, `db.Project`…) plutôt que des colonnes ajoutées à ces tables ;
- les tâches planifiées déclarées dans le module et prises en compte par `django_celery_beat`, déjà installé ;
- activation fonctionnalité par fonctionnalité : `PLANE_EXTRA_APPS=plane_plus.worklogs,plane_plus.recurring` ;
- **les signaux Django** (`pre_save`, `post_save`, `post_delete` sur `Issue`, `IntakeIssue`…) pour réagir aux actions de Plane sans toucher à son code. On les utilise pour refuser une transition d'état interdite (workflows), affecter automatiquement une demande entrante ou alimenter le journal d'audit. Ces lignes sont marquées **App (signaux)** dans le tableau.

**Contrepartie :** le risque de conflit au moment du `git rebase` disparaît, mais il est remplacé par un risque de **casse silencieuse**. Notre code dépend des modèles internes de Plane (noms de champs, états), qui peuvent changer sans prévenir. Il faut donc une batterie de tests automatiques sur nos modules, lancée à chaque version de Plane avant la mise en production.

**Front : un dossier à nous, compilé dans l'image.**

- Notre code vit dans `apps/web/plus/` (composants, stores, services qui appellent `api/plus/…`).
- Il se branche sur Plane uniquement par :
  - les fichiers vides prévus par Plane (`extended.tsx`, écrans d'appel à payer), qu'on remplace ;
  - quelques lignes d'accroche dans le code de Plane : une route, une entrée de menu.
- Pas de chargement d'extensions à l'exécution : trop coûteux à construire et à maintenir pour notre besoin.

**Registre des modifications.** Chaque modification du code de Plane est listée dans `PATCHES.md` (fichier, raison, fonctionnalité concernée). Lors d'une mise à jour, c'est la liste exacte des endroits à vérifier.

### Comment chaque approche du tableau s'y range

| Approche    | Où vit le code                             | Ce qui est touché dans Plane                                            |
| ----------- | ------------------------------------------ | ----------------------------------------------------------------------- |
| **Service** | Dépôt ou conteneur séparé, API + webhooks  | Rien                                                                    |
| **App**     | `apps/api/plane_plus/` et `apps/web/plus/` | Le point d'entrée serveur (une fois) + quelques lignes d'accroche front |
| **Patch**   | Code de Plane                              | Lignes listées dans `PATCHES.md`                                        |

---

## Points à garder en tête avant de décider

- **Le palier n'est qu'un repère :** il indique seulement ce que Plane fait payer. Ce qui compte, c'est l'usage que vous en ferez au quotidien.
- **Une ligne 🔴, c'est un coût à chaque mise à jour,** pas seulement à l'écriture. Les rôles personnalisés (6.7 à 6.9) et les workflows (3.3, 3.4) touchent toutes les vérifications de droits et le cycle de vie des tâches : chaque version de Plane risque de les casser.
- **Une ligne en approche Service ne coûte presque rien en maintenance.** Elle ne dépend que de l'API publique de Plane.
- **Les estimations sont des ordres de grandeur.** Elles reposent sur l'arborescence du dépôt et quelques fichiers lus, pas sur une étude détaillée du code. À affiner fonctionnalité par fonctionnalité avant de lancer chacune.
- **6.5 et 6.6 sont sans objet :** le code v1.5.1 auto-hébergé ne limite ni le nombre de membres ni le nombre d'invités (vérifié le 03/12/2026). La limite de 12 utilisateurs de la page tarifs ne concerne que le cloud.
- **Licence :** le fork doit rester sous AGPL-3.0, ne pas utiliser la marque « Plane » et ne reprendre aucun code des images payantes.

## Ordre de réalisation

40 fonctionnalités retenues (42 cochées, moins 6.5 et 6.6 sans objet), en 12 lots. Chaque lot regroupe des fonctionnalités qui partagent du code ; on le termine (tests compris) avant de passer au suivant.

| Lot | Thème                               | Fonctionnalités                                                                                                                         | Code partagé                                                                                              | Effort estimé                                           |
| --- | ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| 0   | Socle                               | Point d'extension, `plane_plus.core`, `PATCHES.md`, tests                                                                               | —                                                                                                         | **Fait le 03/12/2026**                                  |
| 1   | Cycles                              | 1.1 cycles en cours, 1.2 démarrage et arrêt manuels, 1.3 report automatique, 1.4 planification automatique, 1.5 graphiques d'avancement | Modèle des cycles, tâches planifiées Celery, écrans des cycles                                            | **Fait le 03/12/2026** (voir lot-1-cycles.md)           |
| 2   | Modèles et récurrence               | 2.5 modèles de tâches, 2.6 modèles de projets, 4.3 modèles de pages, 1.18 tâches récurrentes                                            | Un seul moteur de modèles (instantané → création) ; une tâche récurrente est un modèle avec un calendrier | **Fait le 04/12/2026** (voir lot-2-modeles.md)          |
| 3   | Temps passé                         | 3.1 suivi du temps, 3.2 validation des feuilles de temps, 3.6 exports avancés                                                           | Table des temps saisis, file d'export                                                                     | **Fait le 04/12/2026** (voir lot-3-temps.md)            |
| 4   | Pilotage des projets                | 1.15 états de projet, 1.12 vue d'ensemble du projet, 1.13 vue d'ensemble du module, 1.16 mises à jour, 1.17 jalons                      | Pages de vue d'ensemble, fil des mises à jour                                                             | **Fait le 04/12/2026** (voir lot-4-pilotage.md)         |
| 5   | Opérations sur les tâches           | 1.8 modifications en masse, 1.11 dépendances dans le Gantt                                                                              | Listes et Gantt du front (modifications 🟡)                                                               | **Fait le 04/12/2026** (voir lot-5-operations.md)       |
| 6   | Wiki                                | 4.1 wiki de l'espace de travail, 4.2 collections, 4.8 pages imbriquées, 4.9 pages partagées                                             | Pages hors projet, arborescence, partage                                                                  | **Fait le 04/12/2026** (voir lot-6-wiki.md)             |
| 7   | Éditeur                             | 4.4 historique des versions, 4.5 tâches intégrées dans les pages, 7.8 Draw.io                                                           | `packages/editor`, serveur temps réel `apps/live`                                                         | **Fait le 04/12/2026** (voir lot-7-editeur.md)          |
| 8   | Recherche et statistiques des pages | 4.7 recherche améliorée, 4.11 exports en file d'attente, 4.12 statistiques                                                              | Index de recherche, file d'export du lot 3                                                                | **Fait le 04/12/2026** (voir lot-8-recherche.md)        |
| 9   | Demandes entrantes et clients       | 5.1 formulaire public, 5.2 demandes par e-mail, 5.4 clients                                                                             | Création de tâches depuis l'extérieur, fiche client liée aux tâches                                       | **Fait le 04/12/2026** (voir lot-9-demandes-clients.md) |
| 10  | Portefeuille                        | 2.7 équipes, 1.19 initiatives, 2.8 tableaux de bord, 1.20 versions                                                                      | Agrégation sur plusieurs projets, widgets                                                                 | 12 à 20 semaines                                        |
| 11  | Événements                          | 6.10 journal d'audit, 3.5 automatisations, 7.4 GitHub                                                                                   | Flux d'événements (signaux Django → file), consommateurs                                                  | 9 à 15 semaines                                         |
| 12  | Bases de données dans les pages     | 4.13                                                                                                                                    | —                                                                                                         | Plus de 6 semaines, après tout le reste                 |

**Pourquoi cet ordre :**

- **Lots 1 à 3 d'abord :** le gain au quotidien est immédiat et ces lots touchent peu le code de Plane. Ils valident aussi le socle sur des cas réels : tâches planifiées, migrations, front.
- **Le lot 3 avant le lot 8 :** la file d'export du lot 3 sert à nouveau pour les exports de pages.
- **Le lot 6 avant le lot 7 :** l'historique et les intégrations de l'éditeur doivent fonctionner aussi dans les pages du wiki.
- **Les lots 10 et 11 en dernier :** ce sont les plus lourds, et ils profitent de tout ce qui précède (tableaux de bord sur les temps et les cycles, événements des demandes entrantes).
