"""
Workflow NOUVEAU CONTENU — StateGraph LangGraph à un seul node.

nouveau_contenu -> Extracteur -> statut TOUJOURS forcé à 'en_validation'
(RM-09/RM-10 : aucune publication automatique).

Les champs propres à la requête (document_id, fichier_url...) ne sont pas
stockés dans SharedState (volontairement minimal) : ils transitent via
config["configurable"], pas via l'état persisté.
"""
from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from langchain_core.runnables import RunnableConfig

from app.core.logging import get_logger
from app.clients.resilience import appeler_avec_resilience
from app.state.store import creer_state, sauvegarder_state
from app.schemas.events import ContentRequest
from app.schemas.shared_state import SharedState, TypeWorkflow, EtatWorkflow, ActionSuivante
from app.schemas.agents import ContentExtractionRequest, ContentExtractionResult
from app.workflows._graph_utils import update_echec

logger = get_logger("SUPERVISEUR")

_GRAPH_CACHE: dict[tuple, object] = {}


def _build_graph(extracteur):

    async def node_extracteur(state: SharedState, config: RunnableConfig) -> dict:
        request: ContentRequest = config["configurable"]["request"]
        extraction_request = ContentExtractionRequest(
            document_id=request.document_id,
            fichier_url=request.fichier_url,
            matiere=request.matiere,
            niveau=request.niveau,
        )
        try:
            resultat: ContentExtractionResult = await appeler_avec_resilience(
                "extracteur", lambda: extracteur.extraire(extraction_request), state
            )
        except Exception:
            return update_echec(state)

        # Statut toujours forcé, indépendamment de ce que renvoie l'Extracteur.
        resultat.statut = "en_validation"
        erreurs = list(state.erreurs)
        if resultat.erreurs_extraction:
            erreurs.extend(resultat.erreurs_extraction)

        logger.info(
            f"[EXTRACTEUR] confiance={resultat.score_confiance} "
            f"erreurs={len(resultat.erreurs_extraction)} statut=en_validation"
        )
        return {
            "extracted_course": resultat.model_dump(),
            "etat": EtatWorkflow.TERMINE,
            "action_suivante": ActionSuivante.EN_VALIDATION,
            "erreurs": erreurs,
            "retry_count": state.retry_count,
        }

    graph = StateGraph(SharedState)
    graph.add_node("extracteur", node_extracteur)
    graph.add_edge(START, "extracteur")
    graph.add_edge("extracteur", END)

    return graph.compile()


async def executer_nouveau_contenu(request: ContentRequest, extracteur) -> SharedState:
    state = creer_state(event_id=request.event_id, type_workflow=TypeWorkflow.NOUVEAU_CONTENU)
    logger.info(f"[SUPERVISEUR] Extraction démarrée (LangGraph) — workflow_id={state.workflow_id}")

    cle = (id(extracteur),)
    if cle not in _GRAPH_CACHE:
        _GRAPH_CACHE[cle] = _build_graph(extracteur)
    graph = _GRAPH_CACHE[cle]

    resultat = await graph.ainvoke(state, config={"configurable": {"request": request}})
    state_final = SharedState(**resultat)

    sauvegarder_state(state_final)
    return state_final
