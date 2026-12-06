"""
Workflow DIAGNOSTIC — implémenté comme un StateGraph LangGraph.

demande_diagnostic -> Évaluateur (boucle adaptative interne) -> Analyste ->
Conseiller -> Cartographe -> résultat final, systématiquement, quel que soit
le score obtenu.

Le graphe est construit une seule fois par jeu d'agents (mis en cache par
identité d'objet des agents) puis réutilisé à chaque appel : construire un
StateGraph a un coût, l'invoquer n'en a quasiment pas.

IMPORTANT : `executer_diagnostic` garde EXACTEMENT la même signature qu'avant
LangGraph. Aucune modification requise dans app/api/routes.py ni dans les
tests existants — seule l'implémentation interne change.
"""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END

from app.core.logging import get_logger
from app.clients.resilience import appeler_avec_resilience
from app.state.store import creer_state, sauvegarder_state
from app.schemas.events import DiagnosticRequest
from app.schemas.shared_state import SharedState, TypeWorkflow, EtatWorkflow, ActionSuivante
from app.schemas.agents import EvaluationResult, AnalystReport, Recommendation, MindMap
from app.workflows._graph_utils import update_echec, route_apres_echec

logger = get_logger("SUPERVISEUR")

_GRAPH_CACHE: dict[tuple, object] = {}


def _build_graph(evaluateur, analyste, conseiller, cartographe):

    async def node_evaluateur(state: SharedState) -> dict:
        try:
            resultat: EvaluationResult = await appeler_avec_resilience(
                "evaluateur", lambda: evaluateur.lancer_diagnostic(state), state
            )
        except Exception:
            return update_echec(state)

        logger.info(
            f"[EVALUATEUR] score_global={resultat.score_global} "
            f"confiance={resultat.confiance} nb_items={resultat.nb_items}"
        )
        return {
            "diagnostic_session": resultat.model_dump(),
            "score": resultat.score_global,
            "confidence": resultat.confiance,
            "mastery_state": resultat.score_par_objectif,
            "retry_count": state.retry_count,
        }

    async def node_analyste(state: SharedState) -> dict:
        resultat_eval = EvaluationResult(**state.diagnostic_session)
        try:
            rapport: AnalystReport = await appeler_avec_resilience(
                "analyste", lambda: analyste.analyser(resultat_eval), state
            )
        except Exception:
            return update_echec(state)
        logger.info("[ANALYSTE] rapport généré")
        return {"rapport_analyste": rapport.model_dump(), "retry_count": state.retry_count}

    async def node_conseiller(state: SharedState) -> dict:
        rapport = AnalystReport(**state.rapport_analyste)
        try:
            reco: Recommendation = await appeler_avec_resilience(
                "conseiller", lambda: conseiller.conseiller(rapport), state
            )
        except Exception:
            return update_echec(state)
        logger.info("[CONSEILLER] recommandation générée")
        return {"recommandation": reco.model_dump(), "retry_count": state.retry_count}

    async def node_cartographe(state: SharedState) -> dict:
        try:
            carte: MindMap = await appeler_avec_resilience(
                "cartographe",
                lambda: cartographe.generer_carte(state.etudiant_id, objectif_id=None),
                state,
            )
        except Exception:
            return update_echec(state)
        logger.info("[CARTOGRAPHE] carte générée")
        return {
            "mind_map": carte.model_dump(),
            "etat": EtatWorkflow.TERMINE,
            "action_suivante": ActionSuivante.PLAN_GENERE,
            "retry_count": state.retry_count,
        }

    graph = StateGraph(SharedState)
    graph.add_node("evaluateur", node_evaluateur)
    graph.add_node("analyste", node_analyste)
    graph.add_node("conseiller", node_conseiller)
    graph.add_node("cartographe", node_cartographe)

    graph.add_edge(START, "evaluateur")
    graph.add_conditional_edges("evaluateur", route_apres_echec, {"continuer": "analyste", "fin": END})
    graph.add_conditional_edges("analyste", route_apres_echec, {"continuer": "conseiller", "fin": END})
    graph.add_conditional_edges("conseiller", route_apres_echec, {"continuer": "cartographe", "fin": END})
    graph.add_edge("cartographe", END)

    return graph.compile()


def _cle_agents(*agents) -> tuple:
    return tuple(id(a) for a in agents)


async def executer_diagnostic(
    request: DiagnosticRequest,
    evaluateur,
    analyste,
    conseiller,
    cartographe,
) -> SharedState:
    state = creer_state(
        event_id=request.event_id,
        etudiant_id=request.etudiant_id,
        filiere=request.filiere,
        niveau=request.niveau,
        type_workflow=TypeWorkflow.DIAGNOSTIC,
    )
    logger.info(f"[SUPERVISEUR] Diagnostic démarré (LangGraph) — workflow_id={state.workflow_id}")

    cle = _cle_agents(evaluateur, analyste, conseiller, cartographe)
    if cle not in _GRAPH_CACHE:
        _GRAPH_CACHE[cle] = _build_graph(evaluateur, analyste, conseiller, cartographe)
    graph = _GRAPH_CACHE[cle]

    resultat = await graph.ainvoke(state)
    state_final = SharedState(**resultat)

    sauvegarder_state(state_final)
    logger.info(f"[SUPERVISEUR] Diagnostic terminé — workflow_id={state_final.workflow_id}")
    return state_final
