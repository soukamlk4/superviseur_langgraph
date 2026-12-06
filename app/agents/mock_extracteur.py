"""
MockExtracteur — le contrat impose `statut="en_validation"` par défaut, mais
c'est en réalité workflows/contenu.py qui FORCE ce statut quoi qu'il arrive
(RM-09/RM-10). Ici on se contente de simuler différents niveaux de qualité
d'extraction, sélectionnés via une convention de nommage déterministe dans
`fichier_url` — pratique pour écrire des tests explicites sans configuration
supplémentaire :
  - "...invalide..." dans l'URL -> extraction ratée (score 0, erreurs)
  - "...partiel..." dans l'URL  -> extraction partielle (score faible)
  - sinon                        -> extraction réussie (score élevé)
"""
from __future__ import annotations

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import ContentExtractionRequest, ContentExtractionResult


class MockExtracteur(MockAgentBase):
    nom_agent = "extracteur"

    async def extraire(self, request: ContentExtractionRequest) -> ContentExtractionResult:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return ContentExtractionResult(
                document_id=request.document_id,
                course_json_version="v0",
                score_confiance=0.0,
                statut="en_validation",
            )

        url = request.fichier_url.lower()

        if "invalide" in url:
            return ContentExtractionResult(
                document_id=request.document_id,
                course_json_version="v0",
                chapitres=[], seances=[], objectifs=[],
                score_confiance=0.0,
                erreurs_extraction=["PDF illisible ou corrompu"],
                statut="en_validation",
            )

        if "partiel" in url:
            return ContentExtractionResult(
                document_id=request.document_id,
                course_json_version="v1",
                chapitres=["Chapitre 1"],
                seances=["Séance 1"],
                objectifs=["obj-1"],
                score_confiance=0.45,
                erreurs_extraction=["Certaines pages n'ont pas pu être extraites"],
                statut="en_validation",
            )

        return ContentExtractionResult(
            document_id=request.document_id,
            course_json_version="v1",
            chapitres=["Chapitre 1", "Chapitre 2"],
            seances=["Séance 1", "Séance 2", "Séance 3"],
            objectifs=["obj-1", "obj-2"],
            score_confiance=0.92,
            erreurs_extraction=[],
            statut="en_validation",
        )
