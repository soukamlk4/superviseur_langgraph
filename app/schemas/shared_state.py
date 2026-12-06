"""
SharedState — état interne d'orchestration du Superviseur.

Ne contient QUE ce qui est nécessaire au routage / à la décision du Superviseur.
Les contrats métier détaillés (résultat complet d'un test, mind map complète,
etc.) sont définis dans schemas/agents.py ; ici on ne garde que ce qui sert à
suivre et faire avancer le workflow (souvent un résumé ou un .model_dump()).
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TypeWorkflow(str, Enum):
    DIAGNOSTIC = "diagnostic"
    EVALUATION = "evaluation"
    NOUVEAU_CONTENU = "nouveau_contenu"
    DEMANDE_CARTE = "demande_carte"
    DEMANDE_PLAN = "demande_plan"
    QUESTION_COURS = "question_cours"


class EtatWorkflow(str, Enum):
    EN_COURS = "en_cours"
    TERMINE = "termine"
    ESCALADE_HUMAINE = "escalade_humaine"
    AGENT_EN_PANNE = "agent_en_panne"


class ActionSuivante(str, Enum):
    OBJECTIF_MAITRISE = "objectif_maitrise"
    RENFORCEMENT_CIBLE = "renforcement_cible"
    REMEDIATION = "remediation"
    ESCALADE_HUMAINE = "escalade_humaine"
    EN_VALIDATION = "en_validation"
    REPONSE_TUTEUR = "reponse_tuteur"
    CARTE_GENEREE = "carte_generee"
    PLAN_GENERE = "plan_genere"
    AUCUN_AGENT = "aucun_agent"


class SharedState(BaseModel):
    # --- Identifiants -----------------------------------------------------
    workflow_id: str
    event_id: str
    etudiant_id: Optional[str] = None
    objectif_id: Optional[str] = None
    filiere: Optional[str] = None
    niveau: Optional[str] = None
    type_workflow: TypeWorkflow

    # --- Sessions / scores --------------------------------------------------
    diagnostic_session: Optional[dict] = None
    evaluation_session: Optional[dict] = None
    mastery_state: Optional[dict] = Field(
        default=None, description="objectif_id -> score, alimenté après un test"
    )
    score: Optional[float] = None
    confidence: Optional[float] = None

    # --- Sorties d'agents (résumés utiles à l'orchestration) ---------------
    rapport_analyste: Optional[dict] = None
    recommandation: Optional[dict] = None
    plan_detaille: Optional[dict] = None
    mind_map: Optional[dict] = None
    tutor_response: Optional[dict] = None
    sources: list[str] = Field(default_factory=list)
    extracted_course: Optional[dict] = None

    # --- Erreurs / résilience ------------------------------------------------
    erreurs: list[str] = Field(default_factory=list)
    agent_en_panne: Optional[str] = None
    retry_count: int = 0

    # --- Suivi multi-cycles (remédiation / RM-06) ---------------------------
    cycle_count: int = 0
    cycle_sans_progres: int = 0

    # --- Résultat d'orchestration --------------------------------------------
    action_suivante: Optional[ActionSuivante] = None
    etat: EtatWorkflow = EtatWorkflow.EN_COURS

    # --- Traçabilité -----------------------------------------------------------
    derniere_maj: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        use_enum_values = True
