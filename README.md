# SKoolution — Superviseur LangGraph

Orchestrateur central de la plateforme pédagogique SKoolution. Il reçoit les événements de haut niveau (diagnostic, évaluation, contenu, carte, plan, tuteur), tient un `SharedState`, et enchaîne les agents via des graphes LangGraph.

**État actuel : agents mockés, volontairement.** Les microservices métier (évaluateur IRT, analyste/conseiller, cartographe, extracteur OCR, tuteur RAG) ne sont pas encore branchés. Ce dépôt livre un Superviseur **testable et démontrable** : routage, seuils pédagogiques, remédiation multi-cycles, résilience. Ce n’est pas encore l’intégration HTTP du contrat interne Superviseur ↔ agents FastAPI.

## Périmètre

Inclus :

- API FastAPI (`/diagnostic/start`, `/evaluation/start`, `/content/new`, `/mindmap/request`, `/plan/request`, `/tutor/question`, `/events`, `/health`)
- 6 workflows LangGraph (`StateGraph`)
- Contrats Pydantic interne Superviseur ↔ agents (`app/schemas/agents.py`)
- 6 agents mockés déterministes, pilotables en test (score forcé, panne, timeout)
- Retry / timeout / escalade (`app/clients/resilience.py`)
- Suite pytest (61 tests)
- Image Docker + `docker-compose`

Hors périmètre (pour plus tard) :

- Appels HTTP vers `evaluator-service`, `analyst-advisor-service`, `cartographer-service`, `extractor-service`, `mcp-tuteur-service`
- Polling asynchrone OCR, fallback mind map, réseau Docker `skoolution-net`

## Architecture

```
AIS / Gateway / tests
        │
        ▼
  FastAPI (app/api/routes.py)
        │
        ▼
  Workflows LangGraph (app/workflows/)
        │
        ├── SharedState (app/schemas/shared_state.py)
        ├── résilience (retry, timeout)
        └── agents Mock* (même interface que les futurs vrais agents)
```

| Workflow | Événement | Agents (ordre) | Sortie typique |
|---|---|---|---|
| Diagnostic | `demande_diagnostic` | Évaluateur → Analyste → Conseiller → Cartographe | mind map globale |
| Évaluation | `demande_evaluation` | Évaluateur, puis Analyste → Conseiller → Cartographe si score &lt; 80 % | `objectif_maitrise` / `renforcement_cible` / `remediation` |
| Nouveau contenu | `nouveau_contenu` | Extracteur | JSON cours, statut toujours `en_validation` |
| Carte | `demande_carte` | Cartographe | mind map (branche ciblée si `objectif_id`) |
| Plan | `demande_plan` | Cartographe | plan (étapes + ressources) |
| Tuteur | `question_cours` | Tuteur seul | réponse + sources + confiance |

Décisions pédagogiques (`app/core/config.py`) :

- maîtrise ≥ **80 %**
- renforcement **60–79 %**
- remédiation **&lt; 60 %**
- escalade humaine après **3** cycles sans progrès (RM-06)

Résilience : 1 essai + 2 retries (3 tentatives), timeout 5 s, délai 0,5 s, puis `agent_en_panne` + `escalade_humaine`.

## Installation et lancement

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
```

Tests :

```bash
pytest tests/ -v
```

API locale :

```bash
uvicorn app.main:app --reload
```

Swagger : [http://localhost:8000/docs](http://localhost:8000/docs)

Docker :

```bash
docker compose up --build
```

## Exemple d’appel

```bash
curl -X POST http://localhost:8000/diagnostic/start ^
  -H "Content-Type: application/json" ^
  -d "{\"event_id\":\"evt-1\",\"etudiant_id\":\"ETU-001\",\"filiere\":\"sc_math\",\"niveau\":\"1bac\"}"
```

La réponse est le `SharedState` complet (`workflow_id`, `score`, `action_suivante`, sorties d’agents, erreurs).

Pour enchaîner une remédiation, renvoyer le même `workflow_id` sur `POST /evaluation/start`.

## Tests et mocks

Les mocks sont des singletons créés dans `app/api/routes.py`. Les fixtures pytest (`tests/conftest.py`) les réutilisent — pas de `patch`.

```python
def test_exemple(client, evaluateur, mode_panne):
    evaluateur.definir_resultat_suivant(score=59.9)
    evaluateur.configurer_panne(mode_panne.TIMEOUT)
    response = client.post("/diagnostic/start", json={...})
```

Couverture : diagnostic, évaluation (frontières 60/80), remédiation multi-cycles, contenu, mind map, plan, tuteur, résilience (6 agents), bout-en-bout.

## Benchmark d’orchestration

Le notebook `benchmark/Benchmark_Superviseur_SKoolution.ipynb` compare **trois styles d’orchestration** (LangGraph manuel, `langgraph-supervisor` + LLM, CrewAI) sur un dataset synthétique de 10 événements.

Ce n’est **pas** un bench du graphe de production de ce dépôt : c’est une étude de routage (justification du choix LangGraph à règles explicites). Dataset : `benchmark/dataset_exploratoire_superviseur.json`.

Résultat principal observé (approche A, graphe manuel) : **100 %** de routage correct, **100 %** de stabilité, latence ~**2 ms**, **0** appel LLM.

Les approches B/C nécessitent une clé LLM **en variable d’environnement** (`GROQ_API_KEY`, etc.). Ne jamais committer de clé.

Relance :

```bash
cd benchmark
# définir GROQ_API_KEY si tu relances B ou C
jupyter notebook Benchmark_Superviseur_SKoolution.ipynb
```

## Brancher un vrai agent plus tard

Les workflows n’ont pas à changer. Dans `app/api/routes.py`, remplacer uniquement l’instance :

```python
from app.agents.mock_evaluateur import MockEvaluateur
evaluateur = MockEvaluateur()
# plus tard :
# from app.agents.http_evaluateur import HttpEvaluateur
# evaluateur = HttpEvaluateur(...)
```

Le vrai client devra exposer les **mêmes méthodes** et schémas que le mock (`lancer_diagnostic`, `lancer_evaluation`, `analyser`, `conseiller`, `generer_carte`, `generer_plan`, `repondre`, `extraire`). Un adaptateur HTTP pourra mapper le contrat FastAPI des microservices vers ces schémas.

## Limitations (attendues)

- Pas de catalogue d’objectifs réel : un `objectif_id` inconnu ne bloque pas carte/plan.
- RM-05 (baisse de difficulté) est interne à l’évaluateur, non testable ici.
- Store `SharedState` en mémoire (pas Redis).
- Timeouts / payloads HTTP du PDF de contrats internes : non implémentés tant que les agents restent mockés.
