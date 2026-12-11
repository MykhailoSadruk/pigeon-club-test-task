FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
COPY simulator ./simulator

RUN pip install --no-cache-dir .

COPY tests ./tests
COPY alembic.ini ./
COPY alembic ./alembic

CMD ["uvicorn", "pigeon.main:app", "--host", "0.0.0.0", "--port", "8000"]
