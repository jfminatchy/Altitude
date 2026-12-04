<p align="center">
  <img src="docs/assets/altitude-banner.svg" alt="Altitude — la gestion de projet open source, sans plafond" width="100%">
</p>

<p align="center">
  <a href="https://github.com/jfminatchy/Altitude/actions/workflows/altitude-images.yml"><img src="https://img.shields.io/github/actions/workflow/status/jfminatchy/Altitude/altitude-images.yml?branch=main&label=images%20Docker&logo=github&style=flat-square" alt="Images Docker"></a>
  <a href="LICENSE.txt"><img src="https://img.shields.io/badge/licence-AGPL--3.0-0EA5E9?style=flat-square" alt="Licence AGPL-3.0"></a>
  <a href="https://github.com/makeplane/plane/releases/tag/v1.5.1"><img src="https://img.shields.io/badge/bas%C3%A9%20sur-Plane%20v1.5.1-4F46E5?style=flat-square" alt="Basé sur Plane v1.5.1"></a>
  <a href="https://github.com/jfminatchy?tab=packages&repo_name=Altitude"><img src="https://img.shields.io/badge/ghcr.io-altitude--*-2496ED?logo=docker&logoColor=white&style=flat-square" alt="Images sur ghcr.io"></a>
  <a href="https://github.com/jfminatchy/Altitude-MCP"><img src="https://img.shields.io/badge/MCP-Altitude--MCP-8B5CF6?style=flat-square" alt="Serveur MCP"></a>
  <img src="https://img.shields.io/badge/tests-2%20423%20r%C3%A9ussis-22C55E?style=flat-square" alt="2 423 tests réussis">
  <img src="https://img.shields.io/github/last-commit/jfminatchy/Altitude?style=flat-square" alt="Dernier commit">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white&style=flat-square" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white&style=flat-square" alt="Django 5.2">
  <img src="https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white&style=flat-square" alt="React 19">
  <img src="https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=white&style=flat-square" alt="TypeScript 5.8">
  <img src="https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white&style=flat-square" alt="PostgreSQL 15">
  <img src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white&style=flat-square" alt="Docker Compose">
</p>

<p align="center">
  <a href="#-fonctionnalités"><b>Fonctionnalités</b></a> ·
  <a href="#-installation"><b>Installation</b></a> ·
  <a href="#-api-et-mcp"><b>API et MCP</b></a> ·
  <a href="#️-architecture"><b>Architecture</b></a> ·
  <a href="#-suivre-les-versions-de-plane"><b>Mises à jour</b></a> ·
  <a href="docs/plane-plus"><b>Documentation</b></a>
</p>

---

**Altitude** est une distribution auto-hébergée de [Plane](https://github.com/makeplane/plane), l'outil open source de gestion de projet. Elle part de l'édition Community et y ajoute **40 fonctionnalités** réservées aux offres payantes Pro, Business et Enterprise : wiki, suivi du temps, modèles, tableaux de bord, initiatives, journal d'audit, automatisations, formulaires publics, bases de données dans les pages, et d'autres encore.

- **Tout est gratuit et auto-hébergé.** Aucune clé de licence, aucune limite d'utilisateurs, vos données restent sur votre serveur.
- **Altitude suit les versions officielles de Plane.** Nos fonctionnalités vivent dans des applications à part. Le code de Plane n'est touché qu'à une soixantaine d'endroits, tous recensés dans [`PATCHES.md`](PATCHES.md).
- **Tout passe par l'API et par le MCP.** Chaque fonctionnalité a ses routes REST, protégées par la clé d'API de Plane. Le serveur [Altitude-MCP](https://github.com/jfminatchy/Altitude-MCP) les met à disposition des assistants IA.

<p align="center">
  <img src="docs/assets/screenshots/dashboard.png" alt="Tableau de bord de portefeuille avec widgets" width="92%">
  <br><sub>Un tableau de bord de portefeuille : widgets de comptage, répartition par état et par priorité, cycles en cours.</sub>
</p>

> [!NOTE]
> Altitude est un projet indépendant. Il n'est ni affilié à Plane Software, Inc., ni soutenu par elle. « Plane » est une marque de son propriétaire. Il n'apparaît ici que pour désigner le logiciel d'origine.

## ✨ Fonctionnalités

Les 40 fonctionnalités sont regroupées en 12 lots. Chaque lot a sa fiche détaillée dans [`docs/plane-plus`](docs/plane-plus) : écrans, routes de l'API, actions MCP, réglages et tests.

| Lot | Thème                                  | Ce que vous obtenez                                                                                                                                                                 | Offre d'origine             |
| :-: | -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
|  1  | 🔁 **Cycles**                          | Cycles en cours de tout l'espace de travail · démarrage et arrêt manuels · report automatique des tâches non terminées · création automatique des cycles · avancement jour par jour | Pro · Business              |
|  2  | 🧩 **Modèles et récurrence**           | Modèles de tâches, de pages et de projets · tâches récurrentes                                                                                                                      | Pro · Business              |
|  3  | ⏱️ **Temps passé**                     | Saisie du temps sur les tâches · feuilles de temps · validation par semaine avec motif de refus · exports avancés                                                                   | Pro · Business              |
|  4  | 🧭 **Pilotage des projets**            | États de projet · vues d'ensemble des projets et des modules · mises à jour de statut · jalons                                                                                      | Pro                         |
|  5  | ⚡ **Opérations sur les tâches**       | Modifications en masse de toutes les propriétés · dépendances dans le Gantt, avec alerte en cas de non-respect                                                                      | Pro                         |
|  6  | 📚 **Wiki**                            | Wiki de l'espace de travail · collections publiques ou privées · pages imbriquées · partage avec des personnes précises                                                             | Pro · Business              |
|  7  | ✍️ **Éditeur de pages**                | Historique des versions avec comparaison et restauration · tâches intégrées dans les pages · diagrammes Draw.io · pages liées                                                       | Pro                         |
|  8  | 🔎 **Recherche et statistiques**       | Recherche plein texte insensible aux accents · exports en file d'attente · statistiques par page et par espace                                                                      | Pro · Business              |
|  9  | 📥 **Demandes entrantes et clients**   | Formulaires publics · demandes par e-mail (IMAP) · fiches clients liées aux tâches                                                                                                  | Business                    |
| 10  | 🗂️ **Portefeuille**                    | Équipes · initiatives · tableaux de bord à widgets · versions (releases)                                                                                                            | Pro · Business              |
| 11  | 🛰️ **Événements**                      | Journal d'audit avec avant/après · règles d'automatisation déclencheur → action · intégration GitHub                                                                                | Pro · Business · Enterprise |
| 12  | 🗃️ **Bases de données dans les pages** | Tableaux typés dans l'éditeur : tri, vue en colonnes, fiche par ligne, import et export CSV                                                                                         | Enterprise                  |

### Aperçu en images

<details open>
<summary><b>Cycles, modèles et temps passé</b> (lots 1 à 3)</summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/active-cycles.png" alt="Cycles en cours"><br><sub><b>Cycles en cours</b> de tout l'espace de travail, avec leur avancement.</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/cycle-progress.png" alt="Avancement jour par jour"><br><sub><b>Avancement jour par jour</b> d'un cycle.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/templates.png" alt="Modèles du projet"><br><sub><b>Modèles</b> de tâches, de pages et de projets.</sub></td>
    <td><img src="docs/assets/screenshots/recurring.png" alt="Tâches récurrentes"><br><sub><b>Tâches récurrentes.</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/timesheet.png" alt="Feuille de temps du projet"><br><sub><b>Feuille de temps</b> du projet, semaine par semaine.</sub></td>
    <td><img src="docs/assets/screenshots/timesheet-approval.png" alt="Validation des feuilles de temps"><br><sub><b>Validation</b> des semaines, avec un motif en cas de refus.</sub></td>
  </tr>
</table>
</details>

<details>
<summary><b>Pilotage et opérations</b> (lots 4 et 5)</summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/project-overview.png" alt="Vue d'ensemble du projet"><br><sub><b>Vue d'ensemble</b> d'un projet.</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/milestones.png" alt="Jalons"><br><sub><b>Jalons</b> du projet.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/bulk-edit.png" alt="Modifications en masse"><br><sub><b>Modifications en masse</b> sur une sélection de tâches.</sub></td>
    <td><img src="docs/assets/screenshots/gantt-dependencies.png" alt="Dépendances dans le Gantt"><br><sub><b>Dépendances</b> dans le diagramme de Gantt.</sub></td>
  </tr>
</table>
</details>

<details>
<summary><b>Wiki, éditeur et recherche</b> (lots 6 à 8 et 12)</summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/wiki.png" alt="Wiki de l'espace"><br><sub><b>Wiki</b> de l'espace de travail, avec ses collections.</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/nested-pages.png" alt="Pages imbriquées"><br><sub><b>Pages imbriquées</b> et fil d'Ariane.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/workitems-in-page.png" alt="Tâches dans une page"><br><sub><b>Tâches intégrées</b> dans une page.</sub></td>
    <td><img src="docs/assets/screenshots/page-versions.png" alt="Comparaison de versions"><br><sub><b>Comparaison</b> de deux versions d'une page.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/drawio.png" alt="Diagramme Draw.io"><br><sub><b>Diagrammes Draw.io</b> dans l'éditeur.</sub></td>
    <td><img src="docs/assets/screenshots/page-search.png" alt="Recherche dans le wiki"><br><sub><b>Recherche</b> plein texte, insensible aux accents.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/page-database.png" alt="Base de données dans une page"><br><sub><b>Base de données</b> dans une page.</sub></td>
    <td><img src="docs/assets/screenshots/page-database-board.png" alt="Vue en colonnes"><br><sub>La même base en <b>vue colonnes</b>.</sub></td>
  </tr>
</table>
</details>

<details>
<summary><b>Demandes, portefeuille et événements</b> (lots 9 à 11)</summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/intake-form.png" alt="Formulaire public"><br><sub><b>Formulaire public</b> de demande.</sub></td>
    <td width="50%"><img src="docs/assets/screenshots/customer.png" alt="Fiche client"><br><sub><b>Fiche client</b> liée à ses tâches.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/initiatives.png" alt="Initiatives"><br><sub><b>Initiatives</b> qui regroupent plusieurs projets.</sub></td>
    <td><img src="docs/assets/screenshots/releases.png" alt="Versions"><br><sub><b>Versions</b> (releases).</sub></td>
  </tr>
  <tr>
    <td><img src="docs/assets/screenshots/audit-log.png" alt="Journal d'audit"><br><sub><b>Journal d'audit</b> de l'espace de travail.</sub></td>
    <td><img src="docs/assets/screenshots/automations.png" alt="Automatisations"><br><sub><b>Règles d'automatisation</b> déclencheur → action.</sub></td>
  </tr>
</table>
</details>

## 🚀 Installation

Altitude se déploie comme Plane, avec le `docker-compose.yml` officiel. Une surcouche remplace les images par celles d'Altitude, publiées sur `ghcr.io`.

**Prérequis :** Docker avec Compose v2, 4 Go de RAM, une machine `linux/amd64`.

```bash
# 1. Récupérer le compose officiel, ses variables et la surcouche Altitude
mkdir altitude && cd altitude
curl -fsSLO https://raw.githubusercontent.com/jfminatchy/Altitude/main/deployments/cli/community/docker-compose.yml
curl -fsSL  https://raw.githubusercontent.com/jfminatchy/Altitude/main/deployments/cli/community/variables.env -o plane.env
curl -fsSLO https://raw.githubusercontent.com/jfminatchy/Altitude/main/deployments/altitude/docker-compose.altitude.yml

# 2. Régler au minimum WEB_URL, CORS_ALLOWED_ORIGINS, SECRET_KEY et LIVE_SERVER_SECRET_KEY
nano plane.env

# 3. Démarrer
docker compose -f docker-compose.yml -f docker-compose.altitude.yml --env-file plane.env up -d
```

Ouvrez ensuite `WEB_URL`. L'écran `/god-mode` crée le compte administrateur de l'instance.

### Images publiées

| Image                                 | Rôle                                     |
| ------------------------------------- | ---------------------------------------- |
| `ghcr.io/jfminatchy/altitude-web`     | Application web                          |
| `ghcr.io/jfminatchy/altitude-backend` | API Django, workers Celery, migrations   |
| `ghcr.io/jfminatchy/altitude-live`    | Serveur temps réel (édition à plusieurs) |
| `ghcr.io/jfminatchy/altitude-space`   | Pages et tableaux publiés                |
| `ghcr.io/jfminatchy/altitude-admin`   | Administration de l'instance             |
| `ghcr.io/jfminatchy/altitude-proxy`   | Proxy Caddy                              |

Étiquettes : `latest` (branche `main`), `vX.Y.Z` (versions) et `sha-xxxxxxx` (chaque commit). Pour figer une version, renseignez `ALTITUDE_RELEASE=vX.Y.Z` dans `plane.env`.

### Réglages propres à Altitude

À ajouter dans `plane.env` si besoin. Toutes les autres variables sont celles de Plane.

| Variable                                              | Défaut                  | Rôle                                                                                                                 |
| ----------------------------------------------------- | ----------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `PLANE_EXTRA_APPS`                                    | les 17 applications     | Applications activées. Une valeur inconnue empêche le démarrage, pour qu'une faute de frappe ne passe pas inaperçue. |
| `PLUS_LIVE_URL`                                       | `http://live:3000/live` | Serveur temps réel vu depuis l'API (restauration des versions de pages)                                              |
| `PLUS_DRAWIO_URL`                                     | service public          | Votre propre instance Draw.io                                                                                        |
| `PLANE_PLUS_INTAKE_FORMS_ENABLED`                     | `true`                  | Formulaires publics de demande                                                                                       |
| `PLANE_PLUS_INTAKE_EMAIL_ADDRESS`                     | —                       | Adresse affichée pour les demandes par e-mail                                                                        |
| `PLANE_PLUS_INTAKE_IMAP_HOST` / `_USER` / `_PASSWORD` | —                       | Boîte relevée pour les demandes par e-mail                                                                           |
| `PLANE_PLUS_INTAKE_IMAP_SSL` / `_FOLDER`              | `true` / `INBOX`        | Connexion IMAP                                                                                                       |

## 🤖 API et MCP

Chaque fonctionnalité est disponible :

- **dans l'interface web** ;
- **par l'API REST**, sous `/api/plus/<application>/…`, avec la session du navigateur ou l'en-tête `X-API-Key` ;
- **par les routes du SDK officiel** (`plane-sdk` 0.3.3) quand il les prévoit déjà : modèles, collections, clients, temps passé, initiatives, tableaux de bord, versions. Les outils MCP officiels fonctionnent donc tels quels ;
- **par le serveur [Altitude-MCP](https://github.com/jfminatchy/Altitude-MCP)** : les 33 outils officiels de Plane et 4 outils regroupés (`plus_cycle`, `plus_wiki`, `plus_work`, `plus_project`), qui couvrent le reste.

```bash
curl -H "X-API-Key: $ALTITUDE_API_KEY" https://altitude.example.com/api/plus/core/status/
```

`GET /api/plus/core/status/` renvoie la liste des extensions actives.

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Plane["Plane Community (amont, presque intact)"]
        S["settings/common.py<br/>INSTALLED_APPS += extra_apps()"]
        U["urls.py<br/>extra_urlpatterns() + urlpatterns"]
        W["apps/web<br/>accroches marquées « plane-plus : »"]
    end
    subgraph Ext["Extensions Altitude"]
        C["plane_plus.core<br/>PlusAPIView : session + X-API-Key"]
        A["cycles · wiki · editor · templates<br/>worklogs · exports · pilotage · bulk<br/>pagesearch · intake · customers · portfolio<br/>pagedb · events · automations · github"]
        F["apps/web/plus/&lt;lot&gt;<br/>écrans React"]
    end
    ENV(["PLANE_EXTRA_APPS"]) --> S
    S --> C
    S --> A
    U -->|"api/plus/&lt;nom&gt;/ et routes du SDK"| A
    W --> F
    A -->|"signaux Django"| E[("Celery : journal,<br/>automatisations, GitHub")]
    MCP["Altitude-MCP"] -->|"X-API-Key"| U
```

**Les règles qui rendent les mises à jour possibles :**

- pas de code à nous dans `apps/api/plane/` : chaque fonctionnalité est une application `plane_plus.<nom>` avec ses propres migrations ;
- pas de colonne ajoutée aux tables de Plane : nos tables pointent vers elles par clé étrangère ;
- pour réagir aux actions de Plane, des signaux Django plutôt que des modifications de ses vues ;
- chaque modification du code de Plane est recensée dans [`PATCHES.md`](PATCHES.md) et marquée `plane-plus :` dans le code.

<details>
<summary><b>Arborescence</b></summary>

```text
apps/api/plane_plus/        applications Django d'Altitude (une par domaine)
  ├─ extension.py           point d'extension : PLANE_EXTRA_APPS et routes
  ├─ core/                  PlusAPIView, statut des extensions
  ├─ cycles/ wiki/ editor/ templates/ worklogs/ exports/ pilotage/ bulk/
  ├─ pagesearch/ intake/ customers/ portfolio/ pagedb/ events/ automations/ github/
  └─ seed_demo.py           données de démonstration
apps/web/plus/<lot>/        écrans React des lots
packages/editor/            blocs Draw.io, tâches et bases de données de l'éditeur
deployments/altitude/       surcouche docker compose
docs/plane-plus/            décision, fiches des lots, scénarios et générateur du guide
PATCHES.md                  liste exhaustive des modifications du code de Plane
```

</details>

## 🔄 Suivre les versions de Plane

La branche `main` est un tag officiel de Plane, plus les commits d'Altitude. Pour passer à une nouvelle version :

```bash
git remote add upstream https://github.com/makeplane/plane.git   # une seule fois
git fetch upstream --tags
git merge vX.Y.Z      # les conflits ne peuvent porter que sur les lignes de PATCHES.md
# vérifier chaque ligne de PATCHES.md, lancer les tests, puis pousser :
# le workflow publie aussitôt les nouvelles images
```

## 🧪 Développement et tests

```bash
# Instance locale avec données de démonstration
cp .env.example .env && cp apps/web/.env.example apps/web/.env
docker compose -f docker-compose-local.yml -f docker-compose-local.plus.yml -p altitude-dev up -d --build
docker compose -f docker-compose-local.yml -f docker-compose-local.plus.yml -p altitude-dev exec api \
  python manage.py shell -c "from plane_plus.seed_demo import run; run()"
cd apps/web && pnpm dev        # http://localhost:3000 · demo@plane-plus.local / DemoPlanePlus2026!
```

| Vérification                                     | Résultat               |
| ------------------------------------------------ | ---------------------- |
| Suite complète de Plane avec les 17 applications | ✅ 2 423 tests réussis |
| Serveur MCP (outils officiels et Altitude)       | ✅ 1 979 tests réussis |
| Types du front (`web`, `live`)                   | ✅                     |
| Scénarios de bout en bout (Playwright, 12 lots)  | ✅ 12/12, 90 captures  |

Les commandes exactes sont dans [`PATCHES.md`](PATCHES.md#tests).

## 🧭 Ce qu'Altitude ne fait pas

Certaines fonctionnalités payantes n'ont volontairement pas été reprises, faute de besoin ou parce qu'elles toucheraient trop le cœur de Plane : connexion OIDC, SAML ou LDAP, rôles personnalisés, épopées, types de tâches, propriétés personnalisées, workflows d'états, intégrations GitLab et Slack, fonctions d'IA. Le détail de ces choix est dans [`docs/plane-plus/decision-fonctionnalites.md`](docs/plane-plus/decision-fonctionnalites.md).

## 🎨 Logo

Un « A » en forme de montagne, avec sa ligne de neige et un second pic derrière. Dans la version avec le nom, il sert de A au mot « Altitude ». Fichiers dans [`docs/assets`](docs/assets) :

| Variante                  | Fichiers                                           | Aperçu                                                                                          |
| ------------------------- | -------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Icône seule               | `altitude-icon.svg`, `altitude-icon-512.png`       | <img src="docs/assets/altitude-icon.svg" alt="Icône Altitude" width="48">                       |
| Icône et nom, fond clair  | `altitude-logo.svg`, `altitude-logo.png`           | <img src="docs/assets/altitude-logo.svg" alt="Logo Altitude" height="40">                       |
| Icône et nom, fond sombre | `altitude-logo-dark.svg`, `altitude-logo-dark.png` | <img src="docs/assets/altitude-logo-dark.svg" alt="Logo Altitude pour fond sombre" height="40"> |

## 📜 Licence et crédits

- Altitude est distribué sous licence **[GNU AGPL v3](LICENSE.txt)**, comme Plane. Si vous proposez une instance modifiée à des utilisateurs à travers un réseau, vous devez leur donner accès à vos modifications.
- Le socle est l'œuvre de [Plane Software, Inc. et de ses contributeurs](https://github.com/makeplane/plane). Altitude ajoute les applications `plane_plus`, les écrans `apps/web/plus` et les accroches listées dans `PATCHES.md`.
- Le serveur [Altitude-MCP](https://github.com/jfminatchy/Altitude-MCP) dérive de [`plane-mcp-server`](https://github.com/makeplane/plane-mcp-server), sous licence MIT.

<p align="center">
  <img src="docs/assets/altitude-icon.svg" alt="" width="48"><br>
  <sub>Si Altitude vous est utile, une ⭐ aide d'autres équipes à le trouver.</sub>
</p>
