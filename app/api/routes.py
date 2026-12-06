"""
Endpoints HTTP du Superviseur.

Chaque endpoint : valide l'entrée (Pydantic, géré automatiquement par FastAPI),
lance le workflow correspondant avec les agents injectés, et renvoie le
SharedState résultant.

Les agents utilisés par défaut ici sont les Mock* (app/agents/mock_*.py,
prochain lot). Remplacer une instance mock par le vrai agent plus tard ne
demande AUCUNE modification des workflows ni de ce fichier au-delà de ces
quelques lignes d'instanciation en haut du fichier.

DÉPENDANCES NON ENCORE GÉNÉRÉES (prochain lot) :
  app.agents.mock_evaluateur, app.agents.mock_analyste, app.agents.mock_conseiller,
  app.agents.mock_cartographe, app.agents.mock_tuteur, app.agents.mock_extracteur
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.events import (
    EventRequest,
    DiagnosticRequest,
    EvaluationRequest,
    ContentRequest,
    MindMapRequest,
    PlanRequest,
    TutorQuestionRequest,
)
from app.schemas.shared_state import SharedState
from app.schemas.errors import ErrorResponse
from app.state import store

from app.workflows.diagnostic import executer_diagnostic
from app.workflows.evaluation import executer_evaluation
from app.workflows.contenu import executer_nouveau_contenu
from app.workflows.carte import executer_demande_carte
from app.workflows.plan import executer_demande_plan
from app.workflows.tuteur import executer_question_cours

# Instances par défaut — à remplacer par les vrais agents une fois disponibles.
from app.agents.mock_evaluateur import MockEvaluateur
from app.agents.mock_analyste import MockAnalyste
from app.agents.mock_conseiller import MockConseiller
from app.agents.mock_cartographe import MockCartographe
from app.agents.mock_tuteur import MockTuteur
from app.agents.mock_extracteur import MockExtracteur

router = APIRouter()

evaluateur = MockEvaluateur()
analyste = MockAnalyste()
conseiller = MockConseiller()
cartographe = MockCartographe()
tuteur = MockTuteur()
extracteur = MockExtracteur()


@router.get("/health")
async def health():
    return {"status": "ok", "service": "superviseur"}


@router.post("/diagnostic/start", response_model=SharedState)
async def diagnostic_start(request: DiagnosticRequest):
    return await executer_diagnostic(request, evaluateur, analyste, conseiller, cartographe)


@router.post("/evaluation/start", response_model=SharedState)
async def evaluation_start(request: EvaluationRequest):
    # Si workflow_id est fourni, on continue un cycle existant (re-test après
    # remédiation) plutôt que d'en démarrer un nouveau — cf. schemas/events.py.
    state_precedent = store.recuperer_state(request.workflow_id) if request.workflow_id else None
    return await executer_evaluation(
        request, evaluateur, analyste, conseiller, cartographe, state_precedent=state_precedent
    )


@router.post("/content/new", response_model=SharedState)
async def content_new(request: ContentRequest):
    return await executer_nouveau_contenu(request, extracteur)


@router.post("/mindmap/request", response_model=SharedState)
async def mindmap_request(request: MindMapRequest):
    return await executer_demande_carte(request, cartographe)


@router.post("/plan/request", response_model=SharedState)
async def plan_request(request: PlanRequest):
    return await executer_demande_plan(request, cartographe)


@router.post("/tutor/question", response_model=SharedState)
async def tutor_question(request: TutorQuestionRequest):
    return await executer_question_cours(request, tuteur)


@router.post("/events", response_model=SharedState)
async def events_dispatcher(request: EventRequest):
    """
    Dispatcher générique — utile pour un Gateway qui préfère un point d'entrée
    unique. Route vers exactement le même workflow que les routes dédiées
    ci-dessus ; ce n'est qu'une façade différente sur la même logique.
    """
    # Cas particulier : demande_evaluation peut continuer un workflow existant
    # (re-test après remédiation) via un workflow_id dans le payload.
    if request.type_evenement == "demande_evaluation":
        specific_request = EvaluationRequest(
            event_id=request.event_id, etudiant_id=request.etudiant_id, **request.payload
        )
        state_precedent = (
            store.recuperer_state(specific_request.workflow_id) if specific_request.workflow_id else None
        )
        return await executer_evaluation(
            specific_request, evaluateur, analyste, conseiller, cartographe,
            state_precedent=state_precedent,
        )

    handlers = {
        "demande_diagnostic": (
            executer_diagnostic, DiagnosticRequest,
            (evaluateur, analyste, conseiller, cartographe),
        ),
        "nouveau_contenu": (executer_nouveau_contenu, ContentRequest, (extracteur,)),
        "demande_carte": (executer_demande_carte, MindMapRequest, (cartographe,)),
        "demande_plan": (executer_demande_plan, PlanRequest, (cartographe,)),
        "question_cours": (executer_question_cours, TutorQuestionRequest, (tuteur,)),
    }

    if request.type_evenement not in handlers:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                code="TYPE_EVENEMENT_INCONNU",
                message=f"'{request.type_evenement}' n'est pas un type d'événement reconnu.",
            ).model_dump(),
        )

    workflow_fn, request_schema, agents = handlers[request.type_evenement]
    specific_request = request_schema(
        event_id=request.event_id, etudiant_id=request.etudiant_id, **request.payload
    )
    return await workflow_fn(specific_request, *agents)
