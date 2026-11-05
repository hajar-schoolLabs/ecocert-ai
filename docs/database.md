# Base de données — EcoCert AI

La base utilise PostgreSQL, SQLAlchemy pour décrire les tables et Alembic pour gérer les migrations.

## Organisation

- `backend/app/models/` : les 12 modèles SQLAlchemy et les enums.
- `backend/app/core/database.py` : connexion à PostgreSQL et sessions.
- `backend/migrations/env.py` : configuration Alembic.
- `backend/migrations/versions/` : fichiers de migration.

## Tables

| Table | Rôle |
|---|---|
| `users` | Comptes administrateur et usine |
| `factory` | Informations sur les usines |
| `standard` | Standards de certification |
| `standard_version` | Versions des standards et critères extraits |
| `criterion` | Critères et seuils à respecter |
| `required_document` | Types de documents demandés pour une version |
| `application` | Demandes de certification |
| `document` | Métadonnées des fichiers déposés |
| `analysis` | Tentatives d’analyse et résultats globaux |
| `agent_execution` | Suivi des agents pour chaque analyse |
| `criterion_result` | Résultat de chaque critère analysé |
| `decision` | Décision finale de certification |

Les fichiers PDF et CSV restent hors de la base. La table `document` conserve notamment leur clé de stockage.

## Appliquer la migration

Depuis la racine du projet, avec les images Docker déjà construites :

```bash
docker compose up -d db
docker compose run --rm --no-deps backend alembic upgrade head
```

La migration initiale `025a518070ca` crée les 12 tables, les enums, les index et les contraintes.

## Vérifications

Vérifier les relations entre les modèles :

```bash
docker compose run --rm --no-deps backend python check_models.py
```

Vérifier la migration appliquée :

```bash
docker compose run --rm --no-deps backend alembic current
```

Vérifier les différences détectables entre les modèles et la base :

```bash
docker compose run --rm --no-deps backend alembic check
```

Résultat attendu : `No new upgrade operations detected.`

## Modifications futures

Après une modification des modèles, générer une migration :

```bash
docker compose run --rm --no-deps backend alembic revision --autogenerate -m "describe schema change"
```

Relire le fichier généré avant de l’appliquer avec `alembic upgrade head`.