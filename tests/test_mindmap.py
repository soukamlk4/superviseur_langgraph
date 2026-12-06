"""
Tests du workflow DEMANDE_CARTE (POST /mindmap/request).

demande_carte -> Cartographe (mock) -> MindMap. Workflow indépendant du cycle
d'évaluation, sans décision de branchement du Superviseur.
"""


def _payload(**overrides):
    payload = {"event_id": "evt-carte-1", "etudiant_id": "STU_0001", "objectif_id": "obj-1"}
    payload.update(overrides)
    return payload


def test_carte_generee_avec_objectif(client):
    response = client.post("/mindmap/request", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["action_suivante"] == "carte_generee"
    assert body["mind_map"]["branche_ciblee"] is True  # objectif_id fourni -> sous-branche ciblée
    assert len(body["mind_map"]["noeuds"]) > 0


def test_carte_generee_sans_objectif_est_la_carte_globale(client):
    response = client.post("/mindmap/request", json=_payload(objectif_id=None))
    body = response.json()

    assert body["mind_map"]["branche_ciblee"] is False
    assert len(body["mind_map"]["noeuds"]) >= 3  # carte globale, plusieurs concepts


def test_objectif_inconnu_ne_bloque_pas_la_generation(client):
    """
    LIMITATION CONNUE : cet environnement de test n'a pas de vrai catalogue
    d'objectifs, donc le Cartographe mocké ne peut pas distinguer un objectif
    valide d'un objectif inconnu — il génère toujours une carte. Un vrai
    Cartographe validerait l'objectif contre le catalogue avant de répondre.
    """
    response = client.post("/mindmap/request", json=_payload(objectif_id="obj-inexistant-999"))
    body = response.json()

    assert response.status_code == 200
    assert body["mind_map"] is not None


def test_cartographe_indisponible(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.TIMEOUT)

    response = client.post("/mindmap/request", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "cartographe"


def test_erreur_cartographe(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.ERREUR)

    response = client.post("/mindmap/request", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["action_suivante"] == "escalade_humaine"


def test_reponse_vide_cartographe(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.REPONSE_VIDE)

    response = client.post("/mindmap/request", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["mind_map"]["noeuds"] == []
    assert body["mind_map"]["liens"] == []
