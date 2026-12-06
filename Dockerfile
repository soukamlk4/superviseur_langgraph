# Image simple, un seul stage — suffisant pour cet environnement de test
# (agents mockés, pas de dépendances lourdes type torch/transformers).
FROM python:3.12-slim

WORKDIR /app

# Copié séparément du reste du code : si seul le code change (pas les deps),
# Docker réutilise le cache de cette couche et ne réinstalle rien.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini .
COPY app/ ./app/
COPY tests/ ./tests/

EXPOSE 8000

# PYTHONUNBUFFERED=1 : les logs [SUPERVISEUR]/[EVALUATEUR]/... apparaissent
# immédiatement dans `docker compose logs`, sans être bufferisés.
ENV PYTHONUNBUFFERED=1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
