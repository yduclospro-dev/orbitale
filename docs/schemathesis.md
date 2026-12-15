# Séance 6 — Analyse Schemathesis

## Contexte

Le 15 décembre 2026, Schemathesis 4.36.1 a été lancé avec
`--max-examples 50` sur les 22 opérations du contrat, contre une API isolée
utilisant SQLite en mémoire. Les quatre phases ont été exécutées : exemples,
couverture, fuzzing et scénarios avec état.

Résultat : **1 494 cas générés, 15 cas en échec et 17 alertes distinctes**.
Les deux requêtes qui renvoient 500 produisent chacune deux alertes :
erreur serveur et code de statut non documenté. Le résultat varie selon les
données générées et ne prouve pas l'absence d'autres erreurs.

## Échecs, analyses et décisions

Ce tableau décrit le lancement initial. Les corrections et précisions appliquées
depuis sont indiquées après le tableau ; les autres décisions restent **à réaliser**.

| Échec | Analyse | Décision |
| --- | --- | --- |
| `GET /v1/events`, 422 | `from` et `to` étaient vides : le contrat acceptait des chaînes quelconques, mais l'API attend des dates. Le curseur fourni ne représentait pas une position décodable. | Corrigé pour les dates ; contrat précisé pour le curseur et son rejet. |
| `GET /v1/users`, 404 non documenté | L'opération figure dans le contrat prévisionnel, mais la route n'est pas encore implémentée. | Exclure temporairement les opérations utilisateurs de la recette de l'implémentation actuelle et les réintégrer lorsqu'elles seront implémentées. |
| `GET /v2/events`, 422 | Même problème que pour la v1 : dates vides et curseur non décodable. | Corrigé pour les dates ; contrat précisé pour le curseur et son rejet. |
| `PATCH /v1/events/{eventId}`, 412 | L'en-tête `If-Match` est vide ; il ne correspond pas à la version de l'événement. Schemathesis traitait néanmoins la requête comme valide. | Contrat précisé : valeur non vide, précondition et réponse 412 documentées. |
| `PATCH /v2/events/{eventId}`, 412 | Même cas avec un `If-Match` vide en v2. | Même précision que pour la v1. |
| `POST /v1/events`, 500 | Le prix `9223372036854775808` dépasse la capacité d'un entier SQLite. Le contrat et la validation ne fixaient pas de maximum. | Corrigé : limiter les prix et tester les bornes, y compris le total des commandes. |
| `POST /v1/events`, 422 | Le contrat considère `1.0` comme un entier, mais la validation Python stricte le refusait pour `price`. | Corrigé : accepter les nombres de valeur entière et tester les entrées invalides. |
| `POST /v1/orders`, 422 | L'identifiant fourni par l'exemple ne correspond pas à un événement publié dans la base de test. La règle métier exige pourtant un événement existant et publié. | Justifier ce refus dépendant de l'état métier ; tester aussi une commande avec un événement réellement créé et publié. |
| `POST /v1/users`, 404 non documenté | L'opération est prévue au contrat mais n'est pas encore implémentée. | Même décision que pour la lecture des utilisateurs. |
| `POST /v2/events`, 500 | Le même prix trop grand est envoyé dans `price.amount` et dépasse la capacité de SQLite. | Corrigé : appliquer la même limite et les mêmes tests à la v2. |
| `POST /v2/events`, 422 | Un montant décimal de valeur entière était accepté par le schéma mais refusé par la validation stricte. | Corrigé : appliquer la même validation en v2. |
| scénario `PATCH /v2/events/{eventId}`, 422 | Après création, un montant décimal de valeur entière était refusé à la validation. Le scénario contient aussi un `If-Match` faible, qui doit être analysé séparément. | Corrigé pour le montant ; analyser séparément la précondition. |
| scénario `PATCH /v1/events/{eventId}`, 422 | Une capacité décimale de valeur entière était refusée à la validation, alors que le schéma la considère entière. Le scénario contient aussi un `If-Match` à analyser séparément. | Corrigé pour la capacité ; analyser séparément la précondition. |
| scénario de suppression v1/v2, 404 | L'événement créé en v1 est supprimé en v2, puis le scénario tente de le supprimer à nouveau en v1. Les deux versions partagent la ressource. | Faux positif : le 404 après la première suppression est attendu. Un test explicite vérifie ce comportement. |
| `TRACE /v1/scans`, 404 au lieu de 405 | L'opération de scan existe dans le contrat prévisionnel, mais aucune route scans n'est encore implémentée : l'API ne reconnaît donc pas le chemin. | Exclure temporairement les opérations scans de la recette de l'implémentation actuelle et les réintégrer lorsqu'elles seront implémentées. |

Un avertissement signale également des données de test manquantes pour les
opérations utilisateurs et scans. Il est lié à leur absence d'implémentation.

## Correction des prix

La création et la modification en v1 et v2 acceptent désormais un prix de
0 à **214 748 364 centimes**. Au-delà, elles renvoient 422. Cette limite
permet de commander jusqu'à 10 billets sans dépasser le maximum de
2 147 483 647 d'un entier PostgreSQL. Pour les événements enregistrés avant
cette limite, une commande dont le total est trop élevé renvoie 409 sans
réserver de places.

Les bornes ont été testées sur SQLite et PostgreSQL. Un nouveau lancement
Schemathesis sur SQLite, avec 50 exemples et les 22 opérations, a généré
1 259 cas : 12 échecs et aucun code 500 signalé. Les autres échecs restent
à analyser ou à corriger ; ce résultat ne garantit pas l'absence d'autres 500.

## Correction des nombres entiers

Pour la capacité et le prix des événements en v1 et v2, les nombres JSON
sans partie fractionnaire, comme `1.0`, sont acceptés et convertis en entiers.
Les fractions, chaînes, booléens et valeurs hors limites restent refusés. À ce
stade, la quantité des commandes n'avait pas encore été modifiée.

Un nouveau lancement Schemathesis sur SQLite, avec 50 exemples et les
22 opérations, a généré 1 249 cas : 8 échecs et aucun code 500 signalé.
Les échecs restants dépendent notamment des routes non implémentées et des
préconditions. Les tests générés ne garantissent pas l'absence d'autres cas.

## Correction du contrat des filtres de dates

Le contrat décrit désormais les formes usuelles acceptées pour `from` et `to`
en v1 et v2 : date seule, date-heure avec fuseau et date-heure sans fuseau.
L'API n'a pas été modifiée : une heure sans fuseau reste interprétée en UTC,
et une date seule en borne `to` inclut toute la journée. L'API peut aussi
accepter d'autres variantes ISO 8601 non représentées par ce schéma.
La validité calendaire et la normalisation en UTC restent vérifiées par
l'API ; certains contrôles de format peuvent dépendre de l'outil utilisé.

Le schéma a été vérifié avec des dates valides, des dates invalides et des
chaînes vides. Les filtres et bornes inclusives ont été vérifiés en v1 et v2.
Un lancement Schemathesis sur SQLite, avec 50 exemples et les 22 opérations,
a généré 1 639 cas et signalé 8 échecs, sans erreur 500. Les deux échecs
restants sur la liste des événements concernent un curseur généré (`0`) qui
ne provient pas du serveur, et non les dates.

## Précision des curseurs et de If-Match

En v1 et v2, le contrat précise qu'un curseur doit représenter une position
décodable et recommande de réutiliser `page.nextCursor` ou le lien `next`.
Sa longueur minimale est désormais de deux caractères : `0` ne peut pas être
décodé. Le schéma ne peut pas garantir qu'un curseur généré plus long contient
une position valide ; l'API renvoie 422 si ce n'est pas le cas. Le curseur
n'est pas signé : une position valide peut aussi être fabriquée par un client.

Pour `If-Match`, le contrat exige la présence de l'en-tête mais autorise sa
valeur vide : l'API renvoie alors 412, comme pour une valeur sans correspondance.
Même une valeur non vide peut ne pas correspondre à la version actuelle ; le
schéma seul ne peut pas garantir la satisfaction de cette précondition. Les
refus correspondants sont donc à analyser selon l'état de la ressource, sans
désactiver globalement les contrôles Schemathesis.

Un nouveau lancement sur SQLite isolé, avec 50 exemples et les 22 opérations,
a généré **1 312 cas et 10 échecs**, sans erreur 500 signalée :

- Deux curseurs `0=` sont conformes au schéma mais non décodables : 422.
- Deux valeurs `If-Match: 0` sont conformes au schéma mais ne correspondent
  pas à la version : 412.
- Deux valeurs `If-Match` vides ne respectent plus le schéma et reçoivent
  412. Schemathesis signale ce statut comme une acceptation de donnée invalide,
  bien que la modification ait été refusée.
- Une commande est refusée car l'événement de l'exemple n'existe pas ou
  n'est pas publié : 422.
- Trois échecs concernent les routes users et scans non implémentées.

Ce résultat ne signifie pas que les requêtes refusées ont réussi. Il montre
notamment les limites des contrôles génériques face aux curseurs et aux
préconditions. Le nombre de cas et d'échecs varie selon les données générées.

## Correction de la quantité des commandes

La quantité accepte désormais les nombres JSON de valeur entière entre 1 et
10, par exemple `1.0`, convertis en entiers. Les fractions, chaînes, booléens
et valeurs hors limites restent refusés. Une commande `1.0` rejouée avec la
même clé d'idempotence et la quantité `1` est reconnue comme identique.
Cette correction a été vérifiée par des tests d'intégration ; le lancement
Schemathesis décrit ci-dessus est antérieur à cette modification.

Un lancement après cette correction, sur SQLite isolé et avec 50 exemples, a
exclu les routes users et scans sans désactiver de contrôle : 15 opérations
sur 22 ont été testées, pour **1 021 cas et 7 échecs**, sans 500 signalé.
Ces échecs concernent deux curseurs non décodables, quatre préconditions
`If-Match` non satisfaites et une commande pour un événement inexistant ou
non publié. Le test ciblé des quantités complète ce lancement génératif.

## Périmètre et exclusions

Les utilisateurs et les scans restent dans `openapi.yaml` pour préparer leur
implémentation. Leur absence constitue un **décalage connu** entre le contrat
complet et l'API actuelle, pas un faux positif au sens strict.

Pour les prochains tests de l'implémentation actuelle, les deux familles de
routes peuvent être exclues de façon ciblée :

```powershell
st run openapi.yaml --url http://localhost:3000 --max-examples 50 `
  --phases examples,coverage,fuzzing `
  --exclude-path-regex '^/v1/(users|scans)(/|$)'
```

Le filtre sélectionne 15 opérations sur 22 ; il ne prouve donc pas la
conformité du contrat complet.

## Paramètres de la CI

Le workflow `.github/workflows/ci-python.yml` exécute Schemathesis sur ces
15 opérations contre une instance SQLite en mémoire. La recette Newman vérifie
séparément l'instance PostgreSQL. Le générateur peut envoyer U+0000 dans les
chaînes ; SQLite le prend en charge, contrairement aux champs texte
PostgreSQL. Le test génératif reste sur SQLite tant que ce cas n'est pas ajouté
au contrat comme entrée refusée, et ne prétend donc pas fuzz-er cette différence
entre les deux bases.

La CI lance les phases obligatoires `examples`, `coverage` et `fuzzing`.
Elle omet `stateful`, qui est un bonus du TP : les scénarios générés peuvent
supprimer en v2 une ressource créée en v1 puis tenter à nouveau sa suppression
en v1, ce qui déclenche à tort ST302. La commande exclut aussi deux contrôles
génériques, avec les justifications suivantes :

- `positive_data_acceptance` suppose qu'une requête valide au seul regard du
  schéma réussit. Il ne tient pas compte des préconditions `If-Match`, de la
  validité sémantique d'un curseur ni de l'existence et de la publication de
  l'événement commandé. L'API refuse correctement ces cas ; ils sont couverts
  par les tests d'intégration et décrits dans le tableau ci-dessus.
- `missing_required_header` considère comme défaut le refus d'une requête à
  laquelle manque un en-tête obligatoire. Pour `If-Match`, l'API renvoie
  explicitement 428 conformément au contrat ; ce faux positif connu est
  également décrit dans le support de la séance.

Ces exclusions s'appliquent aux contrôles nommés sur toutes les opérations
testées. Les contrôles restants, notamment l'absence de réponse 5xx, restent
actifs. Les routes users/scans sont exclues séparément par chemin jusqu'à leur
implémentation.