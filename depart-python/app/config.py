"""Configuration : tout vient de l'environnement, avec des valeurs par défaut pour le développement."""

import os

DATABASE_PATH = os.getenv("DATABASE_PATH", "orbitale.db")
DATABASE_URL = os.getenv("DATABASE_URL")

MAX_ORDER_QUANTITY = 10
# Le total doit tenir dans une colonne PostgreSQL INTEGER, même pour 10 billets.
MAX_ORDER_TOTAL_CENTS = 2_147_483_647
MAX_EVENT_PRICE_CENTS = MAX_ORDER_TOTAL_CENTS // MAX_ORDER_QUANTITY
