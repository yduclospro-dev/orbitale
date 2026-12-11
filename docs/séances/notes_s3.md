# Séance 3

## Suppression d'un événement

La suppression renvoie **409 Conflict** si des billets ont été vendus ou si des
commandes ou billets sont encore liés à l'événement. Son état empêche alors la
suppression, notamment pour préserver les références et l'historique.

## Annulation d'une commande

L'annulation est transactionnelle : la commande et ses billets passent à
`cancelled` et les places sont libérées. Un billet déjà utilisé entraîne un
`409`. Annuler à nouveau la commande ne libère pas les places une seconde fois.
