# TP guidé S1 — Réponses

> **Mesures réalisées le 7 décembre 2026 depuis PowerShell sous Windows.** Les réponses d'API peuvent évoluer.

## Étape 0 — Préparer le poste

1. `curl.exe --version` affiche `curl 8.22.0`.
2. `jq --version` affiche `jq-1.8.2`.
3. Le dépôt Orbitale est initialisé sur la branche `main` (commit initial `c407591`) et le dépôt distant `origin` est configuré. Les livrables sont placés dans `docs/`.

## Étape 1 — Anatomie d'un échange HTTP

**1. Ligne de requête et statut**

- Méthode et cible : `GET /repos/nodejs/node` sur `api.github.com`.
- Observé avec `curl.exe -v` : `GET /repos/nodejs/node HTTP/1.1`, puis `HTTP/1.1 200 OK`.

**2. Quatre en-têtes de réponse et leur rôle**

| En-tête                 | Rôle                                                                    |
| ----------------------- | ----------------------------------------------------------------------- |
| `Content-Type`          | Indique le type du corps (JSON pour l'objet dépôt).                     |
| `ETag`                  | Identifie la version d'une représentation pour le cache conditionnel.   |
| `Cache-Control`         | Donne les règles de conservation et de validation du cache.             |
| `X-RateLimit-Remaining` | Nombre de requêtes encore autorisées dans la fenêtre de quota courante. |

Sur cette réponse, `Content-Type` vaut `application/json; charset=utf-8`, l'`ETag` est `W/"9dd9dcfc0ccdd004ee9567e45f1a315dfeca572c614679eb2ad2e834dbf9215b"`, `Cache-Control` vaut `public, max-age=60, s-maxage=60` et `X-RateLimit-Remaining` vaut `57`.

**3. Limite de débit** : `X-RateLimit-Remaining: 57` indique le quota restant au moment de la mesure. À `0`, d'autres requêtes peuvent être refusées (`403` ou `429`) jusqu'à la réinitialisation ; le client doit suivre `X-RateLimit-Reset` et, s'il existe, `Retry-After`.

## Étape 2 — Cache conditionnel

**1.** Avec l'`ETag` récupéré par `curl.exe -I`, la requête GET conditionnelle a renvoyé **`304 Not Modified`** et `size_download=0`. La représentation n'ayant pas changé, le client réutilise sa copie en cache.

**2.** Sur mobile, ce mécanisme économise les données réseau, le temps de transfert et parfois la batterie. Selon la documentation GitHub, les réponses `304` aux **requêtes conditionnelles correctement authentifiées** ne sont pas décomptées du quota principal ; cela n'est pas garanti pour les appels anonymes.

## Étape 3 — Les erreurs

**1. Tableau comparatif**

| API     | Requête                                       | Statut                                                                            | Corps d'erreur                                       | Information utile                                   |
| ------- | --------------------------------------------- | --------------------------------------------------------------------------------- | ---------------------------------------------------- | --------------------------------------------------- |
| GitHub  | `GET /repos/nodejs/ce-depot-n-existe-pas`     | `404 Not Found` | JSON : `message: "Not Found"`, `documentation_url` | Vérifier le propriétaire et le nom du dépôt. |
| GitHub  | `DELETE /repos/nodejs/node` sans authentification | `401 Unauthorized` | JSON : `message: "Requires authentication"`, `documentation_url` | S'authentifier et disposer des droits requis. |
| API Géo | `GET /communes?codePostal=abc`                | `200 OK` | JSON : `[]` | Vérifier le format du code postal. |

La requête DELETE a été envoyée sans identifiants (`curl.exe -q`, qui ignore le fichier de configuration curl) et a été refusée avec `401`; aucune suppression n'a eu lieu.

**2. Erreur qui ne respecte pas la sémantique HTTP :** le cas discutable est l'API Géo : `abc` n'est pas un code postal valide, mais l'API répond `200 OK` avec `[]` au lieu d'une erreur de validation `4xx`. Si l'API traite le paramètre comme un simple filtre et que zéro résultat est valide, cette réponse peut toutefois être considérée comme une recherche réussie sans résultat.

**3. Réécriture de la réponse de l'API Géo au format RFC 9457** :

```http
HTTP/1.1 400 Bad Request
Content-Type: application/problem+json

{
  "type": "https://api.example.test/problems/invalid-postal-code",
  "title": "Code postal invalide",
  "status": 400,
  "detail": "Le paramètre codePostal doit contenir cinq chiffres."
}
```

## Étape 4 — Collections et pagination

**1.** `GET /communes?nom=Lyon&fields=nom,code,population` renvoie notamment Lyon (`code: 69123`, `population: 519127`). `nom=Lyon` filtre la collection et `fields=...` sélectionne les attributs demandés (la réponse observée contient aussi `_score`).

**2.** La commande `curl.exe -sSI "https://api.github.com/repos/nodejs/node/issues?per_page=5"` renvoie un en-tête **`Link`** vers la page suivante, avec `rel="next"` et `page=2`. Il ne faut pas la chercher dans le corps JSON.

**3.** Avantage : les données métier sont séparées des informations de navigation. Le client suit l'URL fournie par le serveur sans reconstruire lui-même la pagination.

## Étape 5 — Négociation de contenu

Les deux requêtes utilisent l'en-tête **`Accept`**. La variante raw renvoie du Markdown commençant par `# Node.js`; la variante HTML renvoie du HTML commençant par `<div id="readme">`. Les réponses observées sont `200` avec `Content-Type: application/vnd.github.raw+json; charset=utf-8` et `200` avec `Content-Type: application/vnd.github.html+json; charset=utf-8`. Si aucune représentation demandée n'est disponible et que la négociation est stricte, le code pertinent est **`406 Not Acceptable`**.

## Étape 6 — Échelle de Richardson

| API                                    | Niveau                                                        | Justification                                                                                                                                                                        |
| -------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| GitHub REST                            | **2** (avec certains liens, sans garantie du niveau 3 global) | `GET /repos/nodejs/node` et `DELETE /repos/{owner}/{repo}` distinguent ressources, méthodes et statuts HTTP. `Link: ...; rel="next"` fournit une navigation de collection.           |
| API Géo                                | **2** (pour ses lectures)                                     | `GET /communes?nom=Lyon&fields=nom,code,population` accède à une ressource de collection via HTTP, avec réponses et statuts adaptés. Aucun parcours HATEOAS complet n'est démontré.  |
| JSONPlaceholder (API de démonstration) | **2**                                                         | `GET /posts/1` renvoie `200 OK` et du JSON. L'API utilise des ressources et les méthodes HTTP ; ses écritures sont simulées et elle n'impose pas de navigation HATEOAS. |
