"""
Fixtures partagées pour tester le Superviseur end-to-end :
HTTP -> endpoint -> workflow -> agents mockés -> SharedState.

Contrairement à une approche unittest.mock.patch, ici les "mocks" sont déjà
les vraies instances MockAgentBase utilisées par l'API (app/api/routes.py,
instanciées une seule fois au chargement du module). On les pilote
DIRECTEMENT via leurs méthodes de contrôle :
  - evaluateur.definir_resultat_suivant(score=...)
  - tuteur.forcer_prochaine_reponse(contexte_suffisant=...)
  - <agent>.configurer_panne(ModePanne.TIMEOUT / ERREUR / REPONSE_VIDE)

Avantage par rapport à patch() : pas de souci d'emplacement d'import, on
teste exactement les instances réellement utilisées par l'API.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api import routes as routes_module
from app.state import store
from app.agents.base import ModePanne


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_environnement():
    """
    Réinitialise le SharedState store ET tous les agents avant CHAQUE test,
    pour qu'aucun test ne dépende de l'ordre d'exécution des autres (exigence
    explicite : tests déterministes et reproductibles).
    """
    store.reset_all()
    for agent in (
        routes_module.evaluateur,
        routes_module.analyste,
        routes_module.conseiller,
        routes_module.cartographe,
        routes_module.tuteur,
        routes_module.extracteur,
    ):
        agent.reinitialiser()
    yield
    store.reset_all()


@pytest.fixture
def evaluateur():
    return routes_module.evaluateur


@pytest.fixture
def analyste():
    return routes_module.analyste


@pytest.fixture
def conseiller():
    return routes_module.conseiller


@pytest.fixture
def cartographe():
    return routes_module.cartographe


@pytest.fixture
def tuteur():
    return routes_module.tuteur


@pytest.fixture
def extracteur():
    return routes_module.extracteur


@pytest.fixture
def mode_panne():
    """Raccourci pour éviter d'importer ModePanne dans chaque fichier de test."""
    return ModePanne
