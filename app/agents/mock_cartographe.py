"""
MockCartographe — expose deux méthodes distinctes car deux workflows et deux
contrats de sortie différents l'utilisent :
- generer_carte()  -> MindMap   (workflows/carte.py ET la cascade de evaluation.py/diagnostic.py)
- generer_plan()   -> LearningPlan (workflows/plan.py uniquement)

Quand objectif_id est fourni, la carte renvoyée est marquée branche_ciblee=True
(cf. exigence "afficher uniquement la branche concernée" en remédiation).
"""
from __future__ import annotations

from typing import Optional

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import LearningPlan, MindMap, MindMapEdge, MindMapNode


class MockCartographe(MockAgentBase):
    nom_agent = "cartographe"

    async def generer_carte(self, etudiant_id: str, objectif_id: Optional[str] = None) -> MindMap:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return MindMap(etudiant_id=etudiant_id, objectif_id=objectif_id, noeuds=[], liens=[])

        if objectif_id is None:
            noeuds = [MindMapNode(node_id=f"n{i}", label=f"Concept {i}") for i in range(1, 4)]
            liens = [MindMapEdge(source="n1", target="n2"), MindMapEdge(source="n2", target="n3")]
            branche_ciblee = False
        else:
            noeuds = [
                MindMapNode(
                    node_id=f"{objectif_id}-n1",
                    label=f"Notion clé de {objectif_id}",
                    objectif_id=objectif_id,
                )
            ]
            liens = []
            branche_ciblee = True

        return MindMap(
            etudiant_id=etudiant_id,
            objectif_id=objectif_id,
            noeuds=noeuds,
            liens=liens,
            branche_ciblee=branche_ciblee,
        )

    async def generer_plan(self, etudiant_id: str, objectif_id: Optional[str] = None) -> LearningPlan:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return LearningPlan(etudiant_id=etudiant_id, objectif_id=objectif_id, etapes=[], ressources=[])

        etapes = [
            "Revoir le cours associé",
            "Faire les exercices ciblés",
            "Échanger avec le tuteur si besoin",
            "Repasser un mini-test",
        ]
        ressources = [f"res-{objectif_id or 'general'}-1", f"res-{objectif_id or 'general'}-2"]

        return LearningPlan(
            etudiant_id=etudiant_id,
            objectif_id=objectif_id,
            etapes=etapes,
            ressources=ressources,
        )
