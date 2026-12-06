"""
SKoolution — Superviseur (environnement de test, agents mockés)

Lancer avec : uvicorn app.main:app --reload
"""
from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="SKoolution — Superviseur",
    description="Orchestrateur multi-agents — environnement de test avec agents mockés",
    version="0.1.0-test",
)

app.include_router(router)
