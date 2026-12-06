"""
Tests du workflow DIAGNOSTIC (POST /diagnostic/start).

demande_diagnostic -> Évaluateur (boucle adaptative simulée en interne) ->
Analyste -> Conseiller -> Cartographe, systématiquement, quel que soit le score.
"""


def _payload(etudiant_id="STU_0001", filiere="sciences_maths", niveau="bac+1"):
    return {
        "event_id": "evt-diag-1",
        "etudiant_id": etudiant_id,
        "filiere": filiere,
        "niveau": niveau,
    }


def test_diagnostic_succes_cascade_complete(client, evaluateur):
    """La cascade complète doit apparaître dans le SharedState final."""
    evaluateur.definir_resultat_suivant(score=75.0, confiance=0.85)

    response = client.post("/diagnostic/start", json=_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["etat"] == "termine"
    assert body["action_suivante"] == "plan_genere"
    assert body["diagnostic_session"]["score_global"] == 75.0
    assert body["rapport_analyste"] is not None
    assert body["recommandation"] is not None
    assert body["mind_map"] is not None


def test_diagnostic_score_eleve_partout_donne_forces(client, evaluateur):
    evaluateur.definir_resultat_suivant(
        score=90.0, confiance=0.95, score_par_objectif={"obj-1": 90.0, "obj-2": 85.0}
    )

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert body["mastery_state"] == {"obj-1": 90.0, "obj-2": 85.0}
    assert set(body["rapport_analyste"]["forces"]) == {"obj-1", "obj-2"}
    assert body["rapport_analyste"]["lacunes"] == []


def test_diagnostic_score_faible_partout_donne_lacunes(client, evaluateur):
    evaluateur.definir_resultat_suivant(
        score=40.0, confiance=0.7, score_par_objectif={"obj-1": 40.0, "obj-2": 35.0}
    )

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert set(body["rapport_analyste"]["lacunes"]) == {"obj-1", "obj-2"}
    assert body["rapport_analyste"]["cause_probable"] is not None


def test_diagnostic_frontiere_exacte_60(client, evaluateur):
    """Un objectif exactement à 60 ne doit PAS être classé comme lacune
    (le seuil de lacune de l'Analyste est score < 60, strictement)."""
    evaluateur.definir_resultat_suivant(
        score=60.0, confiance=0.8, score_par_objectif={"obj-1": 60.0}
    )

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert "obj-1" not in body["rapport_analyste"]["lacunes"]


def test_diagnostic_frontiere_exacte_80(client, evaluateur):
    """Un objectif exactement à 80 doit être classé comme force
    (le seuil de force de l'Analyste est score >= 80)."""
    evaluateur.definir_resultat_suivant(
        score=80.0, confiance=0.9, score_par_objectif={"obj-1": 80.0}
    )

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert "obj-1" in body["rapport_analyste"]["forces"]


def test_diagnostic_test_interrompu(client, evaluateur):
    """Un test interrompu doit être visible dans diagnostic_session, mais le
    workflow continue quand même sa cascade (pas de blocage prévu par la spec)."""
    evaluateur.interrompre_prochain_test()

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert body["diagnostic_session"]["test_interrompu"] is True
    assert body["diagnostic_session"]["test_termine"] is False


def test_diagnostic_boucle_adaptative_simulee_par_evaluateur(client, evaluateur):
    """Vérifie que la boucle adaptative est bien simulée EN INTERNE par
    l'Évaluateur : plusieurs items utilisés, mais le Superviseur ne reçoit
    qu'un seul résultat final (pas d'échange item par item visible via l'API)."""
    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert body["diagnostic_session"]["nb_items"] > 1
    assert len(body["diagnostic_session"]["items_utilises"]) == body["diagnostic_session"]["nb_items"]


def test_diagnostic_erreur_evaluateur(client, evaluateur, mode_panne):
    """Si l'Évaluateur échoue de façon persistante, le diagnostic doit
    basculer en escalade technique plutôt que de planter."""
    evaluateur.configurer_panne(mode_panne.ERREUR)

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "evaluateur"
    assert body["action_suivante"] == "escalade_humaine"


def test_diagnostic_timeout_evaluateur(client, evaluateur, mode_panne):
    evaluateur.configurer_panne(mode_panne.TIMEOUT)

    response = client.post("/diagnostic/start", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["retry_count"] > 0
