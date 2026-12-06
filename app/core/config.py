"""
Constantes de configuration du Superviseur.

Regroupées ici pour être ajustables en un seul endroit (et override-ables par
variables d'environnement plus tard, sans toucher au reste du code).
"""
from __future__ import annotations

from pydantic import BaseModel


class Settings(BaseModel):
    # Seuils de décision pédagogique (cahier des charges §3.2)
    SEUIL_MAITRISE: float = 80.0
    SEUIL_PARTIEL: float = 60.0

    # Résilience technique (WF8)
    MAX_RETRIES: int = 2
    TIMEOUT_SECONDS: float = 5.0
    DELAI_RETRY_SECONDS: float = 0.5

    # Remédiation / escalade pédagogique (RM-06)
    MAX_CYCLES_SANS_PROGRES: int = 3


settings = Settings()
