"""
Tests de RÉSILIENCE TECHNIQUE (app/clients/resilience.py).

Vérifie, pour chacun des 6 agents, qu'une panne (timeout / erreur / réponse
invalide) déclenche bien : des retries, puis un marquage agent_en_panne, puis
une escalade humaine — SANS jamais planter l'API (toujours un 200 avec un
SharedState décrivant l'échec, jamais une 500 brute).

Import direct de `settings` pour ne pas hardcoder le nombre de tentatives
attendu (MAX_RETRIES + 1 essai initial).
"""
from app.core.config import settings

NB_TENTATIVES_ATTENDU = settings.MAX_RETRIES + 1


def test_evaluateur_en_panne_timeout(client, evaluateur, mode_panne):
    evaluateur.configurer_panne(mode_panne.TIMEOUT)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e1", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert response.status_code == 200  # jamais de crash brut
    assert body["etat"] == "agent_en_panne"
    assert body["agent_en_panne"] == "evaluateur"
    assert body["retry_count"] == NB_TENTATIVES_ATTENDU
    assert body["action_suivante"] == "escalade_humaine"
    assert len(body["erreurs"]) > 0


def test_analyste_en_panne(client, evaluateur, analyste, mode_panne):
    evaluateur.definir_resultat_suivant(score=50.0)
    analyste.configurer_panne(mode_panne.ERREUR)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e2", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["agent_en_panne"] == "analyste"
    # L'Évaluateur, lui, a bien réussi avant que l'Analyste échoue
    assert body["diagnostic_session"] is not None


def test_conseiller_en_panne(client, analyste, conseiller, mode_panne):
    conseiller.configurer_panne(mode_panne.ERREUR)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e3", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["agent_en_panne"] == "conseiller"
    assert body["rapport_analyste"] is not None  # étape précédente bien passée


def test_cartographe_en_panne(client, cartographe, mode_panne):
    cartographe.configurer_panne(mode_panne.TIMEOUT)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e4", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["agent_en_panne"] == "cartographe"
    assert body["recommandation"] is not None  # étape précédente bien passée


def test_tuteur_en_panne(client, tuteur, mode_panne):
    tuteur.configurer_panne(mode_panne.ERREUR)

    response = client.post(
        "/tutor/question",
        json={"event_id": "e5", "etudiant_id": "STU_0001", "question": "Une question ?"},
    )
    body = response.json()

    assert body["agent_en_panne"] == "tuteur"


def test_extracteur_en_panne(client, extracteur, mode_panne):
    extracteur.configurer_panne(mode_panne.TIMEOUT)

    response = client.post(
        "/content/new",
        json={
            "event_id": "e6", "document_id": "doc-1",
            "fichier_url": "s3://bucket/doc.pdf", "validateur_id": "VAL_0001",
        },
    )
    body = response.json()

    assert body["agent_en_panne"] == "extracteur"


def test_reponse_invalide_est_traitee_comme_une_panne(client, evaluateur, mode_panne):
    """Une réponse qui ne respecte pas son schéma (simulée) doit suivre
    exactement la même politique de retry/escalade qu'une erreur classique."""
    evaluateur.configurer_panne(mode_panne.REPONSE_INVALIDE)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e7", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["etat"] == "agent_en_panne"
    assert body["retry_count"] == NB_TENTATIVES_ATTENDU


def test_nombre_de_retries_respecte_la_configuration(client, evaluateur, mode_panne):
    """Vérifie explicitement le compte : NB_TENTATIVES_ATTENDU = 1 essai
    initial + MAX_RETRIES retries, pas un de plus, pas un de moins."""
    evaluateur.configurer_panne(mode_panne.ERREUR)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e8", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["retry_count"] == settings.MAX_RETRIES + 1


def test_panne_technique_est_distincte_de_lescalade_pedagogique(client, evaluateur, mode_panne):
    """
    Distinction explicite demandée : une panne technique (agent_en_panne) ne
    doit JAMAIS être confondue avec l'escalade pédagogique RM-06
    (cycle_sans_progres trop élevé) — même si les deux finissent en
    'escalade_humaine' côté action_suivante, l'état et la cause diffèrent.
    """
    evaluateur.configurer_panne(mode_panne.TIMEOUT)

    response = client.post(
        "/diagnostic/start",
        json={"event_id": "e9", "etudiant_id": "STU_0001", "filiere": "sciences", "niveau": "bac+1"},
    )
    body = response.json()

    assert body["etat"] == "agent_en_panne"  # PAS "escalade_humaine" comme état
    assert body["agent_en_panne"] == "evaluateur"
    assert body["cycle_sans_progres"] == 0  # rien à voir avec un problème de progression pédagogique
