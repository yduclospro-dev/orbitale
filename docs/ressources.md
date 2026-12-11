# TP autonome S1 — Ressources d'Orbitale

**Binôme :** Yann DUCLOS  
**Date :** 07/12/2026

## 1. Ressources métier

| Ressource       | Description                                              | Attributs principaux                                                     | Créée par                            | Lue par                           |
| --------------- | -------------------------------------------------------- | ------------------------------------------------------------------------ | ------------------------------------ | --------------------------------- |
| **Événement**   | Manifestation qui propose des billets.                   | `id`, `title`, `startsAt`, `venue`, `capacity`, `price`, `status`        | Organisateur                         | Public, organisateur              |
| **Billet**      | Droit d'accès individuel à un événement.                 | `id`, `eventId`, `orderId`, `code`, `status`, `usedAt`                   | Serveur après une commande confirmée | Acheteur, contrôleur              |
| **Commande**    | Achat ou réservation regroupant un ou plusieurs billets. | `id`, `eventId`, `quantity`, `buyerEmail`, `status`, `total`, `createdAt` | Acheteur                             | Acheteur, administrateur          |
| **Utilisateur** | Compte d'acheteur, d'organisateur ou de contrôleur.      | `id`, `name`, `email`, `role`                                            | Utilisateur ou administrateur        | Lui-même, administrateur          |
| **Scan**        | Tentative de contrôle d'un billet à l'entrée.            | `id`, `ticketId`, `gateId`, `scannedAt`, `decision`                      | Borne                                | Contrôleur, organisateur          |

Les utilisateurs et les scans sont prévus dans le contrat, mais ne sont pas
encore implémentés. L'authentification, les autorisations et la gestion des
identifiants de connexion seront définies ultérieurement.

## 2. Relations et cardinalités

```mermaid
erDiagram
  EVENEMENT ||--o{ COMMANDE : concerne
  EVENEMENT ||--o{ BILLET : concerne
  COMMANDE ||--|{ BILLET : contient
  BILLET ||--o{ SCAN : recoit
```

- Un **événement** possède **0 à N commandes** ; chaque commande concerne **1 événement**.
- Un **événement** possède **0 à N billets** ; chaque billet concerne **1 événement**.
- Une **commande confirmée** contient **1 à N billets** ; chaque billet appartient à **1 commande**.
- Un **billet** peut être scanné **0 à N fois** ; chaque scan concerne **1 billet**.
- Les liens entre utilisateurs, événements et commandes seront précisés avec l'authentification ; une commande peut actuellement être créée avec `buyerEmail`.

## 3. Endpoints REST

| Méthode  | URI                            | Rôle                                               | Succès                                   | Erreurs possibles          |
| -------- | ------------------------------ | -------------------------------------------------- | ---------------------------------------- | -------------------------- |
| `GET`    | `/v1/events`                   | Lister les événements                              | `200`                                    | —                          |
| `POST`   | `/v1/events`                   | Créer un événement                                 | `201` + `Location: /v1/events/{eventId}` | `400`, `415`, `422`        |
| `GET`    | `/v1/events/{eventId}`         | Lire un événement                                  | `200`, `304`                             | `400`, `404`               |
| `PATCH`  | `/v1/events/{eventId}`         | Modifier certains champs d'un événement            | `200`                                    | `400`, `404`, `409`, `412`, `415`, `422`, `428` |
| `DELETE` | `/v1/events/{eventId}`         | Supprimer un événement sans billets vendus         | `204`                                    | `400`, `404`, `409`        |
| `POST`   | `/v1/orders`                   | Créer une commande et ses billets                  | `201` + `Location: /v1/orders/{orderId}` | `400`, `404`, `409`, `415`, `422` |
| `GET`    | `/v1/orders/{orderId}`         | Lire une commande                                  | `200`                                    | `400`, `404`               |
| `PATCH`  | `/v1/orders/{orderId}`         | Annuler avec `{"status":"cancelled"}`              | `200`                                    | `400`, `404`, `409`, `415`, `422` |
| `GET`    | `/v1/orders/{orderId}/tickets` | Lister les billets d'une commande                  | `200`                                    | `400`, `404`               |
| `GET`    | `/v1/tickets/{ticketId}`       | Lire un billet                                     | `200`                                    | `400`, `404`               |
| `POST`   | `/v1/scans`                    | Enregistrer une tentative de validation           | `201` + `Location: /v1/scans/{scanId}`   | `400`, `404`, `415`, `422` |
| `GET`    | `/v1/scans/{scanId}`           | Lire le résultat d'un scan                         | `200`                                    | `400`, `404`               |
| `GET`    | `/v1/users`                    | Lister les utilisateurs                           | `200`                                    | —                          |
| `POST`   | `/v1/users`                    | Créer un utilisateur                              | `201` + `Location: /v1/users/{userId}`   | `400`, `409`, `415`, `422` |
| `GET`    | `/v1/users/{userId}`           | Lire un utilisateur                               | `200`                                    | `400`, `404`               |
| `PATCH`  | `/v1/users/{userId}`           | Modifier un utilisateur                           | `200`                                    | `400`, `404`, `409`, `415`, `422` |
| `DELETE` | `/v1/users/{userId}`           | Supprimer un utilisateur                          | `204`                                    | `400`, `404`, `409`        |

**Règles communes :** noms au pluriel, pas de verbe dans les URI, version `/v1`. Chaque création retourne `201 Created` avec `Location`, chaque suppression réussie retourne `204 No Content`. Une commande ne peut être créée que si suffisamment de places sont disponibles (`409` sinon).

Pour un événement, `If-None-Match` permet d'obtenir `304` si sa version est inchangée. Sa modification exige `If-Match` : `428` si l'en-tête manque et `412` si la version ne correspond plus.

Pour une commande, l'en-tête facultatif `Idempotency-Key` contient 8 à 64 lettres ASCII, chiffres ou tirets. Pour un même acheteur, rejouer la même commande avec cette clé renvoie la réponse initiale et `Idempotent-Replayed: true`, sans réserver de nouvelles places. Réutiliser la clé pour une autre commande renvoie `422`.

Un refus d'accès peut être enregistré avec `201` et `decision: "rejected"` :
la journalisation a réussi, même si le billet n'autorise pas l'entrée.

## 4. Choix de conception

**Pourquoi `PATCH` plutôt que `PUT` pour modifier un événement ?**  
On utilise `PATCH /v1/events/{eventId}` pour modifier seulement les propriétés concernées, comme le titre ou la date. `PUT` correspond à un remplacement complet de la représentation, moins adapté à ces mises à jour partielles.

**Comment annuler une commande sans verbe dans l'URI ?**  
On envoie `PATCH /v1/orders/{orderId}` avec `{"status":"cancelled"}`. Le serveur vérifie que l'annulation est autorisée (par exemple qu'aucun billet n'a été utilisé) et renvoie `409 Conflict` si la commande ne peut plus changer d'état.

**Quelle ressource exposer aux bornes ?**

La ressource **scan**, via `POST /v1/scans`, représente une tentative de validation.
Elle conserve le billet, la borne, l'heure et la décision.

## 5. Questions ouvertes pour Camille

- Le paiement doit-il être confirmé avant l'émission des billets ?
- Un événement peut-il avoir plusieurs dates, ou faut-il une ressource « séance » distincte ?
- Un billet déjà utilisé peut-il être réadmis après décision manuelle ?
