"""
MockAnalyste — dérive forces/lacunes/cause probable directement du résultat
de l'Évaluateur, de façon déterministe (seuil 60 = ligne de partage), sans
aucune vraie analyse statistique.
"""
from __future__ import annotations

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import AnalystReport, CauseProbable, EvaluationResult


class MockAnalyste(MockAgentBase):
    nom_agent = "analyste"

    async def analyser(self, resultat: EvaluationResult) -> AnalystReport:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return AnalystReport(etudiant_id=resultat.etudiant_id, objectif_id=resultat.objectif_id)

        if resultat.score_par_objectif:
            lacunes = [obj for obj, score in resultat.score_par_objectif.items() if score < 60]
            forces = [obj for obj, score in resultat.score_par_objectif.items() if score >= 80]
        else:
            lacunes = [resultat.objectif_id] if resultat.objectif_id and resultat.score_global < 60 else []
            forces = [resultat.objectif_id] if resultat.objectif_id and resultat.score_global >= 80 else []

        cause = CauseProbable.NOTION_NON_COMPRISE if lacunes else None

        return AnalystReport(
            etudiant_id=resultat.etudiant_id,
            objectif_id=resultat.objectif_id,
            forces=forces,
            lacunes=lacunes,
            tendances="stable",
            rapport=f"Score global {resultat.score_global} sur {resultat.nb_items} items.",
            cause_probable=cause,
        )
