"""Configuration : tout vient de l'environnement, avec des valeurs par défaut pour le développement."""

import os

DATABASE_PATH = os.getenv("DATABASE_PATH", "orbitale.db")
DATABASE_URL = os.getenv("DATABASE_URL")
