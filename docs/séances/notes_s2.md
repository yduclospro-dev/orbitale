# TP S2 — Design-first avec OpenAPI : notes

> **Travail réalisé le 8 décembre 2026 depuis PowerShell sous Windows.** Commandes testées avec Node.js, Spectral 6, Prism et Docker (Swagger UI).

## Partie 1 — TP guidé

**1. Lint de départ.** `npx --yes @stoplight/spectral-cli@6 lint openapi.yaml` ne signale aucune erreur sur le contrat de départ. Le lint reste vert à chaque étape.

**2. Schémas d'écriture.** `EventCreate` et `EventPatch` ne contiennent que les champs envoyés par le client, avec `additionalProperties: false` pour refuser les champs inconnus. `EventPatch` n'a aucun champ obligatoire, mais `minProperties: 1` interdit un corps vide. Les champs calculés par le serveur (`id`, `remaining`, `createdAt`, `updatedAt`) sont en `readOnly` dans `Event`.

**3. Erreurs partagées.** `BadRequest` (400), `Validation` (422) et `Conflict` (409) sont définies une seule fois dans `components/responses` et référencées par `$ref`. Elles sont toutes en `application/problem+json` (RFC 9457). `ValidationProblem` étend `Problem` avec `allOf` et ajoute un tableau `errors` d'objets `{ field, message }`.

Le contrat décrit aussi `UnsupportedMediaType` (415) pour les requêtes avec corps JSON.

| Opération              | Erreurs décrites                                   |
| ---------------------- | -------------------------------------------------- |
| Création (`POST`)      | `400`, `415`, `422` (et `404` / `409` selon la ressource) |
| Modification (`PATCH`) | `400`, `404`, `409`, `415`, `422`                  |
| Suppression (`DELETE`) | `400`, `404`, `409`                                |

**4. Billets.** Le code d'un billet suit `^ORB-[A-F0-9]{12}$`. `usedAt` vaut `null` tant que le billet n'est pas utilisé : en OpenAPI 3.1, on écrit `type: [string, "null"]` (et non `nullable: true`, qui est du 3.0).

**5. Documentation.** Swagger UI tourne dans Docker :

```powershell
docker run --rm -p 8080:8080 -e SWAGGER_JSON=/spec/openapi.yaml -v "${PWD}:/spec" swaggerapi/swagger-ui
```

Les opérations sont regroupées par tag (Événements, Billets, Commandes, Utilisateurs, Scans) et chaque schéma d'erreur est consultable.

## Partie 2 — TP autonome

**1. Commandes.** `OrderCreate` (`eventId`, `quantity` de 1 à 10, `buyerEmail`), `Order` (avec `tickets` et `total` en centimes) et les opérations `POST /v1/orders`, `GET /v1/orders/{orderId}`, `PATCH /v1/orders/{orderId}` et `GET /v1/orders/{orderId}/tickets`.

**Quelle erreur si l'événement est complet ?** Un **`409 Conflict`** : la requête est valide, mais incompatible avec l'état actuel de l'événement (plus assez de places). Ce n'est ni un `400` (la requête est bien formée) ni un `422` (les données respectent les règles de validation).

**2. Règle maison.** `orbitale-pas-de-verbe` s'applique à `$.paths` avec `field: "@key"` et `function: pattern` en `notMatch`. Elle détecte `/v1/createEvent`, vérifié sur une copie temporaire du contrat. Le contrat réel reste à 0 erreur.

**3. Mock.** Lancement : `npx --yes @stoplight/prism-cli mock openapi.yaml` (écoute sur `http://127.0.0.1:4010`).

| Test                                              | Résultat                            |
| ------------------------------------------------- | ----------------------------------- |
| Lecture d'un événement                            | `200`, exemple du contrat           |
| Création valide                                   | `201` avec `Location`               |
| Création invalide (`{"title":"ab","capacity":0}`) | `422` en `application/problem+json` |
| `Prefer: code=404`                                | `404` en `application/problem+json` |

Capture : `docs/mock.png`.

## Opérations du tableau S1

Les 17 opérations de `docs/ressources.md` sont décrites : événements (5), commandes (4), billets (1), scans (2) et utilisateurs (5). Les scans et les utilisateurs sont prévus dans le contrat mais ne sont pas encore implémentés. Les `401` et `403` ne sont pas décrits : l'authentification et les autorisations seront définies ultérieurement. Le contrat ne définit aucun filtre pour `GET /v1/events`.

## Bonus

- **Règle `orbitale-parametre-chemin-id`** : tout paramètre de chemin se termine par `Id`.
- **Exemples** : chaque réponse 200 et 201 a un exemple réaliste (`components/examples`), donc le mock renvoie des données parlantes.
- **Client TypeScript** : `npx --yes @openapitools/openapi-generator-cli generate -i openapi.yaml -g typescript-fetch -o client`.

**Que gagne l'équipe mobile ?** Elle n'écrit plus les appels HTTP à la main, elle a des types vérifiés à la compilation, le client suit le contrat (il suffit de le régénérer), et elle peut démarrer dès maintenant contre le mock.

> Le générateur actuel exige Java 11 ou plus. Sur Java 8, il faut épingler la version 6.6.0 dans `openapitools.json` (`"version": "6.6.0"`). Le client n'est pas versionné dans le dépôt.
