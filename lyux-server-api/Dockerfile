FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    openssh-client \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && if [ ! -f /app/data/.json_imported ] && ( [ -f /app/data/admin_state.json ] || [ -f /app/data/users_state.json ] ); then python scripts/import_json_to_db.py --apply && touch /app/data/.json_imported || true; fi && exec uvicorn src.main:app --host 0.0.0.0 --port 8000"]
