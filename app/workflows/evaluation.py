"""
Workflow ÉVALUATION FORMATIVE (+ remédiation intégrée) — StateGraph LangGraph.

demande_evaluation -> Évaluateur -> routage à 3 branches selon le score :
  - >= 80             -> node "maitrise" -> END
  - cycle_sans_progres au max (RM-06) -> node "escalade" -> END
  - sinon (60-79 ou <60) -> cascade Analyste -> Conseiller -> Cartographe
                             -> node "finaliser" (renforcement_cible / remediation)

La remédiation n'est pas un graphe séparé : elle partage le même point
d'entrée et le même suivi de cycle (cycle_count, cycle_sans_progres), passés
via workflow_id d'un appel à l'autre (voir app/api/routes.py).

IMPORTANT : `executer_evaluation` garde EXACTEMENT la même signature qu'avant
LangGraph (y compris `state_precedent`), aucune modification requise ailleurs.
"""
from __future__ import annotations

from typing import Optional

from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig

from app.core.logging import get_logger
from app.core.config import settings
from app.clients.resilience import appeler_avec_resilience
from app.state.store import creer_state, sauvegarder_state
from app.schemas.events import EvaluationRequest
from app.schemas.shared_state import SharedState, TypeWorkflow, EtatWorkflow, ActionSuivante
from app.schemas.agents import EvaluationResult, AnalystReport, Recommendation, MindMap
from app.workflows._graph_utils import update_echec, route_apres_echec

logger = get_logger("SUPERVISEUR")

_GRAPH_CACHE: dict[tuple, object] = {}


def _build_graph(evaluateur, analyste, conseiller, cartographe):

    async def node_evaluateur(state: SharedState, config: RunnableConfig) -> dict:
        score_precedent = config["configurable"].get("score_precedent")
        try:
            resultat: EvaluationResult = await appeler_avec_resilience(
                "evaluateur", lambda: evaluateur.lancer_evaluation(state), state
            )
        except Exception:
            return update_echec(state)

        logger.info(f"[EVALUATEUR] score={resultat.score_global} (cycle {state.cycle_count})")

        if score_precedent is not None and resultat.score_global <= score_precedent:
            cycle_sans_progres = state.cycle_sans_progres + 1
        else:
            cycle_sans_progres = 0

        return {
            "evaluation_session": resultat.model_dump(),
            "score": resultat.score_global,
            "confidence": resultat.confiance,
            "cycle_sans_progres": cycle_sans_progres,
            "retry_count": state.retry_count,
        }

    def route_apres_evaluateur(state: SharedState) -> str:
        if state.etat == EtatWorkflow.AGENT_EN_PANNE:
            return "echec"
        if state.score is not None and state.score >= settings.SEUIL_MAITRISE:
            return "maitrise"
        if state.cycle_sans_progres >= settings.MAX_CYCLES_SANS_PROGRES:
            return "escalade"
        return "cascade"

    async def node_maitrise(state: SharedState) -> dict:
        logger.info(f"[SUPERVISEUR] Objectif maîtrisé — workflow_id={state.workflow_id}")
        return {
            "etat": EtatWorkflow.TERMINE,
            "action_suivante": ActionSuivante.OBJECTIF_MAITRISE,
            "cycle_sans_progres": 0,
        }

    async def node_escalade(state: SharedState) -> dict:
        logger.info(
            f"[SUPERVISEUR] Escalade humaine (RM-06) — workflow_id={state.workflow_id} "
            f"cycle_sans_progres={state.cycle_sans_progres}"
        )
        return {"etat": EtatWorkflow.ESCALADE_HUMAINE, "action_suivante": ActionSuivante.ESCALADE_HUMAINE}

    async def node_analyste(state: SharedState) -> dict:
        resultat_eval = EvaluationResult(**state.evaluation_session)
        try:
            rapport: AnalystReport = await appeler_avec_resilience(
                "analyste", lambda: analyste.analyser(resultat_eval), state
            )
        except Exception:
            return update_echec(state)
        return {"rapport_analyste": rapport.model_dump(), "retry_count": state.retry_count}

    async def node_conseiller(state: SharedState) -> dict:
        rapport = AnalystReport(**state.rapport_analyste)
        try:
            reco: Recommendation = await appeler_avec_resilience(
                "conseiller", lambda: conseiller.conseiller(rapport), state
            )
        except Exception:
            return update_echec(state)
        return {"recommandation": reco.model_dump(), "retry_count": state.retry_count}

    async def node_cartographe(state: SharedState) -> dict:
        try:
            carte: MindMap = await appeler_avec_resilience(
                "cartographe",
                lambda: cartographe.generer_carte(state.etudiant_id, objectif_id=state.objectif_id),
                state,
            )
        except Exception:
            return update_echec(state)
        return {"mind_map": carte.model_dump(), "retry_count": state.retry_count}

    async def node_finaliser_cascade(state: SharedState) -> dict:
        action = (
            ActionSuivante.RENFORCEMENT_CIBLE
            if state.score >= settings.SEUIL_PARTIEL
            else ActionSuivante.REMEDIATION
        )
        logger.info(
            f"[SUPERVISEUR] {action} — workflow_id={state.workflow_id} "
            f"cycle_sans_progres={state.cycle_sans_progres}"
        )
        return {"etat": EtatWorkflow.EN_COURS, "action_suivante": action}

    graph = StateGraph(SharedState)
    graph.add_node("evaluateur", node_evaluateur)
    graph.add_node("maitrise", node_maitrise)
    graph.add_node("escalade", node_escalade)
    graph.add_node("analyste", node_analyste)
    graph.add_node("conseiller", node_conseiller)
    graph.add_node("cartographe", node_cartographe)
    graph.add_node("finaliser", node_finaliser_cascade)

    graph.add_edge(START, "evaluateur")
    graph.add_conditional_edges(
        "evaluateur",
        route_apres_evaluateur,
        {"echec": END, "maitrise": "maitrise", "escalade": "escalade", "cascade": "analyste"},
    )
    graph.add_edge("maitrise", END)
    graph.add_edge("escalade", END)
    graph.add_conditional_edges("analyste", route_apres_echec, {"continuer": "conseiller", "fin": END})
    graph.add_conditional_edges("conseiller", route_apres_echec, {"continuer": "cartographe", "fin": END})
    graph.add_conditional_edges("cartographe", route_apres_echec, {"continuer": "finaliser", "fin": END})
    graph.add_edge("finaliser", END)

    return graph.compile()


def _cle_agents(*agents) -> tuple:
    return tuple(id(a) for a in agents)


async def executer_evaluation(
    request: EvaluationRequest,
    evaluateur,
    analyste,
    conseiller,
    cartographe,
    state_precedent: Optional[SharedState] = None,
) -> SharedState:
    if state_precedent is not None:
        state = state_precedent
        state.cycle_count += 1
        score_precedent = state.score
    else:
        state = creer_state(
            event_id=request.event_id,
            etudiant_id=request.etudiant_id,
            objectif_id=request.objectif_id,
            type_workflow=TypeWorkflow.EVALUATION,
        )
        state.cycle_count = 1
        score_precedent = None

    logger.info(
        f"[SUPERVISEUR] Évaluation démarrée (LangGraph) — workflow_id={state.workflow_id} "
        f"cycle={state.cycle_count}"
    )

    cle = _cle_agents(evaluateur, analyste, conseiller, cartographe)
    if cle not in _GRAPH_CACHE:
        _GRAPH_CACHE[cle] = _build_graph(evaluateur, analyste, conseiller, cartographe)
    graph = _GRAPH_CACHE[cle]

    resultat = await graph.ainvoke(state, config={"configurable": {"score_precedent": score_precedent}})
    state_final = SharedState(**resultat)

    sauvegarder_state(state_final)
    return state_final
