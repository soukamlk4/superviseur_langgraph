"""
Tests du workflow NOUVEAU CONTENU (POST /content/new).

nouveau_contenu -> Extracteur (mock) -> statut TOUJOURS 'en_validation'
(RM-09/RM-10 : aucune publication automatique, quel que soit le résultat).
"""


def _payload(fichier_url="s3://bucket/doc-1.pdf", **overrides):
    payload = {
        "event_id": "evt-content-1",
        "document_id": "doc-1",
        "fichier_url": fichier_url,
        "validateur_id": "VAL_0001",
        "matiere": "mathematiques",
        "niveau": "bac+1",
    }
    payload.update(overrides)
    return payload


def test_extraction_reussie(client):
    response = client.post("/content/new", json=_payload())
    body = response.json()

    assert response.status_code == 200
    assert body["extracted_course"]["score_confiance"] > 0.8
    assert body["extracted_course"]["erreurs_extraction"] == []
    assert body["action_suivante"] == "en_validation"


def test_pdf_invalide(client):
    response = client.post("/content/new", json=_payload(fichier_url="s3://bucket/doc-invalide.pdf"))
    body = response.json()

    assert body["extracted_course"]["score_confiance"] == 0.0
    assert len(body["extracted_course"]["erreurs_extraction"]) > 0
    assert body["erreurs"]  # remontées aussi au niveau du SharedState
    # Même en cas d'échec d'extraction, le statut reste en_validation, pas une erreur bloquante
    assert body["extracted_course"]["statut"] == "en_validation"


def test_extraction_partielle_faible_confiance(client):
    response = client.post("/content/new", json=_payload(fichier_url="s3://bucket/doc-partiel.pdf"))
    body = response.json()

    assert 0 < body["extracted_course"]["score_confiance"] < 0.5
    assert len(body["extracted_course"]["chapitres"]) < 2
    assert len(body["extracted_course"]["erreurs_extraction"]) > 0


def test_contenu_toujours_en_validation_jamais_publie_directement(client):
    """RM-09/RM-10 : quel que soit le résultat (même une extraction parfaite),
    le statut ne doit JAMAIS être autre chose que 'en_validation'."""
    response = client.post("/content/new", json=_payload())
    body = response.json()

    assert body["extracted_course"]["statut"] == "en_validation"
    assert body["etat"] == "termine"


def test_erreur_extracteur(client, extracteur, mode_panne):
    extracteur.configurer_panne(mode_panne.ERREUR)

    response = client.post("/content/new", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "extracteur"
    assert body["action_suivante"] == "escalade_humaine"


def test_reponse_invalide_extracteur(client, extracteur, mode_panne):
    extracteur.configurer_panne(mode_panne.REPONSE_INVALIDE)

    response = client.post("/content/new", json=_payload())
    body = response.json()

    assert body["etat"] == "agent_en_panne"
