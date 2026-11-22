# EcoCert – Site public (HTML / CSS / JS / Jinja2)

Pages : accueil, standards, annuaire des usines certifiées (recherche), détail d'une certification.

## Fichiers

```
frontend/
  app.py                  point d'entrée FastAPI (port 8080) : fichiers statiques + routeurs
  public_routes.py        routes du site public (APIRouter) + filtre de date + variables globales
  public_data.py          données : API du backend ou données de démonstration
  requirements.txt        fastapi, uvicorn, jinja2, httpx
  Dockerfile              installe les dépendances et lance uvicorn sur le port 8080
  templates/public/       gabarits Jinja2 du site public
      base.html           mise en page commune (en-tête, pied de page)
      home.html, standards.html, factories.html, factory_detail.html, 404.html
      _factory_results.html   liste de résultats (réutilisée par la recherche instantanée)
      _icons.html, _leaves.html   icônes SVG et décor
  static/css/public.css   styles + palette (variables CSS en haut du fichier)
  static/js/public.js     menu mobile, apparition au défilement, recherche instantanée
  static/favicon.svg
```

Le site fonctionne aussi **sans JavaScript** : la recherche devient un formulaire classique (bouton « Rechercher »).

## Lancer

### Avec Docker
```bash
docker compose up --build --no-deps frontend
```
`--no-deps` évite de démarrer le backend, PostgreSQL et Redis (inutile en mode démonstration).
Ouvrir http://localhost:8080

### Sans Docker (Python 3.11+), PowerShell
```powershell
cd frontend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:USE_MOCK = "true"
uvicorn app:app --reload --port 8080
```

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `USE_MOCK` | `true` | `true` : données fictives (bandeau orange). `false` : appelle l'API du backend |
| `API_URL` | `http://backend:8000` | Adresse du backend vue depuis le conteneur frontend |

Le rendu Jinja2 se fait côté serveur : le frontend appelle le backend directement (de serveur à serveur),
donc pas de problème de CORS pour ces appels.

## Contrat d'API attendu (à fournir par le backend)

Réponses en JSON. **Aucun document, rapport ni incohérence** ne doit apparaître.

| Route | Réponse |
|---|---|
| `GET /api/public/standards` | liste de `{ id, label_name, sector, description, thresholds, required_documents }` (standards au statut `PUBLISHED` ; `required_documents` = liste de types `EMISSION`, `PERMIT`, `SENSORS`, `INSPECTION`) |
| `GET /api/public/factories?q=&sector=&country=` | liste de `{ id, factory_name, sector, country, standard, global_score, awarded_at }` |
| `GET /api/public/factories/{id}` | un seul objet comme ci-dessus (404 si absent) |

Points d'attention pour le backend :
- La vue SQL `public_certified_factories` n'a pas de colonne `id` : ajouter `c.id AS id` (id de la certification).
- `q` filtre sur le nom de l'usine ; `sector` et `country` sur égalité exacte.
- `awarded_at` peut être une date (`2026-09-18`) ou un horodatage ISO : seul le jour est affiché.
- L'unité des seuils est affichée comme `mg/Nm³` (variable `THRESHOLD_UNIT` dans `public_routes.py`) : à confirmer avec l'enseignant.

## Pour les coéquipiers (espace usine, espace admin)

`app.py` est partagé. Chacun crée son propre routeur et l'ajoute :

```python
from factory_routes import router as factory_router
app.include_router(factory_router)
```
Les gabarits restent dans `templates/factory/` et `templates/admin/` ; le site public ne touche qu'à `templates/public/`.
Le bouton « Sign in » du site public pointe vers `APP_URL` (par défaut `/usine/demandes`) (variable dans `public_routes.py`).

## Palette

forest `#1F4530`, teal-dark `#2F655B`, teal `#508475`, leaf `#94B277`, brown-dark `#58392B`, brown `#815844`,
caramel `#AA7E5B`, sand `#D9BF98`, peach `#EBC399`, cream `#F4EBD6`, ink `#1E2A22`
(relevées sur la maquette, valeurs approximatives). Sur les fonds leaf, sand et peach : texte foncé.

## Langue

L'interface est en **anglais** (gabarits, messages, données de démonstration). Les commentaires du code et les fichiers `.md` restent en français.
