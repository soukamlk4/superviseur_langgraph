"""
Contrats d'ENTRÉE côté API — ce que le Superviseur reçoit depuis l'extérieur
(Frontend / Gateway). Ne pas confondre avec schemas/agents.py, qui décrit les
contrats entre le Superviseur et les agents.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.agents import StudentAnswer


class EventRequest(BaseModel):
    """Enveloppe générique utilisée par le dispatcher POST /events."""
    event_id: str
    type_evenement: str = Field(
        description="ex: demande_diagnostic, demande_evaluation, nouveau_contenu, "
                    "demande_carte, demande_plan, question_cours"
    )
    etudiant_id: Optional[str] = None
    payload: dict = Field(default_factory=dict, description="Contenu spécifique au workflow")


class DiagnosticRequest(BaseModel):
    event_id: str
    etudiant_id: str
    filiere: str
    niveau: str


class EvaluationRequest(BaseModel):
    event_id: str
    etudiant_id: str
    objectif_id: str
    workflow_id: Optional[str] = Field(
        default=None,
        description="Si fourni, ce cycle CONTINUE un workflow existant (re-test "
                    "après remédiation) : cycle_count et cycle_sans_progres sont "
                    "conservés. Si absent, c'est un premier essai sur l'objectif.",
    )
    reponses: list[StudentAnswer] = Field(
        default_factory=list,
        description="Optionnel : dans les tests, le MockEvaluateur simule sa "
                    "propre boucle et n'en a pas besoin en entrée.",
    )


class ContentRequest(BaseModel):
    event_id: str
    document_id: str
    fichier_url: str
    validateur_id: str
    matiere: Optional[str] = None
    niveau: Optional[str] = None


class MindMapRequest(BaseModel):
    event_id: str
    etudiant_id: str
    objectif_id: Optional[str] = None


class PlanRequest(BaseModel):
    event_id: str
    etudiant_id: str
    objectif_id: Optional[str] = None


class TutorQuestionRequest(BaseModel):
    event_id: str
    etudiant_id: str
    question: str
    objectif_id: Optional[str] = None
