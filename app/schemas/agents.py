"""
Contrats d'entrée/sortie ENTRE le Superviseur et chaque agent.

C'est CE fichier que les vrais agents devront respecter pour remplacer les
mocks sans que le Superviseur (workflows/*.py) n'ait à changer.

Ne pas confondre avec schemas/shared_state.py (état interne d'orchestration)
ni schemas/events.py (ce que l'API reçoit depuis l'extérieur).
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Évaluateur — même moteur pour le diagnostic ET l'évaluation formative.
# Il gère lui-même TOUTE la boucle adaptative (item -> réponse -> item...) ;
# le Superviseur ne voit jamais un item individuel, seulement EvaluationResult.
# ---------------------------------------------------------------------------

class Item(BaseModel):
    item_id: str
    objectif_id: str
    difficulte: float = Field(ge=0, le=1)
    enonce: Optional[str] = None  # inutile pour les mocks, utile pour le vrai agent


class StudentAnswer(BaseModel):
    item_id: str
    reponse: str
    correcte: Optional[bool] = None  # renseigné par l'Évaluateur, jamais fourni en entrée


class EvaluationResult(BaseModel):
    """Sortie unique de l'Évaluateur, APRÈS qu'il a géré toute la boucle en interne."""
    session_id: str
    etudiant_id: str
    objectif_id: Optional[str] = Field(
        default=None, description="None pour un diagnostic multi-objectifs"
    )
    score_global: float = Field(ge=0, le=100)
    score_par_objectif: dict[str, float] = Field(default_factory=dict)
    confiance: float = Field(ge=0, le=1)
    items_utilises: list[str] = Field(default_factory=list)
    nb_items: int = 0
    test_termine: bool = True
    test_interrompu: bool = False


# ---------------------------------------------------------------------------
# Analyste
# ---------------------------------------------------------------------------

class CauseProbable(str, Enum):
    NOTION_NON_COMPRISE = "notion_non_comprise"
    ERREUR_METHODE = "erreur_methode"
    MANQUE_PRATIQUE = "manque_pratique"
    DIFFICULTE_LECTURE = "difficulte_lecture"


class AnalystReport(BaseModel):
    etudiant_id: str
    objectif_id: Optional[str] = None
    forces: list[str] = Field(default_factory=list)
    lacunes: list[str] = Field(default_factory=list)
    tendances: str = ""
    rapport: str = ""
    cause_probable: Optional[CauseProbable] = None


# ---------------------------------------------------------------------------
# Conseiller
# ---------------------------------------------------------------------------

class RecommendationItem(BaseModel):
    objectif_id: str
    ressource_id: str
    priorite: int
    justification: str = Field(description="Obligatoire : objectif visé + raison de la proposition")


class Recommendation(BaseModel):
    etudiant_id: str
    plan_id: str
    items: list[RecommendationItem] = Field(default_factory=list)
    date_generation: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Cartographe — deux sorties distinctes : MindMap (visuel) et LearningPlan
# (texte/étapes), utilisées par deux workflows différents (carte.py / plan.py)
# ---------------------------------------------------------------------------

class MindMapNode(BaseModel):
    node_id: str
    label: str
    objectif_id: Optional[str] = None


class MindMapEdge(BaseModel):
    source: str
    target: str


class MindMap(BaseModel):
    etudiant_id: str
    objectif_id: Optional[str] = None
    noeuds: list[MindMapNode] = Field(default_factory=list)
    liens: list[MindMapEdge] = Field(default_factory=list)
    branche_ciblee: bool = Field(
        default=False,
        description="True si c'est une sous-branche (remédiation), pas la carte entière",
    )


class LearningPlan(BaseModel):
    etudiant_id: str
    objectif_id: Optional[str] = None
    etapes: list[str] = Field(default_factory=list)
    ressources: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Tuteur
# ---------------------------------------------------------------------------

class TutorRequest(BaseModel):
    etudiant_id: str
    question: str
    objectif_id: Optional[str] = None
    historique_conversation: list[dict] = Field(default_factory=list)


class TutorResponse(BaseModel):
    reponse: Optional[str] = None
    sources: list[str] = Field(default_factory=list)
    confiance: float = Field(ge=0, le=1)
    suggestion: Optional[str] = None
    contexte_suffisant: bool = True


# ---------------------------------------------------------------------------
# Extracteur
# ---------------------------------------------------------------------------

class ContentExtractionRequest(BaseModel):
    document_id: str
    fichier_url: str
    matiere: Optional[str] = None
    niveau: Optional[str] = None


class ContentExtractionResult(BaseModel):
    document_id: str
    course_json_version: str
    chapitres: list[str] = Field(default_factory=list)
    seances: list[str] = Field(default_factory=list)
    objectifs: list[str] = Field(default_factory=list)
    score_confiance: float = Field(ge=0, le=1)
    erreurs_extraction: list[str] = Field(default_factory=list)
    statut: str = Field(default="en_validation")
