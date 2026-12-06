"""
Tests du workflow ÉVALUATION FORMATIVE (POST /evaluation/start), hors
remédiation multi-cycles (voir test_remediation.py pour les cycles enchaînés).
"""


def _payload(score_via_evaluateur_deja_configure=True, **overrides):
    payload = {
        "event_id": "evt-eval-1",
        "etudiant_id": "STU_0001",
        "objectif_id": "obj-1",
    }
    payload.update(overrides)
    return payload


def test_evaluation_score_superieur_80_objectif_maitrise(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=85.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["action_suivante"] == "objectif_maitrise"
    assert body["etat"] == "termine"
    # Pas de cascade de remédiation quand l'objectif est maîtrisé
    assert body["rapport_analyste"] is None
    assert body["recommandation"] is None


def test_evaluation_frontiere_exacte_80_est_maitrise(client, evaluateur):
    """80 pile doit être classé maîtrisé (seuil >= 80)."""
    evaluateur.definir_resultat_suivant(score=80.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "objectif_maitrise"


def test_evaluation_score_entre_60_et_79_renforcement_cible(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=70.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "renforcement_cible"
    assert body["etat"] == "en_cours"
    # La cascade Analyste -> Conseiller -> Cartographe DOIT avoir eu lieu
    assert body["rapport_analyste"] is not None
    assert body["recommandation"] is not None
    assert body["mind_map"] is not None


def test_evaluation_frontiere_exacte_60_est_partiel(client, evaluateur):
    """60 pile doit être classé partiel, pas remédiation (seuil >= 60)."""
    evaluateur.definir_resultat_suivant(score=60.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "renforcement_cible"


def test_evaluation_score_inferieur_60_remediation(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=45.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "remediation"
    assert body["rapport_analyste"] is not None
    assert body["recommandation"] is not None
    assert body["mind_map"] is not None


def test_evaluation_frontiere_juste_sous_60(client, evaluateur):
    """59.9 doit être classé remédiation, pas partiel (juste sous le seuil)."""
    evaluateur.definir_resultat_suivant(score=59.9)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["action_suivante"] == "remediation"


def test_evaluation_premier_cycle_a_cycle_count_1(client, evaluateur):
    evaluateur.definir_resultat_suivant(score=50.0)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["cycle_count"] == 1
    assert body["cycle_sans_progres"] == 0  # pas de score précédent à comparer


def test_evaluation_erreur_evaluateur(client, evaluateur, mode_panne):
    evaluateur.configurer_panne(mode_panne.ERREUR)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "evaluateur"


def test_evaluation_erreur_analyste_pendant_la_cascade(client, evaluateur, analyste, mode_panne):
    """Si l'Évaluateur répond bien mais que l'Analyste tombe en panne pendant
    la cascade de remédiation, le workflow doit quand même s'arrêter proprement."""
    evaluateur.definir_resultat_suivant(score=40.0)
    analyste.configurer_panne(mode_panne.ERREUR)

    response = client.post("/evaluation/start", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "analyste"
    # Le score de l'évaluation a bien été enregistré avant l'échec de l'Analyste
    assert body["score"] == 40.0
