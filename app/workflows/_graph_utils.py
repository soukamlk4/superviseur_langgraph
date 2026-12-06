"""
Utilitaires partagés par les graphes LangGraph de workflows/*.py.
Pas un workflow en soi — juste pour éviter de dupliquer 6 fois la même
logique de routage après l'échec d'un agent.
"""
from __future__ import annotations

from app.schemas.shared_state import ActionSuivante, EtatWorkflow, SharedState


def update_echec(state: SharedState) -> dict:
    """
    Update à renvoyer par un node dont l'appel à un agent a épuisé tous ses
    essais (AgentIndisponibleError, cf. clients/resilience.py). Les valeurs
    agent_en_panne/erreurs/retry_count ont déjà été posées sur `state` par
    appeler_avec_resilience ; on les relaie explicitement car LangGraph
    fusionne uniquement les clés renvoyées par le node, pas l'objet entier.
    """
    return {
        "etat": EtatWorkflow.AGENT_EN_PANNE,
        "action_suivante": ActionSuivante.ESCALADE_HUMAINE,
        "agent_en_panne": state.agent_en_panne,
        "erreurs": state.erreurs,
        "retry_count": state.retry_count,
    }


def route_apres_echec(state: SharedState) -> str:
    """Si le node précédent a marqué l'état en panne, router directement
    vers END plutôt que d'appeler le node suivant de la cascade."""
    return "fin" if state.etat == EtatWorkflow.AGENT_EN_PANNE else "continuer"
