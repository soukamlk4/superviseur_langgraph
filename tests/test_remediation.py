"""
Tests de la REMÉDIATION multi-cycles (intégrée à /evaluation/start via
workflow_id, voir app/api/routes.py et app/workflows/evaluation.py).

Chaque cycle est un nouvel appel HTTP à /evaluation/start, en passant le
workflow_id reçu du cycle précédent pour que le Superviseur conserve le
contexte (cycle_count, cycle_sans_progres, dernier score).

LIMITATION CONNUE : RM-05 ("après 2 échecs consécutifs, réduire la difficulté
et revenir aux prérequis") est modélisée ici uniquement par le compteur
cycle_sans_progres — la réduction de difficulté elle-même est un comportement
interne à l'Évaluateur, pas du routage du Superviseur, donc pas testable au
niveau orchestration avec un mock aussi simple. Seul le SUIVI du nombre
d'échecs est vérifié ici.
"""


def _payload(workflow_id=None, **overrides):
    payload = {"event_id": "evt-rem", "etudiant_id": "STU_0001", "objectif_id": "obj-1"}
    if workflow_id:
        payload["workflow_id"] = workflow_id
    payload.update(overrides)
    return payload


def test_premier_echec_declenche_remediation(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=45.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "remediation"
    assert body["cycle_count"] == 1
    assert body["cycle_sans_progres"] == 0


def test_deuxieme_echec_sans_progres_incremente_le_compteur(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=45.0)
    r1 = client.post("/evaluation/start", json=_payload())
    workflow_id = r1.json()["workflow_id"]

    # Deuxième tentative, même score (pas de progrès)
    evaluateur.definir_resultat_suivant(score=45.0)
    r2 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    body2 = r2.json()

    assert body2["cycle_count"] == 2
    assert body2["cycle_sans_progres"] == 1
    assert body2["action_suivante"] == "remediation"


def test_re_test_utilise_des_items_differents_du_precedent(client, evaluateur):
    """RM-04 : le re-test doit être différent du test précédent."""
    evaluateur.definir_resultat_suivant(score=45.0)
    r1 = client.post("/evaluation/start", json=_payload())
    body1 = r1.json()
    workflow_id = body1["workflow_id"]
    items_cycle1 = body1["evaluation_session"]["items_utilises"]

    evaluateur.definir_resultat_suivant(score=50.0)
    r2 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    items_cycle2 = r2.json()["evaluation_session"]["items_utilises"]

    assert items_cycle1 != items_cycle2


def test_plusieurs_cycles_sans_progres_declenche_escalade_humaine(client, evaluateur):
    """MAX_CYCLES_SANS_PROGRES = 3 (app/core/config.py) : après 3 cycles de
    suite sans amélioration, le 4e appel doit escalader plutôt que reboucler
    indéfiniment (RM-06)."""
    workflow_id = None

    # Cycle 1 : premier essai, pas de progrès à comparer
    evaluateur.definir_resultat_suivant(score=45.0)
    r = client.post("/evaluation/start", json=_payload(workflow_id))
    body = r.json()
    workflow_id = body["workflow_id"]
    assert body["action_suivante"] == "remediation"

    # Cycles 2 à 4 : même score à chaque fois -> pas de progrès
    for _ in range(3):
        evaluateur.definir_resultat_suivant(score=45.0)
        r = client.post("/evaluation/start", json=_payload(workflow_id))
        body = r.json()

    assert body["etat"] == "escalade_humaine"
    assert body["action_suivante"] == "escalade_humaine"
    assert body["cycle_sans_progres"] >= 3


def test_progres_entre_cycles_remet_le_compteur_a_zero(client, evaluateur):
    """Si le score s'améliore, cycle_sans_progres doit retomber à 0, pas
    continuer à s'accumuler."""
    evaluateur.definir_resultat_suivant(score=45.0)
    r1 = client.post("/evaluation/start", json=_payload())
    workflow_id = r1.json()["workflow_id"]
    assert r1.json()["cycle_sans_progres"] == 0

    evaluateur.definir_resultat_suivant(score=45.0)  # pas de progrès
    r2 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    assert r2.json()["cycle_sans_progres"] == 1

    evaluateur.definir_resultat_suivant(score=72.0)  # progrès net
    r3 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    assert r3.json()["cycle_sans_progres"] == 0
    assert r3.json()["action_suivante"] == "renforcement_cible"


def test_scenario_complet_trois_cycles_jusqua_maitrise(client, evaluateur):
    """Reproduit exactement le scénario de la spec :
    test 1 -> 45% (remédiation) -> test 2 -> 72% (renforcement) -> test 3 -> 85% (maîtrisé)."""
    evaluateur.definir_resultat_suivant(score=45.0)
    r1 = client.post("/evaluation/start", json=_payload())
    body1 = r1.json()
    workflow_id = body1["workflow_id"]
    assert body1["action_suivante"] == "remediation"
    assert body1["cycle_count"] == 1

    evaluateur.definir_resultat_suivant(score=72.0)
    r2 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    body2 = r2.json()
    assert body2["action_suivante"] == "renforcement_cible"
    assert body2["cycle_count"] == 2

    evaluateur.definir_resultat_suivant(score=85.0)
    r3 = client.post("/evaluation/start", json=_payload(workflow_id=workflow_id))
    body3 = r3.json()
    assert body3["action_suivante"] == "objectif_maitrise"
    assert body3["etat"] == "termine"
    assert body3["cycle_count"] == 3
