"""
MockTuteur — deux façons de tester le cas "contexte insuffisant" :

1. Forcer explicitement via `forcer_prochaine_reponse(contexte_suffisant=False)`
   avant l'appel — recommandé pour des tests clairs et déterministes.
2. Poser une question contenant un mot-clé hors périmètre (heuristique simple,
   pratique pour un test rapide sans configuration préalable).

Respecte RM-07 : ne renvoie jamais une réponse "confiante" sans source quand
le contexte est jugé insuffisant.
"""
from __future__ import annotations

from typing import Optional

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import TutorRequest, TutorResponse

MOTS_CLES_HORS_PERIMETRE = {"météo", "recette", "football", "actualité"}


class MockTuteur(MockAgentBase):
    nom_agent = "tuteur"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._forcer_contexte_suffisant: Optional[bool] = None
        self._forcer_confiance: Optional[float] = None

    def forcer_prochaine_reponse(self, contexte_suffisant: bool, confiance: float = 0.85) -> None:
        """Contrôle explicite du PROCHAIN appel uniquement."""
        self._forcer_contexte_suffisant = contexte_suffisant
        self._forcer_confiance = confiance

    def reinitialiser(self) -> None:
        super().reinitialiser()
        self._forcer_contexte_suffisant = None
        self._forcer_confiance = None

    async def repondre(self, request: TutorRequest) -> TutorResponse:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return TutorResponse(reponse=None, sources=[], confiance=0.0, contexte_suffisant=False)

        if self._forcer_contexte_suffisant is not None:
            contexte_suffisant = self._forcer_contexte_suffisant
            confiance = self._forcer_confiance if self._forcer_confiance is not None else 0.85
        else:
            question_basse = request.question.lower()
            contexte_suffisant = not any(mot in question_basse for mot in MOTS_CLES_HORS_PERIMETRE)
            confiance = 0.85 if contexte_suffisant else 0.1

        self._forcer_contexte_suffisant = None
        self._forcer_confiance = None

        if not contexte_suffisant:
            return TutorResponse(
                reponse=None,
                sources=[],
                confiance=confiance,
                suggestion=None,
                contexte_suffisant=False,
            )

        return TutorResponse(
            reponse=f"Voici une explication sur : {request.question}",
            sources=[f"cours-{request.objectif_id or 'general'}#section-1"],
            confiance=confiance,
            suggestion="Veux-tu un exemple supplémentaire ?",
            contexte_suffisant=True,
        )
