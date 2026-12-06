"""
MockConseiller — transforme le rapport de l'Analyste en une liste de
recommandations, une par lacune (ou par force, si aucune lacune), toujours
avec une justification non vide (contrat obligatoire, cf. RM-11 côté produit).
"""
from __future__ import annotations

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import AnalystReport, Recommendation, RecommendationItem


class MockConseiller(MockAgentBase):
    nom_agent = "conseiller"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._compteur_plan = 0

    async def conseiller(self, rapport: AnalystReport) -> Recommendation:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return Recommendation(etudiant_id=rapport.etudiant_id, plan_id="", items=[])

        self._compteur_plan += 1

        objectifs_a_traiter = rapport.lacunes or rapport.forces or ["general"]
        items = [
            RecommendationItem(
                objectif_id=obj,
                ressource_id=f"res-{obj}",
                priorite=i + 1,
                justification=(
                    f"Renforcer {obj} — identifié comme lacune par l'Analyste."
                    if obj in rapport.lacunes
                    else f"Consolider {obj} pour sécuriser l'acquis."
                ),
            )
            for i, obj in enumerate(objectifs_a_traiter)
        ]

        return Recommendation(
            etudiant_id=rapport.etudiant_id,
            plan_id=f"plan-{rapport.etudiant_id}-{self._compteur_plan}",
            items=items,
        )
