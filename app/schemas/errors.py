"""
Format d'erreur standardisé renvoyé par l'API en cas de payload invalide,
d'agent en panne, ou de type d'événement inconnu.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str
    agent: Optional[str] = None
    workflow_id: Optional[str] = None
    details: Optional[dict] = None
