# orbitale

## Base de données

Par défaut, l'API utilise SQLite avec `DATABASE_PATH` (ou `orbitale.db`).
Pour utiliser PostgreSQL, démarre les services depuis la racine du dépôt :

```powershell
docker compose up -d
cd depart-python
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = "postgresql://<utilisateur>:<mot-de-passe>@localhost:5432/<base>"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 3000
```

Les paramètres de développement sont indiqués dans `docker-compose.yml`.
`DATABASE_URL` a priorité sur `DATABASE_PATH` ; une URL PostgreSQL invalide provoque une erreur au démarrage.

## Recette Newman

Avec l'API démarrée, lance la collection depuis la racine du dépôt :

```powershell
npx --yes newman run postman\orbitale.postman_collection.json --env-var baseUrl=http://localhost:3000
```