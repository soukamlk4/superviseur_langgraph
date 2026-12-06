"""
Stockage in-memory du SharedState — remplaçable plus tard par Redis/Postgres
sans que les workflows n'aient à changer, tant que l'interface
(creer_state / sauvegarder_state / recuperer_state) reste la même.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from app.schemas.shared_state import SharedState, TypeWorkflow

_STORE: dict[str, SharedState] = {}


def creer_state(
    event_id: str,
    type_workflow: TypeWorkflow,
    etudiant_id: Optional[str] = None,
    objectif_id: Optional[str] = None,
    filiere: Optional[str] = None,
    niveau: Optional[str] = None,
) -> SharedState:
    workflow_id = f"wf-{uuid.uuid4().hex[:12]}"
    state = SharedState(
        workflow_id=workflow_id,
        event_id=event_id,
        etudiant_id=etudiant_id,
        objectif_id=objectif_id,
        filiere=filiere,
        niveau=niveau,
        type_workflow=type_workflow,
    )
    _STORE[workflow_id] = state
    return state


def sauvegarder_state(state: SharedState) -> None:
    state.derniere_maj = datetime.utcnow()
    _STORE[state.workflow_id] = state


def recuperer_state(workflow_id: str) -> Optional[SharedState]:
    return _STORE.get(workflow_id)


def recuperer_states_par_etudiant(etudiant_id: str) -> list[SharedState]:
    """Utile pour les tests / debug : tous les workflows d'un élève donné."""
    return [s for s in _STORE.values() if s.etudiant_id == etudiant_id]


def reset_all() -> None:
    """Vide tout le store. Réservé aux tests (voir tests/conftest.py)."""
    _STORE.clear()
