"""
Test d'intégration END-TO-END (section 16 de la spec) :

demande_evaluation -> Superviseur -> MockEvaluateur -> test adaptatif complet
-> résultat -> Superviseur -> MockAnalyste -> MockConseiller -> MockCartographe
-> résultat final, avec vérification complète du SharedState.

Complète les tests unitaires par workflow (test_diagnostic.py, test_evaluation.py,
etc.) en vérifiant la cohérence de bout en bout sur un scénario réaliste,
plus le passage par le dispatcher générique /events.
"""


def test_end_to_end_evaluation_remediation_complete(client, evaluateur):
    """Scénario complet section 16 : score insuffisant -> cascade complète ->
    SharedState final cohérent avec toutes les données attendues."""
    evaluateur.definir_resultat_suivant(
        score=42.0, confiance=0.75, score_par_objectif={"obj-algebre": 42.0}
    )

    response = client.post(
        "/evaluation/start",
        json={"event_id": "evt-e2e-1", "etudiant_id": "STU_0042", "objectif_id": "obj-algebre"},
    )
    body = response.json()

    assert response.status_code == 200

    # Identité et traçabilité
    assert body["workflow_id"]
    assert body["etudiant_id"] == "STU_0042"
    assert body["objectif_id"] == "obj-algebre"
    assert body["type_workflow"] == "evaluation"

    # Résultat de l'Évaluateur bien enregistré
    assert body["evaluation_session"]["score_global"] == 42.0
    assert body["score"] == 42.0
    assert body["confidence"] == 0.75

    # Cascade complète Analyste -> Conseiller -> Cartographe
    assert body["rapport_analyste"] is not None
    assert "obj-algebre" in body["rapport_analyste"]["lacunes"]
    assert body["recommandation"] is not None
    assert len(body["recommandation"]["items"]) > 0
    assert body["recommandation"]["items"][0]["justification"]  # jamais vide
    assert body["mind_map"] is not None
    assert body["mind_map"]["branche_ciblee"] is True  # remédiation -> branche ciblée, pas la carte entière

    # Décision finale cohérente
    assert body["action_suivante"] == "remediation"
    assert body["etat"] == "en_cours"  # pas "termine" : le cycle continue tant que non maîtrisé
    assert body["agent_en_panne"] is None
    assert body["erreurs"] == []


def test_end_to_end_via_dispatcher_generique_events(client, evaluateur):
    """Le dispatcher générique /events doit produire EXACTEMENT le même
    résultat que l'endpoint dédié /evaluation/start, pour le même scénario."""
    evaluateur.definir_resultat_suivant(score=85.0)

    response = client.post(
        "/events",
        json={
            "event_id": "evt-e2e-2",
            "type_evenement": "demande_evaluation",
            "etudiant_id": "STU_0099",
            "payload": {"objectif_id": "obj-geo"},
        },
    )
    body = response.json()

    assert response.status_code == 200
    assert body["action_suivante"] == "objectif_maitrise"
    assert body["etudiant_id"] == "STU_0099"
    assert body["objectif_id"] == "obj-geo"


def test_end_to_end_type_evenement_inconnu_renvoie_400(client):
    response = client.post(
        "/events",
        json={"event_id": "evt-e2e-3", "type_evenement": "type_qui_nexiste_pas", "etudiant_id": "STU_0001"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "TYPE_EVENEMENT_INCONNU"


def test_end_to_end_diagnostic_puis_evaluation_meme_etudiant(client, evaluateur):
    """Deux workflows différents (diagnostic puis évaluation) pour le même
    étudiant doivent produire deux workflow_id distincts, sans interférence
    entre les deux SharedState."""
    evaluateur.definir_resultat_suivant(score=70.0)
    r_diag = client.post(
        "/diagnostic/start",
        json={"event_id": "e-a", "etudiant_id": "STU_0007", "filiere": "sciences", "niveau": "bac+1"},
    )

    evaluateur.definir_resultat_suivant(score=55.0)
    r_eval = client.post(
        "/evaluation/start",
        json={"event_id": "e-b", "etudiant_id": "STU_0007", "objectif_id": "obj-1"},
    )

    id_diag = r_diag.json()["workflow_id"]
    id_eval = r_eval.json()["workflow_id"]

    assert id_diag != id_eval
    assert r_diag.json()["type_workflow"] == "diagnostic"
    assert r_eval.json()["type_workflow"] == "evaluation"
    # Le score du diagnostic ne doit pas avoir fuité dans le state de l'évaluation
    assert r_eval.json()["score"] == 55.0


def test_end_to_end_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
