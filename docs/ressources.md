# TP autonome S1 — Ressources d'Orbitale

**Binôme :** Yann DUCLOS  
**Date :** 07/12/2026

## 1. Ressources métier

| Ressource       | Description                                              | Attributs principaux                                                             | Créée par                            | Lue par                                          |
| --------------- | -------------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------------ | ------------------------------------------------ |
| **Événement**   | Manifestation qui propose des billets.                   | `id`, `title`, `startsAt`, `venue`, `capacity`, `price`, `status`, `organizerId` | Organisateur                         | Public (si publié), organisateur, administrateur |
| **Billet**      | Droit d'accès individuel à un événement.                 | `id`, `eventId`, `orderId`, `status`, `qrToken`                                  | Serveur après une commande confirmée | Acheteur, contrôleur autorisé                    |
| **Commande**    | Achat ou réservation regroupant un ou plusieurs billets. | `id`, `buyerId`, `status`, `totalAmount`, `createdAt`                            | Acheteur authentifié via l'API       | Acheteur, administrateur                         |
| **Utilisateur** | Compte d'acheteur, d'organisateur ou de contrôleur.      | `id`, `name`, `email`, `role`                                                    | Utilisateur ou administrateur        | Lui-même, administrateur                         |
| **Scan**        | Tentative de contrôle d'un billet à l'entrée.            | `id`, `ticketId`, `gateId`, `scannedAt`, `decision`                              | Borne authentifiée                   | Contrôleur, organisateur autorisé                |

## 2. Relations et cardinalités

```mermaid
erDiagram
  UTILISATEUR ||--o{ EVENEMENT : organise
  UTILISATEUR ||--o{ COMMANDE : passe
  EVENEMENT ||--o{ BILLET : concerne
  COMMANDE ||--|{ BILLET : contient
  BILLET ||--o{ SCAN : recoit
```

- Un **utilisateur** peut organiser **0 à N événements** ; un événement a **1 organisateur**.
- Un **utilisateur** peut passer **0 à N commandes** ; une commande appartient à **1 utilisateur**.
- Un **événement** possède **0 à N billets** ; chaque billet concerne **1 événement**.
- Une **commande confirmée** contient **1 à N billets** ; chaque billet appartient à **1 commande**.
- Un **billet** peut être scanné **0 à N fois** ; chaque scan concerne **1 billet**. Seul le premier contrôle valide peut autoriser l'entrée.

## 3. Endpoints REST

| Méthode  | URI                            | Rôle                                               | Succès                                   | Erreurs possibles          |
| -------- | ------------------------------ | -------------------------------------------------- | ---------------------------------------- | -------------------------- |
| `GET`    | `/v1/events`                   | Lister les événements                              | `200`                                    | `422` (filtre incorrect)   |
| `POST`   | `/v1/events`                   | Créer un événement                                 | `201` + `Location: /v1/events/{eventId}` | `401`, `403`, `422`        |
| `GET`    | `/v1/events/{eventId}`         | Lire un événement                                  | `200`                                    | `403`, `404`               |
| `PATCH`  | `/v1/events/{eventId}`         | Modifier certains champs d'un événement            | `200`                                    | `403`, `404`, `409`, `422` |
| `DELETE` | `/v1/events/{eventId}`         | Supprimer un événement sans billets vendus         | `204`                                    | `403`, `404`, `409`        |
| `POST`   | `/v1/orders`                   | Créer une commande et ses billets                  | `201` + `Location: /v1/orders/{orderId}` | `401`, `404`, `409`, `422` |
| `GET`    | `/v1/orders/{orderId}`         | Lire une commande                                  | `200`                                    | `401`, `403`, `404`        |
| `PATCH`  | `/v1/orders/{orderId}`         | Annuler avec `{"status":"cancelled"}`              | `200`                                    | `401`, `403`, `404`, `409` |
| `GET`    | `/v1/orders/{orderId}/tickets` | Lister les billets d'une commande                  | `200`                                    | `403`, `404`               |
| `GET`    | `/v1/tickets/{ticketId}`       | Lire un billet                                     | `200`                                    | `401`, `403`, `404`        |
| `POST`   | `/v1/scans`                    | Enregistrer la tentative de validation d'un billet | `201` + `Location: /v1/scans/{scanId}`   | `401`, `403`, `404`, `422` |
| `GET`    | `/v1/scans/{scanId}`           | Lire le résultat d'un scan                         | `200`                                    | `403`, `404`               |

**Règles communes :** noms au pluriel, pas de verbe dans les URI, version `/v1`. Chaque création retourne `201 Created` avec `Location`, chaque suppression réussie retourne `204 No Content`. Une commande ne peut être créée que si suffisamment de places sont disponibles (`409` sinon). Un refus d'accès peut être représenté par un scan créé (`201`, `decision: "rejected"`) : l'opération de journalisation réussit, même si le billet n'autorise pas l'entrée.

## 4. Choix de conception

**Pourquoi `PATCH` plutôt que `PUT` pour modifier un événement ?**  
On utilise `PATCH /v1/events/{eventId}` pour modifier seulement les propriétés concernées, comme le titre ou la date. `PUT` correspond à un remplacement complet de la représentation, moins adapté à ces mises à jour partielles.

**Comment annuler une commande sans verbe dans l'URI ?**  
On envoie `PATCH /v1/orders/{orderId}` avec `{"status":"cancelled"}`. Le serveur vérifie que l'annulation est autorisée (par exemple qu'aucun billet n'a été utilisé) et renvoie `409 Conflict` si la commande ne peut plus changer d'état.

**Quelle ressource exposer aux bornes ?**  
La ressource **scan**, via `POST /v1/scans`, représente une tentative de validation. Elle permet de conserver le billet concerné, la borne, l'heure et la décision, sans créer d'endpoint avec un verbe tel que `/validateTicket`.

## 5. Questions ouvertes pour Camille

- Le paiement doit-il être confirmé avant l'émission des billets ?
- Un événement peut-il avoir plusieurs dates, ou faut-il une ressource « séance » distincte ?
- Un billet déjà utilisé peut-il être réadmis après décision manuelle ?
