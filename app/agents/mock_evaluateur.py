"""
MockEvaluateur — simule l'INTÉGRALITÉ du test adaptatif en interne
(item -> réponse -> item suivant -> ... -> arrêt -> score final).

Le Superviseur n'appelle jamais "donne-moi l'item suivant" : il appelle
lancer_diagnostic() ou lancer_evaluation() UNE SEULE FOIS et reçoit un
EvaluationResult déjà complet.

Contrôle déterministe pour les tests : par défaut, un appel renvoie un score
fixe raisonnable. Pour tester une frontière précise (ex: exactement 60, ou 79
puis 85 sur deux cycles), appeler `definir_resultat_suivant(...)` juste avant
l'appel du workflow — le mock consomme cette valeur puis revient au
comportement par défaut pour l'appel suivant.
"""
from __future__ import annotations

from typing import Optional

from app.agents.base import MockAgentBase, ModePanne
from app.schemas.agents import EvaluationResult


class MockEvaluateur(MockAgentBase):
    nom_agent = "evaluateur"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._score_force: Optional[float] = None
        self._confiance_forcee: Optional[float] = None
        self._score_par_objectif_force: Optional[dict[str, float]] = None
        self._interrompre_prochain_test: bool = False
        self._compteur_session: int = 0

    # -- Pilotage par les tests ------------------------------------------------

    def definir_resultat_suivant(
        self,
        score: float,
        confiance: float = 0.9,
        score_par_objectif: Optional[dict[str, float]] = None,
    ) -> None:
        """Force le résultat du PROCHAIN appel uniquement (diagnostic ou évaluation)."""
        self._score_force = score
        self._confiance_forcee = confiance
        self._score_par_objectif_force = score_par_objectif

    def interrompre_prochain_test(self) -> None:
        """Simule un étudiant qui abandonne le test en cours de route."""
        self._interrompre_prochain_test = True

    # -- Boucle adaptative simulée ------------------------------------------------

    def _simuler_boucle_adaptative(self, objectif_id: Optional[str], session_no: int) -> list[str]:
        """
        Simule item -> réponse -> item suivant jusqu'à un critère d'arrêt.
        Déterministe (même nombre d'items pour les mêmes entrées) MAIS varie
        selon session_no : un re-test (RM-04) doit utiliser des items
        différents du test précédent, jamais la même liste rejouée.
        """
        nb_items = 8
        prefixe = objectif_id or "multi"
        return [f"item_{prefixe}_s{session_no}_{i + 1}" for i in range(nb_items)]

    def _reset_apres_appel(self) -> None:
        self._score_force = None
        self._confiance_forcee = None
        self._score_par_objectif_force = None
        self._interrompre_prochain_test = False

    def reinitialiser(self) -> None:
        """Réinitialise aussi les valeurs forcées, au-delà du mode_panne de
        la classe de base — indispensable pour l'isolation entre tests."""
        super().reinitialiser()
        self._reset_apres_appel()

    # -- Méthodes métier appelées par les workflows ------------------------------

    async def lancer_diagnostic(self, request) -> EvaluationResult:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return EvaluationResult(
                session_id="", etudiant_id=request.etudiant_id, score_global=0,
                confiance=0.0, nb_items=0, test_termine=False,
            )

        self._compteur_session += 1
        session_id = f"diag-{request.etudiant_id}-{self._compteur_session}"
        items = self._simuler_boucle_adaptative(objectif_id=None, session_no=self._compteur_session)

        score = self._score_force if self._score_force is not None else 75.0
        confiance = self._confiance_forcee if self._confiance_forcee is not None else 0.85
        score_par_objectif = self._score_par_objectif_force or {"obj-1": score, "obj-2": max(score - 10, 0)}
        interrompu = self._interrompre_prochain_test

        self._reset_apres_appel()

        return EvaluationResult(
            session_id=session_id,
            etudiant_id=request.etudiant_id,
            objectif_id=None,
            score_global=score,
            score_par_objectif=score_par_objectif,
            confiance=confiance,
            items_utilises=items,
            nb_items=len(items),
            test_termine=not interrompu,
            test_interrompu=interrompu,
        )

    async def lancer_evaluation(self, request) -> EvaluationResult:
        await self._verifier_panne()
        self._lever_si_reponse_invalide()

        if self.mode_panne == ModePanne.REPONSE_VIDE:
            self.mode_panne = ModePanne.AUCUNE
            return EvaluationResult(
                session_id="", etudiant_id=request.etudiant_id, objectif_id=request.objectif_id,
                score_global=0, confiance=0.0, nb_items=0, test_termine=False,
            )

        self._compteur_session += 1
        session_id = f"eval-{request.etudiant_id}-{request.objectif_id}-{self._compteur_session}"
        items = self._simuler_boucle_adaptative(
            objectif_id=request.objectif_id, session_no=self._compteur_session
        )

        score = self._score_force if self._score_force is not None else 65.0
        confiance = self._confiance_forcee if self._confiance_forcee is not None else 0.8
        score_par_objectif = self._score_par_objectif_force or {request.objectif_id: score}
        interrompu = self._interrompre_prochain_test

        self._reset_apres_appel()

        return EvaluationResult(
            session_id=session_id,
            etudiant_id=request.etudiant_id,
            objectif_id=request.objectif_id,
            score_global=score,
            score_par_objectif=score_par_objectif,
            confiance=confiance,
            items_utilises=items,
            nb_items=len(items),
            test_termine=not interrompu,
            test_interrompu=interrompu,
        )
