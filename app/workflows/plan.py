"""
Workflow DEMANDE_PLAN — StateGraph LangGraph à un seul node.
Même agent que demande_carte (Cartographe), méthode et sortie différentes.
"""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END

from app.core.logging import get_logger
from app.clients.resilience import appeler_avec_resilience
from app.state.store import creer_state, sauvegarder_state
from app.schemas.events import PlanRequest
from app.schemas.shared_state import SharedState, TypeWorkflow, EtatWorkflow, ActionSuivante
from app.schemas.agents import LearningPlan
from app.workflows._graph_utils import update_echec

logger = get_logger("SUPERVISEUR")

_GRAPH_CACHE: dict[tuple, object] = {}


def _build_graph(cartographe):

    async def node_cartographe(state: SharedState) -> dict:
        try:
            plan: LearningPlan = await appeler_avec_resilience(
                "cartographe",
                lambda: cartographe.generer_plan(state.etudiant_id, objectif_id=state.objectif_id),
                state,
            )
        except Exception:
            return update_echec(state)

        logger.info(f"[CARTOGRAPHE] plan généré — workflow_id={state.workflow_id}")
        return {
            "plan_detaille": plan.model_dump(),
            "etat": EtatWorkflow.TERMINE,
            "action_suivante": ActionSuivante.PLAN_GENERE,
            "retry_count": state.retry_count,
        }

    graph = StateGraph(SharedState)
    graph.add_node("cartographe", node_cartographe)
    graph.add_edge(START, "cartographe")
    graph.add_edge("cartographe", END)

    return graph.compile()


async def executer_demande_plan(request: PlanRequest, cartographe) -> SharedState:
    state = creer_state(
        event_id=request.event_id,
        etudiant_id=request.etudiant_id,
        objectif_id=request.objectif_id,
        type_workflow=TypeWorkflow.DEMANDE_PLAN,
    )
    logger.info(f"[SUPERVISEUR] Demande de plan (LangGraph) — workflow_id={state.workflow_id}")

    cle = (id(cartographe),)
    if cle not in _GRAPH_CACHE:
        _GRAPH_CACHE[cle] = _build_graph(cartographe)
    graph = _GRAPH_CACHE[cle]

    resultat = await graph.ainvoke(state)
    state_final = SharedState(**resultat)

    sauvegarder_state(state_final)
    return state_final
