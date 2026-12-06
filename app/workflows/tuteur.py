"""
Workflow QUESTION_COURS — StateGraph LangGraph à un seul node.

Seul workflow à agent unique, sans chaîne d'agents ni décision de
branchement du Superviseur (RM-07 : le Tuteur cite ses sources ou signale
une incertitude, il ne déclenche jamais un autre agent).
"""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig

from app.core.logging import get_logger
from app.clients.resilience import appeler_avec_resilience
from app.state.store import creer_state, sauvegarder_state
from app.schemas.events import TutorQuestionRequest
from app.schemas.shared_state import SharedState, TypeWorkflow, EtatWorkflow, ActionSuivante
from app.schemas.agents import TutorRequest, TutorResponse
from app.workflows._graph_utils import update_echec

logger = get_logger("SUPERVISEUR")

_GRAPH_CACHE: dict[tuple, object] = {}


def _build_graph(tuteur):

    async def node_tuteur(state: SharedState, config: RunnableConfig) -> dict:
        request: TutorQuestionRequest = config["configurable"]["request"]
        tutor_request = TutorRequest(
            etudiant_id=state.etudiant_id,
            question=request.question,
            objectif_id=state.objectif_id,
        )
        try:
            reponse: TutorResponse = await appeler_avec_resilience(
                "tuteur", lambda: tuteur.repondre(tutor_request), state
            )
        except Exception:
            return update_echec(state)

        if not reponse.contexte_suffisant:
            logger.info(f"[TUTEUR] contexte insuffisant — workflow_id={state.workflow_id}")
        else:
            logger.info(f"[TUTEUR] réponse fournie confiance={reponse.confiance}")

        return {
            "tutor_response": reponse.model_dump(),
            "sources": reponse.sources,
            "confidence": reponse.confiance,
            "etat": EtatWorkflow.TERMINE,
            "action_suivante": ActionSuivante.REPONSE_TUTEUR,
            "retry_count": state.retry_count,
        }

    graph = StateGraph(SharedState)
    graph.add_node("tuteur", node_tuteur)
    graph.add_edge(START, "tuteur")
    graph.add_edge("tuteur", END)

    return graph.compile()


async def executer_question_cours(request: TutorQuestionRequest, tuteur) -> SharedState:
    state = creer_state(
        event_id=request.event_id,
        etudiant_id=request.etudiant_id,
        objectif_id=request.objectif_id,
        type_workflow=TypeWorkflow.QUESTION_COURS,
    )
    logger.info(f"[SUPERVISEUR] Question de cours (LangGraph) — workflow_id={state.workflow_id}")

    cle = (id(tuteur),)
    if cle not in _GRAPH_CACHE:
        _GRAPH_CACHE[cle] = _build_graph(tuteur)
    graph = _GRAPH_CACHE[cle]

    resultat = await graph.ainvoke(state, config={"configurable": {"request": request}})
    state_final = SharedState(**resultat)

    sauvegarder_state(state_final)
    return state_final
