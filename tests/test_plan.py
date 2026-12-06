"""
Tests du workflow DEMANDE_PLAN (POST /plan/request).

demande_plan -> Cartographe (mock, méthode generer_plan) -> LearningPlan.
Même agent que demande_carte, sortie différente.
"""


def _payload(**overrides):
    payload = {"event_id": "evt-plan-1", "etudiant_id": "STU_0001", "objectif_id": "obj-1"}
    payload.update(overrides)
    return payload


def test_plan_genere_avec_objectif_connu(client):
    response = client.post("/plan/request", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["action_suivante"] == "plan_genere"
    assert len(body["plan_detaille"]["etapes"]) > 0
    assert len(body["plan_detaille"]["ressources"]) > 0


def test_plan_genere_sans_objectif(client):
    response = client.post("/plan/request", json=_payload(objectif_id=None))
    body = response.json()

    assert body["plan_detaille"] is not None
    assert body["plan_detaille"]["objectif_id"] is None


def test_objectif_inconnu_ne_bloque_pas_la_generation(client):
    """Même limitation que pour /mindmap/request : pas de validation contre un
    vrai catalogue d'objectifs dans cet environnement de test."""
    response = client.post("/plan/request", json=_payload(objectif_id="obj-inexistant-999"))
    body = response.json()

    assert response.status_code == 200
    assert body["plan_detaille"] is not None


def test_erreur_cartographe(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.ERREUR)

    response = client.post("/plan/request", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "cartographe"


def test_reponse_vide_cartographe(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.REPONSE_VIDE)

    response = client.post("/plan/request", json=_payload())
    body = response.json()

    assert body["plan_detaille"]["etapes"] == []
