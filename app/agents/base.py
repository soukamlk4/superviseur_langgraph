"""
Interface commune à tous les agents mockés + mécanisme de panne simulée.

Chaque Mock* :
- expose une (ou deux) méthode(s) métier, reçoit un schema Pydantic de
  schemas/agents.py et en renvoie un.
- peut simuler un succès, une erreur, un timeout, une réponse invalide ou une
  réponse vide, via son mode de panne — configurable à la volée pour les
  tests de résilience (WF8).
- ne contient AUCUNE vraie logique métier (IRT/BKT/RAG/LLM) : uniquement de
  quoi produire des sorties déterministes et cohérentes avec les contrats,
  conformément à la contrainte "pas de vraie IRT/BKT/CAT pour le moment".
"""
from __future__ import annotations

import asyncio
from enum import Enum


class ModePanne(str, Enum):
    """Mode de panne simulé pour un agent mocké."""
    AUCUNE = "aucune"
    ERREUR = "erreur"
    TIMEOUT = "timeout"
    REPONSE_INVALIDE = "reponse_invalide"
    REPONSE_VIDE = "reponse_vide"


class AgentError(Exception):
    """Erreur métier simulée par un agent mocké (équivalent d'un 500 côté vrai service)."""

    def __init__(self, agent: str, message: str = "Erreur simulée de l'agent"):
        self.agent = agent
        super().__init__(f"[{agent}] {message}")


class AgentTimeoutError(Exception):
    """Timeout simulé — distingué de AgentError pour permettre une politique
    de retry différente si besoin (cf. clients/resilience.py, prochain lot)."""

    def __init__(self, agent: str, message: str = "Timeout simulé de l'agent"):
        self.agent = agent
        super().__init__(f"[{agent}] {message}")


class AgentReponseInvalideError(Exception):
    """Simule un agent qui renvoie une réponse ne respectant pas son propre
    schéma de sortie (champ manquant, valeur hors limites...). Un vrai agent
    ferait échouer la validation Pydantic à la construction de sa réponse ;
    ici on lève directement l'erreur pour simuler ce cas sans avoir à
    fabriquer un objet invalide exprès."""

    def __init__(self, agent: str):
        self.agent = agent
        super().__init__(f"[{agent}] réponse invalide simulée (échec de validation du schéma)")


class MockAgentBase:
    """
    Base commune : gère le mode de panne configurable et un délai simulé
    optionnel. Chaque mock concret hérite de cette classe et appelle
    `await self._verifier_panne()` en tout début de sa méthode métier, avant
    de construire sa réponse normale.

    REPONSE_INVALIDE et REPONSE_VIDE ne sont PAS gérés ici : "invalide" ou
    "vide" dépend du schéma de sortie propre à chaque agent, donc chaque mock
    concret gère ces deux cas lui-même après l'appel à `_verifier_panne()`.
    """

    nom_agent: str = "agent"

    def __init__(self, mode_panne: ModePanne = ModePanne.AUCUNE, delai_simule: float = 0.0):
        self.mode_panne = mode_panne
        self.delai_simule = delai_simule

    def configurer_panne(self, mode: ModePanne) -> None:
        """Utilisé par les tests pour basculer un mock en mode panne à la volée."""
        self.mode_panne = mode

    def reinitialiser(self) -> None:
        self.mode_panne = ModePanne.AUCUNE

    async def _verifier_panne(self) -> None:
        """À appeler en premier dans chaque méthode métier des mocks concrets.
        Gère ERREUR et TIMEOUT (qui interrompent l'appel) ; ne fait rien pour
        REPONSE_INVALIDE/REPONSE_VIDE/AUCUNE (gérés ensuite par le mock concret)."""
        if self.delai_simule:
            await asyncio.sleep(self.delai_simule)

        if self.mode_panne == ModePanne.TIMEOUT:
            raise AgentTimeoutError(self.nom_agent)
        if self.mode_panne == ModePanne.ERREUR:
            raise AgentError(self.nom_agent)

    def _lever_si_reponse_invalide(self) -> None:
        """À appeler juste après `_verifier_panne()` dans chaque mock concret,
        avant de construire la réponse normale. Ne réinitialise PAS le mode de
        panne (comme ERREUR/TIMEOUT) : sinon un seul retry suffirait à
        "réussir" et le test de résilience ne testerait plus rien."""
        if self.mode_panne == ModePanne.REPONSE_INVALIDE:
            raise AgentReponseInvalideError(self.nom_agent)
