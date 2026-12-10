FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir poetry==2.3.1
ENV POETRY_VIRTUALENVS_CREATE=false

COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-interaction

COPY src/ ./src/
RUN poetry install --only-root --no-interaction

CMD ["faststream", "run", "summarizator.main:create_app", "--factory"]
