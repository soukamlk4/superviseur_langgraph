"""
Tests du workflow QUESTION_COURS (POST /tutor/question).

question_cours -> Tuteur (mock) -> réponse + sources + confiance.
RM-07 : le Tuteur doit signaler son incertitude plutôt que d'halluciner.
"""


def _payload(**overrides):
    payload = {
        "event_id": "evt-tuteur-1",
        "etudiant_id": "STU_0001",
        "question": "Comment calculer une dérivée ?",
        "objectif_id": "obj-1",
    }
    payload.update(overrides)
    return payload


def test_question_normale_avec_contexte_suffisant(client):
    response = client.post("/tutor/question", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["action_suivante"] == "reponse_tuteur"
    assert body["tutor_response"]["reponse"] is not None
    assert body["tutor_response"]["contexte_suffisant"] is True
    assert len(body["sources"]) > 0
    assert body["confidence"] > 0.5


def test_contexte_insuffisant_via_controle_explicite(client, tuteur):
    tuteur.forcer_prochaine_reponse(contexte_suffisant=False, confiance=0.15)

    response = client.post("/tutor/question", json=_payload())
    body = response.json()

    assert body["tutor_response"]["contexte_suffisant"] is False
    assert body["tutor_response"]["reponse"] is None
    # Pas de source inventée quand le contexte est insuffisant
    assert body["sources"] == []


def test_source_absente_ne_produit_jamais_de_reponse_inventee(client, tuteur):
    """RM-07 : si aucune source fiable n'est disponible, pas de réponse
    'confiante' avec des sources fantômes."""
    tuteur.forcer_prochaine_reponse(contexte_suffisant=False)

    response = client.post("/tutor/question", json=_payload())
    body = response.json()

    assert body["tutor_response"]["sources"] == []
    assert body["tutor_response"]["suggestion"] is None


def test_reponse_incertaine_confiance_basse(client, tuteur):
    tuteur.forcer_prochaine_reponse(contexte_suffisant=True, confiance=0.3)

    response = client.post("/tutor/question", json=_payload())
    body = response.json()

    assert body["tutor_response"]["confiance"] == 0.3
    assert body["tutor_response"]["reponse"] is not None  # contexte suffisant malgré la confiance basse


def test_question_hors_perimetre_detectee_par_mot_cle(client):
    """Sans contrôle explicite, l'heuristique par mot-clé doit suffire à
    détecter une question hors périmètre pédagogique."""
    response = client.post("/tutor/question", json=_payload(question="Quelle est la météo demain ?"))
    body = response.json()

    assert body["tutor_response"]["contexte_suffisant"] is False


def test_erreur_tuteur(client, tuteur, mode_panne):
    tuteur.configurer_panne(mode_panne.ERREUR)

    response = client.post("/tutor/question", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "tuteur"
    assert body["action_suivante"] == "escalade_humaine"
